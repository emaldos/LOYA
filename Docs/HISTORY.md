# How LOYA NG was developed
This page is for anyone picking the project up later: where the code came from, how it was built and tested, which decisions shaped it, and what is still open. For how the code works today, read [ARCHITECTURE.md](ARCHITECTURE.md).
## Timeline
| Version | What changed | Why |
|---|---|---|
| LOYA Note 5.1.1 | PyQt6 desktop app. Sortable tables, Linux fixes, `{PLACEHOLDER}` detection that ignores shell `{}` and JSON braces, themed update screen, launcher log rotation, deps fingerprint cache, `--skip-update`, already running detection | Quality and compatibility release |
| LOYA Note 5.1.2 | Already running check no longer kills the open app on Windows, stale pid files cleaned, `datetime.utcnow()` removed, `cryptography` 42.0.5 to 48.0.1 | Bug fix patch |
| LOYA Note 6.0.0 | PyQt6 UI replaced by a local HTML, CSS and JS UI in a native pywebview window (WebView2 on Windows, WebKitGTK on Linux), plus a customizable Dashboard. Qt only HTML, PDF and structured Markdown note import and export were retired | One UI stack for both platforms, easier to style and test |
| LOYA NG 1.0.0 (2026-11-24) | Version numbering reset. Superset of 6.0.0 plus encryption at rest (SQLCipher and Argon2id), tags and a backlinks graph, the Terminal extension, the AI extension with an MCP server and AI Roles, Reporting, Chain Diagrams and CVE Intel | First public release under the NG name. Moving from 5.x or 6.0.0 is a one time fresh install, because the updater only accepts a strictly greater version |
| LOYA NG 1.0.1 (2026-11-26) | Fixes and features listed below | First update on top of the public release |
| LOYA NG 1.0.2 (2026-11-26) | Full terminal tabs work when the app runs without a console, and the AI panel lists every provider with the connected ones first | Bugs found right after 1.0.1 shipped |
| LOYA NG 1.0.4 (2026-11-26) | "Export my work" exports only shareable content from an allowlist, with optional password protection, and Import previews then merges or replaces. Full backups are always encrypted and restore asks for the password. Connection tokens never go into a backup or export | Export All copied the whole Data/ folder, including API keys, connection tokens and the audit log |
| LOYA NG 1.0.3 (2026-11-26) | The launcher rebuilds the virtual environment when the system Python changes or its Python no longer starts, ties the dependency cache to the Python version, and reports an app that dies right after starting with its real error | A Kali upgrade from Python 3.13 to 3.14 left the venv unable to import pywebview while the launcher still said "running" |
| LOYA NG 2.0.0 | Terminal jobs survive a closed window or a crash through a detached job runner, scan import into Targets, a Loot store with hash identification, `[[` note links and notes tied to targets, CVSS 4.0, ATT&CK and EPSS on findings, report version compare, UI zoom, AI Futures dataset export, the Archive, no console windows on Windows and a full security audit (SA-85 to SA-313) | The v2.0.0 plan: 51 sessions in waves of parallel agents on git worktrees, merged and tested on `dev/v2.0.0` |
| LOYA NG 2.0.1 | Quick Run merged into Commands, page bars, one rule for elements with Ignore and Element, a new command form, the heading fold fix, Focus mode, manual order of categories and notes, Delete Group with a typed confirmation, note saves that cannot overwrite each other, short terminal names and side choice, a terminal in the Mini Window, CVE News cards, AI index notes, category and element tools, CMD end marker, test isolation, new logo | The owner's list after using 2.0.0, and the findings of the reviews of that work |
## Since the 1.0.0 public release
- Settings > AI reorganized: Agents first, Connections on top, AI Assistant moved in.
- Crash diagnostics: `Logs/crash.log` through faulthandler, uncaught errors to the Note log, app output to `Logs/app_output.log`.
- Connections setup: CLI calls run as background jobs in their own process group, Cancel always works, the MCP server picks a free port when 8765 is busy.
- Launcher startup screen, and the sign in status no longer flips to "not signed in".
- Terminal right click menu, and Claude Code and Codex CLI entries in the AI panel.
- Chains: 7 demo diagrams and one New chain button with a chooser.
- The CLI working folder moved outside the repository, because Codex extends trust to the whole enclosing git repository.
- The setup guide answers installer questions, and Verify no longer waits for the installer.
- Full terminal mode with vendored xterm.js 6.0.0: Claude Code, Codex, vim and htop work inside LOYA terminal tabs.
- Windows data hardening fix: the recursive `icacls` call left every file in `Data/` and `Logs/` with an empty ACL, so the app fell into recovery mode with "Permission denied". Installs hurt by it heal on the next start.
- AI written notes and commands write changeable values as `{Element}` placeholders, reusing existing elements by meaning, through the shared rule in `Cores/Services/ai_element_rules.py` and the new `parameter_match` MCP tool.
- Planning and report files were removed from the root and this `Docs/` folder was added.
- Export and backup: "Export my work" (allowlist in `Cores/Services/work_export.py`, import in `work_import.py`) replaces the full Data/ export, and every full backup is a password-protected `.loyabak` (`Cores/backup_password.py` keeps a remembered password in the OS keyring only).
- Launcher: a system Python upgrade (3.13 to 3.14 on Kali) no longer breaks an existing install. The venv is rebuilt when its Python changed or does not start, the dependency cache records the venv Python, `import webview` is checked, and an app that exits within 2.5 s of launch is reported with its output.
## 2.0.1
Built in parallel worktrees from `47c1eb4`, one agent per area.
- **Commands.** Quick Run had no items of its own, only stars, so the two pages became one list with a Fill for live target toggle. The right side panel became a centred card and the Tags column went away. A slow or failed bridge call cannot lose a star, the filter, the page size or a run setting: each is changed on the server and sent in order.
- **Shared page bar.** `UI/js/components/pager.js` and `UI/css/pager.css` (`.data-card`, `.data-scroll`, `.data-bar`). Only the middle scrolls, and the header and bar are opaque, so rows cannot show behind them. CVE News asks the server for one page at a time.
- **One element rule.** 2.0.0 had several parsers of `{name}` that did not agree: the fill, the missing value check of chain diagrams and the MCP tools each had their own. `Cores/elements.py` and `UI/js/components/elements.js` are now the only two, checked against the same cases. `{IPv4/Subnet}` and elements inside JSON fill, `{ name }`, `@{upstream}` and `%{http_code}` do not. The operator's choice for one occurrence is stored in the command text (`{!word}`, `{=name}`), so it travels with notes, exports and backups without a schema step.
- **Command form.** `LoyaCommandForm` replaced the popover of the note editor and the form of Commands; reports use it too. The field is a textarea over a painted layer that shows the elements in green, and the marks live beside the text, so the operator never sees or types them.
- **Heading folds.** The fold button was hit tested against the heading's box while the marker is drawn next to the text, so a centred heading could not be opened and a click in the margin folded it. Unfolding in the viewer was never stored, and undo, templates and pastes brought folds back. Folds are now stored at once through `notes.set_folds`.
- **Note editor.** The More panel became a part of the toolbar that opens in place, and Focus mode hides everything but the text and the tools. A command block takes at most 5 tags, checked in the form and again on the server; an old block with more keeps them.
- **Order of notes and groups.** Schema step 31 adds `NoteOrder` and `NoteGroupOrder` with gapped positions, so a move writes one row and note rows stay untouched. Dragging uses pointer events instead of HTML5 drag and drop. Delete Group plans what it deletes, asks for the word CONFIRM, and refuses when the group changed in between.
- **CMD sessions.** The end marker used `call echo ...^|...`, which cmd drops, so no CMD job ever ended. The new marker keeps `%ERRORLEVEL%` and never changes the command text. Where the exit code cannot be known the job gets no marker, because a wrong code is worse than none. `terminal.job_settle` closes such a job without a code once the shell is idle at its own prompt and nothing can still run; when that cannot be told it stays Running. PowerShell has no prompt rule. Output handling in both terminals is linear, so a hostile server cannot freeze the window with one long line.
- **Terminal names and sides.** The server owns the names of sessions (PS1, CMD1, KALI1), so the main window and the Mini Window agree. Closing a side keeps its session.
- **Saves.** A note save, a fold, an AI append and a version restore can no longer overwrite each other: each takes the write lock before it reads, or compares with what it read and retries. A late answer never touches the note that is open now, and the text of a save that failed after the editor moved on is kept as a draft.
- **Mini Window terminal.** `miniTerminal.*` is an exact allow list without a raw write, refused while LOYA is locked. Closing LOYA from the Mini Window now shows the running tasks card too.
- **AI.** `[[Name]]` in AI content is resolved to real link buttons on the server (it was stored as text before), one shared rule text keeps new content under one category, 8 new tools (152 in total: 2 for index notes, 3 for categories and order, 3 for elements), a message may use 16 tool rounds instead of 5, and Stop ends it on the server.
- **Test isolation.** Tests that did not use `IsolatedData`, and services with a hard coded `Data/` or `Logs/` path, wrote into the checkout they ran in, and shells started by tests could write the history of the user. A test process now redirects the data, backup, log and update state folders and the shell history (`HISTFILE`, PSReadLine) to a temporary folder from the start, and `tests/test_data_isolation.py` refuses new leaks of these kinds.
- **Logo.** `Assets/logox.png` is the owner's new logo; `logox_256.png` and `logox.ico` are made from it.
- **Documents.** The links to the removed LOYA Note repository are gone. The security audit had counted a full run of V05 with one failing test as a pass (2.0.0); the row was corrected, and the numbers of the 2.0.0 audit in this file too.
- **CI.** `test_parallel_commands_all_run` proves the overlap with a rendezvous instead of a time limit.
## 2.0.0
- **Terminal.** The terminal is always on, `clear` clears the panel and multi line commands stay whole (S01 to S03). Batch jobs and chain steps run in a detached job runner, so closing LOYA shows a Running tasks card instead of killing them, and jobs are attached again after a restart or a crash (S04 to S07). No app process opens a console window on Windows.
- **Tests and CI.** GitHub Actions run both suites on Windows and Linux, and the 56 known Windows failures were fixed (S08 to S10).
- **Targets and loot.** nmap, masscan, nuclei and ffuf output can be pasted or dropped into Targets with a preview before anything changes (S11, S12). A Loot store keeps credentials and hashes with hash type identification, the terminal offers to save credentials it detects, and a Loot view lists them (S13 to S15).
- **Notes.** `[[` links between notes with backlinks, notes tied to targets, and index notes (S16 to S18).
- **Reporting.** A CVSS 4.0 engine in the findings editor, report version compare, ATT&CK techniques and EPSS scores on findings, and bulk finding changes (S19 to S25).
- **UI.** UI zoom and a reduce motion setting (S26).
- **Storage.** SQLite with SQLCipher stays the only database. A PostgreSQL engine was built in S43 to S49 and removed before the release, see the decision below.
- **Archive (N10, S50, S51).** Notes, commands, reports, chains, targets and target profiles can be archived instead of deleted, hidden from the normal views and from AI access, and restored later.
- **Security (V01 to V15).** An SBOM with OSV and NVD triage, a secret scan in the pre-commit hook and CI, and an audit of the MCP server, the job runner, chains and AI Futures: 72 findings, 0 Critical, 0 High, 61 fixed with regression tests, 8 accepted with reasons, 1 open for an owner decision and 2 withdrawn with the PostgreSQL engine. See [SECURITY-AUDIT.md](SECURITY-AUDIT.md).
## 2.0.0: AI Futures (N8, sessions S27 to S41)
- **What it is.** A new sub tab, Settings > Import & Export > AI Futures, that turns approved notes, commands, findings, reports, evidence, chains and CVE Intel into dataset packages for RAG, fine tuning (SFT, CPT, DPO), tool, evidence, methodology, vulnerability and reporting knowledge, and evaluation, or all of them as a complete dataset. It runs offline, trains nothing and runs nothing. See [AI-FUTURES.md](AI-FUTURES.md).
- **How it was built.** S27 audited every store of the app and froze the contracts (a deny by default source registry, the normalized record, ids and hashes, interfaces, profiles and the package layout) so the later sessions could work in parallel on their own files: adapters (S28), classification, secret removal, sanitizing, pseudonyms and review (S29), the RAG, training and technical profiles (S30 to S32), evaluation, quality and splits (S33), the package writer (S34), the export service, jobs and bridge (S35), the settings UI (S36), saved profiles, history and incremental exports (S37), optional AI drafting with consent (S38) and the standalone utilities (S39). Gaps between sessions were closed in addenda instead of edits to frozen files.
- **Audit and acceptance.** S40 ran every profile in folder, ZIP and encrypted mode on plain and SQLCipher installs with a leak scan of every file and fixed SA-270 to SA-276. S41 wrote the user, format, security and developer docs and a committed example package that a test validates and rebuilds. It also fixed a linear chain (steps without a diagram) giving no methodology workflow, and made the validator read the `profile` field LOYA writes in the manifest.
- **Decisions worth keeping.** Deny by default and field allow lists instead of block lists; approvals tied to the source hash so any change needs a new approval; no row without a defensible answer, so SFT, DPO and evaluation never invent labels; targets only as keyed pseudonyms with the key never in a package; drafts in memory only until someone decides to give them a table; evaluation items isolated from training and RAG in the same export.
- **Open.** Archived items cannot be included on request, staging is plain text in `Data/` while a job runs, and the review queue is slow for very large review sources. See [AI-DATASET-SECURITY.md](AI-DATASET-SECURITY.md#residual-risks).
## How the work was organized
- **The original was the behaviour spec.** LOYA Note defined how a feature should behave while NG was built. Each feature was compared as `original file:line` against `NG file:line` and classified as present, different or missing. The repository of LOYA Note is gone, so the `port-from-original` skill that did this was removed in 2.0.1. The usual gap was missing wiring, not missing code: logic copied into a service but never called.
- **Phased plans sized for one AI session.** Big areas got a plan file with numbered sessions (the terminal plan had 31, S01 to S30b). Each session listed its files, dependencies and size, and a tracking table marked it implemented, flagged off, partial or not implemented. The suggested order was quick wins, then foundations, then the headline features, then the risky platform work.
- **Parallel work packages.** Work was split between agents by disjoint file sets, with ownership rules for shared files such as the API classes in `Cores/Bridge/api.py`.
- **Storage rebuild in two phases.** `Cores/storage_migration_plan.md` describes it: phase 1 added `crypto_store.py` and `db_driver.py`, phase 2 wired them in.
- **Security audit.** [SECURITY-AUDIT.md](SECURITY-AUDIT.md) ran in three stages (core and updater, then reporting, terminal, CVE, chains and the MCP tools, then a re-check after the storage rebuild). It enumerated every bridge method against the lock allow list, checked with an AST pass that every MCP tool authorizes, tried XSS payloads, checked dependencies against OSV and grepped git history for secrets. 39 findings: 37 fixed, SA-16 (unsigned updates) accepted, SA-37 (CSV formula escaping) open by decision. Each fix has a regression test named after its finding ID.
- **Linux UI audit.** Run on Kali in VMware under a harness that became the `linux-ui-audit` skill. It found 19 Linux only bugs (L1 to L19).
- **Linux end to end round.** Seven parallel testers, each with its own copy, demo data and Xvfb display, drove the app with real xdotool input. 40 bugs were fixed with a test each, then 9 more in a second round.
- **Quality gate.** `.claude/skills/ng-quality-gate/scripts/gate.sh` runs before every commit. See [DEVELOPMENT.md](DEVELOPMENT.md).
- **WSL is not Linux.** WSL is the quick loop for kernel behaviour (pty, `TIOCSWINSZ`, `setsid`), but it silently passes things a real desktop breaks: work area maximize, multi monitor, pkexec, notify-send and window manager drag. A real Kali VM is the check before a release.
## Decisions and lessons worth keeping
- **PostgreSQL was built and then removed (2.0.0).** S43 to S49 built a second storage engine: one storage layer, an embedded server on Windows, a journalled move from SQLite and back, and backups as SQLite snapshots. Before the release the owner removed it, because community PostgreSQL has no encryption of its data files, so encrypted installs would have had to stay on SQLCipher anyway, and LOYA is a single user desktop app where SQLite with SQLCipher protects more with less to run. The design is in the git history (commit 1ee6efb and the N9 merges).
- **Check control characters before calling a key broken.** "Ctrl+C does nothing" turned out to be a raw 0x03 byte in the source.
- **Incremental terminal rendering commits only complete lines.** Appending raw chunks mangled ANSI codes split across reads. This is tested against hundreds of random chunk splits.
- **`tests/` was once git ignored by accident.** Check `.gitignore` when a new folder will not commit.
- **ConPTY shipped flagged off with a pipe fallback**, because it could not be reproduced in the sandbox. Full terminal mode now uses it. Do not re-derive the struct definitions in `conpty.py`.
- **The Linux venv uses `--system-site-packages`** and skips the `pywebview[gtk]` extra, which pins a PyGObject that has to be built from source.
- **Linux elevation prefers sudo inside the terminal**; the pkexec path is unverified.
- **Never read window geometry inside `closing` or GTK callbacks**, and defer window destroy so the bridge call can return. Both deadlock otherwise.
- **WebKitGTK rendering** needs `WEBKIT_DMABUF_RENDERER_FORCE_SHM=1` and `WEBKIT_SKIA_ENABLE_CPU_RENDERING=1`. Disabling DMABUF instead killed the blur effects, and CSS tricks did not fix the ghost tiles.
- **WebKitGTK has no `localStorage`** in this setup, so UI state persists through the bridge into `settings.json`. It also needs `-webkit-user-select`, and its file dialogs are case sensitive with no overwrite confirmation (the app patches that).
- **The WebKitGTK 2.52 console does not reach stdout**, so the audit harness collects page errors itself.
- **No keyring held key when encryption is off.** The PIN derives a key with Argon2id. A keyring key would add lock out risk for little protection and would bind backups to one machine.
- **A restore never rolls back the audit log and never silently brings back an old PIN.**
- **On Windows, `icacls` with `(OI)(CI)` grants and `/T` empties file ACLs.** Harden the folder only and let the files inherit.
- **ConPTY children inherit a redirected parent's stdio.** LOYA runs under `pythonw` with stdout sent to a log, so `CreateProcessW` must pass `STARTF_USESTDHANDLES` with null handles, or the shell writes to the log, reads EOF and exits. Test ConPTY from a process with redirected stdio, not from a console.
- **Git for Windows converts line endings on checkout and on `git archive`** when `core.autocrlf=true`. This repository sets `core.autocrlf=false` locally, and release zips are built with `git -c core.autocrlf=false archive`, so Linux installs never get CRLF shell scripts. Files the app writes itself use `newline="\n"`.
- **AI tooling never gets literal target values in saved commands.** Values that change per target are elements, so one command works on every target.
## Ideas that were planned but not built
### Decisions waiting for the owner
- Ed25519 signed releases (closes SA-16).
- A passphrase instead of a 6 digit PIN.
- Saving a note under an existing name overwrites it silently.
- Bring back single note export.
- Default chain script policy "Sandboxed only".
- Excel safe CSV export (SA-37).
### Notes and editor
- Multi select with bulk move, tag and pin, and saved filter presets.
- "Add hosts to Targets" from an nmap table in a note.
### Reporting and workflow
- Clickable links in Linux PDFs.
- Engagement workspaces, a scope guard in the terminal, an operator activity log.
- A migration wizard from the original LOYA Note.
### Engineering
- A release check in CI, a headless Xvfb smoke test of the window.
- A hash chain for the audit log, target credentials in their own table, a PIN prompt on the remaining plaintext exports, a Windows sandbox for chain scripts.
- SQLite FTS5 search for notes.
## Known gaps
- HiDPI and multi monitor setups were never tested on real hardware.
- The Windows checklists in `Cores/storage_migration_plan.md` (section 9) and for the updater were not run end to end, and SA-23 and SA-39 still need a Windows confirmation.
- No real AI provider call is covered by tests; they use a fake provider.
- The floating terminal window (S16b) is not done, and the AI terminal tools over MCP (S24) are off by default.
- Open terminal issue: Ctrl+C with a nested identical prompt ends the outer job.
- A replace restore brings back `settings.json` including its security block, and restore is not atomic.
- Releases are not signed.
- About 50 tests still assert elapsed time.
- In full terminal mode, with ConPTY and on Linux, the shells LOYA starts write the commands they run, filled values included, to the history file of the shell (PSReadLine, bash, zsh).
