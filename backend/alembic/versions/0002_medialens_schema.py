"""Add MediaLens batches and extended job metadata columns

Revision ID: 0002_medialens_schema
Revises: 0001_initial
Create Date: 2026-12-29 12:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_medialens_schema"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "batches",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("total_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_batches_status", "batches", ["status"])
    op.create_index("ix_batches_created_at", "batches", ["created_at"])

    with op.batch_alter_table("jobs") as batch_op:
        batch_op.add_column(sa.Column("batch_id", sa.String(length=36), nullable=True))
        batch_op.add_column(
            sa.Column(
                "operation",
                sa.String(length=64),
                nullable=False,
                server_default="inspect",
            )
        )
        batch_op.add_column(sa.Column("duration_ms", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("technical_json", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("frames_json", sa.Text(), nullable=True))
        batch_op.create_index("ix_jobs_batch_id", ["batch_id"])
        batch_op.create_foreign_key(
            "fk_jobs_batch_id",
            "batches",
            ["batch_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.drop_constraint("fk_jobs_batch_id", type_="foreignkey")
        batch_op.drop_index("ix_jobs_batch_id")
        batch_op.drop_column("frames_json")
        batch_op.drop_column("technical_json")
        batch_op.drop_column("duration_ms")
        batch_op.drop_column("operation")
        batch_op.drop_column("batch_id")

    op.drop_index("ix_batches_created_at", table_name="batches")
    op.drop_index("ix_batches_status", table_name="batches")
    op.drop_table("batches")
