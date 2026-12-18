# LOYA NG developer docs
Start here if you cloned this repository to work on it. The root [README](../README.md) explains what the app does and how to install it, and [FEATURES.md](FEATURES.md) describes every page; these pages explain how it is built, how to change it safely and how it got here.
## Reading order
1. [ARCHITECTURE.md](ARCHITECTURE.md): the launcher, the app process, the windows, the JS to Python bridge, the UI shell, the services layer, and where the target profile, importer and Tools code lives.
2. [SUBSYSTEMS.md](SUBSYSTEMS.md): storage and encryption (schema 48), security, the updater, the terminal, the Tools page (library, launch, detection, hot keys, `@alias`), target profiles and elements (catalog, built-in elements, the value picker, run records, ingest and the importers, the 3.0.0 upgrade and its backup), chains, AI and MCP, reporting, CVE Intel, team sync and LAN team chat, and the 3.1 additions: the OSINT profile, monitoring, Notes Desktop, the findings board, the close-out wizard, the evidence manifest, pivot profiles, quick capture and workspace health.
3. [DEVELOPMENT.md](DEVELOPMENT.md): setup, tests, the pre commit gate, house rules, recipes for common changes (a catalog field, an importer, a built-in tool, elements), and releasing.
4. [HISTORY.md](HISTORY.md): versions, how the work was organized, decisions and lessons, ideas not built yet and known gaps.
## Reference
| File | What it holds |
|---|---|
| [FEATURES.md](FEATURES.md) | User guide for every page: Dashboard, Notes, Targets and elements, OSINT, Physical Map, Commands and Terminal, Tools, Projects, Chains, Reporting, Library, AI, Plugins, security, backups, look and feel, plus updates, release publishing and runtime paths |
| [GETTING-STARTED.md](GETTING-STARTED.md) | LOYA NG in 10 minutes for new users: install, protection, a first target and project, a command from the library, a note, a scan import and a report |
| [SECURITY-AUDIT.md](SECURITY-AUDIT.md) | The security audit: every finding, its fix and its regression test |
| [Team chat security](SECURITY-AUDIT.md#team-chat) | Team chat: ports, TLS 1.3 and pins, the end to end layer, pairing, discovery, network policy, files, shares, panic, firewall help and what it does not cover |
| [MCP-COVERAGE.md](MCP-COVERAGE.md) | Every MCP tool, resource and prompt with its permission key and default |
| [IMPORT-FORMATS.md](IMPORT-FORMATS.md) | Every scan, web and OSINT tool LOYA imports, which tool field lands in which profile field, and what is left out on purpose |
| [PLUGINS.md](PLUGINS.md) | Writing and signing data plugins: manifest, content formats, tests and the signing tool |
| [OSINT.md](OSINT.md) | User guide for the OSINT profile: authorization and storage, the view, importing tool output, review and held items, masking, retention and erase, legal notice |
| [MONITORING.md](MONITORING.md) | User guide for monitoring: Schedule trigger, Compare / Diff, step mode, demos, What changed, expiry alerts and alert channels |
| [AI-FUTURES.md](AI-FUTURES.md) | User guide for Settings > Import & Export > AI Futures: purposes, sources, review, drafting, output modes, validation and limits |
| [AI-DATASET-SCHEMAS.md](AI-DATASET-SCHEMAS.md) | The dataset package layout and every file and row format per profile, with the example package in `examples/ai-futures-example/` |
| [AI-DATASET-SECURITY.md](AI-DATASET-SECURITY.md) | What AI Futures never exports, the processors, pseudonyms, review gates, encryption, the app lock and the residual risks |
| [AI-FUTURES-DEVELOPMENT.md](AI-FUTURES-DEVELOPMENT.md) | Extending AI Futures: sources, adapters, processors, converters, profiles, bridge methods, the contract freeze and the tests |
| [AI-FUTURES-SOURCES.md](AI-FUTURES-SOURCES.md) | Every data source of the app and whether AI Futures dataset export may read it |
| [AI-FUTURES-CONTRACTS.md](AI-FUTURES-CONTRACTS.md) | The AI Futures record model, ids and hashes, interfaces, profiles, package layout and reserved schema steps |
| [FEATURES.md: Targets](FEATURES.md#targets-and-the-live-target) | User guide for Profiles, Elements, the value picker and profile import and export; the upgrade note is under [Install and run](../README.md#install-and-run) in the root README |
| [FEATURES.md: Tools](FEATURES.md#tools) | User guide for the Tools page, hot keys, `@alias` in the terminal, and where tools run on Linux, Kali on WSL and WSLg |
| [`Cores/storage_migration_plan.md`](../Cores/storage_migration_plan.md) | The as built storage and encryption design |
| [`.claude/skills/`](../.claude/skills) | Checklists for the quality gate and the Linux UI audit |
| `screenshots/` | Images used by the root README and FEATURES.md |
## Five things to know before your first change
- Run the app with `python RunLOYA.py` and the tests through discovery: `python -m unittest discover -s tests -p "test_*.py"` and `node tests/js/run_all.js` (every `tests/js` runner).
- Every change has to work on Windows and Linux.
- `Data/`, `Logs/` and `Backups/` hold real user data and are never committed. Stage files by name.
- New bridge methods are refused while the app is locked unless you add them to `_LOCK_OPEN`.
- When you are unsure how a feature should act, the tests and these pages say what is intended.
