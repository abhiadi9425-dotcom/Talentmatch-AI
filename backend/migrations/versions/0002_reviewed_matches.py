"""Store recruiter reviews and explanation snapshots on matches."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_reviewed_matches"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("matches", sa.Column("review_id", sa.Uuid, nullable=True))
    op.add_column("matches", sa.Column("review_fingerprint", sa.String(64), nullable=True))
    op.add_column("matches", sa.Column("review_note", sa.Text, nullable=True))
    op.add_column("matches", sa.Column("score_explanation", JSONB, nullable=True))
    op.add_column("matches", sa.Column("scoring_version", sa.Text, nullable=True))
    op.create_unique_constraint("uq_matches_review_id", "matches", ["review_id"])


def downgrade() -> None:
    op.drop_constraint("uq_matches_review_id", "matches", type_="unique")
    for column in ("scoring_version", "score_explanation", "review_note", "review_fingerprint", "review_id"):
        op.drop_column("matches", column)
