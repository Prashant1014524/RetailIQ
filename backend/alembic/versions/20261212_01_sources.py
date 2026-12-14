from pathlib import Path

from alembic import op

revision = "20261212_01"
down_revision = None
ROOT = Path(__file__).resolve().parents[3]


def upgrade():
    for name in ("schema/001_sources.sql", "views/001_powerbi.sql"):
        sql = (ROOT / "sql" / name).read_text(encoding="utf-8")
        for statement in sql.split(";"):
            if statement.strip():
                op.execute(statement)


def downgrade():
    for schema in ("bi", "reviews", "retail", "shopping", "catalog"):
        op.execute(f"DROP SCHEMA {schema} CASCADE")
