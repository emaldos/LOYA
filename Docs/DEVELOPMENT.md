# Working on LOYA NG
How to set up, change, test and ship the code. Read [ARCHITECTURE.md](ARCHITECTURE.md) first so the folder names below mean something.
## Setup
1. Install Python 3.10 or newer. On Windows you also need the Edge WebView2 Runtime. On Linux install the WebKitGTK bindings listed in the root [README](../README.md#requirements).
2. Clone `https://github.com/emaldos/LOYA.git` and run `python RunNote.py` (`python3` on Linux). The first run builds `.venv_windows` or `.venv_linux` and installs the pinned packages from `Requirements.json`.
3. Optional: build the offline CVE index with `python tools/build_cve_index.py --install-seed`. It is not in git; releases carry it.
4. Install Node.js if you want to run the browser side tests.
5. Optional, only for the PostgreSQL storage engine: on Windows run `python tools/fetch_postgres.py`, which downloads the pinned Zonky PostgreSQL build from Maven Central, checks its SHA-256 and unpacks it into `Runtime/pg/` (git ignored, about 92 MB). On Linux install the distribution server instead (`sudo apt install postgresql`); LOYA runs its own server in `Data/pg/` and never uses the system service. See [POSTGRES-MIGRATION.md](POSTGRES-MIGRATION.md#embedded-runtime-built-in-s46).
Your data goes to `Data/`, `Logs/` and `Backups/` next to the code. They are git ignored and must never be committed. Use `python RunNote.py --recovery` to restore a backup or open logs when startup fails, and `python resetPIN.py` for a forgotten PIN.
## Running the tests
```bash
python -m unittest discover -s tests -p "test_*.py"
node tests/js/run_all.js
```
- Always run Python tests through discovery, even for one file: `python -m unittest discover -s tests -p "test_flow_nodes.py"`. `python -m unittest tests.test_x` breaks the `_isolate` import that keeps tests away from your real `Data/`.
- On Windows use `.venv_windows\Scripts\python.exe`, on Linux `.venv_linux/bin/python3`.
- Each file in `tests/js/` is its own runner. `run_all.js` runs every one of them (`run.js` is the main one) and exits 1 when any fails; `node tests/js/run_all.js notes_pro.js` runs only the runners you name. Set `LOYA_JS_RUNNER_TIMEOUT_MS` to change the 10 minute limit per runner.
- POSIX only terminal tests live in `tests/test_posix_pty.py` and skip on Windows. Run them on Linux or in WSL, from a copy inside the WSL filesystem, never from `/mnt/...` (both installs would share one `Data/`).
- The PostgreSQL half of `tests/test_db_dialect.py` is skipped unless a server is available: set `LOYA_TEST_PG_DSN` to a server where you may create databases, or `LOYA_TEST_PG_BIN` to a folder holding `bin/initdb` and `bin/postgres` and the tests start a throwaway one. It needs psycopg from the `postgres` group of `Requirements.json` (`pip install psycopg==3.3.9 psycopg-binary==3.3.9`). `LOYA_TEST_ENGINE=postgres` runs every `IsolatedData` test on PostgreSQL. See [POSTGRES-MIGRATION.md](POSTGRES-MIGRATION.md#two-engine-tests-as-built).
- `tests/test_pg_runtime.py` starts real embedded servers only when binaries are there: `LOYA_TEST_PG_BIN` (a folder with `bin/initdb`, `bin/pg_ctl` and `bin/postgres`, such as `Runtime/pg/18.7.0-a545dccb` or `/usr/lib/postgresql/<major>`) or an unpacked `Runtime/pg/<version>`, plus psycopg. Otherwise that class is skipped with the reason and the rest (unpacking, pins, the fetch tool, fallbacks, recovery entries) still runs. The tests stop every server they start; none of them touches a server of another data folder.
- The full Python suite takes about 8 minutes.
### Windows test results
The 56 Windows failures known up to 1.0.4 were gone through in the v2.0.0 sessions S09 and S10. Most were real Windows bugs or tests that assumed a POSIX machine; the suite is expected to pass on Windows now. What was learnt, so new tests do not bring them back:
- **Compare paths by their real spelling.** `tempfile` on Windows often returns the 8.3 short form (`C:\Users\RUNNER~1\...`, also on GitHub runners) while `Path.resolve()` returns the long form. Compare with `os.path.normcase(os.path.realpath(...))` on both sides, never `abspath` against `resolve`.
- **Close a file before it is replaced or removed.** Windows refuses `os.replace` and `os.remove` on an open file. Concurrent `os.replace` onto the same file can also be refused for a moment: `settings_lock.write_json` and `crypto_store._replace` retry on Windows.
- **Command and script output is LF.** Chain diagram commands and script nodes turn CRLF into LF on Windows, so `${last.stdout}` and parsers see the same text on both platforms.
- **The default shell on Windows is PowerShell.** `echo a b` prints two lines there, `>nul` and `1>&2` do not work, and `{ ... }` blocks look like target placeholders. Quote multi word echoes and pick per shell commands with `per_shell()` from `tests/_flow_helpers.py`.
- **Home is `USERPROFILE`, not `HOME`.** A test that fakes the home folder sets both.
- **Text tools have other defaults.** The `pdftotext` on PATH may be xpdf, which writes Latin-1 unless given `-enc UTF-8`.
Tests skipped on Windows say why in the skip reason: POSIX permission bits, POSIX shell script stubs, symlinks that need Developer Mode, or a temp folder that sits inside a git repository on that machine (`test_ext_cli_launch` workspace tests; a home folder kept under git does that). Timing tests (`test_flow_engine` parallel and timeout checks, `test_db_driver` leftover sidecar check) can fail on a heavily loaded machine; rerun the file once before you treat that as a regression.
### Automatic tests on GitHub
`.github/workflows/tests.yml` runs on every push, pull request and by hand (Actions > tests > Run workflow). Jobs:
- **Line endings** runs `python tools/ci_checks.py line-endings` and fails when any tracked text file is stored with CRLF.
- **Version references agree** runs `python tools/ci_checks.py version`: `CurrentVersion.info`, `CurentVersion.info`, `DEFAULT_APP_VERSION` in `update_helpers.py` and the `RunNote.py` fallback must hold the same version.
- **Tests** runs on `windows-latest` and `ubuntu-latest` with Python 3.12, 3.13 and 3.14 and Node 22. It installs the pinned `Requirements.json` packages with `python tools/ci_install.py` (the same package list `RunNote.py` installs, `--dry-run` prints the pip command), then runs the Python suite (under `xvfb-run` on Linux) and `node tests/js/run_all.js`. On Linux it adds `poppler-utils`, `bubblewrap` and `xvfb`.
- **linux-system-gi** builds a venv with `--system-site-packages` from the distro Python, the way `RunNote.py` does on Linux, so the PyGObject and WebKitGTK tests run instead of skipping.
`.github/workflows/dependency-scan.yml` runs every Monday, by hand, and on every push or pull request that changes `Requirements.json`, `UI/vendor/`, `Docs/SBOM.json`, `Docs/ACCEPTED-RISKS.json`, the SBOM and scan tools or the workflow itself. Its two jobs (`windows-latest` with Python 3.13, and `ubuntu-latest` with a distro Python venv that sees the system site packages) install `Requirements.json`, check that the committed `Docs/SBOM.json` still covers it (`python tools/sbom.py --check`), rebuild the SBOM from that install and scan it with `python tools/vuln_scan.py`. The scan sends only public package names and versions to OSV. It fails on a high, critical or unscored advisory unless `Docs/ACCEPTED-RISKS.json` lists it with a decision, a reason and an expiry date that has not passed; low and medium advisories are printed for triage and do not fail the job. A failed OSV lookup also fails the job (exit 3), because nothing was checked.
Run the same checks locally before a push: `python tools/ci_checks.py`, `python tools/ci_install.py --dry-run`, the Python suite and `node tests/js/run_all.js`.
Reading a failing run: open the red job, then the red step. In a Python step search the log for `FAIL:` and `ERROR:`; each one is followed by its traceback, and the last lines give `Ran N tests` and the failure counts. In the Node step every runner prints one `PASS` or `FAIL` line, the failed checks are listed under it, and the summary names the failed runners. A failure that only one Python version or one OS shows is usually a platform difference: run that test file locally through discovery on the same OS before changing anything.
Making the Windows job required for merges (the owner does this on GitHub, only after the workflow has passed there at least once, because a check name can only be required after it has run): Settings > Branches (or Rules > Rulesets) > the rule for `main` > Require status checks to pass before merging > search for and add `Tests (windows-latest, Python 3.13)`, the other matrix entries you want, `Line endings (LF only)` and `Version references agree` > Save. With `gh`: `gh api -X PUT repos/emaldos/LOYA/branches/main/protection` with a `required_status_checks` body listing the same names. Nothing in this repository changes remote settings by itself.
## Before every commit
Run `.claude/skills/ng-quality-gate/scripts/gate.sh`. It runs both suites, lists line ending churn, checks the version files and refuses to stage `Data/`, `Logs/`, `Backups/`, `.env` or key shaped secrets.
- Turn on the secret hook once in every clone: `git config core.hooksPath .githooks`. From then on every `git commit` runs `tools/secret_scan.py --staged` and is refused when it adds an API key or token, a private key block, or a sensitive file (`Data/`, `Logs/`, `Backups/`, `.env`, key and certificate files, SSH keys, `.loyabak` backups, agent credential and session files). Only the first 8 characters of a hit are printed. Fake test values must say test, example or fake; files under `tests/fixtures/` may hold key files. Never bypass it with `--no-verify`: the `secrets` job in the GitHub workflow scans every tracked file and fails the run anyway. If a real secret was ever committed, rotate it; removing it from the next commit does not remove it from history.
- Stage files by name. Never `git add -A`.
- The repository is LF. Git for Windows usually has `core.autocrlf=true`, which rewrites files as CRLF on checkout. On Windows run `git config core.autocrlf false` once in your clone. Never commit a file whose only change is CRLF churn; `LICENSE` is a known offender.
- Build release zips with `git -c core.autocrlf=false archive ...`, or Git for Windows puts CRLF into every text file of the package.
- Keep `CurrentVersion.info`, `CurentVersion.info` and `DEFAULT_APP_VERSION` at the version in development (1.0.4). Change them only for a release.
- Add a regression test for every fix: Python in `tests/`, browser side logic in `tests/js/`.
## House rules
- **Both platforms.** Every change must work on Windows and Linux. Gate platform code (`os.name`, `_IS_WINDOWS`, `_IS_LINUX`) and leave the other platform's behaviour unchanged.
- **Compressed code style.** The existing code has no blank lines, few comments and one line CSS rules. Match it in the lines you touch, keep names full and readable.
- **Local assets only.** No CDN scripts, fonts or icons. Vendored libraries live in `UI/vendor/` (see `UI/vendor/xterm/VENDOR.md`), icons under `Assets/`.
- **Separate files.** HTML in `UI/pages/` and `UI/windows/`, CSS in `UI/css/`, JS in `UI/js/`, Python in `Cores/`. No inline `<script>`, `<style>` or `style=`.
- **All JS to Python calls go through `bridgeCall`.** Never touch `window.pywebview.api` directly.
- **Errors are `ValueError("message the user can read")`.** The UI shows `err.message` in a toast.
- **Settings writes hold `Cores/settings_lock.SETTINGS_LOCK`** and go through `settings_lock.update_json` or `write_json`. Some older services still use their own lock or a fixed temp name; do not copy that.
- **Generated files are never hand edited:** `UI/css/theme.css`, `UI/js/theme-tokens.json`, `UI/js/appearance-boot.js` (written at every start from `Cores/Theme/`) and `UI/js/components/flow-catalog.js` (from `tools/gen_flow_catalog.py`).
- **UI zoom.** Rects, mouse positions and `innerWidth`/`innerHeight` already come back in CSS px under zoom (`ui-zoom.js`), so place popovers and resize panels with them as usual. Two things are not converted: `screenX`/`screenY` deltas used for page sizes go through `uiZoomFromScreen`, and offsets sent to native window moves (`window.drag_to`) go back through `uiZoomToViewport`. Write viewport units as `calc(60vh*var(--ui-vu))`, never a bare `60vh`, and size the window shell with `100%`, not `100vw`/`100vh`; a test checks this.
## Recipes
### Add a bridge method
1. Put the logic in a function in the right `Cores/Services/*_service.py`.
2. Add a thin method to the matching class in `Cores/Bridge/api.py` or `Cores/Bridge/*_api.py`. JS calls it as `bridgeCall("namespace.method",[args])`.
3. Every bridge method is refused while the app is locked. If it must work on the lock screen, add it to `_LOCK_OPEN` in `api.py`, and expect the security audit tests to ask why.
4. Test the service function in `tests/`.
### Add a page
1. Create `UI/pages/x.html`, `UI/js/pages/x.js` with an `initX()` that fetches the fragment, sets `innerHTML` and wires events, and `UI/css/pages/x.css`.
2. In `UI/windows/main.html` add the stylesheet link, a `<section class="page" data-page="x">`, a `.nav-btn` with `data-page="x"` and the script tag before `app.js`. Script order matters because every file shares one global scope.
3. Add `x:initX` to `PAGE_LOADERS` in `UI/js/app.js`. Refresh data on the `loya:page-shown` event when `first` is false.
4. Prefix your globals (`x*`) so they cannot collide with `term*`, `notes*`, `rpg*`, `set*` and the rest.
### Add an MCP tool
1. Register it in `Cores/Bridge/mcp_server.py` or one of the `mcp_*_tools.py` files, guarded by the same `_check` permission call the neighbouring tools use.
2. Map it to a permission key in `Cores/Services/ai_service.py`.
3. Add it to [MCP-COVERAGE.md](MCP-COVERAGE.md) and update the tool total there and in the root README.
4. If AI agents should use it, mention it in the bundled skills under `AI Template/skills/`. A test checks that every tool a skill names exists.
### Change what AI agents are told
The rule for writing commands with `{Element}` placeholders lives once, in `Cores/Services/ai_element_rules.py`. The in app AI, the Claude Agent prompt, the MCP server instructions, the tool descriptions, the AI templates and the bundled skills all read it from there (skills through the `<!-- loya-element-rule -->` marker). Edit it there, not in the copies.
## Testing on a real desktop
- Use the `linux-ui-audit` skill on Linux: it launches the app under a harness, drives it with real input, screenshots it and queries the live DOM. `seed_demo.py` fills a throwaway data folder with fake demo data.
- Before a release, run the app on a real Windows machine and on a real Linux desktop (Kali XFCE on X11 is the tested one). WSL is not enough for window, notification or elevation behaviour.
## Releasing
The full checklist is in the root [README](../README.md#reference) under "Release publishing". In short: set the version, commit and push, tag `vX.Y.Z`, build `LOYA-NG-vX.Y.Z.zip` with `git archive`, add the CVE index with `tools/build_cve_index.py --add-to-package`, add the Windows PostgreSQL build with `python tools/fetch_postgres.py --stage --add-to-package LOYA-NG-vX.Y.Z.zip`, then publish a GitHub release (not a draft, not a pre-release) with the zip and the `cve-index-YYYYMMDD.sqlite.xz` asset. The updater only installs a package whose SHA-256 matches the release and whose `CurrentVersion.info` equals the tag.
PostgreSQL packaging: the binaries are never committed. `git archive` leaves out the git ignored `Assets/pg/`, so the release step `python tools/fetch_postgres.py --stage --add-to-package LOYA-NG-vX.Y.Z.zip` downloads (or reuses from `Runtime/pg/downloads/`) the jar pinned in `Requirements.json` under `postgres_server.windows`, checks the jar and archive SHA-256 and sizes, stages `Assets/pg/postgres-windows-x86_64.txz` and adds it to the zip under its top folder, stored without compression. That adds 24.4 MB to the zip (the largest entry; the updater limits are 200 MB per package and 100 MB per entry), and the 1.0.4 updater copies it because it sits under `Assets/`. The app unpacks it into `Runtime/pg/` at the first PostgreSQL start, after checking the SHA-256 again. Nothing is shipped for Linux, where the distribution server is used (SA-86). To move to a new Zonky release: pick one at least two weeks old, update `version`, `url`, `published`, both SHA-256 values and sizes and the `bundled` versions (the file versions of `postgres.exe`, `libcrypto-3-x64.dll` and the other DLLs), rebuild the SBOM and run `tests/test_pg_runtime.py` with `LOYA_TEST_PG_BIN` on the new build.
Security checks before every release, with the release venv (run them again after any pin change):
1. `python tools/secret_scan.py --all` finds no secret, key or sensitive file in any tracked file.
2. `python tools/sbom.py` rebuilds `Docs/SBOM.json` from the release venv, then `python tools/sbom.py --check` reports 0 coverage problems. Do it on Windows; on Linux rebuild into a temporary file to compare.
3. `python tools/vuln_scan.py --nvd --report <temp file>` exits 0. Triage every new advisory in `Docs/SECURITY-AUDIT.md` section 10 (installed version, affected range, reachable or not, decision, test). Upgrade a pin when a reachable issue needs it and run both suites after the upgrade; otherwise add the advisory to `Docs/ACCEPTED-RISKS.json` with a reason and an expiry date. The NVD part lists CVEs for the runtimes and the native libraries inside the wheels; it does not fail the scan, so read it.
4. Renew or remove `Docs/ACCEPTED-RISKS.json` entries that expire before the next planned release, and remove stale entries the scan reports.
5. Record the scan date, the result and the accepted risks in the release notes draft.
## Tools in this repository
| Path | What it is |
|---|---|
| `.claude/skills/ng-quality-gate/` | Pre commit gate script and rules |
| `.claude/skills/linux-ui-audit/` | Linux UI harness, demo data seeder and WebKitGTK pitfall list |
| `.claude/skills/port-from-original/` | Procedure for comparing a feature with the original LOYA Note |
| `AI Template/skills/` | Skills LOYA installs into the user's Claude Code or Codex when they connect it |
| `tools/build_cve_index.py` | Builds the offline CVE index for releases |
| `tools/build_attack_index.py` | Rebuilds `Assets/attack/attack-enterprise.json` (technique id, name, tactics, URL) from MITRE's Enterprise ATT&CK STIX bundle; the result is small and lives in git |
| `tools/gen_flow_catalog.py` | Regenerates `flow-catalog.js` from `flow_nodes.py` |
| `tools/sbom.py` | Builds the CycloneDX SBOM `Docs/SBOM.json` from `Requirements.json`, the venv it runs in (transitive packages and the native libraries inside the wheels), `UI/vendor/`, the bundled data and the runtimes; `--check` fails when the SBOM no longer covers them. It imports only the standard library at module level and asks the installed packages for the versions of their bundled native libraries; run it with the LOYA venv's Python |
| `tools/vuln_scan.py` | Scans an SBOM against OSV (PyPI, npm, Maven) and fails on an untriaged high or critical advisory; accepted risks live in `Docs/ACCEPTED-RISKS.json`; `--nvd` adds a report only NVD lookup for the runtime and native library CPEs |
| `tools/secret_scan.py` | The secret scan behind the commit hook and the `secrets` CI job (`--staged`, `--all`) |
| `tools/fetch_postgres.py` | Downloads the pinned Zonky PostgreSQL build for Windows from Maven Central, checks its SHA-256 and unpacks it into `Runtime/pg/` (developer checkout), stages it into `Assets/pg/` (`--stage`) or adds it to a release zip (`--add-to-package`); `--jar` uses an already downloaded jar. Standard library only |
| `tools/sql_dialect_audit.py` | Lists SQLite specific SQL in `Cores/` by rule with file and line; `--check` fails when it appears outside the allowed files (see [POSTGRES-MIGRATION.md](POSTGRES-MIGRATION.md)) |
## AI Futures
The dataset export has its own developer guide, [AI-FUTURES-DEVELOPMENT.md](AI-FUTURES-DEVELOPMENT.md): where each part lives, the contract freeze and its addenda, the registry decision rule, recipes for a new source, adapter, processor, converter, profile or bridge method, and the tests. The short rules:
- A new table, JSON store, file or folder is excluded from AI Futures until it has a decision in `Cores/Services/ai_futures/registry.py` and a row in [AI-FUTURES-SOURCES.md](AI-FUTURES-SOURCES.md); `tests/test_ai_futures_registry.py` fails otherwise. When in doubt, exclude.
- The contract files (`registry.py`, `models.py`, `contracts.py`, `profiles.py`, `layout.py`, `schema_lite.py`, `schemas/record.schema.json`) change only centrally, as an addendum in [AI-FUTURES-CONTRACTS.md](AI-FUTURES-CONTRACTS.md) or with a contract version bump.
- Nothing in `Cores/Services/ai_futures/` logs record content, and reasons and issues are codes, never captured text.
- Run `python -m unittest discover -s tests -p "test_ai_futures_*.py"` and `node tests/js/run_all.js ai_futures.js ai_futures_profiles.js ai_futures_drafting.js` after any change there. After a change to the package format, rebuild the example package with `python tests/_ai_futures_example.py`; `tests/test_ai_futures_docs.py` validates it, compares it with a fresh build and checks that the docs name every file, field, profile and bridge method.
| Path | What it is |
|---|---|
| `tools/ai_futures/validate_dataset.py`, `dataset_statistics.py`, `convert_dataset.py` | Standalone dataset package validator, statistics and converter (standard library only, run with `python -I`); see [`tools/ai_futures/README.md`](../tools/ai_futures/README.md) |
| `tests/_ai_futures_example.py` | Builds the example package `Docs/examples/ai-futures-example/` from fake data in an isolated data folder |
