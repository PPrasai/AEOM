#!/bin/sh
# AEOM hook launcher (AIP-aeom-core-006). Picks whichever Python exists:
# python3 on Linux/macOS; python or py under Git Bash on Windows (where `python3`
# may be the Microsoft Store stub, so each candidate is probed before use).
# stdin (the hook event JSON) passes straight through `exec`.
DIR="$(cd "$(dirname "$0")" && pwd)"
for PY in python3 python py; do
  if command -v "$PY" >/dev/null 2>&1 && "$PY" -c "import sys" >/dev/null 2>&1; then
    exec "$PY" "$DIR/aeom_hook.py" "$@"
  fi
done
echo "AEOM hook: no Python interpreter found; enforcement skipped (scripts still enforce at transitions)" >&2
exit 0
