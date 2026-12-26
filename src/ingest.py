"""Ingest Markdown helpdesk articles into a persistent Chroma collection."""
from __future__ import annotations

import os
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


def chunks():
    """Yield paragraph-sized documents with stable source metadata."""
    for path in sorted(KB_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        for index, paragraph in enumerate(
            part.strip() for part in text.split("\n\n") if part.strip()
        ):
            yield paragraph, {"source": path.name, "chunk": index}


def ingest() -> int:
    """Rebuild the collection from the current KB, avoiding duplicate chunks."""
    items = list(chunks())
    if not items:
        raise RuntimeError(f"No Markdown knowledge articles found in {KB_DIR}")
    store = Chroma(
        collection_name=COLLECTION,
        embedding_function=get_embeddings(),
        persist_directory=PERSIST_DIR,
    )
    existing = store.get()
    if existing.get("ids"):
        store.delete(ids=existing["ids"])
    store.add_texts(
        texts=[text for text, _ in items],
        metadatas=[metadata for _, metadata in items],
        ids=[f"{meta['source']}::{meta['chunk']}" for _, meta in items],
    )
    return len(items)


def main() -> None:
    count = ingest()
    print(f"Indexed {count} chunks into {PERSIST_DIR}")


if __name__ == "__main__":
    main()
