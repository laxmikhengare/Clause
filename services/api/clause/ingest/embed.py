"""Local embeddings via sentence-transformers (§9.3).

BAAI/bge-large-en-v1.5, 1024-dim, CPU, free per query. Two details the plan calls out:
- The bge query prefix goes on the QUERY side only, never on documents. Forgetting this quietly
  costs several points of recall — so documents and queries use different entry points here.
- Vectors are L2-normalised so cosine distance matches the pgvector vector_cosine_ops index.
"""

from __future__ import annotations

from functools import lru_cache

from clause.config import get_settings


@lru_cache
def _model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(get_settings().embedding_model)


def embed_documents(texts: list[str], batch_size: int = 32) -> list[list[float]]:
    """Embed chunk texts (no prefix)."""
    if not texts:
        return []
    vecs = _model().encode(
        texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False
    )
    return [v.tolist() for v in vecs]


def embed_query(question: str) -> list[float]:
    """Embed a search query — with the bge query prefix."""
    text = get_settings().query_prefix + question
    vec = _model().encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
    return vec.tolist()
