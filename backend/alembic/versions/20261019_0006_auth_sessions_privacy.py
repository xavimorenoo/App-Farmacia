"""Session-scoped push enrollment and shared, pseudonymous authentication budgets."""
import sqlalchemy as sa
from alembic import op

revision = '20261019_0006'
down_revision = '20261016_0005'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if 'session_id' not in {column['name'] for column in inspector.get_columns('push_subscriptions')}:
        op.add_column('push_subscriptions', sa.Column('session_id', sa.String(36), nullable=True))
    if 'ix_push_subscriptions_session_id' not in {index['name'] for index in inspector.get_indexes('push_subscriptions')}:
        op.create_index('ix_push_subscriptions_session_id', 'push_subscriptions', ['session_id'])
    # Existing rows are preserved but cannot send until explicitly linked to a new login session.
    if 'auth_attempts' not in inspector.get_table_names():
        op.create_table('auth_attempts',
            sa.Column('key', sa.String(64), primary_key=True),
            sa.Column('bucket', sa.Integer(), primary_key=True),
            sa.Column('attempts', sa.Integer(), nullable=False),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
        op.create_index('ix_auth_attempts_expires_at', 'auth_attempts', ['expires_at'])


def downgrade():
    op.drop_index('ix_auth_attempts_expires_at', table_name='auth_attempts')
    op.drop_table('auth_attempts')
    op.drop_index('ix_push_subscriptions_session_id', table_name='push_subscriptions')
    op.drop_column('push_subscriptions', 'session_id')
