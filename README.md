# Clause

**Ask a plain-English question about an Indian health-insurance policy and get an answer with the exact source clause highlighted beside it — and an honest refusal when the policy doesn't say.**

> ⚠️ **This is a research demo. Not insurance advice. Always confirm with your insurer.**

This was the problem statement of **Bajaj Finserv's HackRx 6.0** hackathon, and there are many public
solutions to it. Almost none of them measure anything. **This one does:** a 120-question hand-labelled
test set, a measured ablation table showing what each pipeline stage actually contributes, an honest
"where it fails" write-up, and CI that stops quality silently regressing.

---

## Ablation table

The centrepiece of this project. Each pipeline stage is a config flag; every row is the full test set
re-run with one thing turned on. **Row 1 is what a tutorial produces; the last row is what we built.**

| # | Configuration | recall@5 | MRR | Answer correct | Hallucination | Cost/query | p95 |
|---|---------------|----------|-----|----------------|---------------|-----------|-----|
| 1 | Naive (500-char chunks, dense only) | _pending M3_ | | | | | |
| 2 | + structure-aware chunking | | | | | | |
| 3 | + lexical search (hybrid, RRF) | | | | | | |
| 4 | + cross-encoder reranking | | | | | | |
| 5 | + query decomposition | | | | | | |
| 6 | + refusal gate + citation enforcement | | | | | | |

_Numbers land in Milestone 3, measured on the 120-question set and committed to `eval/results/baseline.json`._

---

## Why insurance policies

1. **Free and public** — every insurer must publish policy wordings as PDFs (IRDAI requires it).
2. **Genuinely hard** — sub-limit tables ("room rent capped at 1% of sum insured/day"), waiting periods
   ("covered after 24 months"), exclusions that reference other sections, riders that override the base
   policy. A real question needs a table plus two separate clauses.
3. **Checkable** — there is a right answer, in a specific clause. That's what makes a labelled test set —
   and therefore measurement — possible at all.

A design rule throughout: **never state a benefit without its waiting period, sub-limit, or exclusion.**
That mirrors India's IRDAI advertising code, which requires a stated benefit to carry its related exclusion.

## Architecture

Two services, one database — deliberately **no separate vector DB** (fewer moving parts, and it shows
Postgres can do this properly).

```
                    browser
                       │
        ┌──────────────▼───────────────┐
        │  apps/web — Next.js 15        │  ask a question · see the answer ·
        │  TypeScript · Tailwind        │  see the highlighted source clause
        │  react-pdf + highlight layer  │
        └──────────────┬───────────────┘
                       │  REST + SSE (server-side only; the browser never calls Python directly)
        ┌──────────────▼───────────────┐
        │  services/api — Python 3.12   │  ingest → search → rerank →
        │  FastAPI                      │  decompose → answer → refuse
        │  sentence-transformers (CPU)  │
        └──────────────┬───────────────┘
                       │
        ┌──────────────▼───────────────┐        ┌──────────────┐
        │  Postgres 16 + pgvector       │        │  Langfuse    │
        │  documents · chunks · embeds  │        │  (tracing)   │
        │  full-text index · eval data  │        └──────────────┘
        └───────────────────────────────┘
```

Embedding and reranking models run **locally on CPU** — no GPU, no per-query cost, which matters when
running 120 questions many times.

## The pipeline

Every stage is a config flag — that's what the ablation toggles.

1. **Parse** — [Docling](https://github.com/DS4SD/docling): layout, tables, OCR for scanned pages, and
   bounding boxes (needed to highlight the clause). Falls back to PyMuPDF, recording which parser ran.
   Preserves table structure, section-heading path, clause numbers, page + bbox.
2. **Chunk** — structure-aware: split on section boundaries, never split a table (kept as markdown),
   ~500 tokens with ~80 overlap, and the section path is prepended to the *searchable* text (raw text
   kept separate so answers quote the real clause). A naive fixed-size chunker is kept as the baseline row.
3. **Embed** — `BAAI/bge-large-en-v1.5` (1024-dim). The bge query prefix goes on queries only; vectors
   normalised for cosine distance.
4. **Search** — dense (pgvector) + lexical (Postgres full-text), fused with Reciprocal Rank Fusion.
   The lexical arm is honestly labelled "lexical search", **not BM25** (`ts_rank_cd` is not BM25).
5. **Rerank** — `BAAI/bge-reranker-v2-m3` cross-encoder over the candidates → top 8. Usually the single
   biggest quality gain.
6. **Decompose** — one cheap `claude-haiku-4-5` structured call splits a multi-part question into 1–3
   sub-queries (returning the query unchanged is the normal outcome).
7. **Answer** — `claude-opus-5`, structured output with per-sentence citations. **Citations are enforced
   in code, not on trust:** any sentence citing an empty or non-retrieved chunk is dropped, and counted.

## The corpus

**19 policy PDFs · 16 insurers · 460 pages.** Public-sector, private, and standalone health insurers.
**8 insurers publish the identical IRDAI Arogya Sanjeevani product** — the basis for cross-policy
comparison questions (the same question asked across insurers). PDFs are gitignored; rebuild the corpus with:

```bash
python data/download_corpus.py
```

Provenance for every document (insurer, product, UIN, URL, download date) is in
[`data/SOURCES.md`](data/SOURCES.md). Only publicly downloadable documents are used; none are re-hosted or re-branded.

## Metrics

Defined per §12 of the build plan, following published document-QA conventions (T²-RAGBench,
LegalBench-RAG): `recall@k` (k=1,5,10; search only), `MRR`, `answer_correctness` (LLM-judged, with a
hand-checked agreement rate), `citation_precision`, `hallucination_rate`, and — reported as a pair —
`correct_refusal_rate` **and** `false_refusal_rate`, plus `cost_per_query` and p50/p95 latency.
recall@5 is reported separately for scanned vs digital documents.

## Getting started

Requires **Docker** (Postgres+pgvector and the Python service both run in containers — no local Python needed).

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY for answering/eval (not needed to ingest)
make db-up                    # start Postgres + pgvector
make build                   # build the API image (heavy: CPU torch + Docling)
make migrate                 # apply the schema
python data/download_corpus.py   # fetch the 19 PDFs into data/pdfs/
make ingest                   # parse → chunk → embed → store
```

Other commands: `make help` lists them. `make eval CONFIG=full` (M3) and `make report` (M3) come later.

## Tech stack

- **Backend** — Python 3.12, FastAPI, SQLAlchemy 2, Alembic, sentence-transformers, Docling, Anthropic SDK.
- **Data** — Postgres 16 + pgvector (HNSW index) + Postgres full-text (GIN), all in one database.
- **Frontend** (M5) — Next.js 15, TypeScript, Tailwind, shadcn/ui, react-pdf.
- **Ops** — Docker Compose, Langfuse tracing, GitHub Actions (eval on every PR).

## Project status

Built milestone by milestone; each has an acceptance test that must pass before the next.

- [ ] **M1 — Ingestion** _(in progress)_ — scaffold ✓ · DB schema (7 tables, pgvector, FTS) live ✓ ·
  corpus locked ✓ · ingestion pipeline written & core logic validated ✓ · full ingest + acceptance check next.
- [ ] **M2 — Retrieval, measured** — all stages toggleable; measure the naive baseline first.
- [ ] **M3 — Test set + ablation** — 120 hand-verified questions; run all 6 configs; commit `baseline.json`.
- [ ] **M4 — Grounded answers + guardrails** — citation enforcement, refusal path, all guardrail metrics, CI.
- [ ] **M5 — UI, deploy, write-up** — split-screen answer + highlighted PDF, public `/evaluation` page, deploy.

### Known limitation (tracked honestly)

The plan targets ≥3 scanned documents to exercise OCR. Only **1** genuine image-scan was found across
19+ candidates — modern insurers publish clean digital PDFs. See the "Known limitation" note in
[`data/SOURCES.md`](data/SOURCES.md); resolution (keep hunting vs. a labelled rasterized OCR test) is pending.

## Repository layout

```
services/api/clause/    ingest (parse · chunk · embed) · retrieve · answer · db · config
data/                   corpus.json · download_corpus.py · SOURCES.md   (pdfs/ gitignored)
eval/                   questions.jsonl · run_eval.py · metrics.py · report.py   (M3)
apps/web/               Next.js UI   (M5)
docs/                   ARCHITECTURE · REPRODUCE · FAILURES
```

## Legal & data

Only publicly downloadable insurer/IRDAI documents are used, with provenance recorded and PDFs kept out
of git. No real person's medical or policy data is used — all test questions are written about the
documents, not about people. Every answer in the UI carries the disclaimer above.

---

_Full specification: `CLAUSE-BUILD-PLAN.pdf`. Guidance for contributors and agents: `CLAUDE.md`._
