"""Regenerate `tests/fixtures/openapi.json` (docs/07 §C).

Run after any intentional API change:

    python -m scripts.update_openapi_snapshot
"""

from __future__ import annotations

import json
from pathlib import Path

from app.api.main import app


def main() -> None:
    target = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "openapi.json"
    target.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
