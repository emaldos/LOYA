<div align="center">

<img src="Assets/logox_256.png" alt="LOYA logo" width="112">

# LOYA NG - Language Of Your Attack

**A local-first desktop workspace for penetration testers: notes, commands, targets, automation, reporting and CVE intel in one app.**

[![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-informational.svg)](#quick-start)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://python.org)
[![Version](https://img.shields.io/badge/version-4.0.1-blueviolet.svg)](Cores/Update/CurrentVersion.info)
[![License](https://img.shields.io/badge/license-LOYA%20Community%20%28honor--based%29-green.svg)](LICENSE)

</div>

![LOYA NG dashboard with the live target, activity and recent jobs, demo data](Docs/screenshots/dashboard.png)

> **Disclaimer:** LOYA NG is open source and public. Only the official repository is maintained by the author; forks and modified copies are not the author's responsibility. Use it only on systems you are authorized to test. Optional AI features send the content you share to the provider you choose. See [DISCLAIMER.md](DISCLAIMER.md).

LOYA NG is a native desktop window (via [pywebview](https://pywebview.flowrl.com/): WebView2 on Windows, WebKitGTK on Linux) around a local HTML/CSS/JS interface and a Python core. Everything lives on your machine: the database, notes, targets, reports and backups. Network access is opt-in (CVE lookups, updates, AI providers), and the database can be encrypted at rest.

## Contents

- [What's new in 4.0](#whats-new-in-40)
- [Features](#features)
- [Screenshots](#screenshots)
- [Quick start](#quick-start)
- [Project structure](#project-structure)
- [Development and tests](#development-and-tests)
- [Contributing](#contributing)
- [Security](#security)
- [Documentation](#documentation)
- [License](#license)

## What's new in 4.0

- **OSINT studio 2**: a graph centred on the target with connection layers in 2D and 3D, a Library of folders and layers, live references from your data, typed values and a Suggestions inbox.
- **Physical Map**: draw the floors of a site, place desks, devices, cameras and people, then walk through it in first person.
- **Library**: the CVE Intel page is now the Library, the CVE index plus 17 offline knowledge packs, a command builder for 13 tools and playbooks.
- **Dashboard**: five ready layouts, 11 new cards, detail views, 16 card sizes and a look per card.
- **Terminal**: live cast of scan results into the profile, saved SSH connections, listener sessions, persistent tmux sessions, session tags, smart output marks, broadcast input and done notifications.
- **Imports**: BloodHound, Metasploit, Kerberos, Prowler, ScoutSuite, MobSF, airodump-ng, Kismet and HAR (50 formats in all), with an Incoming strip and Undo on every profile.
- **Reporting**: a report checker, compliance mapping, your own Word template, reports in Arabic, automatic retest, an ATT&CK Navigator layer and tracker files.
- **Projects**: calendar, lessons, project templates, task assignment, purple team mode and an AD checklist.
- **Chains and monitoring**: event triggers, signed chain packs and screenshot compare in the What changed feed.
- **AI**: auto approve (off by default), local knowledge search, MCP prompts and live target resources, Next steps and AI review.
- **Plugins**: signed data plugins (finding packs, checklists, report themes and chain packs) that stay off until you allow them.
- **Look and security**: background styles, six one click looks with a Change look button, and a panic lock (Ctrl+Shift+Q).
- **Install packages**: a Kali `.deb` and a per user Windows installer.
- **Fixes**: live team chat message states, the Kali UI freeze, four importer crashes and many smaller ones.

Every change is listed in [Docs/HISTORY.md](Docs/HISTORY.md#400), with the older versions below it.

## Features

| Area | What you get |
|---|---|
| [Dashboard](Docs/FEATURES.md#dashboard) | A grid of cards with five ready layouts, detail views and saved layouts |
| [Notes](Docs/FEATURES.md#notes) | Rich-text editor with Markdown-as-you-type, command blocks, findings, callouts, drawings, IOC and encoding tools |
| [Targets and live target](Docs/FEATURES.md#targets-and-the-live-target) | Rich target profiles (company, people, network, hosts, ports, domains, applications, cloud, scope, findings and more), built-in elements such as `{IPv4}` and `{Port}` you can tune, a value picker when an element has several values, imports from 50 scanner, web, TLS, recon, OSINT, Active Directory, cloud, mobile, wireless and HAR formats, a host graph, a credential reuse matrix, and profile export and import; one live profile drives the whole app |
| [OSINT profile](Docs/FEATURES.md#osint-profile) | One graph and one table per target: public-source data (people, emails, accounts, domains, hosts, ASNs, documents, breaches) joined with its hosts, loot and findings, with authorization, review of held items, masking and erase |
| [OSINT studio](Docs/FEATURES.md#osint-studio) | The OSINT graph centred on the target, with connection layers in 2D and 3D, a Library of layers, live references to your scan data, and HTML and PDF export |
| [Physical Map](Docs/FEATURES.md#physical-map) | Floors, devices, cameras and people of a site, in Plan, Model and a first person Walk, linked to OSINT and the target |
| [Commands and Terminal](Docs/FEATURES.md#commands-and-terminal) | Command library filled in for the live target, and a built-in terminal with split panes, PowerShell, Kali Linux on WSL, SSH connections, listeners and live cast into the profile |
| [Tools](Docs/FEATURES.md#tools) | Your Kali tools in one place: 53 built in, detection of what is installed, your own tools, hot keys, `@alias` in the terminal and chains, and tool output into a profile |
| [Projects](Docs/FEATURES.md#projects) | One page per client engagement: its target profiles, reports, notes, chains, terminal sessions and evidence linked in one place, with checklists, time, activity, per project values, a scope guard, schedules, team sync, a pivot profile and a close-out wizard |
| [Monitoring](Docs/FEATURES.md#monitoring) | Schedule trigger and Compare / Diff nodes, a What changed feed, expiry alerts and opt in alert channels |
| [Scope guard](Docs/FEATURES.md#scope-guard) | Every run checked against the project's scope and test windows before it starts |
| [Tags](Docs/FEATURES.md#tags) | One set of tags for notes, commands, findings, profiles, projects, reports, chains and Loot |
| [Team sync and chat](Docs/FEATURES.md#team-sync) | Share a project through an encrypted folder or git, and chat with paired installs on the local network |
| [Chains](Docs/FEATURES.md#chains-automation-studio-and-run-history) | Action Chains and a diagram-based automation studio with branches, scripts, approvals, event triggers and Run History |
| [Reporting](Docs/FEATURES.md#reporting) | Pentest reports with templates, findings library, CVSS 3.1 and 4.0, ATT&CK and EPSS, version compare, a findings board, duplicate merge, evidence with a signed manifest, a client status file and PDF / Word / HTML / SARIF export |
| [Library](Docs/FEATURES.md#library-and-cve-intel) | The page that holds the offline index of every published CVE (with optional NVD / KEV / EPSS lookups, news and a watchlist) plus an offline knowledge hub: resources, OS paths, cheat sheets, ports, playbooks, a glossary and a command builder |
| [AI](Docs/FEATURES.md#ai-claude-code-codex-hermes-agent-and-mcp) | Local MCP server for Claude Code / Codex / Hermes Agent and other clients, gated by AI Roles with approvals and audit |
| [Plugins](Docs/FEATURES.md#plugins) | Signed finding packs, checklists, report themes and chain packs from keys you trust |
| [Security](Docs/FEATURES.md#security-and-encryption-at-rest) | One Protection choice (Off, password lock, password + encryption), SQLCipher database with an Argon2id-derived key, encrypted backups, audit log, panic lock |
| [Backups](Docs/FEATURES.md#backups-import-and-export) | Always encrypted full backups and restore, Export my work / import it, per-type import and export |
| [AI Futures](Docs/FEATURES.md#ai-futures-dataset-export) | Offline export of your approved knowledge as datasets for RAG, fine tuning, pentest knowledge and evaluation, with review, pseudonyms and validation |
| [Look and feel](Docs/FEATURES.md#look-and-feel) | Themes, background styles, six one click looks, zoom and Motion |

## Screenshots

> All screenshots use made-up demo data (ACME Demo Corp, `demo.example.com`, documentation IP ranges).

### Notes and commands

<table>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/notes.png"><img src="Docs/screenshots/notes.png" alt="Notes page with folders and a note on ACME Demo Corp holding a command block and a finding, demo data"></a><br>Notes</td>
<td width="50%" align="center"><a href="Docs/screenshots/focus-mode.png"><img src="Docs/screenshots/focus-mode.png" alt="Note editor in Focus mode with a command block and a finding, demo data"></a><br>Focus mode in the note editor</td>
</tr>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/commands.png"><img src="Docs/screenshots/commands.png" alt="Commands page with every command filled in for the live ACME Demo Corp target, demo data"></a><br>Commands, filled for the live target</td>
<td width="50%" align="center"><a href="Docs/screenshots/command-card.png"><img src="Docs/screenshots/command-card.png" alt="Card of one command with its details, tags and recent runs, demo data"></a><br>The card of a command</td>
</tr>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/command-form.png"><img src="Docs/screenshots/command-form.png" alt="New command form with the elements marked in green and their values below, demo data"></a><br>New command form, elements in green</td>
<td width="50%" align="center"><a href="Docs/screenshots/terminal.png"><img src="Docs/screenshots/terminal.png" alt="Split terminal with two sessions and nmap output shown as a table, demo data"></a><br>Split terminal</td>
</tr>
</table>

### Targets and recon

<table>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/targets.png"><img src="Docs/screenshots/targets.png" alt="Profiles tab of the Targets page with the ACME Demo Corp profiles, their engagement status and the live profile, demo data"></a><br>Targets, the Profiles tab</td>
<td width="50%" align="center"><a href="Docs/screenshots/tools.png"><img src="Docs/screenshots/tools.png" alt="Tools page with the built-in Kali tools by category, Kali on WSL ready, demo data"></a><br>Tools</td>
</tr>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/osint-studio.png"><img src="Docs/screenshots/osint-studio.png" alt="OSINT studio graph with the Demo: Northwind Labs target in the centre and framed photo nodes of its people with their roles around it, demo data"></a><br>OSINT studio, the graph</td>
<td width="50%" align="center"><a href="Docs/screenshots/osint-3d.png"><img src="Docs/screenshots/osint-3d.png" alt="OSINT studio in 3D: the graph split into stacked layers for identity, infrastructure, organisation, location, evidence and network, demo data"></a><br>OSINT studio, the 3D layers</td>
</tr>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/physical-map.png"><img src="Docs/screenshots/physical-map.png" alt="Physical Map plan of the Demo: Northwind HQ ground floor with rooms, devices, camera views and people pins, demo data"></a><br>Physical Map, the plan</td>
<td width="50%" align="center"><a href="Docs/screenshots/physical-walk.png"><img src="Docs/screenshots/physical-walk.png" alt="First person walk through the Demo: Northwind HQ office on the Physical Map, with a minimap, demo data"></a><br>Physical Map, the walk</td>
</tr>
</table>

### Engagements, automation and Library

<table>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/projects.png"><img src="Docs/screenshots/projects.png" alt="Project overview for ACME Demo Corp with its targets, report, findings by severity and open tasks, demo data"></a><br>A project</td>
<td width="50%" align="center"><a href="Docs/screenshots/reporting.png"><img src="Docs/screenshots/reporting.png" alt="Report editor with the list of findings and one finding open, demo data"></a><br>Reporting, findings</td>
</tr>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/chains.png"><img src="Docs/screenshots/chains.png" alt="Chains page with the built-in demo chains for nmap triage, subdomain probes, CVE checks and monitoring"></a><br>Chains and their demos</td>
<td width="50%" align="center"><a href="Docs/screenshots/codex.png"><img src="Docs/screenshots/codex.png" alt="Library home view with one search across the CVE index and 17 offline knowledge packs"></a><br>Library</td>
</tr>
</table>

## Quick start

New to LOYA NG? [Docs/GETTING-STARTED.md](Docs/GETTING-STARTED.md) walks through install, a first target, a command, a note, a scan import and a report in about 10 minutes.

### Requirements

- Python **3.10 or newer**.
- **Windows**: the Microsoft Edge WebView2 Runtime (already present on most Windows 10/11 machines through Microsoft Edge).
- **Linux**: the WebKitGTK bindings, for example on Debian / Ubuntu / Kali:
  ```bash
  sudo apt install python3-venv python3-pip python3-gi gir1.2-webkit2-4.1 gobject-introspection
  ```
  (`gir1.2-webkit2-4.0` on older distros). The launcher builds `.venv_linux` with `--system-site-packages` so the distro's own PyGObject is used; the `pywebview[gtk]` pip extra is deliberately not used, because it pins a PyGObject version that has to be built from source.
- Python packages are installed automatically from [`Requirements.json`](Requirements.json): pywebview, cryptography, mcp, python-docx, fpdf2, pillow, sqlcipher3 and argon2-cffi, among others (all pinned).

### Install and run

**Linux**
```bash
git clone https://github.com/emaldos/LOYA.git
cd LOYA
python3 RunLOYA.py
```

**Windows** (PowerShell)
```powershell
git clone https://github.com/emaldos/LOYA.git
cd LOYA
python RunLOYA.py
```

[`RunLOYA.py`](RunLOYA.py) is the launcher. On the first run it creates a local virtual environment (`.venv_linux` or `.venv_windows`), installs the packages, validates the runtime and opens the app in its own native window. If venv creation fails on Linux, it prints the exact package to install (usually `python3-venv`).

**Install packages**
- **Kali**: build a `.deb` with `python3 tools/build_deb.py`, then `sudo apt install ./dist/loya-ng_X.Y.Z_all.deb`. Your data stays in `~/.local/share/loya-ng`.
- **Windows**: `Install\install-windows.cmd` installs LOYA for your user, with a Start menu shortcut and an entry in Settings > Apps. Uninstalling keeps your data unless you ask.

| Option | What it does |
|---|---|
| `--skip-update` | Skip the pip / dependency update step (slow or offline machines) |
| `--verbose` | Echo launcher log lines to the console |
| `--recovery` | Open recovery: restore a data backup, downgrade to a code snapshot, open logs, diagnostics |
| `--diagnostics` | Print the last start record and exit trace for a bug report, and exit |
| `--install-cli`, `-ic` | Linux and macOS: add the `loya` and `LOYA` commands (`~/.local/bin`), so you can start LOYA from any folder |
| `--uninstall-cli` | Remove the `loya` and `LOYA` commands again |
| `--version`, `-V` | Print the version and exit |
| `--help`, `-h` | Print the options and exit |

`python3 RunLOYA.py --install-cli` writes two small launchers, `~/.local/bin/loya` and `~/.local/bin/LOYA`, that start this copy of LOYA with the options you give them (`loya --diagnostics`). When `~/.local/bin` is not on your `PATH` it adds one line to `.bashrc` or `.zshrc`; open a new terminal afterwards. It never replaces a file it did not write, and `--uninstall-cli` removes only its own launchers. On Windows both options print a message and exit.

`python resetPIN.py` resets a forgotten app-lock password.

> **The offline CVE index ships with releases, not with git.** The index (`Assets/cve/cve-index.sqlite.xz`, about 20 MB) is built by [`tools/build_cve_index.py`](tools/build_cve_index.py), is git-ignored, and is included in the release zip and uploaded as a release asset. Download a release to get it out of the box. On a git clone, either build it yourself with `python tools/build_cve_index.py --install-seed` (downloads about 670 MB and needs about 2.2 GB of free disk), or turn on online lookups in Settings > CVE Intel and use **Update index now**, which downloads the whole index from the latest release when it is missing.

<details>
<summary><b>Upgrading from 3.0.x, 3.1.x or older</b></summary>

From 3.0.1 or 3.1.0 the in-app updater installs 4.0.1 with no manual step. The 4.0 data clean up runs once, after a rollback copy encrypted like your data.

> **Renamed in 3.0.0:** the launcher `RunNote.py` is now `RunLOYA.py`, and the app `LOYA_Note.py` is now `LOYA_NG.py`. Start LOYA with `python RunLOYA.py` (`python3` on Linux) and update your shortcuts.
>
> **Upgrading to 3.0.0: targets become profiles.** The first time a workspace loads in 3.0.0, its targets are upgraded to profiles. Nothing to do by hand. Before the upgrade LOYA stores the old `Targets.json` and `target_values.json` of that workspace once in the database (encrypted with the rest when encryption at rest is on); when that copy cannot be written, the upgrade is not saved and is tried again at the next load. Every old value lands in the matching profile field or stays as a value of its element, pinned, so every command fills exactly as before. If something looks wrong, **Targets > Elements > Tools > Restore targets from before 3.0.0** brings back the targets of the active workspace as they were before the upgrade and upgrades them again. The current profiles go to the Recycle Bin, so edits made since the upgrade are dropped.
>
> **Updating from 2.0.1 or older needs one manual step.** The updater in those versions looks for the old file names, so it refuses 3.0.0 ("missing required file"). Update by hand once: with git, close LOYA and run `git pull`. With the release zip, close LOYA, unpack the zip over your LOYA folder, delete `RunNote.py` and `LOYA_Note.py`, and start `RunLOYA.py`. Your `Data/`, `Logs/` and `Backups/` folders are not in the zip and stay as they are. From 3.0.0 on, the in-app updater works again and installs only signed packages.

</details>

Updates, downgrade, recovery and runtime paths: [Docs/FEATURES.md](Docs/FEATURES.md#reference).

## Project structure

```text
LOYA/
├── RunLOYA.py               Launcher: venv, dependencies, health check, recovery, then starts the app
├── LOYA_NG.py               App entry point: creates the pywebview windows and the JS bridge
├── resetPIN.py              Resets the app-lock password
├── Requirements.json        Pinned Python dependencies (plus optional, consent-only extras)
├── Cores/
│   ├── Bridge/              Python API exposed to the UI, and the MCP server and its tools
│   ├── Services/            Feature logic: notes, targets, terminal, chains, reports, CVE, AI, agents...
│   │   ├── profiles/        Target profiles: field catalog, built-in elements, known ports, values, resolve, upgrade, ingest, export and import
│   │   │   └── importers/   nmap XML, the web and OSINT tool importers, screenshots and CSV records
│   │   ├── projects/        Projects: model, store, overview, terminal binding state, export and import
│   │   ├── tools/           Tools page: built-in tool catalog, library store, detection, launch, integrations/
│   │   ├── parsers/         Scanner parsers: Nessus, OpenVAS, Burp, ZAP, nikto, testssl, sslscan, gobuster, feroxbuster, nmap NSE
│   │   ├── osint/           OSINT profile: entities, privacy policy, review, links, history, erase
│   │   ├── scope/           Scope guard: host and identity extraction, checks, test windows, store, run gate
│   │   └── sync/            Team sync: crypto, bundles, folder and git transport, merge
│   ├── Update/              Updater, backup / restore, recovery, health check, CurrentVersion.info
│   ├── Theme/               Theme definitions
│   └── *.py                 Storage core: common_db, db_driver (SQLCipher), crypto_store, loyabak, doc_store...
├── UI/
│   ├── windows/             main.html and the Mini Window
│   ├── pages/               Page fragments (notes, chains, settings...)
│   ├── js/                  Pages, components and the bridge client
│   └── css/                 Styles and themes
├── Assets/                  Icons, fonts, logo; cve/ holds the CVE index in releases
├── AI Template/             AI prompt templates and the bundled LOYA skills (skills/)
├── tools/build_cve_index.py Maintainer tool that builds the offline CVE index
├── tools/verify_manifest.py Standalone checker for a signed evidence manifest
├── tests/                   Python (unittest) and Node (tests/js) suites
├── Docs/                    User and developer guides, security audit, MCP coverage map and screenshots
└── .claude/skills/          Claude Code skills for working on this repository
```

Created at runtime and never committed: `Data/` (database, settings, stores), `Logs/`, `Backups/` and the virtual environments. How the parts fit together: [Docs/ARCHITECTURE.md](Docs/ARCHITECTURE.md).

## Development and tests

The regression suites need no GUI and no running app. Run the Python tests with the Python of the venv:

```bash
python -m unittest discover -s tests -p "test_*.py"
node tests/js/run_all.js
```

[Docs/DEVELOPMENT.md](Docs/DEVELOPMENT.md) covers setup, what the suites cover, testing the Linux code path in WSL, the pre commit gate, recipes for common changes and releasing.

## Contributing

Issues and pull requests are welcome at [github.com/emaldos/LOYA](https://github.com/emaldos/LOYA). Read [CONTRIBUTING.md](CONTRIBUTING.md) first: how to report, how to run the tests and the code style. In short: every change must work on Windows and Linux, the repository is LF only, the version changes only with a release, and every fix comes with a regression test.

The repository ships [Claude Code](https://claude.com/claude-code) skills in [`.claude/skills/`](.claude/skills), plain Markdown and shell that work as checklists without Claude Code too:

| Skill | Use it to |
|---|---|
| [`ng-quality-gate`](.claude/skills/ng-quality-gate/SKILL.md) | **Run before every commit:** `.claude/skills/ng-quality-gate/scripts/gate.sh` runs both test suites, flags CRLF churn, checks the version was not changed by accident and refuses to stage data or secrets. Stage files by name, never `git add -A`. |
| [`linux-ui-audit`](.claude/skills/linux-ui-audit/SKILL.md) | Launch the app under a harness, drive it, query the live DOM and screenshot it, with a checklist of WebKitGTK pitfalls. `seed_demo.py` fills a data folder with fake demo data (the screenshots in this README come from it). |

The repository also has issue and pull request templates, and an importer fuzz test.

## Security

- The latest security audit, its findings and their fixes and regression tests are in **[Docs/SECURITY-AUDIT.md](Docs/SECURITY-AUDIT.md)**.
- Use LOYA only against systems you are authorized to test; see [DISCLAIMER.md](DISCLAIMER.md) for what the optional AI features send and to whom.
- Network features are opt-in, go only to fixed hosts over HTTPS, and are refused while the app is locked.
- Please report vulnerabilities privately to the maintainer (for example through GitHub's private vulnerability reporting on the repository) rather than in a public issue. See [SECURITY.md](SECURITY.md).

## Documentation

For users:

- [GETTING-STARTED.md](Docs/GETTING-STARTED.md): LOYA NG in 10 minutes, from install to a first report.
- [FEATURES.md](Docs/FEATURES.md): every page in detail, plus updates, recovery and runtime paths.
- [OSINT.md](Docs/OSINT.md): the OSINT profile and OSINT studio, authorization, review, masking, retention and erase.
- [PLUGINS.md](Docs/PLUGINS.md): writing and signing data plugins.
- [IMPORT-FORMATS.md](Docs/IMPORT-FORMATS.md): every tool LOYA imports and which field lands where.
- [MONITORING.md](Docs/MONITORING.md): Schedule trigger, Compare / Diff, What changed, expiry alerts and alert channels.
- [AI-FUTURES.md](Docs/AI-FUTURES.md): the dataset export, with its [package formats](Docs/AI-DATASET-SCHEMAS.md) and [security](Docs/AI-DATASET-SECURITY.md).

For developers ([Docs/README.md](Docs/README.md) has the reading order):

- [ARCHITECTURE.md](Docs/ARCHITECTURE.md): the launcher, the app process, the bridge, the UI shell and the services.
- [SUBSYSTEMS.md](Docs/SUBSYSTEMS.md): storage, security, the updater, the terminal and every feature area inside.
- [DEVELOPMENT.md](Docs/DEVELOPMENT.md): setup, tests, house rules, recipes and releasing.
- [MCP-COVERAGE.md](Docs/MCP-COVERAGE.md): every MCP tool, resource and prompt with its permission.
- [SECURITY-AUDIT.md](Docs/SECURITY-AUDIT.md): every security finding, its fix and its regression test.
- [AI-FUTURES-DEVELOPMENT.md](Docs/AI-FUTURES-DEVELOPMENT.md), [AI-FUTURES-CONTRACTS.md](Docs/AI-FUTURES-CONTRACTS.md) and [AI-FUTURES-SOURCES.md](Docs/AI-FUTURES-SOURCES.md): extending the dataset export, its contracts and its data sources.
- [HISTORY.md](Docs/HISTORY.md): every version, how the work was organized, and the known gaps.

## License

LOYA NG is released under the **LOYA NG Community License (Honor-Based)**, a permissive MIT-style license with a non-binding community request: if you sell or commercially distribute a copy, please notify the creator (emaldos), agree on a fair share, and keep the creator credited. See [LICENSE](LICENSE) for the full text.

Use LOYA NG only against systems you own or have written permission to test; you are responsible for how you use it. Bundled data, fonts, icons and libraries keep their own licenses: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

"LOYA" stands for "Language Of Your Attack".

**Links:** [Repository](https://github.com/emaldos/LOYA) | [Issues](https://github.com/emaldos/LOYA/issues) | [License](LICENSE) | [Disclaimer](DISCLAIMER.md) | [Security audit](Docs/SECURITY-AUDIT.md) | [MCP coverage](Docs/MCP-COVERAGE.md)
