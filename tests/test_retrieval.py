import pytest
from src.retriever import retrieve


@pytest.mark.integration
def test_expected_password_source_is_retrieved():
    docs = retrieve("How long until a locked account unlocks automatically?", k=3)
    sources = [doc.metadata.get("source") for doc in docs]
    assert "password_reset.md" in sources
