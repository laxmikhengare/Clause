"""Blocks -> searchable chunks.

Two strategies, both selectable by config so the ablation can turn structure on and off (§9.2):

- ``structure_aware`` (what we built): split on section boundaries, never split a table, target
  ~500 tokens with ~80 overlap, and prepend the section path to the *searchable* text while keeping
  the raw text separate (so the answer quotes real text, not our heading prefix).
- ``naive`` (the baseline row): fixed ~500-character windows, no structure. Deliberately kept.
"""

from __future__ import annotations

from dataclasses import dataclass

from clause.ingest.parse import Block

_ENC = None


def count_tokens(text: str) -> int:
    global _ENC
    if _ENC is None:
        import tiktoken

        _ENC = tiktoken.get_encoding("cl100k_base")
    return len(_ENC.encode(text))


def _tail_tokens(text: str, n: int) -> str:
    if n <= 0 or not text:
        return ""
    import tiktoken

    global _ENC
    if _ENC is None:
        _ENC = tiktoken.get_encoding("cl100k_base")
    toks = _ENC.encode(text)
    return _ENC.decode(toks[-n:]) if len(toks) > n else text


@dataclass
class Chunk:
    chunk_index: int
    kind: str  # 'text' | 'table' | 'list' | 'heading'
    section_path: list[str]
    clause_ref: str | None
    page_start: int
    page_end: int
    bbox: dict | None
    content: str  # raw text the answer quotes
    content_md: str | None  # tables as markdown
    search_text: str  # section-path-prefixed text that actually gets embedded
    token_count: int


def _search_text(section_path: list[str], content: str) -> str:
    """Prepend the section path so the embedded text carries its heading context (§9.2.4)."""
    prefix = " > ".join(p for p in section_path if p)
    return f"{prefix}: {content}" if prefix else content


def _table_chunks(block: Block, start_idx: int, section: list[str], max_tokens: int) -> list[Chunk]:
    """A table is one chunk — unless it's enormous, then split by rows repeating the header."""
    md = block.content_md or block.text
    if count_tokens(md) <= max_tokens:
        rows = [(start_idx, md)]
    else:
        lines = md.splitlines()
        header = lines[:2] if len(lines) >= 2 else lines  # markdown header + separator
        body = lines[2:]
        rows, cur, idx = [], [], start_idx
        for line in body:
            cur.append(line)
            if count_tokens("\n".join(header + cur)) > max_tokens:
                rows.append((idx, "\n".join(header + cur[:-1])))
                idx += 1
                cur = [line]
        if cur:
            rows.append((idx, "\n".join(header + cur)))
    out = []
    for idx, piece in rows:
        out.append(Chunk(
            chunk_index=idx, kind="table", section_path=section.copy(), clause_ref=block.clause_ref,
            page_start=block.page_start, page_end=block.page_end, bbox=block.bbox,
            content=piece, content_md=piece, search_text=_search_text(section, piece),
            token_count=count_tokens(piece),
        ))
    return out


def chunk_structure_aware(
    blocks: list[Block], target_tokens: int = 500, overlap_tokens: int = 80
) -> list[Chunk]:
    chunks: list[Chunk] = []
    idx = 0
    cur_section: list[str] = []
    parts: list[str] = []
    ptokens = 0
    pages: set[int] = set()
    first_bbox: dict | None = None
    first_clause: str | None = None
    overlap_text = ""

    def flush(keep_overlap: bool) -> None:
        nonlocal idx, parts, ptokens, pages, first_bbox, first_clause, overlap_text
        if not parts:
            return
        body = "\n".join(parts).strip()
        content = f"{overlap_text}\n{body}".strip() if overlap_text else body
        ps, pe = (min(pages), max(pages)) if pages else (1, 1)
        chunks.append(Chunk(
            chunk_index=idx, kind="text", section_path=cur_section.copy(), clause_ref=first_clause,
            page_start=ps, page_end=pe, bbox=first_bbox, content=content, content_md=None,
            search_text=_search_text(cur_section, content), token_count=count_tokens(content),
        ))
        idx += 1
        overlap_text = _tail_tokens(body, overlap_tokens) if keep_overlap else ""
        parts, ptokens, pages, first_bbox, first_clause = [], 0, set(), None, None

    for b in blocks:
        if b.kind == "heading":
            flush(keep_overlap=False)  # a new heading starts a new chunk
            overlap_text = ""
            cur_section = b.section_path + [b.text]
            continue
        if b.kind == "table":
            flush(keep_overlap=False)
            overlap_text = ""
            for tchunk in _table_chunks(b, idx, b.section_path or cur_section, target_tokens):
                chunks.append(tchunk)
                idx = tchunk.chunk_index + 1
            continue
        # text / list block
        cur_section = b.section_path or cur_section
        btok = count_tokens(b.text)
        if parts and ptokens + btok > target_tokens:
            flush(keep_overlap=True)
        parts.append(b.text)
        ptokens += btok
        pages.update((b.page_start, b.page_end))
        if first_bbox is None:
            first_bbox = b.bbox
        if first_clause is None:
            first_clause = b.clause_ref

    flush(keep_overlap=False)
    return chunks


def chunk_naive(blocks: list[Block], size_chars: int = 500) -> list[Chunk]:
    """The tutorial baseline: fixed-size character windows, no structure, no overlap."""
    text_parts: list[str] = []
    spans: list[tuple[int, int, int]] = []  # (start, end, page)
    pos = 0
    for b in blocks:
        t = (b.text or "").strip()
        if not t:
            continue
        t += "\n"
        text_parts.append(t)
        spans.append((pos, pos + len(t), b.page_start))
        pos += len(t)
    full = "".join(text_parts)

    chunks: list[Chunk] = []
    idx = 0
    for start in range(0, len(full), size_chars):
        piece = full[start : start + size_chars].strip()
        if not piece:
            continue
        end = start + size_chars
        pgs = [p for (s, e, p) in spans if s < end and e > start]
        ps, pe = (min(pgs), max(pgs)) if pgs else (1, 1)
        chunks.append(Chunk(
            chunk_index=idx, kind="text", section_path=[], clause_ref=None,
            page_start=ps, page_end=pe, bbox=None, content=piece, content_md=None,
            search_text=piece, token_count=count_tokens(piece),
        ))
        idx += 1
    return chunks


def chunk_document(
    blocks: list[Block],
    strategy: str = "structure_aware",
    target_tokens: int = 500,
    overlap_tokens: int = 80,
    naive_chunk_chars: int = 500,
) -> list[Chunk]:
    if strategy == "structure_aware":
        return chunk_structure_aware(blocks, target_tokens, overlap_tokens)
    if strategy == "naive":
        return chunk_naive(blocks, naive_chunk_chars)
    raise ValueError(f"unknown chunk strategy: {strategy!r}")
