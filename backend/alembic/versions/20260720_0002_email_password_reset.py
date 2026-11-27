"""Use email identities and add one-time password reset codes.

Revision ID: 20260720_0002
Revises: 20260720_0001
Create Date: 2026-07-20
"""

import sqlalchemy as sa
from alembic import op


revision = "20260720_0002"
down_revision = "20260720_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    user_columns = {column["name"] for column in inspector.get_columns("users")}
    if "username" in user_columns:
        if "ix_users_username" in _index_names("users"):
            op.drop_index("ix_users_username", table_name="users")
        op.alter_column(
            "users",
            "username",
            new_column_name="email",
            existing_type=sa.String(length=80),
            type_=sa.String(length=254),
            existing_nullable=False,
        )
        op.execute("UPDATE users SET email = lower(email)")
        op.execute(
            """
            UPDATE users
            SET email = email || '+' || substring(id from 1 for 8) || '@local.invalid'
            WHERE email NOT LIKE '%@%'
            """
        )
    if "ix_users_email" not in _index_names("users"):
        op.create_index("ix_users_email", "users", ["email"], unique=False)

    if "password_reset_codes" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "password_reset_codes",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("code_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_password_reset_codes_user_id",
            "password_reset_codes",
            ["user_id"],
            unique=False,
        )
        op.create_index(
            "ix_password_reset_codes_code_hash",
            "password_reset_codes",
            ["code_hash"],
            unique=False,
        )
        op.create_index(
            "ix_password_reset_codes_expires_at",
            "password_reset_codes",
            ["expires_at"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_index("ix_password_reset_codes_expires_at", table_name="password_reset_codes")
    op.drop_index("ix_password_reset_codes_code_hash", table_name="password_reset_codes")
    op.drop_index("ix_password_reset_codes_user_id", table_name="password_reset_codes")
    op.drop_table("password_reset_codes")
    op.drop_index("ix_users_email", table_name="users")
    op.alter_column(
        "users",
        "email",
        new_column_name="username",
        existing_type=sa.String(length=254),
        type_=sa.String(length=254),
        existing_nullable=False,
    )
    op.create_index("ix_users_username", "users", ["username"], unique=False)


def _index_names(table_name: str) -> set[str]:
    return {
        index["name"]
        for index in sa.inspect(op.get_bind()).get_indexes(table_name)
        if index.get("name")
    }
