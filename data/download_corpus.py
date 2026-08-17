#!/usr/bin/env python3
"""Rebuild the corpus from data/corpus.json into data/pdfs/.

PDFs are gitignored (too big for the repo), so this script is how a stranger reproduces
the corpus. It skips files already present, sends a browser User-Agent (some insurer CDNs
reject default clients), and verifies each download is actually a PDF.

Usage:
    python data/download_corpus.py            # download missing files
    python data/download_corpus.py --force    # re-download everything
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "corpus.json"
PDF_DIR = HERE / "pdfs"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"


def download(url: str, dest: Path) -> tuple[bool, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = resp.read()
    except Exception as e:  # noqa: BLE001
        return False, f"download error: {e}"
    if not data[:5].startswith(b"%PDF"):
        return False, f"not a PDF (got {data[:16]!r})"
    dest.write_bytes(data)
    return True, f"{len(data):,} bytes"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download files that already exist")
    args = ap.parse_args()

    PDF_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text())
    docs = manifest["documents"]

    ok, skipped, failed = 0, 0, []
    for d in docs:
        dest = PDF_DIR / d["filename"]
        if dest.exists() and not args.force:
            print(f"  skip   {d['filename']} (exists)")
            skipped += 1
            continue
        success, msg = download(d["source_url"], dest)
        print(f"  {'OK  ' if success else 'FAIL'}   {d['filename']:<34} {msg}")
        if success:
            ok += 1
        else:
            failed.append(d["id"])

    print(f"\n{ok} downloaded, {skipped} skipped, {len(failed)} failed"
          + (f": {failed}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
