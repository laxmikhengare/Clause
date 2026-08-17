"""SQLAlchemy models mirroring the schema in CLAUSE-BUILD-PLAN.pdf §8.

The authoritative DDL lives in the Alembic migration (raw SQL, so generated columns,
the HNSW index, and the pgvector extension are created exactly as specified). These ORM
models mirror those tables for application use.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    Boolean,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Float,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from clause.config import get_settings

EMBEDDING_DIM = get_settings().embedding_dim


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = _uuid_pk()
    insurer: Mapped[str] = mapped_column(Text, nullable=False)
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    uin: Mapped[str | None] = mapped_column(Text)  # IRDAI Unique ID, if printed
    version_label: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    downloaded_at: Mapped[date] = mapped_column(Date, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_scanned: Mapped[bool] = mapped_column(Boolean, nullable=False)  # needed OCR?
    parse_version: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    chunks: Mapped[list["Chunk"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_index"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # text | table | list | heading
    section_path: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    clause_ref: Mapped[str | None] = mapped_column(Text)  # e.g. "4.2(b)"
    page_start: Mapped[int] = mapped_column(Integer, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False)
    bbox: Mapped[dict | None] = mapped_column(JSONB)  # {page, x0, y0, x1, y1} for highlighting
    content: Mapped[str] = mapped_column(Text, nullable=False)  # what the model reads (raw text)
    content_md: Mapped[str | None] = mapped_column(Text)  # tables kept as markdown
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    # DB-generated full-text vector; read-only from the ORM.
    tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', content)", persisted=True),
    )

    document: Mapped["Document"] = relationship(back_populates="chunks")


class Query(Base):
    __tablename__ = "queries"

    id: Mapped[uuid.UUID] = _uuid_pk()
    document_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    sub_queries: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)  # which pipeline variant
    answer: Mapped[str | None] = mapped_column(Text)
    refused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    refusal_reason: Mapped[str | None] = mapped_column(Text)
    cost_inr: Mapped[float] = mapped_column(Numeric(10, 4), nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    trace_id: Mapped[str | None] = mapped_column(Text)  # Langfuse
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Retrieval(Base):
    """Which chunks were retrieved, and how they scored at each stage.

    This table is what makes retrieval measurable. Do not skip it.
    """

    __tablename__ = "retrievals"

    id: Mapped[uuid.UUID] = _uuid_pk()
    query_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("queries.id", ondelete="CASCADE"), nullable=False
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("chunks.id"), nullable=False)
    dense_rank: Mapped[int | None] = mapped_column(Integer)
    lexical_rank: Mapped[int | None] = mapped_column(Integer)
    fused_rank: Mapped[int | None] = mapped_column(Integer)
    rerank_score: Mapped[float | None] = mapped_column(Float)  # DB column is REAL (see migration)
    final_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    used_in_answer: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Citation(Base):
    """Each sentence of the answer, with what it cites."""

    __tablename__ = "citations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    query_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("queries.id", ondelete="CASCADE"), nullable=False
    )
    sentence_ix: Mapped[int] = mapped_column(Integer, nullable=False)
    sentence: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("chunks.id"))


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    config_name: Mapped[str] = mapped_column(Text, nullable=False)  # e.g. "hybrid+rerank"
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    git_sha: Mapped[str | None] = mapped_column(Text)
    question_count: Mapped[int] = mapped_column(Integer, nullable=False)
    metrics: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvalResult(Base):
    __tablename__ = "eval_results"
    __table_args__ = (UniqueConstraint("eval_run_id", "question_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    eval_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[str] = mapped_column(Text, nullable=False)
    query_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("queries.id"))
    gold_chunk_hit_at: Mapped[int | None] = mapped_column(Integer)  # rank of correct clause; NULL = missed
    answer_correct: Mapped[bool | None] = mapped_column(Boolean)
    citation_correct: Mapped[bool | None] = mapped_column(Boolean)
    hallucinated: Mapped[bool | None] = mapped_column(Boolean)
    refused: Mapped[bool | None] = mapped_column(Boolean)
    should_refuse: Mapped[bool | None] = mapped_column(Boolean)
    judge_reason: Mapped[str | None] = mapped_column(Text)
    cost_inr: Mapped[float | None] = mapped_column(Numeric(10, 4))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
