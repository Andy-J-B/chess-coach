"""Engine validation and attempt evaluation for scenarios (docs/05)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import chess
from sqlalchemy.orm import Session

from app.core.chess_utils import fen_key
from app.core.types import AttemptResult, EngineLine, ScenarioGoal
from app.core.winprob import win_pct_from_score
from app.db.models import Scenario as ScenarioRow
from app.scenarios.srs import due_at, next_box, previous_box

logger = logging.getLogger(__name__)

ACCEPTED_WIN_TOLERANCE = 3.0
MIN_LESSON_GAP = 10.0
MAX_ACCEPTED_TACTIC = 3
MAX_PV_PLIES = 8
TRIVIAL_CP = 800
MAX_FORCE_MATE_MOVES = 5

CONVERSION_GOALS = {ScenarioGoal.CONVERT_ADVANTAGE, ScenarioGoal.HOLD_POSITION}

MOTIF_HINTS = {
    "fork": "Look for a fork: one piece can attack two targets at once.",
    "pin": "Look for a pin that freezes a defender.",
    "skewer": "Look for a skewer: force a valuable piece to move and win what is behind it.",
    "discovered_attack": "Look for a discovered attack from a slider behind your moving piece.",
    "double_check": "A double check forces the king to move; calculate the follow-up.",
    "back_rank": "Check the back rank: the king may have no escape square.",
    "mate_in_n": "Calculate forcing checks first; a forced mate may be available.",
    "hanging_piece": "Scan for loose pieces: one may be free to take.",
    "trapped_piece": "Look for a piece with no safe squares.",
    "capture_free_material": "Scan captures first; free material may be available.",
    "opening_deviation": "Recall the main line and the plan behind it.",
    "failed_conversion": "Convert by activating your king and fixing pawn weaknesses.",
    "failed_to_hold": "Prioritise activity and counterplay over passive defence.",
}

HARD_MOTIFS = {
    "discovered_attack",
    "double_check",
    "back_rank",
    "mate_in_n",
    "skewer",
    "trapped_piece",
}


class LinesCache(Protocol):
    def get_or_compute(
        self, fens: list[str], depth: int | None = None
    ) -> dict[str, list[EngineLine]]: ...


@dataclass(frozen=True)
class Draft:
    fen: str
    side_to_move: str
    scenario_type: str
    goal: str
    theme_tags: tuple[str, ...]
    source_game_id: int | None = None
    source_ply: int | None = None
    played_uci: str | None = None
    played_win_after: float | None = None
    eval_before_cp: int | None = None  # White POV
    rating: int | None = None
    context: dict[str, str] | None = None


@dataclass(frozen=True)
class Validated:
    accepted_moves: list[str]
    solution_pv_uci: list[str]
    difficulty: int
    hint: dict[str, str]
    gap: float


def validate(draft: Draft, *, cache: LinesCache, depth: int) -> Validated | None:
    """Validate a draft against a MultiPV=3 engine snapshot.

    Returns ``None`` when the position is not a clear, unambiguous lesson.
    """

    try:
        lines = cache.get_or_compute([draft.fen], depth=depth).get(fen_key(draft.fen), [])
    except Exception as exc:  # engine failure must not poison a whole batch
        logger.warning("scenario validation failed for %s: %s", draft.fen, exc)
        return None
    if not lines or not lines[0].pv_uci:
        return None

    side = chess.WHITE if draft.side_to_move == "white" else chess.BLACK
    board = chess.Board(draft.fen)
    best_win = win_pct_from_score(lines[0].score, side)

    accepted: list[str] = []
    for line in lines:
        if not line.pv_uci:
            continue
        move = line.pv_uci[0]
        if not _legal(board, move):
            continue
        close = best_win - win_pct_from_score(line.score, side) <= ACCEPTED_WIN_TOLERANCE
        if close and move not in accepted:
            accepted.append(move)
    if not accepted:
        return None

    goal = ScenarioGoal(draft.goal)
    if len(accepted) > MAX_ACCEPTED_TACTIC and goal not in CONVERSION_GOALS:
        return None

    if draft.played_win_after is not None and best_win - draft.played_win_after < MIN_LESSON_GAP:
        return None

    if goal is ScenarioGoal.FORCE_MATE:
        mate = lines[0].score.mate
        if mate is None or abs(mate) > MAX_FORCE_MATE_MOVES:
            return None

    if goal not in CONVERSION_GOALS and draft.eval_before_cp is not None:
        mover_cp = draft.eval_before_cp if side == chess.WHITE else -draft.eval_before_cp
        if abs(mover_cp) > TRIVIAL_CP:
            return None

    solution = _replayable_pv(board, lines[0].pv_uci)
    if not solution:
        return None

    second_win = win_pct_from_score(lines[1].score, side) if len(lines) > 1 else best_win
    gap = max(0.0, best_win - second_win)
    return Validated(
        accepted_moves=accepted,
        solution_pv_uci=solution,
        difficulty=_difficulty(draft, accepted, solution, gap),
        hint=_hints(draft, solution[0]),
        gap=gap,
    )


def evaluate_attempt(
    session: Session,
    scenario: ScenarioRow,
    moves_uci: list[str],
    *,
    time_ms: int | None,
    reveal: bool,
) -> AttemptResult:
    """Grade an attempt; supports multi-step PVs and alternative first moves."""

    solution = list(scenario.solution_pv_uci or [])
    accepted = set(scenario.accepted_moves or [])
    moves = [move for move in moves_uci if move]
    first = moves[0] if moves else None
    board = chess.Board(scenario.fen)

    if reveal:
        result = AttemptResult(
            correct=False,
            accepted=bool(first),
            feedback="Solution revealed. Replay it once slowly.",
            done=True,
            solution_pv=solution,
            next_opponent_move=None,
        )
        return _with_srs(session, scenario, result)

    correct = bool(first and first in accepted and _legal(board, first))
    done = False
    next_move: str | None = None
    # The move that actually broke the line, with the position before it. This
    # must be the failing move, not always the first one: a correct first move
    # followed by a wrong continuation used to blame the first move.
    wrong: tuple[str, str] | None = (
        (scenario.fen, first) if first is not None and not correct else None
    )
    if correct:
        assert first is not None
        if first != solution[0]:
            # Alternative accepted move: the stored PV is for another branch.
            done = True
        else:
            replay = board.copy()
            for index, move in enumerate(moves):
                expected = solution[2 * index] if 2 * index < len(solution) else None
                if expected is None or move != expected:
                    correct = False
                    wrong = (replay.fen(), move)
                    break
                replay.push(chess.Move.from_uci(move))
                reply_index = 2 * index + 1
                if reply_index < len(solution):
                    reply = solution[reply_index]
                    if _legal(replay, reply):
                        replay.push(chess.Move.from_uci(reply))
            if correct:
                done = 2 * len(moves) >= len(solution)
                next_index = 2 * len(moves) - 1
                if 0 <= next_index < len(solution):
                    next_move = solution[next_index]

    feedback = _feedback(scenario, first, wrong, correct, done, accepted)
    result = AttemptResult(
        correct=correct,
        accepted=bool(first),
        feedback=feedback,
        next_opponent_move=next_move if correct else None,
        done=done,
        solution_pv=solution if (correct and done) else None,
    )
    return _with_srs(session, scenario, result)


def _with_srs(session: Session, scenario: ScenarioRow, result: AttemptResult) -> AttemptResult:
    box = next_box(previous_box(session, scenario), result.correct)
    return result.model_copy(update={"box": box, "due_at": due_at(box).isoformat()})


def _feedback(
    scenario: ScenarioRow,
    first: str | None,
    wrong: tuple[str, str] | None,
    correct: bool,
    done: bool,
    accepted: set[str],
) -> str:
    if first is None:
        return "Play a move to start."
    if not correct:
        fen, uci = wrong if wrong is not None else (scenario.fen, first)
        san = _san(fen, uci)
        if uci == first and fen == scenario.fen and first not in accepted:
            return f"Not best: {san} is not one of the engine's top moves. Try again."
        return f"Not best: {san} does not follow the engine's main line. Try again."
    if done:
        return "Solved: that is the engine's main line."
    return "Correct: that is one of the engine's top moves."


def _difficulty(draft: Draft, accepted: list[str], solution: list[str], gap: float) -> int:
    """Documented heuristic: rating, alternatives, line length, gap, motif."""

    difficulty = 1
    rating = draft.rating
    if rating is not None and rating >= 1600:
        difficulty += 1
    if len(accepted) > 1:
        difficulty += 1
    if len(solution) >= 4:
        difficulty += 1
    if gap < 20:
        difficulty += 1
    if any(tag in HARD_MOTIFS for tag in draft.theme_tags):
        difficulty += 1
    return max(1, min(5, difficulty))


def _hints(draft: Draft, best_uci: str) -> dict[str, str]:
    motif = next((tag for tag in draft.theme_tags if tag in MOTIF_HINTS), None)
    level1 = MOTIF_HINTS.get(
        motif or "",
        f"Look for the {motif.replace('_', ' ') if motif else 'best'} idea.",
    )
    if "opening_deviation" in draft.theme_tags:
        context = draft.context or {}
        opening = context.get("opening")
        eco = context.get("eco")
        if opening:
            suffix = f" ({eco})" if eco else ""
            level1 = f"Recall the {opening}{suffix} main line and the plan behind it."
        elif eco:
            level1 = f"Recall the {eco} main line and the plan behind it."
    piece = chess.Board(draft.fen).piece_at(chess.parse_square(best_uci[:2]))
    name = chess.piece_name(piece.piece_type) if piece is not None else "piece"
    return {"level1": level1, "level2": f"Move the {name} from {best_uci[:2]}."}


def _legal(board: chess.Board, uci: str) -> bool:
    try:
        return chess.Move.from_uci(uci) in board.legal_moves
    except ValueError:
        return False


def _replayable_pv(board: chess.Board, pv: list[str]) -> list[str]:
    copy = board.copy()
    out: list[str] = []
    for uci in pv[:MAX_PV_PLIES]:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            break
        if move not in copy.legal_moves:
            break
        out.append(uci)
        copy.push(move)
    return out


def _san(fen: str, uci: str) -> str:
    try:
        board = chess.Board(fen)
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            return uci
        return board.san(move)
    except ValueError:
        return uci


__all__ = ["Draft", "Validated", "evaluate_attempt", "validate"]
