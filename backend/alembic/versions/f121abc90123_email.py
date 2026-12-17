import sqlalchemy as sa
from alembic import op

revision = "f121abc90123"
down_revision = "e9130c821af4"


def upgrade():
    for name in ("provider_message_id", "email_type", "attempt"):
        op.add_column("email_logs", sa.Column(name, sa.Integer if name == "attempt" else sa.String))


def downgrade():
    for name in ("provider_message_id", "email_type", "attempt"):
        op.drop_column("email_logs", name)
