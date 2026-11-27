"""Make treatment operations idempotent and add dose query indexes.

Revision ID: 20260916_0003
Revises: 20260720_0002
Create Date: 2026-09-16
"""

import sqlalchemy as sa
from alembic import op


revision = "20260916_0003"
down_revision = "20260720_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    idempotency_columns = {
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("idempotency_keys")
    }
    if "action" not in idempotency_columns:
        op.add_column("idempotency_keys", sa.Column("action", sa.String(length=20), nullable=True))
    if "request_hash" not in idempotency_columns:
        op.add_column(
            "idempotency_keys", sa.Column("request_hash", sa.String(length=64), nullable=True)
        )
    if "response_payload" not in idempotency_columns:
        op.add_column("idempotency_keys", sa.Column("response_payload", sa.JSON(), nullable=True))

    index_names = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("doses")}
    if "ix_doses_user_scheduled_at" not in index_names:
        op.create_index(
            "ix_doses_user_scheduled_at", "doses", ["user_id", "scheduled_at"], unique=False
        )
    if "ix_doses_user_pending_scheduled_at" not in index_names:
        op.create_index(
            "ix_doses_user_pending_scheduled_at",
            "doses",
            ["user_id", "scheduled_at"],
            unique=False,
            postgresql_where=sa.text("status = 'pending'"),
        )
    if "ix_doses_user_due_notification" not in index_names:
        op.create_index(
            "ix_doses_user_due_notification",
            "doses",
            ["user_id", "scheduled_at"],
            unique=False,
            postgresql_where=sa.text(
                "status = 'pending' AND notification_scheduled = true AND notification_sent = false"
            ),
        )


def downgrade() -> None:
    index_names = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("doses")}
    for name in (
        "ix_doses_user_due_notification",
        "ix_doses_user_pending_scheduled_at",
        "ix_doses_user_scheduled_at",
    ):
        if name in index_names:
            op.drop_index(name, table_name="doses")

    idempotency_columns = {
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("idempotency_keys")
    }
    for name in ("response_payload", "request_hash", "action"):
        if name in idempotency_columns:
            op.drop_column("idempotency_keys", name)
