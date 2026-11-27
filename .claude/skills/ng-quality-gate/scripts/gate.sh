#!/usr/bin/env bash
# LOYA NG pre-commit gate. Exit 0 only if everything passes.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"; cd "$ROOT" || exit 2
fail=0; say(){ printf '%s\n' "$*"; }
PY=.venv_linux/bin/python3; [ -x "$PY" ] || PY=.venv_windows/Scripts/python.exe; [ -x "$PY" ] || PY=python3
say "== Python tests ($PY)"
out=$("$PY" -m unittest discover -s tests -p "test_*.py" 2>&1); rc=$?
say "$(printf '%s\n' "$out" | grep -E '^(Ran|OK|FAILED)' | tail -2)"; [ $rc -eq 0 ] || { fail=1; printf '%s\n' "$out" | grep -E '^(FAIL|ERROR):' | head -20; }
say "== Node tests"
node tests/js/run_all.js || fail=1
say "== Line endings"
churn=(); crlf_edit=()
while IFS= read -r f; do
  [ -f "$f" ] || continue
  git cat-file -e "HEAD:$f" 2>/dev/null || continue
  head_crlf=$(git show "HEAD:$f" | grep -c $'\r$'); tree_crlf=$(grep -c $'\r$' "$f")
  if git diff --quiet --ignore-cr-at-eol -- "$f"; then churn+=("$f")
  elif [ "$head_crlf" -eq 0 ] && [ "$tree_crlf" -gt 0 ]; then crlf_edit+=("$f"); fi
done < <(git diff --name-only)
say "content-free CRLF churn (do NOT commit): ${#churn[@]}"; for f in "${churn[@]}"; do say "  $f"; done
say "real edits saved with CRLF over LF HEAD (normalise first): ${#crlf_edit[@]}"; for f in "${crlf_edit[@]}"; do say "  $f"; done; [ ${#crlf_edit[@]} -eq 0 ] || fail=1
say "== Version (must stay unchanged)"
for f in Cores/Update/CurrentVersion.info Cores/Update/CurentVersion.info; do
  [ -f "$f" ] || continue
  if git diff --quiet --ignore-cr-at-eol -- "$f"; then say "  $f unchanged ($(tr -d '\r\n' < "$f"))"; else say "  CHANGED: $f"; git diff --ignore-cr-at-eol -- "$f" | grep '^[-+][^-+]'; fail=1; fi
done
# Only real code assignments in .py files count (README/docs text that mentions the name is not a bump).
git diff --ignore-cr-at-eol -U0 -- '*.py' | grep -v '^+++' | grep -E '^\+.*DEFAULT_APP_VERSION[[:space:]]*(:[^=]*)?=([^=]|$)' && { say "  DEFAULT_APP_VERSION changed"; fail=1; }
say "== Secrets and sensitive files in staged changes (tools/secret_scan.py, also run by the pre-commit hook)"
"$PY" tools/secret_scan.py --staged || fail=1
[ $fail -eq 0 ] && say "GATE: PASS" || say "GATE: FAIL"; exit $fail
