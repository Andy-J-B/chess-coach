"""Generate the approximate scoring baseline table (docs/04).

The values are *estimates*, not population data. They are derived from public
Chess.com/Lichess accuracy descriptions and rounded so the UI can label them
honestly as approximate. Re-run this script only when the table shape changes:

    python -m scripts.build_scoring_baselines
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "app" / "scoring" / "baselines.json"

BANDS = [
    ("600-799", 700),
    ("800-999", 900),
    ("1000-1199", 1100),
    ("1200-1399", 1300),
    ("1400-1599", 1500),
    ("1600-1799", 1700),
    ("1800-1999", 1900),
    ("2000+", 2100),
]

TIME_CLASSES = {
    # bad_scale multiplies leak metrics; good_delta is added to quality metrics.
    "all": {"bad_scale": 1.0, "good_delta": 0.0, "trouble_delta": 0.0, "timeout_delta": 0.0},
    "bullet": {"bad_scale": 1.18, "good_delta": -3.0, "trouble_delta": 0.15, "timeout_delta": 0.03},
    "blitz": {"bad_scale": 1.0, "good_delta": 0.0, "trouble_delta": 0.0, "timeout_delta": 0.0},
    "rapid": {"bad_scale": 0.9, "good_delta": 2.0, "trouble_delta": -0.1, "timeout_delta": -0.01},
}


def _round(value: float) -> float:
    return round(value, 3)


def build() -> dict:
    bands: dict[str, dict] = {}
    for label, center in BANDS:
        delta = center - 1500
        bad = 1.0 - delta / 1800  # 1500 -> 1.0, 2100 -> 0.667, 700 -> 1.444
        good = delta * 0.022
        classes: dict[str, dict] = {}
        for time_class, adjust in TIME_CLASSES.items():
            bad_scale = bad * adjust["bad_scale"]
            good_delta = good + adjust["good_delta"]
            classes[time_class] = {
                "tactics": {
                    "blunder_rate": _round(9.0 * bad_scale),
                    "hung_piece_rate": _round(3.5 * bad_scale),
                    "opportunity_conversion": _round(
                        max(0.05, min(0.95, 0.55 + good_delta * 0.006))
                    ),
                },
                "opening": {
                    "accuracy": _round(82.0 + good_delta),
                    "eval_ply20": _round(delta * 0.25),
                    "deviation_rate": _round(max(0.05, min(0.9, 0.35 - delta * 0.0006))),
                },
                "endgame": {
                    "accuracy": _round(78.0 + good_delta),
                    "conversion_rate": _round(max(0.1, min(0.95, 0.55 + good_delta * 0.008))),
                    "hold_rate": _round(max(0.1, min(0.95, 0.6 + good_delta * 0.006))),
                },
                "time_management": {
                    "trouble_fraction": _round(
                        max(0.05, min(0.9, 0.45 - delta * 0.0004 + adjust["trouble_delta"]))
                    ),
                    "trouble_blunder_rate": _round(16.0 * bad_scale),
                    "timeout_loss_rate": _round(
                        max(0.0, min(0.4, 0.05 - delta * 0.0002 + adjust["timeout_delta"]))
                    ),
                },
                "overall_accuracy": {
                    "accuracy": _round(78.0 + good_delta),
                },
            }
        bands[label] = classes
    return {
        "version": 1,
        "source": (
            "Approximate rating-band expectations derived from public "
            "Chess.com/Lichess accuracy descriptions; not population data."
        ),
        "estimated": True,
        "notes": (
            "Metrics are raw inputs, not scores. Scores are produced by the same "
            "piecewise-linear mappings used for real data (see app/scoring/README.md)."
        ),
        "bands": bands,
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
