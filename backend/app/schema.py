import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData()

recruiters = sa.Table(
    "recruiters",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("username", sa.String(64), nullable=False),
    sa.Column("password_hash", sa.String(128), nullable=False),
    sa.UniqueConstraint("username", name="uq_recruiters_username"),
)

recruiter_sessions = sa.Table(
    "recruiter_sessions",
    metadata,
    sa.Column("token_hash", sa.String(64), primary_key=True),
    sa.Column("recruiter_id", sa.ForeignKey("recruiters.id", ondelete="CASCADE"), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.Index("ix_recruiter_sessions_expires_at", "expires_at"),
)

auth_attempt_limits = sa.Table(
    "auth_attempt_limits",
    metadata,
    sa.Column("bucket", sa.String(64), primary_key=True),
    sa.Column("attempts", sa.Integer, nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.Index("ix_auth_attempt_limits_expires_at", "expires_at"),
)

recruiter_password_resets = sa.Table(
    "recruiter_password_resets",
    metadata,
    sa.Column("recruiter_id", sa.ForeignKey("recruiters.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("token_hash", sa.String(64), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("token_hash", name="uq_recruiter_password_resets_token_hash"),
)

candidates = sa.Table(
    "candidates",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("full_name", sa.Text, nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
)

jobs = sa.Table(
    "jobs",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("title", sa.Text, nullable=False),
    sa.Column("description", sa.Text, nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
)

matches = sa.Table(
    "matches",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("candidate_id", sa.BigInteger, sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
    sa.Column("job_id", sa.BigInteger, sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
    sa.Column("score", sa.Numeric(5, 4), nullable=False),
    sa.Column("review_id", sa.Uuid, nullable=True),
    sa.Column("review_fingerprint", sa.String(64), nullable=True),
    sa.Column("review_note", sa.Text, nullable=True),
    sa.Column("score_explanation", JSONB, nullable=True),
    sa.Column("scoring_version", sa.Text, nullable=True),
    sa.Column("recruiter_id", sa.ForeignKey("recruiters.id", name="fk_matches_recruiter_id", ondelete="SET NULL"), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.UniqueConstraint("review_id", name="uq_matches_review_id"),
    sa.CheckConstraint("score >= 0 AND score <= 1", name="ck_matches_score_range"),
    sa.Index("ix_matches_candidate_job", "candidate_id", "job_id"),
    sa.Index("ix_matches_job_id", "job_id"),
)

ALLOWED_STAGES = "'applied', 'screening', 'interview', 'offer', 'hired', 'rejected'"

applications = sa.Table(
    "applications", metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("candidate_id", sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
    sa.Column("job_id", sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
    sa.Column("stage", sa.String(16), nullable=False, server_default="applied"),
    sa.Column("revision", sa.Integer, nullable=False, server_default="1"),
    sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.UniqueConstraint("candidate_id", "job_id", name="uq_applications_candidate_job"),
    sa.CheckConstraint(f"stage IN ({ALLOWED_STAGES})", name="ck_applications_stage"),
    sa.Index("ix_applications_job_id", "job_id"),
)

application_history = sa.Table(
    "application_history", metadata,
    sa.Column("application_id", sa.ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("revision", sa.Integer, primary_key=True),
    sa.Column("stage", sa.String(16), nullable=False),
    sa.Column("recruiter_id", sa.ForeignKey("recruiters.id", ondelete="SET NULL"), nullable=True),
    sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("note", sa.Text, nullable=True),
    sa.CheckConstraint(f"stage IN ({ALLOWED_STAGES})", name="ck_application_history_stage"),
)
