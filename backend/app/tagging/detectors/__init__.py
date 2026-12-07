"""Detector registry."""

from __future__ import annotations

import chess

from app.tagging.detectors.back_rank import detect as detect_back_rank
from app.tagging.detectors.discovered import detect as detect_discovered
from app.tagging.detectors.fork import detect as detect_fork
from app.tagging.detectors.hanging import detect as detect_hanging
from app.tagging.detectors.hanging import detect_capture
from app.tagging.detectors.mate import detect as detect_mate
from app.tagging.detectors.pin import detect as detect_pin
from app.tagging.detectors.skewer import detect as detect_skewer
from app.tagging.detectors.trapped import detect as detect_trapped
from app.tagging.exchange import MotifHit

DETECTORS = {
    "fork": detect_fork,
    "pin": detect_pin,
    "skewer": detect_skewer,
    "discovered_attack": detect_discovered,
    "back_rank": detect_back_rank,
    "mate_in_n": detect_mate,
    "hanging_piece": detect_hanging,
    "trapped_piece": detect_trapped,
    "capture_free_material": detect_capture,
}


def detect_all(board: chess.Board, pv: list[chess.Move], mover: chess.Color) -> list[MotifHit]:
    hits: list[MotifHit] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    for detector in DETECTORS.values():
        try:
            found = detector(board, pv, mover)
        except Exception:  # a malformed/illegal PV must not break tagging
            continue
        for hit in found:
            key = (hit.motif, tuple(hit.squares))
            if key not in seen:
                seen.add(key)
                hits.append(hit)
    return hits
