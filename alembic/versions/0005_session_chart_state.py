"""Add chart_state_json to workbench_sessions."""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if not inspector.has_table("workbench_sessions"):
        return
    cols = {c["name"] for c in inspector.get_columns("workbench_sessions")}
    if "chart_state_json" not in cols:
        col_type = JSONB if conn.dialect.name == "postgresql" else sa.JSON()
        op.add_column("workbench_sessions", sa.Column("chart_state_json", col_type, nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if not inspector.has_table("workbench_sessions"):
        return
    cols = {c["name"] for c in inspector.get_columns("workbench_sessions")}
    if "chart_state_json" in cols:
        op.drop_column("workbench_sessions", "chart_state_json")
