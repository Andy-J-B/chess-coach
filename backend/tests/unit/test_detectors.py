"""Hand-built positive/negative FEN suites for every tactical detector."""

from __future__ import annotations

from pathlib import Path

import chess
import pytest
import yaml
from app.tagging.detectors import DETECTORS

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "tactics.yaml"
CASES = yaml.safe_load(FIXTURE.read_text())


def _cases(kind: str):
    for detector, suites in CASES.items():
        for index, case in enumerate(suites[kind]):
            yield pytest.param(
                detector,
                case,
                id=f"{detector}-{index}-{case['label']}",
            )


@pytest.mark.parametrize(("detector", "case"), list(_cases("positives")))
def test_detector_positives(detector: str, case: dict) -> None:
    board = chess.Board(case["fen"])
    pv = [chess.Move.from_uci(uci) for uci in case["pv"]]
    hits = DETECTORS[detector](board, pv, board.turn)
    motifs = {hit.motif for hit in hits}
    assert set(case["motifs"]) <= motifs
    for hit in hits:
        assert hit.squares or hit.motif in {"mate_in_n", "double_check"}


@pytest.mark.parametrize(("detector", "case"), list(_cases("negatives")))
def test_detector_negatives(detector: str, case: dict) -> None:
    board = chess.Board(case["fen"])
    pv = [chess.Move.from_uci(uci) for uci in case["pv"]]
    assert DETECTORS[detector](board, pv, board.turn) == []


def test_every_detector_has_five_of_each() -> None:
    assert set(CASES) == set(DETECTORS)
    for name, suites in CASES.items():
        assert len(suites["positives"]) >= 5, name
        assert len(suites["negatives"]) >= 5, name


def test_see_basic() -> None:
    from app.tagging.exchange import see

    board = chess.Board("4k3/8/8/q7/8/8/8/R3K3 w - - 0 1")
    assert see(board, chess.Move.from_uci("a1a5")) == 9

    defended = chess.Board("4k3/8/1p6/p7/8/8/8/R3K3 w - - 0 1")
    assert see(defended, chess.Move.from_uci("a1a5")) < 0
