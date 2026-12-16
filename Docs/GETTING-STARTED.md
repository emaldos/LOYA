# LOYA NG in 10 minutes
New here from Discord? This page takes you from nothing to a first report. Use a lab target you are allowed to test, or the demo values below (`demo.example.com`, `192.0.2.10`).
## 1. Install (2 minutes)
You need Python 3.10 or newer.
### Windows
Run this in PowerShell. Windows 10 and 11 already have the Edge WebView2 Runtime in most cases.
```powershell
git clone https://github.com/emaldos/LOYA.git
cd LOYA
python RunLOYA.py
```
### Kali Linux
```bash
sudo apt install python3-venv python3-pip python3-gi gir1.2-webkit2-4.1 gobject-introspection
git clone https://github.com/emaldos/LOYA.git
cd LOYA
python3 RunLOYA.py
```
### Good to know
- No git? Download the `LOYA-NG-vX.Y.Z.zip` of the latest release on GitHub, unpack it and run `RunLOYA.py` the same way. The release zip also holds the offline CVE index.
- The first start builds a local venv and installs the packages, so it takes a minute or two. Later starts are fast.
- On Kali, `python3 RunLOYA.py --install-cli` adds a `loya` command so you can start it from any folder.
- If it does not start, run `python RunLOYA.py --recovery` or `--diagnostics`.
## 2. First start and protection (1 minute)
- LOYA opens on the **Dashboard** and a short tour shows the main pages. Follow it or skip it.
- Open **Settings > Security** and pick a **Protection** level:
  - **Off**: no password, data not encrypted.
  - **Password lock**: a password at start and after auto-lock, data not encrypted.
  - **Password + encryption** (recommended): a password at start and after auto-lock, and the database is encrypted at rest.
- For real client work pick **Password + encryption**. Use a passphrase of at least 10 characters and keep it safe: without it the data cannot be read. `python resetPIN.py` only helps while encryption is off.
## 3. Create a target (1 minute)
- Open **Targets** in the bottom bar. It has three tabs: **Profiles**, **Elements** and **Data**.
- Click **New profile**, give it a name (for example `ACME web`), pick its kind and add a host such as `192.0.2.10`.
- Click **Set live**. The title bar now shows **Live: ACME web**. Every command, note and terminal run fills its elements such as `{IPv4}` or `{Port}` from the live profile.
- Profiles live in a **Workspace**. The **Workspace** button makes one per engagement when you need it.
## 4. Create a project (1 minute)
- Open **Projects** and click **New**. Give it a name, the client and a scope reminder.
- Use **Link...** to add the `ACME web` profile. The **Overview** tab now shows the target, and later its report, notes, runs and evidence.
- From the project you can **Open terminal** with a tab bound to the project: its runs land on the project timeline.
## 5. Run a command from the library (2 minutes)
- Open **Commands** and click **New Command**. Type `nmap -sV -oX acme.xml {IPv4}` and save. `{IPv4}` turns green: it is an element.
- Turn on **Fill for live target**. The row now shows `nmap -sV -oX acme.xml 192.0.2.10`.
- Click the command to open its card and press run. The built-in **Terminal** opens and runs it. Ctrl+click on a row runs it directly.
- Want a ready made tool instead? The **Tools** page has 40 built-in Kali tools. **Detect installed tools** finds the ones you have.
- On Windows, Kali tools run in Kali on WSL: **Settings > Extensions > Kali Linux on WSL** walks you through the setup.
## 6. Take a note (1 minute)
- Open **Notes** and click **Add New Note**.
- Type as you would in Markdown: `# Recon`, `- item`, `**bold**`. Type `/` for the block menu: command blocks, finding callouts, credentials (masked), tables and checklists.
- Paste the command from step 5 as a command block. It copies with one click and fills from the live target.
- Save. Notes can be grouped (`ACME/Recon`), tagged and linked to each other.
## 7. Import a scan (1 minute)
- When the nmap job in the terminal finishes, its block offers **Import output to profile**. That is the fastest way.
- Or open **Targets > Profiles**, click **Import > Scan output** and pick the file (`acme.xml`). The format is detected (nmap, masscan, Nessus, OpenVAS, Burp, ZAP, nuclei, httpx and many more).
- The preview shows what will change. Apply it, and the hosts, ports and findings land in the profile. **Undo this import** in the profile's import log takes it out again.
## 8. Make a report (1 minute)
- Open **Reporting** and click **New report**. Pick a template (Web App, Internal Network, External Network and others), the project and its target. **Fill from profile** copies the client, dates and scope.
- Add findings with severity and CVSS, link CVEs from CVE Intel, and add evidence saved from terminal jobs.
- Click **Export** and pick PDF, Word, HTML or another format. Secrets and credentials are masked by default.
## Next steps
- **Backups**: Settings > Backup writes encrypted `.loyabak` files. Turn on automatic backups.
- **AI**: Settings > AI connects Claude Code, Codex or Hermes Agent through the local MCP server. AI Roles decide what the AI may read and change.
- **Chains** turn a list of commands into an automated run with approvals.
- **CVE Intel** searches every published CVE offline.
- Read the [README](../README.md) for every page in detail, and [CONTRIBUTING.md](../CONTRIBUTING.md) to report a bug or send a fix.
- Only test systems you are allowed to test. See [DISCLAIMER.md](../DISCLAIMER.md).
