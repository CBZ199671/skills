#!/usr/bin/env python3
"""Render a DOCX-like file to PNG pages using LibreOffice + PDFium.

Falls back to a structured DOCX-only renderer when LibreOffice conversion is
unavailable inside restricted benchmark sandboxes.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import textwrap
import xml.etree.ElementTree as ET
from os import makedirs
from os.path import abspath, basename, exists, expanduser, join, splitext
from pathlib import Path
from shutil import which
from typing import Any, Sequence
from zipfile import BadZipFile, ZipFile

TWIPS_PER_INCH = 1440
DEFAULT_DPI = 144
OOXML_SUFFIXES = (".docx", ".docm", ".dotx", ".dotm")


def require_pdfium() -> Any:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError(
            "Missing Python dependency 'pypdfium2'. Bootstrap the shared docs runtime, then retry."
        ) from exc
    return pdfium


def require_docx_document() -> Any:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError(
            "Missing Python dependency 'python-docx'. Bootstrap the shared docs runtime, then retry."
        ) from exc
    return Document


def require_reportlab_canvas() -> tuple[Any, tuple[float, float]]:
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
    except ImportError as exc:
        raise RuntimeError(
            "Missing Python dependency 'reportlab'. Bootstrap the shared docs runtime, then retry."
        ) from exc
    return canvas, letter


def ensure_system_tools() -> None:
    if which("soffice") is None:
        raise RuntimeError("Missing required system tool: soffice. Install LibreOffice, then retry.")


def is_ooxml_docx(input_path: str) -> bool:
    path = input_path.lower()
    if not path.endswith(OOXML_SUFFIXES):
        return False
    try:
        with ZipFile(input_path, "r") as archive:
            return "word/document.xml" in archive.namelist()
    except (BadZipFile, OSError):
        return False


def read_docx_page_size_inches(input_path: str) -> tuple[float, float]:
    with ZipFile(input_path, "r") as archive:
        xml = archive.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    sect_pr = root.find(".//w:sectPr", ns)
    if sect_pr is None:
        raise RuntimeError("Section properties not found in document.xml")
    pg_sz = sect_pr.find("w:pgSz", ns)
    if pg_sz is None:
        raise RuntimeError("Page size not found in section properties")
    width_twips = pg_sz.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}w") or pg_sz.get("w")
    height_twips = pg_sz.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}h") or pg_sz.get("h")
    if not width_twips or not height_twips:
        raise RuntimeError("Page size attributes missing in pgSz")
    width_in = int(width_twips) / TWIPS_PER_INCH
    height_in = int(height_twips) / TWIPS_PER_INCH
    if width_in <= 0 or height_in <= 0:
        raise RuntimeError("Invalid page size values in document.xml")
    return width_in, height_in


def calc_dpi_via_ooxml_docx(input_path: str, max_w_px: int, max_h_px: int) -> int:
    width_in, height_in = read_docx_page_size_inches(input_path)
    return round(min(max_w_px / width_in, max_h_px / height_in))


def run_cmd_no_check(command: list[str]) -> None:
    subprocess.run(
        command,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def convert_to_pdf(doc_path: str, user_profile: str, convert_tmp_dir: str, stem: str) -> str:
    direct_pdf = [
        "soffice",
        "-env:UserInstallation=file://" + user_profile,
        "--invisible",
        "--headless",
        "--norestore",
        "--convert-to",
        "pdf",
        "--outdir",
        convert_tmp_dir,
        doc_path,
    ]
    run_cmd_no_check(direct_pdf)
    pdf_path = join(convert_tmp_dir, f"{stem}.pdf")
    if exists(pdf_path):
        return pdf_path

    via_odt = [
        "soffice",
        "-env:UserInstallation=file://" + user_profile,
        "--invisible",
        "--headless",
        "--norestore",
        "--convert-to",
        "odt",
        "--outdir",
        convert_tmp_dir,
        doc_path,
    ]
    run_cmd_no_check(via_odt)
    odt_path = join(convert_tmp_dir, f"{stem}.odt")
    if exists(odt_path):
        odt_to_pdf = [
            "soffice",
            "-env:UserInstallation=file://" + user_profile,
            "--invisible",
            "--headless",
            "--norestore",
            "--convert-to",
            "pdf",
            "--outdir",
            convert_tmp_dir,
            odt_path,
        ]
        run_cmd_no_check(odt_to_pdf)
        if exists(pdf_path):
            return pdf_path
    return ""


def pdf_page_size_inches(pdf_path: str) -> tuple[float, float]:
    pdfium = require_pdfium()
    document = pdfium.PdfDocument(pdf_path)
    try:
        page = document[0]
        width_pts, height_pts = page.get_size()
        return width_pts / 72.0, height_pts / 72.0
    finally:
        document.close()


def calc_dpi_via_pdf(input_path: str, max_w_px: int, max_h_px: int) -> int:
    with tempfile.TemporaryDirectory(prefix="soffice_profile_") as user_profile:
        with tempfile.TemporaryDirectory(prefix="soffice_convert_") as convert_tmp_dir:
            stem = splitext(basename(input_path))[0]
            pdf_path = convert_to_pdf(input_path, user_profile, convert_tmp_dir, stem)
            if not pdf_path or not exists(pdf_path):
                raise RuntimeError("Failed to convert input to PDF for DPI computation.")
            width_in, height_in = pdf_page_size_inches(pdf_path)
            if width_in <= 0 or height_in <= 0:
                raise RuntimeError("Invalid PDF page size values.")
            return round(min(max_w_px / width_in, max_h_px / height_in))


def rasterize_pdf(pdf_path: str, out_dir: str, dpi: int) -> Sequence[str]:
    pdfium = require_pdfium()
    makedirs(out_dir, exist_ok=True)
    document = pdfium.PdfDocument(pdf_path)
    paths: list[str] = []
    scale = max(float(dpi) / 72.0, 0.01)
    try:
        for index in range(len(document)):
            page = document[index]
            image = page.render(scale=scale).to_pil()
            output_path = join(out_dir, f"page-{index + 1}.png")
            image.save(output_path)
            image.close()
            paths.append(output_path)
    finally:
        document.close()
    return paths


def rasterize_via_libreoffice(doc_path: str, out_dir: str, dpi: int) -> Sequence[str]:
    makedirs(out_dir, exist_ok=True)
    doc_path = abspath(doc_path)
    stem = splitext(basename(doc_path))[0]
    with tempfile.TemporaryDirectory(prefix="soffice_profile_") as user_profile:
        with tempfile.TemporaryDirectory(prefix="soffice_convert_") as convert_tmp_dir:
            pdf_path = convert_to_pdf(doc_path, user_profile, convert_tmp_dir, stem)
            if not pdf_path or not exists(pdf_path):
                raise RuntimeError("Failed to produce PDF for rasterization (direct and ODT fallback).")
            return rasterize_pdf(pdf_path, out_dir, dpi)


def extract_structured_docx_content(doc_path: str) -> dict[str, Any]:
    Document = require_docx_document()
    document = Document(doc_path)
    paragraphs: list[str] = []
    tables: list[list[list[str]]] = []
    for paragraph in document.paragraphs:
        text = " ".join(paragraph.text.split())
        if text:
            paragraphs.append(text)
    for table in document.tables:
        rows: list[list[str]] = []
        for row in table.rows:
            cells = [" ".join(cell.text.split()) for cell in row.cells]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append(rows)
    lines: list[str] = []
    lines.extend(paragraphs)
    for index, rows in enumerate(tables, start=1):
        if lines:
            lines.append("")
        lines.append(f"Table {index}")
        for row in rows:
            lines.append(" | ".join(cell or "-" for cell in row))
    if not lines:
        lines.append("(empty document)")
    return {
        "paragraphs": paragraphs,
        "tables": tables,
        "lines": lines,
    }


def docx_page_size_points(doc_path: str) -> tuple[float, float]:
    try:
        width_in, height_in = read_docx_page_size_inches(doc_path)
        return width_in * 72.0, height_in * 72.0
    except Exception:
        _canvas, letter = require_reportlab_canvas()
        return letter


def write_structured_pdf(doc_path: str, pdf_path: str) -> dict[str, Any]:
    canvas_module, _letter = require_reportlab_canvas()
    outline = extract_structured_docx_content(doc_path)
    page_size = docx_page_size_points(doc_path)
    pdf = canvas_module.Canvas(pdf_path, pagesize=page_size)
    pdf.setTitle(Path(doc_path).stem)
    page_width, page_height = page_size
    left_margin = 54
    top_margin = page_height - 54
    bottom_margin = 54
    cursor_y = top_margin
    for index, line in enumerate(outline["lines"]):
        if not line:
            cursor_y -= 10
            continue
        font_name = "Helvetica-Bold" if index == 0 else "Helvetica"
        font_size = 12 if index == 0 else 10
        pdf.setFont(font_name, font_size)
        wrap_width = max(24, int((page_width - (left_margin * 2)) / (7.2 if index == 0 else 5.8)))
        wrapped_lines = textwrap.wrap(line, width=wrap_width, replace_whitespace=False, drop_whitespace=False) or [""]
        for chunk in wrapped_lines:
            if cursor_y < bottom_margin:
                pdf.showPage()
                pdf.setFont(font_name, font_size)
                cursor_y = top_margin
            pdf.drawString(left_margin, cursor_y, chunk)
            cursor_y -= 16 if index == 0 else 13
    pdf.save()
    return {
        "paragraph_count": len(outline["paragraphs"]),
        "table_count": len(outline["tables"]),
        "structured_lines": len(outline["lines"]),
        "page_size_points": [round(page_width, 2), round(page_height, 2)],
    }


def rasterize_structured_fallback(doc_path: str, out_dir: str, dpi: int) -> tuple[Sequence[str], dict[str, Any]]:
    makedirs(out_dir, exist_ok=True)
    stem = splitext(basename(doc_path))[0]
    with tempfile.TemporaryDirectory(prefix="docx_structured_pdf_") as temp_dir:
        pdf_path = join(temp_dir, f"{stem}.pdf")
        summary = write_structured_pdf(doc_path, pdf_path)
        page_paths = rasterize_pdf(pdf_path, out_dir, dpi)
        return page_paths, summary


def write_render_manifest(
    *,
    out_dir: str,
    input_path: str,
    page_paths: Sequence[str],
    render_backend: str,
    fidelity_mode: str,
    fallback_used: bool,
    notes: list[str],
    source_error: str | None = None,
    structured_summary: dict[str, Any] | None = None,
) -> Path:
    manifest_path = Path(out_dir) / "render-manifest.json"
    payload: dict[str, Any] = {
        "input_path": abspath(input_path),
        "output_dir": abspath(out_dir),
        "render_backend": render_backend,
        "fidelity_mode": fidelity_mode,
        "fallback_used": fallback_used,
        "page_outputs": [Path(item).name for item in page_paths],
        "page_count": len(page_paths),
        "notes": notes,
    }
    if source_error:
        payload["source_error"] = source_error
    if structured_summary:
        payload["structured_summary"] = structured_summary
    manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest_path


def choose_dpi(input_path: str, max_w_px: int, max_h_px: int) -> int:
    if is_ooxml_docx(input_path):
        try:
            return calc_dpi_via_ooxml_docx(input_path, max_w_px, max_h_px)
        except Exception:
            return DEFAULT_DPI
    try:
        return calc_dpi_via_pdf(input_path, max_w_px, max_h_px)
    except Exception:
        return DEFAULT_DPI


def main() -> None:
    parser = argparse.ArgumentParser(description="Render DOCX-like file to PNG images.")
    parser.add_argument("input_path", type=str, help="Path to the input DOCX file (or compatible).")
    parser.add_argument(
        "--output_dir",
        type=str,
        default=None,
        help="Output directory for the rendered images. Defaults to a folder next to the input.",
    )
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=2000)
    parser.add_argument("--dpi", type=int, default=None)
    args = parser.parse_args()

    try:
        input_path = abspath(expanduser(args.input_path))
        out_dir = abspath(expanduser(args.output_dir)) if args.output_dir else splitext(input_path)[0]
        dpi = int(args.dpi) if args.dpi is not None else choose_dpi(input_path, args.width, args.height)

        page_paths: Sequence[str]
        manifest_path: Path
        if is_ooxml_docx(input_path):
            try:
                ensure_system_tools()
                page_paths = rasterize_via_libreoffice(input_path, out_dir, dpi)
                manifest_path = write_render_manifest(
                    out_dir=out_dir,
                    input_path=input_path,
                    page_paths=page_paths,
                    render_backend="libreoffice-pdfium",
                    fidelity_mode="full-layout",
                    fallback_used=False,
                    notes=["Rendered via LibreOffice to PDF and rasterized with PDFium."],
                )
            except RuntimeError as exc:
                page_paths, structured_summary = rasterize_structured_fallback(input_path, out_dir, dpi)
                manifest_path = write_render_manifest(
                    out_dir=out_dir,
                    input_path=input_path,
                    page_paths=page_paths,
                    render_backend="structured-fallback",
                    fidelity_mode="structured-evidence",
                    fallback_used=True,
                    notes=[
                        "LibreOffice conversion was unavailable in this environment.",
                        "Structured fallback rasterized extracted OOXML paragraphs and tables only.",
                        "Do not treat this output as full LibreOffice layout fidelity.",
                    ],
                    source_error=str(exc),
                    structured_summary=structured_summary,
                )
        else:
            ensure_system_tools()
            page_paths = rasterize_via_libreoffice(input_path, out_dir, dpi)
            manifest_path = write_render_manifest(
                out_dir=out_dir,
                input_path=input_path,
                page_paths=page_paths,
                render_backend="libreoffice-pdfium",
                fidelity_mode="full-layout",
                fallback_used=False,
                notes=["Rendered via LibreOffice to PDF and rasterized with PDFium."],
            )

        print("Pages rendered to " + out_dir)
        print("Render manifest written to " + str(manifest_path))
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
