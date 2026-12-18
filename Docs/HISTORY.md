# How LOYA NG was developed
This page is for anyone picking the project up later: where the code came from, how it was built and tested, which decisions shaped it, and what is still open. For how the code works today, read [ARCHITECTURE.md](ARCHITECTURE.md).
## Timeline
| Version | What changed | Why |
|---|---|---|
| LOYA Note 5.1.1 | PyQt6 desktop app. Sortable tables, Linux fixes, `{PLACEHOLDER}` detection that ignores shell `{}` and JSON braces, themed update screen, launcher log rotation, deps fingerprint cache, `--skip-update`, already running detection | Quality and compatibility release |
| LOYA Note 5.1.2 | Already running check no longer kills the open app on Windows, stale pid files cleaned, `datetime.utcnow()` removed, `cryptography` 42.0.5 to 48.0.1 | Bug fix patch |
| LOYA Note 6.0.0 | PyQt6 UI replaced by a local HTML, CSS and JS UI in a native pywebview window (WebView2 on Windows, WebKitGTK on Linux), plus a customizable Dashboard. Qt only HTML, PDF and structured Markdown note import and export were retired. Linux and WebKitGTK confirmed on Kali rolling (XFCE on X11) | One UI stack for both platforms, easier to style and test |
| LOYA NG 1.0.0 (2026-11-24) | Version numbering reset. Superset of 6.0.0 plus encryption at rest (SQLCipher and Argon2id), tags and a backlinks graph, the Terminal extension, the AI extension with an MCP server and AI Roles, Reporting, Chain Diagrams and CVE Intel | First public release under the NG name. Moving from 5.x or 6.0.0 is a one time fresh install, because the updater only accepts a strictly greater version |
| LOYA NG 1.0.1 (2026-11-26) | Fixes and features listed below | First update on top of the public release |
| LOYA NG 1.0.2 (2026-11-26) | Full terminal tabs work when the app runs without a console, and the AI panel lists every provider with the connected ones first, and version files are written with LF line endings | Bugs found right after 1.0.1 shipped |
| LOYA NG 1.0.4 (2026-11-26) | "Export my work" exports only shareable content from an allowlist, with optional password protection, and Import previews then merges or replaces. Full backups are always encrypted and restore asks for the password. Connection tokens never go into a backup or export | Export All copied the whole Data/ folder, including API keys, connection tokens and the audit log |
| LOYA NG 1.0.3 (2026-11-26) | The launcher rebuilds the virtual environment when the system Python changes or its Python no longer starts, ties the dependency cache to the Python version, and reports an app that dies right after starting with its real error | A Kali upgrade from Python 3.13 to 3.14 left the venv unable to import pywebview while the launcher still said "running" |
| LOYA NG 2.0.0 | Terminal jobs survive a closed window or a crash through a detached job runner, scan import into Targets, a Loot store with hash identification, `[[` note links and notes tied to targets, CVSS 4.0, ATT&CK and EPSS on findings, report version compare, UI zoom, AI Futures dataset export, the Archive, no console windows on Windows and a full security audit (SA-85 to SA-313) | The v2.0.0 plan: 51 sessions in waves of parallel agents on git worktrees, merged and tested on `dev/v2.0.0` |
| LOYA NG 2.0.1 | Quick Run merged into Commands, page bars, one rule for elements with Ignore and Element, a new command form, the heading fold fix, Focus mode, manual order of categories and notes, Delete Group with a typed confirmation, saves that cannot overwrite each other, secrets shown as dots, short terminal names and side choice, a terminal in the Mini Window, CVE News cards, AI index notes, category and element tools, CMD end marker, test isolation, new logo | The owner's list after using 2.0.0, and the findings of the reviews of that work |
| LOYA NG 3.0.0 | Entry files renamed (`RunLOYA.py`, `LOYA_NG.py`), targets become profiles with Profiles, Elements and Data tabs, the value picker, 26 import formats, the Tools page, Projects, scope guard, tags across items, host graph, credential reuse matrix, scheduled runs, diagnostics, team sync, LAN team chat, one Protection choice, big workspaces, signed updates, an audit hash chain and atomic restore | The owner named the update 3.0.0. Built on `dev/v2.0.2` in parallel packages (Profiles, Tools, Projects, then wave A and wave B of the 3.0.0 review), with a Linux pass by the owner after each wave |
| LOYA NG 3.0.1 (2026-12-08) | Same code as 3.0.0, only the version number changed | The 3.0.0 release and tag were removed during a cleanup of the git history, and GitHub never lets the tag of an immutable release be used again |
| LOYA NG 3.1.0 | Monitoring chains (Schedule trigger, Compare / Diff, Add to profile, step mode, monitoring demos, history to chain), the What changed feed and opt-in alert channels, the OSINT profile (one OSINT tab per target with a combined graph and a table, OSINT tool parsers and Tools integrations, privacy controls), per target Loot and Reuse views, the Notes Desktop view, the findings board with duplicate merge and a client status file, the engagement close-out wizard, signed evidence manifests, per project pivot profiles, workspace health, a global quick capture hot key, AI CLI session modes and note sizes, `RunLOYA.py --install-cli` | Features the owner asked for after 3.0.1, built and reviewed by parallel agents, checked on Windows and on Kali |
| LOYA NG 4.0.0 | OSINT studio 2, Physical Map, the Library (offline knowledge packs), dashboard layouts, terminal listeners and tmux sessions, report checker and compliance mapping, project calendar and purple team mode, signed data plugins, panic lock | Tagged on 2026-12-18 but never published: the README and the Physical Map load fix landed after the tag, and the tag protection rule keeps release tags from moving |
| LOYA NG 4.0.1 (2026-12-18) | Everything in 4.0.0 plus the fixes in the 4.0.1 section below | First published 4.0 release |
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
## 4.0.1
Released 2026-12-18 as the first published 4.0 build. Built on `dev/v4.0.1` from the `v4.0.0` tag line (`c0ca736`).
- **Library**: the Codex page is now called Library. Its Home tab draws on the first open (it stayed empty until Home was clicked again) and the tab bar is centred.
- **Date fields**: LOYA draws its own calendar for every date field. On Kali the GTK calendar left a box of page background around itself.
- **OSINT**: the yellow "record who authorized" banner is gone, the Not authorized button in the header does the same. The red expired and ended banners stay.
- **Physical Map**: free floor shapes (Floor shape tool, O), a door opening direction (Flip side, Flip hinge, F and Shift+F, sliding or none), the floor list scrolls without a scrollbar, and the scanning wave is gone. The demo map has an L shaped roof floor.
- **3D walk**: hold Shift to move faster and hold the right mouse button to look around. Sudden view jumps are fixed: Shift no longer grabs the mouse, pointer lock spikes are dropped, and stuck keys and drags are cleared. WebKitGTK reports no buttons under pointer lock, so the look ends only on the button release.
- **Projects**: the tab bar is a pill bar with a More menu for the tabs that do not fit, no scrollbar and no underline. The scope reminder shows once as a notification when a project opens instead of a fixed banner.
## 4.0.0
Tagged 2026-12-18, never published (see 4.0.1). Built on `dev/v4` from the 3.1.0 release (`d06f63e`). The upgrade from 3.0.1 or 3.1.0 needs no manual step: the 4.0 data clean up runs once after a rollback copy (see V-05 below).
- **B-01** Team chat message state updates live: Queued, Sent, Delivered, Read (when every recipient read it, needs read receipts) and Not delivered.
- **B-02** Pair a device with Team chat off says "Turn Team chat on first." with a button to the settings.
- **B-03** "You added X to #room" shows only in the room, not in the direct chat with X.
- **B-04** AI Roles: a level more open than Read for the same row is not saved; the lower level is kept and the page says to raise Read first.
- **B-05** Settings > Tags: the column headers line up with the values.
- **B-06** Dropdowns inside dialogs open above the dialog.
- **B-07** Set live on the live profile keeps it live (bridge and MCP `targets_set_live` too); clearing the live target is its own action (`targets.clear_live_target`, `profiles.clear_live`).
- **B-08** Scan import Undo also removes the Network and Domains values it added. Older imports still undo only ports.
- **B-09** Test windows accept "Mon to Fri 09:00 to 18:00" and similar, and name each problem once.
- **B-10** The Dashboard Live Target card no longer shows the old profile after a change.
- **B-11** Project Activity shows a command run once, as the terminal job, with the source "Saved command" or "Note command".
- **B-12** Projects list: the whole row opens the project, chips are their own buttons and rows do not move.
- **B-13** Run History counts runs whose nodes end in `done` as ok.
- **B-14** CVE Insert into note opens the selected note and inserts there (the card closes first).
- **B-15** CVE callout badge reads "Critical · CVSS 9.8", and an index summary fills the Description.
- **B-16** Note graph: labels do not overlap, crowded labels show on hover, tooltips, and large graphs scroll.
- **B-17** Mini terminal Clear keeps the prompt line and shows no marker text.
- **B-18** The terminal status bar no longer clips underscores.
- **B-19** `-p` with digits, lists or ranges is a port; for password tools (mysql, sshpass, hydra, nxc, evil-winrm, mongo, 7z, docker login and others) the `-p` value is always hidden. The redaction is linear on hostile input.
- **B-20** `Cores/Update/OldVersions` is created only when a snapshot needs it, so a read only install starts clean; the health check reports it as info.
- **B-21** Deleting a Schedule trigger waits for the schedule list and asks when it cannot load.
- **B-22** Small windows get a smaller chain minimap, and Fit keeps clear of it.
- **B-23** Not reproducible (the notes sticky header matched in more than 2,000 scroll positions); a guard test was added.
- **B-24** Main terminal Clear output keeps the prompt line, also in narrow panes.
- **B-25** zsh background jobs (`sleep 1 &`) no longer show the marker command between polls.
- **B-26** With Use ConPTY and PowerShell the mini line view no longer shows the marker echo and a `>>` line.
- **AI-01** Auto approve AI actions: one switch in Settings > AI > Roles (`extensions.ai_auto_approve`, bridge `ai.auto_approve`, `ai.set_auto_approve`), off by default, with "Also approve deletes" (`extensions.ai_auto_approve_deletes`). Every auto approved call and every change of the switches is audited; the switches never travel in Export my work.
- **AI-02** The same switch lets the in-app Claude agent write and edit files in its workspace folder; its Bash and web tools still ask.
- **Q-01** `test_ai_roles.AuthorizeTest` waits for the request event instead of a fixed time.
- **Q-02** The `osint_review.js` speed check is measured against a reference workload on the same machine.
- **Q-03** `test_db_driver` closes and checkpoints before cleanup, so no `-shm` file is left on Windows.
- **Q-04** `test_terminal_settle_posix` waits on output, not on time (Kali run still open).
- **Q-05** CI: venv cache; the three Windows Pythons run only on `main`, `v*` tags, pull requests into `main` and manual runs; other branches run 3.14 only; node tests once on Windows.
- **Q-06** Importer fuzz test with the standard library (`LOYA_FUZZ_SEED`, `LOYA_FUZZ_ROUNDS`, `LOYA_FUZZ_ONLY`, `LOYA_FUZZ_STRICT`); it found four importer crashes on malformed input (comma only lines, deep JSON), all fixed.
- **Q-07** Test plan row EM-06 describes the 3.1.0 behaviour: a moved folder gives an error, no silent key rotation.
- **G-01** `CONTRIBUTING.md`: how to report, how to run the tests, code style, no AI co-author lines.
- **G-02** Issue templates (bug, feature, question) and a pull request template in `.github/`.
- **G-04** `Docs/GETTING-STARTED.md`, LOYA NG in 10 minutes.
- **DB-01** Five dashboard layouts ship with LOYA: Overview, Pentest Day, Monitoring, OSINT and Reporting.
- **DB-02** Reset a layout to its default, and restore what you had.
- **DB-03** 11 new cards: Schedules, Expiring Soon, OSINT Summary, Findings Board, Recent Evidence, Team Chat, CVE Watch, Capture Inbox, Project Time, Pivot Status and Loot.
- **DB-04** Cards open into a detail view.
- **DB-05** 16 card sizes.
- **DB-06** A look and effects per card, aware of Motion and WebKitGTK.
- **TM-01** Done notifications for jobs that ran at least the threshold (30 s by default) while their tab was hidden.
- **TM-02** Local, Lab and Client session tags with a tinted frame.
- **TM-03** Saved SSH connections: secrets in the OS keyring only, scope check before connect, project pivot, a batch mode test, Connect over SSH from profiles. Operator only, no MCP tool.
- **T-01** Live cast of finished jobs of 12 tools into the profile (Review by default, Apply or Off per tool) with Undo.
- **T-02** Result files named on the command line are read safely: regular files only, never a link, at most 8 MiB, written after the job started.
- **T-03** Incoming strip on a profile with Undo (`profiles.import_log`).
- **T-04** Cast control on Tools cards, and a switch to apply sure OSINT suggestions.
- **N-01** OSINT graph: right click on the graph and on nodes.
- **N-02** Rich node cards.
- **N-03** Drag and drop of files and text into OSINT.
- **N-04** Quick text nodes (`OsintNodes`, references `txt:`).
- **N-05** Smart type detection with sure, likely and maybe; secrets go to Loot.
- **N-06** Suggestions inbox for retype, link and merge (`OsintSuggestions`).
- **N-07** Missing info per node, with a completeness summary.
- **N-08** Graph editing polish: multi select, align and undo.
- **N-09** Ctrl select two nodes to link them.
- **N-10** New linked node from a node.
- **K-01** Intel hub: the CVE Intel dock page becomes Intel with ten tabs and palette entries.
- **K-02** 17 offline knowledge packs built by `tools/build_knowledge.py`, the `knowledge.*` bridge and MCP `knowledge_search` (AI Roles Knowledge > Read).
- **K-03** Resources tab with favourites and your own links.
- **K-04** OS paths tab, and Locations to check on host records with a known OS.
- **K-05** Cheat sheets tab.
- **K-06** Ports tab; the port notes are merged into the known ports list.
- **K-07** Tools index tab.
- **K-08** Command builder for 13 tools in Codex Utilities and on Tools cards: Bash or PowerShell quoting, live target fill, it never runs a command and builds no reverse shells.
- **K-09** Utilities tab.
- **K-10** AI security pack.
- **K-11** Filters and cloud packs.
- **K-12** Playbooks, which can become project checklists.
- **K-13** Glossary, with tooltips in the note reader.
- **U-01** Background engine with the styles Calm, Aurora, Constellation, Grid horizon, Matrix rain, Noise gradient and None, in one animation loop with hold and release.
- **U-02** Background box in Settings > Appearance with intensity.
- **U-03** A tint per page.
- **U-04** Background pins per workspace or project (refused while locked).
- **U-05** Three depth levels for glass and cards.
- **U-06** Micro interactions kit.
- **U-07** Page transitions.
- **U-08** Dashboard Welcome hero (Overview layout v2).
- **U-09** Drawings for 12 empty lists.
- **U-10** Command palette polish.
- **U-11** Onboarding tour with a spotlight.
- **U-12** Focus mode visuals.
- **U-13** One status and severity language with shapes and icons; the light theme medium severity is `#c96a04` for contrast.
- **U-14** Dock polish with a sliding indicator, tips and a running jobs badge, no new buttons.
- **U-15** Notifications and toasts polish.
- **U-16** One chart style with a sparkline helper and tooltips.
- **U-17** Motion set to Reduce draws a still background.
- **U-18** WebKitGTK limits and a watchdog that steps the background down when frames are slow.
- **U-19** Lock screen and start screen visuals (a still frame, no loop while locked).
- **U-20** Six one click looks: Midnight Ops, Daylight Report, Royal Focus, Kali Calm, Aurora Night and Grid Runner.
- **A-02** BloodHound zip and JSON import into the Active Directory sections.
- **A-03** AD links in attack paths.
- **A-05** Kerberos ticket metadata into Loot with an expiry reminder, never the ticket itself.
- **A-06** Metasploit `db_export` import.
- **W-01** Prowler and ScoutSuite imports.
- **W-02** MobSF import.
- **W-03** airodump-ng and Kismet imports.
- **W-04** HAR import with masked request evidence (the request viewer is not built).
- **W-05** API endpoints per application (a link from an endpoint to its findings is not built).
- **R-02** Report checker before export, no AI.
- **R-05** ATT&CK Navigator layer export.
- **R-06** Tracker files for DefectDojo, Jira and GitHub Issues (files only, nothing is sent).
- **R-01** Automatic retest: Run retest in the Retest results section proposes the command or chain behind each finding, runs only what the operator confirms through the terminal (scope gate) or the chain run dialog (approvals), compares with the Diff logic, proposes Fixed or Still open with the new output as retest evidence, and the operator confirms each status. Tool imports without a stored command are listed as manual.
- **R-03** Compliance mapping report section: PCI DSS 4.0, ISO/IEC 27001:2022 Annex A, NIST CSF 2.0 and OWASP ASVS 4.0.3 controls per finding, driven by its CWE or an explicit OWASP Top 10 id or title keyword, in every export format. Offline tables in `Assets/compliance/`.
- **TM-04** Smart terminal output: IPs, domains, CVE ids, URLs, hashes and error words are marked; a click adds an IP or domain to the bound profile after the scope check, opens a CVE in Codex or copies the output of the last job.
- **TM-05** Broadcast input: type once into the selected panes of a split layout, with a red banner; never elevated sessions or full terminal tabs, off by default and not remembered.
- **TM-08** Terminal Appearance in Settings > Extensions: local monospace fonts, size, line height, cursor, and colors that follow the app theme or one of four built in schemes.
- **X-01** Event triggers: a Chain Diagram node that starts an approved event run on a new or closed port, a new subdomain, a new held OSINT item, a finding status change or a certificate change; scope checked, rate limited, off by default.
- **W-06** Screenshot compare: a new gowitness, aquatone or EyeWitness screenshot of a URL is compared with the last one (Pillow fingerprint, no image leaves the evidence store); a change over the threshold shows as Screenshot changed in the What changed feed with a side by side Compare view. settings.json `screenshot_compare` (`enabled`, `threshold` 0.01 to 0.9).
- **X-03** Next steps: a Next steps chip on a profile's Open ports suggests commands from your library and built in ones per service with a reason and the scope status; Ask AI sends a masked summary after a preview and consent; nothing runs by itself.
- **X-05** AI report review: an optional AI pass from the report checker with masked input, a one use digest consent, a validated reply and no automatic edits (Apply waits for a findings edit path).
- **Secret masking**: bare AWS access key ids, GitHub tokens, Slack tokens and Google API keys are now masked in prose (exports, AI prompts, terminal history).
- **X-02** Chain packs: export chains with their sub-chains, called user tools and own element definitions as one signed `.loyapack` (Ed25519, the evidence signing key); import checks the signature and every hash, asks about unknown keys, adds tools and elements only when ticked, renames collisions, never runs anything and marks every chain needs review.
- **P-01** Lessons learned per project (internal only, never in reports or exports) from the project menu or the last close-out step, and a Lessons view across projects.
- **P-02** Engagement calendar on the Projects page: month and agenda of project dates, report milestones, test windows, scheduled runs and OSINT dates.
- **P-03** Seen before: a chip on port rows shows past findings, notes and commands of other projects that match the product, version or service (titles only, masked, current workspace by default, can be turned off).
- **P-06** Project templates: save the structure of a project (checklist with relative due dates, chain links, report template, scope enforcement and window hours) and start a new project from it; client data is never copied.
- **TM-09** Session replay: a stopped recording opens in Evidence with a player (speeds, idle skip, scrubber, job markers, search, copy) and exports as an asciinema v2 `.cast` file; both use the redacted recording.
- **S-02** Panic lock: Ctrl+Shift+Q or the title bar lock button blurs the window, clears the clipboard, closes previews and locks through the normal app lock.
- **TM-06** Listener sessions (netcat, socat, ncat, pwncat) with connection notifications, scope checks, timeline and audit logging, and a reverse shell upgrade helper.
- **TM-07** Optional tmux persistent sessions on Linux and WSL that survive an app restart, with reattach and kill.
- **P-04** Task assignment over team chat with a My tasks view. **P-05** Purple team mode: technique runs, blue team results, coverage summary and SOC export. MCP tools `my_tasks_list`, `purple_runs_list`, `purple_run_record`.
- **X-04** The in-app AI chat searches the knowledge packs and approved AI Futures records locally (BM25) and shows the sources; approved records never go to cloud providers. **X-06** MCP prompts and live target resources, gated by AI Roles and audited.
- **R-04** Word templates with placeholders, repeating findings rows and block placeholders. **R-07** Arabic reports, right to left PDF, Word and HTML, bundled Noto Naskh Arabic (OFL).
- **V-01** Signed data plugins (finding packs, checklists, report themes, chain packs) with trusted keys, declared permissions, per plugin tests, Settings > Plugins, audit events, `tools/plugin_sign.py` and a read only `plugins_list` MCP tool. Code plugins are not available yet.
- **V-05** Data model step 1 moves pre 3.0 data into the 3.x shape after a rollback copy, resumable, on hold after 3 failures; read only data check in Settings > Backup and `RunLOYA.py --diagnostics`.
- **S-08** Kali UI freeze fixed: the crash diagnostics registered a stack dump on SIGUSR1, the signal WebKitGTK's JavaScriptCore uses to pause threads for garbage collection; the dump moved to SIGUSR2. A bridge scheduler merges duplicate reads and caps and slows polling on Linux. A 25 minute stress run had no freeze, p95 latency 1161 to 728 ms, main thread stalls over 1 s 5 to 0.
- **S-07** Kali `.deb` (`tools/build_deb.py`) and a per user Windows installer with a Start menu shortcut and uninstall entry.
- **A-07** AD checklist links to tools and chains, and import auto ticks with proof.
- **Q-12** Performance budgets tool (`tools/perf_budget.py`) with a first baseline on Windows and Kali; faster notes sidebar target matching, OSINT overview and calls, dashboard target reads, loot target names and the startup scrub of stored terminal jobs on big workspaces.
- **S-03** Reproducible release zip (`tools/reproducible_zip.py`) with a build twice check.
- **Codex**: Intel is now Codex: a Home view with tiles and one search across all 17 packs, category rails with counts, a folder tree and risk bar for OS paths, port tiles by service family, a phase timeline for playbooks, an A to Z rail for the glossary and a detail drawer with keyboard navigation. Mouse back and forward side buttons move through the visited pages. The per page tint is off by default.
- **N-11 to N-15** OSINT studio 2: one row header with a More menu, connection layers with 2D focus and 3D planes in SVG, themed background, explained links with AI accept, node type palette, HTML and PDF export of the graph, demo profile, relation located at.
- **N-17** OSINT graph: target centred ring layout with type sectors, Auto organize (Shift+O) with one undo step, crowd control (leaf folding, link bundles, focus mode, zoom detail, density guard), node tiers with framed rings and photos, link pills that avoid each other, one click summary and double or Shift click card.
- **N-16, N-18** OSINT Library sidebar with folders, sub folders and named layers (replaces the layer deck), top search inside the open layer, From your data tab with reference nodes, Network layer with devices, ports and subnet rings and the Show scan data switch, Physical Map From your data with scan data on device cards.
- **M-01 to M-05** Physical Map: maps, floors and items with cards that merge OSINT people, target hosts and findings and list missing fields; Plan editor, Model view and a first person WebGL walk; photos as encrypted evidence; HTML, PDF and JSON export with masking; strict JSON import; five MCP tools under AI Roles > Physical maps (Read Deny by default); fictional demo map.
- **UI**: Change look button next to the panic lock; no dock underline or hover lift; no cursor light on cards; the Projects view switch keeps its place; Tools and Projects panels match the other pages.
## 3.1.0
Built on `dev/v3.1`. The owner names the version at release.
- **OSINT profile.** A Form | OSINT switch on every profile and an OSINT area in Workspace data: Cards, Table, Graph and Timeline, detail and review drawers, Quick Add, a masking switch and a legal notice. It needs an authorization per profile (OSINT data is stored with the target data and is encrypted when encryption at rest is on); personal looking results are held for review, credentials go to Loot and raw tool output is kept as sealed evidence. History, links, held items, an erase with the typed profile name and a retention reminder at project end plus 90 days. See [OSINT.md](OSINT.md).
- **OSINT parsers.** sherlock, maigret, SpiderFoot, recon-ng, exiftool, metagoofil, whois, dnsrecon, asnmap, h8mail, and the terminal output of theHarvester and holehe, plus gowitness, aquatone and EyeWitness screenshots as sealed evidence: 41 import formats. New profile sections `asns` and `breaches` (34 sections, 472 fields).
- **OSINT privacy.** Email and username scope rules, scope checks of identity tools, masked personal data in reports by default (a per report choice for full values), masked or pseudonymized data for the AI, and no personal sections in team sync or team chat unless the space or room opts in with `SHARE PERSONAL DATA`.
- **OSINT tools.** 18 new Tools integrations, touch levels with a confirm before tools that contact third parties, and API keys in the OS keyring passed per run in a private config file.
- **Chains.** A Schedule trigger node (many per diagram), a Compare / Diff node with redacted baselines (`ChainDiffBaselines`), Add to profile, Parse scan for all 41 formats with entity summaries, step mode (Step, Continue, Run to), four monitoring demos and Make chain from history (MCP `terminal_history_list`, `chain_from_history`).
- **Monitoring.** A What changed feed per project, in a dialog and on the Dashboard (MCP `monitor_changes`), certificate and domain expiry alerts at 30, 7 and 1 days, an approval expiry reminder 3 days ahead, and opt in alert channels (ntfy, Gotify, Matrix) that send counts only by default. See [MONITORING.md](MONITORING.md).
- **Notes Desktop.** The Notes page opens as a desktop of folders and notes: path bar, Back and Forward (mouse side buttons, Alt+Left and Alt+Right), icons or details, hover cards, inline rename, multi select with a rubber band, drag, Copy, Cut and Paste, and Export to Markdown or zip. Classic stays one switch away.
- **Reports.** A findings board (New, Confirmed, Reported, Retest, Fixed) with drag, Move to and bulk moves, merge of duplicate findings, an encrypted client status HTML file, an External footprint section, Add to finding from OSINT, and a signed evidence manifest (Ed25519, `tools/verify_manifest.py`, MCP preview, list and verify).
- **Projects.** An engagement close-out wizard (cleanup checklist from Loot, terminal history and notes, paused schedules, final report, evidence manifest, OSINT retention, archive and a Markdown record; MCP `project_closeout_status`) and a per project pivot profile (SOCKS5, SOCKS4, HTTP proxy or proxychains for the terminal, chains, HTTP nodes and tools, fail closed, with a badge).
- **App.** Workspace health on the Dashboard (MCP `workspace_health`), a global quick capture hot key (off by default, Ctrl+Alt+K) for a note, the clipboard or a screenshot into the current project, Mini Window tabs that turn into icons when narrow, and mouse side buttons that never navigate the app away.
- **AI.** One choice per Codex or Claude Code session (Allow all inside the sandbox, or Ask each), a note size picker (Summary, Medium, Detailed, Index and areas) and the bundled skills updated for OSINT, Diff, schedules, history to chain, close-out, What changed, workspace health and the evidence manifest.
- **Launcher.** `RunLOYA.py --install-cli` (`-ic`) adds `loya` and `LOYA` commands on Linux and macOS, `--uninstall-cli` removes them.
- **Schema.** Step 48 adds `OsintLinks`, `OsintHistory`, `OsintHeld`, `OsintAuthorizations`, `ProjectCloseout`, `ProjectCloseoutItems`, `EvidenceManifests` and `ChainDiffBaselines`.
## 3.0.0
Built on `dev/v2.0.2` from `94cd4a2` (2.0.1), in parallel packages with fixed file ownership: Profiles, Tools and Projects first, then wave A (fixes and the parts of the app that did not know the new concepts) and wave B (new features) from the owner approved 3.0.0 review. A Linux pass followed each wave on a Kali VM with a copy of the owner's data.
- **Entry files.** `RunNote.py` is now `RunLOYA.py` and `LOYA_Note.py` is now `LOYA_NG.py`. The updater of 2.0.0 and 2.0.1 requires the old names, so those installs update to 3.0.0 by hand once (git pull, or unpack the zip and delete the two old files). Old `RunNote_` launcher logs are still pruned.
- **Profiles, Elements and Data.** The Targets page has three tabs. A target is a profile with 32 sections and 453 catalog fields, typed checks, the source of every value, records that link to each other and a ports table with stale marks. The old target profiles are called Workspaces in the UI. The first load in 3.0.0 upgrades each workspace after a copy of the old `Targets.json` and `target_values.json` goes into `TargetsV1Backup` (schema step 32); every command fills as before. Restore targets from before 3.0.0 shows a preview and restores one profile or all. Editor drafts are kept encrypted (`ProfileDrafts`, step 37), and each import has a detail card and Undo.
- **Elements and the value picker.** 38 built-in elements read profile fields or Loot. When an element has several values a card asks before a command, chain, diagram, Mini Window or AI run. Each runs once per value, the last used value is preselected, a value with shell characters must be confirmed, and Copy with values copies the filled text. Every run records its profile and values (step 33).
- **Importers and parsers.** nmap XML (OS, MAC, every host name, CPE, `ssl-cert`, `smb-os-discovery`, and now `vulners` and `ssl-enum-ciphers`), masscan, nuclei, ffuf, httpx, subfinder, amass, assetfinder, dnsx, naabu, theHarvester, crt.sh, holehe, CSV records with a column mapping, and the new scanner parsers in `Cores/Services/parsers/`: Nessus, OpenVAS or Greenbone, Burp Suite, OWASP ZAP, nikto, testssl.sh, sslscan, gobuster and feroxbuster. XML goes through defusedxml with DTDs refused; request and response bodies, credentials and attack strings are never imported. See [IMPORT-FORMATS.md](IMPORT-FORMATS.md).
- **Tools.** A page for 40 built-in Kali tools and the user's own, with detection, hot keys, `@alias` in the terminal and in Action Chain steps, a Tools tab in the Mini Window, a WSL distro per tool, root GUI launch after a confirm, and the integration contract (`Cores/Services/tools/integrations/CONTRACT.md`, first module `nmap.py`) that turns tool output into a profile import.
- **Projects.** One page per client engagement: links to profiles, reports, notes, chains, sessions and evidence, an overview, tasks and a timeline (step 34). Terminal tabs bind to a project. Wave B added checklist templates with phases, a timer and time entries, an activity log, per project element values, Move to workspace, a finalize card for done projects, and extension points (`UI/js/components/extension-points.js`) through which other packages add tabs to the project page. An archived project is read only.
- **Dashboard and notifications.** Active Projects and Tools cards, project date and task reminders, a notification when a long job ends (`AlertMarks`, step 35), profiles and projects in Recently run. Toasts moved to the top with an X, 2.5 s (errors 5 s) and a hard limit of 12 s while hovered, because a hovered toast could stay forever. Unread notifications get a full frame instead of a side line.
- **Settings.** Team chat got its own tab after Security. The Recycle Bin has Select all, a header checkbox and selected counts, and Import & Export shows its boxes as three cards, then two.
- **Search.** Global search covers notes, commands, profiles, profile records, projects, reports, findings, chains, tools and Loot names (never secrets) from a cached index. MCP `app_search` follows the read permissions and `app_context` knows the open project, profile and bound tab.
- **Security work.** The audit log is a hash chain (`AuditEventChain`, step 36) with Verify audit log in Settings. Backup restore is atomic with a journal and keeps the live security settings, and Verify a Backup checks a `.loyabak` without writing. Update packages need an Ed25519 signature (`tools/sign_release.py`). One **Protection** choice (Off, password lock, password + encryption) with one password replaces the app lock and encryption switches, through `security.set_protection`: both switches used the same password, so with encryption on the password was asked at every start while app lock looked off. A level change that fails rolls back, and a password set with app lock off now counts as password lock. The PIN is called a password everywhere, so people pick a passphrase instead of 6 digits: with encryption on a new password needs 10 characters, the dialogs show a strength hint and warn when it is in the rockyou list (a built-in Bloom filter of the top 1 million, plus the full list on Kali), and a shorter password set before still unlocks with a one-time reminder to change it. Commands with secrets stay out of shell history and process arguments, every workspace secret is scrubbed from MCP output, and the AI run card masks secrets.
- **Reporting.** Evidence gets a SHA-256 hash and a verify check, evidence and findings link both ways, a finding can start from evidence, and Start retest copies the open findings into a Retest Report with original and retest status. Reports can be created for a project with Fill from profile and `{{project.*}}` and `{{profile.*}}` placeholders, plus `{{project.testing_window}}` and `{{project.hours}}`.
- **Tags.** One tag store (`Tags`, `TagLinks`) for notes, commands, findings, profiles, projects, reports, chains and Loot, with filters, chips, a Tagged view, `#tag` in the palette and rename, merge and delete across every kind. Colours moved from `tag_colors.json` into the store.
- **Host graph.** A local SVG graph of hosts, services, credentials, findings, segments and domains with shortest attack paths, in the Data tab and on the project page. No online library. Labels are placed around their node without overlapping; lower priority labels show on hover or select.
- **Credential reuse matrix.** `LootChecks` records where a credential was tried and what happened. The Reuse view of the Data tab shows credentials against hosts and services, and Add to report writes a table without any secret.
- **Scope guard.** Rules and test windows per project, plus the scope section of the linked profiles. Every run path (picker, terminal, typed lines in bound tabs, chains, batches, diagrams, Tools, the Mini Window, MCP and schedules) is checked before it starts. Warn asks for an override that is logged; block refuses. The AI can never override.
- **Scheduled runs.** Action Chains, diagrams and rescans on a schedule with an approval tied to a fingerprint of the steps. Off until switched on, runs only while LOYA is open and unlocked, never overrides scope.
- **Diagnostics.** A start record, a session marker with a heartbeat, GTK message capture, web process exits, signal logging and kernel OOM hints explain the silent Linux exits; `RunLOYA.py --diagnostics` prints the report and a Settings card shows it.
- **Team sync.** One project shared through encrypted bundles in a folder or a git working copy the operator owns: Argon2id, AES-256-GCM, Ed25519 per device, sequence numbers against replay, three way conflicts. No server.
- **Team chat.** Chat, shares and files between paired installs on the same local network, off by default (Settings > Team chat). TLS 1.3 only with pinned mutual Ed25519 certificates, an end to end AES-256-GCM layer inside it, pairing by an 8 digit code with a commitment, beacons without identity, binds to one private or link local address, encrypted history, Preview import for shares, Loot and secret values only when every member allows, panic on Ctrl+Shift+F12. One read only MCP tool with counts and times. LOYA never changes the firewall. Needs encryption at rest. Late in 3.0.0 it got its own Settings tab, a dock button that is always there with an offline view, **Open encryption settings**, a Turn on that really starts chat (two lines had joined into one failing call) with a progress line, a two column settings layout, Find or create a room, a New menu, Direct with Pair a device, Invite from a direct chat (owner signed), every paired device offered as a member, and the chat button between AI and Terminal in the drawer and the tab look.
- **Hermes Agent (preview).** A Connections card for Nous Research's Hermes Agent next to Claude Code and Codex, built from its documentation. It was never tried with a real Hermes install, so the README and the release notes call it a preview.
- **Big workspaces.** Above 200 profiles or 2 MB a workspace is stored as one document per profile behind a manifest, after a parity check and a backup in `ProfileStoreBackups`. Readers still see one list. `tools/bench_profiles.py` measures both shapes.
- **Schema.** Steps 35 to 37 are wave A. The wave B tables come after them in this order: scope, tags, LootChecks, the three Projects steps, ProfileStoreBackups, the schedule tables and the sync tables, then the team chat tables (47). See `Cores/common_db.py` for the final numbers.
- **Profiles in and out, pickers and AI.** Profile export and import (a versioned `loya-profiles` JSON file, or CSV), list and CSV import, and scan import into one profile. A CSV export leaves secrets out unless asked, Replace keeps the secrets the file left out, and the Recycle Bin restores a profile under a new name when the old one is taken. Run against targets asks per profile, 112 known ports are offered to pick from, and the report asset picker offers the values of a profile. MCP got profile, project, scope, tag, graph, Loot reuse and schedule tools, the AI Roles entity Projects (delete is Deny by default) and `values=` for AI runs. Hermes models also work in the in-app chat through Ollama or LM Studio.
- **Not in 3.0.0.** Credential tool parsers (secretsdump, NetExec, hashcat potfile, Responder, kerbrute) and their Loot routing were not built. AI and MCP still cannot list or start tools.
## 2.0.1
Built in parallel worktrees from `47c1eb4`, one agent per area.
- **Commands.** Quick Run had no items of its own, only stars, so the two pages became one list with a Fill for live target toggle. The right side panel became a centred card and the Tags column went away. A slow or failed bridge call cannot lose a star, the filter, the page size or a run setting: each is changed on the server and sent in order.
- **Shared page bar.** `UI/js/components/pager.js` and `UI/css/pager.css` (`.data-card`, `.data-scroll`, `.data-bar`). Only the middle scrolls, and the header and bar are opaque, so rows cannot show behind them. CVE News asks the server for one page at a time.
- **One element rule.** 2.0.0 had several parsers of `{name}` that did not agree: the fill, the missing value check of chain diagrams and the MCP tools each had their own. `Cores/elements.py` and `UI/js/components/elements.js` are now the only two, checked against the same cases. `{IPv4/Subnet}` and elements inside JSON fill, `{ name }`, `@{upstream}`, `%{http_code}` and names in code blocks do not (2.0.0 filled some of those, for example the second name in `if (x) { nc {IPv4} {Port} }`). The operator's choice for one occurrence is stored in the command text (`{!word}`, `{=name}`), so it travels with notes, exports and backups without a schema step. Text that really is `{!name}` is stored as `{!!name}`. There is no step that rewrites old commands, because `{!name}` in a 2.0.0 command cannot be told from a mark; such a command loses the `!` when it is sent until it is written again in the form. A run warns about names of the operator that look like an element but are sent as text.
- **Command form.** `LoyaCommandForm` replaced the popover of the note editor and the form of Commands; reports use it too. The field is a textarea over a painted layer that shows the elements in green, and the marks live beside the text, so the operator never sees or types them. Typed or pasted text never becomes a mark. Undo follows the steps of the field, an edit over a selection drops its marks, and the form asks before its note or page goes and keeps its text over a lock.
- **Heading folds.** The fold button was hit tested against the heading's box while the marker is drawn next to the text, so a centred heading could not be opened and a click in the margin folded it. Unfolding in the viewer was never stored, and undo, templates and pastes brought folds back. Folds are now stored at once through `notes.set_folds`.
- **Note editor.** The More panel became a part of the toolbar that opens in place, and Focus mode hides everything but the text and the tools. A command block takes at most 5 tags, checked in the form and again on the server; an old block with more keeps them.
- **Order of notes and groups.** Schema step 31 adds `NoteOrder` and `NoteGroupOrder` with gapped positions, so a move writes one row and note rows stay untouched. Dragging uses pointer events instead of HTML5 drag and drop. Delete Group plans what it deletes, asks for the word CONFIRM, and refuses when the group changed in between.
- **CMD sessions.** The end marker used `call echo ...^|...`, which cmd drops, so no CMD job ever ended. The new marker keeps `%ERRORLEVEL%` and never changes the command text. Where the exit code cannot be known the job gets no marker, because a wrong code is worse than none. `terminal.job_settle` closes such a job without a code once the shell is idle at its own prompt and nothing can still run; when that cannot be told it stays Running. PowerShell has no prompt rule. Output handling in both terminals is linear, so a hostile server cannot freeze the window with one long line.
- **Terminal names and sides.** The server owns the names of sessions (PS1, CMD1, KALI1), so the main window and the Mini Window agree. Closing a side keeps its session, and with several sides a new session asks where to open.
- **Saves.** A note save, a fold, an AI append and a version restore can no longer overwrite each other: each takes the write lock before it reads, or compares with what it read and retries. A late answer never touches the note that is open now, and the text of a save that failed after the editor moved on is kept as a draft.
- **Newer notes and drafts.** A save carries the text it started from. When the stored note changed meanwhile, `note_merge.py` takes over only what cannot touch typed text (folds, link tokens of renamed notes, rewritten index lists, a title, group or tags changed on one side only, and marks of a block whose command the operator did not touch), else, also when element names differ, the save asks Replace, Keep both or Cancel and the replaced text stays in the versions. Drafts are one entry per note, bounded, and compared with the note by content (2.0.0 drafts by time).
- **Settings file.** A `settings.json` that could not be read was treated as empty and saved over. All reads and writes go through `Cores/settings_lock.py` now: a write needs a good read first, display reads use the last good content, the decisions that protect something are the strict ones, and the start keeps a copy and opens the recovery console. Renames of tags and elements and linked command changes take the write lock before they read a note.
- **Secrets on screen.** Filled commands show dots for secret elements, actions keep the real text. The question before a run, the terminal, job output and the output viewer of a diagram still show it, and `/suggest-next` sends the values of the live target, or with an open session the last commands, to the provider.
- **Stored commands.** Only an entity that ends with `;` is decoded, so `&copy=2` in a URL stays as typed, and a command with entities keeps its stored text on save. `nuclei -u https://...` is no longer stored as `[redacted]`.
- **Mini Window terminal.** `miniTerminal.*` is an exact allow list without a raw write, refused while LOYA is locked. Closing LOYA from the Mini Window now shows the running tasks card too, and every command in the Mini Window has Run.
- **AI.** `[[Name]]` in AI content is resolved to real link buttons on the server (it was stored as text before), one shared rule text keeps new content under one category, 8 new tools (152 in total: 2 for index notes, 3 for categories and order, 3 for elements), a message may use 16 tool rounds instead of 5, and Stop ends it on the server. Marks are kept by one strict rule, changed ones are kept in a review list per command (`ai_command_review.json`), approvals of changes show Before and After, and a command id that a standalone command and a block share needs its source.
- **Test isolation.** Tests that did not use `IsolatedData`, and services with a hard coded `Data/` or `Logs/` path, wrote into the checkout they ran in, and shells started by tests wrote the history of the user. Tests never write settings, the audit log, shell histories, logs or update files of the machine now: the test process moves them to a temporary folder from the start, and `tests/test_data_isolation.py` refuses new leaks of these kinds.
- **Logo.** `Assets/logox.png` is the owner's new logo; `logox_256.png` and `logox.ico` are made from it.
- **Documents.** The links to the removed LOYA Note repository are gone. The security audit had counted a full run of V05 with one failing test as a pass (2.0.0); the row was corrected, and the numbers of the 2.0.0 audit in this file too.
- **CI.** `test_parallel_commands_all_run` proves the overlap with a rendezvous instead of a time limit. The time limit of a chain regex starts when its helper process is ready, so a slow machine no longer fails a correct pattern.
## 2.0.0
- **Terminal.** The terminal is always on, `clear` clears the panel and multi line commands stay whole (S01 to S03). Batch jobs and chain steps run in a detached job runner, so closing LOYA shows a Running tasks card instead of killing them, and jobs are attached again after a restart or a crash (S04 to S07). No app process opens a console window on Windows.
- **Tests and CI.** GitHub Actions run both suites on Windows and Linux, and the 56 known Windows failures were fixed (S08 to S10).
- **Targets and loot.** nmap, masscan, nuclei and ffuf output can be pasted or dropped into Targets with a preview before anything changes (S11, S12). A Loot store keeps credentials and hashes with hash type identification (with the hashcat mode), the terminal offers to save credentials it detects, and a Loot view lists them masked, marks rows verified, exports CSV and adds a Credentials section to a report (S13 to S15).
- **Notes.** `[[` links between notes with backlinks, notes tied to targets, and index notes (S16 to S18).
- **Reporting.** A CVSS 4.0 engine in the findings editor (the default version is set in Settings > CVE Intel), report version compare, ATT&CK techniques and EPSS scores on findings, and bulk finding changes (S19 to S25).
- **UI.** Settings > Appearance got Zoom (80% to 150%, Ctrl+=, Ctrl+- and Ctrl+0) and Motion (follow the system, reduce or full) (S26).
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
- Saving a note under an existing name overwrites it silently.
- Bring back single note export.
- Default chain script policy "Sandboxed only".
- Excel safe CSV export (SA-37).
### Notes and editor
- Multi select with bulk move, tag and pin, and saved filter presets.
- "Add hosts to Targets" from an nmap table in a note.
### Reporting and workflow
- Clickable links in Linux PDFs.
- A migration wizard from the original LOYA Note.
- Parsers for credential tools (secretsdump, NetExec, hashcat potfile, Responder, kerbrute) that route into Loot and the reuse matrix.
- An MCP tool that lists Tools, once the owner designs an approval flow for them.
### Engineering
- A release check in CI, a headless Xvfb smoke test of the window.
- Target credentials in their own table, a PIN prompt on the remaining plaintext exports, a Windows sandbox for chain scripts.
- SQLite FTS5 search for notes.
## Known gaps
- HiDPI and multi monitor setups were never tested on real hardware.
- The Windows checklists in `Cores/storage_migration_plan.md` (section 9) and for the updater were not run end to end, and SA-23 and SA-39 still need a Windows confirmation.
- No real AI provider call is covered by tests; they use a fake provider.
- The floating terminal window (S16b) is not done, and the AI terminal tools over MCP (S24) are off by default.
- Open terminal issue: Ctrl+C with a nested identical prompt ends the outer job.
- Some tests still assert elapsed time.
- Shell history: a command with a secret is sent with a leading space, and the shells LOYA starts ignore such lines (bash through `HISTCONTROL=ignorespace`, zsh with `histignorespace`, PowerShell with a history handler). A shell started inside a session, for example `sudo -i`, `su` or `ssh`, does not know that rule and still writes those lines to its history.
- Linux rows of the 3.0.0 checklists (Wayland, HiDPI, two monitors, real tool output for every parser, team sync between two machines, team chat between Kali and Windows, scheduled runs over a night) are checked by the owner, not by the agents.
- Commands saved before 2.0.1 that really contain `{!name}` are sent without the `!` until they are written again in the form.
- Secret values are still readable in the question before a run, the terminal, job output and the output viewer of a diagram.
