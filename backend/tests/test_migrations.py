from urllib.parse import urlparse

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from app.db.models import Base
from sqlalchemy import create_engine, text


def _migration_database_url() -> str:
    """A dedicated database so this test never shares `chess_test`'s schema.

    Other tests build the schema with ``Base.metadata.create_all``; replaying
    migrations in the same database would then fail on existing tables.
    """

    from tests.conftest import _ensure_database, _test_database_url

    parsed = urlparse(_test_database_url())
    url = parsed._replace(path=f"{parsed.path}_migrations").geturl()
    _ensure_database(url)
    return url


@pytest.mark.integration
def test_models_match_migrations():
    """Apply migrations from an empty schema, then assert autogenerate sees no drift."""

    from alembic import command
    from alembic.config import Config

    url = _migration_database_url()
    engine = create_engine(url, future=True)

    # Always start from a clean schema, whether the database is new or left over
    # from an earlier run.
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")

    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        diff = compare_metadata(context, Base.metadata)
    assert diff == [], f"Detected model/migration drift: {diff}"
    engine.dispose()
