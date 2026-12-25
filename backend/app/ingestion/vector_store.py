"""
Vector store integration for KnowledgeOS document and note embeddings using pgvector.

This module stores and queries embeddings directly in PostgreSQL via pgvector's
HALFVEC(3072) columns on DocumentChunk and NoteChunk.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents.models import Document
from app.ingestion.models import DocumentChunk
from app.notes.models import Note, NoteChunk


class VectorStoreManager:
    """
    Manage pgvector persistence and similarity search for document and note chunks.

    Embeddings are stored alongside chunk rows in PostgreSQL, ensuring ACID
    consistency, automatic cascade deletes, and tenant isolation via profile_id.
    """

    def __init__(self, collection_name: str = "document_chunks") -> None:
        self._collection_name = collection_name

    @staticmethod
    def _safe_chunk_metadata(
        chunk: DocumentChunk,
        folder_id: Optional[UUID] = None,
    ) -> Dict[str, object]:
        """Build metadata for a document chunk."""
        metadata: Dict[str, object] = {
            "chunk_id": str(chunk.id),
            "document_id": str(chunk.document_id),
            "profile_id": str(chunk.profile_id),
            "chunk_index": int(chunk.chunk_index),
            "version": int(chunk.version),
            "token_count": int(chunk.token_count),
            "overlap_tokens": int(chunk.overlap_tokens),
            "embedding_status": str(
                getattr(chunk, "embedding_status", None) or "pending"
            ),
        }

        optional_uuid_fields = (
            "previous_chunk_id",
            "next_chunk_id",
            "folder_id",
        )
        optional_int_fields = (
            "start_character",
            "end_character",
        )

        for field_name in optional_uuid_fields:
            value = getattr(chunk, field_name, None)
            if value is not None:
                metadata[field_name] = str(value)

        for field_name in optional_int_fields:
            value = getattr(chunk, field_name, None)
            if value is not None:
                metadata[field_name] = int(value)

        if folder_id is not None:
            metadata["folder_id"] = str(folder_id)

        return metadata

    @staticmethod
    def _safe_note_chunk_metadata(
        chunk: NoteChunk,
        folder_id: Optional[UUID] = None,
        note_title: Optional[str] = None,
    ) -> Dict[str, object]:
        """Build metadata for a note chunk tagged with source_type='note'."""
        metadata: Dict[str, object] = {
            "chunk_id": str(chunk.id),
            "note_id": str(chunk.note_id),
            "profile_id": str(chunk.profile_id),
            "source_type": "note",
            "chunk_index": int(chunk.chunk_index),
            "version": int(getattr(chunk, "version", 1)),
            "token_count": int(chunk.token_count),
            "overlap_tokens": int(getattr(chunk, "overlap_tokens", 0)),
            "embedding_status": str(
                getattr(chunk, "embedding_status", None) or "ready"
            ),
        }

        resolved_folder_id = folder_id or getattr(chunk, "folder_id", None)
        if resolved_folder_id is not None:
            metadata["folder_id"] = str(resolved_folder_id)

        if note_title:
            metadata["title"] = str(note_title)

        if getattr(chunk, "previous_chunk_id", None) is not None:
            metadata["previous_chunk_id"] = str(chunk.previous_chunk_id)

        if getattr(chunk, "next_chunk_id", None) is not None:
            metadata["next_chunk_id"] = str(chunk.next_chunk_id)

        if getattr(chunk, "start_character", None) is not None:
            metadata["start_character"] = int(chunk.start_character)

        if getattr(chunk, "end_character", None) is not None:
            metadata["end_character"] = int(chunk.end_character)

        return metadata

    @staticmethod
    def _normalize_embeddings(
        embeddings: Sequence[Sequence[float]],
    ) -> List[List[float]]:
        """Normalize embeddings to float lists."""
        return [[float(value) for value in vector] for vector in embeddings]

    async def add_document_chunks(
        self,
        session: AsyncSession,
        document_id: UUID,
        profile_id: UUID,
        chunks: List[DocumentChunk],
        embeddings: Optional[List[List[float]]] = None,
    ) -> None:
        """Persist document chunk embeddings to PostgreSQL via pgvector."""
        if not chunks:
            return

        if embeddings is None:
            raise ValueError(
                "Embeddings are required to add document chunks to the vector store."
            )

        if len(embeddings) != len(chunks):
            raise ValueError(
                "Embeddings count must match the number of document chunks."
            )

        normalized_embeddings = self._normalize_embeddings(embeddings)
        for chunk, vector in zip(chunks, normalized_embeddings):
            chunk.embedding = vector

        await session.flush()

    async def similarity_search(
        self,
        session: AsyncSession,
        query_embedding: List[float],
        profile_id: UUID,
        top_k: int = 5,
        folder_id: Optional[UUID] = None,
    ) -> List[dict]:
        """Perform a cosine similarity search over document chunks in pgvector."""
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        from sqlalchemy import or_
        from app.folders.repositories import FolderRepository

        accessible_folders = await FolderRepository.get_accessible_folder_ids(session, profile_id)
        access_filter = (
            or_(DocumentChunk.profile_id == profile_id, Document.folder_id.in_(accessible_folders))
            if accessible_folders
            else (DocumentChunk.profile_id == profile_id)
        )

        normalized_query = self._normalize_embeddings([query_embedding])[0]
        distance_expr = DocumentChunk.embedding.cosine_distance(normalized_query).label(
            "distance"
        )

        stmt = (
            select(DocumentChunk, Document.folder_id, distance_expr)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(
                access_filter,
                DocumentChunk.embedding.is_not(None),
                Document.is_deleted.is_(False),
            )
            .order_by(distance_expr.asc())
            .limit(top_k)
        )

        if folder_id is not None:
            stmt = stmt.where(Document.folder_id == folder_id)

        result = await session.execute(stmt)
        rows = result.all()

        search_results: List[dict] = []
        for chunk, doc_folder_id, distance in rows:
            search_results.append(
                {
                    "id": str(chunk.id),
                    "document": chunk.chunk_text,
                    "metadata": self._safe_chunk_metadata(
                        chunk, folder_id=doc_folder_id
                    ),
                    "distance": float(distance) if distance is not None else None,
                }
            )

        return search_results

    async def delete_document_vectors(
        self,
        session: AsyncSession,
        document_id: UUID,
    ) -> None:
        """Clear vector embeddings associated with a document in PostgreSQL."""
        stmt = (
            update(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .values(embedding=None)
        )
        await session.execute(stmt)

    async def add_note_chunks(
        self,
        session: AsyncSession,
        note_id: UUID,
        profile_id: UUID,
        chunks: List[NoteChunk],
        embeddings: Optional[List[List[float]]] = None,
        folder_id: Optional[UUID] = None,
        note_title: Optional[str] = None,
    ) -> None:
        """Persist note chunk embeddings to PostgreSQL via pgvector."""
        if not chunks:
            return

        if embeddings is None:
            raise ValueError(
                "Embeddings are required to add note chunks to the vector store."
            )

        if len(embeddings) != len(chunks):
            raise ValueError(
                "Embeddings count must match the number of note chunks."
            )

        normalized_embeddings = self._normalize_embeddings(embeddings)
        for chunk, vector in zip(chunks, normalized_embeddings):
            chunk.embedding = vector

        await session.flush()

    async def similarity_search_notes(
        self,
        session: AsyncSession,
        query_embedding: List[float],
        profile_id: UUID,
        top_k: int = 5,
        folder_id: Optional[UUID] = None,
    ) -> List[dict]:
        """Perform a cosine similarity search over note chunks in pgvector."""
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        from sqlalchemy import or_
        from app.folders.repositories import FolderRepository

        accessible_folders = await FolderRepository.get_accessible_folder_ids(session, profile_id)
        access_filter = (
            or_(NoteChunk.profile_id == profile_id, Note.folder_id.in_(accessible_folders))
            if accessible_folders
            else (NoteChunk.profile_id == profile_id)
        )

        normalized_query = self._normalize_embeddings([query_embedding])[0]
        distance_expr = NoteChunk.embedding.cosine_distance(normalized_query).label(
            "distance"
        )

        stmt = (
            select(NoteChunk, Note.folder_id, Note.title, distance_expr)
            .join(Note, NoteChunk.note_id == Note.id)
            .where(
                access_filter,
                NoteChunk.embedding.is_not(None),
            )
            .order_by(distance_expr.asc())
            .limit(top_k)
        )

        if folder_id is not None:
            stmt = stmt.where(Note.folder_id == folder_id)

        result = await session.execute(stmt)
        rows = result.all()

        search_results: List[dict] = []
        for chunk, note_folder_id, note_title, distance in rows:
            search_results.append(
                {
                    "id": str(chunk.id),
                    "document": chunk.chunk_text,
                    "metadata": self._safe_note_chunk_metadata(
                        chunk,
                        folder_id=note_folder_id,
                        note_title=note_title,
                    ),
                    "distance": float(distance) if distance is not None else None,
                }
            )

        return search_results

    async def delete_note_vectors(
        self,
        session: AsyncSession,
        note_id: UUID,
    ) -> None:
        """Clear vector embeddings associated with a note in PostgreSQL."""
        stmt = (
            update(NoteChunk)
            .where(NoteChunk.note_id == note_id)
            .values(embedding=None)
        )
        await session.execute(stmt)
