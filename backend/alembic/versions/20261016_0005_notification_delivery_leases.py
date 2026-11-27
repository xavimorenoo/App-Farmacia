"""Per-subscription delivery leases and per-device foreground receipts."""
import sqlalchemy as sa
from alembic import op

revision = '20261016_0005'
down_revision = '20261012_0004'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {column['name'] for column in inspector.get_columns('notification_deliveries')}
    additions = [
        sa.Column('attempt_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('lease_token', sa.String(36), nullable=True),
        sa.Column('lease_expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    ]
    # The historical baseline imports live models; support both fresh and upgraded databases.
    for column in additions:
        if column.name not in columns:
            op.add_column('notification_deliveries', column)
    op.execute("UPDATE notification_deliveries SET status='retry', next_attempt_at=CURRENT_TIMESTAMP, error='legacy_failure' WHERE status IN ('pending', 'failed')")
    op.execute("UPDATE notification_deliveries SET sent_at=attempted_at, error=NULL WHERE status='sent' AND sent_at IS NULL")
    indexes = {index['name'] for index in inspector.get_indexes('notification_deliveries')}
    if 'ix_notification_delivery_ready' not in indexes:
        op.create_index('ix_notification_delivery_ready', 'notification_deliveries', ['next_attempt_at', 'lease_expires_at'],
            postgresql_where=sa.text("status IN ('queued', 'retry', 'sending', 'pending')"))
    if 'notification_local_receipts' not in inspector.get_table_names():
        op.create_table('notification_local_receipts',
            sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
            sa.Column('dose_id', sa.String(36), sa.ForeignKey('doses.id', ondelete='CASCADE'), primary_key=True),
            sa.Column('device_id', sa.String(36), primary_key=True),
            sa.Column('claim_token', sa.String(36), nullable=False),
            sa.Column('lease_expires_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_table('notification_local_receipts')
    op.drop_index('ix_notification_delivery_ready', table_name='notification_deliveries')
    op.execute("UPDATE notification_deliveries SET status='failed', error=NULL WHERE status <> 'sent'")
    for name in ['sent_at', 'lease_expires_at', 'lease_token', 'next_attempt_at', 'attempt_count']:
        op.drop_column('notification_deliveries', name)
