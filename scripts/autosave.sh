#!/usr/bin/env bash
# Runs after each Claude Code turn (Stop hook). Commits and pushes safely. Never force-pushes.
set -u
cd "${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}" || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0
[ -n "$(git status --porcelain)" ] || exit 0          # nothing changed

# Safety 1: never commit env files or key material
if git status --porcelain | awk '{print $2}' | grep -E '(^|/)\.env($|\.[^e])|\.pem$|\.key$' >/dev/null; then
  echo "autosave: refusing, secret-like file present (check .gitignore)" >&2; exit 0
fi
git add -A
# Safety 2: scan staged changes for secrets if gitleaks is installed (brew install gitleaks)
if command -v gitleaks >/dev/null 2>&1; then
  out=$(gitleaks git --staged --no-banner 2>&1); rc=$?          # gitleaks 8.19+
  if echo "$out" | grep -qi "unknown command"; then
    out=$(gitleaks protect --staged --no-banner 2>&1); rc=$?    # older gitleaks
  fi
  if [ $rc -ne 0 ]; then
    git reset -q; echo "autosave: gitleaks blocked the commit: $out" >&2; exit 0
  fi
fi
git commit -q -m "wip: auto-save $(date '+%Y-%m-%d %H:%M')" || exit 0
git push -q origin HEAD 2>&1 || echo "autosave: push failed (offline or not logged in)" >&2
exit 0
