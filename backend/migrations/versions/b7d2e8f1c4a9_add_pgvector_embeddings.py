"""add pgvector embedding columns to document_chunks and note_chunks

Revision ID: b7d2e8f1c4a9
Revises: a3c1e2f4b5d6
Create Date: 2026-12-25 08:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import pgvector.sqlalchemy
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "b7d2e8f1c4a9"
down_revision: Union[str, None] = "a3c1e2f4b5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EMBEDDING_DIM = 3072


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column(
        "document_chunks",
        sa.Column(
            "embedding",
            pgvector.sqlalchemy.HALFVEC(EMBEDDING_DIM),
            nullable=True,
        ),
    )
    op.add_column(
        "note_chunks",
        sa.Column(
            "embedding",
            pgvector.sqlalchemy.HALFVEC(EMBEDDING_DIM),
            nullable=True,
        ),
    )

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding halfvec_cosine_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_note_chunks_embedding_hnsw "
        "ON note_chunks USING hnsw (embedding halfvec_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_note_chunks_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
    op.drop_column("note_chunks", "embedding")
    op.drop_column("document_chunks", "embedding")
