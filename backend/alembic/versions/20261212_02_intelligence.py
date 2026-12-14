from pathlib import Path

from alembic import op

revision = "20261212_02"
down_revision = "20261212_01"
ROOT = Path(__file__).resolve().parents[3]


def upgrade():
    source = (ROOT / "sql" / "schema" / "002_intelligence.sql").read_text(encoding="utf-8")
    for statement in source.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    op.execute("DROP VIEW bi.churn_scores")
    op.execute("DROP VIEW bi.segment_observations")
    op.execute("DROP TABLE retail.churn_scores")
    op.execute("DROP TABLE shopping.segment_memberships")
    op.execute("DROP TABLE catalog.published_models")
    op.execute("ALTER TABLE catalog.model_registry DROP CONSTRAINT model_release_key")
