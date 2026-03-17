---
name: "pdf"
description: "Use when tasks involve reading, creating, or reviewing PDF files where rendering and layout matter; prefer the shared docs runtime plus the bundled render helper for visual checks."
---

# PDF Skill

## When to use
- Read or review PDF content where layout and visuals matter.
- Create PDFs programmatically with reliable formatting.
- Validate rendered output before delivery.

## Shared runtime
- This skill is expected to run from the global WSL2 docs runtime under `~/.codex/skill-runtimes/docs-python`.
- Bootstrap it with `~/.codex/skills/skill-manager/scripts/bootstrap-global-skill-runtime.py`.
- Prefer the launcher `scripts/use_docs_runtime.sh` instead of the current project's Python environment.

## Workflow
1. Use the shared docs runtime for PDF generation, extraction, and rendering helpers.
2. Use `reportlab` to generate PDFs when you need deterministic layout.
3. Use `pdfplumber` or `pypdf` for extraction, but explicitly distinguish extraction from layout fidelity.
4. Render pages visually with the bundled helper before claiming the PDF is polished.
5. Keep intermediate files organized and clean them up after final approval.

## Rendering command
```bash
scripts/use_docs_runtime.sh scripts/render_pdf.py /path/to/file.pdf --output_dir /tmp/pdf_pages
```

## Temp and output conventions
- Use `tmp/pdfs/` for intermediate files; delete when done.
- Write final artifacts under `output/pdf/` when working in a repo.
- Keep filenames stable and descriptive.

## Quality expectations
- Maintain polished visual design: consistent typography, spacing, margins, and section hierarchy.
- Avoid clipped text, overlapping elements, broken tables, or unreadable glyphs.
- State clearly when text extraction was performed but visual fidelity was not verified.
- Use ASCII hyphens only.

## Final checks
- Do not deliver until the latest rendered PNG inspection shows zero visual defects.
- Remove leftover temp outputs unless the user explicitly wants them preserved.
