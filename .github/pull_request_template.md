## What this changes
## Why
Closes #
## How I tested it
- [ ] Python tests for the area I touched (`python -m unittest discover -s tests -p "test_<area>.py"`)
- [ ] JS tests if I touched `UI/js/` (`node tests/js/run_all.js <runner>`)
- [ ] `python tools/ci_checks.py` and `python tools/secret_scan.py --all` pass
- [ ] Tested on Windows
- [ ] Tested on Kali or another Linux
## Checklist
- [ ] A test that fails before this change and passes after it
- [ ] Code style kept: no blank lines, no comments, full names, separate HTML, CSS, JS and Python files, local assets only
- [ ] LF line endings, no CRLF only changes
- [ ] Version files not changed
- [ ] No secrets, real client data, `Data/`, `Logs/` or `Backups/` in the diff
- [ ] No AI co-author or attribution lines in the commits, and commits use a noreply email
- [ ] Safety rules kept (scope guard, AI Roles, secrets masking, audit log, lock, OSINT gates)
## Screenshots
For UI changes, before and after, with demo data only.
