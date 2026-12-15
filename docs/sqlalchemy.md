Yes. You can inspect the database either through psql or through SQLAlchemy.

1. Quickest: psql through Docker
   docker compose exec db psql -U chess -d chess
   Then inside psql:
   -- list tables
   \dt

-- table details
\d+ coach_explanations

-- recent coach rows
SELECT id, provider, model, used_fallback, validated, created_at
FROM coach_explanations
ORDER BY id DESC
LIMIT 10;

-- counts by provider
SELECT provider, model, count(_)
FROM coach_explanations
GROUP BY provider, model
ORDER BY count(_) DESC;
Exit with \q.
If you have psql installed locally:
psql "postgresql://chess:chess@localhost:5433/chess"
(Adjust the user/password/database if your DATABASE_URL differs.) 2. Through SQLAlchemy
From backend/:
cd backend
.venv/bin/python
Then:
from sqlalchemy import inspect, select, func

from app.db.session import engine, session_scope
from app.db.models import CoachExplanationRow

# Actual tables in the database

print(inspect(engine).get_table_names())

# Columns on a table

print(inspect(engine).get_columns("coach_explanations"))

with session_scope() as session:
print("rows:", session.scalar(select(func.count()).select_from(CoachExplanationRow)))

    rows = session.scalars(
        select(CoachExplanationRow)
        .order_by(CoachExplanationRow.id.desc())
        .limit(5)
    ).all()

    for row in rows:
        print(row.id, row.provider, row.model, row.used_fallback)

3. Tables defined by the ORM
   This does not need a database connection:
   cd backend
   .venv/bin/python -c "from app.db.models import Base; print('\n'.join(sorted(Base.metadata.tables)))"
   Current models:
   archive_cache
   coach_explanations
   game_stats
   games
   jobs
   move_tags
   moves
   position_evals
   scenario_attempts
   scenarios
   skill_scores
   users
   weakness_profiles
4. Check migration state
   cd backend
   .venv/bin/alembic current
   .venv/bin/alembic history
   If coach_explanations.provider is missing, run:
   make migrate
   If you want, I can add permanent make db-shell and make db-tables targets so you don’t have to type the Docker/psql commands each time.
