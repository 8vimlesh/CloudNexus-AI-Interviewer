from alembic import op

revision = "f601"
down_revision = "f121abc90123"


def upgrade():
    for value in ("on_hold", "additional_interview_required"):
        op.execute(f"ALTER TYPE applications_status ADD VALUE IF NOT EXISTS '{value}'")


def downgrade():
    op.execute(
        "UPDATE applications SET status='under_review' WHERE status IN ('on_hold','additional_interview_required')"
    )
    op.execute("ALTER TABLE applications ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE applications_status RENAME TO old_status")
    op.execute(
        "CREATE TYPE applications_status AS ENUM ('applied','under_review','shortlisted','interview_scheduled','interview_completed','selected','rejected','withdrawn')"
    )
    op.execute(
        "ALTER TABLE applications ALTER COLUMN status TYPE applications_status USING status::text::applications_status"
    )
    op.execute("ALTER TABLE applications ALTER COLUMN status SET DEFAULT 'applied'")
    op.execute("DROP TYPE old_status")
