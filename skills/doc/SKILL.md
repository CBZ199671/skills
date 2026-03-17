---
name: "doc"
description: "Use when the task involves reading, creating, or editing `.docx` documents, especially when formatting or layout fidelity matters; prefer the shared docs runtime plus the bundled render helper for visual checks."
---

# DOCX Skill

## When to use
- Read or review DOCX content where layout matters.
- Create or edit DOCX files with professional formatting.
- Validate visual layout before delivery.

## Shared runtime
- This skill is expected to run from the global WSL2 docs runtime under `~/.codex/skill-runtimes/docs-python`.
- Bootstrap it with `~/.codex/skills/skill-manager/scripts/bootstrap-global-skill-runtime.py`.
- Prefer the launcher `scripts/use_docs_runtime.sh` instead of relying on the current project's Python environment.
- The bundled renderer now writes `render-manifest.json` next to rendered pages so downstream reviews can record which backend actually produced the image.

## Workflow
1. Use the shared docs runtime for any Python helper or document-generation step.
2. Use `python-docx` for structured edits and creation.
3. Render the latest DOCX visually with the bundled helper after meaningful changes.
4. Record the render backend from `render-manifest.json` when handing off a review note.
5. If the helper used `structured-fallback`, treat it as controlled rendering evidence rather than full LibreOffice layout fidelity.
6. Do not patch or rewrite the bundled skill helper during normal task execution.
7. Keep intermediate files organized and clean them up after final approval.

## Rendering command
```bash
scripts/use_docs_runtime.sh scripts/render_docx.py /path/to/file.docx --output_dir /tmp/docx_pages
```

## System dependency
- `soffice` must be available globally as the DOCX -> PDF conversion backend.
- The shared bootstrap script installs LibreOffice into the user environment when missing.

## Temp and output conventions
- Use `tmp/docs/` for intermediate files; delete when done.
- Write final artifacts under `output/doc/` when working in a repo.
- Keep filenames stable and descriptive.

## Quality expectations
- Deliver a client-ready document: consistent typography, spacing, margins, and clear hierarchy.
- Avoid formatting defects such as clipped text, broken tables, or unreadable characters.
- Re-render after meaningful edits before claiming layout fidelity.
- Use ASCII hyphens only.

## Final checks
- Re-render and inspect every page at 100% zoom before final delivery.
- Remove leftover temp outputs unless the user explicitly wants them preserved.
