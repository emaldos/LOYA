# Contributing to LOYA NG
Thanks for helping. LOYA NG is a local pentest notebook for Windows and Kali Linux. Bug reports, ideas, questions and pull requests are all welcome. The owner reviews everything and decides what goes in and when.
## Report a bug
- Open an issue with the **Bug report** form. It asks for the LOYA version, your system, the steps and what happened.
- Find your version on the title bar badge or with `python RunLOYA.py --version`.
- `python RunLOYA.py --diagnostics` prints the last start record and exit trace. Paste it when LOYA crashes or does not start.
- Logs are in `Logs/`. Before you paste anything, remove passwords, tokens, keys, hashes, client names, IP addresses and host names of real engagements. Use demo or made up values.
- One problem per issue. Search the open issues first.
## Report a security issue
- Never open a public issue for a security problem.
- Use private vulnerability reporting: the **Security** tab of the repository, then **Report a vulnerability**.
- [SECURITY.md](SECURITY.md) lists what is in scope and what to include. You get an answer within 7 days.
## Ask for a feature or ask a question
- Use the **Feature request** or **Question** form.
- Say what you want to do and why. A short example of your workflow helps more than a long design.
## Set up
1. Install Python 3.10 or newer and Git.
2. Windows: the Edge WebView2 Runtime (most Windows 10 and 11 machines have it). Kali and other Debian based systems: `sudo apt install python3-venv python3-pip python3-gi gir1.2-webkit2-4.1 gobject-introspection`.
3. Clone and start it once. The first start builds the venv (`.venv_windows` or `.venv_linux`) and installs the pinned packages from `Requirements.json`.
```bash
git clone https://github.com/emaldos/LOYA.git
cd LOYA
python RunLOYA.py
```
On Kali use `python3 RunLOYA.py`.
4. In your clone, once: `git config core.autocrlf false` and `git config core.hooksPath .githooks`. The hook runs the secret scan on every commit.
5. Optional: install Node.js 22 for the browser side tests.
6. Your `Data/`, `Logs/` and `Backups/` folders sit next to the code. They are git ignored. Never commit them.
## Run the tests
Windows (PowerShell):
```powershell
.venv_windows\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
node tests/js/run_all.js
```
Kali:
```bash
.venv_linux/bin/python3 -m unittest discover -s tests -p "test_*.py"
node tests/js/run_all.js
```
- Run one Python file through discovery too: `-m unittest discover -s tests -p "test_flow_nodes.py"`. Discovery loads `tests/_isolate.py`, which keeps the tests away from your real `Data/`.
- `node tests/js/run_all.js notes_pro.js` runs only the JS runners you name.
- The full Python suite is slow (well over half an hour). Run the files for your area while you work and the full suite before you open a pull request.
- `tests/test_posix_pty.py` runs on Linux only and skips on Windows.
- Checks the GitHub workflow runs on every push and pull request, run them locally too:
```bash
python tools/ci_checks.py line-endings
python tools/ci_checks.py version
python tools/secret_scan.py --all
```
- The workflow (`.github/workflows/tests.yml`) runs the suites on Windows and Ubuntu with Python 3.12, 3.13 and 3.14 and Node 22.
More detail: [Docs/DEVELOPMENT.md](Docs/DEVELOPMENT.md) and [Docs/ARCHITECTURE.md](Docs/ARCHITECTURE.md).
## Code style
The code base is compressed on purpose. Match it.
- No blank lines, no comments, no docstrings. Names say what the code does.
- Full readable names: `elapsedSeconds`, not `es`.
- HTML, CSS, JS and Python live in separate files. No inline `<script>`, `<style>` or `style=`.
- One CSS rule per line.
- Local assets only. No CDN scripts, fonts or icons. Vendored libraries go in `UI/vendor/`, icons in `Assets/icons/`.
- LF line endings. Never commit a file whose only change is CRLF.
- No em dash or en dash in code, docs or messages.
- Every change works on Windows and Linux. Gate platform code and leave the other platform as it is.
- JS calls Python only through `bridgeCall`.
- Never hand edit generated files: `UI/css/theme.css`, `UI/js/theme-tokens.json`, `UI/js/appearance-boot.js` and `UI/js/components/flow-catalog.js`.
- Keep every safety rule: the scope guard, AI Roles, secrets masking, the audit log, the app lock and the OSINT gates.
- Add a test for every fix: Python in `tests/`, browser side logic in `tests/js/`. The test fails before the fix and passes after.
- Do not change the version files (`Cores/Update/CurrentVersion.info`, `CurentVersion.info`, `DEFAULT_APP_VERSION`). The owner changes them for a release.
## Commits
- Short subject in the form `fix: ...`, `feat: ...`, `test: ...` or `docs: ...`, then a short body if needed.
- No AI co-author or attribution lines (`Co-Authored-By` an AI, "Generated with ..."). You are the author of what you send.
- Commit with your GitHub noreply address (GitHub Settings > Emails > Keep my email addresses private), not a private email.
- Stage files by name. Never `git add -A`.
- Never commit secrets, real client data, `Data/`, `Logs/`, `Backups/`, `.env` or key files. Never bypass the hook with `--no-verify`.
## Pull requests
- Pull requests are welcome. For anything bigger than a small fix, open an issue first so we can agree on the idea before you spend time on it.
- One topic per pull request. Fill in the template.
- Say how you tested it and on which system (Windows, Kali, other Linux).
- The owner decides what is merged, changes it if needed, and picks the release it ships in.
## License
By contributing you agree that your work is released under the [LICENSE](LICENSE) of this repository.
