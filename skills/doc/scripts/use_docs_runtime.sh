#!/usr/bin/env bash
set -euo pipefail
runtime_root="${CODEX_SKILL_RUNTIME_ROOT:-$HOME/.codex/skill-runtimes}"
python_bin="$runtime_root/docs-python/.venv/bin/python"
if [ ! -x "$python_bin" ]; then
  echo "Shared docs runtime is missing: $python_bin" >&2
  echo "Run ~/.codex/skills/skill-manager/scripts/bootstrap-global-skill-runtime.py first." >&2
  exit 1
fi
exec "$python_bin" "$@"
