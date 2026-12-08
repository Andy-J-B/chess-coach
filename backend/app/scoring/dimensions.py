"""Raw metric computation per skill dimension (docs/04 §dimensions).

Every function is pure: it receives a :class:`~app.scoring.rows.Window` and
returns a ``dict[str, float]`` of named metrics. No database access here.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from statistics import fmean

from app.scoring.rows import GameRow, MoveRow, Window

TACTICAL_GAP_CP = 150  # ≈15 win% near equality, docs/04 tactics row
CONVERSION_WIN = 70.0
HOLD_MIN_WIN = 15.0
HOLD_MAX_WIN = 35.0
COMPLEX_MIN_WIN = 35.0
COMPLEX_MAX_WIN = 65.0
SIMPLE_WIN = 85.0


def tactics_metrics(window: Window) -> dict[str, float]:
    moves = window.user_moves()
    total = len(moves)
    blunders = sum(1 for move in moves if move.classification == "blunder")
    hung = sum(
        1
        for move in moves
        if any(tag.tag == "hung_piece" and tag.role == "mistake_cause" for tag in move.tags)
    )

    opportunities = 0
    successes = 0
    for move in moves:
        if move.eval_before_cp is None or move.second_best_cp is None:
            continue
        sign = 1 if move.color == "white" else -1
        gap = sign * move.eval_before_cp - sign * move.second_best_cp
        if gap < TACTICAL_GAP_CP:
            continue
        opportunities += 1
        if (move.win_loss or 0.0) <= 5.0:
            successes += 1

    return {
        "blunder_rate": _per_100(blunders, total),
        "hung_piece_rate": _per_100(hung, total),
        "opportunity_conversion": (successes / opportunities) if opportunities else 0.0,
        "tactic_opportunities": float(opportunities),
        "user_moves": float(total),
    }


def opening_metrics(window: Window) -> dict[str, float]:
    opening_moves = [
        move
        for move in window.user_moves()
        if move.phase == "opening" and move.accuracy is not None
    ]
    evals = [
        max(-500, min(500, game.opening_eval_ply20_user_pov))
        for game in window.games
        if game.opening_eval_ply20_user_pov is not None
    ]
    deviation_games = 0
    for game in window.games:
        if any(
            tag.tag == "opening_deviation"
            for move in window.moves_for(game.id)
            if move.is_user_move
            for tag in move.tags
        ):
            deviation_games += 1

    return {
        "accuracy": _mean([move.accuracy for move in opening_moves]),
        "eval_ply20": _mean(evals),
        "deviation_rate": (deviation_games / len(window.games)) if window.games else 0.0,
        "opening_moves": float(len(opening_moves)),
    }


def endgame_metrics(window: Window) -> dict[str, float]:
    endgame_moves = [
        move
        for move in window.user_moves()
        if move.phase == "endgame" and move.accuracy is not None
    ]
    endgame_games = [game for game in window.games if _reaches_endgame(window, game)]
    conversion_games: list[GameRow] = []
    hold_games: list[GameRow] = []
    for game in endgame_games:
        start_win = _endgame_start_win(window, game.id)
        if start_win is None:
            continue
        if start_win >= CONVERSION_WIN:
            conversion_games.append(game)
        elif HOLD_MIN_WIN <= start_win <= HOLD_MAX_WIN:
            hold_games.append(game)

    return {
        "accuracy": _mean([move.accuracy for move in endgame_moves]),
        "conversion_rate": _rate(conversion_games, lambda game: game.result == "win"),
        "hold_rate": _rate(hold_games, lambda game: game.result != "loss"),
        "conversion_games": float(len(conversion_games)),
        "hold_games": float(len(hold_games)),
        "endgame_games": float(len(endgame_games)),
        "endgame_moves": float(len(endgame_moves)),
    }


def time_metrics(window: Window) -> dict[str, float]:
    games = window.games
    total = len(games)
    trouble_games = [game for game in games if game.time_trouble_entered_ply is not None]

    trouble_moves: list[MoveRow] = []
    outside_moves: list[MoveRow] = []
    for move in window.user_moves():
        game = next((item for item in games if item.id == move.game_id), None)
        entered = game.time_trouble_entered_ply if game is not None else None
        if entered is not None and move.ply >= entered:
            trouble_moves.append(move)
        else:
            outside_moves.append(move)

    timeout_losses = 0
    for game in games:
        if game.result != "loss" or game.termination != "timeout":
            continue
        best_win = max(
            (move.win_before or 0.0 for move in window.moves_for(game.id) if move.is_user_move),
            default=0.0,
        )
        if best_win >= 50.0:
            timeout_losses += 1

    complex_times = [
        move.time_spent_ms
        for move in window.user_moves()
        if move.time_spent_ms is not None
        and move.win_before is not None
        and COMPLEX_MIN_WIN <= move.win_before <= COMPLEX_MAX_WIN
    ]
    simple_times = [
        move.time_spent_ms
        for move in window.user_moves()
        if move.time_spent_ms is not None
        and move.win_before is not None
        and (move.win_before >= SIMPLE_WIN or move.win_before <= 100.0 - SIMPLE_WIN)
    ]

    return {
        "trouble_fraction": (len(trouble_games) / total) if total else 0.0,
        "trouble_blunder_rate": _per_100(
            sum(1 for move in trouble_moves if move.classification == "blunder"),
            len(trouble_moves),
        ),
        "outside_blunder_rate": _per_100(
            sum(1 for move in outside_moves if move.classification == "blunder"),
            len(outside_moves),
        ),
        "timeout_loss_rate": (timeout_losses / total) if total else 0.0,
        "complex_time_s": (_mean(complex_times) / 1000.0) if complex_times else 0.0,
        "simple_time_s": (_mean(simple_times) / 1000.0) if simple_times else 0.0,
        "trouble_moves": float(len(trouble_moves)),
        "outside_moves": float(len(outside_moves)),
    }


def overall_accuracy_metrics(window: Window) -> dict[str, float]:
    accuracies = [game.accuracy_user for game in window.games if game.accuracy_user is not None]
    return {
        "accuracy": _mean(accuracies),
        "accuracy_games": float(len(accuracies)),
    }


DIMENSIONS = {
    "tactics": tactics_metrics,
    "opening": opening_metrics,
    "endgame": endgame_metrics,
    "time_management": time_metrics,
    "overall_accuracy": overall_accuracy_metrics,
}

DIMENSION_ORDER = list(DIMENSIONS)


def metrics_for(key: str, window: Window) -> dict[str, float]:
    return DIMENSIONS[key](window)


def _per_100(count: int, total: int) -> float:
    return (100.0 * count / total) if total else 0.0


def _mean(values: Sequence[float | int | None]) -> float:
    numbers = [float(value) for value in values if value is not None]
    return fmean(numbers) if numbers else 0.0


def _rate(games: list[GameRow], predicate: Callable[[GameRow], bool]) -> float:
    return (sum(1 for game in games if predicate(game)) / len(games)) if games else 0.0


def _reaches_endgame(window: Window, game: GameRow) -> bool:
    if game.final_phase == "endgame":
        return True
    return any(move.phase == "endgame" for move in window.moves_for(game.id))


def _endgame_start_win(window: Window, game_id: int) -> float | None:
    for move in window.moves_for(game_id):
        if move.is_user_move and move.phase == "endgame" and move.win_before is not None:
            return move.win_before
    return None
