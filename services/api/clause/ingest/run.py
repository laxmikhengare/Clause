"""Ingestion orchestrator: `make ingest` (python -m clause.ingest.run).

For every PDF in the corpus manifest: parse -> chunk -> embed -> upsert into Postgres.
Re-runnable: each document gets a deterministic id (uuid5 of its manifest id), so re-ingesting
replaces that document's rows rather than duplicating them.
"""

from __future__ import annotations

import argparse
import json
import logging
import uuid
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import delete

from clause.config import get_settings
from clause.db.models import Chunk as ChunkRow
from clause.db.models import Document as DocumentRow
from clause.db.session import SessionLocal
from clause.ingest.chunk import chunk_document
from clause.ingest.embed import embed_documents
from clause.ingest.parse import parse
from clause.tracing import trace

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("clause.ingest")

REPO_ROOT = Path(__file__).resolve().parents[4]
DATA_DIR = REPO_ROOT / "data"
CORPUS = DATA_DIR / "corpus.json"
PDF_DIR = DATA_DIR / "pdfs"

# Stable namespace so uuid5(NAMESPACE, manifest_id) is deterministic across runs.
NAMESPACE = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")


def doc_uuid(manifest_id: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, manifest_id)


def ingest_one(session, entry: dict, downloaded_at: date, strategy: str) -> tuple[int, str]:
    """Ingest a single document. Returns (n_chunks, parser)."""
    settings = get_settings()
    pdf_path = PDF_DIR / entry["filename"]
    if not pdf_path.exists():
        raise FileNotFoundError(f"{pdf_path} missing — run `python data/download_corpus.py`")

    parsed = parse(str(pdf_path))
    chunks = chunk_document(
        parsed.blocks,
        strategy=strategy,
        target_tokens=settings.chunk_target_tokens,
        overlap_tokens=settings.chunk_overlap_tokens,
        naive_chunk_chars=settings.naive_chunk_chars,
    )
    embeddings = embed_documents([c.search_text for c in chunks])

    did = doc_uuid(entry["id"])
    # Replace any prior version of this document (cascade drops its chunks).
    session.execute(delete(DocumentRow).where(DocumentRow.id == did))
    session.add(DocumentRow(
        id=did,
        insurer=entry["insurer"],
        product_name=entry["product_name"],
        uin=None if entry.get("uin") in (None, "verify") else entry["uin"],
        version_label=entry.get("version_label"),
        source_url=entry["source_url"],
        downloaded_at=downloaded_at,
        page_count=parsed.page_count,
        is_scanned=parsed.is_scanned,  # empirically detected, not the manifest hint
        parse_version=parsed.parse_version,
    ))
    for c, emb in zip(chunks, embeddings, strict=True):
        session.add(ChunkRow(
            id=uuid.uuid4(),
            document_id=did,
            chunk_index=c.chunk_index,
            kind=c.kind,
            section_path=c.section_path,
            clause_ref=c.clause_ref,
            page_start=c.page_start,
            page_end=c.page_end,
            bbox=c.bbox,
            content=c.content,
            content_md=c.content_md,
            token_count=c.token_count,
            embedding=emb,
        ))
    session.commit()
    return len(chunks), parsed.parser


def main() -> int:
    settings = get_settings()
    ap = argparse.ArgumentParser(description="Ingest the policy corpus into Postgres.")
    ap.add_argument("--strategy", default=settings.chunk_strategy,
                    choices=["structure_aware", "naive"], help="chunking strategy")
    ap.add_argument("--only", help="ingest a single manifest id")
    ap.add_argument("--limit", type=int, help="ingest at most N documents")
    args = ap.parse_args()

    manifest = json.loads(CORPUS.read_text())
    downloaded_at = datetime.strptime(manifest["downloaded_at"], "%Y-%m-%d").date()
    docs = manifest["documents"]
    if args.only:
        docs = [d for d in docs if d["id"] == args.only]
    if args.limit:
        docs = docs[: args.limit]

    logger.info("Ingesting %d documents with strategy=%s", len(docs), args.strategy)
    total_chunks, failed = 0, []
    with SessionLocal() as session:
        for d in docs:
            try:
                with trace("ingest", document=d["id"], strategy=args.strategy):
                    n, parser = ingest_one(session, d, downloaded_at, args.strategy)
                total_chunks += n
                logger.info("  %-32s %3d chunks  (%s)", d["id"], n, parser)
            except Exception as e:  # noqa: BLE001
                session.rollback()
                logger.error("  %-32s FAILED: %s", d["id"], e)
                failed.append(d["id"])

    logger.info("Done: %d chunks from %d docs, %d failed%s",
                total_chunks, len(docs) - len(failed), len(failed),
                f" ({failed})" if failed else "")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
