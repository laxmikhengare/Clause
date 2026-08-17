# Clause

**Ask a plain-English question about an Indian health-insurance policy and get an answer with the exact source clause highlighted beside it — and an honest refusal when the policy doesn't say.**

> ⚠️ **This is a research demo. Not insurance advice. Always confirm with your insurer.**

Somebody buys a health-insurance policy — a 60-page PDF of legal language — and wants to know one
thing: *"I need a knee replacement. Am I covered, and how much will they actually pay?"* Clause is a
website where they pick a policy and ask exactly that. It answers, and next to every sentence of the
answer it shows the precise clause it came from, highlighted in the original document. If the policy
genuinely doesn't address the question, it says so instead of inventing an answer.

This was the problem statement of **Bajaj Finserv's HackRx 6.0** hackathon, and many public solutions
to it exist. Almost none of them measure anything. **Clause is built around measurement:** a
120-question hand-labelled test set, an ablation study that shows what each stage of the pipeline
actually contributes, honest refusal accounting, and an explicit write-up of where it fails.

## Why insurance policies

1. **Free and public** — every insurer must publish its policy wordings as PDFs (the regulator, IRDAI,
   requires it).
2. **Genuinely hard** — sub-limit tables ("room rent capped at 1% of sum insured per day"), waiting
   periods ("covered after 24 months"), exclusions that point at other sections, and riders that
   override the base policy. A real question needs a table plus two separate clauses.
3. **Checkable** — there is a right answer, written in a specific clause. That's what makes a labelled
   test set, and therefore honest measurement, possible.

A rule enforced throughout: **never state a benefit without its waiting period, sub-limit, or
exclusion.** That mirrors India's IRDAI advertising code, which requires a stated benefit to be
accompanied by its related exclusion.

## How it works

Two services and one database — deliberately **no separate vector database** (fewer moving parts, and
it uses Postgres to its full extent).

```
                    browser
                       │
        ┌──────────────▼───────────────┐
        │  apps/web — Next.js 15        │  ask a question · read the answer ·
        │  TypeScript · Tailwind        │  see the highlighted source clause
        │  react-pdf + highlight layer  │
        └──────────────┬───────────────┘
                       │  REST + streaming (server-side only; the browser never calls Python directly)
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

Embedding and reranking models run **locally on CPU** — no GPU and no per-query cost, which matters
when the full test set is run many times.

## The pipeline

Every stage is a configuration flag, so any stage can be turned on or off and measured independently.

1. **Parse** — [Docling](https://github.com/DS4SD/docling) extracts layout, tables, OCR for scanned
   pages, and bounding boxes (the coordinates needed to highlight a clause on the page), with a PyMuPDF
   fallback. It preserves table structure, the section-heading path, clause numbers, and page + bbox.
2. **Chunk** — structure-aware: split on section boundaries, never split a table (kept as markdown),
   ~500 tokens with ~80 overlap, and the section path is prepended to the *searchable* text while the
   raw clause text is kept separate, so answers quote the real wording. A naive fixed-size chunker is
   kept as the baseline for comparison.
3. **Embed** — `BAAI/bge-large-en-v1.5` (1024-dim); the bge query prefix is applied to queries only,
   and vectors are normalised for cosine similarity.
4. **Search** — dense (pgvector) and lexical (Postgres full-text) retrieval, fused with Reciprocal Rank
   Fusion. The lexical arm is labelled "lexical search", not BM25 — `ts_rank_cd` is not BM25.
5. **Rerank** — a `BAAI/bge-reranker-v2-m3` cross-encoder rescores the candidates and keeps the top 8.
6. **Decompose** — a cheap `claude-haiku-4-5` call splits a multi-part question into 1–3 sub-queries
   when needed (a single query is the normal outcome).
7. **Answer** — `claude-opus-5` writes the answer with per-sentence citations. **Citations are enforced
   in code, not on trust:** any sentence citing an empty or non-retrieved chunk is dropped and counted.

## Evaluation

Measurement is the point of the project, not an afterthought.

**The test set** — 120 questions, hand-labelled against the source PDFs (single-clause lookups, table
lookups, multi-hop questions combining two clauses, deliberately unanswerable questions, and
cross-policy comparisons). Every question carries the correct answer and the exact gold clause, verified
by a human — never labelled by an LLM, so the evaluation measures the system and not the labeller.

**The ablation study** — the full test set is run for each of six cumulative configurations, from the
tutorial baseline to the complete system, so the contribution of each stage is visible:

| # | Configuration |
|---|---------------|
| 1 | Naive fixed-size chunks, dense search only |
| 2 | + structure-aware chunking |
| 3 | + lexical search (hybrid, RRF) |
| 4 | + cross-encoder reranking |
| 5 | + query decomposition |
| 6 | + refusal gate + citation enforcement |

**The metrics**, defined following published document-QA conventions (T²-RAGBench, LegalBench-RAG):
`recall@k` (k = 1, 5, 10; search only), `MRR`, `answer_correctness` (LLM-judged with a hand-checked
agreement rate), `citation_precision`, `hallucination_rate`, and — always reported as a pair —
`correct_refusal_rate` **and** `false_refusal_rate`, plus cost per query and p50/p95 latency. recall@5
is reported separately for scanned and digital documents.

## The corpus

**19 policy PDFs from 16 insurers, 460 pages** — public-sector, private, and standalone health insurers.
Eight of them publish the identical IRDAI **Arogya Sanjeevani** standard product, which lets the same
question be asked across insurers for cross-policy comparison. Provenance for every document (insurer,
product, UIN, source URL, download date) is recorded in [`data/SOURCES.md`](data/SOURCES.md). Only
publicly downloadable insurer/IRDAI documents are used; none are re-hosted or re-branded. The PDFs are
kept out of git — a download script rebuilds the corpus from source:

```bash
python data/download_corpus.py
```

## Tech stack

- **Backend** — Python 3.12, FastAPI, SQLAlchemy 2, Alembic, sentence-transformers, Docling, Anthropic SDK.
- **Data** — Postgres 16 + pgvector (HNSW) and Postgres full-text (GIN), in a single database.
- **Frontend** — Next.js 15, TypeScript, Tailwind, shadcn/ui, react-pdf with a bounding-box highlight layer.
- **Ops** — Docker Compose, Langfuse tracing, GitHub Actions running the evaluation on pull requests.

## Running it

Everything runs in Docker — no local Python needed.

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY for answering and evaluation
make db-up                    # start Postgres + pgvector
make build                    # build the API image
make migrate                  # apply the database schema
python data/download_corpus.py   # fetch the corpus into data/pdfs/
make ingest                   # parse → chunk → embed → store
make dev                      # serve the API
```

`make help` lists all commands. `make eval CONFIG=full` runs the test set for a configuration and
`make report` renders the ablation table.

## Repository layout

```
services/api/clause/    ingest (parse · chunk · embed) · retrieve · answer · db · config
data/                   corpus.json · download_corpus.py · SOURCES.md   (pdfs/ kept out of git)
eval/                   questions.jsonl · run_eval.py · metrics.py · report.py
apps/web/               Next.js UI with the split-screen answer + highlighted PDF
docs/                   ARCHITECTURE · REPRODUCE · FAILURES
```

## Legal & data

Only publicly downloadable insurer/IRDAI documents are used, with provenance recorded and PDFs kept out
of git. No real person's medical or policy data is used — every test question is written about the
documents, not about people. Every answer in the interface carries the disclaimer above.
