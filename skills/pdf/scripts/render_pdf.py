#!/usr/bin/env python3
"""Render a PDF to PNG pages using PDFium."""

from __future__ import annotations

import argparse
import sys
from os import makedirs
from os.path import abspath, expanduser, join, splitext
from typing import Any, Sequence


def require_pdfium() -> Any:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:  # pragma: no cover - exercised in runtime smoke
        raise RuntimeError(
            "Missing Python dependency 'pypdfium2'. Bootstrap the shared docs runtime, then retry."
        ) from exc
    return pdfium


def calc_dpi_from_pdf(pdf_path: str, max_w_px: int, max_h_px: int) -> int:
    pdfium = require_pdfium()
    document = pdfium.PdfDocument(pdf_path)
    try:
        page = document[0]
        width_pts, height_pts = page.get_size()
    finally:
        document.close()
    width_in = width_pts / 72.0
    height_in = height_pts / 72.0
    if width_in <= 0 or height_in <= 0:
        raise RuntimeError("Invalid PDF page size values.")
    return round(min(max_w_px / width_in, max_h_px / height_in))


def render_pdf(pdf_path: str, out_dir: str, dpi: int) -> Sequence[str]:
    pdfium = require_pdfium()
    makedirs(out_dir, exist_ok=True)
    document = pdfium.PdfDocument(pdf_path)
    scale = max(float(dpi) / 72.0, 0.01)
    outputs: list[str] = []
    try:
        for index in range(len(document)):
            page = document[index]
            image = page.render(scale=scale).to_pil()
            output_path = join(out_dir, f"page-{index + 1}.png")
            image.save(output_path)
            image.close()
            outputs.append(output_path)
    finally:
        document.close()
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a PDF into PNG pages.")
    parser.add_argument("input_path", type=str)
    parser.add_argument("--output_dir", type=str, default=None)
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=2000)
    parser.add_argument("--dpi", type=int, default=None)
    args = parser.parse_args()

    input_path = abspath(expanduser(args.input_path))
    output_dir = abspath(expanduser(args.output_dir)) if args.output_dir else splitext(input_path)[0]
    try:
        dpi = int(args.dpi) if args.dpi is not None else calc_dpi_from_pdf(input_path, args.width, args.height)
        render_pdf(input_path, output_dir, dpi)
        print("Pages rendered to " + output_dir)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
