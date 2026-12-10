"""Add recruiter accounts, sessions, and review attribution."""

from alembic import op
import sqlalchemy as sa

revision = "0003_recruiter_auth"
down_revision = "0002_reviewed_matches"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recruiters",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(128), nullable=False),
        sa.UniqueConstraint("username", name="uq_recruiters_username"),
    )
    op.create_table(
        "recruiter_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("recruiter_id", sa.BigInteger, sa.ForeignKey("recruiters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recruiter_sessions_expires_at", "recruiter_sessions", ["expires_at"])
    op.add_column("matches", sa.Column("recruiter_id", sa.BigInteger, nullable=True))
    op.create_foreign_key(
        "fk_matches_recruiter_id", "matches", "recruiters", ["recruiter_id"], ["id"], ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_column("matches", "recruiter_id")
    op.drop_table("recruiter_sessions")
    op.drop_table("recruiters")
