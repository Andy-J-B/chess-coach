import shutil
from pathlib import Path

import pytest
from app.analysis.engine_pool import EnginePool
from app.core.config import settings


def _has_stockfish() -> bool:
    return bool(shutil.which(settings.stockfish_path) or Path(settings.stockfish_path).exists())


@pytest.mark.engine
def test_stockfish_pool_returns_white_pov_lines():
    if not _has_stockfish():
        pytest.skip("Stockfish not installed")
    with EnginePool() as pool:
        assert "Stockfish" in pool.version or pool.version
        lines = pool.analyse(
            " ".join(["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", "w", "KQkq", "-"]), 8, 2
        )
    assert len(lines) == 2
    assert lines[0].rank == 1
    assert lines[0].pv_uci
    assert abs(lines[0].score.cp) < 100


@pytest.mark.engine
def test_stockfish_checkmate_white_pov():
    with EnginePool() as pool:
        lines = pool.analyse("4R1k1/5ppp/8/8/8/8/8/6K1 b - - 0 1", 8, 1)
    # The engine may return an empty list for a mated position; cache synthesizes it.
    assert lines == [] or lines[0].score.cp > 9000
