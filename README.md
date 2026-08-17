# Clause

RAG over Indian health-insurance policy PDFs: ask a question in plain English, get an answer with
the exact source clause highlighted beside it — and an honest refusal when the policy doesn't say.

> **This is a research demo. Not insurance advice. Always confirm with your insurer.**

This was the problem statement of Bajaj Finserv's HackRx 6.0 hackathon, and there are many public
solutions to it. Almost none of them measure anything. This one does — see the ablation table below.

## Ablation table

_Written last (Milestone 3). Real numbers for each pipeline stage go here, at the very top of the README._

## Status

🚧 Under construction. Building milestone by milestone (see `CLAUSE-BUILD-PLAN.pdf` §17 and `CLAUDE.md`).

- [ ] M1 — Ingestion (parse → chunk → embed → store)
- [ ] M2 — Retrieval, measured (naive baseline first)
- [ ] M3 — 120-question test set + ablation table
- [ ] M4 — Grounded answers, guardrails, CI
- [ ] M5 — UI, deploy, write-up

## Quick start

See `docs/REPRODUCE.md` (added in M3). In short: `make db-up && make setup && make migrate && make ingest`.
