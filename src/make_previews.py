#!/usr/bin/env python3
"""Render a JPEG preview of each published checklist PDF for the website (web/public/previews/).

Uses poppler's pdftoppm (brew install poppler). Only (re)renders previews that are missing or older than
their PDF, unless --force.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import time
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "web" / "public" / "pdfs"
PREVIEW_DIR = ROOT / "web" / "public" / "previews"
WIDTH_PX = 1000


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Render website previews for published checklist PDFs")
    p.add_argument("--force", action="store_true", help="Re-render every preview")
    return p.parse_args()


def render_preview(pdf: Path, force: bool = False) -> bool:
    """Render `pdf`'s first page to PREVIEW_DIR/<stem>.jpg. Returns True if it rendered."""
    if shutil.which("pdftoppm") is None:
        raise RuntimeError("pdftoppm not found: install poppler (brew install poppler)")
    out = PREVIEW_DIR / f"{pdf.stem}.jpg"
    if out.exists() and not force and out.stat().st_mtime >= pdf.stat().st_mtime:
        return False
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["pdftoppm", "-jpeg", "-jpegopt", "quality=78", "-scale-to-x", str(WIDTH_PX), "-scale-to-y", "-1",
         "-singlefile", "-f", "1", "-l", "1", str(pdf), str(out.with_suffix(""))],
        check=True,
    )
    logger.info(f"Preview {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")
    return True


def main() -> None:
    t0 = time.time()
    args = parse_args()
    pdfs = sorted(PDF_DIR.glob("*.pdf"))
    if not pdfs:
        raise ValueError(f"No PDFs in {PDF_DIR}")
    rendered = sum(render_preview(p, args.force) for p in pdfs)
    logger.info(f"Rendered {rendered}/{len(pdfs)} previews ({len(pdfs) - rendered} up to date)")
    elapsed = time.time() - t0
    logger.info(f"Completed in {int(elapsed // 60)}m {elapsed % 60:.1f}s")


if __name__ == "__main__":
    main()
