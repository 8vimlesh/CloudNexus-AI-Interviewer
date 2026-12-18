import sqlalchemy as sa
from alembic import op

revision = "c3a5_one_time_interview_links"
down_revision = "b9e8d25f3a10"


def upgrade():
    op.add_column("interviews", sa.Column("used_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE interviews SET used_at = updated_at WHERE interview_status IN ('in_progress', 'completed')")


def downgrade():
    op.drop_column("interviews", "used_at")
