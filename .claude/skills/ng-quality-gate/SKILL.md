---
name: ng-quality-gate
description: Pre-commit checks for LOYA NG - run both test suites, catch accidental CRLF line-ending churn, confirm the version was not changed by accident, and stage only intended changes. Use before every commit in this repo, or when asked to verify the tree is clean and ready.
---

# LOYA NG quality gate

Run `scripts/gate.sh` (relative to this skill directory) from anywhere; it prints a pass/fail summary. Then review its output before staging.

What it checks and why:

1. **Python suite**: `.venv_linux/bin/python3 -m unittest discover -s tests -p "test_*.py"` (on Windows: `.venv_windows\Scripts\python`). Import the module under test through the test discovery path - `python -m unittest tests.test_x` fails on `_isolate` imports.
2. **Node suite**: `node tests/js/run_all.js`, which runs every `tests/js/*.js` runner (`run.js` included) and fails when any one of them fails. Nothing is skipped by a file name or content heuristic any more.
3. **Line-ending churn**: files that are CRLF in the working tree but LF in `HEAD` produce whole-file diffs with no content change (this repo had 15 such files after editing on Windows). Content-free churn must **not** be committed; files with real edits should be normalised to the `HEAD` ending first (`sed -i 's/\r$//' file`). The gate lists both kinds.
4. **Version**: `Cores/Update/CurrentVersion.info`, `CurentVersion.info` and `DEFAULT_APP_VERSION` must stay at 1.0.4, the version in development. Only change them when the user names a new version.
5. **Secrets**: `tools/secret_scan.py --staged` refuses API keys and tokens, private key blocks and sensitive files (`Data/`, `Logs/`, `Backups/`, `.env`, `settings.local.json`, key files, `.loyabak`, agent credential files). The same scanner runs in the pre-commit hook (`git config core.hooksPath .githooks`) and, over every tracked file, in the CI `secrets` job.

Staging rule: stage files by name (never `git add -A`), leave the user's untracked notes and content-free CRLF churn out, and summarise what was deliberately left unstaged.
