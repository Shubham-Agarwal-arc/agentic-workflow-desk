from pathlib import Path
from src import ingest


def test_chunks_yield_paragraphs_and_source_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "KB_DIR", tmp_path)
    (tmp_path / "sample.md").write_text("# Title\n\nFirst paragraph.\n\nSecond paragraph.", encoding="utf-8")
    (tmp_path / "ignored.txt").write_text("not indexed", encoding="utf-8")

    result = list(ingest.chunks())

    assert result == [
        ("# Title", {"source": "sample.md", "chunk": 0}),
        ("First paragraph.", {"source": "sample.md", "chunk": 1}),
        ("Second paragraph.", {"source": "sample.md", "chunk": 2}),
    ]
