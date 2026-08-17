"""Central configuration, loaded from the environment (.env in dev)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),  # works from repo root or services/api
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "postgresql+psycopg://clause:clause@localhost:5432/clause"

    # Anthropic
    anthropic_api_key: str = ""
    usd_inr: float = 88.0

    # Local models (sentence-transformers, CPU)
    embedding_model: str = "BAAI/bge-large-en-v1.5"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    embedding_dim: int = 1024  # bge-large-en-v1.5 output size

    # bge models want this prefix on the QUERY side only (not documents).
    query_prefix: str = "Represent this sentence for searching relevant passages: "

    # Chunking — selectable so the ablation can turn structure on/off.
    chunk_strategy: str = "structure_aware"  # 'structure_aware' | 'naive'
    chunk_target_tokens: int = 500
    chunk_overlap_tokens: int = 80
    naive_chunk_chars: int = 500

    # Langfuse (optional)
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
