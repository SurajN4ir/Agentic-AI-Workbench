"""
0003_adamn_tenancy_and_modules — ADAMN master-build schema.

Creates (if missing):
  - organizations, workspaces, workspace_memberships (first-class tenancy)
  - asset_telemetry (predictive-maintenance history)
  - investigations (persisted incident investigations)
  - vision_inspections (inspection history + human verification)
Adds (if missing):
  - workspace_id on industrial_assets, investigations, knowledge_documents,
    vision_inspections
Changes:
  - industrial_assets.asset_code: drop GLOBAL unique, add unique(user_id, asset_code)

Defensive by design: safe to run against databases whose tables were created
by `init_db()` auto-create (existing local SQLite) as well as fresh
PostgreSQL databases migrated from 0002. No data is deleted; the uniqueness
change only widens what is allowed (per-owner instead of global).

Revision: 0003
Down Revision: 0002
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _inspector():
    return sa.inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return name in _inspector().get_table_names()


def _columns(table: str) -> set[str]:
    if not _has_table(table):
        return set()
    return {c["name"] for c in _inspector().get_columns(table)}


def _utc():
    return sa.DateTime(timezone=True)


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if not _has_table("organizations"):
        op.create_table(
            "organizations",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("name", sa.String(200), nullable=False, unique=True),
            sa.Column("created_at", _utc(), nullable=False),
        )
    if not _has_table("workspaces"):
        op.create_table(
            "workspaces",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("slug", sa.String(120), nullable=False, unique=True),
            sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_at", _utc(), nullable=False),
        )
        op.create_index("ix_workspaces_organization_id", "workspaces", ["organization_id"])
        op.create_index("ix_workspaces_owner_user_id", "workspaces", ["owner_user_id"])
        op.create_index("ix_workspaces_slug", "workspaces", ["slug"])
    if not _has_table("workspace_memberships"):
        op.create_table(
            "workspace_memberships",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(32), nullable=False, server_default="member"),
            sa.Column("created_at", _utc(), nullable=False),
            sa.UniqueConstraint("workspace_id", "user_id", name="uq_ws_member"),
        )
        op.create_index("ix_workspace_memberships_workspace_id", "workspace_memberships", ["workspace_id"])
        op.create_index("ix_workspace_memberships_user_id", "workspace_memberships", ["user_id"])

    if dialect == "postgresql" and not _has_table("industrial_assets"):
        op.execute('CREATE TABLE industrial_assets (\n\tid UUID NOT NULL, \n\tuser_id UUID, \n\tworkspace_id UUID, \n\tasset_code VARCHAR(64) NOT NULL, \n\tname VARCHAR(200) NOT NULL, \n\tasset_type VARCHAR(100) NOT NULL, \n\tlocation VARCHAR(150) NOT NULL, \n\tstatus VARCHAR(32) NOT NULL, \n\thealth_score INTEGER NOT NULL, \n\ttemperature_c FLOAT, \n\tvibration_mms FLOAT, \n\tpressure_psi FLOAT, \n\tlinked_document VARCHAR(255), \n\tnotes TEXT, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_asset_per_owner UNIQUE (user_id, asset_code), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, \n\tFOREIGN KEY(workspace_id) REFERENCES workspaces (id) ON DELETE SET NULL\n)')
        op.execute('CREATE INDEX ix_industrial_assets_asset_code ON industrial_assets (asset_code)')
        op.execute('CREATE INDEX ix_industrial_assets_workspace_id ON industrial_assets (workspace_id)')

    if not _has_table("asset_telemetry"):
        op.create_table(
            "asset_telemetry",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("asset_id", sa.Uuid(), sa.ForeignKey("industrial_assets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("temperature_c", sa.Float(), nullable=True),
            sa.Column("vibration_mms", sa.Float(), nullable=True),
            sa.Column("pressure_psi", sa.Float(), nullable=True),
            sa.Column("source", sa.String(32), nullable=False, server_default="manual"),
            sa.Column("recorded_at", _utc(), nullable=False),
        )
        op.create_index("ix_asset_telemetry_asset_id", "asset_telemetry", ["asset_id"])
        op.create_index("ix_asset_telemetry_recorded_at", "asset_telemetry", ["recorded_at"])

    if not _has_table("investigations"):
        op.create_table(
            "investigations",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True),
            sa.Column("asset_code", sa.String(64), nullable=False),
            sa.Column("symptom", sa.Text(), nullable=False),
            sa.Column("evidence", sa.JSON(), nullable=False),
            sa.Column("analysis", sa.Text(), nullable=False, server_default=""),
            sa.Column("citations_verified", sa.Boolean(), nullable=True),
            sa.Column("model_used", sa.String(128), nullable=True),
            sa.Column("session_id", sa.String(128), nullable=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="open"),
            sa.Column("reviewer_username", sa.String(64), nullable=True),
            sa.Column("reviewer_note", sa.Text(), nullable=True),
            sa.Column("created_at", _utc(), nullable=False),
            sa.Column("updated_at", _utc(), nullable=False),
        )
        op.create_index("ix_investigations_user_id", "investigations", ["user_id"])
        op.create_index("ix_investigations_workspace_id", "investigations", ["workspace_id"])
        op.create_index("ix_investigations_asset_code", "investigations", ["asset_code"])

    if not _has_table("vision_inspections"):
        uuid_type = sa.Uuid()
        if dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import UUID as PG_UUID

            uuid_type = PG_UUID(as_uuid=True)
        op.create_table(
            "vision_inspections",
            sa.Column("id", uuid_type, primary_key=True),
            sa.Column("user_id", uuid_type, nullable=True),
            sa.Column("workspace_id", uuid_type, sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True),
            sa.Column("filename", sa.String(255), nullable=False),
            sa.Column("width", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("height", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
            sa.Column("ocr_text", sa.Text(), nullable=False, server_default=""),
            sa.Column("ocr_engine", sa.String(64), nullable=False, server_default=""),
            sa.Column("vision_model", sa.String(128), nullable=False, server_default=""),
            sa.Column("vision_status", sa.String(255), nullable=False, server_default=""),
            sa.Column("vision_analysis", sa.Text(), nullable=False, server_default=""),
            sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0"),
            sa.Column("verified_by_human", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", _utc(), nullable=False),
        )
        op.create_index("ix_vision_inspections_user_id", "vision_inspections", ["user_id"])
        op.create_index("ix_vision_inspections_workspace_id", "vision_inspections", ["workspace_id"])
        op.create_index("ix_vision_inspections_created_at", "vision_inspections", ["created_at"])

    # workspace_id columns on pre-existing tables
    for table in ("industrial_assets", "knowledge_documents"):
        if _has_table(table) and "workspace_id" not in _columns(table):
            op.add_column(table, sa.Column("workspace_id", sa.Uuid(), nullable=True))
            op.create_index(f"ix_{table}_workspace_id", table, ["workspace_id"])

    # asset_code uniqueness: global -> per-owner
    if _has_table("industrial_assets"):
        uniques = _inspector().get_unique_constraints("industrial_assets")
        has_composite = any(set(u.get("column_names", [])) == {"user_id", "asset_code"} for u in uniques)
        global_ones = [u for u in uniques if list(u.get("column_names", [])) == ["asset_code"]]
        # SQLAlchemy may have created global uniqueness as a UNIQUE INDEX
        # (unique=True + index=True) rather than a named constraint.
        global_indexes = [ix for ix in _inspector().get_indexes("industrial_assets")
                          if ix.get("unique") and list(ix.get("column_names", [])) == ["asset_code"]]
        if not has_composite and (global_ones or global_indexes):
            if dialect == "sqlite":
                for ix in global_indexes:
                    op.drop_index(ix["name"], table_name="industrial_assets")
                with op.batch_alter_table("industrial_assets") as batch:
                    for u in global_ones:
                        if u.get("name"):
                            batch.drop_constraint(u["name"], type_="unique")
                    batch.create_unique_constraint("uq_asset_per_owner", ["user_id", "asset_code"])
            else:
                for u in global_ones:
                    if u.get("name"):
                        op.drop_constraint(u["name"], "industrial_assets", type_="unique")
                for ix in global_indexes:
                    op.drop_index(ix["name"], table_name="industrial_assets")
                op.create_unique_constraint("uq_asset_per_owner", "industrial_assets", ["user_id", "asset_code"])


def downgrade() -> None:
    # Remove per-owner uniqueness, restore global unique (may fail if duplicate
    # codes exist across owners — shrink data first on real downgrade).
    if _has_table("industrial_assets"):
        uniques = _inspector().get_unique_constraints("industrial_assets")
        if any(u.get("name") == "uq_asset_per_owner" for u in uniques):
            if op.get_bind().dialect.name == "sqlite":
                with op.batch_alter_table("industrial_assets") as batch:
                    batch.drop_constraint("uq_asset_per_owner", type_="unique")
                    batch.create_unique_constraint("uq_asset_code_global", ["asset_code"])
            else:
                op.drop_constraint("uq_asset_per_owner", "industrial_assets", type_="unique")
                op.create_unique_constraint("uq_asset_code_global", "industrial_assets", ["asset_code"])
    for table in ("industrial_assets", "knowledge_documents"):
        if _has_table(table) and "workspace_id" in _columns(table):
            op.drop_index(f"ix_{table}_workspace_id", table_name=table)
            op.drop_column(table, "workspace_id")
    for table in ("vision_inspections", "investigations", "asset_telemetry",
                  "workspace_memberships", "workspaces", "organizations"):
        if _has_table(table):
            op.drop_table(table)
