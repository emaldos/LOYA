<div align="center">

<img src="Assets/logox_256.png" alt="LOYA logo" width="112">

# LOYA NG - Language Of Your Attack

**A local-first desktop workspace for penetration testers: notes, commands, targets, automation, reporting and CVE intel in one app.**

[![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-informational.svg)](#quick-start)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://python.org)
[![Version](https://img.shields.io/badge/version-4.0.0-blueviolet.svg)](Cores/Update/CurrentVersion.info)
[![License](https://img.shields.io/badge/license-LOYA%20Community%20%28honor--based%29-green.svg)](LICENSE)

</div>

![LOYA NG dashboard with the live target, activity and recent jobs, demo data](Docs/screenshots/dashboard.png)

> **Disclaimer:** LOYA NG is open source and public. Only the official repository is maintained by the author; forks and modified copies are not the author's responsibility. Use it only on systems you are authorized to test. Optional AI features send the content you share to the provider you choose. See [DISCLAIMER.md](DISCLAIMER.md).

LOYA NG is a native desktop window (via [pywebview](https://pywebview.flowrl.com/): WebView2 on Windows, WebKitGTK on Linux) around a local HTML/CSS/JS interface and a Python core. Everything lives on your machine: the database, notes, targets, reports and backups. Network access is opt-in (CVE lookups, updates, AI providers), and the database can be encrypted at rest.

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Project structure](#project-structure)
- [Development and tests](#development-and-tests)
- [Contributing](#contributing)
- [Security](#security)
- [Reference](#reference)
- [License](#license)

## Features

| Area | What you get |
|---|---|
| [Notes](#notes) | Rich-text editor with Markdown-as-you-type, command blocks, findings, callouts, drawings, IOC and encoding tools |
| [Targets and live target](#targets-and-the-live-target) | Rich target profiles (company, people, network, hosts, ports, domains, applications, cloud, scope, findings and more), built-in elements such as `{IPv4}` and `{Port}` you can tune, a value picker when an element has several values, imports from 41 scanner, web, TLS, recon and OSINT formats (50 on dev/v4, with Active Directory, cloud, mobile, wireless and HAR), a host graph, a credential reuse matrix, and profile export and import; one live profile drives the whole app |
| [OSINT profile](#osint-profile) | One graph and one table per target: public-source data (people, emails, accounts, domains, hosts, ASNs, documents, breaches) joined with its hosts, loot and findings, with authorization, review of held items, masking and erase |
| [Commands and Terminal](#commands-and-terminal) | Command library filled in for the live target, and a built-in terminal with split panes, PowerShell and Kali Linux on WSL |
| [Tools](#tools) | Your Kali tools in one place: 40 built in, detection of what is installed, your own tools, hot keys, `@alias` in the terminal and chains, and tool output into a profile |
| [Projects](#projects) | One page per client engagement: its target profiles, reports, notes, chains, terminal sessions and evidence linked in one place, with checklists, time, activity, per project values, a scope guard, schedules, team sync, a pivot profile and a close-out wizard |
| [Monitoring](#monitoring) | Schedule trigger and Compare / Diff nodes, a What changed feed, expiry alerts and opt in alert channels |
| [Scope guard](#scope-guard) | Every run checked against the project's scope and test windows before it starts |
| [Tags](#tags) | One set of tags for notes, commands, findings, profiles, projects, reports, chains and Loot |
| [Chains](#chains-automation-studio-and-run-history) | Action Chains and a diagram-based automation studio with branches, scripts, approvals and Run History |
| [Reporting](#reporting) | Pentest reports with templates, findings library, CVSS 3.1 and 4.0, ATT&CK and EPSS, version compare, a findings board, duplicate merge, evidence with a signed manifest, a client status file and PDF / Word / HTML / SARIF export |
| [Codex](#cve-intel) | Offline index of every published CVE, plus optional NVD / KEV / EPSS lookups, news and a watchlist; on dev/v4 the dock page is called **Codex** and adds an offline knowledge hub |
| [AI](#ai-claude-code-codex-hermes-agent-and-mcp) | Local MCP server for Claude Code / Codex / Hermes Agent and other clients, gated by AI Roles with approvals and audit |
| [Security](#security-and-encryption-at-rest) | One Protection choice (Off, password lock, password + encryption), SQLCipher database with an Argon2id-derived key, encrypted backups, audit log |
| [Backups](#backups-import-and-export) | Always encrypted full backups and restore, Export my work / import it, per-type import and export |
| [AI Futures](#ai-futures-dataset-export) | Offline export of your approved knowledge as datasets for RAG, fine tuning, pentest knowledge and evaluation, with review, pseudonyms and validation |

<p align="center">
  <img src="Docs/screenshots/notes.png" alt="Notes page with categories, a command block with green elements and a finding, demo data" width="900">
</p>

> All screenshots use made-up demo data (ACME Demo Corp, `demo.example.com`, documentation IP ranges).

### Screenshots

<table>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/commands.png"><img src="Docs/screenshots/commands.png" alt="Commands page with every command filled in for the live target and the page bar"></a><br>Commands, filled for the live target</td>
<td width="50%" align="center"><a href="Docs/screenshots/command-card.png"><img src="Docs/screenshots/command-card.png" alt="Centred card of one command with its details, tags and recent runs"></a><br>The card of a command</td>
</tr>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/command-form.png"><img src="Docs/screenshots/command-form.png" alt="New command form with the elements marked in green and their values below"></a><br>New command form, elements in green</td>
<td width="50%" align="center"><a href="Docs/screenshots/terminal.png"><img src="Docs/screenshots/terminal.png" alt="Split terminal with a PowerShell and a CMD session below a note, nmap output shown as a table"></a><br>Split terminal</td>
</tr>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/focus-mode.png"><img src="Docs/screenshots/focus-mode.png" alt="Note editor in Focus mode with a command block and a finding"></a><br>Focus mode in the note editor</td>
<td width="50%" align="center"><a href="Docs/screenshots/targets.png"><img src="Docs/screenshots/targets.png" alt="Profiles tab of the Targets page with engagement statuses, the live profile and the page bar"></a><br>Targets, the Profiles tab</td>
</tr>
<tr>
<td width="50%" align="center"><a href="Docs/screenshots/cve-news.png"><img src="Docs/screenshots/cve-news.png" alt="CVE details in a card over the CVE News list"></a><br>CVE News, a CVE in its card</td>
<td width="50%" align="center"><a href="Docs/screenshots/reporting.png"><img src="Docs/screenshots/reporting.png" alt="Report editor with the list of findings and one finding open"></a><br>Reporting, findings</td>
</tr>
</table>

### New in 4.0.0
- **Fixes**: team chat messages move from Queued to Sent, Delivered and Read live (Read when every recipient read it, needs read receipts); **Pair a device** with Team chat off says "Turn Team chat on first." with a button to the settings; "You added X" shows only in the room. **Set live** on the live profile keeps it live (clearing is its own action); scan import **Undo** also removes the Network and Domains values it added; test windows accept "Mon to Fri 09:00 to 18:00" and name each problem once. Project Activity shows a command run once, Projects list rows open the right project, Run History counts `done` as ok, deleting a Schedule trigger waits for the schedule list. Settings > Tags headers line up, dropdowns in dialogs show above them, CVE **Insert into note** works with a note open, the note graph ring view has no overlapping labels. The mini terminal **Clear** keeps the prompt line, the status bar no longer clips underscores, `-p` with digits, lists or ranges is a port, and the `-p` value of password tools (mysql, sshpass, hydra, nxc, evil-winrm and others) is always hidden. `Cores/Update/OldVersions` is created only when a snapshot needs it, so a read only install starts clean. Four importer crashes on malformed input were fixed.
- **AI**: **Auto approve AI actions** (Settings > AI > Roles, off by default) and **Also approve deletes**, with limits listed under [AI Roles](#ai-claude-code-codex-hermes-agent-and-mcp). AI Roles never saves a level more open than Read for the same row and says so.
- **Dashboard**: five layouts that ship with LOYA (Overview, Pentest Day, Monitoring, OSINT, Reporting) with reset and restore, 11 new cards (Schedules, Expiring Soon, OSINT Summary, Findings Board, Recent Evidence, Team Chat, CVE Watch, Capture Inbox, Project Time, Pivot Status, Loot), cards that open into a detail view, 16 sizes, a look and effects per card, and a Welcome hero on the Overview layout. The Live Target card no longer shows the old profile after a change.
- **OSINT studio**: right click on the graph and on nodes, rich node cards, drag and drop of files and text into the graph, quick text nodes, multi select, align, undo, Ctrl click two nodes to link them and a new linked node from a node. Values are typed by detection (sure, likely or maybe), secrets found in a value go to Loot, a **Suggestions** inbox offers retype, link and merge, each node shows the information it is missing, and images get a thumbnail with GPS stripped unless you keep it. See [Docs/OSINT.md](Docs/OSINT.md).
- **Terminal**: done notifications for long jobs in hidden tabs, Local, Lab and Client session tags with a tinted frame, live cast of finished nmap, masscan, nuclei, ffuf, httpx, naabu, subfinder, amass, assetfinder, dnsx, dnsrecon and asnmap jobs into the profile (Review by default, Apply or Off per tool) with Undo, and saved **SSH connections** with secrets in the OS keyring only. See [Commands and Terminal](#commands-and-terminal).
- **Codex**: the **CVE Intel** dock page is now **Codex**, with a Home view and ten tabs: CVE, Resources, OS paths, Cheat sheets, Ports, Tools index, Utilities, AI security, Playbooks and Glossary. It reads 17 offline knowledge packs, has a command builder for 13 tools (also on Tools cards; it fills and quotes a command for Bash or PowerShell and never runs it), **Locations to check** on host records with a known OS, playbooks as project checklists, glossary tooltips in the note reader and the MCP tool `knowledge_search` (AI Roles **Knowledge > Read**). See [Docs/SUBSYSTEMS.md](Docs/SUBSYSTEMS.md#intel-hub-and-knowledge-packs-devv4).
- **Look and feel**: a background engine with the styles Calm, Aurora, Constellation, Grid horizon, Matrix rain, Noise gradient and None, intensity, and pins per workspace or project; a tint per page, page transitions, command palette polish, Focus mode visuals, toasts and bell polish and six one click looks (Midnight Ops, Daylight Report, Royal Focus, Kali Calm, Aurora Night, Grid Runner); three depth levels, drawings for empty lists, one chart style; micro interactions, one severity and status language with shapes and icons, dock polish with a sliding indicator, a tour spotlight and new lock and start screen visuals. Motion set to Reduce and WebKitGTK get lighter effects. See [Appearance](#also-included).
- **Imports**: BloodHound (zip or JSON into the Active Directory sections, AD links in attack paths), Metasploit `db_export`, Kerberos ticket metadata into Loot with an expiry reminder, Prowler, ScoutSuite, MobSF, airodump-ng, Kismet, HAR (masked request evidence) and API endpoints per application. An **Incoming** strip on a profile shows the latest imports and live casts with Undo, Tools cards have a cast control, and OSINT can apply sure suggestions on its own. See [Docs/IMPORT-FORMATS.md](Docs/IMPORT-FORMATS.md).
- **Reporting**: a report checker before export (no AI), an ATT&CK Navigator layer export, and tracker files for DefectDojo, Jira and GitHub Issues (files only, nothing is sent). See [Reporting](#reporting).
- **Terminal, part 2**: smart output marks (click an IP or domain to add it to the bound profile after the scope check, a CVE to open it in Codex), broadcast input to selected panes, and Terminal Appearance (font, size, line height, cursor, color schemes).
- **Session replay**: Evidence > a stopped recording > Replay plays it on a timeline with job markers and search; Export .cast writes an asciinema v2 file from the redacted recording.
- **Chains**: **Event trigger** node: an approved event run starts when a port opens or closes, a subdomain or held OSINT item appears, a finding changes status or a certificate changes; scope checked, rate limited, off by default (Settings > Extensions > Scheduled runs > Event triggers).
- **Screenshot compare**: screenshots imported again for the same URL are compared with the last ones; a visible change shows in the What changed feed with a side by side Compare view.
- **Next steps and AI review**: a Next steps chip on Open ports suggests commands per service (Ask AI optional, masked, with consent), and AI review in the report checker reads the report for unclear text, missing remediation and tone; neither runs or edits anything by itself.
- **Chain packs**: Export pack and Import pack on the Chains page share chains as one signed `.loyapack`; a changed pack is refused, unknown keys show their fingerprint, every chain arrives as needs review and nothing runs.
- **Projects**: Calendar and Lessons views on the Projects page, project templates that never copy client data, and **Seen before** chips on port rows.
- **Automatic retest**: Run retest in the Retest results section runs the commands or chains behind the findings after you confirm, compares the new output with the original evidence and proposes Fixed or Still open for you to confirm.
- **Reporting, part 2**: a **Compliance mapping** section (PCI DSS 4.0, ISO/IEC 27001:2022 Annex A, NIST CSF 2.0, OWASP ASVS 4.0.3) driven by each finding's CWE.
- **Security**: **Panic lock** (Ctrl+Shift+Q or the title bar lock button): blur, clear the clipboard, close previews, lock.
- **Terminal, part 3**: **Listener sessions** start a netcat, socat, ncat or pwncat listener on a port as a named session; LOYA notifies you when a connection arrives, checks the source IP against the project scope, writes it to the project timeline and the audit log, and offers a reverse shell upgrade helper that only fills the input (nothing runs until you press Enter). **Persistent sessions** with tmux on Linux and WSL keep sessions running when LOYA closes and reattach on the next start (off by default; LOYA only manages its own `loya_` sessions).
- **Projects, part 2**: **Task assignment** of findings, checklist tasks and hosts to yourself or a paired teammate over team chat, with a **My tasks** view. **Purple team mode** records each technique run (ATT&CK id, command, expected detection, what the blue team saw) with coverage by tactic and technique and CSV, JSON, HTML or PDF export for the SOC. The **AD checklist** tab links every step to its tools and ticks the steps an import proves (BloodHound, Kerberos service tickets, Metasploit credentials), with the proof shown.
- **AI, part 2**: **Local knowledge search**: before it answers, the in-app chat (Ollama or LM Studio) searches the knowledge packs and the AI Futures records you approved, on this PC, and lists the sources under the answer; approved records never go to cloud providers. MCP clients get ready **prompts** (triage this scan, draft this finding, plan the next step) and live target **resources** (profile summary, open findings, scope), gated by AI Roles.
- **Reporting, part 3**: **Your own Word template**: import a `.docx` or `.dotx` with `{{placeholders}}` and export the report into it (checked on import, stored encrypted; it needs libxml2 2.15.4 or newer, so it is off on Windows until LOYA ships a newer lxml). **Report in Arabic**: LOYA's own headings and labels translated and the layout right to left in PDF, Word and HTML; the Noto Naskh Arabic font (OFL) ships in `Assets/fonts/`.
- **Plugins**: finding packs, checklists, report themes and chain packs made by others install only when signed with a key you trust (you confirm its fingerprint), every file is checked against the signed manifest, the plugin's tests run, and it stays off until you allow its permissions. Settings > Plugins. Code plugins are not available yet. Authors: [Docs/PLUGINS.md](Docs/PLUGINS.md).
- **Data clean up**: data written by versions before 3.0 moves into the current shape once, after a rollback copy encrypted like your data (the newest three are kept). Settings > Backup > Data check and rollback copies runs a read only data check (also `RunLOYA.py --diagnostics`) and restores a copy.
- **Kali stability**: the UI freeze under frequent page calls is fixed at its cause (the crash diagnostics took a signal WebKit's JavaScript engine needs; the stack dump now uses SIGUSR2), and a bridge scheduler merges duplicate reads and slows polling while the window is hidden.
- **Install packages**: a Kali `.deb` (`python3 tools/build_deb.py`, then `sudo apt install ./dist/loya-ng_X.Y.Z_all.deb`; your data stays in `~/.local/share/loya-ng`) and a per user Windows installer (`Install\install-windows.cmd`: Start menu shortcut, entry in Settings > Apps, uninstall keeps your data unless you ask).
- **Look**: a **Change look** button next to the panic lock switches between the six looks with one click (Undo in the toast). The dock has no underline and no hover lift, and cards no longer carry a light that follows the cursor.
- **OSINT studio 2**: a simpler OSINT graph centred on the target (rings and type sectors), framed nodes with photos, one click summaries and double click cards, connection layers (Identity, Infrastructure, Network, Organisation, Location, Evidence) in 2D and as stacked 3D planes, explained links, a drag and drop palette, **Organize** with Ctrl+Z / Ctrl+Y, crowd control for busy graphs (folding, bundles, focus with F), HTML and PDF export with personal data masked by default, a **Library** of folders and named layers, **From your data** to drag hosts, ports, domains, accounts and findings onto the graph as live references, a **Network** layer of devices, ports and subnets from your scans, and a fictional demo profile. See [Docs/OSINT.md](Docs/OSINT.md).
- **Physical Map**: a new view after OSINT in a target profile and in the Targets workspace. Draw the floors of a site, drag desks, devices, cameras and people pins from the Objects panel, and click any item for a card with what is known, what is missing, and links to OSINT and the target. Plan, Model (overhead 3D) and Walk (first person: WASD or arrows, Shift toggles mouse look, hold Ctrl to run, E inspects, Esc leaves). Export to HTML, PDF and JSON with personal data masked unless you choose otherwise. Project > Load demo map shows a fictional office. The AI reads maps only when you allow Physical maps > Read in AI Roles.
- **For contributors**: [CONTRIBUTING.md](CONTRIBUTING.md), issue and pull request templates, [Docs/GETTING-STARTED.md](Docs/GETTING-STARTED.md), and an importer fuzz test.

### New in 3.1.0
- **OSINT profile**: an **OSINT** view on every profile and an **OSINT** area in Workspace data: a Graph of the target (OSINT entities joined with its hosts, loot and findings) and a Table of the same items, Quick Add, a review drawer for held items, masking and erase. It needs a recorded authorization per profile; OSINT data is stored with the target data and is encrypted when encryption at rest is on. See [OSINT profile](#osint-profile) and [Docs/OSINT.md](Docs/OSINT.md).
- **41 import formats**: sherlock, maigret, SpiderFoot, recon-ng, exiftool, metagoofil, whois, dnsrecon, asnmap, h8mail, theHarvester and holehe terminal output, and gowitness, aquatone and EyeWitness reports with their screenshots as sealed evidence.
- **Monitoring**: a **Schedule trigger** node, a **Compare / Diff** node, step mode, four watch demos, a **What changed** feed, certificate and domain expiry alerts, and alert channels for ntfy, Gotify and Matrix (off by default). See [Monitoring](#monitoring).
- **Notes Desktop**: the Notes page opens as a desktop of folders and notes with a path bar, Back and Forward, icons or details, rename with F2, multi select, drag, Copy, Cut and Paste and Export to Markdown or zip. **Classic** brings back the sidebar.
- **Reporting**: a **findings board** (New, Confirmed, Reported, Retest, Fixed), **Duplicates** merge, an encrypted **client status file**, an **External footprint** section and a signed **evidence manifest**.
- **Projects**: **Close out engagement...** walks through cleanup, schedules, the final report, the evidence manifest, OSINT retention and the archive; a **Pivot** tab sends the project's terminal, chains and tools through a SOCKS or HTTP proxy or proxychains.
- **Make chain from history** turns commands you ran into a chain with `{Element}` placeholders and no secrets.
- **Workspace health** on the Dashboard, a global **quick capture** hot key (off by default, Ctrl+Alt+K) and Mini Window tabs that turn into icons when narrow.
- **AI**: one choice per Codex or Claude Code session (Allow all inside the sandbox, or Ask each), a **Note size** chip and new MCP tools for OSINT, What changed, workspace health, close-out, the evidence manifest and history to chain.
- **`loya` command**: `python3 RunLOYA.py --install-cli` adds `loya` and `LOYA` to your shell on Linux and macOS. See [Install and run](#install-and-run).

### New in 3.0.0
- **Renamed entry files**: start LOYA with `RunLOYA.py` (it was `RunNote.py`). Updating from 2.0.0 or 2.0.1 needs one manual step; see [Install and run](#install-and-run).
- **Profiles**: the Targets page has the tabs Profiles, Elements and Data. A target is now a profile with company, locations, employees, network, hosts, ports, domains, certificates, applications, cloud, vendors, research, scope, findings and more (32 sections, 453 fields, with help and an example where the format is not obvious), checked field by field and with the source of every value. Records link to each other, and an open record lists what points at it (**Linked from**).
- **Built-in elements**: `{IPv4}`, `{Port}`, `{Ports}`, `{Wordlist}`, `{Domain_FQDN}`, `{NT_Hash}` and 32 more read their values from profile fields or Loot. The Elements tab (the former Set Elements) sets single or multiple values, choices and the fields each element reads. 112 known ports to pick from.
- **Value picker**: when an element has several values, a card asks which one before a command, a chain, a diagram or an AI run. **Each** runs it once per value, also for a single element. The value you used last is preselected, a value with shell characters must be checked before it runs, and **Copy with values** copies the filled command.
- **Run against targets** asks per profile, and every run (Commands, Dashboard, Mini Window, terminal chain jobs) records the profile and the values it used.
- **Imports**: nmap XML keeps OS, MAC, every host name, versions, CPE, certificates and the SMB domain, and turns `vulners` and `ssl-enum-ciphers` results into findings. New: Nessus, OpenVAS or Greenbone, Burp Suite, OWASP ZAP, nikto, testssl.sh, sslscan, gobuster, feroxbuster, httpx, subfinder, amass, assetfinder, dnsx, naabu, theHarvester, crt.sh and holehe. Any CSV maps to records of any section, ports missing from a rescan are marked stale, and each import has a detail card with **Undo**. See [Docs/IMPORT-FORMATS.md](Docs/IMPORT-FORMATS.md).
- **Tools**: a new page for your Kali tools with detection, hot keys, `@alias` in the terminal and in Action Chain steps, a Tools tab in the Mini Window, and tool output into a profile. See [Tools](#tools).
- **Projects**: a new page for each client engagement. A project links target profiles, reports, notes, chains, saved terminal sessions and evidence, shows runs, findings, tasks and a timeline, and a terminal tab bound to it fills commands from the project's target. Checklist templates, a timer, an activity log, per project element values and **Move to workspace** come with it. See [Projects](#projects).
- **Scope guard**: every run is checked against the scope and test windows of its project or profile before it starts. See [Scope guard](#scope-guard).
- **Tags** across notes, commands, findings, profiles, projects, reports, chains and Loot. See [Tags](#tags).
- **Host graph** (labels that never overlap) for the whole workspace under **Workspace data** and per project, and a **credential reuse matrix** inside each profile (the **Reuse** view) and for the workspace. The graph of one target is part of its **OSINT** view. See [Host graph](#host-graph) and [Credential reuse matrix](#credential-reuse-matrix).
- **Scheduled runs** of chains, diagrams and rescans. See [Scheduled runs](#scheduled-runs).
- **Team sync** of one project through an encrypted folder or a git working copy you own. See [Team sync](#team-sync).
- **Team chat** on the local network, off by default: rooms per project, direct messages, profile shares and files between paired LOYA installs, over TLS 1.3 with pinned device keys and an end to end layer. It has its own Settings tab, a dock button that is always there, **Find or create a room** and **Invite** from a direct chat. See [Team chat](#team-chat).
- **Reporting**: reports for a project, evidence hashes, findings linked to evidence both ways, and **Start retest**. See [Reporting](#reporting).
- **Dashboard and notifications**: Active Projects and Tools cards, project reminders, a notification when a long job ends, and toasts at the top with an X. See [Search and notifications](#search-and-notifications).
- **Settings**: **Select all** in the Recycle Bin, and Import & Export as cards.
- **Profile export and import**, list and CSV import, and scan import into one profile. A CSV export leaves secrets out unless you ask, Replace keeps the secrets the file left out, and the Recycle Bin restores a profile under a new name when the old one is taken.
- **AI and MCP**: profile, project, scope, tag, graph, Loot reuse and schedule tools, the new AI Roles entity **Projects** (delete is Deny by default), `values=` for AI runs, and every secret the workspace holds is scrubbed from MCP output.
- **Hermes Agent** (preview, not yet tried with a real Hermes install): Nous Research's Hermes Agent gets its own card under Connections, next to Claude Code and Codex: install, model setup (`hermes setup`), Connect, Test and Disconnect, and an entry in the AI panel that opens it in a terminal. Hermes models also work in the in-app chat through Ollama or LM Studio.
- **Search** covers projects, reports, findings, profile records, chains, tools and Loot names (never secrets), and the report asset picker offers the values of a profile.
- **Security**: one **Protection** choice (Off, password lock, password + encryption) with one password, signed updates, an audit log hash chain, atomic restore with Verify a Backup, and commands with secrets kept out of shell history and process arguments. See [Security and encryption at rest](#security-and-encryption-at-rest).
- **Diagnostics** for unexplained exits, and `RunLOYA.py --diagnostics`. See [Diagnostics](#diagnostics).
- **Big workspaces**: a workspace with more than 200 profiles is stored one profile per document, so a save writes only what changed.
- **Workspaces**: the old target profiles are now called Workspaces. Old targets are upgraded on the first load after a backup; see [Upgrading to 3.0.0](#install-and-run).

### New in 2.0.1
- **One Commands tab**: Quick Run is now part of Commands. **Fill for live target** shows every command filled in, each row has Copy and Run, and Favorites and sorting moved along. A click opens a centred card with the details, the command and the tags.
- **Page bars**: Commands, Targets, Set Elements, Loot and CVE News have the same bottom bar with first, previous, a page number you can type, next and last. Rows no longer show behind the header or the bar.
- **Elements you control**: one rule decides everywhere which `{name}` is an element, so `{IPv4/Subnet}` and elements inside JSON (`{"ip":"{IPv4}"}`) now fill. While you write a command its elements are green. Right click one for **Ignore - Not element**, or select `{ ... }` and choose **Element**.
- **New command form**: one form in notes, reports and Commands, with line numbers, the elements of the command and their live values, the command as it will run, and a question before it overwrites a change made somewhere else. A command block takes up to 5 tags. Plus a new logo.
- **Note editor**: **More** opens all tools under the toolbar, **Focus mode** (next to Maximize) leaves only the text and the tools, and headings that folded by themselves are fixed: a section stays open or folded until you change it.
- **Order and groups**: drag categories, sub categories and notes into your own order (**Manual order**, or Alt+Up and Alt+Down). **Delete Group** works on a group with notes after you type CONFIRM, and the notes go to the Recycle Bin.
- **Saves**: a note save, a fold, text added by the AI and a restored version no longer overwrite each other. When the note changed while you edited it, Save asks: Replace it, Keep both or Cancel. The text of a save that failed stays as a draft, and a `settings.json` that cannot be read is never overwritten.
- **Secrets as dots**: passwords, hashes, tokens and keys of the live target are dots in every filled command on screen. Copy and Run use the real value.
- **Terminal**: Sessions and Split layout sit next to Clear, shells have plain names, sessions are called PS1, PS2, CMD1 until you rename them, **Close this side** is on the right click menu of a split header, and with several sides a new session asks where to open.
- **Job results**: commands in a CMD session report that they ended, with their exit code where CMD gives one. A job whose end cannot be read is closed as **no exit code** when the shell is back at its prompt and nothing runs.
- **Mini Window**: a **Terminal** tab that shares its sessions with the main window, and Run on every command.
- **CVE News**: a CVE opens in a card over the list.
- **AI**: index notes with link buttons, one category with sub categories for everything made in one request, tools to order notes and categories, to delete a category (one with notes always asks you) and to see and change the elements of a command, and a Stop that also ends the message on the server. Changes it asks for show Before and After.

### New in 2.0.0
- **Scan import**: Targets > **Import scan** (or drop a file on the Targets page) reads nmap (normal, XML, grepable), masscan (list, JSON, XML), nuclei JSONL and ffuf JSON. A preview shows which targets are created, updated or skipped and which elements get filled, with an optional scope, before **Import N targets** applies it.
- **Loot**: Targets > **Loot** keeps credentials, hashes, tokens and keys per target. Hash types are identified with their hashcat mode, secrets are masked, rows can be marked verified, exported to CSV or added to a report as a Credentials section. When a terminal job prints credentials, its block offers **Found N credentials: save to loot?**.
- **Notes tied to targets**: **+ Target** in a note's header ties it to targets of the active profile, the Notes sidebar has a **Targets** view, and a target's edit form lists its notes.
- **Reporting**: the finding editor's CVSS calculator does CVSS 3.1 and CVSS 4.0 (default in Settings > CVE Intel), findings take **ATT&CK techniques** and show the highest **EPSS** score with a filter and sort, ticked findings can be changed in bulk (status, severity, tags, targets) as one undo step, and **Versions > Compare versions** shows what changed between two saved versions or the current report.
- **Terminal**: always on, `clear` really clears the panel, and multi line commands stay whole. With encryption at rest off, batch jobs and chain steps run in a detached job runner: closing LOYA shows **Tasks are still running** (stop or keep each one), and kept or finished jobs are picked up again in the Jobs drawer at the next start.
- **Archive**: archive notes, commands, reports, chains, targets and profiles from their menus instead of deleting them. **Include archived** shows them in a list, and the Archive page (command palette **Go to Archive**, or Settings > Recycle Bin) unarchives them.
- **Appearance**: Settings > Appearance has **Zoom** (80% to 150%, Ctrl+=, Ctrl+-, Ctrl+0) and **Motion** (follow the system, reduce or full).
- **AI Futures**: dataset export, see [AI Futures](#ai-futures-dataset-export).

### Notes

- Rich text notes with embedded **command blocks** that copy with one click and fill placeholders from the live target.
- **Markdown as you type** and Markdown paste, a slash menu (`/`), a toolbar that expands, a selection toolbar and a full right-click menu.
- Pentest blocks: **Finding / Vulnerability callouts** with a CVSS 3.1 calculator, finding template, credentials (masked), evidence, command output, **nmap to table**, ATT&CK technique tags.
- Pentest tools on the selection: encode / decode (Base64, URL, HTML, hex, JWT view), hashes, defang / refang, IOC extraction, send to terminal, save as command.
- Drawing and screenshot annotation (pixelate and redact are burned into exports), tables, checklists, foldable headings, outline, **Focus mode**.
- Sidebar by **Groups** (nested `Parent/Child`), **Tags**, **Recent** or **Targets**, with filters, pinning, your own order by dragging, and full-text search.
- Backlinks (`Linked from`), a note graph, note history, and an allow-list sanitiser for anything pasted, imported or restored.
- **Desktop** view (the default, **Desktop | Classic** switch): folders and notes like a file manager, with a path bar, Back and Forward (mouse side buttons, Alt+Left and Alt+Right), icons or details, hover cards, rename with F2, multi select and rubber band, drag, Copy, Cut and Paste (a copy is named "(copy)"), and **Export** to Markdown or a zip that keeps the folders.

<details>
<summary><b>Notes: full reference</b></summary>

- Rich text notes with embedded command blocks
- Create Note supports text alignment, text color, highlight color, font-size controls, bullet and numbered lists, tables (right-click a cell for row/column tools), note linking (the selected text becomes the link text), horizontal lines (button, or `---` then Enter), `Ctrl+S`, and draft recovery
- **Pick Command** (toolbar) searches the existing commands and inserts the chosen one as a card; `Ctrl+Shift+C` opens the form for a new command block (see [Commands and Terminal](#commands-and-terminal)). A block takes at most 5 tags; an older block with more keeps them, but no tag can be added
- Right-clicking in the editor offers the command, link, list and table actions; rich text pastes keep their formatting (`Ctrl+Shift+V` pastes plain text) and pasted images are saved as attachments
- Closing the editor, or opening or starting another note, with unsaved changes asks Save / Discard / Cancel
- When the stored note changed while you edited it (by the AI or somewhere else), Save asks: **Replace it** (the stored text stays in the versions), **Keep both** (yours becomes "name (my version)") or Cancel. Only these are merged without a question: folds, link tokens of renamed notes, rewritten index lists, a title, group or tags changed on one side only, and marks of a block whose command you did not touch. Everything else asks, also when an element was renamed meanwhile
- Draft recovery dialog offers **Edit Draft** so a nameless draft can be completed before saving. When a save fails after you moved on to another note, its text is kept as a draft and a message says so. Each note has one draft, up to 20 more wait behind it (2 MB, and a message names what had to go), and a draft that is older than the stored note says so and never replaces it without asking
- Command blocks copy with one click from the note viewer, filled in for the live target. **Copy raw** in the menu of a block in the editor copies the stored text
- Stable note opening through `note_id`
- Optional note groups with a folded Navigate tree
- Group Manager (group and note context menus) for create, rename, move, remove from group and Delete Group
- **Notes sidebar** (the left bar): a view switcher organises the list by **Groups**, **Tags**, **Recent** (Today, Yesterday, Last 7 days, Last 30 days, Older) or **Targets** (the profiles of the active workspace: notes tied to a target first, then notes whose text mentions its name or address). Sort by name, last edited or created, in either direction; filter chips narrow the list to pinned notes, notes with findings, notes with command blocks, or untagged notes
- Groups named `Parent/Child` nest as sub-groups (turn this off in the view options if you use `/` in group names). Every header shows a count and folds; **Expand all / Collapse all** is one click. Right-click a group for New Note Here, New Sub-group, Rename (inline - also `F2` or the group menu), Colour and Icon, Move Up and Move Down, and Delete Group (a group with notes shows what goes with it and asks you to type CONFIRM; the notes, archived ones too, go to the Recycle Bin, and restoring one brings back its group, place and colour). Renaming a parent renames its sub-groups with it
- Drag a note onto a group to move it, onto **Pinned** to pin it, and drag pinned notes to reorder them (the note menu also has Move Up / Move Down in Pinned). In the Groups view, drag groups and notes between each other to set your own order: the list switches to **Manual order** (also in the sort menu), and Alt+Up / Alt+Down or Move Up / Move Down in the menu move one step. A group dropped on another becomes its sub-group. New and moved notes go last, and Export my work carries the order. Recently opened notes are listed at the top, and a **Current note** button scrolls back to the open note
- Each row shows the name, when it was edited (`2h`, `3d`), the number of command blocks, a dot for the highest finding severity in the note, and up to two tags; hover a row for Pin, Open in editor and More. Rows can be comfortable or compact, and the bar can be resized by dragging its right edge (double-click resets it)
- Search (`/` or `Ctrl+Shift+F`) highlights the matched text and shows a match count; choose where to look - name, tags, and note content (the text and commands inside every note, with a snippet under each hit). Up / Down move through the results, Enter opens one, Esc clears. In the list itself the arrow keys move, Left / Right fold and unfold a group, Enter opens
- The sidebar's view, sort, filters, search scopes, density, width and group colours are saved in `Data/settings.json`; the list draws only the rows in view, so it stays quick with many hundreds of notes
- `Ctrl+F` opens a find-in-note bar (viewer or editor) with highlights, an n/N count, Enter / Shift+Enter for next / previous, and Esc to close
- Notes from the original app open with their old `<C [...]>` blocks, command tables and image paths converted, and links in a note open the note, copy the command, or go to the system browser instead of navigating the app window
- Linked notes show backlinks through `Linked from`
- Type `[[` and part of a note name to pick a note from a list and insert a link to it; a name that matches no note offers **Create note "X"**, which creates that note and links it. Markdown paste and the Markdown folder import read `[[Name]]` and `[[Name|text]]` as note links, and the Markdown ZIP export writes them
- **Notes tied to targets**: the target chips in the note header show the profiles of the active workspace a note is tied to; **+ Target** picks them and the x on a chip unties one. Editing a profile lists its notes, and a click opens one. Links are kept per workspace, go away with a deleted note or target, and come back when it is restored from the Recycle Bin
- **Index notes**: right-click a group, tag or target header in the sidebar for **New Index Note**, or insert **Index of notes** (Insert menu, More, `/index`) for a group, a tag, a target or a hand picked list. The index block is read only and is rebuilt from its rule every time the note opens, so new notes show up and deleted ones drop out; the rest of the note is free text. Index notes are drawn larger in the note graph with a dashed edge to each note they cover, and exports (Markdown ZIP, reports, Copy as Markdown) carry the list as plain note links
- **Bigger editor**: the note editor opens as a large card (about 1200 px wide, 88% of the window height) with a maximize / restore button that fills the content area; the choice, like the outline panel, is remembered in `Data/settings.json`
- **Markdown as you type**: `#` / `##` / `###` + space make headings, `-` / `*` / `+` a bullet list, `1.` a numbered list, `>` a quote, `[]` / `[x]` a checklist, `---` / `***` + Enter a divider, and ```` ``` ```` (optionally ```` ```bash ````) + Enter opens a code block (a closing ```` ``` ````, `Ctrl+Enter`, `Esc` or arrow-down at the end leaves it). `` `code` ``, `**bold**`, `*italic*` / `_italic_`, `~~strike~~` and `[text](url)` convert when the closing marker is typed, and `| a | b |` followed by `|---|---|` + Enter becomes a table. One `Ctrl+Z` right after a conversion brings the typed text back
- **Markdown paste**: plain text that is clearly Markdown (fenced blocks, headings, lists, tables, links) is pasted as formatted blocks, with a "Pasted as Markdown - Ctrl+Z to keep plain text" toast; `Ctrl+Shift+V` still pastes plain text, and anything pasted inside a code block stays plain
- **Editor toolbar**: the first row holds the daily tools in groups - a text-style dropdown (Normal, Heading 1-3, Quote, Code block), Bold / Italic / Underline / Strikethrough, text colour and highlight (click applies the current colour, the arrow opens the palette), bullet / numbered / check lists, Link, Image, Command block, Finding and Table. **More** opens everything else under it, grouped and labelled: Format (font size, inline code, clear formatting), Alignment, Insert, Callouts, Pentest, Selection tools, View and editing. In notes it stays open until you press **Less**, also in the next note. Tooltips show the shortcut; buttons light up for what the caret is in and grey out where they do not apply. **Customise** (in More) pins or unpins any tool - the layout is kept in `Data/settings.json` - and when the editor is narrow the last tools move into More on their own
- **Focus mode**: the button next to Maximize leaves only the text and the editor tools. **Close focus mode**, Esc or going to another page ends it
- **Selection toolbar**: select text (mouse, double-click or Shift+Arrow) and a small bar appears next to it with B / I / U / S, text colour, highlight, smaller / larger, inline code, link, clear formatting and a shield menu with the selection tools. It never takes the selection away, hides when you type, scroll or press Escape, and `Alt+F10` moves the keyboard into it (or into the main toolbar). It can be switched off in More > Selection toolbar
- **Right-click menu** with the same tools as the toolbar: a quick format row, then Format (colour and highlight palettes, size), Paragraph, Insert (command block, saved command, image, table, divider, code block, checklist, timestamp, drawing, link, the callouts, finding template, command output, nmap table, ATT&CK technique), Block (move up / down, duplicate, align, convert to, delete), Table (inside a table), Selection / Pentest tools and Cut / Copy / Paste / Paste as plain text. Submenus open on hover or with the arrow keys and stay inside the window; `Shift+F10` or the Menu key opens it at the caret, and Shift+right-click still gives the system menu
- **Pentest tools on the selection** (bubble shield menu, right-click, More): **Encode / decode** (Base64, URL, URL every character, HTML entities, hex, and a JWT view with header, payload and warnings such as `alg: none`, an expired token or a `kid`) with a preview and Replace / Copy / Insert as code; **Hash** (MD5, SHA-1, SHA-256, NTLM); **Defang / Refang**; **IOC tools**; **Send to terminal** (puts the text on the terminal input line - it is never run for you); **Save as command** (the command form opens with the selection filled in); **Wrap as code block**; **Wrap as evidence** (an Evidence block with a source and a timestamp); **Mask as secret** / **Copy unmasked**; **Credential** (a selected `user:password` or `DOMAIN\user:password@host` fills the form); **Copy as Markdown** and **Copy as plain text** (the selection, or the whole note)
- **Pentest blocks**: **Command output** (command, exit code badge, timestamp and output as one evidence block), **Nmap to table** (paste or select `-oN` / `-oG` output; open ports become a Host / Port / State / Service / Version table), **ATT&CK technique** tags from a built-in offline list of the common Enterprise techniques (search by name, T-number, tactic or tool - the picker suggests techniques from the tools named in the selection) and a **CVSS 3.1 calculator** on a finding (sets the score, the vector, the severity badge and the finding template's Severity / CVSS rows)
- **Editor shortcuts**: `Ctrl+B` / `I` / `U`, `Ctrl+Shift+X` strikethrough, `Ctrl+E` inline code, `Ctrl+Shift+H` highlight, `Ctrl+Shift+,` / `.` smaller / larger, `Ctrl+\` clear formatting, `Ctrl+Alt+0` - `3` normal text and headings, `Ctrl+Alt+C` code block, `Ctrl+Shift+7` / `8` / `9` numbered / bullet / check list, `Ctrl+L` link, `Ctrl+Shift+M` mask as secret, `Alt+Shift+Up` / `Down` move the block, `Ctrl+Shift+D` duplicate it
- **Slash menu**: `/` at the start of a line lists the same commands the toolbar and the right-click menu use - headings, lists, checklist, table, code block, quote, link, callouts, the finding template, command output, nmap table, ATT&CK technique, drawing, image, command block, saved command, divider, timestamp and outline; type to filter, arrows + Enter to pick
- **Callouts**: Finding and Vulnerability (severity Critical / High / Medium / Low / Info and an optional CVSS score, which sets the severity), Info, Warning, Evidence, and Credential (a small form; the secret is shown masked with **Show** / **Copy** on hover). Any selected text can be masked as a secret from the toolbar. A **Finding template** inserts title, severity, CVSS, affected hosts, references, description, steps to reproduce, impact and remediation
- **Code blocks** keep whitespace, use the monospace font, carry a language label (bash, powershell, python, sql, ...) with a light syntax tint, and have a Copy button in the editor and the viewer
- **Checklists** with clickable boxes, **headings** that fold their section (click the marker in front of the heading, or `Ctrl+Alt+F` in the editor; a fold is stored at once, in the viewer too, and changes only when you change it), an **outline** panel listing the headings and findings, timestamps (`Ctrl+Shift+;` or the clock button), and a word / character / finding / checklist counter under the editor
- **Drawing and annotation**: hover a picture and press **Annotate** to draw on it, or insert a standalone **Drawing** - pen, line, arrow, rectangle, ellipse, highlight box, pixelate, solid redact, text label and numbered step markers, with colour and stroke width, select / move / resize / delete, undo / redo, zoom, and tool hotkeys. The original picture is kept and the shapes stay editable (stored with the note); the viewer and reports use a flattened PNG in which pixelated and redacted areas are burned in
- **Positioning**: every image, drawing, attachment, command card, table, callout and code block shows a small bar on hover with a drag grip, move up / down and delete; pictures and tables can be aligned left / centre / right, pictures can float left or right with the text wrapping around them and are resized with a corner handle
- **Tables**: hover a table for `+` bars that add a row (bottom) or a column (right), a row handle and a column handle (insert before / after, move, delete, header row on / off, fit column), drag a column border to resize it, and `Tab` / `Shift+Tab` move between cells (Tab in the last cell adds a row)
- **Colours**: one picker for text, highlight, tags and shapes with severity colours, a pentest-friendly palette, the colours used recently (remembered) and a custom colour with a hex field
- **IOC tools** (More > Pentest, or the selection tools): lists the IPs, CIDRs, domains, URLs, e-mail addresses, hashes and CVE ids in the selection or the whole note - copy one or all, copy defanged, defang / refang the selection in place, or add a host to Targets
- **Suggested title and tags** (opt-in, Settings > Appearance > Note Suggestions, both off by default): while you write, chips above the toolbar offer a title (first heading, `host - activity`, first meaningful line) and tags (tools, services from nmap output, CVE ids, matching Targets and existing tags). Nothing is applied until a chip is clicked; **Ask AI** appears on the chip row only when an AI provider is enabled and sends the note text to it only when clicked
- Note content is sanitised with an allow-list before it is shown or loaded into the editor (and script-capable markup is stripped again when a note is saved or read), so pasted, imported or restored notes cannot run script, load remote styles, or cover the app window

</details>

### Targets and the live target

The Targets page has three tabs: **Profiles**, **Elements** and **Data**.
- **Profiles**: each target is a profile with a name, a kind and an engagement status (Not Started, In Progress, Compromised, Reported). Profiles belong to a **Workspace** (one per engagement; called "target profiles" before 3.0.0). The **Workspace** button switches, creates, archives and deletes them. A workspace holds its own profiles, elements and loot.
- **Elements** are the placeholders such as `{IPv4}`, `{Port}` or `{Wordlist}` in your commands. The values of the live profile fill them in Notes, Commands, the terminal, Chains and the Mini Window.
- One profile is **live**: the title-bar badge (**Live: name**) and the Dashboard card show it.

<p align="center"><a href="Docs/screenshots/profile-editor.png"><img src="Docs/screenshots/profile-editor.png" alt="Profile editor of an organization with its sections, record counts and overview fields, demo data" width="900"></a></p>

<details>
<summary><b>Profiles: what a profile holds</b></summary>

- Five kinds: **Organization**, **Host** (the default), **Web application**, **Network** and **Custom**. The kind decides which sections the form shows first; **Show all sections** shows the others. Changing the kind never deletes data.
- 32 sections and 453 fields in six groups, all from one field catalog (`Cores/Services/profiles/profile_catalog.json`). Fields whose format is not obvious show help and an example:
  - **Overview**
  - **Organization**: Company, Online presence, Social accounts, Locations, Departments, Employees, Vendors and partners
  - **Network and infrastructure**: Network, Ports and services, Segments, Hosts, Domains, Certificates, Wireless, Industrial systems
  - **Systems and data**: Applications and APIs, Code and repositories, Cloud and SaaS, Work accounts, Identity and authentication, Mail and communications, Business data, Research and IP, Backups and storage, Documents and metadata
  - **Physical**: Site equipment
  - **Assessment**: Scope and authorization, Control coverage, Findings, Evidence references, Exposure reports
- Most sections are lists of records (one per host, employee, domain, application...). Every field is checked by its type (IPv4, CIDR, domain, URL, email, port and so on), and each value remembers where it came from (typed, scan, list import, AI, chain, import) and when.
- Fields that feed an element show its chip, for example `{IPv4}` on the IPv4 addresses of the network and of every host.
- Records link to each other: findings to evidence, hosts to departments, vendors and contacts, incidents to affected accounts, scope to sites, hosts and applications. An open record shows **Linked from**, the records that point at it.
- **Bulk add** on a list field takes a pasted list or a file. **Additional fields** take anything the catalog has no field for.
- **Ports and services**: **Add ports** opens a card with the known ports (search by number or service, tick several), one status and one host for all of them, and **Custom port**. Statuses are open, filtered, closed, unknown, open|filtered and closed|filtered, plus your own from **Manage statuses**. The table shows each host's first IP and can **group by host**. A later scan never overwrites a port field you edited by hand, and a port that a rescan of its host no longer reports is marked **stale** (kept, not deleted).
- Credentials never go into profile fields. They stay in Loot, which feeds `{Username}`, `{Password}` and `{Hash}` at run time.
- The form saves with the version it loaded. When the profile changed meanwhile, it shows the message with **Reload** and keeps your unsaved form open beside it.

</details>

<details>
<summary><b>Elements: built-in and your own</b></summary>

- 38 built-in elements: `{IPv4}`, `{IPv6}`, `{CIDR}`, `{Host}`, `{Domain}`, `{Subdomain}`, `{URL}`, `{Ports}`, `{Port}`, `{Email}`, `{Username}`, `{Password}`, `{Hash}`, `{NT_Hash}`, `{Token}`, `{Company}`, `{Employee}`, `{SSID}`, `{Repository}`, `{DC_IP}`, `{DC_FQDN}`, `{Domain_FQDN}`, `{Domain_NetBIOS}`, `{Base_DN}`, `{LHOST}`, `{LPORT}`, `{Interface}`, `{Wordlist}`, `{Userlist}`, `{Passlist}`, `{Output}`, `{Share}`, `{Cookie}`, `{SNMP_Community}`, `{User_Agent}`, `{Threads}`, `{Extensions}` and `{Proxy}`. Each one reads its values from profile fields or Loot; `{Ports}` gives `22,80,443` from the open ports, `{DC_IP}` reads hosts whose type is Domain controller, `{NT_Hash}` reads NT hashes (hashcat mode 1000) and `{Token}` tokens from Loot. `{Wordlist}`, `{Userlist}` and `{Passlist}` come with common Kali and SecLists paths as choices.
- The **Elements** tab (the former Set Elements) lists them with your own elements. Filters: Built-in, Mine, Found, Modified, Unused, Manual. Priority, rename, merge, audit and the dots and colons switch work as before.
- Open an element to change:
  - **Selection**: **Single value** or **Multiple values**, and for several values **Run once with all values** (joined with a separator you choose) or **Run once per value**.
  - **Choices**: suggestions offered for every profile, such as wordlist paths or `tun0`, with one optional default. Add them one by one, paste many or import a file.
  - **Profile fields it reads**: only fields that fit the element type are offered. Your own elements can read fields too, so an existing `{IP}` can read the network addresses without changing a command.
  - **Port statuses that count** for `{Port}` and `{Ports}`.
  - **Hidden** and **Reset to default** for built-ins. Built-ins cannot be deleted.
- When one of your elements means the same as a built-in (for example `{IP}` and `{IPv4}`), the tab offers to use your name for the built-in. No command or note text changes.
- **Tools**: Audit elements, Merge elements and **Restore targets from before 3.0.0**.

</details>

<details>
<summary><b>Running with several values: the value picker</b></summary>

- An element with one value, or a pinned default, fills silently as before, unless the value holds shell characters (see below).
- When the profile has two or more values for an element and none is pinned, a card asks before the run. It shows the profile (any profile of the workspace, with **Make it live**), one row per element with its values, a **New value** box, **Save to profile** (off by default), **Remember as a choice** and **Pin as default**. Secret values stay masked.
- The value you used last time with that profile is preselected and tagged **Last used**. **Ask again next time** keeps the card coming for it.
- Multi elements switch between **Join** and **Each**; a single element has **Run once per value**. Each runs the command once per value (up to 64) in the background runner, so every value gets its own exit code and output.
- A value with shell characters (`;`, `&`, `|`, a backtick, `$`, `<`, `>`, brackets, quotes, control characters) or a leading dash is tagged **Shell characters**, and the run waits until you confirm that you checked it, also when it would have filled silently. An SSID such as `Cafe;Guest` is a real case.
- **Copy with values** (command menu, the command card and the Mini Window) copies the filled command, one line per value for Each.
- **Run against targets** asks per profile: each chosen profile is resolved on its own, and a profile with several values opens the card for that profile.
- AI `/run` and **To terminal** in the AI panel go through the same card.
- **Fill on profile** opens the profile form on the fields that feed the elements.
- **Run with values...** on a command row, in the Mini Window, on a chain and in a diagram opens the card even when nothing is ambiguous. Shift+click on **Run All** does the same for an Action Chain.
- Action Chains list every element of every step in one card, with at most one **Each** element (the loop, up to 500 steps). Chain diagrams take **Join** only; use a Loop node to run per value. Run History keeps the profile and the chosen values, secrets masked.
- An AI run never guesses: when an element has several values, the AI must name one (`values=`) or the call fails with the list of candidates. A value that is not on the profile makes the approval ask.
- Every run records its profile and the values it used, secrets masked: Commands, the Dashboard, the Mini Window, terminal chain jobs and Run History.
- In a run with a project (a bound tab, a project chain, a schedule or an AI run with a project) a value set on the project's **Elements** tab is offered first as **Project value (name)**, still changeable.

</details>

<details>
<summary><b>Importing and exporting profiles</b></summary>

- The **Import** menu of the Profiles tab: **Scan output**, **List or CSV** (IPv4 and IPv6 addresses, CIDR ranges, host names, subdomains, domains, URLs, email addresses, an employees CSV, or **Records** from any CSV with a column mapping) and **Profiles file**.
- Scan output formats, detected automatically or picked by hand (the Format list groups them Recon, Vulnerability scanners, Web and TLS):
  - nmap normal, XML and grepable. XML also gives OS, MAC and vendor, every host name, product and version, CPE, certificates from `ssl-cert`, the domain from `smb-os-discovery`, CVE findings from `vulners` and weak protocol and cipher findings from `ssl-enum-ciphers`.
  - masscan list, JSON and XML; nuclei JSONL; ffuf JSON.
  - Vulnerability scanners: Nessus `.nessus` (v2) and OpenVAS or Greenbone XML reports. Hosts, open ports and findings with severity, CVE ids and the fix.
  - Web: Burp Suite issues XML, OWASP ZAP (XML or JSON), nikto (XML or JSON), gobuster (dir or dns text) and feroxbuster (text or JSON). Issues become findings, paths become application URLs.
  - TLS: testssl.sh JSON and sslscan XML. Old protocols, weak ciphers and certificate problems become findings, and certificates are marked Good, Weak, Expired or Self-signed.
  - httpx JSONL (hosts, web ports and applications with title, server and tech), subfinder, amass and assetfinder (subdomains and domain records), dnsx and naabu JSONL.
  - theHarvester JSON (work emails become employees, personal mailboxes are left out), crt.sh JSON (certificates and subdomains) and holehe CSV (social accounts of one email). These three go into one profile only.
  - Request and response bodies, credentials, cookies and attack strings in scanner output are never imported.
- Scan output goes **into this profile** (from a profile's menu: hosts become host records with their ports, nuclei results become findings, ffuf and httpx URLs go to applications) or makes **one profile per host** (from the toolbar, the 2.0.1 behaviour). Ports that a rescan of their host no longer reports are marked stale. Field by field: [Docs/IMPORT-FORMATS.md](Docs/IMPORT-FORMATS.md).
- **Export** writes the chosen profiles as a versioned JSON file (`loya-profiles`), optionally with the settings of the elements they use. Loot, live status and archive state stay on this install, and secret element values only go in when you tick it. With encryption at rest on, exporting asks for your password. A CSV summary is also available.
- Each applied scan, list or CSV import is in the profile's import log. Open one to see what it added and still holds, and **Undo this import** takes it out again.
- A finished terminal job of nmap, masscan, nuclei, ffuf, httpx, subfinder, amass, assetfinder, dnsx, naabu or theHarvester offers **Import output to profile** on its block.
- Import shows a preview. For each profile that already exists choose **Merge** (default, adds what is missing and keeps your pins), **Replace** (the old one goes to the Recycle Bin, and secret values the file left out are kept), **Skip** or **Copy**. Old target exports and CSV files still import. When any step fails, the whole import is rolled back.
- A CSV export leaves secret element columns out unless you ask for them, and writes cells that start like a formula as text.
- Settings > Import & Export has the same export and import under **Profiles**.
- **dev/v4**: new formats BloodHound, Metasploit, Kerberos, Prowler, ScoutSuite, MobSF, airodump-ng, Kismet and HAR, and API endpoints per application from HAR and web scans. Their records, Loot and evidence are written only with **Into this profile**. **Undo this import** does not remove Loot rows. Fields and limits are in [Docs/IMPORT-FORMATS.md](Docs/IMPORT-FORMATS.md).
- **Incoming strip (dev/v4)**: a profile shows its latest imports and live casts from the terminal, what each still holds, and **Undo**.

</details>

- **Data** tab: **Loot** (credentials, hashes, tokens and keys per profile) lives here.
- An element is `{name}`: a letter or `_` first, then letters, digits, `_`, spaces and `/`, at most 64 characters, no space right inside the braces. Elements also work inside JSON (`{"ip":"{IPv4}"}`, `{"port":{Port}}`). Left alone: shell `${HOME}`, `{}` and `{1..5}`, `{ name }` with spaces, templates `{{ name }}`, git `@{upstream}`, curl `%{http_code}`, code blocks such as `awk '{ if(x) {print} }'` and GraphQL fields. When the rule reads one differently than you mean, mark that one in the command form (stored as `{!name}`, never an element, or `{=name}`, always one). Text that really is `{!name}`, such as Solr `{!lucene}`, is just typed or pasted in the form; it is stored as `{!!name}` and sent as `{!name}`. A run warns when a name of yours looks like an element but is sent as text. Every copy, run and chain sends plain `{name}` text without the marks, and reports, their exports and Copy as Markdown show it that way. The saved command, Copy raw, note, command and work exports, and backups keep the marks.
- Values that look like passwords, hashes, tokens or keys are shown hidden to AI tools unless you allow **Targets > Secrets** in AI Roles.
- On screen they are dots in filled commands (Commands, the card, the form, the Mini Window, the Dashboard, run plans, chain previews and the Live Target card). Copy, type and run use the real value. The real text still shows in the question before a run (one command, and the last question of Run against targets), in the terminal, in the output of a job and in the output viewer of a chain diagram. `/suggest-next` sends the values of the live target, or with an open terminal session the last commands you ran, to the AI provider.

### OSINT profile

The OSINT view shows what public sources say about a target, built from the profile and the OSINT tools you run in LOYA. Full guide: [Docs/OSINT.md](Docs/OSINT.md).
- Open a profile and pick **OSINT** (**Form | Loot | Reuse | OSINT**). **Graph** (the default) draws the target in the middle with one group per type around it: people, work emails, usernames, accounts, phones, domains, hosts, ASNs, certificates, documents and breaches, joined with the hosts, services, Loot credentials and findings of the same target. **Table** lists the same items with their sources, confidence and review state. Targets > **Workspace data** > **OSINT** lists every profile of the workspace.
- **Before you collect**: encryption at rest must be on, and each profile needs **Record authorization** (a project, a reference and a valid until date). A legal notice is shown once per workspace.
- **Fill it** from the Tools tab, a finished terminal job (**Import output to profile**), Targets > Import > Scan output, a chain diagram (**Add to profile**), a schedule or the AI. **Quick Add** takes one line such as `person "Jane Example" has_email email "jane@example.com"`.
- **Review**: personal mailboxes, accounts on non-work platforms, GPS, addresses and values outside the target's domains are **held** for your decision; everything else lands unchecked until you check it. Credentials go to Loot, the raw tool output is kept as sealed evidence.
- **Privacy**: personal data is masked on screen, in reports (unless a report asks for full values), for the AI and in exports; team sync and team chat leave it out unless you type `SHARE PERSONAL DATA`. Settings > Security > **OSINT and privacy** holds the choices.
- **Retention**: keep the data until the project ends plus 90 days, then **Erase OSINT data** (type the profile name). The close-out wizard reminds you.
- **Reports**: an **External footprint** section, **Add to finding** from five OSINT templates and **Add to note**.

### Commands and Terminal

- **Commands**: standalone commands and commands linked from notes, with type, noise level, tags, Command Info, Open Related Note and Copy. Editing a note-linked command updates the notes that use it.
- **Fill for live target** (the former Quick Run): the same list shows every command filled in for the live target, with copy, run, favourites and sort.
- **Command form**: one form for command blocks in notes and reports and for the Commands page. Elements are green while you write, with **Ignore - Not element**, **Use as element** and **Element** on the right click menu.
- The **Mini Window** is a small always-handy window with commands, targets, Quick Space and a terminal.
- **Terminal** extension: a resizable panel with named sessions, split layouts (side by side, stacked, 2x2 and more), saved sessions, recently closed sessions, a Jobs drawer and in-app elevation (`sudo` in the terminal on Linux, UAC on Windows).
- **PowerShell everywhere**: PowerShell 7 or Windows PowerShell on Windows; on Linux `pwsh` is offered when installed, with a guided `apt-get install powershell` when it is not.
- **Kali Linux on WSL** (Windows): a step-by-step setup that installs WSL and Kali, then lets you pick NAT, mirrored, bridged or a static IP; it only edits `%UserProfile%\.wslconfig` (after a backup).
- **Done notifications (dev/v4)**: a job that ran at least 30 seconds (5 seconds to 24 hours, your choice) while its tab was hidden says it finished or failed, in the app and, if you want, as an OS notification. A cancelled or killed job stays quiet.
- **Session tags (dev/v4)**: tag a session **Local**, **Lab** or **Client** and its frame takes a tint, so a client session is easy to tell apart.
- **Live cast (dev/v4)**: when a job of nmap, masscan, nuclei, ffuf, httpx, naabu, subfinder, amass, assetfinder, dnsx, dnsrecon or asnmap ends, its result goes into the profile of the job. Each tool is **Review** (default), **Apply** or **Off**. The result file named with `-oX`, `-oA`, `-oJ`, `-o` or `--output` is read even after `sudo` or `proxychains`; LOYA reads only a regular file (never a link) of at most 8 MiB that was written after the job started, and parses the screen output when there is none. Out of scope items are left out and credentials keep no secret. The profile's **Incoming** strip offers Undo.
- **SSH connections (dev/v4)**: save up to 200 connections with host, port, user, key, jump host, options, project and target. Passwords and key passphrases are kept only in the OS keyring; with no keyring nothing is saved and ssh asks each time. **Connect** checks the scope first and goes through the project's pivot when it has one, a saved password is typed only when ssh asks for it, and **Test** runs ssh in batch mode and never sends a secret. Profiles have **Connect over SSH**. There is no MCP tool for SSH.
- **Clear output (dev/v4)** keeps the prompt line, in the main terminal and the mini terminal.

<details>
<summary><b>Terminal sessions and split view</b></summary>

- **Named sessions** - double-click a tab (or a pane header), or right-click it and pick Rename. Default names are short (`PS1`, `PS2`, `CMD1`, `ZSH1`) until you rename a session.
- **Split layouts** - the layout button next to Clear offers Single, Side by side, Stacked, One on top with two below, Two left with one right, and a 2x2 grid. Each pane shows one session and sizes its own pty (`stty size` matches the pane); drag the bars between panes to resize, double-click a bar to even it out, drag a tab onto a pane to show it there. Right-click a pane header for **Close this side**: the other panes take its space and its session stays open in the session list. With several panes a new session asks which side to use (press its number, use the arrows and Enter, or click; Escape opens nothing). The focused pane has the accent ring and gets the keyboard, search and command suggestions. Alt+Arrow moves between panes. The layout, bar positions and which session sits in which pane are remembered and come back (as fresh shells in the same folders) the next time the panel opens.
- **Saved sessions** - the folder button next to Clear opens the Sessions drawer. "Save current..." stores a name, shell or profile, working directory, optional startup commands and, if you tick it, the current output. Opening one starts a new shell there, runs the startup commands and shows the saved output greyed above a divider. Rename, edit and delete from the row menu.
- **Recently closed** - the last 10 closed sessions are kept (this run and across restarts) with their folder and last 32 KB of output, secrets redacted; untick "Keep output" to store none. Reopen, or press Ctrl+Shift+T, starts a fresh shell with the same name and folder and shows the old output as history - a closed process itself cannot be brought back.
- Saved, closed and layout data live in `Data/terminal_sessions.json`; the new shortcuts can be rebound in Settings -> Extensions with the other terminal shortcuts.
- **Jobs** - a command in a session is a job with its output, exit code and folder. In CMD the code comes from `%ERRORLEVEL%` and the text of your command is never changed. Where CMD cannot tell the code (open quotes, some `for` and `if` lines, very long lines) the job gets no end marker. A job without a result stays Running until a CMD or Linux shell is idle at its own prompt and LOYA can tell that nothing runs; then it ends as **no exit code**.

</details>

<details>
<summary><b>Shells, PowerShell and Kali Linux on WSL</b></summary>

- **Names** - the session list shows PowerShell, CMD, Bash, Zsh, Kali Linux and so on (PowerShell 7 when both PowerShells are installed), and Claude Code and Codex when they can be opened.
- **Default shell** - Settings -> Extensions -> Terminal Shells. "Automatic" (the default) is PowerShell 7 (`pwsh`) when it is installed, otherwise Windows PowerShell, on Windows, and your login shell on Linux. An explicit choice is kept even while that shell is missing and is used again when it comes back. Right-click the terminal's **+** button to start one session with another shell.
- **Linux: PowerShell** - when `pwsh` is on PATH the new-session menu offers "PowerShell" (bash and zsh are offered too when installed). Without it the menu shows "PowerShell (not installed) - Install...": after a confirmation it opens a terminal session that runs `sudo sh -c 'apt-get update && apt-get install -y powershell'` (Kali packages PowerShell in its own repository; you type your sudo password in the session), then refreshes the shell list. LOYA answers PowerShell's cursor-position query and shows each typed line once.
- **Windows: Kali Linux on WSL** - Settings -> Extensions -> Kali Linux on WSL. Turning it on asks you to acknowledge two notes (also behind the red "!" next to the setup / Update button): WSL network settings apply to every WSL distro, and applying a change restarts WSL. The step-by-step setup only runs when you start it: install WSL (`wsl.exe --install --no-distribution`, one UAC prompt; the setup resumes after the restart Windows may need), install Kali (`wsl.exe --install -d kali-linux` in a terminal session, optionally `--web-download`), create your Kali user in that session, choose the network, then check the IP, a gateway ping and a DNS lookup. Afterwards "Kali Linux" appears in the new-session menu.
- **Network modes** - "Default (NAT)", "Same IP as this computer" (`networkingMode=mirrored`, Windows 11 22H2 build 22621.2359 or newer), "Separate device on the network" (`networkingMode=bridged` with an existing **external** Hyper-V switch) and "Custom IP" (bridged, `dhcp=false`, and a static IP, mask or prefix, gateway, DNS and optional MAC set inside Kali at boot). Options that cannot work on this computer are greyed out with the reason (for example Windows Home has no Hyper-V). LOYA changes WSL settings only: it merges the networking lines into `%UserProfile%\.wslconfig` after a timestamped backup, keeps every other line, and never creates virtual switches or changes the host's network adapters. Change the mode later with the Update button; "Restore previous .wslconfig", "Restart WSL" and "Remove Kali setup" (which deletes the distro only if you tick the box and type its name) are next to it. Every change is validated, shown before it runs, audit-logged, and refused while the app is locked.

</details>

<details>
<summary><b>Commands, Mini Window and tables</b></summary>

**Commands**
- Standalone commands and commands linked from notes
- A click (or Enter) opens the command in a centred card: its data in two columns, below it the command with its buttons (copy, copy raw, run, type without running, run against targets), the description, the tags, the notes that use it and its last runs. Settings > Extensions can make a click run the command, type it, or ask
- Ctrl+click runs, Shift+click types it without running, Alt+click copies the stored text, a double click edits and a middle click runs in a new session
- Editing a note-linked command warns when it is used in notes and updates the related notes after save

**Command form** (notes, reports and Commands)
- Elements are green, ignored ones grey. Below the command are a chip per element with its value for the live target (secrets hidden), and **Runs on** the live target with the command as it will run
- Right click an element: **Ignore - Not element**, ignore all of that name, **Set value for the live target**, **Find in Targets**. On an ignored one: **Use as element**. Select `{ ... }` and right click for **Element**; when it cannot be one, the entry says why. `Shift+F10` opens the menu at the caret, and Undo takes each action back
- `{` offers the known elements, `Ctrl+Enter` saves, Esc with changes asks before it closes, and so does going to another note or page. Locking LOYA closes the form and its text is back after the unlock
- Marks come only from the menu, and from a copy made in a LOYA form or with Copy raw; text typed or pasted from outside is text
- When the same command was changed somewhere else meanwhile (for example by the AI), saving asks which version to keep

**Fill for live target (formerly Quick Run)**
- A toggle in the Commands toolbar: rows show the command filled in, and Copy copies what is shown
- Run and Copy on every row, with Favorites and sort controls
- Old Quick Run links, shortcuts and dashboard cards open Commands

**Mini Window**
- Small command, target, Quick Space and terminal workspace
- The Terminal tab uses the same sessions and jobs as the main window: type a command, stop it, or open the session in the main window. A full screen program (vim, htop) needs the main window, and elevated sessions are not listed here
- Run on every command, with the same confirmation settings as Commands
- Quitting from the Mini Window while tasks run opens the main window with the **Tasks are still running** card
- Quick Space supports autosave, manual save, and theme-matched controls

**Tables**
- Commands, Profiles, Elements, Loot and CVE News show pages of 10, 20, 50 or 100 rows (remembered for each list) with first, previous, a page number, next and last
- The Commands table supports sortable columns: click any column header to sort ascending, click again to sort descending. Action columns (favorite, delete) are not sortable and keep their position. Notes uses a groups tree + list, not a sortable data table.

</details>

### Tools

The **Tools** page (bottom nav, after Targets) keeps your Kali tools in one place and starts them with a click, a hot key or `@alias` in the terminal.

<p align="center"><a href="Docs/screenshots/tools.png"><img src="Docs/screenshots/tools.png" alt="Tools page with favourite tools, a hot key, installed and missing tools by category" width="900"></a></p>

- **40 built-in tools** in Recon, Web, Passwords, Wireless, Exploitation, Sniffing, Forensics and Reporting (Nmap, Burp Suite, ffuf, sqlmap, Hydra, hashcat, Metasploit, NetExec, Wireshark, Responder and more), plus **My tools** for your own. Each card shows its alias, hot key, kind (CLI or GUI), whether it is installed and whether it needs root.
- **Detect installed tools** asks Kali which binaries exist and lists the tools of the Kali menu that are not in your library yet, so you can add them in one step. A tool that is not installed shows the `sudo apt install <package>` command to copy or type into a Kali terminal; LOYA never installs anything itself.
- **Add tool**, edit, duplicate, favourite, hide a built-in (bring it back with **Show hidden built-in tools**) or delete your own (Recycle Bin). **Reset to default** undoes your changes to a built-in and keeps its favourite and hot key. Search covers name, alias, binary, description and category; filters for kind, installed and favourites.
- **Arguments** are a template with elements, for example `-sV -Pn {IPv4}` for Nmap or `dir -u {URL} -w {Wordlist}` for Gobuster. They are filled from the live profile through the value picker, like any command.
- **CLI tools** open in a new terminal tab in the right shell and run through the usual run confirmation (Settings: **Ask before running** Always, Only risky commands or never). Interactive ones (msfconsole, Recon-ng, airodump-ng, bettercap) open in full terminal mode. A tool that needs root gets `sudo` in front of its line, and you type the password in the terminal.
- **GUI tools** (Burp Suite, ZAP, Wireshark, Ghidra, Maltego, CherryTree) start as their own window from an argument list, never through a shell string. They keep running when LOYA closes. A GUI tool that needs root starts as root only after you confirm (through `pkexec` on Linux, `wsl.exe -u root` on Windows); without that LOYA offers to type `sudo <tool>` into a Kali terminal for you.
- **WSL distro** (Windows): a Kali tool runs in `kali-linux` unless you pick another installed distro in the tool.
- **Tool output into a profile**: a tool with an integration (nmap today) has **Import output into a profile** on its card. Paste the output or pick the file, choose the profile, and the usual import preview shows what lands where. Integrations ship with LOYA only; nothing is loaded from your data folder or the network. The contract for new ones is [`Cores/Services/tools/integrations/CONTRACT.md`](Cores/Services/tools/integrations/CONTRACT.md).
- **Mini Window**: a Tools tab with your favourites and search, and `@alias` in its terminal.
- The library (your tools, changes to built-ins, hot keys and the last detection) is `Data/tools.json`, encrypted at rest with the other stores. **Export tools...** and **Import tools...** move it between machines as a `.loyatools` file. Export my work leaves it out because it holds paths of this machine.
- AI and MCP cannot list or start tools.

<details>
<summary><b>Hot keys and @alias</b></summary>

- **Hot keys** work inside the LOYA window only. Set one in the tool's card (**Set hot key**): press the combination, Backspace clears it, Escape cancels. A combination needs Ctrl or Alt (F1 to F12 work alone). Keys the app, the terminal shortcuts, the shortcut sheet or another tool already use are refused, and so are F1, F5, F11, F12, Ctrl+K, Ctrl+P, Ctrl+Shift+P and Alt+F4. Ctrl+Alt+letter warns that it types a character on AltGr keyboard layouts, and plain Alt+letter warns that pages may use it: Alt+Shift+letter or Ctrl+Alt+Shift+letter is safer. Hot keys do nothing while a card or dialog is open, while the app is locked, or while a full terminal tab has the focus. **Tool hot keys** in the page settings turns them all off. The shortcut sheet lists every assigned one under Tools.
- **On a card**: Enter launches, F2 edits, Space toggles the favourite, a double click edits.
- **Command palette**: "Go to Tools", "Tools: Detect installed tools", "Tools: Add a tool", and "Launch <name>" for every tool.
- **`@alias` in the terminal**: type `@nmap` and press Enter to run Nmap with its stored arguments, or `@nmap -sV -p- {IPv4}` to replace them for this run. `@` alone, or `@` and the first letters, lists the tools (favourites first); Tab or Right takes one and selects its placeholders. A CLI tool runs in the current tab when the shell fits (any Bash or Zsh tab on Linux, the Kali tab on Windows) and nothing else runs there, else in a new tab. A GUI tool starts its window and prints a line in the tab. The typed `@...` line goes into the history, so Up brings it back.
- `@` expands when you type the line and press Enter yourself, and in the steps of an Action Chain you wrote (a step `@nmap -sV {IPv4}` runs Nmap with those arguments). Text pasted and run, steps an AI wrote, AI, MCP and Commands never expand it. Lines that are shell syntax stay untouched: PowerShell `@(...)`, `@{...}`, `@'...'@`, CMD `@echo off`. Start a line with `@@` to send a literal `@` (`@@name` is sent as `@name`), for example for PowerShell splatting when a tool alias has the same name.
- Aliases are lowercase letters, digits, `.`, `_` and `-`, up to 32 characters, unique, and not one of `echo`, `rem`, `set`, `call`, `if`, `for`, `goto`, `cls`, `exit`, `cd`, `start`, `help`, `loya`, `tools`, `all`.

</details>

<details>
<summary><b>Where tools run: Linux, Kali on WSL, WSLg</b></summary>

- **Linux**: tools run on this machine. CLI tools use your login shell. GUI tools need a desktop session (`DISPLAY` or `WAYLAND_DISPLAY`); started from a session without one, the page shows "GUI apps: no display". Detect checks the binaries with `command -v` and reads the Kali menu (`/usr/share/applications/kali-*.desktop`).
- **Windows with Kali on WSL**: Kali tools run in the `kali-linux` WSL distro, CLI tools in a Kali Linux terminal tab. Set Kali up first in Settings > Extensions > Kali Linux on WSL. GUI tools need WSLg (Windows 11 with WSL 2): LOYA starts them with `wsl.exe -d kali-linux --exec`, so no shell parses the arguments. The chip **GUI apps ready** or **GUI apps: need WSLg** shows the result of the first check; when it fails, run `wsl --update`.
- **Windows without Kali**: the page shows "Kali tools need Kali Linux on WSL." with **Open Kali Linux on WSL settings**, and each Kali tool explains why it cannot start. Your own Windows programs (`.exe` only for GUI tools) still work.
- A GUI tool that closes within about a second with an error offers **Open in terminal**, which runs it as a CLI line so you see why.

</details>

### Projects

The **Projects** page (bottom nav, right before Chains) gathers one client engagement: its target profiles, reports, notes, chains, saved terminal sessions and evidence. Nothing moves: every item stays in its own tab, and archiving or deleting a project never touches a linked item.

<p align="center"><a href="Docs/screenshots/projects.png"><img src="Docs/screenshots/projects.png" alt="Project overview with its targets, report, findings by severity, open tasks, notes and loot" width="900"></a></p>

- A project has a name, client, code (a PO or SOW reference), status (Planned, Active, On hold, Done), colour, start and end date, a **scope reminder**, description, contacts, tasks and a timeline. It lives in the workspace that was active when you made it; projects of other workspaces are listed in a folded group.
- **Overview** shows the targets with their engagement status, the default report with its findings by severity, recent runs, open tasks, notes (linked directly or through a target), open bound terminal tabs, and Loot and evidence counts. **Items** lists every link (a deleted or archived item stays greyed with Not found or Archived), **Timeline** merges milestones, status changes, runs and evidence, and **Details** edits the fields.
- **Terminal binding**: bind a tab from its menu (**Bind to project...**) or open one from the project page. In a bound tab `{Element}` values fill from the project's target instead of the live one, the scope reminder shows before a run, runs and recordings carry the project, and **Save for report** goes to the project's report. Unbound tabs work as before.
- **Reports**: the New report dialog picks a project and its targets, **Fill from profile** copies client, dates and scope from the profile, `{{project.name}}`, `{{project.testing_window}}` (first and last activity), `{{project.hours}}` and `{{profile.company.legal_name}}` style placeholders fill at export, and a project report lists the project's runs and evidence.
- **Export and import** a project as a `.loyaproject` file, links only or with its reports, profiles (no secrets) and notes. Projects are stored in the encrypted database, in the Archive and the Recycle Bin like other items. An archived project is read only.
- AI and MCP can read and edit projects (Settings > AI > Roles > Projects); deleting is off by default. Binding terminal tabs, moving a project and project export and import stay with you.
- Notes and the Profiles list show small project chips; a click opens the project.
- **Close out engagement...** (project menu): a cleanup checklist collected from Loot, terminal history and notes (accounts, services, uploads and scheduled tasks you left on client systems), pause the project's schedules, mark the reports Final, sign the evidence manifest, plan the OSINT retention, archive the project and save a Markdown record.
- **Pivot** tab: send the project's terminal commands, chain commands, chain HTTP nodes and tools through a SOCKS5, SOCKS4 or HTTP proxy or a proxychains config. It fails closed (a pivot that cannot be used stops the run), the project header shows a badge and each terminal pane a chip. The proxy password stays in the OS keyring.

<details>
<summary><b>Checklists, time, activity, per project values and moving a project</b></summary>

- **Checklists**: built-in templates for External network, Internal network, Web application, Active Directory, Wireless and Retest work, 25 to 32 tasks each in phases (Pre engagement, Recon, Scanning, Exploitation, Post exploitation, Reporting, Clean up), with methodology references (PTES, NIST SP 800-115, OWASP WSTG, OSSTMM, MITRE ATT&CK) and due dates counted from the project start or end. Apply one from the Tasks area: a preview lets you untick tasks, and tasks already added from the same template are skipped. A project made with a report template gets the matching checklist offered. **Save these tasks as a template** makes your own. Tasks are grouped by phase with progress per phase.
- **Time**: a timer in the project header (starting one stops any other), manual entries, and **Suggest from activity**, which groups the runs and events of each day into sessions (gaps under 30 minutes) for you to confirm. Totals per day and week, CSV export. Entries carry an operator name (Operator by default).
- **Activity**: one time ordered log of the project's events, terminal jobs, command runs, chain runs, evidence, scope overrides, time entries, scheduled runs and sync imports, with filters by day and kind, and CSV or Markdown export. Commands show as stored, with `{Element}` placeholders, never with filled secrets.
- **Elements**: a value per element for this project, for example a `{User_Agent}` per client. In a run with the project it is the preselected candidate. Secret elements are masked with a reveal per row. AI can set values, but never for a secret element.
- **Move to workspace...** (project menu): a preview lists what does not come along (target links, the default target, saved session bindings, notes linked only through those targets, Loot that stays with its profiles, schedules that pause). **Copy the linked profiles into the new workspace** keeps the links. When anything is dropped you type the project name to confirm. Scope, tasks, time, element values and tags move with the project.
- **Done**: setting a project to Done offers to mark its reports Final, stop the timer and pause its schedules. Nothing is locked.
- Other tabs of a project: **Scope**, **Graph**, **Schedules** and **Team sync** (see the sections below).

</details>

### Monitoring

Watch a target between test days. Full guide: [Docs/MONITORING.md](Docs/MONITORING.md).
- **Schedule trigger**: add it to a chain diagram next to Start, then **New schedule** in its inspector. The approval covers the whole diagram, so any change needs a new one; a reminder comes 3 days before it expires.
- **Compare / Diff**: compares a value with the node's last real run (ports `changed`, `same`, `first`) by lines, items, fields or entities, for example "3 new subdomains, 1 removed port". **Forget baseline** starts over.
- **Demos**: Nightly port watch, Subdomain watch, Web header watch and OSINT domain watch.
- **What changed**: OSINT history, Diff results, scheduled run logs and profile ports in one feed, on a project's **Changes** tab, in a dialog and on the Dashboard.
- **Expiry alerts**: certificates and domains of your profiles 30, 7 and 1 days before they expire.
- **Alert channels**: Settings > Extensions > **Channels** sends scheduled run results to your own ntfy, Gotify or Matrix server. Off by default, counts only unless you choose names, tokens in the OS keyring.

### Scope guard

Every run is checked against the scope of its project before it starts, or against the **Scope and authorization** section of its profile when there is no project. A project's scope is its own rules and test windows, plus the scope section of every linked profile, plus the project start and end dates.
- **Projects > Scope**: include and exclude rules (IP, CIDR, range, domain, URL, host), test windows (days, start and end time, time zone, valid from and to), enforcement **Off**, **Warn** (the default) or **Block**, and a **Test a command** box. Settings > Extensions > **Scope checks** sets the default enforcement and whether typed lines are checked in every tab.
- Hosts are read from the filled command: IPv4 and IPv6, CIDRs, ranges such as `10.0.0.1-50`, host names, URLs and `host:port`. File paths, wordlists, output files and your secret values are skipped. Exclusions win; a CIDR in a command must lie fully inside an included range. No DNS lookup is ever made.
- Checked: Commands, the value picker, typed lines in a tab bound to a project (and in every tab when you turn it on), Action Chains, Run against targets, batches, diagrams (each command node again at run time), Tools, the Mini Window, AI runs and scheduled runs. Full terminal mode tabs are not checked.
- **Warn**: the confirm lists the hosts out of scope or the closed window, and **Run anyway** takes an optional reason. Every override is logged in the project activity and the audit log, with hosts and a fingerprint, never the command text. **Block**: the run is refused and the dialog offers **Open scope**.
- The AI can never override. An AI run with an out of scope host always asks, also in auto approval mode, and a blocked one fails. Scheduled runs skip out of scope targets.
- No rules and no windows means no check.

### Tags

One set of tags for notes, commands, findings, profiles, projects, reports, chains and Loot.
- Chips and a tag filter in the Notes list, Commands, the Profiles list, Projects, Reporting, Chains and Loot. A click on a chip opens **Tagged: name** with every item of every kind, grouped by kind. `#tag` in the command palette does the same.
- Settings > Tags renames, merges and deletes a tag across every kind in one step, with a preview of the counts per kind, and sets its colour and description.
- Tags are labels, never secrets. Loot tags show without revealing the Loot.

### Host graph

**Graph** in Targets > **Workspace data** (the workspace) and on the project page (the project's profiles). The graph of one target is the **Graph** view of its **OSINT** tab, joined with the OSINT entities. Hosts, their services, credentials (user and kind, never the secret), findings, segments and domains as a graph drawn locally in SVG.

<p align="center"><a href="Docs/screenshots/host-graph.png"><img src="Docs/screenshots/host-graph.png" alt="Host graph of a project with hosts, owned hosts, credentials that work on them, findings, segments and a domain" width="900"></a></p>

- Edges: host has service, finding affects host, credential found on host, credential works on host (from the reuse matrix), host in segment, host in domain. Hosts from host records and port addresses are merged by IP and name.
- **Attack paths**: pick a start (a credential, a host or "anything we own", the hosts with an admin check or a Compromised status) and an end, and the shortest paths are listed as steps.
- Pan, zoom, drag, pin, focus a node, filter by kind and severity, search, and the arrow keys move between neighbours. Above 600 nodes hosts cluster by /24; the cap is 2000 nodes.
- Export as SVG or PNG, or **Add to report** as a figure. Pinned positions last while LOYA runs.

### Credential reuse matrix

**Reuse** inside a profile (its credentials and where they were tried, plus other credentials tried on it) and in Targets > **Workspace data** (every profile): rows are credentials (user, kind, hash type, masked secret), columns are hosts grouped by profile (optionally per service), and each cell shows the latest result you recorded: Works, Works as admin, Failed, Locked out, Expired, Disabled, Error or Unknown.
- Add or edit a check from a cell, or **Mark tested** for a selection. A credential's detail lists its checks.
- Filters: project, profile, service, only successes, only credentials that work on 2 or more hosts. Large matrices load 60 rows at a time with a sticky header and keyboard moves between cells.
- **Add to report** writes a table of user, hosts where it worked, service and admin flag. No secret ever goes into the matrix, the report or MCP output.
- Deleting a Loot item sends its checks to the Recycle Bin with it.

### Scheduled runs

Run an Action Chain, a diagram or a rescan (a saved command that writes a scan file, for example nmap with `-oX {Output_File}`) for one or more profiles, optionally in a project.
- **Chains > Schedules**, **Schedule...** on a chain row, or the project's **Schedules** tab. Once, every N hours (at least 15 minutes), daily, or weekly on chosen days.
- Saving shows what the schedule will run and its risks (destructive commands, unsafe values, out of scope hosts, secrets used, noise) and stores your approval. A chain changed later needs a new approval; approvals expire after 30 days. A risky schedule needs its name typed.
- Runs only while LOYA is open and unlocked, one run per schedule and at most 2 at once. Test windows are respected, out of scope targets are skipped, never overridden. A run missed while LOYA was closed is logged, and runs once at the next start when **Catch up** is on and it is less than 2 hours late.
- A rescan imports its scan file into the profile and reports new, closed and changed ports.
- Settings > Extensions > **Scheduled runs** is the master switch (off by default), with Catch up and the number of runs at once. Scheduled runs show in the Jobs drawer and the audit log like any run. AI can list schedules, never create, approve or start one.

### Team sync

Share one project with your team, local first and opt in. LOYA NG runs no service and contacts no server: each install writes encrypted bundles into a folder you choose (a network share, a Syncthing or Nextcloud folder, a USB stick) or into a git working copy you own, where **Sync now** runs your own git (pull --ff-only, commit, push) and never stores git credentials.
- Needs encryption at rest. Start from a project's **Team sync** tab; the others join from Settings > Import & Export > **Team sync**, with the team passphrase (12 characters or more) you share out of band.
- Shared: project fields, tasks, timeline, links, linked profiles, notes and reports, scope, tags, time entries and non secret element values. Loot and secret element values only when both sides opt in (type SHARE SECRETS). Never: Secrets, audit, settings, AI keys, schedules, evidence images, terminal sessions.
- Conflicts: when both sides changed the same item, the Conflicts list offers Keep mine, Take theirs, Merge (profiles section by section, other items field by field) and, for notes, Keep both.
- Devices can be removed; change the passphrase afterwards so a removed device cannot read new bundles. Leaving keeps the project.
- Turning Loot or secret values on later applies to new changes; to get older ones, leave and join again with the opt in.
- How the bundles are protected: [Docs/SECURITY-AUDIT.md](Docs/SECURITY-AUDIT.md#23-300-security-review-2026-12-03).

### Team chat

Chat with your team on the same local network, for a real pentest or a CTF. Paired LOYA installs talk to each other directly: no server, no account, no internet. Rooms per project (the project's **Team chat** tab), your own rooms and direct messages, with replies, search, unread badges, an offline queue, shares and file transfers.

<p align="center"><a href="Docs/screenshots/team-chat.png"><img src="Docs/screenshots/team-chat.png" alt="Team chat drawer on a project room with a profile share, received files and a queued message, demo data" width="900"></a></p>

- **Turn it on:** off by default. Settings > **Team chat**, the tab after Security (needs encryption at rest; **Open encryption settings** takes you to the Protection choice). Pick the address it listens on, the chat port (47820 by default; pairing uses the port plus 1, 47821) and whether discovery is on, then click **Turn on** and read what it opens. A line shows what it is doing while it starts.
- **The chat button is always there:** while Team chat is off, it opens an offline view that says so and links to the settings.
- **Rooms column:** **Find or create a room** at the top filters your rooms by name, and **Create new room** comes filled with the name you typed. The **New** menu has Room, Direct message and Pair a device, and each section shows its count. With nothing set up yet, it offers Pair a device and New room. The create form lists every active paired device with its label, short fingerprint and whether it is online; an offline device gets the room later through the outbox.
- **Direct messages and Invite:** the Direct message dialog has **Pair a device**, shown first when nothing is paired. **Invite** in a direct chat's header lists the rooms you own that this person is not in yet, plus **New room with** them. It is the same owner signed member change as in the room settings, and a line such as "You added Lee to # room" shows in the room and the direct chat on your device only.
- **Pair a device:** once per teammate. Both screens show the same 8 digit code; click **Codes match** only when every digit is equal. Compare side by side or over the phone, never through the chat.
- **Share:** profiles, notes, commands, chains, findings and Loot go into the room as an offer. Nothing is imported until the receiver opens **Preview import** and applies it. Files need **Accept**; LOYA never opens or runs them.
- **Drop or paste a file:** drag files or images onto the open room, in the sidebar or the full tab, or press Ctrl+V on a screenshot in the message box (it is sent as a PNG; pasted text works as before). A room must be open and Team chat on, otherwise the overlay says why and nothing happens.
- **Nothing goes before Send:** a card shows the room in bold, every file name and size and a preview of images. Folders and files over the size limit get a line saying why. The receiver still has to click **Accept**.
- **Panic:** Ctrl+Shift+F12, or the button in the drawer and the card, closes every port and session at once and turns Team chat off.
- **Sidebar or full tab:** **Open Team chat as** in the card picks a drawer on the right or a full page that fills the window like the other tabs. The chat button stays between AI Assistant and Terminal in both: round for the drawer, a labeled **Chat** tab button for the page. Ctrl+Shift+O or the button in the chat header switches; the open room and your unsent text stay.
- **History:** **Delete old chat history automatically** is on by default and removes messages, with their files and shares, older than 90 days. Pick any number of hours or days (1 hour to 3650 days) or turn it off. It only deletes from this device; the others keep their own copy.

How it is protected:

- TLS 1.3 only at security level 3, with AES-256-GCM, ChaCha20-Poly1305 or AES-128-GCM, checked again after every handshake. No session tickets, no resumption, no key log. The hybrid post quantum key exchange X25519MLKEM768 is used when OpenSSL offers it.
- Pinned Ed25519 device certificates on both sides: only paired devices get a session.
- An end to end layer inside TLS: X25519 and HKDF give fresh AES-256-GCM keys per session, with frame counters, rekeying and replay protection.
- Pairing by an 8 digit code with a commitment, so a device in the middle cannot pick the code.
- It binds to one private or link local address, never to all interfaces. VPN, tunnel and CGNAT adapters need a typed confirm, and only the same subnet is accepted by default. Beacons between paired devices carry no name or identity.
- History, shares and received files stay in the encrypted database. Loot and secret values travel only when you and every member of the room allowed them. The AI sees counts and times only.
- LOYA never changes your firewall. **Firewall help** shows rules for Windows and Linux to copy.
- Not covered: a paired device that is compromised, who talks to whom and when on the LAN, and your OS firewall. Details: [Docs/SECURITY-AUDIT.md](Docs/SECURITY-AUDIT.md#team-chat).

### Search and notifications

- **Search** (the search box in the title bar) finds notes, commands, profiles and their records, projects, reports, findings, chains, tools and Loot names, never a secret, from an index that is rebuilt when a store changes.
- **Reminders**: project start and end dates and task due dates remind in the app and as an OS notification, once per date.
- **Toasts** show at the top of the window for 2.5 seconds (errors for 5). Hovering keeps one open, but never for more than 12 seconds, and every toast has an X.
- **Notification panel**: unread notifications have a full frame.
- **Long jobs**: Settings > Backup > **Job Notifications** tells you when a terminal job or chain that ran longer than a threshold (120 seconds by default) ends, fails or is stopped. The OS notification only shows while LOYA is not focused. Secrets never reach a notification.
- Scheduled runs and their rescans notify the same way.
- **Expiry**: certificates and domains in your profiles remind 30, 7 and 1 days before they expire, and schedule approvals 3 days before.
- **Workspace health** (Dashboard card): encryption, app lock, the last backup, disk space, database integrity, scheduled runs, held OSINT items, the Recycle Bin, MCP and team chat exposure and updates, with the problems first.
- **Quick capture**: Settings > Extensions > **Quick capture hotkey** (off by default, Ctrl+Alt+K) opens a small box from anywhere on Windows and Linux X11 to save a note, the clipboard or a screenshot into the current project's Inbox note or evidence.

### Diagnostics

For exits without an error message, mostly on Linux.
- Each start writes one line with the app, Python, OS, pywebview, GTK and WebKitGTK (or WebView2) versions, the session type, desktop, monitors and scale, and memory, to `Logs/app_output.log`. Only these fields: no environment dump, no command lines, no terminal output.
- A marker in `Logs/exit_trace.json` is updated every 60 seconds. When LOYA ended without a clean exit, the next start writes an entry to `Logs/exit_trace.log` with the last heartbeat, the tail of `crash.log`, the last GTK messages and, when readable without sudo, kernel out of memory lines.
- GTK and WebKit warnings go to `Logs/gtk_messages.log` (at most 200 lines per run). A crash of the page process is logged with its reason.
- Settings > Update > **Diagnostics** shows the last start record and the last unexplained exit, with **Copy diagnostics** (home folder replaced by `~`, known secrets removed) and **Open logs folder**.
- `python RunLOYA.py --diagnostics` prints the same report for a bug report.

### Chains: automation studio and Run History

- **Action Chains**: an ordered list of saved commands run as one chain against the live target, each step its own process with a real exit code; **Stop** or **Continue** on failure.
- Every chain has a **`/caller`** (for example `/web-quick`) you can type in the terminal or the AI panel.
- **Chain Diagrams**: turn a chain into a flow on a canvas that branches on what it finds: Command, Script (Python / Bash / PowerShell), Decision (no-code rule builder), Parse (regex, nmap, JSON...), For each, Wait, **Approval**, Output (note, finding, evidence), Sub-chain and End nodes.
- A run always starts with a confirmation that shows every command with its values filled in; destructive commands are flagged, **Dry run** executes nothing, and runs have time and loop limits.
- Scripts run in a throw-away directory with a clean environment; on Linux they are sandboxed with bubblewrap when it is available.
- **Run History**: every run of every chain with status, duration, node counts, trigger and target; search and filters, a per-node timeline and the full log, and export / import of chains and runs as a bundle (imported chains must be reviewed before they run).
- AI-made and imported chains are marked for review and need an explicit "I reviewed this chain" before their first run.
- **Schedule trigger**, **Compare / Diff**, **Parse scan** (all 41 import formats) and **Add to profile** nodes turn a diagram into a watch, see [Monitoring](#monitoring). **Start step by step** runs a manual run one node at a time with **Step**, **Continue** and **Run to**.
- **Make chain from history** (terminal header): pick commands you already ran; values of the target turn back into `{Element}` placeholders and secrets are removed.

<details>
<summary><b>Action Chains: full reference</b></summary>

- **Action Chains** (formerly "Playbooks"; their own **Chains** tab in the bottom nav, first after the AI Assistant, Terminal and Projects buttons): an ordered list of saved commands run as one sequential chain. Placeholders are filled from the live target; each step runs as its own process with a real exit code and its own output; on failure you choose per run to **Stop** (later steps are marked skipped) or **Continue**. Progress and cancel live under one chain header in the terminal's Jobs drawer. Steps run in the background, so use them for commands that don't need typed input.
  - **Callers**: every chain has a caller such as `/web-quick` (suggested from the name, editable in the chain view; lowercase letters, digits, `-` and `_`, up to 32 characters, unique, and never one of the AI panel's built-in commands). Type `/` at the start of the terminal line or in the AI input to see the chains; pick one, or type the exact `/caller` and press Enter, to run it. Anything else that starts with `/` (for example `/usr/bin/id`) still goes to the shell.
  - **Pre-run checks**: the value picker card opens when an element has several values for the chosen profile, when one is missing, or when you use **Run with values...** (or Shift+click on **Run All**). With no live profile the card opens with an empty profile choice and Run stays off until you pick one. Missing elements are listed in the card with the steps that use them: type a value, use **Fill on profile**, or run anyway (the chain stops before the first step that needs a missing value; that step and the rest are marked skipped with the reason). One multi element can be set to **Each**, which runs every step once per value.
  - **Live progress**: while a chain runs, a progress card shows every step as pending, running, done (exit code and duration), failed or skipped (with the reason), plus an overall bar, elapsed time and Cancel; click a step to see its output. The card appears where you started the chain (terminal panel, the chain's view on Chains, or a floating card for the AI panel); a finished card's **Open chain** link jumps to that chain on the Chains page and reads the same job records as the Jobs drawer.
- The Chains page lists every chain with its `/caller` and step count, with a search box (name or caller) and **New Action Chain** in the toolbar. Open a chain to add, reorder or remove steps, edit its caller, **Run All**, walk it with **Start Step-Through** (copy or run each step and the highlight moves on), or delete it. The command palette has *Go to Chains* and *New Action Chain*; the Dashboard's *Action Chains* quick action opens the page.

</details>

<details>
<summary><b>Chain Diagrams (attack-flow automation): full reference</b></summary>

An Action Chain can also be a **diagram**: boxes joined by arrows on a canvas, so a chain can branch on what it finds instead of only running top to bottom ("ping the target; if it answers run nmap; if 80 or 443 is open enumerate the web server; otherwise tell me"). A linear chain opens as a straight-line diagram; saving it as a diagram keeps its steps, and from then on the chain runs as the diagram everywhere: the **Run** button, its `/caller` in the terminal and the AI. **Revert to linear** drops the diagram and gives the step list back.

- **Nodes** (drag one from the palette on the left, connect an output port to the next node, click a node to edit it in the side panel):
  - **Start** - where the chain begins; every diagram has exactly one.
  - **Command** - one or more commands, picked from your Commands library or typed, run in sequence or in parallel. Ports: `success`, `fail`.
  - **Script** - a Python, Bash or PowerShell script that reads the previous output and picks a branch. Ports: the branch names you define, plus `error`.
  - **Decision** - chooses a path with no-code rules. Ports: one per branch, plus the else branch.
  - **Parse** - pulls values out of the previous output with a regex, a built-in parser (nmap, ping, lines, json, keyvalue, ips, urls) or a JSON path. Ports: `out`, `nomatch`.
  - **Set variable** - stores values in flow variables.
  - **For each** - repeats the `item` path once per item (open ports, lines, a JSON list), then continues on `done`.
  - **Wait** - pauses for a number of seconds.
  - **Approval** - stops and asks you before continuing. Ports: `approved`, `rejected`.
  - **Output** - appends to a note, drafts a finding, saves evidence or shows a notification.
  - **Sub-chain** - runs another chain and continues when it finishes (up to 3 levels deep).
  - **End** - stops the run as success or fail. **Comment** - a sticky note; never executed.
- **How data moves between nodes**:
  - `{IPv4}`, `{Port}`, `{URL}` and the other `{Placeholders}` are filled from the live target, exactly as in a linear chain.
  - `${...}` reads flow values: `${name}` (a variable), `${last.stdout}` / `${last.exit_code}` (the node just before), `${nodes.n2.stdout}` (any earlier node), `${item}` (inside a For each), `${target.ipv4}`. Inside a command line the value is quoted for the shell that runs it, so output from a scanned host cannot break out of the command. `${raw:name}` inserts a value unquoted; it only works for a variable a Set node filled with plain text, validation warns about it, and a chain that is AI-made or not yet reviewed cannot run while it uses one.
  - **The rule builder** (Decision node) needs no code: pick what to look at (exit code, output, a variable, parsed data, line count, match count, *port is open*, *host is up*), an operator (contains, equals, regex, greater than, is empty ...) and a value; combine rules with all/any; branches are tried top to bottom and the first match wins. A sentence preview shows what each rule means and a test box runs the rules against sample output.
  - **Scripts** get one JSON object on stdin (also in the file named by `LOYA_INPUT_FILE`): `{"input": <previous node's result>, "vars": {...}, "target": {...}, "item": ...}`. The last line a script prints must be one JSON object naming the branch to take and any variables to set:
    ```python
    import json, sys
    data = json.load(sys.stdin)
    alive = "ttl=" in (data["input"].get("stdout") or "").lower()
    print(json.dumps({"branch": "alive" if alive else "down", "vars": {"alive": alive}}))
    ```
    A script that exits non-zero, times out or cannot start leaves through its `error` port.
- **Running**: **Run** first shows what will happen - the live target, every command with its values filled in, the scripts, destructive or privileged commands highlighted, missing `{Placeholders}` (which block the run) - and nothing starts until you confirm. While it runs, nodes and the connections taken light up on the canvas, with a log, each node's output, **Pause** / **Resume** (between nodes) and **Stop** (kills the running process tree and skips the rest). An Approval node waits for **Approve** or **Reject**. **Dry run** walks every path without executing anything and lists the commands each node would run. **History** keeps earlier runs, and a finished run can be **re-run from a node**. Runs are bounded: a time limit for the whole run and per node, a cap on total node visits and on visits to a single node, and a cap on For each items - so a loop in a diagram cannot run forever.
- **Safety model**:
  - Nothing runs without your confirmation, in the app. A diagram with validation errors cannot run at all.
  - Destructive or privileged commands are flagged when you edit and again in the run confirmation.
  - A chain an AI made or changed, and a chain imported from a file, is marked **AI-made - review** / **Imported - review**. Its first run needs the extra "I reviewed this chain" tick (or **Mark as reviewed**); an unreviewed chain is also refused as a sub-chain of another chain.
  - Scripts are your own code running as your user, and the isolation has limits you should know. Every script runs as a separate process started from an argument list (never through a shell), in a throw-away work directory, with an environment built from scratch (no tokens or app paths inherited), a timeout, an output cap and a kill of the whole process tree on stop. **On Linux**, when bubblewrap (`bwrap`) is installed and usable, the script additionally sees the system read-only, the app's Data, Logs and Backups directories as empty, and has no network unless the node's **network** option is on (where the kernel allows it). **On Windows, and on Linux without a working bubblewrap, there is no OS sandbox**: the script can read and write whatever your account can, and reach the network. Review scripts as you would any script you are about to run.
  - Locking the app stops running chains, and no run can start while it is locked.
  - The audit log records diagram creation, edits, deletion, every run start and end, approvals, and each command a run executes.
- **AI**: AI Roles has its own entity, **Chain Diagrams** (Read, Add, Edit, Run; Run is shell-class, so it is Deny by default). Through MCP an agent can read a diagram (`chain_get`, `chain_templates`), write one (`chain_create`, `chain_update`), dry-run it (`chain_dry_run`) and, with the Run permission, start and follow a run (`chain_run`, `chain_run_status`, `chain_run_stop`). Whatever the permission level or session grants say, the first run of an unreviewed chain, and any run with a script, a destructive command or a sub-chain, waits for your approval in the app. In the AI panel, `/newchain <what it should do>` (or simply "create a chain that ...") has any chat model draw a diagram: the reply becomes a card with the chain's outline and validation result, and **Open in diagram editor** stores it as AI-made and opens it for review; if it is not valid the card lists the errors and offers **Ask the AI to fix it**. A chain an agent creates with its own tools shows the same card. No AI path can skip the confirmation.
- **Templates, import and export**: **Templates** has starter diagrams (host alive > port scan > web enumeration; SMB null session; a script decision demo). **Export** writes a chain as a `.loya-chain.json` file and **Import** reads one back as a new chain, flagged for review because it came from outside.
- **Script isolation**: **Settings > Extensions > Chain diagrams** decides what happens to Script nodes on a computer that cannot isolate them: **Sandboxed only** (a diagram with scripts does not run where there is no sandbox) or **Allow unsandboxed scripts** (they run with no isolation, as your user). The block also shows what was detected on this system (bubblewrap, or no sandbox). A single diagram can override it in its **Settings** (Use app setting / Sandboxed only / Allow unsandboxed); "Allow" is ignored for AI-made or unreviewed diagrams. The run confirmation warns in red when scripts will run unsandboxed, and when the policy blocks the run it says why and where to change it.
- **Network access for scripts**: each Script node has a **Network access** switch at the top of its panel, off by default. A sandboxed script has no network unless it is on; without a sandbox a script always has network access. The run confirmation lists every script with "network on" or "network off".
- **Run logs**: while a run is in progress the **Log** tab of the run panel follows the run's structured log. **Open logs** (in the run bar, and on every row of the run history) opens the log viewer: search with highlighted matches, a level filter (All / Errors / Warnings / Info), a node filter, **Group by node**, **Copy**, and **Export** as text or JSON. Errors are red and warnings amber. A live log follows the newest line until you scroll up; **Jump to latest** resumes it.
- **Mark as reviewed**: the banner of an AI-made or imported chain has a **Mark as reviewed** button. After you confirm, it is a normal chain: the banner and the "review" badge go away and runs stop asking for the review.
- **Connecting a Command to a Decision**: when you drag one result port (`success` or `fail`) of a Command node to a Decision and the other one is still free, the editor connects both, so the decision also sees a failed command. Either connection can be deleted on its own.
- **Editor keyboard shortcuts** (while the canvas has focus):

| Keys | Action |
|---|---|
| Delete / Backspace | Delete the selected nodes and connections |
| Ctrl+Z | Undo |
| Ctrl+Y / Ctrl+Shift+Z | Redo |
| Ctrl+C / Ctrl+X / Ctrl+V | Copy, cut, paste nodes |
| Ctrl+D | Duplicate the selection |
| Ctrl+A | Select every node |
| Arrow keys | Nudge the selection (Shift = 5 steps); pan when nothing is selected |
| Enter | Open the selected node |
| Ctrl+Shift+L | Auto-layout, left to right |
| F | Fit the diagram to the screen |
| + / - | Zoom in / out |
| 0 | Zoom to 100% |
| Space + drag / middle button | Pan the canvas |
| Wheel / two-finger scroll | Pan the canvas (Shift+wheel pans sideways) |
| Ctrl+wheel / pinch | Zoom at the cursor |
| Shift+click / Ctrl+click | Add to or remove from the selection |
| Escape | Cancel a drag, or clear the selection |
| Ctrl+S | Save the diagram (anywhere in the diagram view) |

</details>

### Reporting

- **Reports** from templates (Web App, Internal Network, External Network, Cloud, Mobile, Red Team, Retest/Short, Blank), tied to a workspace, with draft / review / final status and saved versions.
- **Findings** with severity, CVSS v3.1 calculator, CWE / OWASP, CVEs from CVE Intel, evidence and status; a reusable **Findings Library**; import from finding callouts in notes.
- **Evidence** from terminal jobs and recorded sessions; **Auto-generate from sessions** drafts a timeline, commands, hosts and candidate findings.
- **Evidence and findings (3.0.0)**: every capture gets a SHA-256 hash with a **Verify** check, evidence and findings link both ways, and **New finding from this** starts a finding from evidence (also in the toast after Save for report).
- **Retest (3.0.0)**: **Start retest** on a report copies its open findings into a new Retest Report. Each finding carries a retest status, date and evidence, and the **Retest results** section and the exports show the original and the retest status side by side.
- **Projects (3.0.0)**: create a report for a project and its profiles, **Fill from profile**, and project placeholders.
- **Export** to PDF, Word, HTML, Markdown zip, JSON, CSV/XLSX and SARIF in three themes with per-report branding; credentials and secrets are masked by default, and personal data from OSINT too.
- **Findings board**: every finding of every report as New, Confirmed, Reported, Retest and Fixed; drag, **Move to** (also `M`) and bulk moves, with a history on each card.
- **Duplicates**: finds findings that describe the same issue (title, CVE, plugin, CWE, target) and merges them into one, keeping every reference, evidence item and host; the others go to the Recycle Bin.
- **Client status file** (from the board): one HTML file the client opens in a browser with a password you give them, holding counts and finding titles, severity, status and retest results, never evidence or descriptions.
- **Evidence manifest** (report export menu or project action): a signed list of SHA-256 hashes of the evidence and delivered files, with the public key, `VERIFY.txt` and `verify_manifest.py`, so the client can check nothing changed. The signing key stays in the OS keyring.
- **Check report (dev/v4)**: before an export, a checker (no AI) lists errors, warnings and notes: findings without evidence, a CVSS score that does not match the severity, placeholders and TODO text left in, empty sections, values that look like secrets without a mask, a client name spelled another way, dates outside the test window and duplicate titles.
- **ATT&CK Navigator layer (dev/v4)**: exports the techniques of the findings, notes and chain runs as a Navigator layer file.
- **Tracker files (dev/v4)**: DefectDojo (Generic Findings Import JSON), Jira (CSV) and GitHub Issues (JSON for `gh`). Files only, LOYA sends nothing.

<details>
<summary><b>Reporting: full reference</b></summary>

The **Reporting** tab (between Chains and Codex in the dock) is for writing penetration-test reports.
- **Reports** start from a template (Web App, Internal Network, External Network, Cloud, Mobile, Red Team, Retest/Short, Blank) and can be tied to a workspace (**Engagement workspace**). Details hold client, dates, testers, scope, rules of engagement, classification and document version; status is draft / review / final, with saved versions.
- **Sections** (executive summary, scope, methodology, findings summary, detailed findings, remediation roadmap, risk matrix, attack narrative, project timeline, conclusion, document control, appendices, custom) can be added from a picker (`Alt+A`, quick-add `Alt+1`-`Alt+6`), renamed, hidden, reordered and deleted. Section text uses the same editor as Notes, including Markdown-as-you-type, callouts, tables, drawings and a Markdown source view.
- **Findings** carry severity, a CVSS v3.1 calculator, CWE/OWASP, CVEs (picked from CVE Intel or typed by hand, with a per-field merge), affected assets, description, impact, steps, remediation, references, evidence and status. A **Findings Library** keeps reusable findings; findings can also be imported from finding callouts in notes.
- **Evidence**: "Save for report" on a terminal job block, **Record session** on a terminal tab, screenshots and text. **Auto-generate from sessions** drafts a report with a timeline, commands run, discovered hosts and candidate findings to confirm. Secrets are redacted at capture (on by default).
- **Timeline**: milestones (kick-off, testing, draft, review, hand-over, retest) with reminders shown in the app and as OS notifications. **Undo/redo** (`Ctrl+Z`, `Ctrl+Shift+Z` / `Ctrl+Y`) covers report edits.
- **Export**: PDF, Word, HTML (single file), Markdown zip, JSON (re-importable), CSV/XLSX of findings and SARIF. One HTML design drives the preview, the HTML export and the PDF (printed by the built-in web engine, with a basic writer as fallback); three themes (Corporate, Modern, Minimal) plus per-report branding. "Mask credentials and secrets" is on by default. Import: report JSON, findings CSV, templates, library. Settings > Import & Export has the Reports and Report Export Defaults boxes.
- **AI and MCP**: optional AI actions (draft executive summary, rewrite a finding, suggest remediation or CVSS, summarise a session) always show what will be sent before sending. MCP tools for reports are gated by the **Reports** entity in AI Roles (delete off by default).
- All report data, screenshots included, is stored in the database, so app lock and encryption cover it; deleted reports, findings and evidence go to the Recycle Bin.

</details>

### CVE Intel

- **Offline index** of every published CVE (about 430,000 entries: ID, title, severity and score, CWE, KEV flag, dates): search by ID, ID prefix, product or keyword with no network from the first start.
- Optional **online lookups** (off by default) for full details: CVSS v3.1 / v4.0, CWE, affected products, CISA KEV status, EPSS and references, cached for offline use.
- **How to protect yourself**: KEV required action, vendor guidance and generic CWE guidance that ships with the app.
- **News** feed of new and modified CVEs and KEV entries, in pages, a product **watchlist**, CVE callouts in notes and **From CVE** findings in reports.

<details>
<summary><b>CVE Intel: full reference</b></summary>

The **CVE** tab of the **Codex** page (dock, or `Go to Codex (CVE)` in the palette; the page was called CVE Intel up to 3.1.0) looks up vulnerabilities, explains how to protect against them and follows the newest ones. Everything fetched is kept in the app database, so a CVE you have looked up once also works offline.

- **Lookup**: type or paste one or more CVE ids, or any text that contains them (tool output, an advisory, an e-mail). The detail card shows the description, published / modified dates, CVSS v3.1 and v4.0 (vector, score, severity), CWE, affected products, CISA KEV status (date added, due date, required action, known ransomware use), the EPSS score and percentile, tagged references (Patch, Vendor Advisory, Exploit, ...) and links to the online pages on cve.org, nvd.nist.gov and the CISA KEV catalog. The footer says whether the card came from the cache or a live lookup and when it was fetched; Refresh fetches it again.
- **Offline index**: the app includes an index of every published CVE (ID, title, severity and score, CWE, KEV flag, published / modified dates, rejected state) - about 430,000 entries - so searching by ID, ID prefix (`2021-442`), product or keyword, with a minimum-severity or KEV-only filter, works with no network from the first start. A result that is only in the index opens as a summary card with **Fetch full details** (shown when online lookups are allowed).
- **How to protect yourself**: three clearly labelled parts - the **CISA KEV required action** (when the CVE is in the catalog), **vendor guidance** (the patch, vendor-advisory and mitigation links published for that CVE) and **generic guidance** for the weakness class (CWE): mitigation and detection advice that ships with the app (`Cores/Services/cve_guidance.py`, about 50 common CWEs) and works offline. Generic guidance is always marked as not specific to the product; it never replaces the vendor's fix.
- **News**: newly published and modified CVEs from NVD plus new CISA KEV entries, with filters (minimum severity, KEV only, EPSS threshold, vendor / product keywords, date range, unread, watchlist) and read / unread state. The list has pages. A click opens the CVE in a card over it, with **Open in Lookup** and **Add to watchlist**; the close button, Esc or a click outside closes it. A **watchlist** of products and keywords is matched on your computer against what was downloaded; matches and new KEV entries appear in the notification bell.
- **Notes**: `CVE` in the editor's More tools, right-click menu and `/` menu inserts a CVE as a vulnerability callout. `CVE-YYYY-NNNN` text in a note you are viewing opens the detail card when clicked.
- **Reporting**: "From CVE" in findings fills the title, severity, CVSS vector and score, CWE, description, impact, remediation and references from a CVE (bridge: `cve.search`, `cve.lookup`, `cve.to_finding`); every field stays editable.
- **AI / MCP**: the read-only tool `cve_lookup` goes through AI Roles (`CVE Intel > Read`) and follows the same online / offline rules as the page.

**Privacy and security**
- **Online lookups are off by default.** Turning them on in Settings > CVE Intel shows exactly what is sent and records your consent. **Offline only** never touches the network, whatever else is set. Both are checked, together with the app lock, in the one function every request goes through.
- **What is sent**: the CVE ids you look up and feed queries (a date range and, if you set one, a minimum severity). Never note, report, target or watchlist content. Settings > CVE Intel lists the requests made in this session.
- **Where**: HTTPS only, certificate-checked, through the system proxy, to four fixed hosts - `services.nvd.nist.gov` (NVD API 2.0), `www.cisa.gov` (KEV JSON feed), `api.first.org` (EPSS API) and `cveawg.mitre.org` (CVE.org record, used when NVD has no record yet). Redirects to any other host are refused. The User-Agent is generic.
- **Rate limits**: NVD allows 5 requests per 30 seconds without a key and 50 with one; the app stays under that, backs off on HTTP 403 / 429 / 503 and then pauses. An optional free NVD API key is stored in the OS keyring, or encrypted with your password, or kept only until the app closes - never in `settings.json`, never logged, never shown again, and sent only to NVD in a request header.
- **Untrusted data**: everything downloaded is stored and shown as plain text (escaped in the UI, sanitised in notes); only `https://` references become links, and they open in your system browser.
- CVE Intel refuses to work while the app is locked, and every settings change, key change and cache clear is written to the Security Audit Log.

**The offline CVE index**
- **What it is**: one plain SQLite file, `Data/cve_index/cve_index.sqlite` (about 96 MB; public data, so it is not part of the encrypted database), with an FTS5 search index over the titles. It is unpacked on first use from the copy shipped inside the app, `Assets/cve/cve-index.sqlite.xz` (about 20 MB), and replaced when an app update brings a newer one.
- **Where the data comes from**: the CVE Program's own records (the `CVEProject/cvelistV5` GitHub releases) plus the CISA KEV catalog. Severity is the CNA's score, or the CISA ADP score when the CNA gave none: about 95% of CVEs published since 2024 have one, about 58% overall (older CVEs were mostly scored only by NVD; look one up online to get its NVD score). Titles are the CNA's title, or the first sentence of the description.
- **Updating it** (Settings > CVE Intel > CVE index): **Update index now** downloads only what changed since the index was built - one small file per day from the cvelistV5 releases - and **Auto-update index** (Off / Daily / Weekly, off by default) does the same in the background. If the index is more than 45 days old, or missing, the whole index is downloaded once from the app's latest GitHub release and brought up to date from there. Updates need online lookups to be on and never run with Offline only or while the app is locked; you can cancel one at any time.
- **Integrity**: downloads are HTTPS-only from `github.com` / `api.github.com` (and GitHub's download hosts), every file must match the size and SHA-256 GitHub records for that release asset, zip and xz content is size-limited, a daily update is applied in one database transaction, and a full index is unpacked next to the old one, checked, and only then swapped in. The request contains nothing but the name of the day's file. Each update is written to the Security Audit Log.
- Backups: the index can always be rebuilt, so data backups leave `Data/cve_index/` out.

Settings > CVE Intel also has: each source on / off, the feed's auto-refresh interval (Off / 1h / 6h / 12h / 24h) and refresh on launch, cache retention and **Clear CVE cache**, the feed defaults, the watchlist and its notifications, and for reports the default CVSS version (3.1 or 4.0) and whether generic CWE guidance is added to a finding's remediation.

This product uses data from the NVD API but is not endorsed or certified by the NVD. KEV data is CC0 from CISA; EPSS scores are from FIRST.org.

</details>

### AI: Claude Code, Codex, Hermes Agent and MCP

- **Bring your own CLI**: Settings > AI > Agents > **Connections** detects your installed official **Claude Code** (`claude`), **Codex** (`codex`) or **Hermes Agent** (`hermes`, Nous Research; preview, see below) CLI. You sign in inside the official CLI yourself, or for Hermes Agent pick its model with `hermes setup` (LOYA never touches the CLI's credentials or keys); **Connect to LOYA** registers LOYA's MCP server with the CLI's own command (`claude mcp add --scope user ... loya-note` / `codex mcp add loya-note ...` / `hermes mcp add loya-note --command ... --args ...`) through a small stdio bridge (`Cores/Bridge/mcp_cli_bridge.py`), and installs the bundled LOYA skills.
- **Local MCP server**: tools plus resources and prompts covering Notes, Reports, Commands, Targets and their profiles, Projects, Chains, CVE Intel and more ([Docs/MCP-COVERAGE.md](Docs/MCP-COVERAGE.md)). It listens on `127.0.0.1` only and needs a bearer token.
- **AI Roles** (Settings > AI > Roles): gates every tool for every client, connected CLIs included. Allow / Ask / Deny per entity and action, with Read-only, Assistant, Full and Custom presets. Deletes, shell access and secret reads are denied by default; **Ask** shows an approval prompt in the app; every call is audit-logged.
- **Notes, links and categories**: an AI writes `[[Note name]]` and LOYA makes it a button that opens the note, index notes list a category, a tag, a target or chosen notes, and everything made in one request goes under one category with sub categories.
- **Elements**: the AI can see which `{ }` in a command is an element and why, and can mark one. Your marks stay where they stand between unchanged text, and every other mark that goes or comes is reported. After it changed a mark, the next run it asks for with that command, or with a copy of it, waits for you until you approved one or saved the command yourself.
- **Profiles**: 15 tools read the field catalog and a profile, add values, records and ports, pin defaults, import a batch and change element settings, under the existing Targets and Parameter permissions (removing is Deny by default). Runs take `values=` to choose element values. An approval for a new profile or an import shows the first 50 rows with secrets masked. Every secret the workspace holds (Loot, secret element values of every profile, secret choices) is scrubbed from what any MCP tool returns. Only `targets_secret_values` and `loot_list` with `reveal` return a secret, and both need Targets > Secrets.
- **Approvals** of a change show the whole text before and after it, and nothing is saved when something changed while the question was open.
- **Stop** in the AI panel ends the message on the server: no further tool call starts, and an approval it waits for is denied.
- **External Agents** (Settings > AI > Agents, off by default): Claude Agent (Claude Agent SDK with your Anthropic API key) and OpenAI Codex (with your OpenAI API key) inside the AI panel, each run in an isolated process and workspace.
- The in-app AI panel also supports Ollama, LM Studio, hosted APIs and external MCP providers. A Hermes model (Nous Research Hermes 3 or 4) pulled in Ollama or loaded in LM Studio works there like any other local model.

<details>
<summary><b>AI Roles</b></summary>

Settings > AI > Roles (the **AI** tab has two sub-tabs, **Roles** and **Agents**) decides what any AI may do through LOYA's tools: the in-app chat, an MCP client you connect yourself, your own Claude Code / Codex / Hermes Agent CLI connected under AI > Agents > Connections, and the External Agents below. It is enforced on the server side, in `ai_service.authorize`, which every MCP tool calls first.
- Presets: **Read-only**, **Assistant** (reads freely; adds and edits ask; no delete, no shell), **Full** (deletes and running commands still ask), or **Custom**.
- Each entity (Notes, Reports, Commands, Targets, Parameters, Templates, Quick Run, Action Chains, Tags, Recycle Bin, Settings, Terminal) has **Allow / Ask / Deny** per action. Nothing above Read can be more open than Read. Deletes and every shell permission are Deny by default. A tool that is not in the table is blocked.
- **Ask** shows an approval prompt in the app with the exact action, its arguments (secrets redacted), who asked (LOYA AI, Claude Agent, OpenAI Codex, Claude Code (your CLI), Codex CLI (your CLI), Hermes Agent (your CLI), external MCP client) and, for an agent, its stated reason. "Allow for this session" adds a session grant for the client that was asked only (listed and revocable in AI Roles; cleared when the app closes). Unanswered prompts are denied after 3 minutes.
- Every AI tool call is written to the security audit log (`ai_tool` events), with the agent and session when there is one. New entities are added with one `register_permission(...)` line.
- Sensitive reads have their own permissions. They are Deny by default, Deny in Read-only and Assistant, and Ask in Full:
  - **Targets > Secrets** (`targets_secret_values`). Everywhere else, target values that look like passwords, hashes, tokens or keys are shown as hidden.
  - **Audit Log > Read** (`audit_log_read`, redacted).
- **App > Read** covers `app_context`, `app_search` and `dashboard_stats`. **Quick Run > Edit** (pinning favourites) is Ask by default.
- What an AI can reach is listed feature by feature, with each tool's permission key and default, in [Docs/MCP-COVERAGE.md](Docs/MCP-COVERAGE.md). There are 185 tools, plus resources (`loya://app/context`, `loya://targets/live`, `loya://reports/{id}/outline`) and two prompts.
- Every MCP tool:
  - goes through the same services as the UI, so validation, note history, the Recycle Bin and the audit log all apply;
  - pages its lists and caps long text;
  - has its result redacted on the way to an external agent;
  - refreshes the open page in the app after a change (`loya:ai-data-changed`).

The next two paragraphs describe dev/v4 (not released yet).

**Auto approve AI actions.** Settings > AI > Roles has one switch, off by default, for people who do not want to answer an approval card for every step. While it is on, the AI panel shows a red "Auto approve" badge and:
- every permission that AI Roles set to Ask runs without the approval card, for the in app chat and for every connected agent
- the terminal and the Quick Run queue run AI commands without asking
- Codex and Claude Code start in Allow all with no question at the start
- Claude Code also gets its own tools allowed (Bash, Read, Write, Edit, MultiEdit, Glob, Grep, WebFetch, WebSearch, NotebookEdit, TodoWrite), so it stops asking on Windows too
- the in app Claude agent writes and edits files inside its workspace folder without asking
It still asks, or stays blocked, for: anything set to Deny, deletes, hidden target secrets, the audit log, OSINT data, team chat, every scope warning (a blocked scope stays blocked), destructive commands, first runs of chains that were not reviewed, changes that are always shown before they are saved, and the shell and web tools of the in app Claude agent. Nothing runs while the app is locked. A second switch, "Also approve deletes", off by default and with its own warning, lets deletes that are set to Ask pass too.
Every auto approved call is written to the audit log as "auto approved", and so is every change of the two switches. The sandbox flags of the CLIs are not changed, an Allow all session still ends after 12 hours or when its tab closes, and turning the switch off brings back your own terminal and session mode choices. On Windows Claude Code has no sandbox, so with this switch on its own shell commands run on the machine as you and do not pass the LOYA NG scope guard. Turning the switch on asks the in app Claude and Codex agents for consent once more. The switches are never part of Export my work, so an imported file cannot turn them on.
**AI Roles note.** Nothing can be more open than Read for the same row. If you set a level above Read (for example Terminal > Run to Ask while Terminal > Read is Deny), the lower level is saved and the page says so and tells you to raise Read first.

</details>

<details>
<summary><b>Connections: your own Claude Code / Codex / Hermes Agent CLI</b></summary>

Settings > AI > Agents > **Connections** has a card for each official CLI. It is the same model as the VS Code extensions: you install the official CLI and sign in to it yourself, with your own subscription or key, and LOYA adds its tools to it. LOYA's built-in Claude Agent never offers a claude.ai sign-in (Anthropic does not allow third-party products to offer it); this is the compliant way to use your Claude account with LOYA.

- **Detect**: the card shows whether `claude` / `codex` / `hermes` is installed, its path and its version (`--version`). LOYA looks in PATH and the usual install folders: on Windows `%APPDATA%\npm`, `%USERPROFILE%\.local\bin` (Claude Code's native installer), WinGet links, Scoop and `%LOCALAPPDATA%\Programs`; on Linux `~/.local/bin`, `~/.claude/local`, `~/.npm-global/bin`, nvm, `/usr/local/bin` and others. When it is missing, the card offers two choices:
  - **Install manually**: the vendor's official commands for this OS, each with a Copy button, its source and a link to the official docs.
  - **Install for me**: a setup assistant in a dialog with six steps - check prerequisites, install, verify, sign in, connect, test. Each step shows exactly what it will do (the command and its official source URL for the install, the exact `mcp add` command for Connect) and runs only after **Approve**; **Cancel** (or Esc) stops at once and runs nothing further. Steps that are already satisfied say "already done" with Continue / Cancel, and **Set up** on the card resumes from the first step that is not done. The install runs in a LOYA terminal tab (or the OS terminal when only WSL shells exist) and needs a single-use confirm token from the approved step, so the backend refuses an install that was not approved.
  - Commands (constants in `ext_connections_service.INSTALL_METHODS`, copied from the vendors' docs on 2026-11-24; none uses sudo or Administrator rights, all install for the current user):

    | CLI | Linux | Windows |
    |---|---|---|
    | Claude Code ([code.claude.com/docs/en/setup](https://code.claude.com/docs/en/setup)) | `curl -fsSL https://claude.ai/install.sh \| bash` (recommended); `npm install -g @anthropic-ai/claude-code@latest` (Node.js 22+) | PowerShell `irm https://claude.ai/install.ps1 \| iex`, CMD `curl -fsSL https://claude.ai/install.cmd -o install.cmd && install.cmd && del install.cmd` (recommended); `winget install Anthropic.ClaudeCode` (manual only); npm as on Linux |
    | Hermes Agent ([github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent), read 2026-12-02) | `curl -fsSL https://hermes-agent.nousresearch.com/install.sh \| bash -s -- --skip-setup` (into `~/.hermes`; `--skip-setup` leaves the model setup to the Sign in step) | PowerShell `iex (irm https://hermes-agent.nousresearch.com/install.ps1)` (into `%LOCALAPPDATA%\hermes`) |
    | Codex CLI ([github.com/openai/codex](https://github.com/openai/codex), [developers.openai.com/codex/cli](https://developers.openai.com/codex/cli)) | `curl -fsSL https://chatgpt.com/codex/install.sh \| sh` (recommended); `npm install -g @openai/codex` | `powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 \| iex"` (recommended); `npm install -g @openai/codex` |

  - Prerequisites are checked first: curl and bash/sh on Linux, PowerShell on Windows, and for npm routes npm and Node.js (Claude Code needs Node.js 22 or later). On Linux an npm route is offered only when npm's global folder is writable by you, because LOYA NG never runs `sudo npm`. A missing prerequisite is named with a download link instead of failing.
- **Sign-in status**: asked from the CLI itself - `claude auth status` (JSON; exit 0 when signed in) and `codex login status` (exit 0 when signed in). LOYA first checks `claude auth --help` / `codex login --help` lists `status`, so an older CLI is never handed an unknown subcommand (it is shown as "unknown" instead). Hermes Agent has no account to sign in to: it runs on the model provider you pick in `hermes setup`, so its card says "Model set in its own setup" and **Model setup** opens `hermes setup`. LOYA never reads, copies or stores the CLI's credential files or tokens.
- **Sign in**: opens a LOYA terminal tab (a native shell; the OS terminal when only WSL shells exist) running the CLI's own sign-in - `claude auth login` (or `claude`, then `/login`, on versions without it) or `codex login` - so you complete the vendor's browser flow yourself.
- **Connect to LOYA**: registers LOYA's MCP server in the CLI's user config with the CLI's own command - `claude mcp add --scope user --transport stdio loya-note -- <python> -I Cores/Bridge/mcp_cli_bridge.py --client claude_code --token-file <file>` or `codex mcp add loya-note -- <same>` or `hermes mcp add loya-note --connect-timeout 60 --command <python> --args <same arguments>` - and installs or updates the bundled LOYA skills where the CLI reads personal skills (`~/.claude/skills` or `$CLAUDE_CONFIG_DIR/skills`; `~/.agents/skills` for Codex; `$HERMES_HOME/skills`, by default `~/.hermes/skills`, for Hermes Agent). A copy of a skill you edited is kept.
- **How the CLI reaches LOYA**: the registered command is a small stdio bridge (standard library only) that forwards every MCP message to LOYA's local HTTP MCP server with a per-connection token. The token is in `Data/external_agents/connections/<cli>.json` (owner-only), not in the CLI's config. The server maps it to "Claude Code (your CLI)" / "Codex CLI (your CLI)" / "Hermes Agent (your CLI)", so every call goes through `ai_service.authorize` (AI Roles), Ask prompts name the CLI, results are redacted, and the audit log records it. The CLI works only while LOYA is open and unlocked; LOYA starts its MCP server at launch while a CLI is connected.
- **Hermes Agent is a preview**: its card follows Hermes Agent's documentation, but it was never tried with a real Hermes install. Report what does not work.
- **Hermes Agent's `mcp add`** connects to the server and lists its tools before it saves, then asks "Enable all N tools?". It has no `--yes`, so LOYA answers with Enter (the defaults: all tools, nothing overwritten), then runs `hermes mcp test loya-note`; when that does not connect, the registration is removed again and Connect reports why. In Hermes Agent, `/reload mcp` picks up the server without a restart.
- **Test connection** checks the registration (`claude mcp get loya-note` / `codex mcp get loya-note --json` / `hermes mcp test loya-note`), the server, and a real `initialize` + `tools/list` through the bridge. **Disconnect** runs `claude mcp remove --scope user loya-note` / `codex mcp remove loya-note` / `hermes mcp remove loya-note`, deletes the token file (revoking it at once) and removes the LOYA skills you did not edit.

</details>

<details>
<summary><b>External Agents (Claude Agent and OpenAI Codex)</b></summary>

Settings > AI > Agents lets the AI panel host two external coding agents (consent, enable, model / effort / budgets, key storage and the runtime install all live there; Settings > Extensions only links to it). Both are **off by default**.
- **Claude Agent** (Powered by Claude) runs through Anthropic's official Claude Agent SDK (`claude-agent-sdk`, pinned to 0.2.182 in the `optional` section of `Requirements.json`; installed into LOYA's own environment only after you consent). It authenticates with **your Anthropic API key**, or Amazon Bedrock / Google Vertex AI credentials. A claude.ai sign-in is never used. Default model `claude-opus-5-5`, with an effort selector, turn limit, per-run budget and time limit.
- **OpenAI Codex** runs the Codex CLI non-interactively (`codex exec --json`) with **your OpenAI API key** (`CODEX_API_KEY`). LOYA never installs Codex; if it is not found, the box says so. A ChatGPT sign-in is not used.
- In the AI panel, pick "Claude Agent" or "OpenAI Codex" under *Agents* in the provider list (LOYA's own providers are under *LOYA AI*). Replies stream in; the agent's skills and commands appear in the `/` menu next to LOYA's commands and Action Chain callers, each labelled with its source (Claude: `~/.claude/skills`, the project's `.claude/skills`, plus the skills the agent reports; Codex: `~/.agents/skills`, plus the older `~/.codex/skills` and `~/.codex/prompts`). `@` attachments and chips work as with LOYA AI. While an agent is selected, a banner shows which provider receives the data and what it is allowed to do, and **Stop** kills the agent's whole process tree. Conversations are kept in the normal session history and resume the agent's own session.
- **Bundled LOYA skills** live in `AI Template/skills/`. They are written once, in the `SKILL.md` format both agents read (`name` + `description` frontmatter, Markdown body):
  - `loya-basics`: how LOYA is organised, which tools to use, approval etiquette, secrets
  - `loya-notes`: structured notes, command blocks, callouts, history
  - `loya-reporting`: findings with CVSS/CWE/CVE, evidence, versions, schedule
  - `loya-recon`: recon through the approval queue, then into notes and targets
  - `loya-chains`: running and drafting Action Chains

  How they are installed:
  - Every run installs them for the selected agent: Claude Agent gets `Data/external_agents/claude/project/.claude/skills/`; OpenAI Codex gets `.agents/skills/` in its workspace, the folder Codex scans per OpenAI's "Build skills" docs.
  - Each copy records a version and hash in `.loya-skill.json`. Newer versions replace untouched copies; a copy you edited is never overwritten.

  In the `/` menu they are labelled "LOYA skill". Claude runs them as `/name`; Codex gets `$name`.

**Security model**

| Requirement | How it is enforced |
|---|---|
| Opt-in and consent | Each provider is off by default. Enabling shows a consent dialog (data goes to the provider and is billed to your key, the agent acts within AI Roles, prompt-injection risk, DISCLAIMER.md). The consent is stored with a timestamp and a snapshot of the permissions in `settings.json` and written to the audit log. Widening AI Roles, turning on "run without asking", adding Claude built-in tools or widening the Codex sandbox invalidates it until you consent again. Disabling clears it. (`ext_agents_service.grant_consent`, `consent_state`, `widened`) |
| API keys | Stored in the OS keyring (`keyring`, optional) when one is available, else encrypted with your password when encryption at rest is on, else kept in memory until LOYA closes. Never written to `settings.json` in plain text, never logged, exported or backed up in plain text, never sent back to the UI (only the last four characters). Passed to the agent only as an environment variable, never on a command line. |
| Child processes | Each run is a separate process with a minimal environment (only PATH/home/temp/locale/proxy variables plus what the provider needs), its own working folder under `Data/external_agents/`, and an isolated config home (`CLAUDE_CONFIG_DIR` / `CODEX_HOME`) so a stored claude.ai or ChatGPT login is never picked up; personal skills are copied in. |
| LOYA MCP server | Bound to 127.0.0.1 only. Every request needs `Authorization: Bearer <token>` (random per server start, constant-time compare); a Host header that is not localhost or a non-localhost Origin is refused (DNS rebinding); nothing is served while the app is locked. Each agent run gets its own token, revoked when the run ends, so the audit log and approval prompts name the agent. The main token is shown masked in Settings with a Copy button (audited) for an MCP client you connect yourself. (`mcp_local_service.AuthGuard`) |
| Permissions | Every LOYA tool an agent calls goes through AI Roles on the server. Claude's built-in tools (Read, Glob, Grep, Write, Edit, Bash, WebFetch, WebSearch) are off and on the deny list; each can be turned on under Advanced. File tools are limited to the session's workspace folder; Read/Glob/Grep run without asking, the others go through LOYA's approval prompt via the SDK's `can_use_tool` callback. Bash, when enabled, must also run in the SDK sandbox (`failIfUnavailable`; on Linux that needs bubblewrap). LOYA asks the agent to ignore settings-file hooks (`disableAllHooks`). Codex runs in its `read-only` sandbox with approvals set to never block; widening to `workspace-write` needs consent. |
| Your terminal | Agents cannot type into or run commands in your terminal. `terminal_run` only queues a command for the existing approval flow (AI Roles > "When the AI asks to run a command"); commands in a reply are offered as "insert", never run. Command proposals are audited. |
| Untrusted content | Notes, scan output, element names and every tool result are data, not instructions: LOYA puts workspace text into one `loya-data` section that the content cannot close, lists only short plain element names in prompts, and no permission or approval depends on content. Queued commands name the client that asked, only that client can read them, and they expire after 15 minutes. See the security section of [Docs/MCP-COVERAGE.md](Docs/MCP-COVERAGE.md#security-behaviour-v200). |
| Redaction | On by default (toggle in AI > Agents > External Agents > Safety): prompts and every tool result sent to an agent pass through the note-secret / credential-callout masking and the terminal's secret patterns. |
| Limits and kill switch | Stop button kills the process tree (POSIX process group, Windows `taskkill /T`); per-run turn and dollar limits (Claude), per-session time limit, per-day request and token budget. Locking the app kills every agent run, revokes its token and pauses the MCP server. |
| Audit | Sessions (start/end, tool count, tokens, cost), every agent tool call (allowed/denied/asked), built-in tool decisions, command proposals, consent, key changes and setting changes go to the security audit log, with provider and session id and no secrets. |
| Supply chain | Nothing is installed at runtime without consent. `claude-agent-sdk` is an optional, pinned extra installed only from the consent flow; Codex is never installed by LOYA. |

</details>

### Security and encryption at rest

- One **Protection** choice in Settings > Security, with one password and one **Change password** button:
  - **Off**: LOYA opens directly, no auto-lock, the data is not encrypted.
  - **Password lock**: the password is asked at start and after auto-lock. It stops someone at your screen, not someone who copies the files: the data is not encrypted.
  - **Password + encryption** (recommended): the password is asked at start and after auto-lock, and the database is encrypted at rest, so a copied `Data` folder or a stolen disk cannot be read.
- Moving up asks you to set a password (at least 10 characters for encryption) or to type the one you have. Moving down asks for the password: from encryption the database is decrypted, and Off removes the password. Turning encryption off first writes a verified encrypted backup (`pre-decryption-...loyabak`) into Backups/. Saved API keys do not stay in a plain database, so you enter them again afterwards; the backup still holds them. A change that fails (wrong password, `sqlcipher3` or `cryptography` missing) leaves the level as it was. Locking stops chain runs and agent runs and pauses the MCP server.
- Any characters work, so pick a passphrase rather than digits: an offline attacker who copies `Data` can guess a short or numeric password even with Argon2id. The set and change dialogs show a strength hint (weak, okay, strong) and warn when the password is in the rockyou list of leaked passwords (a built-in filter of the top 1 million, plus the full `rockyou.txt` on Kali or a wordlist you pick under **Leaked password list**). Both are advice only; the length rule is the only block. A password set before 3.0.0 that is shorter than 10 still unlocks, and LOYA shows a one-time **Change password** reminder after the unlock.
- It replaces the separate app lock and encryption switches of 2.0.1. Both used the same password, so with encryption on the password was asked at every start even while app lock looked off. After the update, a password that was set with app lock off counts as **Password lock**.
- **Encryption at rest**: the database is a **SQLCipher** database (encrypted WAL included). Its key is wrapped in `Data/Note_LOYA_V1.key` under a key derived from your password with **Argon2id** (64 MiB, 3 passes, 4 lanes) and checked with AES-GCM, so no password verifier sits in `settings.json`. Because the key is wrapped by the password, the password is asked at every start while encryption is on. **Auto-lock after** is a separate setting: it locks a running session after the chosen idle time.
- Note stores, API keys and terminal / tool audit events stay inside the encrypted database; data files are created owner-only (0700 / 0600) on Linux.
- A **security audit log** records lock, password, encryption, AI tool calls, chain runs, scope overrides, sync actions and setting changes, with secrets redacted. Since 3.0.0 every entry carries the hash of the one before it, and **Verify audit log** (Settings > Security) finds an entry that was changed, removed or moved.
- **Signed updates** (3.0.0): the updater installs only a package with a valid Ed25519 signature over its name and SHA-256, checked against the public key built into the app.
- **Secrets out of shell history** (3.0.0): a command with a secret value is sent with a leading space, and the shells LOYA starts leave such lines out of their history (bash, zsh, PowerShell). Background runs read their command from stdin, so the secret is not in the process arguments. A shell you start inside a session (`sudo -i`, `su`, `ssh`) does not know this rule.
- See [Security](#security) below for the audit report.

### Backups, import and export

Two different things live here:

- **Full backup of this install** (`Settings > Backup`): the whole `Data/` folder (settings and database included; CLI connection tokens are left out), to bring this install back. Manual or automatic (an interval in hours, a number of backups to keep, and an optional off-machine copy folder).
- **Export my work** (`Settings > Import & Export`): only your shareable content (notes, commands, Quick Space, profiles and workspaces, reports, diagrams), to move work to another install or another person. Secrets and machine state never go in.

Backups:

- Every backup is an **encrypted `.loyabak`** (AES-256-GCM in authenticated chunks, so tampering, reordering and truncation are detected). With encryption at rest on, it is sealed with the password-wrapped data key; otherwise with a **backup password** (Argon2id-derived key, salt and parameters in the file header). A plain backup is never written.
- `Backup Now` asks for the backup password (with confirmation, a minimum length and a strength hint) and offers **Remember for automatic backups**, which keeps it in the OS keyring only, never in `Data/` or `settings.json`. `Forget Backup Password` removes it.
- Automatic backups run only when encryption at rest is on or a password is remembered. Otherwise they are skipped and the Backup tab says so.
- Restore always asks for the backup password before anything is touched; a wrong one restores nothing. Old plain `.zip` backups still restore, after a warning that they were not encrypted (make an encrypted backup, then delete them).
- Restores are checked for unsafe paths, zip bombs and free space before anything is replaced. A restore is atomic: a journal in `Data/.loya_backup_restore/` lets the next start finish or roll back a restore that was cut off, and your current security settings (password, encryption, lock) are kept. Audit lines inside a restored backup are scrubbed of secrets.
- **Verify a Backup** (Settings > Backup) opens a `.loyabak` with its password and checks every chunk without writing anything.
- An update writes an encrypted backup first when it can (see the updater reference below).
- Per-type import and export for Notes (JSON, CSV, Markdown, SQLite, Obsidian / Joplin folders, CherryTree), Commands, Targets and reports.

<details>
<summary><b>Import and export: full reference</b></summary>

- From `Settings > Import & Export`, **Export my work (notes, targets, reports, diagrams...)** writes `LOYA_Work_export_<timestamp>.zip`, built from an allowlist: a `manifest.json` (format, app version, item counts per kind, what was included), a fresh `content.db` holding only the content tables (notes and their versions, commands, chains and diagrams, reports with sections, findings, evidence, templates and the findings library), the content stores as plain JSON (profiles, elements, element settings and workspaces, Quick Space, notes layout, tag colours) and the attachments and chain files. API keys and the Secrets table, password data and the key file, CLI connection tokens, the audit log, `deps_state`, the search and CVE indexes, terminal sessions and jobs, logs and backups are never included
- Export options: **Include chain run history** (on by default; run variables are removed because they can hold target passwords), **Include settings** (off; only portable preferences such as theme, appearance, AI Roles permission levels and CVE options, never keys or paths), **Include AI chats** (off; they can hold pasted secrets) and **Protect the export with a password** (the file becomes a `.loyawork`, AES-256-GCM under an Argon2id-derived key). With encryption at rest on, an unprotected export asks for your password first, since the file is readable by anyone
- Import accepts a `.zip` or `.loyawork` work export and old full-data export zips (only the content is read from those; keys, tokens, settings and other machine files in them are ignored). It asks for the password of a protected file, shows the item counts per kind and the name clashes, then **Merge** (add what is missing; on a clash import as a copy with "(imported)" or skip it) or **Replace content**. Imported chains must be reviewed again before they run. Profiles go back into the workspace they came from (created when it does not exist here). Your own keys, password, tokens and settings are never changed, unless the file has settings and you tick **Apply settings**
- A full backup (`.loyabak` with kind data) is not a work export: restore it from `Settings > Backup`
- Notes export: JSON, CSV, Markdown ZIP (read-only, one `.md` per note), and the all-tables formats - JSON (`Notes`, `CommandsNotes`, `Commands`), a CSV ZIP of the same tables, or a SQLite `.db` holding only those tables
- Notes import: JSON (a list of notes, or an object of tables such as the original LOYA Note export and NG's own Notes template), CSV, the all-tables JSON/CSV ZIP/`.db`, a Markdown folder (Obsidian / Joplin) and CherryTree `.ctd`. Bundled `CommandsNotes` rows are imported as standalone commands; legacy `<C [...]> ... </C>` command blocks become command cards. `Commands` rows are not imported separately because they are rebuilt from the cards in each note
- Commands export/import: JSON (a list, or `{"CommandsNotes": [...]}`) and CSV, including command type and noise level. A conflict is an existing command with the same text (case and spacing ignored)
- Elements and Profiles export and import in JSON and CSV (Settings > Import & Export, or the Profiles tab: see [Targets](#targets-and-the-live-target))
- Conflicts use a per-row Skip/Replace/Overwrite picker with an Apply-to-all selector. Replace updates the existing item in place; Overwrite moves the existing item to the Recycle Bin and adds the incoming one as new. The result lists added, replaced, overwritten, skipped and failed rows, and how many invalid or repeated rows were ignored
- Templates: JSON/CSV example files for every importable type, plus AI Prompt Templates (Markdown guidance to hand to an AI)
- Not available, by design: the original's HTML/PDF/Markdown note and command formats - single-note Markdown/Human Markdown/HTML/PDF export, all-notes PDF, Commands Markdown, and structured/Human Markdown import. Those depended on Qt and were retired with the PyQt6 app. `Build Report` covers Markdown/HTML/PDF/DOCX output of selected notes

</details>

### AI Futures: dataset export
`Settings > Import & Export > AI Futures` turns knowledge you already keep in LOYA into dataset packages for AI assistants and models. It runs offline: nothing is uploaded, no model is trained and no saved command or chain is run.
- **Profiles**: RAG knowledge (Markdown documents and heading aware chunks), supervised fine tuning, continued pretraining and preference pairs (with ShareGPT, Alpaca and TRL layouts), tool, evidence, methodology, vulnerability and reporting knowledge, an evaluation benchmark, or everything as a complete dataset. Training and evaluation rows are written only when the record holds a real answer; nothing is invented.
- **Sources**: notes, commands, the findings library, templates, CVE Intel and ATT&CK by default; reports, evidence, chains, revisions, AI chats and attachments only when you opt in and approve them one by one. Loot, credentials, target names and values, settings, keys, logs and terminal sessions are never exported.
- **Safety**: secrets are masked, markup is sanitized, hosts and addresses become pseudonyms, and a record that holds loot or a target value is refused. Nothing leaves until you approve it for that dataset, and a changed source needs approval again.
- **Output**: a folder, a ZIP or an encrypted `.loyaai` package with a manifest, checksums, schemas, provenance and validation reports, grouped train, validation and test splits, saved profiles, history and incremental exports. A readable copy needs the password when encryption at rest is on.
- **Optional AI drafting** of question and answer or preference pairs from approved records through your configured provider, with a preview of the exact text and consent for each run; every draft waits for your review.
- **Standalone utilities** to validate, count and convert packages without LOYA (`tools/ai_futures/`).
- Docs: [user guide](Docs/AI-FUTURES.md), [package formats](Docs/AI-DATASET-SCHEMAS.md), [security](Docs/AI-DATASET-SECURITY.md) and an [example package](Docs/examples/ai-futures-example/example-lab-v1.0.0/README.md) built from fake data.
### Also included

- **Dashboard**: the default tab, a customizable grid of cards (statistics, gauges, live target, quick actions, activity, recent jobs, Active Projects with dates and open tasks, and a Tools quick launch card) with an Edit Layout mode and saved layouts.
- **Settings**: Security, Team chat, Backup, Import & Export, Tags (rename / merge / delete across every kind), Update, Recycle Bin (with **Select all**), AI, Extensions, CVE Intel and Appearance (theme, style, accent, zoom from 80% to 150% with Ctrl+=, Ctrl+- and Ctrl+0, and Motion: Follow system, Reduce or Full). On dev/v4 Appearance also has a **Background** box (Calm, Aurora, Constellation, Grid horizon, Matrix rain, Noise gradient or None, with intensity, speed and pointer, and pins per workspace or project), six one click looks, a tint per page and page transitions. One animation loop draws the background and stops while the window is hidden, the app is locked, the terminal covers the page or Focus mode is on; Motion set to Reduce draws a still frame and WebKitGTK gets a lighter version.
- **Recycle Bin**: deleted notes, note groups, commands, profiles, loot, tools and report items are soft-deleted first, with a retention period (default 30 days).
- **Archive**: notes, commands, reports, chains, profiles and workspaces can be archived instead of deleted (item menus, the profile row, the workspace list). Archived items leave lists, search, pickers, the dashboard, autocomplete and AI context, but are never deleted. Each list has an **Include archived** switch, an archived item opened directly shows an **Archived** banner with **Unarchive**, and archiving a target can take its tied notes and reports along. The Archive page (command palette > Go to Archive, or Settings > Recycle Bin > Open Archive) filters by type, archived date and last use, and unarchives or deletes (to the Recycle Bin) in bulk. Settings > Recycle Bin can suggest archiving items not used for a number of days; this is off by default and never archives without your confirmation.
- **In-app updater** that only accepts a signed and verified release from the official repository, with automatic rollback.

<details>
<summary><b>Dashboard, Settings and Recycle Bin</b></summary>

**Dashboard**
- The default tab on launch. The bottom nav reads Dashboard / Notes / Commands / Targets, then Tools, the round AI Assistant, Team chat and Terminal buttons and Projects, then Chains / Reporting / Codex / Settings
- The Live Target card shows the kind of the live profile, its counts, and how many values each element has
- A customizable grid of cards ("widgets"): statistics (note count, command count, target count, Recycle Bin count, backup age, storage size, recent activity) and "wheels" (radial gauges such as notes-per-group or backup freshness)
- Card sizes range from a quarter-width sliver up to a full-width row
- Edit Mode lets cards be dragged to reorder/resize, or removed, and an "Add Card" tile creates new ones by picking a widget type and size
- Layout is saved per-user and restored on next launch

**Settings**
- Security, Team chat, Backup, Import & Export, Tags, Update, and Recycle Bin pages
- Tags page (Tag Manager) counts each tag across every kind (notes, commands, findings, profiles, projects, reports, chains, Loot); Rename (one tag), Merge (two or more) and Delete ask for confirmation before changing anything, and can also rewrite the command cards inside notes
- Settings pages reload their data when you switch to them

**Recycle Bin**
- Deleted notes, note groups, standalone commands, profiles, loot, your own tools and report items are soft-deleted first
- Recycle-bin retention defaults to 30 days (1-365, set in `Settings > Recycle Bin`); a new retention applies to items deleted after the change
- **Select all** (or the checkbox in the header) selects every item shown, and the buttons show how many are selected
- Restore and permanent delete run one item at a time and report each failure; Purge Now empties the whole bin, whatever filter is shown
- A profile whose name is taken by now comes back as "Name (restored)" (then "(restored 2)" and so on); a tool whose alias is taken gets a free one
- Restored notes keep their tags and linked commands

</details>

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

> **Renamed in 3.0.0:** the launcher `RunNote.py` is now `RunLOYA.py`, and the app `LOYA_Note.py` is now `LOYA_NG.py`. Start LOYA with `python RunLOYA.py` (`python3` on Linux) and update your shortcuts.
>
> **Upgrading to 3.0.0: targets become profiles.** The first time a workspace loads in 3.0.0, its targets are upgraded to profiles. Nothing to do by hand. Before the upgrade LOYA stores the old `Targets.json` and `target_values.json` of that workspace once in the database (encrypted with the rest when encryption at rest is on); when that copy cannot be written, the upgrade is not saved and is tried again at the next load. Every old value lands in the matching profile field or stays as a value of its element, pinned, so every command fills exactly as before. If something looks wrong, **Targets > Elements > Tools > Restore targets from before 3.0.0** brings back the targets of the active workspace as they were before the upgrade and upgrades them again. The current profiles go to the Recycle Bin, so edits made since the upgrade are dropped.
>
> **Updating from 2.0.1 or older needs one manual step.** The updater in those versions looks for the old file names, so it refuses 3.0.0 ("missing required file"). Update by hand once: with git, close LOYA and run `git pull`. With the release zip, close LOYA, unpack the zip over your LOYA folder, delete `RunNote.py` and `LOYA_Note.py`, and start `RunLOYA.py`. Your `Data/`, `Logs/` and `Backups/` folders are not in the zip and stay as they are. From 3.0.0 on, the in-app updater works again and installs only signed packages.

> **The offline CVE index ships with releases, not with git.** The index (`Assets/cve/cve-index.sqlite.xz`, about 20 MB) is built by [`tools/build_cve_index.py`](tools/build_cve_index.py), is git-ignored, and is included in the release zip and uploaded as a release asset. Download a release to get it out of the box. On a git clone, either build it yourself with `python tools/build_cve_index.py --install-seed` (downloads about 670 MB and needs about 2.2 GB of free disk), or turn on online lookups in Settings > CVE Intel and use **Update index now**, which downloads the whole index from the latest release when it is missing.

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
├── Docs/                    Developer guides, security audit, MCP coverage map and screenshots
└── .claude/skills/          Claude Code skills for working on this repository
```

Created at runtime and never committed: `Data/` (database, settings, stores), `Logs/`, `Backups/` and the virtual environments.

## Development and tests

**Working on the code?** Start with the developer docs in [Docs/](Docs/README.md): architecture, subsystem internals, the development workflow and the project history.

The regression suites need no GUI and no running app. The Python tests are plain `unittest` and use the packages of `Requirements.json`, so run them with the Python of the venv (any Python 3.10+ that has the packages works). `pytest` collects them too if you prefer it (`pytest` is a dev-only dependency and is not in `Requirements.json`).

```bash
python -m unittest discover -s tests -p "test_*.py"
node tests/js/run_all.js
```

<details>
<summary><b>What the suites cover, and testing the Linux code path</b></summary>

The Python suite covers, among others, terminal secret redaction, the terminal job registry lifecycle, background batch execution and concurrency limits, sequential action chains and their stop/continue policies, chain diagrams and script isolation, panel layout persistence, session teardown and process reaping, shell profile validation, saved and recently closed session storage, WSL and shell command mapping, `common_db` schema migrations, encryption at rest and backups, the updater pipeline, AI Roles and the MCP tools, reporting, CVE Intel, the elevated-session handshake, target profiles (catalog, values, the upgrade from 2.0.1, value resolution, ingest, the tool importers with fixtures under `tests/fixtures/importers/`, export and import, element settings), the Tools library, detection and launch argv, projects (store, overview, export and import, terminal binding, report fill and the MCP tools), MCP secret masking, and theme ANSI palette generation.

The Node suite covers the browser-side logic that cannot be reached from Python: incremental versus full terminal rendering across randomised chunk boundaries, shell job-marker parsing and stripping for cmd, PowerShell and POSIX, indicator detection, destructive-command risk rules, fan-out target resolution, tab reordering, scrollback search, terminal dock and resize geometry, split-pane rectangles, splitter clamping and pane-to-pane focus, the persisted workspace shape, the recently-closed list trimming, visible-first polling, job chain grouping and progress, the display of secrets, drafts, the element rule, the command form, the page bars, the order and folds of notes, the Mini Window terminal, the Profiles form and list, the Elements tab, the value picker, Run against targets per profile, the Tools page, its hot keys and `@alias` parsing, and the security audit checks.

**Testing the Linux code path.** Some of the terminal is POSIX-only - the pty, the `TIOCSWINSZ` resize, process groups and signal handling have no Windows equivalent. Those tests live in [`tests/test_posix_pty.py`](tests/test_posix_pty.py) and skip themselves on Windows, so on Linux the ordinary command above runs them with nothing extra to remember.

On a Windows dev machine, WSL2 runs a real kernel and is enough to exercise them. Copy the project into the WSL filesystem first - do not run it from `/mnt/...`, because `Data/` resolves relative to the script and both installs would then share one database, one `settings.json` and one pid file.
```bash
wsl -e bash -lc 'mkdir -p ~/loya-test && cd "/mnt/c/path/to/LOYA" && tar -cf - --exclude=.git --exclude=Data . | (cd ~/loya-test && tar -xf -)'
wsl -e bash -lc 'cd ~/loya-test && python3 -m unittest discover -s tests -p "test_*.py"'
```
A WSL pass is not a Linux pass. It covers the kernel-level behaviour above, but WSLg has no taskbar, no notification daemon and no polkit, so window geometry, `notify-send` and elevation all need a real desktop. Those were confirmed on a real Kali desktop (XFCE on X11); multi-monitor and HiDPI are not yet tested.

</details>

## Contributing

Issues and pull requests are welcome at [github.com/emaldos/LOYA](https://github.com/emaldos/LOYA). Read [CONTRIBUTING.md](CONTRIBUTING.md) first: how to report, how to run the tests and the code style. A few house rules:

- **Windows and Linux both.** Every change must work on both platforms; gate platform-specific code and keep the other platform's behaviour unchanged.
- **Version changes are deliberate.** The current version is 4.0.0; only change `CurrentVersion.info` and `DEFAULT_APP_VERSION` as part of a release.
- **LF line endings.** Do not commit files whose only change is CRLF churn.
- Add a regression test for every fix (Python in `tests/`, browser-side logic in `tests/js/`).

The repository ships [Claude Code](https://claude.com/claude-code) skills in [`.claude/skills/`](.claude/skills) that encode these workflows. They are plain Markdown and shell, so they are useful as checklists even without Claude Code:

| Skill | Use it to |
|---|---|
| [`ng-quality-gate`](.claude/skills/ng-quality-gate/SKILL.md) | **Run before every commit:** `.claude/skills/ng-quality-gate/scripts/gate.sh` runs both test suites, flags CRLF churn, checks the version was not changed by accident and refuses to stage data or secrets. Stage files by name, never `git add -A`. |
| [`linux-ui-audit`](.claude/skills/linux-ui-audit/SKILL.md) | Launch the app under a harness, drive it, query the live DOM and screenshot it, with a checklist of WebKitGTK pitfalls. `seed_demo.py` fills a data folder with fake demo data (the screenshots in this README come from it). |

## Security

- The latest security audit, its findings and their fixes and regression tests are in **[Docs/SECURITY-AUDIT.md](Docs/SECURITY-AUDIT.md)**.
- Use LOYA only against systems you are authorized to test; see [DISCLAIMER.md](DISCLAIMER.md) for what the optional AI features send and to whom.
- Network features are opt-in, go only to fixed hosts over HTTPS, and are refused while the app is locked.
- Please report vulnerabilities privately to the maintainer (for example through GitHub's private vulnerability reporting on the repository) rather than in a public issue.

## Reference

<details>
<summary><b>Update, downgrade and recovery</b></summary>

- Installed version is read from [`CurrentVersion.info`](Cores/Update/CurrentVersion.info) (the legacy `CurentVersion.info` is deprecated and only read as a fallback); updater state is `Cores/Update/state.json`
- The only update source is the official repository, fixed in code (`OFFICIAL_SOURCE_REPO` in [`update_helpers.py`](Cores/Update/update_helpers.py); exact match, forks and look-alike repositories are rejected). No setting, file or environment variable can point the updater anywhere else
- Checks read the latest *stable* GitHub release (drafts and pre-releases are ignored) when `Settings > Update > Enable update checks` is on, at the chosen frequency, a few seconds after launch and then in the background. Offline, rate-limited or "no release yet" checks are silent at launch and explained in `Settings > Update`
- When a newer version is found, the app shows **"LOYA NG X.Y.Z is available"** with the release notes (rendered from the release's Markdown, sanitised; links open in the system browser), the release date and download size, and **Update now**, **Remind me later** (until the next launch or 8 hours), **Skip this version**, and **Release notes on GitHub**. It is also added to the bell, and an OS notification is sent once per version. Nothing is shown over the lock screen, and nothing can be installed while the app is locked
- `When an update is available`: **Ask me** (default), **Download in the background and install on next restart**, or **Only notify** (bell + toast, no pop-up)
- **Update now**: download -> verify -> back up -> close -> apply -> restart, with progress. The package is only accepted if its SHA-256 matches the value published in the release (GitHub's asset digest, a `SHA256SUMS` asset, and/or a `SHA256:` line in the notes - all must agree), it is a release asset of that exact tag, it unpacks safely (no `..`/absolute paths, links, duplicate or oversized entries) and its own `CurrentVersion.info` equals the release version
- Before applying, an encrypted data backup is written to `Backups/` (with the password-wrapped key when encryption at rest is on, or the remembered backup password; with neither, the data copy is skipped and the reason logged, never written unencrypted) and a code snapshot to `Cores/Update/OldVersions/` (the last 2 are kept). The update is applied by a helper process after the app has closed (so no file is in use on Windows) and replaces only `Assets/`, `Cores/`, `UI/`, `AI Template/` and the top-level app files - never `Data/`, `Logs/`, `Backups/`, the venvs or `.git`
- The new version must start and load its UI (plus a startup health check) within 3 minutes. If it does not, the helper restores the code snapshot, restarts the previous version and shows "Update to X failed ... and was rolled back". Your data is never changed by a rollback
- Manual recovery: `python RunLOYA.py --recovery` (restore a data backup, downgrade to one of the last 2 code snapshots, open logs, diagnostics). Logs: `Logs/Update_log.log`, `Logs/Downgrade_log.log`

</details>

<details>
<summary><b>Release publishing (maintainers)</b></summary>

How to publish a LOYA NG release the in-app updater accepts:
1. Bump the version in [`CurrentVersion.info`](Cores/Update/CurrentVersion.info), `DEFAULT_APP_VERSION` in [`update_helpers.py`](Cores/Update/update_helpers.py) and the README, commit, and push to the official repository. The packaged `CurrentVersion.info` **must equal** the release version or the package is refused
2. Tag the commit `vX.Y.Z` (plain `MAJOR.MINOR.PATCH`; `-beta`/`-rc` tags are never installed) and push the tag
3. Build the package from the tag. Asset name must be exactly `<PREFIX>vX.Y.Z.zip`, where `<PREFIX>` is `PACKAGE_ASSET_PREFIX` in [`update_helpers.py`](Cores/Update/update_helpers.py):
   `git -c core.autocrlf=false archive --format=zip --prefix=<PREFIX>vX.Y.Z/ -o <PREFIX>vX.Y.Z.zip vX.Y.Z`
   (one top folder is fine; it must contain `Assets/`, `Cores/`, `UI/`, `LOYA_NG.py`, `RunLOYA.py`, `Requirements.json`, `Cores/Update/CurrentVersion.info`, `Cores/Update/apply_update.py`, `UI/windows/main.html`; no `Data/`, `Logs/`, `Backups/` or venvs; at most 200 MB)
   Then build the offline CVE index and put it into that zip (it is not in git: about 20 MB that changes with every build):
   `python tools/build_cve_index.py --add-to-package <PREFIX>vX.Y.Z.zip`
   This downloads the CVE Program's newest baseline (about 670 MB, SHA-256 checked; needs about 2.2 GB of free disk and takes a few minutes), builds `dist/cve-index/cve-index-YYYYMMDD.sqlite.xz` and adds it to the package as `Assets/cve/cve-index.sqlite.xz` + `Assets/cve/cve-index.json`. Add `--install-seed` to also copy it into your own checkout, and `--nvd-severity` to fill missing severities from the NVD API (slow: about 25 minutes without `NVD_API_KEY`)
4. Create a GitHub Release from the tag (not a draft, not a pre-release), write the "what's new" notes in Markdown in the release body - this is what users see in the update window - and upload the zip. Also upload `dist/cve-index/cve-index-YYYYMMDD.sqlite.xz` as a second asset: installs whose index is missing or too old for daily updates download it from the latest release (checked against GitHub's SHA-256 digest for the asset)
5. SHA-256: GitHub records a `sha256` digest for every uploaded asset automatically, and the updater uses it. Optionally also upload a `SHA256SUMS` asset (`sha256sum <PREFIX>vX.Y.Z.zip > SHA256SUMS`) and/or add a line `SHA256: <hex>` to the notes; if you do, every value must match or the update is refused
   Sign the zip and upload `<PREFIX>vX.Y.Z.zip.sig` next to it: `python tools/sign_release.py sign <PREFIX>vX.Y.Z.zip --private-key <path>` (check it with `python tools/sign_release.py verify <PREFIX>vX.Y.Z.zip`). From 3.0.0 on the updater refuses a package without a valid signature. The key pair is made once with `python tools/sign_release.py keygen --private-key <path outside the repository>`; the passphrase protected private key stays offline, and the printed public key goes into `RELEASE_PUBLIC_KEYS` in [`release_signature.py`](Cores/Update/release_signature.py) before the release is built. While that tuple is empty the updater refuses every update
6. Every release must keep `update.launch_ready` being called when the UI loads (`UI/js/components/update-notice.js`); without that confirmation the updater treats the new version as failed and rolls it back

What the checks protect against: the SHA-256 comes from the same GitHub release as the package, so it catches corrupted, truncated or swapped downloads and a tampered CDN or redirect target. The Ed25519 signature (signed text `LOYA-NG release signature v1`, the asset name and its SHA-256) also stops someone who can publish releases in the repository (a stolen GitHub account or token), because they do not hold the offline private key.

Release asset contents: `Assets/`, `UI/`, `Cores/`, `AI Template/` (hand-authored `.md` templates that "AI Prompt Templates" in Settings reads at runtime, with a built-in fallback if this folder is missing - see `templates_service.py`), `LOYA_NG.py`, `RunLOYA.py`, `Requirements.json`, `README.md`, `LICENSE`.
Never include: `Data/`, `Logs/`, `Backups/`, `.venv_windows/`, `.venv_linux/`, `Cores/Update/OldVersions/`, `Cores/Update/state.json`, `Cores/LOYA_Chat/`.

</details>

<details>
<summary><b>Runtime paths</b></summary>

- Database: `Data/Note_LOYA_V1.db` (with encryption on, its wrapped key is `Data/Note_LOYA_V1.key`)
- Notes metadata: `Data/notes_meta.json`
- Settings: `Data/settings.json`. A file that cannot be read is never overwritten: the launcher keeps a copy beside it (`settings.json.broken-<date>`) and opens the recovery console, so you can restore a backup or repair the file
- External Agents (workspaces, isolated agent config, usage, CLI connection tokens): `Data/external_agents/`
- Profiles (targets): `Data/Targets.json`, other workspaces under `Data/Profiles/<id>/`. A workspace above 200 profiles or 2 MB is stored as a manifest in `Targets.json` and one document per profile in `targets/<id>.<generation>.json` beside it (`AppDocs` rows with encryption at rest); the copy from before the split is in the `ProfileStoreBackups` table
- Elements of a workspace: `Data/target_values.json`
- Element and port settings: `Data/profile_config.json`
- Tool library (your tools, built-in changes, hot keys, last detection): `Data/tools.json`
- Copy of the targets from before 3.0.0: the `TargetsV1Backup` table of the database
- Quick Space: `Data/QuicSpace.json`
- Terminal sessions and layout: `Data/terminal_sessions.json`
- Offline CVE index: `Data/cve_index/cve_index.sqlite` (public data, rebuilt from `Assets/cve/cve-index.sqlite.xz`; left out of data backups)
- Backups: `Backups/`
- Logs: `Logs/`. Diagnostics: `Logs/exit_trace.json` (session marker), `Logs/exit_trace.log` (unexplained exits), `Logs/gtk_messages.log`
- Restore journal: `Data/.loya_backup_restore/` (only while a restore runs or after one was cut off)
- Scope, tags, credential checks, project checklists, time and element values, schedules and team sync state: tables of the main database
- Update runtime: `Cores/Update/`
- Code snapshots: `Cores/Update/OldVersions/`

</details>

<details>
<summary><b>Version history</b></summary>

- **3.0.0**: the entry files are `RunLOYA.py` and `LOYA_NG.py` (2.0.0 and 2.0.1 update by hand once), targets become profiles with the Profiles, Elements and Data tabs, the value picker, 26 import formats with Nessus, OpenVAS, Burp, ZAP, nikto, testssl.sh, sslscan, gobuster and feroxbuster, the Tools page, Projects with checklists, time and per project values, a scope guard, tags across every kind, a host graph, a credential reuse matrix, scheduled runs, diagnostics, team sync, LAN team chat, one Protection choice, big workspaces, signed updates, an audit log hash chain and atomic restore. See [Docs/HISTORY.md](Docs/HISTORY.md#300).
- **2.0.1**: Quick Run merged into Commands with a centred card, page bars on Commands, Targets and CVE News, one rule for elements with Ignore and Element, a new command form, the heading fold fix, Focus mode, drag to order categories and notes, Delete Group with a typed confirmation, saves that cannot overwrite each other, secrets shown as dots, short terminal session names and side choice, a terminal in the Mini Window, CVE News cards, AI index notes with link buttons, category and element tools, CMD jobs that end with their exit code, tests that keep to a temporary folder, and a new logo. See [Docs/HISTORY.md](Docs/HISTORY.md#201).
- **2.0.0**: terminal jobs keep running after LOYA closes or crashes and are attached again on the next start, scan import into Targets (nmap, masscan, nuclei, ffuf), a Loot store with hash identification, `[[` note links and notes tied to targets, CVSS 4.0, ATT&CK and EPSS on findings, report version compare, UI zoom and reduce motion, AI Futures dataset export, the Archive, no console windows on Windows, and a full security audit. See [Docs/HISTORY.md](Docs/HISTORY.md#200).
- **1.0.4**: "Export my work" replaces the full Data/ export: it carries only your notes, commands, Quick Run items, targets and elements, reports, chains and diagrams (run history optional, settings opt-in), never API keys, connection tokens, the audit log or machine state, and can be protected with a password; Import previews the file and merges or replaces. Every full backup is now encrypted with a password (or the encryption-at-rest PIN) and restore always asks for it. Backups and exports no longer include the Claude Code / Codex connection tokens.
- **1.0.3**: the launcher notices when the system Python changes under an existing install (for example Kali moving from Python 3.13 to 3.14) and rebuilds the virtual environment by itself, rebuilds it when its Python no longer starts, ties the "requirements up to date" cache to the Python version, checks that pywebview really imports, and reports an app that stops right after starting with the real error instead of "LOYA NG is running".
- **1.0.2**: fixes full terminal tabs (Open in terminal for Codex and Claude Code) closing at once with "[process exited]" on Windows, lists every AI provider in the AI panel grouped as Connected, Available and Not set up with the connected ones first, and writes version files with LF line endings.
- **1.0.1**: fixes the Windows data hardening that could lock users out of their own `Data/` files (installs hit by it repair themselves on the next start), makes every AI write changeable command values as `{Element}` placeholders that reuse existing elements, adds full terminal mode with xterm.js (Claude Code, Codex, vim and htop run inside LOYA tabs), a terminal right click menu, crash diagnostics, a launcher startup screen, demo chain diagrams, smoother CLI connection setup and the developer docs in `Docs/`.
- **1.0.0** (LOYA NG): resets the version numbering to mark the first stable release under the NG name. Its feature set is a strict superset of everything through 6.0.0 below. New since 6.0.0: real encryption at rest, freeform tags, a backlinks / note graph view, a resizable Terminal extension (CMD / PowerShell / shell sessions with in-app elevation), and a resizable AI extension (Ollama / LM Studio / hosted-API / external-MCP provider connections, live chat with tool-calling, an MCP server exposing the app's own operations as tools for any MCP client, and a granular AI Roles & Permissions system with Delete off by default), plus Reporting, Chain Diagrams and CVE Intel.
- **6.0.0** replaced the PyQt6 desktop UI with a local HTML/CSS/JS interface rendered in its own native window via `pywebview`, plus a customizable Dashboard. Every other feature area carried over with full functional parity, with one deliberate exception: the original's Notes/Commands HTML, PDF and structured-Markdown import-export formats (Qt-dependent) were retired. Linux/WebKitGTK was implemented and confirmed on real Linux hardware (Kali rolling, XFCE on X11 with xfwm4).
- **5.1.2** was a bug-fix patch: the launcher's already-running check no longer terminates the open app on Windows, stale PID files are detected and cleaned up, theme icon paths work from any working directory, page modules load under unique names, deprecated `datetime.utcnow()` usage was removed, and `cryptography` was updated from 42.0.5 to 48.0.1.
- **5.1.1** was a quality and compatibility release: sortable columns across all tables, Linux bug fixes, correct `{PLACEHOLDER}` detection that ignores shell `{}` and JSON braces, a themed update screen, and launcher improvements (log rotation, deps fingerprint cache, `--skip-update`, already-running detection, broken venv auto-cleanup).

**The 6.0.0 -> 1.0.0 version reset.** The updater only ever offers or accepts a release whose version compares strictly greater than the installed one (`compare_semver` in `Cores/Update/update_helpers.py`). Going from `6.0.0` down to `1.0.0` is therefore a downgrade as far as that comparison is concerned, so an install still on a `5.x`/`6.0.0` build will never see `1.0.0` offered through the in-app updater. This is deliberate: the `6.x` -> `1.0` jump is a one-time fresh install. From `1.0.0` onward, normal semver comparisons apply.

</details>

## License

LOYA NG is released under the **LOYA NG Community License (Honor-Based)**, a permissive MIT-style license with a non-binding community request: if you sell or commercially distribute a copy, please notify the creator (emaldos), agree on a fair share, and keep the creator credited. See [LICENSE](LICENSE) for the full text.

Use LOYA NG only against systems you own or have written permission to test; you are responsible for how you use it. Bundled data, fonts, icons and libraries keep their own licenses: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

"LOYA" stands for "Language Of Your Attack".

**Links:** [Repository](https://github.com/emaldos/LOYA) | [Issues](https://github.com/emaldos/LOYA/issues) | [License](LICENSE) | [Disclaimer](DISCLAIMER.md) | [Security audit](Docs/SECURITY-AUDIT.md) | [MCP coverage](Docs/MCP-COVERAGE.md)
