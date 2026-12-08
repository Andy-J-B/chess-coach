"""Immutable row snapshots passed to the pure scoring functions (docs/04)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Game, GameStats, Move


@dataclass(frozen=True)
class TagRow:
    tag: str
    role: str


@dataclass(frozen=True)
class MoveRow:
    id: int
    game_id: int
    ply: int
    color: str
    is_user_move: bool
    classification: str | None
    accuracy: float | None
    phase: str | None
    win_before: float | None
    win_after: float | None
    win_loss: float | None
    eval_before_cp: int | None
    eval_after_cp: int | None
    second_best_cp: int | None
    time_spent_ms: int | None
    tags: tuple[TagRow, ...] = ()


@dataclass(frozen=True)
class GameRow:
    id: int
    user_color: str
    user_rating: int | None
    opponent_rating: int | None
    result: str | None
    termination: str | None
    time_class: str | None
    accuracy_white: float | None
    accuracy_black: float | None
    opening_eval_ply20_user_pov: int | None
    time_trouble_entered_ply: int | None
    final_phase: str | None
    endgame_type: str | None

    @property
    def accuracy_user(self) -> float | None:
        return self.accuracy_white if self.user_color == "white" else self.accuracy_black


@dataclass(frozen=True)
class Window:
    games: tuple[GameRow, ...]
    moves: tuple[MoveRow, ...]

    @property
    def game_ids(self) -> set[int]:
        return {game.id for game in self.games}

    def user_moves(self) -> list[MoveRow]:
        return [move for move in self.moves if move.is_user_move]

    def moves_for(self, game_id: int) -> list[MoveRow]:
        return [move for move in self.moves if move.game_id == game_id]


def load_window(
    session: Session,
    user_id: int,
    scope: str = "all",
    limit: int = 50,
    offset: int = 0,
) -> Window:
    """Load a window of games plus their moves/tags/stats as immutable rows."""

    stmt = select(Game).where(Game.user_id == user_id)
    if scope != "all":
        stmt = stmt.where(Game.time_class == scope)
    stmt = stmt.order_by(Game.end_time.desc().nulls_last(), Game.id.desc())
    games = list(session.scalars(stmt.offset(offset).limit(limit)))
    if not games:
        return Window(games=(), moves=())

    game_ids = [game.id for game in games]
    stats = {
        stat.game_id: stat
        for stat in session.scalars(select(GameStats).where(GameStats.game_id.in_(game_ids)))
    }
    moves = list(
        session.scalars(
            select(Move)
            .where(Move.game_id.in_(game_ids))
            .options(selectinload(Move.tags))
            .order_by(Move.game_id, Move.ply)
        )
    )

    game_rows = tuple(_game_row(game, stats.get(game.id)) for game in games)
    move_rows = tuple(_move_row(move) for move in moves)
    return Window(games=game_rows, moves=move_rows)


def flip_window(window: Window) -> Window:
    """Return the same window from the opponent's perspective.

    Used for the opponent-relative baseline: the opponent's moves become
    "user" moves, results and rating are mirrored, and White-POV evaluations
    are negated.
    """

    games = tuple(_flip_game(game) for game in window.games)
    moves = tuple(
        replace(
            move,
            is_user_move=not move.is_user_move,
            win_before=_flip_win(move.win_before),
            win_after=_flip_win(move.win_after),
        )
        for move in window.moves
    )
    return Window(games=games, moves=moves)


def _flip_game(game: GameRow) -> GameRow:
    return replace(
        game,
        user_color="black" if game.user_color == "white" else "white",
        user_rating=game.opponent_rating,
        opponent_rating=game.user_rating,
        result=_flip_result(game.result),
        opening_eval_ply20_user_pov=(
            None if game.opening_eval_ply20_user_pov is None else -game.opening_eval_ply20_user_pov
        ),
        time_trouble_entered_ply=None,
    )


def _flip_result(result: str | None) -> str | None:
    if result == "win":
        return "loss"
    if result == "loss":
        return "win"
    return result


def _flip_win(value: float | None) -> float | None:
    return None if value is None else 100.0 - value


def _game_row(game: Game, stats: GameStats | None) -> GameRow:
    return GameRow(
        id=game.id,
        user_color=game.user_color,
        user_rating=game.white_rating if game.user_color == "white" else game.black_rating,
        opponent_rating=game.black_rating if game.user_color == "white" else game.white_rating,
        result=game.user_result,
        termination=game.termination,
        time_class=game.time_class,
        accuracy_white=stats.accuracy_white if stats else None,
        accuracy_black=stats.accuracy_black if stats else None,
        opening_eval_ply20_user_pov=(
            stats.opening_eval_ply20_user_pov if stats is not None else None
        ),
        time_trouble_entered_ply=stats.time_trouble_entered_ply if stats else None,
        final_phase=stats.final_phase if stats else None,
        endgame_type=stats.endgame_type if stats else None,
    )


def _move_row(move: Move) -> MoveRow:
    return MoveRow(
        id=move.id,
        game_id=move.game_id,
        ply=move.ply,
        color=move.color,
        is_user_move=move.is_user_move,
        classification=move.classification,
        accuracy=move.accuracy,
        phase=move.phase,
        win_before=move.win_before,
        win_after=move.win_after,
        win_loss=move.win_loss,
        eval_before_cp=move.eval_before_cp,
        eval_after_cp=move.eval_after_cp,
        second_best_cp=move.second_best_cp,
        time_spent_ms=move.time_spent_ms,
        tags=tuple(TagRow(tag=tag.tag, role=tag.role) for tag in move.tags),
    )
