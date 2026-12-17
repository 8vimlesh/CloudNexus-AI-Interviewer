import sqlalchemy as sa
from alembic import op

revision = "b9e8d25f3a10"
down_revision = "a27c_email_bodies"


def upgrade():
    op.add_column(
        "interviews",
        sa.Column("invitation_token_encrypted", sa.Text(), nullable=True),
    )


def downgrade():
    op.drop_column("interviews", "invitation_token_encrypted")
