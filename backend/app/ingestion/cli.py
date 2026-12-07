"""Manual ingestion CLI: `python -m app.ingestion.cli USERNAME --max-games 20`."""

from __future__ import annotations

import argparse
import asyncio
import json

from app.db.session import session_scope
from app.ingestion.service import ingest_recent


async def _run(username: str, max_games: int, max_months: int) -> None:
    with session_scope() as session:
        result = await ingest_recent(session, username, max_games=max_games, max_months=max_months)
        print(
            json.dumps(
                {
                    "new_game_ids": result.new_game_ids,
                    "games_fetched": result.games_fetched,
                    "months_scanned": result.months_scanned,
                    "not_modified_months": result.not_modified_months,
                    "skipped": result.skipped,
                    "skip_reasons": result.skip_reasons,
                    "errors": result.errors,
                },
                indent=2,
            )
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest recent Chess.com games")
    parser.add_argument("username")
    parser.add_argument("--max-games", type=int, default=20)
    parser.add_argument("--max-months", type=int, default=3)
    args = parser.parse_args()
    asyncio.run(_run(args.username, args.max_games, args.max_months))


if __name__ == "__main__":
    main()
