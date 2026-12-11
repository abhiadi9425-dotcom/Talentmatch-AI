"""Track hiring stages per candidate and job, with an audit history."""

from alembic import op
import sqlalchemy as sa

revision = "0006_application_tracking"
down_revision = "0005_recruiter_recovery"
branch_labels = None
depends_on = None

STAGES = "'applied', 'screening', 'interview', 'offer', 'hired', 'rejected'"


def upgrade() -> None:
    op.create_table(
        "applications",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("candidate_id", sa.BigInteger, sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.BigInteger, sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.String(16), nullable=False, server_default="applied"),
        sa.Column("revision", sa.Integer, nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("candidate_id", "job_id", name="uq_applications_candidate_job"),
        sa.CheckConstraint(f"stage IN ({STAGES})", name="ck_applications_stage"),
    )
    op.create_index("ix_applications_job_id", "applications", ["job_id"])
    op.create_table(
        "application_history",
        sa.Column("application_id", sa.BigInteger, sa.ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("revision", sa.Integer, primary_key=True),
        sa.Column("stage", sa.String(16), nullable=False),
        sa.Column("recruiter_id", sa.BigInteger, sa.ForeignKey("recruiters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"stage IN ({STAGES})", name="ck_application_history_stage"),
    )


def downgrade() -> None:
    op.drop_table("application_history")
    op.drop_table("applications")
