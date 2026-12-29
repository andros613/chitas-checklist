#!/usr/bin/env python3
"""Convert a checklist HTML page to PDF with WeasyPrint. All styling lives in the HTML (jsonl2html.py).

On macOS with Homebrew, WeasyPrint needs DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib (set automatically).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from pathlib import Path

if sys.platform == "darwin" and Path("/opt/homebrew/lib").is_dir():
    # Must be set before WeasyPrint loads Pango via ctypes/cffi.
    os.environ.setdefault("DYLD_FALLBACK_LIBRARY_PATH", "/opt/homebrew/lib")

from weasyprint import HTML

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)
logging.getLogger("weasyprint").setLevel(logging.WARNING)
logging.getLogger("fontTools").setLevel(logging.WARNING)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Convert checklist HTML to a one-page A4 PDF")
    p.add_argument("input_file", type=Path, help="Path to the HTML file")
    p.add_argument("-o", "--output", type=Path, default=None, help="Output PDF (default: input with .pdf)")
    return p.parse_args()


def convert_html2pdf(input_path: Path, output_path: Path, expected_pages: int = 1) -> None:
    """Render HTML to PDF; raise if the page count differs from `expected_pages`."""
    doc = HTML(filename=str(input_path)).render()
    if len(doc.pages) != expected_pages:
        raise ValueError(
            f"{input_path.name} renders to {len(doc.pages)} pages, expected {expected_pages}: "
            "reduce TABLE_BODY_MM or font sizes in jsonl2html.py"
        )
    doc.write_pdf(str(output_path))
    logger.info(f"PDF written to {output_path}")


def main() -> None:
    t0 = time.time()
    args = parse_args()
    if not args.input_file.exists():
        raise ValueError(f"Input file not found: {args.input_file}")
    convert_html2pdf(args.input_file, args.output or args.input_file.with_suffix(".pdf"))
    elapsed = time.time() - t0
    logger.info(f"Completed in {int(elapsed // 60)}m {elapsed % 60:.2f}s")


if __name__ == "__main__":
    main()
