# Architecture
LOYA NG is a Python desktop app. The UI is plain HTML, CSS and JS rendered in a native window by pywebview (WebView2 on Windows, WebKitGTK on Linux). Python owns all data and logic; the page talks to it only through a bridge object. There is no web server for the UI, no bundler and no JS framework. Subsystem internals (storage, security, updater, terminal, tools, chains, AI, reporting, CVE) are in [SUBSYSTEMS.md](SUBSYSTEMS.md).
## The big picture
```text
RunLOYA.py (system Python)            launcher: venv, deps, health check, recovery, pid file
   |
   +--> LOYA_NG.py (venv Python)    app process: crash logging, health check, lock state, windows
          |
          +--> Cores/Bridge/api.py    Api object bound to the window: one namespace per feature
          |       |
          |       +--> Cores/Services/*      feature logic
          |       +--> Cores/*.py            storage core: common_db, db_driver, crypto_store, doc_store
          |
          +--> UI/windows/main.html   shell page: titlebar, nav, panels, page sections
                  |
                  +--> UI/js/bridge.js       bridgeCall("namespace.method",[args]) returns a Promise
          +--> MCP server (127.0.0.1:8765)   same services, exposed to AI clients behind AI Roles
```
## Startup
### `RunLOYA.py`, the launcher
It runs with whatever Python the user starts it with, and its job is to get a healthy environment and then step aside. `main()` does, in order:
1. Parses `--skip-update`, `--verbose`, `--recovery`, `--reason`, `--wait-pid`, `--diagnostics`, `--install-cli` (`-ic`), `--uninstall-cli`, `--version` and `--help`; an unknown flag is warned about and ignored. `--diagnostics` prints the last start record and exit trace (`Cores/diagnostics.py report_text`, scrubbed) and exits. `--install-cli` writes the `#!/bin/sh` launchers `~/.local/bin/loya` and `~/.local/bin/LOYA` (mode 755, marked `LOYA_NG_LAUNCHER=1`, they run this `RunLOYA.py` with the arguments given), adds `~/.local/bin` to `PATH` in `.bashrc` or `.zshrc` when it is missing, and refuses to replace a file it did not write; `--uninstall-cli` removes only marked files. Both exit with code 1 on Windows.
2. Makes sure the update runtime files exist and syncs the installed version.
3. Opens `Logs/RunLOYA_YYYY-MM-DD.log` and prunes old logs (also the `RunNote_` logs of 2.0.1 and older) (`log_retention_days`, default 30), then prints the banner.
4. Reads `Requirements.json` (pinned packages, plus `linux_extra` on Linux) and checks the Python version.
5. Runs `Cores/Update/health_check.run_health_check()`. If it reports errors, the recovery console opens (restore a backup, downgrade, logs, diagnostics, retry). This is the screen you see when a data file cannot be read.
6. Checks `Data/loya.pid` so a second launch does not start a second app, and removes stale pid files.
7. Installs an update that was downloaded in the background, if one is staged.
8. Creates or repairs `.venv_windows` or `.venv_linux` (Linux uses `--system-site-packages` for PyGObject, Windows hides the folder).
9. Upgrades pip and installs packages only when the fingerprint of the requirements differs from `Data/deps_state.json`. Optional package groups are never installed here.
10. Checks the web engine: the WebView2 registry key on Windows, `gi.require_version("WebKit2", ...)` on Linux.
11. Starts `LOYA_NG.py` with the venv Python (`pythonw.exe` detached on Windows; on Linux with the WebKit rendering variables set), sends its output to `Logs/app_output.log`, writes the pid file and exits.
### `LOYA_NG.py`, the app
1. Installs crash logging: uncaught exceptions to `Logs/Note_log.log`, faulthandler to `Logs/crash.log`, and the GTK message writer (`Cores/gtk_messages.py`) on Linux. `Cores/diagnostics.py` writes the start record and the session marker `Logs/exit_trace.json`, and turns a marker left unclean by the last run into an entry of `Logs/exit_trace.log`.
2. Runs the health check again; a fatal report reopens `RunLOYA.py --recovery`. `backup_restore.recover_interrupted_restore()` finishes or rolls back a restore that was cut off, before the database opens.
3. `security_service.sync_lock_state()`: hardens the permissions of `Data/`, `Logs/` and `Backups/`, finishes or rolls back an interrupted storage migration, and locks the bridge if a password or encryption is set.
4. Starts the MCP server if a CLI is connected (`ext_connections_service.autostart()`).
5. `Cores/Bridge/api.create_main_window()` regenerates the theme files, restores the window geometry and binds the `Api` object, then `webview.start()`.
6. After the window shows: the GTK overwrite confirmation patch, auto backup, audit log pruning, the `loya-scheduler` thread, which ticks every 600 seconds for backups, report and project reminders, update checks and background update downloads, the diagnostics heartbeat (60 seconds), signal and web process logging, and the `loya-run-scheduler` thread of scheduled runs (`Cores/Services/run_scheduler.py`, 30 second tick, idle while locked). Clean exits mark the session marker with their reason (window closed, SIGTERM, update restart, recovery).
7. A launch only counts as good when the UI calls `update.launch_ready`. The updater relies on this to roll back a broken release.
8. On close: when something is still running (`terminal_service.running_tasks()`: terminal commands, batch jobs, chains, chain diagram runs, external agent runs), `WindowAPI._on_closing` cancels the close and the page opens the Running tasks card (`UI/js/components/running-tasks.js`). Each task gets Stop, plus Keep running when it runs in the detached job runner. Close LOYA sends `{keep,stop}` to `window.close_with_tasks`, which applies them and closes for real. A quit from the Mini window opens the main window with the same card (`MiniWindowAPI._offer_task_card`). A locked app and a restart for an update close without the card; runner jobs then keep running. If the page never answers, the next close goes through. Then window geometry is saved, terminal sessions are closed, the MCP server stops, the encrypted database is checkpointed and the session key is wiped.
## Windows
- `create_main_window()` and `create_mini_window()` in `Cores/Bridge/api.py` and `_create_window()` in `Cores/Bridge/quick_capture_api.py` (the quick capture box, `UI/windows/capture.html`) are the only `webview.create_window` calls. Both windows are frameless; the titlebar, dragging and resizing are done in JS through `WindowAPI`.
- The Mini Window is created on demand by `window.shrink()` and gets a smaller API (`MiniApi`: `window`, `theme`, `notes`, `commands`, `search`, `profiles`, `security`, `miniTerminal` and its own settings). Its tabs are Commands, Targets, Quick Space and Terminal. `profiles` lets its runs open the value picker card.
- Navigation is locked to the app's own files twice: `UI/js/components/nav-guard.js` blocks link clicks, form submits and drops in the page, and `_install_nav_guard` cancels any navigation outside `UI/` at the engine level.
- Platform specific code is gated with `_IS_LINUX` and friends: rounded corners (DWM on Windows, a transparent window only when a Linux compositor runs), GTK main thread dispatch, the Linux work area, and file dialog behaviour.
## The bridge
- `class Api` in `Cores/Bridge/api.py` has one attribute per namespace: `window`, `theme`, `dashboard`, `notes`, `commands`, `playbooks`, `targets`, `search`, `security`, `backup`, `recycleBin`, `notifications`, `onboarding`, `focusMode`, `tags`, `importExport`, `templates`, `update`, `terminal`, `ai`, `reports`, `evidence`, `reportsIO`, `reportAI`, `extAgents`, `cve`, `wsl`, `flows`, `chainHistory`, `loot`, `archive`, `aiFutures`, `profiles`, `tools`, `projects`, `alerts`, and the namespaces of the 3.0.0 wave B features: `scope`, `graph`, `schedules`, `diagnostics`, `sync` and `teamchat`, and the 3.1 namespaces `osint`, `osintGlue`, `monitor`, `notifyChannels`, `manifest`, `historyChain`, `quickCapture` and `pivot`, and on dev/v4 (unreleased) `ssh`, `knowledge` and `prefs`. Bigger namespaces live in their own `Cores/Bridge/*_api.py` file (`profiles_api.py`, `tools_api.py`, `projects_api.py`, `tags_api.py`, `scope_api.py`, `graph_api.py`, `schedules_api.py`, `diagnostics_api.py`, `sync_api.py`, `teamchat_api.py`, `osint_api.py`, `osint_glue_api.py`, `monitor_api.py`, `notify_channels_api.py`, `manifest_api.py`, `history_chain_api.py`, `quick_capture_api.py`, `pivot_api.py`, `ssh_api.py`, `knowledge_api.py`, `ui_prefs_api.py`). The Mini Window gets `scope.check` and `scope.override` only.
- Namespaces are camelCase, methods snake_case. JS calls `bridgeCall("terminal.get_settings")` or `bridgeCall("notes.save",[payload])`.
- Bridge methods are thin. They validate input and call a service function.
- Errors are raised as `ValueError("text for the user")`. The JS promise rejects and the caller shows `err.message` in a toast.
- **Lock guard.** Every public method is wrapped so it raises while the app is locked, except the ones listed in `_LOCK_OPEN` and `_LOCK_OPEN_TOP` (window, theme, unlock, a few terminal and update calls). A new method is locked by default.
- **Threads.** pywebview runs every bridge call on its own thread, so shared state needs locks. All `settings.json` writes go through `Cores/settings_lock.py` under one process wide `SETTINGS_LOCK`. Long work (AI streams, terminal sessions, chain runs, model downloads) runs on daemon threads and the UI polls it by id.
- **Python to JS** is mostly polling (`terminal.poll` adapts between 60 and 500 ms, AI streams, update progress, the Mini window's data signature). Direct pushes through `evaluate_js` exist in a few places only, for example `mcp_app_tools.notify_ui`, which tells the page that an AI changed data.
- Never touch GTK windows from window event handlers. Use `_run_on_gtk_main` or a short timer; reading geometry or destroying a window inside those callbacks deadlocks.
## The UI
- `UI/windows/main.html` is the whole shell: titlebar, AI panel, `#workArea` with one empty `<section class="page" data-page="...">` per page, the terminal panel, the bottom nav, lock screen and command palette.
- Pages load lazily. `goToPage(key)` in `UI/js/app.js` calls the page's loader from `PAGE_LOADERS` once (`initNotes`, `initChains`, ...), which fetches `UI/pages/<page>.html` into its section, then fires `loya:page-shown` with `{page, first}` every time the page is shown.
- `UI/js/components/` holds shared pieces: `toast.js` (`showToast`), `context-menu.js` (`openContextMenu`), `modal.js`, `confirm-dialog.js`, `ui-select.js`, `panel-dock.js` (docking the Terminal and AI panels left, right or bottom), `palette.js`, `lock-screen.js`, `titlebar.js`, `resize.js`, `pager.js` (`LoyaPager`, the page bar of every table), `elements.js` (`LoyaElements`, the element rule), `command-editor.js` and `command-form.js` (`LoyaCommandForm`, the one command form), `value-picker.js` and `value-picker-model.js` (`LoyaValuePicker`, the card that asks which value of an element to run with), `profile-card.js` and `profile-values.js` (the card shell and the value checks of the Targets page), `tools-model.js`, `tools-launch.js` (`LoyaTools`), `tools-hotkeys.js`, `tools-terminal.js` and `tools-mini.js` (the Tools runtime: launch, hot keys, `@alias` and the Mini Window tab, see [Tools](#tools)), `extension-points.js` (`LoyaExtensions`, see [Extension points](#extension-points)), `scope-guard.js` and `scope-editor.js` (scope checks and the Scope tab), `tag-chips.js`, `tag-picker.js`, `tag-tagged.js` and `tag-settings.js` (`LoyaTags`), `host-graph.js` and `host-graph-layout.js` (the graph view and its pure layout), `run-schedules.js` and `run-schedule-editor.js`, `sync-panel.js` and `sync-conflicts.js`, `diagnostics-card.js`, plus the terminal and AI panels.
- `UI/js/pages/` holds page logic. Big pages split their helpers into `*_core.js` files that load first.
- **One global scope.** Every script is a classic script tag, so load order in `main.html` matters (`bridge.js`, `nav-guard.js`, components, vendor, pages, `app.js` last) and globals carry an area prefix: `term*`, `ai*`, `notes*`, `rpg*` (reporting), `set*` (settings), `dash*`, `cve*`, `chh*`, `panelDock*`, `mini*`. Python reads `notesState` and `rpgS` by name, so do not rename them.
- **Commands is one page.** `snippets` (the old Quick Run) is an alias in `PAGE_ALIASES` of `app.js` that opens Commands with the fill on; `UI/js/pages/snippets.js` only holds the helpers both share. Tables use `.data-card`, `.data-scroll` and `.data-bar` from `UI/css/pager.css`: only the middle scrolls.
- Custom events tie pages together: `loya:page-shown`, `loya:live-target-changed`, `loya:target-keys-changed`, `loya:profiles-changed`, `loya:chains-changed`, `loya:chain-rendered`, `loya:ai-data-changed`, `loya:projects-changed`.
- **Themes.** `Cores/Theme/tokens.py` and `palettes.py` generate `UI/css/theme.css`, `UI/js/theme-tokens.json` and `UI/js/appearance-boot.js` at every start. Themes are `data-theme` (dark, light, royal, system) and `data-style` (glass or classic) on the root element. Page CSS lives in `UI/css/pages/`.
- **Zoom and motion.** `settings.json` `appearance.zoom` (80 to 150 in steps of 10) and `appearance.motion` (system, reduce, full) are written into `appearance-boot.js` as `data-zoom`, `data-motion-setting` and `data-motion` on the root, so the first paint already has them. `base.css` maps `data-zoom` to CSS `zoom` on `<html>` and turns every animation and transition off under `data-motion="reduce"`. `UI/js/components/ui-zoom.js` (loaded right after `nav-guard.js` in both windows) handles Ctrl+=, Ctrl+- and Ctrl+0 and keeps one coordinate unit under zoom: it wraps `getBoundingClientRect`, `getClientRects`, the mouse event `clientX`/`clientY`/`pageX`/`pageY`, `innerWidth`/`innerHeight` and the `elementFromPoint` family, so they all return CSS px of the zoomed page, the unit `style.left` and `style.width` take. It measures once per zoom level whether the engine already scales rects and viewport units, and sets `--ui-vu` for that.
- The page never gets real file paths. Dropped or picked files are staged through `importExport.stage_upload` (100 MB cap).
## Services
- Services in `Cores/Services/` are mostly module level functions with a few helper classes (`targets_service.Store` and the export classes). Each one owns one feature.
- Small modules in `Cores/` that belong to no service: `command_text.py` (decodes a stored command), `elements.py` (the one reader of `{ }` in commands; JS has its twin in `UI/js/components/elements.js`) and `note_order.py` (the manual order of notes and groups).
- Database access is always `with common_db.connection() as con:`, which commits, rolls back on error and closes. Connections go through `Cores/db_driver.py` so the same code works with plain SQLite and SQLCipher.
- Small JSON stores (targets, workspaces, element settings, notes metadata, drafts, terminal sessions, AI sessions, search indexes) go through `Cores/doc_store.py`: plain files normally, rows in the encrypted database when encryption at rest is on. `settings.json` always stays a plain file.
- Each area logs to its own logger and file in `Logs/`.
| Area | Main files |
|---|---|
| Notes, commands, targets | `notes_service.py`, `note_merge.py`, `commands_service.py`, `targets_service.py`, `profiles/` (see [Target profiles](#target-profiles)), `scan_import.py`, `parsers/` (scanner parsers), `loot_service.py`, `loot_checks.py` (credential reuse), `graph_service.py` (host graph), `tags_service.py`, `search_service.py`, `semantic_search_service.py`, `quick_space_service.py`, `templates_service.py`, `archive_service.py` |
| Settings, backups, notifications | `settings_service.py`, `dashboard_service.py`, `alerts_service.py` (long job, project date, certificate, domain and OSINT retention notifications), `health_service.py` (workspace health) |
| OSINT profile | `osint/` (model, policy, view, actions, quick, graph, links, history, held, erase, recycle), `osint_ai.py`, `osint_privacy.py`, `osint_glue.py`, `osint_findings.py`, `osint_report.py`, `profiles/importers/osint.py`, `profiles/importers/screenshots.py`, `tools/osint_tools.py`, `tools/osint_keys.py`; see [OSINT profile](#osint-profile) |
| Monitoring | `monitor_feed.py` (What changed), `notify_channels.py` (ntfy, Gotify, Matrix) |
| Quick capture | `quick_capture_service.py`, `Cores/global_hotkey.py` (outside `Services/`, it talks to the OS) |
| Pivot | `pivot_profiles.py` (per project pivot, command plans), `pivot_http.py` (SOCKS and HTTP proxy handlers for chain HTTP nodes) |
| Scope guard | `scope/` (extract, check, windows, store, gate); see [Scope guard](#scope-guard) |
| Scheduled runs | `run_schedules.py` (store, specs, approvals), `run_scheduler.py` (the thread) |
| Team sync | `sync/` (crypto, bundle, folder, git_transport, payload, merge, store, service); see [Team sync](#team-sync) |
| Team chat | `teamchat/` (tls, identity, handshake, session, frames, pairing, discovery, netif, netpolicy, server, service, store, rooms, messages, outbox, presence, shares, files, panic, audit, limits); see [Team chat](#team-chat) |
| Diagnostics | `Cores/diagnostics.py`, `Cores/gtk_messages.py` (outside `Services/`, they start before the app) |
| Security | `security_service.py` |
| Terminal | `terminal_service.py`, `conpty.py`, `wsl_kali_service.py`, and on dev/v4 `terminal_cast.py` (live cast), `terminal_notify.py` (done notifications), `ssh_connections.py` (saved SSH connections) |
| Tools | `tools/` (model, catalog, store, launch, detect, registry); see [Tools](#tools) below |
| Projects | `projects/` (model, store, overview, binding, transfer, closeout), `report_profile_fill.py`; see [Projects](#projects) below |
| Chains | `playbooks_service.py`, `flow_service.py`, `flow_engine.py`, `flow_nodes.py`, `flow_rules.py`, `flow_schema.py`, `flow_scripts.py`, `flow_store.py`, `flow_demos.py`, `chain_history.py`, `history_chain.py` (terminal history to a chain) |
| AI | `ai_service.py`, `ai_chat_service.py`, `ai_sessions_service.py`, `ai_index_service.py`, `ai_element_rules.py`, `ai_elements.py`, `ai_element_store.py`, `ai_element_review.py`, `ai_note_links.py`, `ai_placement.py`, `ai_workspace_rules.py`, `ai_note_detail.py` (note size), `ai_data_framing.py`, `mcp_local_service.py` |
| External agents | `ext_agents_service.py`, `ext_agent_claude_runner.py`, `ext_connections_service.py`, `ext_cli_launch.py` |
| Reporting | `reports_service.py`, `report_export*.py`, `report_pdf_*.py`, `report_xlsx.py`, `report_design.py`, `report_templates.py`, `report_sections.py`, `report_import.py`, `report_autogen.py`, `report_schedule.py`, `report_ai.py`, `evidence_service.py`, `report_service.py`, `report_workflow.py` and `report_board.py` (findings board), `report_dedupe.py` (duplicates), `report_status_file.py` and `status_file/` (client status file), `evidence_manifest.py` (signed manifest, verified by `tools/verify_manifest.py`) |
| Intel hub (dev/v4) | `knowledge_service.py` over the packs in `Assets/knowledge/`, built by `tools/build_knowledge.py`; MCP `mcp_knowledge_tools.py` |
| UI preferences (dev/v4) | `ui_prefs.py` (`settings.json` `ui_prefs`) |
| CVE Intel | `cve_service.py`, `cve_index.py`, `cve_index_updater.py`, `cve_guidance.py`, `cvss.py` |
| AI Futures (dataset export) | `ai_futures/` (registry, adapters, processors, converters, quality, writers, `service.py`, `jobs.py`, history and drafting); see [AI Futures](#ai-futures) below |
## Settings and feature switches
- Everything lives in `Data/settings.json`, created with defaults by the health check. Sections include `window`, `security`, `backup`, `update`, `dashboard`, `targets` and `extensions`.
- The `extensions` section holds `ai_enabled` (on by default) and the Terminal and AI panel size, dock side and behaviour keys. The Terminal itself is always on: `terminal_service.get_settings()` always reports `enabled: true`, and an old `terminal_enabled` key is dropped on the next terminal settings write.
- Every setter does read, modify and write under `SETTINGS_LOCK` through `settings_lock` (a file that cannot be read is never replaced, see [SUBSYSTEMS.md](SUBSYSTEMS.md#storage)) and returns the fresh settings. The Settings page calls the setter, then a refresh function such as `termRefreshEnabled()` so the rest of the UI updates without a restart.
## Files you should never edit by hand
- `UI/css/theme.css`, `UI/js/theme-tokens.json`, `UI/js/appearance-boot.js`: rewritten from `Cores/Theme/` at every start.
- `UI/js/components/flow-catalog.js`: generated from `Cores/Services/flow_nodes.py` by `tools/gen_flow_catalog.py`.
- `UI/vendor/`: vendored third party code with its own `VENDOR.md`.
## Runtime folders
- `Data/`: database, key file, settings, JSON stores, attachments, external agent workspaces, CVE index. Hardened to the current user at every start.
- `Logs/`: launcher, app, crash, update and per feature logs.
- `Backups/`: data backups, always encrypted `.loyabak` (password-wrapped data key with encryption at rest on, else a backup password kept only in the OS keyring when remembered). Older plain zips still restore.
- `Cores/Update/OldVersions/` and `Cores/Update/state.json`: code snapshots and updater state. On dev/v4 `OldVersions/` is created only when an update or a snapshot first needs it, so a read only install starts clean (the health check reports it as info).
None of these are in git. The root [README](../README.md#reference) lists every runtime path.
## AI Futures
The dataset export of Settings > Import & Export > AI Futures (v2.0.0, N8). It turns approved knowledge into dataset packages offline and never runs saved commands, chains or dataset content. User guide: [AI-FUTURES.md](AI-FUTURES.md); file formats: [AI-DATASET-SCHEMAS.md](AI-DATASET-SCHEMAS.md); protections: [AI-DATASET-SECURITY.md](AI-DATASET-SECURITY.md); extending it: [AI-FUTURES-DEVELOPMENT.md](AI-FUTURES-DEVELOPMENT.md).
```text
UI/pages/ai-futures*.html + UI/js/components/ai-futures*.js     settings sub tab, profiles and history panel, drafting panel
   |  bridgeCall("aiFutures.<method>")                          every method refused while locked, no MCP tool
Cores/Bridge/ai_futures_api.py (AiFuturesAPI)                    picked folders and packages only, sweeps stale staging at start
   |
Cores/Services/ai_futures/
   service.py, jobs.py        settings, catalog, preview, review, ExportRun, one job at a time on a daemon thread
   registry.py                deny by default source decisions and field allow lists
   adapters/                  read only readers -> normalized records (pending review)
   processors/, review.py     classify, secrets, sanitize, pseudonymize, provenance, review gate
   converters/                one converter per profile (rag, sft, cpt, dpo, tool, evidence, methodology, vulnerability, reporting, evaluation)
   quality/                   benchmark isolation, grouped splits, schema, duplicate, conflict and leakage checks
   writers/                   streaming writers and PackageWriter: staging in Data/, manifest, checksums, folder, ZIP or .loyaai
   history.py, saved_profiles.py, incremental.py, generation.py   profiles, history, incremental exports, AI drafting
tools/ai_futures/             standalone validator, statistics and converter, copied into packages
```
- The bridge namespace is `aiFutures` (attribute `self.aiFutures` of `Api`). The UI polls `aiFutures.poll` for job progress like the other long jobs.
- Its tables (`AiReviewApprovals`, `AiExportHistory`, `AiExportProfiles`, `AiSplitAssignments`, `AiExportRecords`, schema steps 22 to 26) live in the main database and hold ids, hashes, settings and counts only.
- `security_service.lock_now` calls `jobs.on_app_lock`, which stops the job, removes its output and zeroes the pseudonym keys.
## Target profiles
The Targets page (v3.0.0) has the tabs Profiles, Elements and Data. A profile is still one row of a workspace's `Targets.json`, so backups, the Recycle Bin, the Archive, Export my work and the AI Futures exclusions keep covering it. Behaviour and storage details are in [SUBSYSTEMS.md](SUBSYSTEMS.md#target-profiles).
```text
UI/pages/targets.html + UI/js/pages/targets.js          page shell, tab switch, workspace menu
   profiles_list.js, profiles_form*.js, profiles_ports*.js, profiles_transfer.js   Profiles tab, profile form, Ports card, export and import
   elements_tab*.js                                     Elements tab and element editor (the former Set Elements)
   targets_data.js (TGT_DATA_AREAS), targets_loot.js    workspace data panel and the per profile view registry
   targets_import.js                                    scan and list import preview
UI/js/components/value-picker*.js                       run card for commands, chains, diagrams and the Mini Window
   |  bridgeCall("profiles.<method>"), bridgeCall("targets.<method>")
Cores/Bridge/profiles_api.py (ProfilesAPI)              profile CRUD, values, records, ports, run candidates, ingest, export and import
Cores/Bridge/api.py (TargetsAPI)                        workspaces, element registry and element settings
   |
Cores/Services/targets_service.py (Store)               loads a workspace, upgrades old rows, routes old style writes into the model
Cores/Services/profiles/
   profile_catalog.json, catalog.py    32 sections, 453 fields with help and placeholders, kinds, groups and option sets
   builtin_elements.json, known_ports.json, element_config.py    38 built-in elements, 112 known ports, profile_config.json
   values.py                           field and element value checks, dedupe keys, bulk parsing
   model.py                            the profile document: values, records, ports, pins, last used, projections, size caps
   resolve.py                          candidates per element, states, RunContext
   migrate.py                          schema 1 to 2 upgrade, TargetsV1Backup, restore
   ingest.py, list_import.py           scan, OSINT, list and CSV record batches into one profile, stale ports, import log and undo
   importers/                          nmap_xml.py (defusedxml), recon.py (httpx, subfinder, amass, assetfinder, dnsx, naabu, theHarvester, crt.sh, holehe), csv_records.py
   transfer.py, transfer_merge.py      loya-profiles export and import with Merge, Replace, Skip and Copy
   drafts.py                           encrypted editor drafts (ProfileDrafts)
   shards.py                           one document per profile behind a manifest for big workspaces
Cores/Services/scan_import.py                           format detection, nmap text, masscan, nuclei, ffuf, the per host plan and the profile batch
Cores/Services/parsers/                                 nessus, openvas, burp, zap, nikto, testssl, sslscan, gobuster, feroxbuster, nmap_nse; common.py and tls.py shared
Cores/Services/loot_checks.py, UI/js/pages/targets_loot_matrix.js    LootChecks and the Reuse view (targets.profile_views, targets.workspace_views)
Cores/Services/graph_service.py, UI/js/components/host-graph*.js     host graph and attack paths (targets.profile_views, targets.workspace_views and projects.tabs)
```
- What each importer writes where: [IMPORT-FORMATS.md](IMPORT-FORMATS.md).
- Runs that fill elements record the profile: `CommandRuns` and `TerminalJobs` have `target_id` and `profile` (schema step 33), chain runs keep `target_id`, the profile name and the masked `selections`.
- Old target groups ("target profiles") are called Workspaces in the UI only. Files (`profiles.json`, `Profiles/<id>/`), database columns (`profile_id`) and the old bridge and MCP names keep their names. New code calls a profile id `target_id` and a workspace id `workspace_id`; `targets.list_workspaces`, `create_workspace`, `switch_workspace` and friends are aliases of the old methods.
- `tgtSwitchTab("targets")` still opens Profiles and `tgtSwitchTab("loot")` opens the workspace data panel on its Loot area. The Targets page has two tabs, Profiles and Elements. Each profile editor has a view switch, Form, Loot, Reuse, OSINT and Graph, built from `targets.profile_views` and showing that target only (Loot and Reuse and Graph filter by target id on the server). The Workspace data button on the Profiles tab opens the same areas across every profile, registered on `targets.workspace_views`. The last view is kept per workspace for the session, the hash `#targets/profile/<id>/<view>` follows it, and Alt+Shift+1 to 9 or the arrow keys on the switch change it.
- Big workspaces: above 200 profiles or 2 MB, `doc_store` stores `Profiles/<ws>/Targets.json` as a manifest and one document per profile (`profiles/shards.py`). Every reader still gets the full list from `doc_store.read_json`; `Store.save_targets` writes only the changed profiles. See [SUBSYSTEMS.md](SUBSYSTEMS.md#target-profiles).
## Tools
The Tools page (v3.0.0) keeps a library of Kali tools (and, on Windows, the user's own Windows programs) and starts them from a card, a hot key, the palette or `@alias` in the terminal. Behaviour and security rules are in [SUBSYSTEMS.md](SUBSYSTEMS.md#tools).
```text
UI/pages/tools.html + UI/js/pages/tools.js               page, filters, cards, card menu
   tools_editor.js, tools_detect.js                     add and edit card with the hot key recorder, detect card, import preview, settings popover
UI/js/components/tools-model.js                          pure: @ parsing, suggestions, terminal plan, hot key conflicts, filter and group
   tools-launch.js (LoyaTools)                          cache, launch, value picker, error card, palette actions, integration registry
   tools-hotkeys.js, tools-terminal.js                  keydown dispatcher, hooks that terminal.js calls for @alias
   |  bridgeCall("tools.<method>")                      every method refused while locked, no MCP tool
Cores/Bridge/tools_api.py (ToolsAPI)
   |
Cores/Services/tools/
   model.py                    record schema 1, library format, validation, hot key format
   catalog.py, builtin_tools.json    40 built-in Kali tools (catalog_version 1)
   store.py                    Data/tools.json through doc_store, overrides of built-ins, hidden ids, detection, export and import, Recycle Bin
   launch.py                   environment, availability, CLI line per shell, GUI argv and spawn
   detect.py                   one constant detect script, Kali menu parsing
   registry.py                 loads the shipped integrations and checks them against the contract
   integrations/               CONTRACT.md and the 19 shipped modules (nmap, the OSINT tools, gowitness, aquatone, EyeWitness) with osint_common.py
   osint_tools.py, osint_keys.py    OSINT touch levels and third party confirms, API keys in the keyring and per run config files
   output.py                   tool output into a profile through the import preview
UI/js/components/tools-mini.js                           the Tools tab of the Mini Window
```
- Integrations: [`Cores/Services/tools/integrations/CONTRACT.md`](../Cores/Services/tools/integrations/CONTRACT.md) is the contract (version 1). Only modules listed in `registry.SHIPPED_MODULES` load; nothing comes from the data folder, an import or the network.
- `terminal.js` only calls guarded hooks (`toolsTerminalAtActive`, `toolsTerminalSuggestItems`, `toolsTerminalAccept`, `toolsTerminalEnter`), the same pattern as the `/caller` hooks of `action-chains.js`. Jobs started by a tool have the source `tool` (label Tools, wrench icon).
- `shortcuts.js` adds a Tools section to the shortcut sheet through `toolsShortcutSheetItems`, and `palette.js` asks `toolsPaletteActions` for one Launch entry per tool.
## Projects
The Projects page (v3.0.0) holds one client engagement per project. A project is a hub of links, never a container: deleting or archiving it never deletes, moves or archives a linked item. Behaviour, storage and the binding rules are in [SUBSYSTEMS.md](SUBSYSTEMS.md#projects).
```text
UI/pages/projects.html + UI/js/pages/projects.js         page, list, head, tabs, LoyaProjects.open/refresh/current, loya:projects-changed
   projects_model.js                                    pure: filter, workspace groups, severity totals, timeline days, validation
   projects_overview.js, projects_items.js, projects_timeline.js, projects_details.js, projects_transfer.js
UI/js/components/terminal-project.js                     tab binding: termActiveBinding, bind card, tab and pane chips, LoyaProjectTerminal
UI/js/pages/reporting_project.js                         report Project block, Fill from profile, Import findings from profiles
   |  bridgeCall("projects.<method>"), MiniApi.projects.binding_state
Cores/Bridge/projects_api.py (ProjectsAPI, MiniProjectsAPI)
Cores/Bridge/mcp_project_tools.py                        18 MCP tools under the AI Roles entity Projects
   |
Cores/Services/projects/
   model.py        statuses, colours, link kinds, event kinds, limits, normalize_project, contacts, links
   store.py        Projects, ProjectLinks, ProjectTasks, ProjectEvents: CRUD, links with state, tasks, events, Recycle Bin
   overview.py     overview cards, timeline merge, runs tagged with the project, finalize offer
   binding.py      binding_options and binding_state for terminal tabs
   transfer.py     loya-project export and import with a preview token
   schema.py       the three Projects schema steps of wave B
   templates.py, task_templates.json    checklist templates (built in JSON, user templates in ProjectTaskTemplates)
   time_store.py   ProjectTime: timer, entries, suggestions, totals, report placeholders
   activity.py     one time ordered activity view and its CSV and Markdown export
   elements.py     ProjectElementValues: per project element values
   move.py         Move to workspace preview and apply
   closeout.py     close-out wizard: steps, cleanup items from Loot, terminal history and notes, Markdown record
UI/js/pages/projects_extensions.js                       renders projects.tabs and projects.actions
UI/js/pages/projects_templates.js, projects_time.js, projects_activity.js, projects_elements.js, projects_move.js, projects_finalize.js, projects_closeout.js
UI/js/components/pivot-profile.js, terminal-pivot.js    projects.tabs "Pivot", the header badge, the terminal chip and prefix
Cores/Services/report_profile_fill.py                    Fill from profile, profile findings into a report
Cores/Services/terminal_service.py                       bind_session, unbind_session, session_binding, job_project
```
- Ids: bridge methods and the archive use the integer `Projects.id`; every other table and store refers to a project by its `uid` (`pj_` plus 16 hex), so export, import and Recycle Bin restore never remap.
- A project lives in one workspace, fixed at creation. Target links are profile ids of that workspace.
- The bottom nav centre reads Tools, AI, Terminal, Projects.
## Extension points
`UI/js/components/extension-points.js` (`LoyaExtensions`) lets a package add a tab, card, view or action to a page it does not own. A package registers into a named point from its own file and never edits the host page.
| Point | Rendered by | Spec |
|---|---|---|
| `projects.tabs` | the project page (`projects_extensions.js`) | `{id,label,icon,order,mount(container,project)}` |
| `projects.actions` | the project header | `{id,label,icon,run(project)}` |
| `targets.profile_views` | the view switch of the profile editor (`profiles_form_shell.js`) | `{id,label,icon,order,mount(container,context),refresh(container,context),count(context)}`, context holds `target_id`, `target_name`, `kind`, `read_only`, `workspace_id`. `targets.data_views` is an alias |
| `targets.workspace_views` | the workspace data panel (`targets_data.js`) | `{id,label,icon,order,mount(container,context),refresh,count}` |
| `settings.cards` | Settings, per section (`settings.js`) | `{id,section,title,order,mount(container)}` |
| `chains.toolbar`, `chains.row_actions` | the Chains page | `{id,label,icon,order,run(context)}` |
- `register(point,spec)`, `list(point)` (sorted by `order`), `mount(point,container,context)` and `run`. A mount may return a cleanup function. Hosts call `mount` inside a try block, so one broken extension never breaks the page.
- Users: Scope (project tab, Settings > Extensions card), Reuse, Graph and OSINT (Data views), Graph, Time, Activity, Elements, Schedules, Team sync, Team chat, Changes and Pivot (project tabs), Findings board, Evidence manifest and the pivot badge (project actions), Schedules (Chains toolbar and row action), Tags, Scheduled runs, Diagnostics, Team sync, Team chat, Quick capture hotkey, OSINT and privacy and Evidence manifest signing key (Settings cards).
## Scope guard
```text
UI/js/components/scope-guard.js (ScopeGuard)     check before every run, the confirm lines, the override flow, typed line checks
UI/js/components/scope-editor.js                 projects.tabs "Scope" and settings.cards "Scope checks"
   |  bridgeCall("scope.check|override|get|save|defaults|set_defaults")
Cores/Bridge/scope_api.py, mcp_scope_tools.py    scope_get and scope_check (read only)
Cores/Services/scope/
   extract.py   hosts out of a filled command (secrets masked first, 200 hosts at most)
   check.py     verdict per host against project rules and the scope section of linked profiles
   windows.py   test windows, time zones, project dates
   store.py     ScopeRules, ScopeWindows, ScopeSettings, ScopeOverrides
   gate.py      evaluate, override (one time token, 120 seconds), require, unattended
```
- Python run paths call `gate.require` (`terminal_service.start_chain` and `start_batch`, `flow_engine` per command node, `tools/launch.launch_gui`, the MCP run tools). JS run paths ask `ScopeGuard` first and pass the override token. Schedules use `gate.unattended`, which never overrides.
## OSINT profile
The OSINT view of a profile and the OSINT area of the workspace data panel (3.1). User guide: [OSINT.md](OSINT.md); behaviour and rules: [SUBSYSTEMS.md](SUBSYSTEMS.md#osint-profile).
```text
UI/js/pages/profiles_form_shell.js                     the Form, Loot, Reuse, OSINT switch of the profile editor
UI/js/pages/osint_view.js + osint_core.js               view shell, access banners, legal notice, erase and CSV export
   osint_table.js                                       Table view (OSINT rows and host data rows)
   osint_timeline*.js                                   History card (More > History)
UI/js/components/osint-graph*.js                        Graph view of the target (canvas, grouped by type), fed by osint.target_graph (Cores/Services/osint/merged.py)
   osint_detail.js, osint_review*.js, osint_quick_add*.js   detail drawer, review drawer, Quick Add
   osint_data_area.js                                   targets.workspace_views "OSINT"
   osint_glue*.js                                       Add to finding, Add to note, External footprint
UI/js/components/osint-settings.js                      settings.cards "OSINT and privacy" (Security)
UI/js/components/tools-osint.js                         OSINT touch levels, third party confirm and API keys on the Tools page
   |  bridgeCall("osint.<method>"), bridgeCall("osintGlue.<method>")
Cores/Bridge/osint_api.py, osint_glue_api.py
Cores/Bridge/mcp_osint_tools.py                         osint_summary, 6 read tools (OSINT > Read), 4 write tools (OSINT > Edit)
   |
Cores/Services/osint/
   model.py      sections, entity types, relations, settings, the four Osint* tables, lock check
   policy.py     authorization, legal notice, the screen (held, dropped, Loot, raw output evidence), commit
   view.py       entities, cards, table, timeline and graph data
   actions.py    Quick Add save, links, confidence, merge, review decisions, CSV export
   quick.py, graph.py, links.py, history.py, held.py, erase.py, recycle.py
Cores/Services/osint_ai.py        masking and pseudonyms for every AI reader
Cores/Services/osint_privacy.py   masker for reports, exports and the feed; strip_profile for sync and team chat
Cores/Services/osint_glue.py, osint_findings.py, osint_report.py   notes, findings, the External footprint section
Cores/Services/profiles/importers/osint.py, screenshots.py        the 3.1 parsers
```
- Every OSINT write goes through `policy.commit` (imports, chains, schedules, MCP) or `actions.py` (the view). `profiles/ingest.py` hands OSINT batches to the policy (`policy.applies`).
- Schema step 48 adds `OsintLinks`, `OsintHistory`, `OsintHeld` and `OsintAuthorizations`; all four are excluded from AI Futures, work export and global search.
## Monitoring and chains (3.1)
```text
UI/js/components/flow-triggers.js            Schedule trigger inspector (linked schedules, delete warning), Diff Forget baseline
UI/js/components/flow-run.js                 step mode: Step, Continue, Run to
UI/js/components/monitor-feed*.js            projects.tabs "Changes", the What changed dialog, the Dashboard card
UI/js/components/notify-channels.js          the Channels box of Settings > Extensions
UI/js/components/history-chain*.js           Make chain from history (terminal header)
   |  bridgeCall("monitor.*"), ("notifyChannels.*"), ("historyChain.*"), ("flows.*")
Cores/Bridge/mcp_monitor_tools.py            monitor_changes
Cores/Bridge/mcp_history_chain_tools.py      terminal_history_list, chain_from_history
Cores/Services/flow_nodes.py                 schedule, diff, profile_ingest and the 41 format scan_parse
Cores/Services/flow_engine.py                from_node for scheduled runs, step mode
Cores/Services/flow_store.py                 ChainDiffBaselines (step 48), pruned on save and delete
Cores/Services/run_schedules.py, run_scheduler.py   entry_node, approval_state, expiry notice, notify on finish
Cores/Services/monitor_feed.py, notify_channels.py, history_chain.py
```
## Reports, close-out and evidence (3.1)
```text
UI/js/pages/findings_board*.js               the board (Reporting toolbar and project action), Move to, bulk
UI/js/pages/finding_duplicates*.js           Duplicates in the findings list, merge dialog
UI/js/pages/findings_status_file.js          Client status file (from the board)
UI/js/pages/projects_closeout.js             Close out engagement... (project menu)
UI/js/components/evidence-manifest.js        export dialog (report export menu, project action), settings.cards signing key
   |  bridgeCall("reports.*"), ("reportsIO.*"), ("projects.*"), ("manifest.*")
Cores/Bridge/mcp_closeout_tools.py           project_closeout_status
Cores/Bridge/mcp_manifest_tools.py           evidence_manifest_preview, evidence_manifest_list, evidence_manifest_verify
Cores/Services/report_workflow.py, report_board.py, report_dedupe.py, report_status_file.py, status_file/
Cores/Services/projects/closeout.py          ProjectCloseout, ProjectCloseoutItems (step 48)
Cores/Services/evidence_manifest.py          EvidenceManifests (step 48), keyring key, folder export
tools/verify_manifest.py                     standalone checker copied into every exported folder
```
## App additions (3.1)
- **Quick capture.** `Cores/global_hotkey.py` (Windows `RegisterHotKey`, X11 `XGrabKey`) runs its own thread and calls `quick_capture_api`, which opens the capture window; `quick_capture_service.py` writes notes, Quick Space and evidence. Card: `quick-capture-settings.js`.
- **Workspace health.** `health_service.py`, the Dashboard card `workspace_health` (`UI/js/components/health.js`) and MCP `workspace_health` (`mcp_health_tools.py`).
- **Notes Desktop.** `UI/js/pages/notes_desktop.js` and `notes_desktop_core.js` draw the Desktop view of the Notes page over the same notes and groups; rename, duplicate and export are in `notes_service.py`.
- **Mini Window tabs.** `UI/js/windows/mini-tabs-core.js` picks `full`, `active` or `icons` for the tab bar from its width.
- **CLI session modes and note size.** `ext_cli_launch.py` (`ext-cli-launch.js`) and `ai_note_detail.py` (`ai-note-detail.js`).
## dev/v4 additions (unreleased)
- **Background engine.** `UI/js/components/background.js` (`window.backgroundEngine`) owns the only continuous `requestAnimationFrame` loop of the main window; other code uses one shot frames only. `hold(reason)` and `release(reason)` pause and resume it (hidden window, lock screen, terminal over the page, Focus mode); Motion Reduce, the WebKitGTK caps and a slow frame watchdog fall back to a still frame. Settings: `appearance.background` through `theme.background` and `theme.set_background`; pins per workspace or project through `theme.background_scopes` and `theme.set_background_scope` (refused while locked), applied by `background-scope.js`. Box: `background-settings.js`.
- **UI preferences.** `ui_prefs.py` with `prefs.get` and `prefs.set` (`ui_prefs_api.py`) and `UI/js/components/ui-prefs.js` keep small UI choices in `settings.json` instead of `localStorage`, which WebKitGTK may reset. A fixed key list, one check per key, a secret filter on palette recents; `prefs.get` stays open while locked and withholds private keys.
- **Intel hub.** `knowledge_api.py` (`knowledge.*`) over `knowledge_service.py` and the packs in `Assets/knowledge/`; MCP `knowledge_search` in `mcp_knowledge_tools.py`. `tools/build_knowledge.py` rebuilds the packs offline.
- **Terminal.** `terminal_cast.py` (live cast into a profile, `terminal.cast_*`), `terminal_notify.py` (`terminal.done_notify_*`, `terminal.job_done_notify`), `terminal.session_tag`, and `ssh_connections.py` with `ssh_api.py` (`ssh.*`) and `UI/js/components/ssh-connections.js`.
- **Profiles.** `profiles/incoming.py` (`profiles.import_log`, the Incoming strip), `profiles.clear_live`, `targets.clear_live_target` and the Mini Window `targets.clear_live_target`. New importers in `profiles/importers/`: `bloodhound.py`, `kerberos.py`, `metasploit.py`, `cloud.py`, `mobsf.py`, `wireless.py`, `har.py`, `wide.py`; see [IMPORT-FORMATS.md](IMPORT-FORMATS.md).
- **Reporting.** `report_checker.py` (`reportsIO.check`), `report_navigator.py` and `report_trackers.py` (`reportsIO.data_formats`, `reportsIO.export_data`). UI: `UI/js/pages/reporting_checker.js`.
- **OSINT studio.** `osint/detect.py`, `osint/suggest.py`, `osint/complete.py` (missing info per node), `osint/images.py`, `osint/nodes.py`, `osint/studio.py` with new `osint.*` calls (`node_create`, `image_attach`, `thumbnail`, `detect`, `suggestions`, `suggestion_decide`, `summary`, `relations_for`, `linked_types`). UI: `osint-graph-studio.js` and `osint-graph-studio-core.js`.
- **Dashboard.** `dashboard_layouts.py` (shipped layouts with reset and restore, `dashboard.layout_*`), `dashboard_cards.py` and `dashboard.card_stats`.
- **Projects.** `projects/lessons.py`, `projects/engagement_calendar.py` and `projects/blueprints.py` (`projects.lessons_*`, `projects.calendar`, `projects.project_template*`).
## Scheduled runs
`Cores/Services/run_schedules.py` keeps `RunSchedules` and `RunScheduleLog`, the specs, the approval fingerprint and the plan. `run_scheduler.py` is the `loya-run-scheduler` thread: every 30 seconds it starts due schedules through `terminal_service.start_chain` or `flow_service` with the source `schedule`, at most 2 at a time, and imports rescan output through the scan import. The UI is `run-schedules.js` and `run-schedule-editor.js` on `chains.toolbar`, `chains.row_actions`, `projects.tabs` and `settings.cards`; the bridge is `schedules_api.py`, and MCP has `schedules_list` only.
## Team sync
```text
UI/js/components/sync-panel.js, sync-conflicts.js     projects.tabs "Team sync", settings.cards "Team sync", the conflicts list
   |  bridgeCall("sync.<method>")                     main window only, no MCP tool
Cores/Bridge/sync_api.py
Cores/Services/sync/
   crypto.py         Argon2id space key, HKDF purpose keys, AES-256-GCM, Ed25519 device keys
   bundle.py         bundle and roster format, caps, signature then AEAD then JSON
   folder.py         <folder>/loya-sync/<space uid>/ layout
   git_transport.py  the operator's git on Sync now only
   payload.py        project, profiles, notes, reports, scope, tags, time and element values in and out
   merge.py          three way merge per record, profile merge per section
   store.py          SyncSpaces, SyncPeers, SyncRecords, SyncConflicts
   service.py        create, join, sync now, conflicts, devices, rotate, leave
```
## Team chat
```text
UI/js/components/team-chat-core.js        LoyaTeamChat: state, polling, the panic key Ctrl+Shift+F12
UI/js/components/team-chat-drawer.js      the dock toggle after Terminal (hidden while off, unread badge) and the right side drawer
team-chat-rooms.js, team-chat-messages.js rooms list, messages (textContent only), search, replies
team-chat-share.js, team-chat-pairing.js  share and file dialogs, Pair a device
team-chat-settings.js                     settings.cards "Team chat" (Extensions), firewall help, panic
team-chat-project-tab.js                  projects.tabs "Team chat", the project room
   |  bridgeCall("teamchat.<method>")      main window only; teamchat.poll(cursor) for events
Cores/Bridge/teamchat_api.py               file dialogs stay in Python, the page never hands a path
Cores/Bridge/mcp_teamchat_tools.py         teamchat_summary only (counts and times)
Cores/Services/teamchat/
   service.py     the TeamChat facade: settings, enable, peers, rooms, messages, shares, files, events
   server.py      Runtime: the loya-teamchat thread and asyncio loop, listeners, dialers, timers
   tls.py         TLS 1.3 contexts and the check after every handshake
   identity.py    Ed25519 device key and end entity certificate, fingerprints
   handshake.py   signed HELLO inside TLS, session keys
   session.py     AES-256-GCM frames, counters, rekey, close and wipe
   frames.py      length prefix, header, frame types, JSON caps
   pairing.py     commitment, 8 digit code, proofs, PairingWindow
   discovery.py   paired beacon, pairing announce, AddressCandidates
   netif.py       adapter list per OS
   netpolicy.py   allowed ranges, bind check, Limiter
   store.py       TeamChat* tables in SQLCipher, StorageWorker
   rooms.py, messages.py, outbox.py, presence.py, shares.py, files.py, panic.py, audit.py, limits.py
```
- Ports: TCP chat port (default 47820), TCP chat port + 1 for pairing (only while pairing), UDP chat port for discovery (only when on). One bound address, never all interfaces.
- `LOYA_NG.py` starts it while the app starts (`_start_team_chat`) when it is on and the app is unlocked; `security_service` stops it on lock and starts it again after unlock; exit closes the sessions. Details in [SUBSYSTEMS.md](SUBSYSTEMS.md#team-chat), security in [SECURITY-AUDIT.md](SECURITY-AUDIT.md#team-chat).
## Diagnostics
`Cores/diagnostics.py` writes the start record, keeps the session marker and heartbeat, reads kernel OOM lines with a 2 second limit and builds the report for `RunLOYA.py --diagnostics` and the Settings > Update card (`diagnostics-card.js`, bridge `diagnostics_api.py`). `Cores/gtk_messages.py` chains a GLib log writer that copies critical and warning messages of Gtk, Gdk, GLib, GLib-GObject and WebKit to `Logs/gtk_messages.log`, scrubbed and rate limited.
