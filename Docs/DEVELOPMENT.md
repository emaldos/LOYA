# Working on LOYA NG
How to set up, change, test and ship the code. Read [ARCHITECTURE.md](ARCHITECTURE.md) first so the folder names below mean something.
## Setup
1. Install Python 3.10 or newer. On Windows you also need the Edge WebView2 Runtime. On Linux install the WebKitGTK bindings listed in the root [README](../README.md#requirements).
2. Clone `https://github.com/emaldos/LOYA.git` and run `python RunLOYA.py` (`python3` on Linux). The first run builds `.venv_windows` or `.venv_linux` and installs the pinned packages from `Requirements.json`.
3. Optional: build the offline CVE index with `python tools/build_cve_index.py --install-seed`. It is not in git; releases carry it.
4. Install Node.js if you want to run the browser side tests.
Your data goes to `Data/`, `Logs/` and `Backups/` next to the code. They are git ignored and must never be committed. Use `python RunLOYA.py --recovery` to restore a backup or open logs when startup fails, and `python resetPIN.py` for a forgotten password.
## Running the tests
```bash
python -m unittest discover -s tests -p "test_*.py"
node tests/js/run_all.js
```
- Always run Python tests through discovery, even for one file: `python -m unittest discover -s tests -p "test_flow_nodes.py"`. `python -m unittest tests.test_x` breaks the `_isolate` import that keeps tests away from your real `Data/`.
- On Windows use `.venv_windows\Scripts\python.exe`, on Linux `.venv_linux/bin/python3`.
- Each file in `tests/js/` is its own runner. `run_all.js` runs every one of them (`run.js` is the main one) and exits 1 when any fails; `node tests/js/run_all.js notes_pro.js` runs only the runners you name. Set `LOYA_JS_RUNNER_TIMEOUT_MS` to change the 10 minute limit per runner.
- POSIX only terminal tests live in `tests/test_posix_pty.py` and skip on Windows. Run them on Linux or in WSL, from a copy inside the WSL filesystem, never from `/mnt/...` (both installs would share one `Data/`).
- The full Python suite takes well over half an hour on one machine (2114 s in the last measured 2.0.0 run), and the CI jobs have two hours.
- **Tests never write settings, the audit log, shell histories, logs or update files of the machine.** `tests/_isolate.py` moves the data, backup, log and update state folders, the log folder of the launcher module and the shell history (`HISTFILE`, PSReadLine) of the test process to a temporary folder as soon as it is imported, and `IsolatedData` gives one test its own `Data/`. Every test file that uses the app must import it, directly or through a helper; services ask `common_db.data_dir()` and `common_db.logs_dir()` instead of building a path. `tests/test_data_isolation.py` fails on a file or a service that does not.
- Tests do not depend on a stopwatch: prove the order of events, not how long they took.
### Windows test results
The 56 Windows failures known up to 1.0.4 were gone through in the v2.0.0 sessions S09 and S10. Most were real Windows bugs or tests that assumed a POSIX machine; the suite is expected to pass on Windows now. What was learnt, so new tests do not bring them back:
- **Compare paths by their real spelling.** `tempfile` on Windows often returns the 8.3 short form (`C:\Users\RUNNER~1\...`, also on GitHub runners) while `Path.resolve()` returns the long form. Compare with `os.path.normcase(os.path.realpath(...))` on both sides, never `abspath` against `resolve`.
- **Close a file before it is replaced or removed.** Windows refuses `os.replace` and `os.remove` on an open file. Concurrent `os.replace` onto the same file can also be refused for a moment: `settings_lock.write_json` and `crypto_store._replace` retry on Windows.
- **Command and script output is LF.** Chain diagram commands and script nodes turn CRLF into LF on Windows, so `${last.stdout}` and parsers see the same text on both platforms.
- **The default shell on Windows is PowerShell.** `echo a b` prints two lines there, `>nul` and `1>&2` do not work, and `{ ... }` blocks look like target placeholders. Quote multi word echoes and pick per shell commands with `per_shell()` from `tests/_flow_helpers.py`.
- **Home is `USERPROFILE`, not `HOME`.** A test that fakes the home folder sets both.
- **Text tools have other defaults.** The `pdftotext` on PATH may be xpdf, which writes Latin-1 unless given `-enc UTF-8`.
Tests skipped on Windows say why in the skip reason: POSIX permission bits, POSIX shell script stubs, symlinks that need Developer Mode, or a temp folder that sits inside a git repository on that machine (`test_ext_cli_launch` workspace tests; a home folder kept under git does that). Some older tests still assert elapsed time (for example the `test_db_driver` leftover sidecar check) and can fail on a heavily loaded machine; rerun the file once before you treat that as a regression.
### Automatic tests on GitHub
`.github/workflows/tests.yml` (120 minutes for each test job) runs on every push, pull request and by hand (Actions > tests > Run workflow). Jobs:
- **Line endings** runs `python tools/ci_checks.py line-endings` and fails when any tracked text file is stored with CRLF.
- **Version references agree** runs `python tools/ci_checks.py version`: `CurrentVersion.info`, `CurentVersion.info`, `DEFAULT_APP_VERSION` in `update_helpers.py` and the `RunLOYA.py` fallback must hold the same version.
- **Tests** runs on `windows-latest` and `ubuntu-latest` with Python 3.12, 3.13 and 3.14 and Node 22. On Windows the Python suite is split into 5 parallel jobs per Python version (`python tools/ci_shard_tests.py PART 5`, balanced by file size, every test module in exactly one part, Node tests in part 1), because one Windows job no longer fits the 120 minute limit. It installs the pinned `Requirements.json` packages with `python tools/ci_install.py` (the same package list `RunLOYA.py` installs, `--dry-run` prints the pip command), then runs the Python suite (under `xvfb-run` on Linux) and `node tests/js/run_all.js`. On Linux it adds `poppler-utils`, `bubblewrap` and `xvfb`.
- **linux-system-gi** builds a venv with `--system-site-packages` from the distro Python, the way `RunLOYA.py` does on Linux, so the PyGObject and WebKitGTK tests run instead of skipping.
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
- Keep `CurrentVersion.info`, `CurentVersion.info` and `DEFAULT_APP_VERSION` at the current version (3.0.0). Change them only for a release.
- Add a regression test for every fix: Python in `tests/`, browser side logic in `tests/js/`.
## House rules
- **Both platforms.** Every change must work on Windows and Linux. Gate platform code (`os.name`, `_IS_WINDOWS`, `_IS_LINUX`) and leave the other platform's behaviour unchanged.
- **Compressed code style.** The existing code has no blank lines, few comments and one line CSS rules. Match it in the lines you touch, keep names full and readable.
- **Local assets only.** No CDN scripts, fonts or icons. Vendored libraries live in `UI/vendor/` (see `UI/vendor/xterm/VENDOR.md`), icons under `Assets/`.
- **Separate files.** HTML in `UI/pages/` and `UI/windows/`, CSS in `UI/css/`, JS in `UI/js/`, Python in `Cores/`. No inline `<script>`, `<style>` or `style=`.
- **All JS to Python calls go through `bridgeCall`.** Never touch `window.pywebview.api` directly.
- **Errors are `ValueError("message the user can read")`.** The UI shows `err.message` in a toast.
- **Settings go through `Cores/settings_lock.py`.** Change them with `update_json` (or `load_settings` and `save_settings` under `SETTINGS_LOCK`), never from a display read (`read_settings`), and read with `known_settings` when the answer protects something. No other module opens `settings.json`.
- **Secrets.** Anything on screen that shows a filled command uses `LoyaElements.shown` or `ShownReplacer`; copy, type and run use the real text.
- **Element values at run time.** A run that fills elements goes through `LoyaValuePicker.resolveForRun` in the UI or `profiles/resolve.RunContext` in Python. Never read `values` of a target to fill a command yourself: an element with several values must ask, not take the first.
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
2. Map it to a permission key in `Cores/Services/ai_service.py`. A new AI Roles entity registers its keys from its own module with `ai_service.register_permission(key,entity,action,tools)` in `register_permissions()`, called at import (see `mcp_project_tools.py`); presets and defaults follow from the action (Delete is Deny by default). The AI Roles page lists every entity without a change in the UI.
3. Add it to [MCP-COVERAGE.md](MCP-COVERAGE.md) and update the tool total there, in the root README, in [SUBSYSTEMS.md](SUBSYSTEMS.md#ai), in `tests/test_mcp_profile_tools.py` and in `test_permissions_did_not_widen` of `tests/test_ai_placement.py`. `tests/test_security_v15.py` compares the table and the total with the server.
4. If AI agents should use it, mention it in the bundled skills under `AI Template/skills/`. A test checks that every tool a skill names exists. A changed skill needs a higher `loya-skill-version` and its new hash in `BUNDLED_SKILLS` of `tests/test_mcp_runtime.py`.
### Add a table
1. Create it lazily in the owning service with `CREATE TABLE IF NOT EXISTS` (and its indexes), so the service works before the migration ran. Keep the SQL in one constant of the service.
2. Add a schema step to `Cores/common_db.py` that runs the same SQL and raise `DB_SCHEMA_VERSION`. Never edit an old step. Refer to the table by name, never by step number.
3. Classify it in `Cores/Services/work_export.py` (`CONTENT` with a kind, `MACHINE` or `REBUILDABLE`) and in `Cores/Services/ai_futures/registry.py` (excluded unless it has a reason to be read), and add the row to [AI-FUTURES-SOURCES.md](AI-FUTURES-SOURCES.md). `tests/test_ai_futures_registry.py` and the work export tests fail on a table without a decision.
4. A table that belongs to a deletable item goes into that item's Recycle Bin payload, built by the owning service.
### Add a tab, card or action to a page you do not own
Use the extension points of `UI/js/components/extension-points.js` instead of editing the host page:
```js
LoyaExtensions.register("projects.tabs",{id:"my-tab",label:"My tab",icon:"clock",order:70,mount:(container,project)=>{container.textContent=project.name;return ()=>{container.textContent=""}}})
```
- Points: `projects.tabs`, `projects.actions`, `targets.data_views`, `settings.cards` (with `section`, one of the Settings section ids such as `extensions`, `update`, `importexport`, `tags`), `chains.toolbar` and `chains.row_actions`. An unknown point is refused.
- Load your script after `extension-points.js` in `UI/windows/main.html` (and `mini.html` if the Mini Window needs it). Hosts mount inside a try block, so a thrown error only hides your part.
- A new point needs a renderer in the host page and an entry in `LOYA_EXTENSION_POINTS`, with a test in `tests/js/`.
### Add a run path
Every way to start a command must pass the scope guard and the value picker:
- In the UI, resolve values with `LoyaValuePicker.resolveForRun`, then call `ScopeGuard.check(texts,{project_uid,target_id,path})` (or go through `termDispatchRun`, which does both) and pass the override token on.
- In Python, call `scope.gate.require(commands,context)` before the run starts; unattended runs use `gate.unattended` and skip what is out of scope. Use one of the `gate.PATHS` names, or add yours there.
- Record the run with its profile and project (`target_id`, `profile`, `project_uid`), and keep secrets out of logs, the audit log, notifications and process arguments.
- Tests: add the path to `tests/test_scope_run_paths.py`.
### Read or change braces in a command
Never write a regular expression for `{name}`. Use `Cores/elements.py` or `LoyaElements`: `fill` for text that is sent or copied, `plain` for text that is shown or exported, `LoyaElements.shown` for a filled command on screen, `literal` for text that must never become a mark, `parse` or `keys` to look. Change the rule in both files together and add the case to `tests/fixtures/element_cases.json`; `tests/test_elements.py` and `tests/js/elements.js` run it on both, and `tests/test_elements_users.py` and `tests/js/elements_users.js` fail when another file reads braces on its own.
### Add a table with pages
Put the table in `.data-card` > `.data-scroll` and an empty `.data-bar` under it (`UI/css/pager.css`), create the bar with `LoyaPager.create(host,{onPage,onSize,size})`, cut the list with `LoyaPager.slice`, and store the page size through a bridge setter that changes one key.
### Change what AI agents are told
What an AI reads about categories, links and what LOYA holds lives once in `Cores/Services/ai_workspace_rules.py` (skills take it from the `<!-- loya-organize-rule -->`, `<!-- loya-link-rule -->` and `<!-- loya-workspace-rule -->` markers). The rule for writing commands with `{Element}` placeholders lives once too, in `Cores/Services/ai_element_rules.py`. The in app AI, the Claude Agent prompt, the MCP server instructions, the tool descriptions, the AI templates and the bundled skills all read it from there (skills through the `<!-- loya-element-rule -->` marker). Edit it there, not in the copies.
### Change target profiles or elements
- Sections and fields live only in `Cores/Services/profiles/profile_catalog.json`. The form, the MCP catalog tool and the checks read it; do not add a field anywhere else. Keep the file plain JSON without blank lines; `tests/test_profile_catalog.py` checks the shape, the kinds and the element chips.
- A new field or element type needs its check in `profiles/values.py` and in `UI/js/components/profile-values.js`, and cases in `tests/fixtures/profile_value_cases.json`, which `tests/test_profile_values.py` and `tests/js/profile_values.js` run on both.
- Built-in elements are `profiles/builtin_elements.json`. Keep their names in line with `ai_element_rules.ELEMENT_MEANINGS`, and only offer feeds whose field type fits the value type (`element_config.feed_options`). Known ports are `profiles/known_ports.json`.
- Never write `values` or `services` of a target row: they are projections of the profile. Write through `profiles/model.py` with a `source`, or `Store.upsert_target` in old style code.
- A change to the row shape or the upgrade needs a case in `tests/test_profile_migration.py`: every old row must still fill every command exactly as before.
- New UI names a profile id `target_id` and a workspace id `workspace_id`; keep `profile_id` only where an old API already uses it.
- Run `python -m unittest discover -s tests -p "test_profile*.py"`, the same with `-p "test_element_config.py"`, and `node tests/js/run_all.js profile_values.js profiles_form.js profiles_list.js elements_tab.js value_picker.js targets_page.js`. After a change to resolution also run `flow_run.js`, `action_chains.js` and `-p "test_flow_service.py"`.
### Add a catalog field
1. Add the field to its section in `Cores/Services/profiles/profile_catalog.json`: `id` (`^[a-z][a-z0-9_]*$`, unique in the section), `label`, `type` (one of `values.FIELD_TYPES`), and as needed `options` or `option_set` (select types), `ref` (record links), `max`, `format`. Give it `help` and a `placeholder` when the format is not obvious: plain text, at most 120 characters, no dash characters, and a placeholder of a typed field must pass its own check. A field that should be matched on import goes into the section's `match_fields`.
2. A field that should fill an element: add `section.field` (or `section.field?filter_field=Option`) to the element's `feeds` in `builtin_elements.json`, only when the field type fits the element's value type (`element_config.feed_options`).
3. If AI agents should write it, regenerate the profiles template: write `templates_service.ai_targets_template()` to `AI Template/LOYA_Targets_AI_Template.md` (LF) and put the same text into `Targets_AI_Template.md` of `AI Template/LOYA_AI_Templates.zip`. `tests/test_mcp_profile_tools.py` (`TemplateTest`) compares both.
4. Run `python -m unittest discover -s tests -p "test_profile_catalog.py"`, the same with `-p "test_profile_values.py"` and `-p "test_mcp_profile_tools.py"`, and `node tests/js/run_all.js profile_values.js profiles_form.js`. The section and field totals named in the README and these docs (32 and 453 today) change with it.
### Add an importer
Scan and tool output goes through `Cores/Services/scan_import.py`; the recon parsers that fill records live in `Cores/Services/profiles/importers/`, and the scanner parsers (findings, applications, certificates) in `Cores/Services/parsers/`. For a scanner, see [Add a parser](#add-a-parser) first.
1. Write the parser. Most fit `importers/recon.py`: a function `name(text,collector,options)` that calls `collector.host(ip,hostname)`, `collector.add_port(host,scan_import._port(...))` and `collector.add_url(host,url)` for hosts and ports, and returns `_extras(records,fields,warnings)` for everything else (records per section as `{"match":{...},"fields":{...}}`, plain field values by path, warnings for values left out on purpose). Add it to `PARSERS`. A format with its own structure gets its own module, like `nmap_xml.py`. Parse XML only with defusedxml, cap every list, and never read a secret into a profile.
2. Register the format in `scan_import.py`: `FORMATS`, `FORMAT_LABELS` and `FAMILIES`, and teach `detect` (or `_json_format` for JSON) to recognise it without guessing wrong on the existing formats. Add the family to `RESCAN_FAMILIES` only when the tool reports every port it scanned.
3. Add the tool to `model.TOOL_SOURCES` in `profiles/` so its values keep the tool as source (otherwise they are `osint`), and to `TOOL_SOURCES` and `SOURCE_LABELS` in `UI/js/components/profile-values.js` (the picker has its own `SOURCE_LABELS` in `value-picker-model.js`).
4. In the UI add a row to `TGT_IMP_FORMATS` in `UI/js/pages/targets_import.js` (label and what it fills) and, when it only fills records, its id to `TGT_IMP_PROFILE_ONLY`. Name it in the drop hint and in the error text of `detect`.
5. Put a small, fake output under `tests/fixtures/importers/` (documentation IP ranges, example domains, emails with test or example) and add cases to `tests/test_profile_importers.py`: detection, the records and fields it fills, the warnings, and a profile ingest.
6. Add a section to [IMPORT-FORMATS.md](IMPORT-FORMATS.md): one table of tool field to profile field, and a "Not imported" line.
7. Run `python -m unittest discover -s tests -p "test_profile_importers.py"`, the same with `-p "test_profile_ingest.py"`, `-p "test_profiles_api.py"` and `-p "test_scan_import.py"`.
### Add a parser
A scanner or web tool that reports findings goes into `Cores/Services/parsers/`.
1. Create `parsers/<tool>.py` with `FORMAT` (the format id), `LABEL`, `looks_like(head)` (decides on the first 20000 characters without guessing wrong on the other formats) and `parse(text,collector,options)`. Use `common.py`: `iterate` for XML (defusedxml `iterparse` with DTDs, entities and external references refused, after `xml_root` checked the root element), `load_json`, `url_parts`, `url_host`, `Applications`, `Certificates`, `finding(...)`, `cves_in`, `severity_from_score`, `clean_text` (which redacts keys, auth headers and secret pairs) and `extras`. TLS rules are in `tls.py`. Clear each element after use so big files stream.
2. Call `collector.host`, `add_name`, `add_port`, `add_url` and `add_finding`; return `extras(records,fields,warnings)` for applications, certificates and other records. Never read a request, a response body, a credential or a cookie into the result. Secrets belong in Loot through `loot_service.add_bulk`, never in a profile.
3. Register the module in `parsers/__init__.py` (`MODULES`, and `GROUPS` for the Format list group), and the format in `scan_import.py` (`FORMATS`, `FORMAT_LABELS`, `FAMILIES`). Add the tool to `model.TOOL_SOURCES` and the UI lists (`TGT_IMP_FORMATS` in `targets_import.js`, `profile-values.js`).
4. Add a fake fixture under `tests/fixtures/parsers/` (documentation IP ranges, `example.com`) and `tests/test_parsers_<tool>.py`: detection, the mapping, caps and malformed input. Add an XML format to `tests/test_parsers_xml_safety.py`.
5. Add a section to [IMPORT-FORMATS.md](IMPORT-FORMATS.md) (one table and a "Not imported" line) and the format to the README list.
6. Run `python -m unittest discover -s tests -p "test_parsers_*.py"`, the same with `-p "test_scan_import.py"` and `-p "test_profile_importers.py"`, and `node tests/js/run_all.js targets_import.js`.
### Add a tool integration
The contract is [`Cores/Services/tools/integrations/CONTRACT.md`](../Cores/Services/tools/integrations/CONTRACT.md), version 1. In short:
1. Add `Cores/Services/tools/integrations/<name>.py` with one dict `INTEGRATION` (`contract` 1, `key`, `label`, `version`, `description`, `formats`, and the hooks `parse_output(text,config)` and or `before_launch(view,plan)`). `nmap.py` is the sample.
2. Add the module name to `registry.SHIPPED_MODULES`. Nothing else loads: never read integration code from the data folder, a tool file, an import or the network.
3. `parse_output` returns a parsed scan in the shape of `scan_import.parse()`; LOYA turns it into a profile batch and shows the import preview. `before_launch` returns a changed plan (a GUI hook returns an argv list, never a shell string); the risk confirm and the audit run on the result.
4. Point a built-in tool at it with `"integration": {"key": ..., "version": ..., "config": {...}}` and test it in `tests/test_tools_integrations.py`.
### Add a tool to the built-in catalog
1. Add an entry to `Cores/Services/tools/builtin_tools.json`: `id` `b_<slug>`, `name`, `alias` (lowercase, unique, not reserved), `category` (one of `model.CATEGORIES`), `kind` `cli` or `gui`, `target` `kali`, `binary` (the bare name), `package` (the apt package), `arguments` (a template with existing elements such as `{IPv4}` or `{URL}`, or empty), `terminal_mode` (`full` for interactive programs, CLI only), `needs_root`, `icon` (the category icon), a one line `description` without dash characters, and `docs_url` `https://www.kali.org/tools/<package>/`. No hot key: those belong to the user.
2. Keep `catalog_version` as it is for an added tool. The library stores only overrides by id, so a new built-in shows up for everyone at the next start; never reuse or rename an id.
3. Update the count and the spot checks in `tests/test_tools_model.py` (`CatalogTests`, 40 today) and the tool count in the README.
4. Run `python -m unittest discover -s tests -p "test_tools_*.py"` and `node tests/js/run_all.js tools_model.js tools_page.js tools_terminal.js tools_hotkeys.js`. `catalog.builtin_tools` validates every entry with `model.normalize_record` and refuses a duplicate id or alias at load.
### Change the Tools page
- Launch rules, availability and argv are in `Cores/Services/tools/launch.py`; every `subprocess` call must pass `hidden_process_flags` and never `DETACHED_PROCESS` or `shell=True` (`tests/test_hidden_windows.py`, `tests/test_tools_launch.py`).
- The pure UI rules (`@` parsing, terminal plan, hot key conflicts) are in `UI/js/components/tools-model.js` and tested by `tests/js/tools_model.js` without a browser. `terminal.js` only gets guarded hooks; keep it that way.
- Tools stay out of AI and MCP until the owner designs an approval flow for them.
- A GUI launch goes through `launch.launch_gui`, which checks the scope gate with the filled arguments; keep it the only GUI entry point.
### Change Projects
- Fields, limits, statuses, colours and link kinds live once in `Cores/Services/projects/model.py`; the bridge, the MCP tools and the page read them from there. Every reference from another table or store uses the project `uid`, never the integer id.
- A project is a hub of links: never delete, move or archive a linked item from project code, and keep links soft (a missing item keeps its row).
- Terminal binding logic stays in `UI/js/components/terminal-project.js`; `terminal.js` only gets guarded hooks and field plumbing, and an unbound tab must behave exactly as before (`tests/js/terminal_project.js`).
- A new MCP tool for projects goes into `Cores/Bridge/mcp_project_tools.py` under one of the four `projects_*` keys. Linked items come back as `{kind, ref, label, state}` only, run commands only with Terminal > Read, and every result passes the workspace secret scrubber. AI tools never bind tabs, export or import.
- Wave B project features are separate modules (`templates.py`, `time_store.py`, `activity.py`, `elements.py`, `move.py`) with their own UI files (`projects_templates.js`, `projects_time.js`, `projects_activity.js`, `projects_elements.js`, `projects_move.js`, `projects_finalize.js`). New project tabs register on `projects.tabs`; other packages write project events only through `projects.store.add_event`.
- Run `python -m unittest discover -s tests -p "test_projects_*.py"`, `-p "test_project_*.py"`, the same with `-p "test_mcp_project_tools.py"`, `-p "test_terminal_project_binding.py"`, `-p "test_report_project.py"` and `-p "test_evidence_project.py"`, and `node tests/js/run_all.js projects_model.js projects_page.js terminal_project.js reporting_project.js`.
## Testing on a real desktop
- Use the `linux-ui-audit` skill on Linux: it launches the app under a harness, drives it with real input, screenshots it and queries the live DOM. `seed_demo.py` fills a throwaway data folder with fake demo data.
- Before a release, run the app on a real Windows machine and on a real Linux desktop (Kali XFCE on X11 is the tested one). WSL is not enough for window, notification or elevation behaviour.
## Releasing
The full checklist is in the root [README](../README.md#reference) under "Release publishing". In short: set the version, commit and push, tag `vX.Y.Z`, build `LOYA-NG-vX.Y.Z.zip` with `git archive`, add the CVE index with `tools/build_cve_index.py --add-to-package`, sign the zip with `tools/sign_release.py sign`, then publish a GitHub release (not a draft, not a pre-release) with the zip, its `.sig` and the `cve-index-YYYYMMDD.sqlite.xz` asset. The updater only installs a package whose SHA-256 matches the release, whose Ed25519 signature checks against `RELEASE_PUBLIC_KEYS` in `Cores/Update/release_signature.py`, and whose `CurrentVersion.info` equals the tag. That tuple must hold the release public key before the first signed release is built.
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
| `AI Template/skills/` | Skills LOYA installs into the user's Claude Code or Codex when they connect it |
| `tools/build_cve_index.py` | Builds the offline CVE index for releases |
| `tools/build_attack_index.py` | Rebuilds `Assets/attack/attack-enterprise.json` (technique id, name, tactics, URL) from MITRE's Enterprise ATT&CK STIX bundle; the result is small and lives in git |
| `tools/build_password_filter.py` | Builds `Assets/wordlists/rockyou-top1m.bloom`, the leaked password filter behind the set and change password dialogs: `python tools/build_password_filter.py <rockyou.txt>` reads the top 1,000,000 lines (latin-1, line endings stripped), hashes each with SHA-256 into a Bloom filter at 0.1% false positives (about 1.8 MB) and writes a one line JSON header (format, version, bit count, hash count, entry count) before the bits. Never commit the wordlist itself; keep it in a temp folder and delete it after the build |
| `tools/gen_flow_catalog.py` | Regenerates `flow-catalog.js` from `flow_nodes.py` |
| `tools/sbom.py` | Builds the CycloneDX SBOM `Docs/SBOM.json` from `Requirements.json`, the venv it runs in (transitive packages and the native libraries inside the wheels), `UI/vendor/`, the bundled data and the runtimes; `--check` fails when the SBOM no longer covers them. It imports only the standard library at module level and asks the installed packages for the versions of their bundled native libraries; run it with the LOYA venv's Python |
| `tools/vuln_scan.py` | Scans an SBOM against OSV (PyPI, npm, Maven) and fails on an untriaged high or critical advisory; accepted risks live in `Docs/ACCEPTED-RISKS.json`; `--nvd` adds a report only NVD lookup for the runtime and native library CPEs |
| `tools/secret_scan.py` | The secret scan behind the commit hook and the `secrets` CI job (`--staged`, `--all`) |
| `tools/sign_release.py` | Ed25519 release signatures: `keygen` (passphrase protected private key outside the repository; prints the public key for `RELEASE_PUBLIC_KEYS`), `sign` (writes `<package>.sig`) and `verify` |
| `tools/bench_profiles.py` | Seeds a 20000 host workspace in a temporary data folder, single document and sharded, and times load, save, `run_candidates`, a 1000 host import, the MCP profile list and the AI Futures read, with encryption on and off |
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
