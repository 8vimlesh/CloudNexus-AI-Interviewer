import sqlalchemy as sa
from alembic import op

revision = "a27c_email_bodies"
down_revision = "f601"


def upgrade():
    op.add_column("email_logs", sa.Column("body_text", sa.Text(), nullable=True))
    op.add_column("email_logs", sa.Column("body_html", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("email_logs", "body_html")
    op.drop_column("email_logs", "body_text")
