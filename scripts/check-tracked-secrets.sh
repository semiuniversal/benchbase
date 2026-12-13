#!/usr/bin/env bash
# Fail if git-tracked files likely contain MCP/API secrets (homelab hygiene).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "check-tracked-secrets: not a git repo" >&2
  exit 0
fi

mapfile -t TRACKED < <(git ls-files)

violations=0
report() {
  echo "check-tracked-secrets: $1" >&2
  violations=$((violations + 1))
}

for f in "${TRACKED[@]}"; do
  [[ -f "$f" ]] || continue
  # Skip vendored trees and lockfiles (noisy).
  [[ "$f" == third_party/* ]] && continue
  [[ "$f" == frontend/package-lock.json ]] && continue
  [[ "$f" == uv.lock ]] && continue

  if grep -qE 'Authorization["[:space:]]*:[[:space:]]*["'\''`]Bearer [a-zA-Z0-9_./+=-]{24,}' "$f" 2>/dev/null; then
    report "Bearer token in $f"
  fi
  if grep -qE '"url"[[:space:]]*:[[:space:]]*"https?://[^"]+/mcp"' "$f" 2>/dev/null; then
    if grep -qE 'Bearer [a-zA-Z0-9_./+=-]{24,}' "$f" 2>/dev/null; then
      report "MCP URL + Bearer in $f (use doc/examples/cursor-mcp.json.example instead)"
    fi
  fi
done

# settings.yaml must stay untracked
if git ls-files --error-unmatch config/settings.yaml >/dev/null 2>&1; then
  report "config/settings.yaml is tracked — must stay gitignored"
fi

if [[ "$violations" -gt 0 ]]; then
  echo "check-tracked-secrets: $violations issue(s). See doc/mcp-client-setup.md" >&2
  exit 1
fi
echo "check-tracked-secrets: ok"