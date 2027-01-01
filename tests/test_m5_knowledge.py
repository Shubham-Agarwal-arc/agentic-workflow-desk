from __future__ import annotations

import math

import pytest

from src.m3_services import ServiceError
from src.m5_knowledge import (
    MAX_DOCUMENT_BYTES,
    MAX_EMBEDDING_DIMENSIONS,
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
