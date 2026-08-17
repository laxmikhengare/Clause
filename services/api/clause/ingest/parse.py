"""PDF -> structured blocks.

Primary parser is Docling (layout, tables, OCR, and — critically — bounding boxes, which the
viewer needs to highlight the source clause). Falls back to PyMuPDF if Docling fails, recording
which parser ran (§9.1 of the build plan).

The rest of the pipeline depends only on the `Block` / `ParsedDoc` types below, not on Docling —
so the Docling-specific extraction is the only thing to tune when we first run this for real.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

PARSE_VERSION = "docling-v2/2026-08"  # stored per document so we can re-parse and compare

# A leading clause number like "4.2(b)" or "3." at the start of a heading/paragraph.
_CLAUSE_RE = re.compile(r"^\s*((?:\d+\.)*\d+)(?:\s*\(([a-z])\))?[\.\)]?\s+")

# Below this many extractable characters per page, we treat the PDF as scanned (needs OCR).
_SCANNED_CHARS_PER_PAGE = 100


@dataclass
class Block:
    """One structural unit of a document, in reading order."""

    kind: str  # 'heading' | 'text' | 'list' | 'table'
    text: str  # plain text the answer will quote from
    section_path: list[str]  # headings above this block, e.g. ['Section C', 'Exclusions']
    page_start: int
    page_end: int
    content_md: str | None = None  # tables preserved as markdown
    clause_ref: str | None = None  # e.g. '4.2(b)' when the doc numbers its clauses
    bbox: dict | None = None  # {page, x0, y0, x1, y1, page_width, page_height}
    heading_level: int | None = None


@dataclass
class ParsedDoc:
    blocks: list[Block]
    page_count: int
    is_scanned: bool
    parser: str  # 'docling' | 'pymupdf'
    parse_version: str = PARSE_VERSION
    meta: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- helpers


def extract_clause_ref(text: str) -> str | None:
    m = _CLAUSE_RE.match(text)
    if not m:
        return None
    num = m.group(1)
    sub = m.group(2)
    return f"{num}({sub})" if sub else num


def detect_scanned(path: str) -> tuple[bool, int]:
    """Quick pre-check with PyMuPDF: (is_scanned, page_count).

    Independent of Docling so we can label the document and report scanned docs separately.
    """
    import fitz  # PyMuPDF

    with fitz.open(path) as doc:
        page_count = doc.page_count
        sample = min(page_count, 15)
        chars = sum(len(doc[i].get_text("text")) for i in range(sample))
    per_page = chars / sample if sample else 0
    return per_page < _SCANNED_CHARS_PER_PAGE, page_count


# --------------------------------------------------------------------------- Docling


def _build_converter():
    """Docling converter with OCR + table structure enabled."""
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions()
    opts.do_ocr = True  # OCR scanned pages
    opts.do_table_structure = True  # recover table cell structure
    opts.generate_page_images = False
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def _bbox_from_prov(prov, doc) -> dict | None:
    """Normalise a Docling provenance item to {page, x0, y0, x1, y1, page_width, page_height},
    with a top-left coordinate origin (what pdf.js/react-pdf expect)."""
    try:
        page_no = prov.page_no
        bb = prov.bbox
        page = doc.pages.get(page_no)
        pw = ph = None
        if page is not None and getattr(page, "size", None) is not None:
            pw, ph = page.size.width, page.size.height
        # Docling bbox is (l, t, r, b); coord_origin may be BOTTOMLEFT.
        x0, x1 = bb.l, bb.r
        y0, y1 = bb.t, bb.b
        if getattr(bb, "coord_origin", None) and str(bb.coord_origin).endswith("BOTTOMLEFT") and ph:
            y0, y1 = ph - bb.t, ph - bb.b
        return {
            "page": page_no,
            "x0": min(x0, x1), "y0": min(y0, y1),
            "x1": max(x0, x1), "y1": max(y0, y1),
            "page_width": pw, "page_height": ph,
        }
    except Exception as e:  # noqa: BLE001 — never let one odd item kill the parse
        logger.debug("bbox extraction failed: %s", e)
        return None


def _parse_docling(path: str) -> list[Block]:
    from docling_core.types.doc import DocItemLabel

    converter = _build_converter()
    doc = converter.convert(path).document

    blocks: list[Block] = []
    section_stack: list[str] = []  # current heading path

    for item, level in doc.iterate_items():
        label = getattr(item, "label", None)
        prov = item.prov[0] if getattr(item, "prov", None) else None
        bbox = _bbox_from_prov(prov, doc) if prov else None
        page = prov.page_no if prov else 1

        if label in (DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE):
            text = (item.text or "").strip()
            if not text:
                continue
            # Maintain a heading stack indexed by nesting level.
            depth = max(level - 1, 0)
            section_stack[depth:] = [text]
            blocks.append(Block(
                kind="heading", text=text, section_path=section_stack[:-1].copy(),
                page_start=page, page_end=page, bbox=bbox,
                clause_ref=extract_clause_ref(text), heading_level=depth,
            ))

        elif label == DocItemLabel.TABLE:
            try:
                md = item.export_to_markdown(doc)
            except Exception:  # noqa: BLE001
                md = item.export_to_markdown() if hasattr(item, "export_to_markdown") else ""
            blocks.append(Block(
                kind="table", text=md, content_md=md, section_path=section_stack.copy(),
                page_start=page, page_end=page, bbox=bbox,
            ))

        elif label in (DocItemLabel.LIST_ITEM, DocItemLabel.TEXT, DocItemLabel.PARAGRAPH):
            text = (getattr(item, "text", "") or "").strip()
            if not text:
                continue
            blocks.append(Block(
                kind="list" if label == DocItemLabel.LIST_ITEM else "text",
                text=text, section_path=section_stack.copy(),
                page_start=page, page_end=page, bbox=bbox,
                clause_ref=extract_clause_ref(text),
            ))
        # other labels (page headers/footers, captions) are intentionally skipped

    return blocks


# --------------------------------------------------------------------------- PyMuPDF fallback


def _parse_pymupdf(path: str) -> list[Block]:
    """Fallback: block-level text with page + bbox, no table structure or section hierarchy.
    Recorded as parser='pymupdf' so we know its output is coarser."""
    import fitz

    blocks: list[Block] = []
    with fitz.open(path) as doc:
        for pno in range(doc.page_count):
            page = doc[pno]
            pw, ph = page.rect.width, page.rect.height
            for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
                text = (text or "").strip()
                if not text:
                    continue
                blocks.append(Block(
                    kind="text", text=text, section_path=[],
                    page_start=pno + 1, page_end=pno + 1,
                    clause_ref=extract_clause_ref(text),
                    bbox={"page": pno + 1, "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                          "page_width": pw, "page_height": ph},
                ))
    return blocks


# --------------------------------------------------------------------------- entry point


def parse(path: str) -> ParsedDoc:
    is_scanned, page_count = detect_scanned(path)
    try:
        blocks = _parse_docling(path)
        parser = "docling"
    except Exception as e:  # noqa: BLE001
        logger.warning("Docling failed on %s (%s); falling back to PyMuPDF", path, e)
        blocks = _parse_pymupdf(path)
        parser = "pymupdf"
    return ParsedDoc(blocks=blocks, page_count=page_count, is_scanned=is_scanned, parser=parser)
