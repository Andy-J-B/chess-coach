"""FEN-keyed engine evaluation cache (docs/02 §2.3)."""

from __future__ import annotations

import logging

import chess
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.analysis.engine_pool import EngineLike
from app.core.chess_utils import fen_key
from app.core.config import AnalysisConfig, settings
from app.core.timing import incr, timed
from app.core.types import EngineLine, EvalScore
from app.db.models import PositionEval

logger = logging.getLogger(__name__)


class EvalCache:
    def __init__(
        self,
        session: Session,
        engine: EngineLike,
        *,
        depth: int | None = None,
        multipv: int = 2,
        engine_version: str | None = None,
        config: AnalysisConfig | None = None,
        label: str = "analysis",
    ) -> None:
        self.session = session
        self.engine = engine
        self.config = config or settings.analysis
        self.depth = depth or self.config.depth
        self.multipv = multipv
        self.label = label
        self.engine_version: str = str(engine_version or getattr(engine, "version", "unknown"))
        self.hits = 0
        self.misses = 0
        self.engine_calls = 0

    def get_or_compute(
        self, fens: list[str], depth: int | None = None
    ) -> dict[str, list[EngineLine]]:
        depth = depth or self.depth
        unique: dict[str, str] = {}
        for fen in fens:
            unique.setdefault(fen_key(fen), fen)
        if not unique:
            return {}

        incr(f"{self.label}.cache_positions", len(unique))
        with timed(f"{self.label}.cache_load"):
            result = self._load_cached(list(unique), depth)
        self.hits += len(result)
        incr(f"{self.label}.cache_hits", len(result))

        misses = {key: fen for key, fen in unique.items() if key not in result}
        self.misses += len(misses)
        incr(f"{self.label}.cache_misses", len(misses))
        if not misses:
            return result

        to_compute: list[tuple[str, str]] = []
        for key, fen in misses.items():
            board = chess.Board(fen)
            if board.is_game_over(claim_draw=False):
                result[key] = _terminal_lines(board)
            else:
                to_compute.append((key, fen))
        incr(f"{self.label}.terminal_positions", len(misses) - len(to_compute))

        if to_compute:
            self.engine_calls += len(to_compute)
            incr(f"{self.label}.engine_positions", len(to_compute))
            requests = [(fen, depth, self.multipv) for _, fen in to_compute]
            with timed(f"{self.label}.engine"):
                if hasattr(self.engine, "analyse_many"):
                    batches = self.engine.analyse_many(requests)  # type: ignore[attr-defined]
                else:
                    batches = [
                        self.engine.analyse(fen, depth, self.multipv) for fen, depth, _ in requests
                    ]
            for (key, _fen), lines in zip(to_compute, batches, strict=True):
                result[key] = lines or [EngineLine(rank=1, score=EvalScore(cp=0), pv_uci=[])]

        new_rows = [
            _row(key, self.engine_version, depth, self.multipv, lines)
            for key, lines in result.items()
            if key in misses
        ]
        incr(f"{self.label}.cache_stored", len(new_rows))
        if new_rows:
            with timed(f"{self.label}.cache_store"):
                stmt = insert(PositionEval).values(new_rows)
                stmt = stmt.on_conflict_do_nothing(
                    index_elements=["fen_key", "engine_version", "depth", "multipv"]
                )
                self.session.execute(stmt)
                self.session.flush()
        return result

    def _load_cached(self, keys: list[str], depth: int) -> dict[str, list[EngineLine]]:
        stmt = select(PositionEval).where(
            PositionEval.fen_key.in_(keys),
            PositionEval.engine_version == self.engine_version,
            PositionEval.multipv == self.multipv,
        )
        if self.config.allow_deeper_cache:
            stmt = stmt.where(PositionEval.depth >= depth)
        else:
            stmt = stmt.where(PositionEval.depth == depth)
        rows = list(self.session.scalars(stmt))
        if self.config.allow_deeper_cache:
            grouped: dict[str, list[PositionEval]] = {}
            for row in rows:
                grouped.setdefault(row.fen_key, []).append(row)
            chosen = {
                key: min(items, key=lambda r: r.depth).lines for key, items in grouped.items()
            }
        else:
            chosen = {row.fen_key: row.lines for row in rows}
        return {
            key: [
                EngineLine(
                    rank=int(line.get("rank", idx + 1)),
                    score=EvalScore(
                        cp=int(line.get("score", {}).get("cp", 0)),
                        mate=line.get("score", {}).get("mate"),
                    ),
                    pv_uci=list(line.get("pv_uci", [])),
                )
                for idx, line in enumerate(lines)
            ]
            for key, lines in chosen.items()
        }


def _terminal_lines(board: chess.Board) -> list[EngineLine]:
    if board.is_checkmate():
        # Side to move is mated. White POV cp is negative iff White is mated.
        cp = -10000 if board.turn == chess.WHITE else 10000
        return [EngineLine(rank=1, score=EvalScore(cp=cp, mate=0), pv_uci=[])]
    return [EngineLine(rank=1, score=EvalScore(cp=0), pv_uci=[])]


def _row(
    key: str, engine_version: str, depth: int, multipv: int, lines: list[EngineLine]
) -> dict[str, object]:
    return {
        "fen_key": key,
        "engine_version": engine_version,
        "depth": depth,
        "multipv": multipv,
        "lines": [line.model_dump() for line in lines],
    }
