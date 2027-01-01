"""M5 tenant-scoped knowledge lifecycle and hybrid retrieval.

Document versions and passage rows are written in one tenant transaction.
Embedding work is injected so tests can use deterministic vectors and the
production API can select its configured local embedding runtime.
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Iterable
from uuid import UUID

from src.m3_services import (
    ServiceError, _audit, _idempotency_begin, _idempotency_finish, _json,
    _membership, _require_role,
)

MAX_DOCUMENT_BYTES = 1_048_576
MAX_DOCUMENTS_PER_ORG = 200
MAX_EMBEDDING_DIMENSIONS = 384
MAX_CHUNK_CHARS = 1500
CHUNK_OVERLAP_CHARS = 150
MAX_SEARCH_RESULTS = 5
RRF_CONSTANT = 60


def validate_document(title: Any, content: Any) -> tuple[str, str]:
    if not isinstance(title, str):
        raise ServiceError("validation_error", "Document title must be text.", 422)
    normalized_title = title.strip()
    if not 1 <= len(normalized_title) <= 240:
        raise ServiceError("validation_error", "Document title must be 1 to 240 characters.", 422)
    if not isinstance(content, str):
        raise ServiceError("validation_error", "Document content must be UTF-8 text.", 422)
    normalized_content = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized_content:
        raise ServiceError("validation_error", "Document content must not be empty.", 422)
    try:
        encoded = normalized_content.encode("utf-8", errors="strict")
    except UnicodeError as error:
        raise ServiceError("validation_error", "Document content must be valid UTF-8.", 422) from error
    if len(encoded) > MAX_DOCUMENT_BYTES:
        raise ServiceError("document_too_large", "Documents are limited to 1 MB.", 413)
    if "\x00" in normalized_content:
        raise ServiceError("validation_error", "Document content contains an invalid character.", 422)
    return normalized_title, normalized_content


def chunk_markdown(content: str, *, chunk_chars: int = MAX_CHUNK_CHARS,
                   overlap_chars: int = CHUNK_OVERLAP_CHARS) -> list[str]:
    """Split by Markdown heading/paragraph boundaries, with bounded overlap."""
    if not isinstance(content, str) or not content.strip():
        return []
    if not 200 <= chunk_chars <= 4000:
        raise ValueError("chunk_chars must be between 200 and 4000")
    if not 0 <= overlap_chars < chunk_chars // 2:
        raise ValueError("overlap_chars must be less than half the chunk size")

    sections = re.split(r"(?m)(?=^#{1,6}\s+)", content.strip())
    chunks: list[str] = []
    for section in sections:
        section = section.strip()
        if not section:
            continue
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", section) if p.strip()]
        current = ""
        for paragraph in paragraphs:
            if len(paragraph) <= chunk_chars:
                candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
                if len(candidate) <= chunk_chars:
                    current = candidate
                    continue
                if current:
                    chunks.append(current)
                current = paragraph
                continue

            if current:
                chunks.append(current)
                current = ""
            start = 0
            while start < len(paragraph):
                end = min(start + chunk_chars, len(paragraph))
                if end < len(paragraph):
                    boundary = paragraph.rfind(" ", start + chunk_chars // 2, end)
                    if boundary > start:
                        end = boundary
                piece = paragraph[start:end].strip()
                if piece:
                    chunks.append(piece)
                if end >= len(paragraph):
                    break
                start = max(start + 1, end - overlap_chars)
        if current:
            chunks.append(current)
    return chunks


def validate_embeddings(vectors: Any, expected: int) -> list[list[float]]:
    if not isinstance(vectors, (list, tuple)) or len(vectors) != expected:
        raise ServiceError("embedding_error", "Embedding provider returned an invalid vector count.", 503)
    result: list[list[float]] = []
    for vector in vectors:
        if not isinstance(vector, (list, tuple)) or len(vector) != MAX_EMBEDDING_DIMENSIONS:
            raise ServiceError("embedding_error", "Embeddings must contain exactly 384 dimensions.", 503)
        normalized = []
        for value in vector:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ServiceError("embedding_error", "Embedding contains a non-finite value.", 503)
            normalized.append(float(value))
        result.append(normalized)
    return result


def _vector_literal(vector: Iterable[float]) -> str:
    return "[" + ",".join(format(value, ".8g") for value in vector) + "]"


def _checksum(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class KnowledgeBaseService:
    """Admin-managed KB operations, always bound to verified tenant identity."""

    def __init__(self, pool: Any, embedder: Any):
        self.pool = pool
        self.embedder = embedder

    def _prepare(self, content: str) -> tuple[list[str], list[list[float]], str]:
        chunks = chunk_markdown(content)
        if not chunks:
            raise ServiceError("validation_error", "Document has no indexable content.", 422)
        try:
            raw = self.embedder.embed_documents(chunks)
        except Exception as error:
            raise ServiceError("embedding_unavailable", "Knowledge indexing is temporarily unavailable.", 503) from error
        return chunks, validate_embeddings(raw, len(chunks)), _checksum(content)

    @staticmethod
    def _insert_chunks(conn: Any, org_id: UUID, document_id: UUID, version: int,
                       chunks: list[str], vectors: list[list[float]]) -> None:
        for ordinal, (body, vector) in enumerate(zip(chunks, vectors, strict=True)):
            conn.execute(
                """INSERT INTO public.kb_chunks
                   (org_id, document_id, version, ordinal, content, embedding, tsv)
                   VALUES (%s, %s, %s, %s, %s, %s::extensions.vector,
                           pg_catalog.to_tsvector('simple', %s))""",
                (org_id, document_id, version, ordinal, body,
                 _vector_literal(vector), body),
            )

    def create_document(self, user_id: UUID, org_id: UUID, *, title: str,
                        content: str, idempotency_key: str,
                        request_id: str | None = None) -> dict[str, Any]:
        title, content = validate_document(title, content)
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
        chunks, vectors, checksum = self._prepare(content)
        request = {"title": title, "content_checksum": checksum}
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
            conn.execute("SELECT id FROM public.organizations WHERE id = %s FOR UPDATE", (org_id,))
            digest, replay = _idempotency_begin(conn, org_id, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            count = conn.execute(
                "SELECT count(*) AS total FROM public.kb_documents WHERE org_id = %s",
                (org_id,),
            ).fetchone()["total"]
            if count >= MAX_DOCUMENTS_PER_ORG:
                raise ServiceError("document_limit", "An organization may have at most 200 KB documents.", 409)
            row = conn.execute(
                """INSERT INTO public.kb_documents
                   (org_id, title, owner_id, status, current_version)
                   VALUES (%s, %s, %s, 'draft', 1)
                   RETURNING id, title, status, current_version, created_at, updated_at""",
                (org_id, title, user_id),
            ).fetchone()
            document_id = row["id"]
            conn.execute(
                """INSERT INTO public.kb_document_versions
                   (org_id, document_id, version, title, checksum, status, created_by)
                   VALUES (%s, %s, 1, %s, %s, 'draft', %s)""",
                (org_id, document_id, title, checksum, user_id),
            )
            self._insert_chunks(conn, org_id, document_id, 1, chunks, vectors)
            result = _json(row) | {"chunk_count": len(chunks)}
            _audit(conn, org_id, user_id, "kb.document.created", "kb_document",
                   str(document_id), request_id)
            _idempotency_finish(conn, org_id, user_id, idempotency_key, digest, result)
            return result

    def update_document(self, user_id: UUID, org_id: UUID, document_id: UUID, *,
                        title: str, content: str, idempotency_key: str,
                        request_id: str | None = None) -> dict[str, Any]:
        title, content = validate_document(title, content)
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
        chunks, vectors, checksum = self._prepare(content)
        request = {"document_id": str(document_id), "title": title, "content_checksum": checksum}
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
            digest, replay = _idempotency_begin(conn, org_id, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            document = conn.execute(
                "SELECT id FROM public.kb_documents WHERE org_id = %s AND id = %s FOR UPDATE",
                (org_id, document_id),
            ).fetchone()
            if document is None:
                raise ServiceError("not_found", "Knowledge document not found.", 404)
            version = conn.execute(
                """SELECT COALESCE(max(version), 0) + 1 AS next_version
                   FROM public.kb_document_versions
                   WHERE org_id = %s AND document_id = %s""",
                (org_id, document_id),
            ).fetchone()["next_version"]
            conn.execute(
                """INSERT INTO public.kb_document_versions
                   (org_id, document_id, version, title, checksum, status, created_by)
                   VALUES (%s, %s, %s, %s, %s, 'draft', %s)""",
                (org_id, document_id, version, title, checksum, user_id),
            )
            self._insert_chunks(conn, org_id, document_id, version, chunks, vectors)
            conn.execute(
                "UPDATE public.kb_documents SET updated_at = now() WHERE org_id = %s AND id = %s",
                (org_id, document_id),
            )
            result = {"id": str(document_id), "version": version, "title": title,
                      "status": "draft", "chunk_count": len(chunks)}
            _audit(conn, org_id, user_id, "kb.document.version_created", "kb_document",
                   str(document_id), request_id)
            _idempotency_finish(conn, org_id, user_id, idempotency_key, digest, result)
            return result

    def list_documents(self, user_id: UUID, org_id: UUID, *, cursor: UUID | None = None,
                       limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("validation_error", "limit must be between 1 and 100.", 422)
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            rows = conn.execute(
                """SELECT d.id, d.title, d.status, d.current_version, d.created_at, d.updated_at,
                          v.version AS latest_version, v.title AS latest_title, v.status AS latest_status
                   FROM public.kb_documents d
                   LEFT JOIN LATERAL (
                     SELECT version, title, status FROM public.kb_document_versions
                     WHERE org_id = d.org_id AND document_id = d.id
                     ORDER BY version DESC LIMIT 1
                   ) v ON true
                   WHERE d.org_id = %s AND (%s::uuid IS NULL OR d.id < %s)
                   ORDER BY d.id DESC LIMIT %s""",
                (org_id, cursor, cursor, limit + 1),
            ).fetchall()
            return [_json(row) for row in rows]

    def get_document(self, user_id: UUID, org_id: UUID, document_id: UUID) -> dict[str, Any]:
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            row = conn.execute(
                """SELECT id, title, status, current_version, created_at, updated_at
                   FROM public.kb_documents WHERE org_id = %s AND id = %s""",
                (org_id, document_id),
            ).fetchone()
            if row is None:
                raise ServiceError("not_found", "Knowledge document not found.", 404)
            versions = conn.execute(
                """SELECT version, title, checksum, status, created_at, published_at
                   FROM public.kb_document_versions
                   WHERE org_id = %s AND document_id = %s
                   ORDER BY version DESC""",
                (org_id, document_id),
            ).fetchall()
            return {"document": _json(row), "versions": [_json(item) for item in versions]}

    def preview(self, user_id: UUID, org_id: UUID, document_id: UUID,
                version: int) -> dict[str, Any]:
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise ServiceError("validation_error", "version must be positive.", 422)
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
            row = conn.execute(
                """SELECT v.title, v.status, c.ordinal, c.content
                   FROM public.kb_document_versions v
                   JOIN public.kb_chunks c
                     ON c.org_id = v.org_id AND c.document_id = v.document_id
                    AND c.version = v.version
                   WHERE v.org_id = %s AND v.document_id = %s AND v.version = %s
                   ORDER BY c.ordinal""",
                (org_id, document_id, version),
            ).fetchall()
            if not row:
                raise ServiceError("not_found", "Knowledge document version not found.", 404)
            return {"document_id": str(document_id), "version": version,
                    "title": row[0]["title"], "status": row[0]["status"],
                    "passages": [item["content"] for item in row]}

    def publish(self, user_id: UUID, org_id: UUID, document_id: UUID, version: int,
                *, request_id: str | None = None) -> dict[str, Any]:
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise ServiceError("validation_error", "version must be positive.", 422)
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
            document = conn.execute(
                "SELECT id FROM public.kb_documents WHERE org_id = %s AND id = %s FOR UPDATE",
                (org_id, document_id),
            ).fetchone()
            if document is None:
                raise ServiceError("not_found", "Knowledge document not found.", 404)
            row = conn.execute(
                """SELECT title, status FROM public.kb_document_versions
                   WHERE org_id = %s AND document_id = %s AND version = %s
                   FOR UPDATE""",
                (org_id, document_id, version),
            ).fetchone()
            if row is None:
                raise ServiceError("not_found", "Knowledge document version not found.", 404)
            if row["status"] != "draft":
                raise ServiceError("version_not_draft", "Only a draft version can be published.", 409)
            has_chunks = conn.execute(
                """SELECT 1 FROM public.kb_chunks
                   WHERE org_id = %s AND document_id = %s AND version = %s LIMIT 1""",
                (org_id, document_id, version),
            ).fetchone()
            if has_chunks is None:
                raise ServiceError("empty_version", "An empty version cannot be published.", 409)
            conn.execute(
                """UPDATE public.kb_document_versions
                   SET status = 'published', published_at = COALESCE(published_at, now())
                   WHERE org_id = %s AND document_id = %s AND version = %s""",
                (org_id, document_id, version),
            )
            conn.execute(
                """UPDATE public.kb_documents
                   SET title = %s, status = 'published', current_version = %s, updated_at = now()
                   WHERE org_id = %s AND id = %s""",
                (row["title"], version, org_id, document_id),
            )
            _audit(conn, org_id, user_id, "kb.document.published", "kb_document",
                   f"{document_id}:{version}", request_id)
            return {"id": str(document_id), "version": version, "title": row["title"], "status": "published"}

    def rollback(self, user_id: UUID, org_id: UUID, document_id: UUID, target_version: int,
                 *, idempotency_key: str, request_id: str | None = None) -> dict[str, Any]:
        if isinstance(target_version, bool) or not isinstance(target_version, int) or target_version < 1:
            raise ServiceError("validation_error", "version must be positive.", 422)
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
            digest, replay = _idempotency_begin(
                conn, org_id, user_id, idempotency_key,
                {"document_id": str(document_id), "rollback_to": target_version},
            )
            if replay is not None:
                return replay
            document = conn.execute(
                "SELECT id FROM public.kb_documents WHERE org_id = %s AND id = %s FOR UPDATE",
                (org_id, document_id),
            ).fetchone()
            if document is None:
                raise ServiceError("not_found", "Knowledge document not found.", 404)
            source = conn.execute(
                """SELECT title, checksum FROM public.kb_document_versions
                   WHERE org_id = %s AND document_id = %s AND version = %s
                     AND status = 'published' FOR SHARE""",
                (org_id, document_id, target_version),
            ).fetchone()
            if source is None:
                raise ServiceError("not_found", "Published rollback version not found.", 404)
            version = conn.execute(
                """SELECT COALESCE(max(version), 0) + 1 AS next_version
                   FROM public.kb_document_versions
                   WHERE org_id = %s AND document_id = %s""",
                (org_id, document_id),
            ).fetchone()["next_version"]
            conn.execute(
                """INSERT INTO public.kb_document_versions
                   (org_id, document_id, version, title, checksum, status, created_by)
                   VALUES (%s, %s, %s, %s, %s, 'draft', %s)""",
                (org_id, document_id, version, source["title"], source["checksum"], user_id),
            )
            conn.execute(
                """INSERT INTO public.kb_chunks
                   (org_id, document_id, version, ordinal, content, embedding, tsv)
                   SELECT org_id, document_id, %s, ordinal, content, embedding, tsv
                   FROM public.kb_chunks
                   WHERE org_id = %s AND document_id = %s AND version = %s""",
                (version, org_id, document_id, target_version),
            )
            conn.execute(
                """UPDATE public.kb_document_versions
                   SET status = 'published', published_at = now()
                   WHERE org_id = %s AND document_id = %s AND version = %s""",
                (org_id, document_id, version),
            )
            conn.execute(
                """UPDATE public.kb_documents
                   SET title = %s, status = 'published', current_version = %s, updated_at = now()
                   WHERE org_id = %s AND id = %s""",
                (source["title"], version, org_id, document_id),
            )
            _audit(conn, org_id, user_id, "kb.document.rolled_back", "kb_document",
                   f"{document_id}:{target_version}->{version}", request_id)
            result = {"id": str(document_id), "version": version,
                      "restored_from": target_version, "title": source["title"], "status": "published"}
            _idempotency_finish(conn, org_id, user_id, idempotency_key, digest, result)
            return result

    def get_citation(self, user_id: UUID, org_id: UUID, chunk_id: UUID) -> dict[str, Any]:
        """Return one exact passage only when it belongs to the active published KB."""
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            row = conn.execute(
                """SELECT c.id::text AS id, d.id::text AS document_id, d.title,
                          c.version, c.ordinal, c.content
                   FROM public.kb_chunks c
                   JOIN public.kb_documents d
                     ON d.org_id = c.org_id AND d.id = c.document_id
                   WHERE c.org_id = %s AND c.id = %s
                     AND d.status = 'published'
                     AND c.version = d.current_version""",
                (org_id, chunk_id),
            ).fetchone()
            if row is None:
                raise ServiceError("not_found", "Citation not found.", 404)
            return _json(row)

    def archive(self, user_id: UUID, org_id: UUID, document_id: UUID,
                *, request_id: str | None = None) -> None:
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
            changed = conn.execute(
                """UPDATE public.kb_documents SET status = 'archived', updated_at = now()
                   WHERE org_id = %s AND id = %s RETURNING id""",
                (org_id, document_id),
            ).fetchone()
            if changed is None:
                raise ServiceError("not_found", "Knowledge document not found.", 404)
            _audit(conn, org_id, user_id, "kb.document.archived", "kb_document",
                   str(document_id), request_id)


def retrieve_hybrid_for_org(pool: Any, user_id: UUID, org_id: UUID, query: str,
                            query_embedding: list[float], *, k: int = MAX_SEARCH_RESULTS) -> list[Any]:
    """Tenant-scoped pgvector + full-text reciprocal-rank-fusion retrieval."""
    from types import SimpleNamespace

    if not isinstance(query, str) or not query.strip() or len(query) > 4000:
        raise ServiceError("validation_error", "Retrieval query is invalid.", 422)
    if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= MAX_SEARCH_RESULTS:
        raise ServiceError("validation_error", "Retrieval limit must be between 1 and 5.", 422)
    vector = validate_embeddings([query_embedding], 1)[0]
    literal = _vector_literal(vector)
    sql = """WITH vector_ranked AS (
      SELECT c.id, row_number() OVER (ORDER BY c.embedding OPERATOR(extensions.<=>) %s::extensions.vector) AS rank
      FROM public.kb_chunks c
      JOIN public.kb_documents d ON d.org_id = c.org_id AND d.id = c.document_id
      WHERE c.org_id = %s AND d.status = 'published'
        AND c.version = d.current_version AND c.embedding IS NOT NULL
      ORDER BY c.embedding OPERATOR(extensions.<=>) %s::extensions.vector LIMIT 30
    ), text_ranked AS (
      SELECT c.id, row_number() OVER (
        ORDER BY pg_catalog.ts_rank(c.tsv, pg_catalog.plainto_tsquery('simple', %s)) DESC
      ) AS rank
      FROM public.kb_chunks c
      JOIN public.kb_documents d ON d.org_id = c.org_id AND d.id = c.document_id
      WHERE c.org_id = %s AND d.status = 'published'
        AND c.version = d.current_version
        AND c.tsv @@ pg_catalog.plainto_tsquery('simple', %s)
      ORDER BY pg_catalog.ts_rank(c.tsv, pg_catalog.plainto_tsquery('simple', %s)) DESC
      LIMIT 30
    ), fused AS (
      SELECT id, sum(score) AS score FROM (
        SELECT id, 1.0 / (%s + rank) AS score FROM vector_ranked
        UNION ALL
        SELECT id, 1.0 / (%s + rank) AS score FROM text_ranked
      ) ranked GROUP BY id
    )
    SELECT c.id::text AS chunk_id, d.id::text AS document_id, d.title,
           c.version, c.ordinal, c.content, fused.score
    FROM fused
    JOIN public.kb_chunks c ON c.id = fused.id
    JOIN public.kb_documents d ON d.org_id = c.org_id AND d.id = c.document_id
    WHERE c.org_id = %s AND d.status = 'published' AND c.version = d.current_version
    ORDER BY fused.score DESC, c.id LIMIT %s"""
    with pool.transaction(user_id, org_id) as conn:
        _membership(conn, user_id, org_id)
        rows = conn.execute(
            sql, (literal, org_id, literal, query.strip(), org_id,
                  query.strip(), query.strip(), RRF_CONSTANT, RRF_CONSTANT, org_id, k),
        ).fetchall()
    return [
        SimpleNamespace(
            page_content=row["content"],
            metadata={"id": str(row["chunk_id"]), "document_id": str(row["document_id"]),
                      "title": row["title"], "version": row["version"],
                      "ordinal": row["ordinal"], "score": float(row["score"])},
        )
        for row in rows
    ]
