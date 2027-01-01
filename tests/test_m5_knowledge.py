from __future__ import annotations

import math

import pytest

from src.m3_services import ServiceError
from src.m5_knowledge import (
    MAX_DOCUMENT_BYTES,
    MAX_EMBEDDING_DIMENSIONS,
    retrieve_hybrid_for_org,
    chunk_markdown,
    validate_document,
    validate_embeddings,
)


def test_document_validation_normalizes_newlines_and_whitespace():
    title, content = validate_document("  VPN setup  ", "  # VPN\r\n\r\nUse the approved client.  ")
    assert title == "VPN setup"
    assert content == "# VPN\n\nUse the approved client."


def test_document_validation_rejects_blank_and_non_text():
    with pytest.raises(ServiceError) as blank:
        validate_document("Title", "  \n ")
    assert blank.value.status == 422
    with pytest.raises(ServiceError):
        validate_document("Title", b"not text")


def test_document_validation_enforces_one_megabyte_utf8_limit():
    with pytest.raises(ServiceError) as error:
        validate_document("Large", "x" * (MAX_DOCUMENT_BYTES + 1))
    assert error.value.status == 413


def test_chunking_preserves_heading_context_and_bounds_passages():
    source = "# VPN setup\n\nUse the approved client.\n\n## Troubleshooting\n\n" + (
        "Check the gateway and MFA prompt. " * 140
    )
    chunks = chunk_markdown(source)
    assert len(chunks) >= 3
    assert all(0 < len(chunk) <= 1500 for chunk in chunks)
    assert any("# VPN setup" in chunk for chunk in chunks)
    assert any("## Troubleshooting" in chunk for chunk in chunks)


def test_chunking_rejects_unsafe_overlap_configuration():
    with pytest.raises(ValueError):
        chunk_markdown("some text", chunk_chars=200, overlap_chars=100)


def test_embedding_validation_requires_exact_384_dimensions():
    vector = [0.0] * MAX_EMBEDDING_DIMENSIONS
    assert validate_embeddings([vector], 1) == [vector]
    with pytest.raises(ServiceError):
        validate_embeddings([[0.0] * 383], 1)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), True, "0.1"])
def test_embedding_validation_rejects_non_finite_or_non_numeric_values(bad):
    vector = [0.0] * MAX_EMBEDDING_DIMENSIONS
    vector[17] = bad
    with pytest.raises(ServiceError):
        validate_embeddings([vector], 1)



def test_hybrid_retrieval_is_org_and_published_version_scoped():
    class Cursor:
        def __init__(self, rows):
            self.rows = rows

        def fetchone(self):
            return self.rows[0] if self.rows else None

        def fetchall(self):
            return self.rows

    class Connection:
        def __init__(self):
            self.calls = []

        def execute(self, sql, params=()):
            self.calls.append((sql, params))
            if "SELECT role FROM public.memberships" in sql:
                return Cursor([{"role": "requester"}])
            return Cursor([{
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "title": "VPN",
                "version": 2,
                "ordinal": 0,
                "content": "Use the company VPN client.",
                "score": 0.03,
            }])

    class Pool:
        def __init__(self):
            self.connection = Connection()

        class Transaction:
            def __init__(self, conn):
                self.conn = conn

            def __enter__(self):
                return self.conn

            def __exit__(self, *args):
                return False

        def transaction(self, user_id, org_id):
            return self.Transaction(self.connection)

    pool = Pool()
    result = retrieve_hybrid_for_org(
        pool, "verified-user", "verified-org", "VPN setup",
        [0.0] * MAX_EMBEDDING_DIMENSIONS,
    )
    assert result[0].page_content == "Use the company VPN client."
    assert result[0].metadata["id"] == "chunk-1"
    sql, params = pool.connection.calls[-1]
    assert "c.org_id = %s" in sql
    assert "d.status = 'published'" in sql
    assert "c.version = d.current_version" in sql
    assert "OPERATOR(extensions.<=>)" in sql
    assert params[-1] == 5


def test_knowledge_api_models_reject_identity_fields_and_bad_versions():
    from pydantic import ValidationError
    from src.m5_api import KnowledgeDocumentCreate, KnowledgeVersionAction

    model = KnowledgeDocumentCreate.model_validate({
        "title": "VPN", "content": "# VPN\\n\\nUse the approved client."
    })
    assert model.title == "VPN"
    with pytest.raises(ValidationError):
        KnowledgeDocumentCreate.model_validate({
            "title": "VPN", "content": "Text", "org_id": "attacker-org"
        })
    with pytest.raises(ValidationError):
        KnowledgeVersionAction.model_validate({"version": 0})
    with pytest.raises(ValidationError):
        KnowledgeVersionAction.model_validate({"version": 1, "org_id": "attacker-org"})



def test_document_validation_enforces_byte_limit_for_multibyte_utf8():
    content = "é" * ((MAX_DOCUMENT_BYTES // 2) + 1)
    assert len(content) < MAX_DOCUMENT_BYTES
    with pytest.raises(ServiceError) as error:
        validate_document("Unicode document", content)
    assert error.value.status == 413



def test_citation_lookup_is_tenant_scoped_and_current_published_only():
    from src.m5_knowledge import KnowledgeBaseService

    class Cursor:
        def __init__(self, row=None):
            self.row = row

        def fetchone(self):
            return self.row

    class Connection:
        def __init__(self):
            self.calls = []

        def execute(self, sql, params=()):
            self.calls.append((sql, params))
            if "SELECT role FROM public.memberships" in sql:
                return Cursor({"role": "requester"})
            return Cursor({
                "id": "chunk-1", "document_id": "doc-1", "title": "VPN",
                "version": 3, "ordinal": 1, "content": "Use the managed VPN client.",
            })

    class Pool:
        def __init__(self):
            self.conn = Connection()

        class Transaction:
            def __init__(self, conn):
                self.conn = conn

            def __enter__(self):
                return self.conn

            def __exit__(self, *args):
                return False

        def transaction(self, user_id, org_id):
            return self.Transaction(self.conn)

    pool = Pool()
    service = KnowledgeBaseService(pool, embedder=None)
    result = service.get_citation("verified-user", "verified-org", "chunk-1")
    assert result["content"] == "Use the managed VPN client."
    sql, params = pool.conn.calls[-1]
    assert "c.org_id = %s" in sql
    assert "d.status = 'published'" in sql
    assert "c.version = d.current_version" in sql
    assert params == ("verified-org", "chunk-1")
