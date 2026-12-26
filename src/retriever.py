"""ChromaDB retrieval helpers with bounded inputs and cold-start indexing."""
from __future__ import annotations
import os
from functools import lru_cache
from langchain_chroma import Chroma
from src.ingest import COLLECTION, PERSIST_DIR, ensure_index, get_embeddings

@lru_cache(maxsize=1)
def get_store() -> Chroma:
    """Open the collection after ensuring it matches the packaged KB."""
    ensure_index()
    return Chroma(collection_name=COLLECTION, embedding_function=get_embeddings(), persist_directory=PERSIST_DIR)

def retrieve(query: str, k: int | None = None):
    """Return a bounded number of relevant knowledge documents."""
    if not isinstance(query, str) or not query.strip():
        return []
    try:
        requested_k = k if k is not None else int(os.getenv("RETRIEVAL_K", "3"))
    except (TypeError, ValueError):
        requested_k = 3
    if isinstance(requested_k, bool) or not isinstance(requested_k, int) or requested_k < 1:
        raise ValueError("retrieval k must be a positive integer")
    return get_store().similarity_search(query[:4000], k=min(requested_k, 10))
