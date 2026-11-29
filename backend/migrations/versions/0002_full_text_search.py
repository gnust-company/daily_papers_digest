"""full-text search: unaccent, dp_fold(), paper_search + GIN index, backfill

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.infrastructure.db.search import DDL, REFRESH_ALL

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for stmt in DDL:
        op.execute(stmt)
    op.create_table(
        "paper_search",
        sa.Column("paper_id", sa.String(32), sa.ForeignKey("papers.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("doc", postgresql.TSVECTOR(), nullable=False),
    )
    op.create_index("ix_paper_search_doc", "paper_search", ["doc"], postgresql_using="gin")
    op.execute(sa.text(REFRESH_ALL))


def downgrade() -> None:
    op.drop_index("ix_paper_search_doc", table_name="paper_search")
    op.drop_table("paper_search")
    op.execute("DROP FUNCTION IF EXISTS dp_fold(text)")
