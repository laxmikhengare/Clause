# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Status: not yet built

This directory currently contains only `CLAUSE-BUILD-PLAN.pdf` — the complete spec for a portfolio project called **Clause**. No code, git repo, or scaffolding exists yet. `CLAUSE-BUILD-PLAN.pdf` is the source of truth; read it in full before writing code. This file summarizes it so you can orient quickly, but the PDF wins on any conflict.

Extract the PDF text with: `python3 -m pip install pypdf && python3 -c "from pypdf import PdfReader; print(chr(10).join(p.extract_text() for p in PdfReader('CLAUSE-BUILD-PLAN.pdf').pages))"`

## What Clause is

A RAG system that answers natural-language questions about Indian health-insurance policy PDFs (e.g. "I need a knee replacement — am I covered, and how much?"), showing the exact source clause highlighted in the original document beside every sentence of the answer, and refusing when the policy genuinely doesn't answer. The differentiator is **not** the chat feature (thousands exist — this was Bajaj Finserv's HackRx 6.0 hackathon problem). It is the **120-question hand-labelled test set and the measured ablation table**.

## The rules that override everything else

These come straight from the plan and are the point of the project:

- **The ablation table is the deliverable.** Everything else supports it. If you find yourself polishing UI or adding features before real numbers exist, stop.
- **Measure the naive version first** (Milestone 2, "row 1": fixed-size chunks + dense-only search) before building any improvement. Without a starting number you cannot prove anything improved.
- **Gold chunk IDs in the test set must be labelled by hand — never by an LLM.** Otherwise you measure the labelling model, not your system. (An LLM may *draft* candidate questions; a human verifies every answer and clause against the PDF.)
- **Report both refusal numbers** (`correct_refusal_rate` and `false_refusal_rate`), never just the flattering one.
- **Keep negative results.** If query decomposition hurts, keep the row and say so.
- **`docs/FAILURES.md` is not optional.** Publish where it breaks.
- **Go milestone by milestone; don't skip ahead and don't start with the UI.** Each milestone has an acceptance test — make it pass before moving on. Don't stub-and-move-on. Don't add features not in the plan; if asked, state the day cost and which milestone it delays.
- **20 documents, 120 questions, frozen after week 3.** Don't scale the corpus for its own sake. If time slips, cut UI polish — never the test set.

## Architecture (target)

Two services, one database — deliberately no separate vector DB:

- `apps/web` — Next.js 15 App Router, TypeScript, Tailwind, shadcn/ui. `react-pdf` (pdf.js) viewer with an absolutely-positioned highlight layer driven by stored bounding boxes. The browser never calls the Python service directly — Next.js route handlers (`app/api/*/route.ts`) proxy, so auth lives in one place.
- `services/api` — Python 3.12, FastAPI. Ingest → search → rerank → answer → refuse. `sentence-transformers` models run **locally on CPU** (no GPU, no per-query cost). Base API path `/v1`; `/v1/ask` streams answer sentences via SSE.
- **Postgres 16 + pgvector** (`pgvector/pgvector:pg16` image, not plain `postgres:16`) in Docker Compose. Holds documents, chunks, embeddings, a full-text index, and all eval results. **Langfuse** for tracing, on from day one.

The `retrievals`, `citations`, `eval_runs`, and `eval_results` tables exist specifically to make retrieval and answering *measurable* — do not skip them.

## Pipeline (each stage must be a config flag — that's what the ablation toggles)

1. **Parse** — Docling (gives bounding boxes, needed for highlighting; handles tables + OCR). Fall back to PyMuPDF only on failure, and record which parser ran. Preserve table structure, section heading path, clause numbers (regex), page + bbox.
2. **Chunk** — structure-aware: split on section boundaries, never split a table (keep as markdown in `content_md`), ~500 tokens with ~80 overlap, **prepend the section path to the searchable text** (embed `content` with prefix; keep raw text separate so answers quote the real text). Keep the naive fixed-size chunker as a config option — it is the baseline ablation row.
3. **Embed** — `BAAI/bge-large-en-v1.5` (1024-dim) via sentence-transformers. **Prefix queries** (not documents) with `"Represent this sentence for searching relevant passages: "`; normalize vectors, cosine distance.
4. **Search** — dense (pgvector, top 50) + lexical (Postgres full-text, top 50), fused with **Reciprocal Rank Fusion** (k=60). Call the lexical arm "lexical search", **not BM25** — Postgres `ts_rank_cd` is not BM25.
5. **Rerank** — `BAAI/bge-reranker-v2-m3` cross-encoder on the 50 candidates, take top 8. Usually the single biggest quality gain.
6. **Decompose** — one cheap `claude-haiku-4-5` structured call splits into 1–3 sub-queries (returning the query unchanged should be the *normal* outcome). Search each, RRF-fuse, rerank once against the original question.
7. **Answer** — `claude-opus-5`, structured output (`sufficient_evidence`, per-sentence `chunk_ids`, `caveats`). **Enforce citations in code, not on trust**: drop any sentence whose `chunk_ids` are empty or reference a non-retrieved chunk, and count how often. Never state a benefit without its waiting period / sub-limit / exclusion (mirrors the IRDAI advertising code).

## LLM usage

All Anthropic calls go through one wrapper (`clause/llm.py`) returning `(content, tokens_in, tokens_out, cost_inr, latency_ms)`. **Check `stop_reason == "refusal"` before reading `content[0]`** — Opus can return a successful response with empty content, which will otherwise crash an eval run. Prices and `usd_inr` rate live in config, overridable via env; note the rate and date in the README. When touching any LLM/model/pricing detail, consult the `claude-api` skill rather than relying on memory (model IDs and prices in the PDF are as of Aug 2026).

## Commands (target — from the planned Makefile; none exist yet)

- `make dev` — run the stack locally
- `make ingest` — parse/chunk/embed every PDF in `data/pdfs/` (Milestone 1 acceptance)
- `make eval CONFIG=full` — run all 120 questions for a config (Milestone 3 acceptance)
- `make report` — render the ablation table as markdown

Eval internals: `eval/run_eval.py`, `eval/metrics.py`, `eval/report.py`; questions in `eval/questions.jsonl`; committed reference numbers in `eval/results/baseline.json`. Metric definitions (recall@k, MRR, answer_correctness, citation_precision, hallucination_rate, correct/false refusal rates, cost + p50/p95 latency) are specified exactly in §12 of the PDF — use those definitions verbatim. Report recall@5 separately for scanned vs digital documents.

## Milestones (do them in order; each has an acceptance test in §17)

1. Ingestion — repo layout, Docker Compose, Alembic migrations, download 15–25 PDFs + `data/SOURCES.md`, Docling parse, structure-aware + naive chunkers, local embeddings, Langfuse.
2. Retrieval, measured — all retrieval stages toggleable; measure the naive baseline **first**.
3. Test set + ablation — 120 hand-verified questions, run all 6 ablation configs, commit `baseline.json`.
4. Grounded answers + guardrails — citation enforcement, refusal path, all guardrail metrics, CI (30-question subset on PRs).
5. UI, deploy, write-up — split-screen answer + highlighted PDF, public `/evaluation` page, deploy (Railway or Fly.io) with pgvector Postgres, rate-limit the public demo, README (ablation table at the very top), `docs/FAILURES.md`, demo video.

## Legal / data constraints

- Only use policy PDFs publicly downloadable from insurer or IRDAI sites. Record insurer, product, UIN, URL, and download date in `data/SOURCES.md`. Keep PDFs out of git (`data/pdfs/` gitignored) — ship a download script instead. Don't re-brand or re-host documents.
- Every answer in the UI carries the disclaimer "This is a research demo. Not insurance advice. Always confirm with your insurer." — on every answer, not a footer.
- No real person's medical or policy data. All test questions are written about the documents, not about people.

## Open decisions to confirm before Milestone 1 (§19)

Repo name/location; which insurers; whether to keep the cross-policy comparison feature (most distinctive, most work — first to cut if week 5 is tight, dropping to 100 questions); hosting (Railway vs Fly.io); API budget (~₹300–600 per full 6-config run).
