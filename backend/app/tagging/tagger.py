"""Move tagging: deterministic detectors over analyzed engine lines."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

import chess
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.chess_utils import board_from_fen
from app.core.config import settings
from app.core.timing import incr
from app.core.winprob import mate_to_cp
from app.db.models import Game, GameStats, Move, MoveTag
from app.ingestion.pgn_parser import base_time_ms
from app.tagging.detectors import DETECTORS, detect_all
from app.tagging.endgames import endgame_type_at_first_endgame
from app.tagging.exchange import MotifHit, see
from app.tagging.openings import opening_for

logger = logging.getLogger(__name__)

TACTICAL_MOTIFS = set(DETECTORS)
SITUATION_TAGS = {
    "hung_piece",
    "missed_mate",
    "blundered_mate",
    "time_trouble",
    "opening_deviation",
    "lost_won_position",
    "failed_conversion",
    "failed_to_hold",
    "allowed_tactic",
    "missed_tactic",
}


@dataclass
class Tag:
    tag: str
    role: str
    details: dict[str, Any]


AddTag = Callable[[Move, str, str, dict[str, Any] | None], None]


def tag_game(session: Session, game_id: int) -> None:
    game = session.get(Game, game_id)
    if game is None:
        return
    session.execute(
        delete(MoveTag).where(MoveTag.move_id.in_(select(Move.id).where(Move.game_id == game_id)))
    )
    moves = list(session.scalars(select(Move).where(Move.game_id == game_id).order_by(Move.ply)))
    if not moves:
        return
    by_ply = {move.ply: move for move in moves}
    user_color = chess.WHITE if game.user_color == "white" else chess.BLACK
    tags: dict[tuple[int, str, str], Tag] = {}

    def add(move: Move, tag: str, role: str, details: dict[str, Any] | None = None) -> None:
        key = (move.id, tag, role)
        if key not in tags:
            tags[key] = Tag(tag=tag, role=role, details=details or {})

    cfg = settings.analysis
    stats = session.get(GameStats, game_id)

    # 1. Mistake causes on user blunders.
    for move in moves:
        if not move.is_user_move or move.classification not in {"mistake", "blunder"}:
            continue
        reply = by_ply.get(move.ply + 1)
        if reply is None or not reply.best_pv_uci:
            continue
        board_after = board_from_fen(move.fen_after)
        opponent = not user_color
        pv = _pv(reply.best_pv_uci)
        hits = detect_all(board_after, pv, opponent)
        _add_hits(add, move, hits, "mistake_cause", allowed=True)
        if _pv_captures_free_material(board_after, pv, opponent):
            add(move, "hung_piece", "mistake_cause", {"allowed": True})
        if _mate_for(reply.eval_before_mate, opponent) and not _mate_for(
            move.eval_before_mate, opponent
        ):
            add(
                move,
                "blundered_mate",
                "context",
                {"mate": reply.eval_before_mate},
            )

    # 2. Missed opportunities.
    for move in moves:
        if not move.is_user_move or (move.win_loss or 0) < 10:
            continue
        pv = _pv(move.best_pv_uci or [])
        if not pv:
            continue
        hits = detect_all(board_from_fen(move.fen_before), pv, user_color)
        offensive = [h for h in hits if h.motif in TACTICAL_MOTIFS and h.motif != "hanging_piece"]
        if offensive:
            _add_hits(add, move, offensive, "missed_opportunity", allowed=False)
            add(
                move,
                "missed_tactic",
                "missed_opportunity",
                {"motifs": sorted({h.motif for h in offensive})},
            )
        if (
            _mate_for(move.eval_before_mate, user_color)
            and abs(move.eval_before_mate or 0) <= 6
            and move.best_uci != move.uci
        ):
            add(
                move,
                "missed_mate",
                "missed_opportunity",
                {"mate_in": abs(move.eval_before_mate or 0)},
            )

    # 3. Opponent mistakes the user failed to punish.
    for move in moves:
        if move.is_user_move or move.classification not in {"mistake", "blunder"}:
            continue
        reply = by_ply.get(move.ply + 1)
        if reply is None or not reply.is_user_move:
            continue
        if (reply.win_loss or 0) >= 10:
            add(
                reply,
                "missed_tactic",
                "missed_opportunity",
                {"opponent_blunder_ply": move.ply},
            )

    # 4. Time trouble.
    base_ms = base_time_ms(game.time_control)
    if base_ms and (game.time_class or "").lower() != "daily":
        threshold = max(cfg.time_trouble_min_ms, int(base_ms * cfg.time_trouble_base_fraction))
        for move in moves:
            if (
                move.is_user_move
                and move.clock_ms_after is not None
                and move.clock_ms_after < threshold
            ):
                add(move, "time_trouble", "context", {"clock_ms": move.clock_ms_after})
                if stats is not None and stats.time_trouble_entered_ply is None:
                    stats.time_trouble_entered_ply = move.ply

    # 5. Conversion / hold.
    _tag_conversion(session, game, moves, add)

    # 6. Opening theory.
    eco, name, departure = opening_for([move.uci for move in moves])
    if eco and not game.eco:
        game.eco = eco
    if name and not game.opening_name:
        game.opening_name = name
    if departure is not None:
        for move in moves:
            if move.is_user_move and move.ply >= departure and (move.win_loss or 0) >= 5:
                add(
                    move,
                    "opening_deviation",
                    "context",
                    {"eco": eco, "opening": name, "departure_ply": departure},
                )
                break

    # 7. Endgame typing.
    if stats is not None and stats.endgame_type is None:
        stats.endgame_type = endgame_type_at_first_endgame(session, game_id)

    for (move_id, tag, role), value in tags.items():
        session.add(MoveTag(move_id=move_id, tag=tag, role=role, details=value.details))
    incr("tagging.tags", len(tags))
    game.ingest_status = "tagged"
    session.flush()


def tag_move(move: Move, game: Game) -> list[Tag]:
    """Single-move helper (mistake/missed only); `tag_game` orchestrates all rules."""

    if not move.is_user_move:
        return []
    user_color = chess.WHITE if game.user_color == "white" else chess.BLACK
    out: list[Tag] = []
    if move.classification in {"mistake", "blunder"} and move.best_pv_uci:
        hits = detect_all(board_from_fen(move.fen_before), _pv(move.best_pv_uci), user_color)
        out.extend(
            Tag(hit.motif, "mistake_cause", {**hit.details, "allowed": True}) for hit in hits
        )
    return out


def _tag_conversion(session: Session, game: Game, moves: Iterable[Move], add: AddTag) -> None:
    user_color = chess.WHITE if game.user_color == "white" else chess.BLACK
    lost_won = False
    failed_conversion = False
    failed_to_hold = False
    consecutive_won: list[Move] = []
    for move in moves:
        if not move.is_user_move:
            continue
        before = _user_pov_cp(move.eval_before_cp, move.eval_before_mate, user_color)
        after = _user_pov_cp(move.eval_after_cp, move.eval_after_mate, user_color)
        if before is None or after is None:
            continue
        if before >= 300 and after <= 100 and not lost_won:
            add(move, "lost_won_position", "context", {"before": before, "after": after})
            lost_won = True
        if before >= 500:
            consecutive_won.append(move)
            if len(consecutive_won) >= 5 and game.user_result != "win" and not lost_won:
                add(
                    consecutive_won[0],
                    "lost_won_position",
                    "context",
                    {"consecutive_won_moves": 5},
                )
                lost_won = True
        else:
            consecutive_won = []
        if (
            move.phase == "endgame"
            and before >= 200
            and game.user_result != "win"
            and not failed_conversion
        ):
            add(move, "failed_conversion", "context", {"before": before})
            failed_conversion = True
        if abs(before) <= 50 and after <= -300 and not failed_to_hold:
            add(move, "failed_to_hold", "context", {"before": before, "after": after})
            failed_to_hold = True


def _user_pov_cp(cp: int | None, mate: int | None, color: chess.Color) -> int | None:
    if mate is not None:
        value = mate_to_cp(mate)
    elif cp is not None:
        value = cp
    else:
        return None
    return value if color == chess.WHITE else -value


def _pv(pv_uci: list[str]) -> list[chess.Move]:
    moves: list[chess.Move] = []
    for uci in pv_uci:
        try:
            moves.append(chess.Move.from_uci(uci))
        except ValueError:
            break
    return moves


def _add_hits(add: AddTag, move: Move, hits: list[MotifHit], role: str, *, allowed: bool) -> None:
    motifs = sorted({hit.motif for hit in hits})
    for hit in hits:
        details = dict(hit.details)
        details.update({"motif": hit.motif, "squares": hit.squares, "pieces": hit.pieces})
        if allowed:
            details["allowed"] = True
        add(move, hit.motif, role, details)
    if allowed and motifs:
        add(move, "allowed_tactic", role, {"motifs": motifs})
    elif not allowed and motifs:
        add(move, "missed_tactic", role, {"motifs": motifs})


def _pv_captures_free_material(
    board: chess.Board, pv: list[chess.Move], mover: chess.Color
) -> bool:
    copy = board.copy()
    for move in pv[:4]:
        if move not in copy.legal_moves:
            break
        if copy.turn == mover and copy.is_capture(move) and see(copy, move) >= 2:
            return True
        copy.push(move)
    return False


def _mate_for(mate: int | None, color: chess.Color) -> bool:
    if mate is None:
        return False
    return (mate > 0) if color == chess.WHITE else (mate < 0)
