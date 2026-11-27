"""Index unconfirmed prescription drafts by age.

Revision ID: 20261012_0004
Revises: 20260916_0003
"""

import sqlalchemy as sa
from alembic import op

revision = "20261012_0004"
down_revision = "20260916_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("prescription_scans")}
    if "ix_prescription_drafts_created_at" not in indexes:
        op.create_index("ix_prescription_drafts_created_at", "prescription_scans", ["created_at"], unique=False,
                        postgresql_where=sa.text("manual_review_status = 'draft'"))


def downgrade() -> None:
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("prescription_scans")}
    if "ix_prescription_drafts_created_at" in indexes:
        op.drop_index("ix_prescription_drafts_created_at", table_name="prescription_scans")
