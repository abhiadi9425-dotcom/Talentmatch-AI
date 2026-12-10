"""Store account throttles and single-use recruiter recovery codes."""

from alembic import op
import sqlalchemy as sa

revision = "0005_recruiter_recovery"
down_revision = "0004_reusable_review_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auth_attempt_limits",
        sa.Column("bucket", sa.String(64), primary_key=True),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_attempt_limits_expires_at", "auth_attempt_limits", ["expires_at"])
    op.create_table(
        "recruiter_password_resets",
        sa.Column("recruiter_id", sa.BigInteger, sa.ForeignKey("recruiters.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_recruiter_password_resets_token_hash"),
    )


def downgrade() -> None:
    op.drop_table("recruiter_password_resets")
    op.drop_table("auth_attempt_limits")
