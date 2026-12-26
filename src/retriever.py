"""ChromaDB retrieval helpers."""
from __future__ import annotations

import os
from langchain_chroma import Chroma
from src.ingest import COLLECTION, PERSIST_DIR, get_embeddings


def get_store() -> Chroma:
    """Open the persistent helpdesk knowledge collection."""
    return Chroma(
        collection_name=COLLECTION,
        embedding_function=get_embeddings(),
        persist_directory=PERSIST_DIR,
    )


def retrieve(query: str, k: int | None = None):
    """Return the top-k relevant knowledge documents."""
    if not query.strip():
        return []
    top_k = k or int(os.getenv("RETRIEVAL_K", "3"))
    return get_store().similarity_search(query, k=top_k)
