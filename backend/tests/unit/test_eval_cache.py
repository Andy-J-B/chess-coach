import chess
import pytest
from app.analysis.eval_cache import EvalCache
from app.core.timing import Timings, collect
from app.core.types import EngineLine, EvalScore


class FakeEngine:
    version = "Fakefish 1.0"

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.score = 20

    def analyse(self, fen: str, depth: int, multipv: int) -> list[EngineLine]:
        self.calls.append(fen)
        board = chess.Board(fen)
        moves = [m.uci() for m in list(board.legal_moves)[:multipv]]
        return [
            EngineLine(rank=i + 1, score=EvalScore(cp=self.score + i), pv_uci=[uci] if uci else [])
            for i, uci in enumerate(moves)
        ]


@pytest.mark.integration
def test_cache_hits_on_second_call(db):
    engine = FakeEngine()
    cache = EvalCache(db, engine, depth=12, engine_version=engine.version)
    fens = [
        " ".join(chess.STARTING_FEN.split()[:4]) + " 0 1",
        " ".join(chess.STARTING_FEN.split()[:4]) + " 0 2",
    ]
    first = cache.get_or_compute(fens)
    assert len(first) == 1  # same fen_key
    assert engine.calls == [chess.STARTING_FEN]

    second = cache.get_or_compute(fens)
    assert second.keys() == first.keys()
    assert engine.calls == [chess.STARTING_FEN]
    assert cache.hits == 1


@pytest.mark.integration
def test_terminal_positions_are_synthesized(db):
    engine = FakeEngine()
    cache = EvalCache(db, engine, depth=12, engine_version=engine.version)
    checkmate_fen = "4R1k1/5ppp/8/8/8/8/8/6K1 b - - 0 1"
    result = cache.get_or_compute([checkmate_fen])
    lines = result[next(iter(result))]
    assert lines[0].score.mate == 0
    assert lines[0].score.cp == 10000  # White delivered mate
    assert engine.calls == []


@pytest.mark.integration
def test_deeper_cache_can_satisfy_shallower(db):
    engine = FakeEngine()
    cache = EvalCache(db, engine, depth=16, engine_version=engine.version)
    cache.get_or_compute([chess.STARTING_FEN])
    assert len(engine.calls) == 1

    from app.core.config import AnalysisConfig

    deeper = EvalCache(
        db,
        engine,
        depth=10,
        engine_version=engine.version,
        config=AnalysisConfig(allow_deeper_cache=True),
    )
    deeper.get_or_compute([chess.STARTING_FEN])
    assert len(engine.calls) == 1


@pytest.mark.integration
def test_cache_records_engine_and_db_timings(db):
    engine = FakeEngine()
    cache = EvalCache(db, engine, depth=12, engine_version=engine.version, label="analysis")
    timings = Timings()
    with collect(timings):
        cache.get_or_compute([chess.STARTING_FEN])

    recorded = timings.as_dict()
    assert recorded["counts"]["analysis.cache_positions"] == 1
    assert recorded["counts"]["analysis.cache_misses"] == 1
    assert recorded["counts"]["analysis.engine_positions"] == 1
    assert recorded["counts"]["analysis.cache_stored"] == 1
    assert "analysis.cache_load" in recorded["durations_s"]
    assert "analysis.engine" in recorded["durations_s"]
    assert "analysis.cache_store" in recorded["durations_s"]
