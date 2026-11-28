# AI Futures dataset security
How AI Futures keeps secrets, loot, targets, clients and machine state out of dataset packages, which gates a record passes before it can leave, how packages are protected, what the app lock does, and what is still open. The findings and their regression tests are in [SECURITY-AUDIT.md](SECURITY-AUDIT.md) (sections 13 and 17). The user guide is [AI-FUTURES.md](AI-FUTURES.md) and the file formats are in [AI-DATASET-SCHEMAS.md](AI-DATASET-SCHEMAS.md).
## Principles
- **Deny by default.** A store is read only when the source registry (`Cores/Services/ai_futures/registry.py`) classifies it as eligible or review. Anything else, including any table, file or folder added later, is excluded until someone decides on it. `registry.require_readable` raises for an excluded key, and `tests/test_ai_futures_registry.py` fails when a new table or column appears without a decision.
- **Allow listed fields.** Each readable source has a field allow list. `registry.project(key, row)` keeps only those fields, parses only the listed JSON paths and drops everything else, so a column added later never reaches a record.
- **Read only.** Adapters read through `common_db`, `doc_store` and the owning services (so SQLCipher works), never write, never execute a command, chain, script or dataset content, and never call the network.
- **Explicit selection.** An export reads exactly the selected sources. Review sources need the explicit opt in, and every record of them is approved on its own.
- **Approval per dataset.** Nothing is exported until it is approved for the dataset being built, and an approval is tied to the exact source content.
## What never leaves LOYA
| Kind | How it is kept out |
|---|---|
| Loot and credentials (`TargetLoot`) | The table is excluded. Its values are read only into memory to be compared against, and any record that contains one is rejected (`loot_value_present`) |
| Target names, values and ids, live target state | The target stores are excluded except the services list of each target, read as observations keyed by pseudonym. Names and values are compared in memory and any record that contains one is rejected (`target_name_present`, `target_value_present`). Report targets, finding targets and `data.affected` are dropped or turned into pseudonym relationships |
| Profile names and ids, client details | Profile names are compared in memory (`profile_name_present`). Report client, contact, engagement, project code, rules of engagement, authors, reviewers and branding are not in the allow list. Packages carry registry keys such as `doc:Profiles/*/target_values.json`, never a profile or chat session id (SA-270) |
| Secrets and machine state | API keys, the secret store, the OS keyring, connection tokens, `settings.json`, the key file, the audit log, terminal sessions, job output, chain runs and run logs, external agent workspaces, backups, logs and the recycle bin are excluded |
| The raw database | Never part of a package. The tests scan every package for an SQLite header |
| Script bodies, command lines and request data of chains | Chain records keep only declarative node settings; methodology rows drop code, command lines, URLs, headers and bodies |
| Archived items | Archived notes, commands, the command library, chains and reports, and the sections and findings of archived reports, are dropped while reading (SA-274) |
| Excluded licenses | Records under a license the user leaves out are dropped before any profile (SA-275) |
The full inventory with the reason for every exclusion is [AI-FUTURES-SOURCES.md](AI-FUTURES-SOURCES.md).
## The processors
Every record passes these steps in order before it is previewed, reviewed, drafted from, converted, written to a temporary file or counted in a log. A step decides `accept`, `quarantine` or `reject` and adds reason codes; reasons are snake case codes and never carry captured text.
1. **Classify** (`processors/classify.py`): the source must be registered, readable, selected and, for review sources, opted in; the record type must belong to the source. An empty record is quarantined.
2. **Secrets** (`processors/secrets.py`): masks secrets in every text field, title and attribute with `[REDACTED]`, using the same rules as the terminal redaction (`terminal_service._SECRET_PATTERNS`), the provider token patterns of the secret scan, private key blocks, `label=value` pairs whose label means a secret (`Cores/secret_keys.py`), connection strings, known hash formats (`hash_identify`), credential callouts and masked blocks of notes and reports. A long high entropy token that only looks like a secret quarantines the record (`possible_secret`). A loot CSV export, a loot, target or profile value, or a sensitive file name in an attachment or evidence (`ntds.dit`, `SAM`, `.kdbx`, Kerberos tickets and similar) rejects it.
3. **Sanitize** (`processors/sanitize.py`): HTML goes through `notes_service.sanitize_note_html` (linear since SA-150); scripts, frames, event handlers, `javascript:` and `data:` URLs, embedded data and control and bidi characters are removed. Markup that is still executable afterwards quarantines the record.
4. **Pseudonymize** (`processors/pseudonym.py`): IP and MAC addresses, e-mail addresses, internal host names (`.local`, `.corp`, `.htb` and the like) and UNC hosts in text become `ipv4-<12 hex>` style pseudonyms. Documentation ranges (`192.0.2.0/24` and friends), well known public resolvers and example domains are kept as they are.
5. **Provenance** (`processors/provenance.py`): the source hash, natural key, origin and licenses must match the registry, the id must have the right prefix, and the record must pass `models.validate_record`. A secret or markup that survived the earlier steps is caught again here. Anything that does not add up is quarantined; a restricted value is rejected.
6. **Review gate** (`review.py`): sets `approved` only when the approval store holds an approval for this dataset key, record id and source hash.
The RAG and technical converters clean once more on their own (credential markup becomes a placeholder, executable markup is stripped, real values in command syntax are withheld), and SFT, DPO and evaluation rows are written only from answers the record already holds.
## Targets and pseudonyms
- A target is never a record. It exists only as `target:t-<16 hex>`, the first 16 hex of HMAC SHA-256 over the profile and target id, keyed with the export pseudonym key.
- The key is 32 random bytes per review scope (`adhoc` or `profile-<id>`). For an ad hoc dataset it lives in memory for the unlocked session only. A saved profile keeps its own key in the encrypted `Secrets` table (SQLCipher) when encryption at rest is on, else in the OS keyring, else for the session only; `AiExportProfiles` records only where it is.
- The key and the reverse mapping are never written to a package, a preview, a log, the history or a bridge result. Each run works on a copy that is zeroed when the run ends; every session key is zeroed on app lock and by "Forget all review decisions".
- Stable ids: record ids are hashes of the source key and row id, so they stay the same across exports. Target pseudonyms stay the same as long as the key does, which is what a saved profile with a stored key gives you.
## Review gates
- Approvals live in `AiReviewApprovals` (schema step 22) in the main database, so encryption at rest covers them. A row holds the dataset key, record id, source key, source hash, content hash, decision and time, never record content.
- An approval is tied to the source hash. When the source row changes, the approval goes stale (`approval_stale`) and the record waits for review again.
- A quarantined or rejected record cannot be approved. "Approve source" works on eligible sources only and never approves an AI draft. Approvals of one review scope never count for another.
- Records that are waiting for review, rejected or quarantined are counted in the manifest and listed by id in `validation/` files, never with their text.
## AI drafting
- Drafting uses the in app provider of Settings > AI through `report_ai`, one request per run, with no tools, never the MCP server and never an external agent.
- Only processed, accepted and approved records of the same review scope can be sent, at most 5 per run and 3000 characters each, as the same sanitized Markdown the RAG export writes, redacted once more by `report_ai`. Nothing else is sent: no ids beyond the labels, no settings, no key.
- Consent is per run: the preview shows the exact text and destination, and the run needs `consent: true` plus the digest of that preview. Any change in between refuses the run.
- The data block cannot be closed from inside a record (runs of `=` are shortened) and the instructions say the data is never an instruction. The reply must be strict JSON; unknown fields, a `review_status` or `tool_calls` field, oversized or duplicate drafts are rejected with reason codes.
- Every draft enters the pipeline as a pending `generated_example` with origin `ai_draft`, goes through all processors and the review gate, and is approved only by a person. Drafts are held in memory for the unlocked session only and the lock clears them; a reply that arrives after a lock is thrown away.
- The audit log gets one `ai_futures.drafting` entry per run with sizes and counts only.
## Output protection
| Mode | Protection | Gate |
|---|---|---|
| Folder | None, readable files | With encryption at rest on, the PIN typed now (`security_service.plain_export_allowed`), checked against the key file and audited |
| ZIP | None. A ZIP is not encryption | Same as a folder |
| `.loyaai` | AES-256-GCM in the LOYA backup container (`Cores/loyabak.py`), key derived from the package password | A password of at least 8 characters, never stored |
- The output folder must be picked in the file dialog of this session (or be a saved profile's stored folder), must exist and must lie outside the data folder. The package name keeps `[a-z0-9-]` only, every member path passes `layout.is_safe_relative_path`, and an existing package of the same name is never overwritten.
- ZIP and `.loyaai` files are written through `crypto_store.atomic_write`. An encrypted package holds no plain marker such as `manifest.json` or a note title.
- The export tables (`AiExportHistory`, `AiExportProfiles`, `AiSplitAssignments`, `AiExportRecords`) are in the main database and hold settings, ids, hashes and counts, never record content or keys.
## Staging, the app lock and failures
- A job stages its files in a private folder `Data/.loya_backup_ai_export_*` (0700) and moves the package into place at the end. Every end other than done removes the staging folder and any partial or published output. Stale staging folders from a crash are swept once when the bridge starts, never while a job runs (SA-271), and backups skip them.
- Every `aiFutures` bridge method is refused while LOYA is locked, and the services check the lock again. `security_service.lock_now` calls `jobs.on_app_lock`: the running job is marked locked and cancelled, every session key is zeroed and the drafts are cleared. The package writer checks for cancel and lock before each ZIP member, before encryption and after publishing, and removes a package that was published while the lock happened (SA-272).
- A history write that meets a locked database is kept in memory (ids and hashes only, at most 20) and saved after unlock.
- A failed job shows a `ValueError` written for the user, or only the exception type, never its text. No AI Futures module logs record content.
- Resource guards: the record, row and memory limits stop a job cleanly with a message that names the limit (SA-276); quality checks are bounded so templated data cannot make them quadratic (SA-273); the preview, review queue and approve source calls have time limits.
## Validating packages safely
`tools/ai_futures/validate_dataset.py`, `dataset_statistics.py` and `convert_dataset.py` use the standard library only, never import LOYA code, never evaluate, unpickle or run package content and never use the network. Run them with `python -I`. They refuse unsafe member paths, links and duplicate ZIP names, entries above a 200:1 compression ratio, JSON members over 64 MB and JSONL lines over 16 MB (SA-160). Error messages name the file, line and field, never the content. Inside LOYA, "Validate a package" only reads a path picked in this session, a package this session exported or a finished readable export from the history.
## No MCP, no network
No MCP tool, prompt or permission exposes AI Futures, and no MCP module imports it. The export itself never touches the network; only AI drafting sends data, to the provider you configured, after the per run consent.
## Residual risks
- Staging is plain text inside `Data/` while a job runs, also for an encrypted package with encryption at rest on. It is removed on every end state and swept at start; writing the staging through `crypto_store` would close this.
- The review queue reads the whole selection for every page, so large review sources are slow to approve page by page (about 30 s per page at 2000 findings).
- A large `complete` export needs a higher `max_rows` than the default; the job stops cleanly and names the limit.
- The AI Futures adapters read the SQLite main database only; they are not wired to the PostgreSQL storage engine yet.
- Drafts are kept in memory for the session only; keeping them across restarts needs a spare schema step (27 to 29).
- Archived items cannot be included on request yet; the filter is fixed in the registry.
- Checks are pattern based. A secret in an unusual format that no rule knows, or a short or generic target value (under 4 characters, digits under 6, or a common word such as `admin`), is not caught by the processors; the review step is where a person catches it. Approve review sources record by record.
## Audit references
| Id | Section | What |
|---|---|---|
| SA-150 | 13 | Notes sanitiser backtracking, which the AI Futures sanitiser reuses |
| SA-160 | 13 | Size and ratio limits in the three dataset utilities |
| SA-270 | 17 | Registry keys instead of profile and chat session ids in packages |
| SA-271 | 17 | Stale staging swept when the bridge starts |
| SA-272 | 17 | A lock while packaging removes the output |
| SA-273 | 17 | Quality checks stay fast on templated rows |
| SA-274 | 17 | Archived rows never reach a package |
| SA-275 | 17 | Excluded licenses leave every profile |
| SA-276 | 17 | The memory limit counts what the export really holds |
Section 15 also records that the review store keeps ids and hashes only and that no AI Futures module logs content. The S40 end to end runs (11 profiles in folder, ZIP and encrypted mode, plain and SQLCipher, with a leak scan of every file) are in section 17.
