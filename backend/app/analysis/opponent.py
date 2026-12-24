"""Approximate-strength opponent move selection (docs/19).

Stockfish remains the evaluator and every candidate is a legal engine move. The
policy only decides how often to accept a weaker candidate at a target playing
strength. Selection is seeded so an HTTP retry for the same position and game
cannot produce a different reply, and no game state is stored on the server.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass

import chess

from app.core.errors import EngineUnavailable
from app.core.types import EngineLine, EvalScore
from app.core.winprob import win_pct_from_score

POLICY_VERSION = "elo-softmax-v1"
MIN_TARGET_ELO = 400
MAX_TARGET_ELO = 3000


@dataclass(frozen=True)
class OpponentChoice:
    move: chess.Move
    target_elo: int
    policy_version: str


def candidate_width(target_elo: int) -> int:
    """Number of evaluated root moves; weak levels need a wider error pool."""

    target = _clamp_target(target_elo)
    strength = (target - MIN_TARGET_ELO) / (MAX_TARGET_ELO - MIN_TARGET_ELO)
    return max(4, min(20, round(20 - 16 * strength)))


def win_loss_temperature(target_elo: int) -> float:
    """Win-percentage temperature. Higher values permit more frequent mistakes."""

    target = _clamp_target(target_elo)
    weakness = (MAX_TARGET_ELO - target) / (MAX_TARGET_ELO - MIN_TARGET_ELO)
    return 0.15 + 9.85 * math.pow(weakness, 1.7)


def select_opponent_move(
    board: chess.Board,
    lines: list[EngineLine],
    target_elo: int,
    seed: str,
) -> OpponentChoice:
    """Choose a legal evaluated candidate using a seeded target-strength policy."""

    if board.is_game_over():
        raise EngineUnavailable("Position is already over")
    candidates = _legal_candidates(board, lines)
    if not candidates:
        raise EngineUnavailable("Stockfish returned no playable move for this position")

    target = _clamp_target(target_elo)
    mover = board.turn
    scored = [(move, win_pct_from_score(score, mover)) for move, score in candidates]
    best = max(win for _, win in scored)
    temperature = win_loss_temperature(target)
    weights = [math.exp(-max(0.0, best - win) / temperature) for _, win in scored]
    rng = random.Random(_seed_value(seed, board.fen(), target))
    threshold = rng.random() * sum(weights)
    cumulative = 0.0
    chosen = scored[0][0]
    for (move, _), weight in zip(scored, weights, strict=True):
        cumulative += weight
        if threshold <= cumulative:
            chosen = move
            break
    else:
        chosen = scored[-1][0]

    return OpponentChoice(move=chosen, target_elo=target, policy_version=POLICY_VERSION)


def _legal_candidates(
    board: chess.Board, lines: list[EngineLine]
) -> list[tuple[chess.Move, EvalScore]]:
    ranked = sorted(lines, key=lambda line: line.rank)
    seen: set[chess.Move] = set()
    result: list[tuple[chess.Move, EvalScore]] = []
    for line in ranked:
        if not line.pv_uci:
            continue
        try:
            move = chess.Move.from_uci(line.pv_uci[0])
        except ValueError:
            continue
        if move in seen or move not in board.legal_moves:
            continue
        seen.add(move)
        result.append((move, line.score))
    return result


def _seed_value(seed: str, fen: str, target_elo: int) -> int:
    material = f"{POLICY_VERSION}|{seed}|{fen}|{target_elo}".encode()
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def _clamp_target(target_elo: int) -> int:
    return max(MIN_TARGET_ELO, min(MAX_TARGET_ELO, target_elo))


__all__ = [
    "MAX_TARGET_ELO",
    "MIN_TARGET_ELO",
    "POLICY_VERSION",
    "OpponentChoice",
    "candidate_width",
    "select_opponent_move",
    "win_loss_temperature",
]
