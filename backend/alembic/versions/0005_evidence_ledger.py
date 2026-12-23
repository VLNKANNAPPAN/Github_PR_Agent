"""Persist structured hypotheses and trusted evidence assessments, preserving legacy unknowns."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "reviews",
        sa.Column("evidence_ledger", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )
    op.add_column("findings", sa.Column("hypothesis", sa.JSON(), nullable=True))
    op.add_column(
        "findings",
        sa.Column("verification_label", sa.String(30), nullable=False, server_default="unverified"),
    )
    op.add_column(
        "findings",
        sa.Column("structural_validated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "findings",
        sa.Column("observation_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade():
    for column in ("observation_ids", "structural_validated", "verification_label", "hypothesis"):
        op.drop_column("findings", column)
    op.drop_column("reviews", "evidence_ledger")
