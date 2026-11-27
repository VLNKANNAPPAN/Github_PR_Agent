"""Atomic GitHub workflow claims and publication reconciliation.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "github_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("repository", sa.String(200), nullable=False),
        sa.Column("pull_request_number", sa.Integer, nullable=False),
        sa.Column("commit_sha", sa.String(40), nullable=False),
        sa.Column("review_id", sa.String(36), sa.ForeignKey("reviews.id")),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("lease_token", sa.String(36), nullable=False),
        sa.Column("lease_expires", sa.Float, nullable=False),
        sa.UniqueConstraint(
            "repository", "pull_request_number", "commit_sha", name="uq_github_job_commit"
        ),
    )
    op.create_index("ix_github_jobs_review_id", "github_jobs", ["review_id"])


def downgrade() -> None:
    op.drop_table("github_jobs")
