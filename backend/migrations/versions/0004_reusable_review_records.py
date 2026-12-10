"""Allow multiple reviewed matches for a saved candidate and job."""

from alembic import op
import sqlalchemy as sa

revision = "0004_reusable_review_records"
down_revision = "0003_recruiter_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("matches", sa.Column("id", sa.BigInteger, sa.Identity(), nullable=False))
    op.drop_constraint("matches_pkey", "matches", type_="primary")
    op.create_primary_key("matches_pkey", "matches", ["id"])
    op.create_index("ix_matches_candidate_job", "matches", ["candidate_id", "job_id"])


def downgrade() -> None:
    # PostgreSQL rejects the old key if a pair has multiple reviews.
    op.drop_index("ix_matches_candidate_job", table_name="matches")
    op.drop_constraint("matches_pkey", "matches", type_="primary")
    op.create_primary_key("matches_pkey", "matches", ["candidate_id", "job_id"])
    op.drop_column("matches", "id")
