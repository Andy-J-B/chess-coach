"""Benchmark Stockfish depth/MultiPV cost and pool scaling.

Usage:
    python -m scripts.bench_engine
    python -m scripts.bench_engine --positions 8 --pool 1,2,4,6
    python -m scripts.bench_engine --depth 16 --multipv 2 --hash 128

Positions are derived by replaying short move sequences from the start, so the
FENs are always legal. Each engine is single-threaded by default: Threads > 1
makes Stockfish search non-deterministic, which the analysis pipeline relies on.
"""

from __future__ import annotations

import argparse
import contextlib
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import chess
import chess.engine
from app.core.config import settings

# Short, legal sequences covering opening, middlegame and endgame pawn structures.
LINES = [
    "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 c2c3 g8f6 d2d3 d7d6 e1g1 e8g8",
    "d2d4 d7d5 c2c4 e7e6 b1c3 g8f6 c4d5 e6d5 e2e3 f8b4 f1d3 e8g8",
    "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6 c1e3 e7e5",
    "e2e4 e7e6 d2d4 d7d5 b1c3 g8f6 c1g5 f8e7 e4e5 f6d7 g5e7 d8e7",
    "d2d4 g8f6 c2c4 g7g6 b1c3 f8g7 e2e4 d7d6 g1f3 e8g8 f1e2 e7e5",
    "c2c4 e7e5 b1c3 g8f6 g2g3 d7d5 c4d5 f6d5 f1g2 d5b6 g1f3 b8c6",
]


@dataclass
class Result:
    pool: int
    positions: int
    wall_s: float
    latencies: list[float]
    nodes: int

    @property
    def per_position_s(self) -> float:
        return self.wall_s / self.positions

    @property
    def throughput(self) -> float:
        return self.positions / self.wall_s

    @property
    def knps(self) -> float:
        return (self.nodes / self.wall_s) / 1000 if self.wall_s else 0.0


def positions(count: int) -> list[str]:
    fens: list[str] = []
    for line in LINES:
        board = chess.Board()
        for uci in line.split():
            board.push_uci(uci)
        fens.append(board.fen())
        if len(fens) >= count:
            break
    if len(fens) < count:
        raise SystemExit(f"only {len(fens)} positions available")
    return fens


def _analyse(
    engine: chess.engine.SimpleEngine, fen: str, depth: int, multipv: int
) -> tuple[float, int]:
    start = time.perf_counter()
    info = engine.analyse(chess.Board(fen), chess.engine.Limit(depth=depth), multipv=multipv)
    elapsed = time.perf_counter() - start
    if isinstance(info, dict):
        info = [info]
    nodes = sum(int(item.get("nodes", 0) or 0) for item in info)
    return elapsed, nodes


def run_pool(
    path: str,
    fens: list[str],
    *,
    pool_size: int,
    depth: int,
    multipv: int,
    threads: int,
    hash_mb: int,
) -> Result:
    engines = [chess.engine.SimpleEngine.popen_uci(path) for _ in range(pool_size)]
    try:
        for engine in engines:
            engine.configure({"Threads": threads, "Hash": hash_mb})
            # Warm up once so NNUE load and first ucinewgame are not measured.
            _analyse(engine, chess.STARTING_FEN, min(depth, 8), multipv)

        def work(item: tuple[int, str]) -> tuple[float, int]:
            index, fen = item
            return _analyse(engines[index % pool_size], fen, depth, multipv)

        started = time.perf_counter()
        with ThreadPoolExecutor(max_workers=pool_size) as executor:
            results = list(executor.map(work, enumerate(fens)))
        wall = time.perf_counter() - started
    finally:
        for engine in engines:
            with contextlib.suppress(Exception):
                engine.quit()
    return Result(
        pool=pool_size,
        positions=len(fens),
        wall_s=wall,
        latencies=[latency for latency, _ in results],
        nodes=sum(nodes for _, nodes in results),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Stockfish cost and pool scaling.")
    parser.add_argument("--path", default=settings.stockfish_path)
    parser.add_argument("--depth", type=int, default=settings.analysis.depth)
    parser.add_argument("--multipv", type=int, default=settings.analysis.multipv)
    parser.add_argument(
        "--threads", type=int, default=1, help="threads per engine (1 keeps determinism)"
    )
    parser.add_argument("--hash", type=int, default=settings.analysis.hash_mb)
    parser.add_argument("--positions", type=int, default=6)
    parser.add_argument("--pool", default=f"1,{settings.analysis.pool_size}")
    args = parser.parse_args()

    fens = positions(args.positions)
    pools = [int(value) for value in args.pool.split(",")]

    engine = chess.engine.SimpleEngine.popen_uci(args.path)
    try:
        name = engine.id.get("name", "unknown")
    finally:
        engine.quit()
    print(
        f"{name}  depth={args.depth} multipv={args.multipv} "
        f"threads/engine={args.threads} hash={args.hash}MB positions={len(fens)}"
    )

    results = [
        run_pool(
            args.path,
            fens,
            pool_size=pool,
            depth=args.depth,
            multipv=args.multipv,
            threads=args.threads,
            hash_mb=args.hash,
        )
        for pool in pools
    ]

    baseline = results[0].throughput
    print(
        f"\n{'pool':>4}  {'wall':>8}  {'per pos':>8}  {'pos/s':>7}  {'speedup':>7}  {'kNPS':>6}  {'median ms':>9}"
    )
    for result in results:
        print(
            f"{result.pool:>4}  {result.wall_s:>7.2f}s  {result.per_position_s:>7.3f}s  "
            f"{result.throughput:>7.2f}  {result.throughput / baseline:>6.2f}x  "
            f"{result.knps:>6.0f}  {statistics.median(result.latencies) * 1000:>8.0f}"
        )
    print(
        "\nper pos = wall time per analysed position with this pool size; "
        "speedup is relative to the smallest pool."
    )


if __name__ == "__main__":
    main()
