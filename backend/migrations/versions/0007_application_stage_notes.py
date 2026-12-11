"""Add optional notes to application stage history."""

import sqlalchemy as sa
from alembic import op

revision = "0007_application_stage_notes"
down_revision = "0006_application_tracking"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("application_history", sa.Column("note", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("application_history", "note")
