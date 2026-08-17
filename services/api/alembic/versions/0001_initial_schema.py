"""initial schema — documents, chunks, queries, retrievals, citations, eval_runs, eval_results

Raw SQL straight from CLAUSE-BUILD-PLAN.pdf §8, so generated columns, the HNSW index,
and the pgvector extension are created exactly as specified (Alembic autogenerate can't
express these reliably).

Revision ID: 0001
Revises:
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    op.execute(
        """
        CREATE TABLE documents (
          id            UUID PRIMARY KEY,
          insurer       TEXT NOT NULL,
          product_name  TEXT NOT NULL,
          uin           TEXT,
          version_label TEXT,
          source_url    TEXT NOT NULL,
          downloaded_at DATE NOT NULL,
          page_count    INT NOT NULL,
          is_scanned    BOOLEAN NOT NULL,
          parse_version TEXT NOT NULL,
          created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE chunks (
          id            UUID PRIMARY KEY,
          document_id   UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          chunk_index   INT NOT NULL,
          kind          TEXT NOT NULL,
          section_path  TEXT[] NOT NULL,
          clause_ref    TEXT,
          page_start    INT NOT NULL,
          page_end      INT NOT NULL,
          bbox          JSONB,
          content       TEXT NOT NULL,
          content_md    TEXT,
          token_count   INT NOT NULL,
          embedding     vector(1024),
          tsv           tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
          UNIQUE (document_id, chunk_index)
        );
        """
    )
    op.execute("CREATE INDEX chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);")
    op.execute("CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);")
    op.execute("CREATE INDEX chunks_doc_idx ON chunks (document_id);")

    op.execute(
        """
        CREATE TABLE queries (
          id             UUID PRIMARY KEY,
          document_ids   UUID[] NOT NULL,
          question       TEXT NOT NULL,
          sub_queries    TEXT[],
          config         JSONB NOT NULL,
          answer         TEXT,
          refused        BOOLEAN NOT NULL DEFAULT false,
          refusal_reason TEXT,
          cost_inr       NUMERIC(10,4) NOT NULL DEFAULT 0,
          latency_ms     INT,
          trace_id       TEXT,
          created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE retrievals (
          id           UUID PRIMARY KEY,
          query_id     UUID NOT NULL REFERENCES queries(id) ON DELETE CASCADE,
          chunk_id     UUID NOT NULL REFERENCES chunks(id),
          dense_rank   INT,
          lexical_rank INT,
          fused_rank   INT,
          rerank_score REAL,
          final_rank   INT NOT NULL,
          used_in_answer BOOLEAN NOT NULL DEFAULT false
        );
        """
    )

    op.execute(
        """
        CREATE TABLE citations (
          id          UUID PRIMARY KEY,
          query_id    UUID NOT NULL REFERENCES queries(id) ON DELETE CASCADE,
          sentence_ix INT NOT NULL,
          sentence    TEXT NOT NULL,
          chunk_id    UUID REFERENCES chunks(id)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE eval_runs (
          id             UUID PRIMARY KEY,
          config_name    TEXT NOT NULL,
          config         JSONB NOT NULL,
          git_sha        TEXT,
          question_count INT NOT NULL,
          metrics        JSONB,
          status         TEXT NOT NULL,
          started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
          finished_at    TIMESTAMPTZ
        );
        """
    )

    op.execute(
        """
        CREATE TABLE eval_results (
          id                UUID PRIMARY KEY,
          eval_run_id       UUID NOT NULL REFERENCES eval_runs(id) ON DELETE CASCADE,
          question_id       TEXT NOT NULL,
          query_id          UUID REFERENCES queries(id),
          gold_chunk_hit_at INT,
          answer_correct    BOOLEAN,
          citation_correct  BOOLEAN,
          hallucinated      BOOLEAN,
          refused           BOOLEAN,
          should_refuse     BOOLEAN,
          judge_reason      TEXT,
          cost_inr          NUMERIC(10,4),
          latency_ms        INT,
          UNIQUE (eval_run_id, question_id)
        );
        """
    )


def downgrade() -> None:
    for table in (
        "eval_results",
        "eval_runs",
        "citations",
        "retrievals",
        "queries",
        "chunks",
        "documents",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
