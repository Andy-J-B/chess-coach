import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from app.db.models import Base
from sqlalchemy import create_engine


@pytest.mark.integration
def test_models_match_migrations():
    """Apply migrations, then assert autogenerate sees no drift."""

    from tests.conftest import _ensure_database, _test_database_url

    url = _test_database_url()
    _ensure_database(url)
    engine = create_engine(url, future=True)
    from alembic import command
    from alembic.config import Config

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        diff = compare_metadata(context, Base.metadata)
    assert diff == [], f"Detected model/migration drift: {diff}"
    engine.dispose()
