"""Complete PostgreSQL schema without discarding existing embeddings."""
import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return
    inspector = sa.inspect(conn)
    dim = conn.scalar(sa.text("SELECT atttypmod FROM pg_attribute WHERE attrelid='document_chunks'::regclass AND attname='embedding'"))
    if dim != 384:
        if conn.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM document_chunks)")):
            raise RuntimeError("Legacy vectors detected. Back up and re-index in a new database before switching to 384 dimensions.")
        op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector(384)")
    columns = {c["name"] for c in inspector.get_columns("knowledge_documents")}
    if "updated_at" not in columns:
        op.add_column("knowledge_documents", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    if "status" not in columns:
        op.add_column("knowledge_documents", sa.Column("status", sa.String(32), nullable=False, server_default="indexed"))
    if "error_message" not in columns:
        op.add_column("knowledge_documents", sa.Column("error_message", sa.Text()))
    if "source_path" not in columns:
        op.add_column("knowledge_documents", sa.Column("source_path", sa.String(512)))
    if not inspector.has_table("ingestion_jobs"):
        op.create_table(
            "ingestion_jobs",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("user_id", sa.Uuid(), nullable=False, index=True),
            sa.Column("document_id", sa.Uuid(), index=True),
            sa.Column("filename", sa.String(255), nullable=False),
            sa.Column("collection_id", sa.String(100), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, index=True),
            sa.Column("progress_pct", sa.Integer(), nullable=False),
            sa.Column("stage", sa.String(120), nullable=False),
            sa.Column("error_message", sa.Text()),
            sa.Column("stored_path", sa.String(500), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    if not inspector.has_table("benchmark_runs"):
        op.execute('CREATE TABLE benchmark_runs (\n\tid UUID NOT NULL, \n\ttimestamp TIMESTAMP WITH TIME ZONE NOT NULL, \n\tbenchmark_version VARCHAR(64) NOT NULL, \n\tmodel_name VARCHAR(128) NOT NULL, \n\tprovider_type VARCHAR(32) NOT NULL, \n\tcategory_filter VARCHAR(64), \n\tstatus VARCHAR(32) NOT NULL, \n\ttotal_cases INTEGER NOT NULL, \n\tpassed_cases INTEGER NOT NULL, \n\tfailed_cases INTEGER NOT NULL, \n\toverall_score FLOAT NOT NULL, \n\taccuracy_percentage FLOAT NOT NULL, \n\tsecurity_violations INTEGER NOT NULL, \n\taverage_duration_ms FLOAT NOT NULL, \n\tp95_duration_ms FLOAT NOT NULL, \n\tcategory_scores JSONB NOT NULL, \n\tresults JSONB NOT NULL, \n\ttriggered_by_username VARCHAR(100) NOT NULL, \n\terror_message TEXT, \n\tPRIMARY KEY (id)\n)')
        op.execute('CREATE INDEX ix_benchmark_runs_status ON benchmark_runs (status)')
        op.execute('CREATE INDEX ix_benchmark_runs_timestamp ON benchmark_runs (timestamp)')
    if not inspector.has_table("knowledge_collections"):
        op.execute('CREATE TABLE knowledge_collections (\n\tid UUID NOT NULL, \n\tname VARCHAR(64) NOT NULL, \n\tdescription VARCHAR(255) NOT NULL, \n\tuser_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id)\n)')
        op.execute('CREATE UNIQUE INDEX ix_knowledge_collections_name ON knowledge_collections (name)')
        op.execute('CREATE INDEX ix_knowledge_collections_user_id ON knowledge_collections (user_id)')
    if not inspector.has_table("approval_requests"):
        op.execute('CREATE TABLE approval_requests (\n\tid UUID NOT NULL, \n\tsession_id VARCHAR(128), \n\trequested_by_user_id UUID NOT NULL, \n\trequested_by_username VARCHAR(64) NOT NULL, \n\taction_type VARCHAR(64) NOT NULL, \n\ttarget_resource VARCHAR(200) NOT NULL, \n\tproposed_action TEXT NOT NULL, \n\tevidence_summary TEXT NOT NULL, \n\tcitations_json JSONB, \n\tartifact_filename VARCHAR(255), \n\tstatus VARCHAR(24) NOT NULL, \n\treviewer_user_id UUID, \n\treviewer_username VARCHAR(64), \n\treviewer_comment TEXT, \n\tauthorization_digest VARCHAR(64), \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tdecided_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(requested_by_user_id) REFERENCES users (id) ON DELETE CASCADE\n)')
        op.execute('CREATE INDEX ix_approval_requests_requested_by_user_id ON approval_requests (requested_by_user_id)')
        op.execute('CREATE INDEX ix_approval_requests_session_id ON approval_requests (session_id)')
        op.execute('CREATE INDEX ix_approval_requests_status ON approval_requests (status)')
    if not inspector.has_table("workbench_sessions"):
        op.execute('CREATE TABLE workbench_sessions (\n\tid VARCHAR(128) NOT NULL, \n\tuser_id UUID NOT NULL, \n\ttitle VARCHAR(200) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE\n)')
        op.execute('CREATE INDEX ix_workbench_sessions_user_id ON workbench_sessions (user_id)')
    if not inspector.has_table("workbench_messages"):
        op.execute('CREATE TABLE workbench_messages (\n\tid UUID NOT NULL, \n\tsession_id VARCHAR(128) NOT NULL, \n\trole VARCHAR(16) NOT NULL, \n\tcontent TEXT NOT NULL, \n\tmodel_used VARCHAR(128), \n\tduration_ms FLOAT, \n\troute_decision_json JSONB, \n\ttool_results_json JSONB, \n\tcitations_json JSONB, \n\tcitations_verified BOOLEAN, \n\tartifacts_json JSONB, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(session_id) REFERENCES workbench_sessions (id) ON DELETE CASCADE\n)')
        op.execute('CREATE INDEX ix_workbench_messages_session_id ON workbench_messages (session_id)')


def downgrade() -> None:
    raise RuntimeError("Restore a verified pre-upgrade backup to preserve data.")
