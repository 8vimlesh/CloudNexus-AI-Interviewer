"""Rotate login sessions and use fractional assessment weights."""

import json

import sqlalchemy as sa
from alembic import op

revision = "e9130c821af4"
down_revision = "ddc2a59221bc"
branch_labels = None
depends_on = None


def _weights(source_total: int, target_total: int) -> None:
    # Convert complete percentage/fraction maps only, preserving custom keys.
    op.execute(sa.text(f"""
        UPDATE job_roles j
        SET assessment_weights = (
            SELECT jsonb_object_agg(key, value::numeric * {target_total} / {source_total})
            FROM jsonb_each(j.assessment_weights)
        )
        WHERE (
            SELECT sum(CASE WHEN jsonb_typeof(value) = 'number' THEN value::numeric END)
            FROM jsonb_each(j.assessment_weights)
            HAVING bool_and(jsonb_typeof(value) = 'number')
        ) = {source_total}
    """))
    defaults = dict(technical=30, problem_solving=25, practical=20, project=15, communication=10)
    if target_total == 1:
        defaults = {k: v / 100 for k, v in defaults.items()}
    op.alter_column("job_roles", "assessment_weights", server_default=json.dumps(defaults))


def upgrade():
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.func.gen_random_uuid()),
        sa.Column(
            "user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    for name in ("user_id", "expires_at"):
        op.create_index(f"ix_auth_sessions_{name}", "auth_sessions", [name])
    _weights(100, 1)


def downgrade():
    _weights(1, 100)
    op.drop_table("auth_sessions")
