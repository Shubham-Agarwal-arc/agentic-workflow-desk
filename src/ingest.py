"""Ingest and reproducibly rebuild Markdown helpdesk articles in Chroma."""
from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

load_dotenv()

ROOT = Path(__file__).resolve().parents[1]
KB_DIR = ROOT / "kb"
PERSIST_DIR = os.getenv("CHROMA_DIR", str(ROOT / "data" / "chroma"))
COLLECTION = os.getenv("CHROMA_COLLECTION", "helpdesk_kb")
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)


def get_embeddings() -> HuggingFaceEmbeddings:
    """Create the configured local sentence-transformer embedding model."""
    return HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)


@lru_cache(maxsize=1)
def get_onnx_embeddings() -> HuggingFaceEmbeddings:
    """Create the M5 embedding model with SentenceTransformers ONNX backend."""
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs={"backend": "onnx"},
        encode_kwargs={"normalize_embeddings": True},
    )


def chunks():
    """Yield paragraph-sized documents with stable source metadata."""
    for path in sorted(KB_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        for index, paragraph in enumerate(
            part.strip() for part in text.split("\n\n") if part.strip()
        ):
            yield paragraph, {"source": path.name, "chunk": index}


def _fingerprint(items: list[tuple[str, dict]]) -> str:
    digest = hashlib.sha256()
    for text, metadata in items:
        digest.update(metadata["source"].encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(metadata["chunk"]).encode("ascii"))
        digest.update(b"\0")
        digest.update(text.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def _open_store() -> Chroma:
    return Chroma(
        collection_name=COLLECTION,
        embedding_function=get_embeddings(),
        persist_directory=PERSIST_DIR,
    )


@lru_cache(maxsize=1)
def ensure_index() -> int:
    """Ensure Chroma matches the packaged KB; rebuild after an ephemeral cold start."""
    items = list(chunks())
    if not items:
        raise RuntimeError(f"No Markdown knowledge articles found in {KB_DIR}")
    fingerprint = _fingerprint(items)
    store = _open_store()
    existing = store.get(include=["metadatas"])
    ids = existing.get("ids") or []
    metadatas = existing.get("metadatas") or []
    if (
        len(ids) == len(items)
        and len(metadatas) == len(items)
        and all(meta and meta.get("kb_fingerprint") == fingerprint for meta in metadatas)
    ):
        return len(items)
    if ids:
        store.delete(ids=ids)
    store.add_texts(
        texts=[text for text, _ in items],
        metadatas=[{**meta, "kb_fingerprint": fingerprint} for _, meta in items],
        ids=[f"{meta['source']}::{meta['chunk']}" for _, meta in items],
    )
    return len(items)


def ingest() -> int:
    """Force a clean rebuild from the current versioned Markdown KB."""
    ensure_index.cache_clear()
    return ensure_index()


def main() -> None:
    count = ingest()
    print(f"Indexed {count} chunks into {PERSIST_DIR}")


if __name__ == "__main__":
    main()
