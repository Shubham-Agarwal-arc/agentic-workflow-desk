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


class _FakeStore:
    def __init__(self):
        self.ids = []
        self.metadatas = []
        self.add_calls = 0
        self.delete_calls = 0

    def get(self, include):
        return {"ids": list(self.ids), "metadatas": list(self.metadatas)}

    def delete(self, ids):
        self.delete_calls += 1
        self.ids = []
        self.metadatas = []

    def add_texts(self, texts, metadatas, ids):
        self.add_calls += 1
        self.ids = list(ids)
        self.metadatas = list(metadatas)


def test_ensure_index_builds_once_and_rebuilds_when_kb_changes(monkeypatch):
    store = _FakeStore()
    items = [("VPN setup steps", {"source": "vpn.md", "chunk": 0})]
    monkeypatch.setattr(ingest, "chunks", lambda: list(items))
    monkeypatch.setattr(ingest, "_open_store", lambda: store)
    ingest.ensure_index.cache_clear()
    try:
        assert ingest.ensure_index() == 1
        assert store.add_calls == 1
        assert ingest.ensure_index() == 1
        assert store.add_calls == 1

        items.append(("Wi-Fi troubleshooting", {"source": "wifi.md", "chunk": 0}))
        ingest.ensure_index.cache_clear()
        assert ingest.ensure_index() == 2
        assert store.delete_calls == 1
        assert store.add_calls == 2
        assert len(store.ids) == 2
    finally:
        ingest.ensure_index.cache_clear()
