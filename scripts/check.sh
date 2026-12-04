#!/usr/bin/env bash
# Every check this repo runs, locally and in CI. Pass a base ref to whitespace-check a branch: scripts/check.sh origin/main
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m pytest tests/ -q
git diff --check
git diff --cached --check
if [[ $# -gt 0 ]]; then
  git diff --check "$1"...HEAD
fi
if command -v shellcheck >/dev/null; then
  shellcheck ./scripts/*.sh ./*/scripts/*.sh ./*/scripts/adapters/*.sh
else
  echo "shellcheck not installed; skipped" >&2
fi
