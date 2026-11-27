# PostgreSQL migration: design and storage audit
Design for plan item N9 (sessions S43 to S49), written in S43 on 2026-11-28 against `dev/v2.0.0` at 790e981 (schema 21, version 1.0.4). It is an audit and a proposal: nothing in the app changes how it stores data yet. **Every decision in this document is waiting for the owner's sign-off** (see [Decisions](#decisions-waiting-for-the-owners-sign-off)); S45 must not start before they are answered.
## Summary
- `tools/sql_dialect_audit.py` scans `Cores/`: 122 Python files, 34 of them run SQL, 649 `execute` calls, 687 SQL statements plus 28 SQL fragments. It reports 851 findings: 147 that must be rewritten, 412 that the storage layer can translate mechanically, 265 that need a review, 27 informational.
- The SQL is narrow SQLite: `?` placeholders (995 in 388 statements), 31 `AUTOINCREMENT` tables, 25 `sqlite_master` lookups, 24 `PRAGMA`s, 21 `lastrowid` reads, 4 `INSERT OR REPLACE`, 5 `COLLATE NOCASE`, 7 `rowid`, one FTS5 index (the CVE index only). No SQLite JSON or date function is used anywhere: JSON is parsed in Python and dates are ISO 8601 text.
- The biggest porting risk is not syntax: 203 `execute` calls sit inside `try` blocks that swallow the error. On SQLite the transaction carries on; on PostgreSQL the first error aborts the transaction and every later statement fails until rollback.
- 19 `doc_store` patterns (16 distinct stores) get a table design below. `settings.json`, the CVE index, logs, backups, attachments, job output and the agent folders stay files.
- Recommended, waiting for sign-off: embedded PostgreSQL as the default when encryption at rest is off, installed or remote servers as advanced options, SQLite kept as a supported engine, and encryption at rest kept on SQLite with SQLCipher (option B). Option A (secret columns encrypted in the app) would leave notes, reports, evidence, chats and scrollback readable in `Data/pg/`.
- Bundling: the Zonky `embedded-postgres-binaries` builds on Maven Central (PostgreSQL 18.7.0: 24.4 MB Windows, 14.4 MB Linux, compressed) fit every Python version LOYA supports and keep the release zip well under the 200 MB updater limit. `pgserver` does not cover Python 3.13 and 3.14. Details in [Bundling options](#bundling-options-checked).
## How the inventory was made
- Run `python tools/sql_dialect_audit.py` for the full list, `--format summary` for the counts, `--format json` for tooling and `--check` for CI. It is standard library only.
- It parses every file with `ast`, joins string literals, f-strings, `+` chains, `%` and `.format()` templates, and treats a string as SQL when it starts with an SQL statement keyword (statement) or a clause keyword such as `WHERE`, `ORDER BY` or `ON CONFLICT` (fragment). Docstrings are skipped. Line numbers are the line of the statement, or of the match inside a single multi line literal.
- Each finding has a level: `rewrite` (must change, or move into the storage layer), `layer` (the S44 layer translates it with no caller change), `review` (same syntax on both engines but different behaviour, or a pattern that breaks PostgreSQL transactions), `info` (SQL built elsewhere, check by hand).
- `--check` exits 1 when findings at the fail levels (default `rewrite`) appear outside the allowed files. The built in allowed list is `Cores/db_driver.py`, `Cores/db_dialect.py` (S44), `Cores/storage_migration.py` (the SQLCipher toggle), `Cores/Services/cve_index.py` and `Cores/Services/cve_index_updater.py` (the CVE index stays SQLite). Today the check reports 108 findings outside that list; S49 is done when it reports none. Extra patterns come from `--allow` or a JSON list in `--allow-file`. `common_db.py` stays outside the list on purpose: its SQLite DDL moves into the layer or a schema module in S44 and S45, and that new file is then added.
- Paths below are relative to `Cores/`.
## SQL inventory by dialect feature
### Statements by kind
| Kind | Count |
|---|---|
| SELECT | 335 |
| CREATE (TABLE, INDEX, VIRTUAL TABLE) | 91 |
| UPDATE | 74 |
| INSERT | 71 |
| DELETE | 70 |
| PRAGMA | 28 |
| ALTER TABLE | 9 |
| VACUUM | 3 |
| BEGIN, COMMIT, ROLLBACK, ATTACH, DETACH | 6 |
| SQL fragments joined at run time | 28 |
| `execute`, `executemany` calls | 649 (17 of them `executemany`, 0 `executescript`) |
### Findings by rule, with file and line
| Level | Rule | Findings | Where (file, lines; per file counts for the long rules) |
|---|---|---|---|
| rewrite | `attach` | 3 | `db_driver.py` 380, 387, 399 |
| rewrite | `autoincrement` | 31 | `common_db.py` 178, 179, 181, 183, 184, 185, 187, 190, 192, 195, 198, 223, 226, 258, 266, 309, 314, 319, 415, 465, 474, 475, 483, 556, 557, 558, 559, 560, 561, 562, 563 |
| rewrite | `begin_mode` | 2 | `Services/cve_index.py` 455; `db_driver.py` 382 |
| rewrite | `blob_type` | 1 | `common_db.py` 192 |
| rewrite | `collate_nocase` | 5 | `Services/dashboard_service.py` 390; `Services/playbooks_service.py` 55; `Services/reports_service.py` 1759, 1844; `note_refs.py` 62 |
| rewrite | `fts5` | 3 | `Services/cve_index.py` 142, 147, 407 |
| rewrite | `insert_or_replace` | 4 | `Services/cve_index.py` 165; `Services/flow_store.py` 85; `Services/terminal_service.py` 829, 1269 |
| rewrite | `integer_primary_key` | 3 | `Services/cve_index.py` 138; `common_db.py` 222, 301 |
| rewrite | `lastrowid` | 21 | `Services/commands_service.py` 351, 355; `Services/evidence_service.py` 165, 411; `Services/loot_service.py` 110; `Services/notes_service.py` 102, 1723; `Services/playbooks_service.py` 76, 178; `Services/reports_service.py` 660, 850, 1493, 1530, 1566, 1601, 1875; `Services/work_import.py` 146; `recycle_bin.py` 68, 148, 164, 178 |
| rewrite | `limit_minus_one` | 1 | `Services/chain_history.py` 595 |
| rewrite | `pragma` | 24 | `Services/chain_history.py` 618; `Services/cve_index.py` 154, 241; `Services/playbooks_service.py` 16; `Services/security_service.py` 319; `Services/targets_service.py` 160; `Services/terminal_service.py` 804; `Services/work_export.py` 255; `Services/work_import.py` 133; `Update/health_check.py` 261; `common_db.py` 142; `db_driver.py` 74, 212, 213, 240, 330, 333, 378, 389, 390, 411, 420 |
| rewrite | `real_type` | 4 | `common_db.py` 181, 183, 209, 256 |
| rewrite | `rowid` | 7 | `Services/cve_index.py` 173, 180, 407; `Services/work_import.py` 140; `note_targets.py` 3, 6, 9 |
| rewrite | `sqlite3_module` | 3 | `Services/cve_index.py` 12; `db_driver.py` 44, 52 |
| rewrite | `sqlite_catalog` | 25 | `Services/chain_history.py` 616; `Services/commands_service.py` 96, 483; `Services/notes_service.py` 744; `Services/security_service.py` 155; `Services/targets_service.py` 179, 210, 222, 254, 261, 308, 418, 428, 513, 524; `Services/templates_service.py` 29; `Services/work_export.py` 233, 242, 305; `Services/work_import.py` 129; `Update/backup_restore.py` 367; `common_db.py` 134; `db_driver.py` 217, 281, 286 |
| rewrite | `sqlite_connection_api` | 2 | `Update/backup_restore.py` 157 (`backup`); `storage_migration.py` 188 (`backup`) |
| rewrite | `user_version` | 5 | `Services/work_export.py` 279; `common_db.py` 293, 545; `db_driver.py` 389, 390 |
| rewrite | `vacuum` | 3 | `Services/cve_index.py` 208; `Services/work_export.py` 281; `storage_migration.py` 502 |
| layer | `insert_or_ignore` | 3 | `Services/reports_service.py` 1833; `common_db.py` 154; `note_targets.py` 16 |
| layer | `percent_literal` | 18 | `Services/targets_service.py` 7; `db_driver.py` 3; `Services/dashboard_service.py` 2; `Services/evidence_service.py` 2; `Services/reports_service.py` 2; `Services/commands_service.py` 1; `common_db.py` 1 |
| layer | `qmark_placeholder` | 388 | `Services/reports_service.py` 102; `Services/cve_service.py` 31; `Services/notes_service.py` 30; `Services/flow_store.py` 25; `Services/evidence_service.py` 23; `Services/playbooks_service.py` 20; `Services/terminal_service.py` 18; `Services/chain_history.py` 17; `Services/loot_service.py` 15; `Services/commands_service.py` 14; `Services/targets_service.py` 14; `recycle_bin.py` 13; `Services/cve_index.py` 12; `Services/dashboard_service.py` 11; `note_targets.py` 9; `Services/work_import.py` 6; `doc_store.py` 5; `Services/security_service.py` 4; `common_db.py` 4; `secret_store.py` 3; `Services/report_schedule.py` 2; `Services/settings_service.py` 2; `note_refs.py` 2; `Services/report_autogen.py` 1; `Services/report_import.py` 1; `Services/templates_service.py` 1; `Services/work_export.py` 1; `db_driver.py` 1; `storage_migration.py` 1 |
| layer | `row_factory` | 3 | `Services/notes_service.py` 1911; `common_db.py` 111; `db_driver.py` 259 |
| review | `alter_add_column` | 9 | `Services/playbooks_service.py` 18; `Services/terminal_service.py` 806; `common_db.py` 150, 235 (three statements), 285, 492, 496 |
| review | `integer_boolean` | 12 | `Services/cve_index.py` 138; `common_db.py` 179, 181, 195, 198, 209, 222, 256, 258, 266, 483, 562 |
| review | `like` | 19 | `Services/commands_service.py` 99; `Services/dashboard_service.py` 411, 413; `Services/evidence_service.py` 214, 680, 697; `Services/reports_service.py` 1278, 1282; `Services/targets_service.py` 183, 214, 226, 314, 423, 433, 517, 528; `common_db.py` 134; `db_driver.py` 281, 286 |
| review | `on_conflict` | 8 | `Services/cve_index.py` 159; `Services/cve_service.py` 698, 892; `Services/flow_store.py` 138; `Services/targets_service.py` 344, 393; `doc_store.py` 144; `secret_store.py` 32 |
| review | `quoted_identifier` | 14 | `Services/work_export.py` 255, 257, 259, 310; `Services/work_import.py` 133, 140, 145, 153, 633, 776, 800, 1121; `common_db.py` 136; `db_driver.py` 380 |
| review | `swallowed_sql_error` | 203 | `common_db.py` 55; `Services/commands_service.py` 31; `Services/targets_service.py` 31; `Services/notes_service.py` 17; `recycle_bin.py` 8; `Services/dashboard_service.py` 6; `Services/work_import.py` 6; `Services/cve_index.py` 5; `Services/playbooks_service.py` 5; `Services/security_service.py` 4; `Services/settings_service.py` 4; `Services/reports_service.py` 3; `Services/search_service.py` 3; `doc_store.py` 3; `note_refs.py` 3; `storage_migration.py` 3; `Services/cve_service.py` 2; `Services/report_schedule.py` 2; `Services/templates_service.py` 2; `Services/terminal_service.py` 2; `Update/backup_restore.py` 2; `secret_store.py` 2; `Services/cve_index_updater.py` 1; `Services/work_export.py` 1; `Update/health_check.py` 1; `db_driver.py` 1 |
| info | `dynamic_sql` | 27 | `Services/cve_index.py` 155, 156; `Services/cve_service.py` 784; `Services/evidence_service.py` 343; `Services/flow_store.py` 160; `Services/loot_service.py` 152; `Services/notes_service.py` 311; `Services/targets_service.py` 184, 215, 315, 424, 518, 529; `Services/terminal_service.py` 853, 877, 897; `Services/work_export.py` 248, 252, 272; `Services/work_import.py` 548; `common_db.py` 204, 217, 231, 236, 263, 272, 280 |
### Rules with no findings today
The audit also checks these and found nothing, so they stay out of new code: SQLite JSON functions (`json_extract`, `json_each` and friends), date functions (`datetime`, `strftime`, `julianday`, `'now'`), `ifnull`, `instr`, `group_concat`, `printf`, `typeof`, `hex`, two argument `MIN` or `MAX`, `GLOB` and `REGEXP`, `IS` with a value, `LIMIT offset,count`, `:name` placeholders, `INSERT OR ABORT/FAIL/ROLLBACK`, `executescript`, `create_function` and the other SQLite connection callbacks. `substr`, `lower`, `COALESCE`, `NULLIF`, `TRIM`, `||`, partial indexes (`uq_playbooks_caller`) and `CREATE ... IF NOT EXISTS` are the same on both engines.
### Notes per feature
- **Placeholders.** `?` everywhere, often built as `",".join("?"*n)`. The layer translates `?` to `%s` outside string literals and doubles any literal `%` (18 statements have `LIKE '%...%'` literals). Named placeholders are not used.
- **Upserts.** `ON CONFLICT(key) DO UPDATE SET x=excluded.x` (8) is valid PostgreSQL as long as the conflict target is a unique index there too. `INSERT OR IGNORE` (3) becomes `ON CONFLICT DO NOTHING`. `INSERT OR REPLACE` (4) needs a hand rewrite: SQLite deletes the old row and inserts a new one, so `TerminalJobs.id` changes and any column not listed is reset. The PostgreSQL form is `ON CONFLICT(job_key) DO UPDATE` with the listed columns; check that nothing relies on the new id.
- **Ids.** `INTEGER PRIMARY KEY AUTOINCREMENT` (31 tables) becomes `BIGINT GENERATED BY DEFAULT AS IDENTITY` (BY DEFAULT so the migration and the Recycle Bin restore can insert explicit ids; the migration then calls `setval` to the copied maximum). `ChainGraphs.playbook_id` and `SchemaMigrations.version` are plain keys, not generated. `lastrowid` (21) becomes `INSERT ... RETURNING id` through a layer helper, `layer.insert_returning_id(con, sql, params)`.
- **PRAGMA, user_version, sqlite_master.** `PRAGMA table_info` and `sqlite_master` lookups (25 plus 6) are mostly "does this table or column exist" guards from the time the schema was young. On PostgreSQL the schema is created in full by numbered migrations, so the guards become `layer.table_exists()` and `layer.columns()` (backed by `information_schema`) or go away. `user_version` is replaced by `schema_migrations`. `wal_checkpoint`, `cipher_*`, `integrity_check`, `journal_mode` and `key` belong to the SQLite and SQLCipher engine and stay in `db_driver.py`.
- **Rows by name.** Almost every caller reads rows by position, which psycopg also returns. Only `Services/notes_service.py` 1911 sets `db_driver.Row`, and `common_db.connection(row_factory=...)` passes one through. The layer exposes one `Row` that works with both drivers (psycopg `dict_row` style access plus index access).
- **FTS5.** Only the offline CVE index uses it, and that index stays a separate SQLite file. The main database has no full text table. If S45 wants database search for notes or commands, it uses a `tsvector` generated column with a GIN index on PostgreSQL and keeps today's `LIKE` search on SQLite.
- **COLLATE NOCASE and LIKE.** SQLite `LIKE` ignores ASCII case, PostgreSQL `LIKE` does not. The 19 `LIKE` statements mostly look for markers such as `{`, `cmdedit:` or `rpt-tv`, where case does not matter, and `targets_service.py` 423 already lowers both sides. `ORDER BY x COLLATE NOCASE` (5) becomes `ORDER BY lower(x)`. The embedded cluster is created with `--locale=C` so plain `ORDER BY` sorts bytes the way SQLite does.
- **rowid.** `note_targets.py` orders links by `rowid`, which PostgreSQL does not have; `NoteTargets` gets a `position` (or `linked_at`) column. `work_import.py` 140 reads a SQLite export file and keeps `rowid` there.
- **Type affinities.** SQLite stores what it is given whatever the declared type. Before copying, S47 checks every column against its declared type (an `INTEGER` column holding text, a `REAL` holding text) and reports or coerces. `REAL` becomes `DOUBLE PRECISION` (PostgreSQL `REAL` is 4 bytes), `BLOB` becomes `BYTEA`, integer ids and counters become `BIGINT` (`bytes_out`, sizes, tokens), integer flags (`kev`, `ai_reviewed`, `verified`, `hidden`) stay `INTEGER` for a like for like copy so callers that compare with 0 and 1 keep working.
- **Swallowed errors.** The 203 calls in `try ... except: pass` blocks are mostly additive migrations (`ALTER TABLE ... ADD COLUMN` that may already exist) and optional lookups. On PostgreSQL each failure poisons the transaction. The layer offers `layer.try_execute()` that wraps the statement in a `SAVEPOINT`, and the schema uses `IF NOT EXISTS` instead of catching errors.
- **Quoted identifiers.** Unquoted names fold to lower case on PostgreSQL (`Notes` becomes `notes`), and every service writes names unquoted, so the PostgreSQL DDL is unquoted too. The 14 statements that build `"{table}"` work on SQLite export files (`work_export`, `work_import`) and must not be pointed at PostgreSQL without folding the name.
- **What the tool cannot see.** `ORDER BY` puts NULLs first in SQLite and last in PostgreSQL; `GROUP BY` with bare columns is accepted by SQLite and refused by PostgreSQL; PostgreSQL `TEXT` refuses NUL characters that SQLite accepts (terminal scrollback and evidence can contain them); 10 `except db_driver.X` handlers must keep catching the same errors, so the layer maps psycopg errors onto one class tree. These go into the S44 checklist and the two engine tests.
### Tables in the main database
35 tables at schema 21: `Notes`, `NotesHistory`, `CommandsNotes`, `CommandsNotesHistory`, `Commands`, `CommandsHistory`, `CommandRuns`, `RecycleBin`, `Playbooks`, `PlaybookSteps`, `TerminalJobs`, `Reports`, `ReportSections`, `ReportFindings`, `FindingLibrary`, `ReportTemplates`, `ReportVersions`, `ReportEvidence`, `ReportEvidenceEvents`, `ReportAssets`, `ReportTargets`, `ReportFindingTargets`, `CveRecords`, `CveKev`, `CveMeta`, `ChainGraphs`, `ChainRuns`, `ChainRunLogs`, `AppDocs`, `Secrets`, `AuditEvents`, `TargetLoot`, `NoteTargets`, `SchemaMigrations`, and `TargetKeyStats`. The last one is created on the fly in `Services/targets_service.py` 341, 365 and 387, outside `apply_migrations`; the PostgreSQL schema creates it in a numbered step. AI Futures has reserved steps 22 to 29 (`AiReviewApprovals`, `AiExportHistory`, `AiExportProfiles`, `AiSplitAssignments`, `AiExportRecords` per `Services/ai_futures/registry.py`) and S50 takes the next free step for the archive columns.
## What stays SQLite on purpose
| Item | Why |
|---|---|
| `Data/cve_index/cve_index.sqlite` | Public data shipped as a compressed SQLite file with FTS5, swapped atomically and rebuilt from the release asset. Moving it would add a large import at every update for no privacy gain. |
| `.loyawork` export (`content.db`) | A file format: a fresh content only SQLite file read by older versions too. `work_export.py` copies the schema from the live database through `sqlite_master` (233, 242); on PostgreSQL it takes the SQLite DDL from the SQLite schema module instead. |
| Backups (`Data/Note_LOYA_V1.db` inside `.loyabak`) | Proposed: a PostgreSQL install still backs up into a SQLite snapshot, so one restore path serves both engines and old versions (see [Backup and restore](#backup-and-restore)). |
| The encrypted mode | If option B is signed off, encryption at rest stays SQLCipher. |
| The SQLite engine itself | Kept as the fallback when PostgreSQL cannot start, if that decision is signed off. |
## JSON stores and their tables
### The stores today
`doc_store.DOC_PATTERNS` (`doc_store.py` 22) lists 19 patterns for 16 stores. With encryption at rest off each one is a whole JSON file rewritten on every change; with it on, each is one `AppDocs` row rewritten the same way. Readers watch them through `doc_store.mtime` and `doc_store.signature` (the targets cache in `Bridge/api.py` 733, the dashboard, the live target context in `search_service.py` 365).
| Store | Writers (file:line) | Shape and limits | Written |
|---|---|---|---|
| `profiles.json` | `target_profiles.py` 34 (self heal), 50, 59, 71, 77 | list of `{id (16 hex, or "default"), name (unique ignoring case), created_at, active}`, exactly one active, insertion order | on profile actions |
| `Targets.json`, legacy `Targes.json`, `Profiles/<id>/Targets.json` | `targets_service.py` 728 `save_targets` (from 833, 866, 910, 937, 946, 954, 975, 1003, 1020), `recycle_bin.py` 182 | list of `{id (16 hex), name (unique ignoring case), status (live or not_used, at most one live), engagement_status, values {element: text}, created, updated, services [up to 500 of {port, proto, service, version}]}`; values whose element name matches `secret_keys.SECRET_KEY_RX` are secrets | on each target action, and on every `Store` build (prune) |
| `target_values.json`, `Profiles/<id>/target_values.json` | `targets_service.py` 690, 711, 727, 781 to 909; `settings_service.py` 170 to 195 | `{element: {priority 0 to 65535, manual?}}`, element names unique ignoring case, ordered by priority then name | on element actions, auto add from saved commands |
| `notes_meta.json` | `notes_service.py` 164 (from 183, 557, 946 to 991, 1262, 1275, 1292) | `{pinned [ref], recent [ref, up to 12, newest first], groups [name], nav_collapsed_groups [name or "__ungrouped__"]}`, a ref is `{note_name, note_id?}` | on note open, pin and group actions |
| `notes_templates.json` | `notes_service.py` 211, 226 | list of `{id (12 hex), name (unique ignoring case), content_html}` | on save |
| `note_draft_recovery.json` | `notes_service.py` 1668, 1673 | one draft `{note_id, orig_name, name, group, tags, html, cmd_cards [...], saved_at}`; can hold secrets | about 1.5 s after each edit, the most written store |
| `terminal_sessions.json` | `terminal_service.py` 1932 | `{saved [up to 50], closed [up to 10, newest first], workspace {layout, ratios, focus, panes}, remember_output}`; scrollback redacted, up to 64 KiB saved and 32 KiB closed | on layout change (about 700 ms), tab close |
| `QuicSpace.json` | `Bridge/api.py` 1050 to 1055, `work_import.py` 656, 1020 | `{html, text, wrap}`; free text | about 1 s after typing stops |
| `ai_sessions/<id>.json`, `ai_sessions/index.json` | `ai_sessions_service.py` 262, 277, 301, 309, 319 | index of `{id (16 hex), title, provider_kind, created_at, updated_at}`; a session adds `messages` (`user`, `assistant` with `tool_calls`, `tool` with `tool_call_id` and `tool_name`) | whole array after each turn |
| `search_index/index.json` | `semantic_search_service.py` 95, 128 | `{mode, embed_model, docs {"note:<id>" or "command:<id>": {title, snippet, vector or tokens and length}}}`; derived, rebuildable | on each note or command save |
| `saved_searches.json`, `recent_searches.json` | `search_service.py` 230, 247 (no caller found), `work_import.py` 1009 | `{name, query, mode, filters {src, group, category, sub, tag}, captured_at}`, recent up to 20 | apparently legacy |
| `palette_recent.json` | `search_service.py` 357 | list of up to 10 query strings, newest first | on each palette query |
| `tag_colors.json` | `settings_service.py` 135 to 168 | `{lower tag: {tag, color "#rrggbb"}}` | on user action |
| `external_agents/usage.json` | `ext_agents_service.py` 486 | `{local date: {provider: {requests, tokens, cost_usd}}}`, newest 30 days | at run start and end |
| `external_agents/sessions.json` | `ext_agents_service.py` 698 | `{ai session id: {provider: agent session id}}` | when an agent reports its id |
### Proposed tables
Rules for every new table: lower case snake case names, the same DDL on SQLite and PostgreSQL apart from types, one numbered migration step per change on both engines. Order that matters today (pinned order, element priority, saved session order) becomes an explicit `position` column. Caps (12 recent notes, 50 saved sessions, 500 services) stay enforced by the services, not by triggers. Timestamps stay ISO 8601 `TEXT` in the first move so copies and checksums are exact; a later step can turn them into `TIMESTAMPTZ`.
| Table | Columns | Keys, foreign keys, indexes | Replaces |
|---|---|---|---|
| `target_profiles` | `id TEXT`, `name TEXT NOT NULL`, `created_at TEXT`, `is_active INTEGER NOT NULL DEFAULT 0`, `position INTEGER NOT NULL` | PK `id`; unique `lower(name)`; partial unique index on `is_active` where `is_active=1` (one active profile) | `profiles.json` |
| `targets` | `profile_id TEXT`, `id TEXT`, `name TEXT NOT NULL`, `status TEXT NOT NULL DEFAULT 'not_used'` (CHECK live, not_used), `engagement_status TEXT NOT NULL DEFAULT 'not_started'` (CHECK the four states), `created_at TEXT`, `updated_at TEXT`, `position INTEGER NOT NULL` | PK `(profile_id, id)`; FK `profile_id` to `target_profiles` ON DELETE CASCADE; unique `(profile_id, lower(name))`; partial unique `(profile_id)` where `status='live'` (one live target) | `Targets.json`, `Targes.json`, profile copies |
| `target_elements` | `profile_id TEXT`, `name TEXT NOT NULL`, `name_key TEXT NOT NULL` (lower case), `priority INTEGER NOT NULL DEFAULT 0` (CHECK 0 to 65535), `manual INTEGER NOT NULL DEFAULT 0` | PK `(profile_id, name_key)`; FK `profile_id` ON DELETE CASCADE; index `(profile_id, priority, name_key)` | `target_values.json` |
| `target_element_values` | `profile_id TEXT`, `target_id TEXT`, `element_key TEXT`, `value TEXT NOT NULL` (never empty) | PK `(profile_id, target_id, element_key)`; FK `(profile_id, target_id)` to `targets` ON DELETE CASCADE; FK `(profile_id, element_key)` to `target_elements` ON DELETE CASCADE ON UPDATE CASCADE, which is today's "prune values to current keys" and the element rename | `values` inside each target |
| `target_services` | `profile_id`, `target_id`, `position INTEGER`, `port INTEGER` (CHECK 0 to 65535), `proto TEXT NOT NULL DEFAULT 'tcp'`, `service TEXT`, `version TEXT` | PK `(profile_id, target_id, position)`; FK to `targets` ON DELETE CASCADE | `services` inside each target |
| `note_pins` | `note_id BIGINT`, `position INTEGER NOT NULL` | PK `note_id`; FK to `Notes(id)` ON DELETE CASCADE; index `position` | `notes_meta.pinned` |
| `note_recent` | `note_id BIGINT`, `opened_at TEXT NOT NULL` | PK `note_id`; FK to `Notes(id)` ON DELETE CASCADE; index `opened_at DESC` | `notes_meta.recent` |
| `note_groups` | `name TEXT NOT NULL`, `name_key TEXT`, `position INTEGER NOT NULL`, `collapsed INTEGER NOT NULL DEFAULT 0` | PK `name_key`; no FK from `Notes.group_name`, which stays text | `notes_meta.groups` and `nav_collapsed_groups` (the `__ungrouped__` flag goes to `ui_state`) |
| `note_templates` | `id TEXT`, `name TEXT NOT NULL`, `content_html TEXT NOT NULL`, `created_at`, `updated_at` | PK `id`; unique `lower(name)` | `notes_templates.json` |
| `note_drafts` | `slot TEXT` (always `main` today), `note_id BIGINT NULL`, `orig_name`, `name`, `group_name`, `tags`, `html TEXT`, `cmd_cards JSONB`, `saved_at TEXT` | PK `slot`; FK `note_id` to `Notes(id)` ON DELETE SET NULL | `note_draft_recovery.json` |
| `terminal_saved_sessions` | `id TEXT`, `name`, `shell_id`, `terminal_profile_id`, `cwd`, `startup`, `scrollback TEXT`, `created_at`, `updated_at`, `position INTEGER` | PK `id`; `terminal_profile_id` points into settings.json, so no FK | `terminal_sessions.saved` |
| `terminal_closed_sessions` | `id TEXT`, `name`, `shell_id`, `terminal_profile_id`, `cwd`, `scrollback TEXT`, `closed_at TEXT NOT NULL` | PK `id`; index `closed_at DESC` | `terminal_sessions.closed` |
| `quick_space` | `slot TEXT`, `html TEXT`, `text TEXT`, `wrap INTEGER NOT NULL DEFAULT 1`, `updated_at TEXT` | PK `slot` | `QuicSpace.json` |
| `ai_sessions` | `id TEXT`, `title TEXT NOT NULL`, `provider_kind TEXT`, `created_at`, `updated_at` | PK `id`; index `updated_at DESC` | `ai_sessions/index.json` and the session headers |
| `ai_messages` | `session_id TEXT`, `seq INTEGER`, `role TEXT NOT NULL` (CHECK user, assistant, tool), `content TEXT NULL`, `display TEXT`, `tool_call_id TEXT`, `tool_name TEXT`, `tool_calls JSONB`, `attachments JSONB` | PK `(session_id, seq)`; FK to `ai_sessions` ON DELETE CASCADE | `ai_sessions/<id>.json` messages |
| `ai_agent_sessions` | `ai_session_id TEXT`, `provider TEXT`, `agent_session_id TEXT NOT NULL` | PK `(ai_session_id, provider)`; FK to `ai_sessions` ON DELETE CASCADE | `external_agents/sessions.json` |
| `agent_usage` | `day TEXT`, `provider TEXT`, `requests BIGINT`, `tokens BIGINT`, `cost_usd DOUBLE PRECISION` | PK `(day, provider)` | `external_agents/usage.json` |
| `search_index_docs` | `kind TEXT` (note, command), `item_id BIGINT`, `title`, `snippet`, `vector` (`BYTEA` of float32 on both engines), `tokens JSONB`, `length INTEGER` | PK `(kind, item_id)`; no FK (two parents), the service removes rows on delete | `search_index/index.json` docs |
| `saved_searches` | `id` identity, `name`, `query`, `mode`, `filter_src`, `filter_group`, `filter_category`, `filter_sub`, `filter_tag`, `captured_at`, `is_recent INTEGER`, `position` | PK `id`; index `(is_recent, position)` | `saved_searches.json`, `recent_searches.json` (S45 first confirms they are still used; if not, they are dropped instead) |
| `palette_recent` | `query TEXT`, `query_key TEXT`, `used_at TEXT` | PK `query_key`; index `used_at DESC` | `palette_recent.json` |
| `tag_colors` | `tag_key TEXT`, `tag TEXT NOT NULL`, `color TEXT NOT NULL` | PK `tag_key`; the service validates `#rrggbb` | `tag_colors.json` |
| `ui_state` | `key TEXT`, `value JSONB`, `updated_at TEXT` | PK `key` | terminal `workspace` and `remember_output`, search index `mode` and `embed_model`, the ungrouped collapsed flag |
| `store_revisions` | `store TEXT`, `revision BIGINT NOT NULL` | PK `store` | the file mtime and size signatures that watchers poll |
### What stays JSONB and why
- `ui_state.value`: the terminal workspace (layout, ratios, panes) is screen state rewritten every 700 ms and read back whole; splitting it into columns buys nothing.
- `ai_messages.tool_calls` and `attachments`: provider formats that change with each AI provider; LOYA stores and replays them, never queries inside them.
- `note_drafts.cmd_cards`: whatever the notes editor had open, restored as is.
- `search_index_docs.tokens`: a word count map read as a whole.
- On SQLite these columns are `TEXT` holding the same JSON. Existing JSON in `TEXT` columns (`Reports.meta`, `ReportFindings.data`, `ChainGraphs.graph`, `ChainRuns.data` and others) stays `TEXT` in the first move; `ReportEvidence.meta` is the first candidate for `JSONB` later, because `evidence_service.py` 680 and 697 search it with `LIKE '%"state": "recording"%'`.
### Relations to the existing tables
Foreign keys only encode what the code already does on delete, so nothing that survives a delete today disappears tomorrow:
- `Commands.note_id` to `Notes` ON DELETE CASCADE (`notes_service.py` 864 deletes them with the note); `NoteTargets.note_id` to `Notes` and `(profile_id, target_id)` to `targets`, both ON DELETE CASCADE (`note_targets.py` 21 and 23). The Recycle Bin payload already carries the note ids of a deleted target (`targets_service.py` 961); S45 checks that a deleted note's links travel in its payload too.
- `ReportSections`, `ReportFindings`, `ReportVersions`, `ReportTargets` to `Reports`; `ReportFindingTargets.finding_id` to `ReportFindings`; `ReportEvidenceEvents.evidence_id` to `ReportEvidence`; `PlaybookSteps.playbook_id` and `ChainGraphs.playbook_id` to `Playbooks`; `ChainRunLogs.run_id` to `ChainRuns(run_id)`: all ON DELETE CASCADE, matching the manual deletes in `reports_service.py`, `evidence_service.py` 383, `playbooks_service.py` 135 and `flow_store.py` 182.
- No foreign key: `TargetLoot.target_id` (loot outlives its target and `''` means the whole profile), `ReportTargets.target_id` (a snapshot that outlives the target), `ChainRuns.playbook_id` (history outlives the chain), `CommandRuns.command_id` and `PlaybookSteps.command_id` (two possible parents, told apart by `src`), `NotesHistory.note_id` (history outlives the note), `ReportFindingTargets.report_target_uid` (unique only per report).
- SQLite has never enforced any of these, so S47 counts orphans first and parks them in a `migration_orphans` table (table name, row as JSON, reason) instead of failing or silently dropping them.
## What stays on disk
| Path | Holds | Why it stays |
|---|---|---|
| `Data/settings.json` | every setting, PIN and KDF data, the storage engine choice | read before any database starts (by `RunNote.py` with the system Python, and by `common_db` on every connect) |
| `Data/Note_LOYA_V1.key` | the PIN wrapped data key | must exist without the database; backups embed it |
| `Data/security_audit.jsonl` | lock, unlock, PIN and encryption events | written while locked and before any key exists |
| `Data/storage_migration.json`, new `Data/pg_migration.json` | migration journals | must survive a failed database |
| `Data/Attachments/`, `Data/NoteImages/` | note attachments (encrypted in place with encryption on) | large binary files; the notes reference them by path. Decision: keep on disk with database references (recommended), not blobs: blobs would double the database, the backup and the migration time and change the notes HTML. |
| `Data/job_output/` | spill files and job runner output | written by the detached job runner, which has no database connection |
| `Data/external_agents/` | agent workspaces, connection tokens (0600) | files the agents and CLIs read themselves; tokens never go into backups |
| `Data/cve_index/` | the offline CVE index | see above |
| `Data/deps_state.json`, `Data/loya.pid` | launcher state | the launcher has no database driver |
| `Data/pg/` (new) | the PostgreSQL cluster, run folder and password file | the server's own files |
| `Logs/`, `Backups/`, `Cores/Update/state.json`, `Cores/Update/OldVersions/` | logs, backups, updater state | unchanged |
## Runtime design (embedded server)
### Where things live
- **Binaries.** The release zip carries the vendor archives unchanged under `Assets/pg/` (`postgres-windows-x86_64.txz`, `postgres-linux-x86_64.txz`) with their SHA-256 pinned in `Requirements.json`. The updater of an installed 1.0.4 only copies `Assets`, `Cores`, `UI` and `AI Template` (`_ALLOWED_UPDATE_DIRS` in `Update/update_service.py` 10, decided by the old version), so a new top level folder in the zip would be ignored on the first update to 2.0.0. At first start LOYA unpacks the archive for its platform into `Runtime/pg/<pg version>-<sha8>/` (an allowlist of the files it needs, skipping things like the wx DLLs), outside `Data/` and outside the updater's folders; `Runtime/` is added to the updater's skip list, the code snapshot skip list and `.gitignore`.
- **Cluster.** `Data/pg/cluster-<major>/` (one folder per PostgreSQL major version, so a new major never opens an old cluster), `Data/pg/run/` (socket, port file), `Data/pg/auth` (the password, 0600). `Data/pg/` is skipped by data backups (the backup takes a logical snapshot instead, see below).
### Lifecycle
1. `Cores/pg_runtime.py` (S46) starts from `LOYA_Note.py` before `security_service.sync_lock_state()` and before the MCP server, when `settings.json` says `storage.engine` is `postgres` and `storage.pg.mode` is `embedded`.
2. First run: unpack the binaries, then `initdb -D Data/pg/cluster-<major> -U loya -E UTF8 --locale=C --auth=scram-sha-256 --pwfile=<temporary 0600 file>`, then write `postgresql.auto.conf` settings: `listen_addresses`, `port`, `unix_socket_directories`, `max_connections=20`, `shared_buffers=32MB`, `logging_collector=on` with `log_directory` in `Logs/`, `password_encryption=scram-sha-256`, `fsync=on`. `pg_hba.conf` keeps only `local` and `host 127.0.0.1/32` lines for user `loya` with `scram-sha-256`.
3. Start: launch the server with the hidden process flags of `Cores/hidden_process.py` (`CREATE_NO_WINDOW`, new process group) and its output in `Logs/`, wait until a connection succeeds (30 s limit), then run the numbered migrations.
4. Close: in the existing close path after the Running tasks card, close the pool, then `pg_ctl stop -m fast` (hidden), escalating to `-m immediate` after 15 s. Immediate is safe: PostgreSQL replays its WAL at the next start.
5. Crash of LOYA: the postmaster keeps running. At the next start `pg_runtime` reads `postmaster.pid` (pid, data folder, port). A live postmaster for our cluster that accepts our password is adopted; anything else is stopped; a stale pid file is left to PostgreSQL, which removes it itself. The recovery console (`RunNote.py --recovery`) gets "Stop the database server" and "Start on SQLite instead" entries.
### Ports, sockets and auth
- Linux: a Unix socket in `Data/pg/run/` (0700) with `listen_addresses=''`, so no TCP port is open. The socket path must stay under 107 bytes; a longer install path falls back to TCP on 127.0.0.1.
- Windows: TCP on 127.0.0.1 with a free port picked at each start (bind to port 0, close, pass to the server, retry on "could not bind"). PostgreSQL has supported Unix sockets on Windows 10 since version 13, but whether the psycopg binary wheel's libpq uses them on Windows is not verified; S46 tries it and keeps TCP if it fails.
- Auth: SCRAM with a random 32 byte password created at `initdb`, stored in `Data/pg/auth` (0600, owner only ACL from `harden_data_permissions`). Any local user can reach a loopback port, so the password is what keeps other accounts out; the same OS user can read `Data/` anyway, exactly as today with plain SQLite.
- With encryption at rest off there is no PIN key to derive the password from, so it is a file like the MCP connection tokens. If option A were chosen, the password could be wrapped by the data key instead.
### Permissions, windows and accounts
- `initdb` wants the data folder at 0700 on POSIX; `harden_data_permissions` already sets `Data/` to 0700 and its files to 0600, and on Windows removes inheritance for the current user, SYSTEM and Administrators. The `Data/pg/` folders are created through the same helper.
- PostgreSQL refuses to run as root on Linux, and on Windows refuses an elevated (administrator) token unless `pg_ctl` or `initdb` drops it. Kali users who run everything as root, and anyone who starts LOYA elevated, cannot use the embedded server as is. Plan: detect both before `initdb`, fall back to SQLite with a clear message (one more reason to keep SQLite), and let S46 decide whether to use `pg_ctl`'s restricted token on Windows.
- Every new process start goes through `hidden_process` flags and is added to `tests/test_hidden_windows.py`. `pg_ctl` itself starts the server through `cmd` on Windows, which is why the design launches `postgres` directly and uses `pg_ctl` only for `stop` and `kill`.
### Health check and connections
- `Update/health_check.py` runs in `RunNote.py` under the system Python, which has no PostgreSQL driver. For PostgreSQL it checks files only (cluster folder, `PG_VERSION`, binaries and their hashes, a stale `postmaster.pid`) and leaves the connection check to the app process.
- SQLite connections are opened per call today. A PostgreSQL connection with SCRAM costs several milliseconds, so the layer keeps a small pool (a few connections). Lock and migration close the pool where they wait for `db_driver.open_count()` today.
- `store_revisions` replaces the file mtime and size signatures (targets cache, dashboard, Mini window data signature): every write to a store bumps its revision in the same transaction.
### Installed or remote server (advanced)
- Settings take a host, port, database, user and `sslmode`; the password goes to the OS keyring when available, else it is asked at each start. Nothing secret is written to `settings.json`.
- A remote server must use TLS with `sslmode=verify-full`. Data then leaves the machine, so the Settings page says so.
- LOYA is single user. `reap_running_jobs` marks every running job "this process does not own" as orphaned, and `TerminalJobs`, chain runs and the stores have no owner column. A second LOYA on the same database would break each other's jobs, so the layer takes `pg_try_advisory_lock` on connect and refuses a second client. A shared team database needs owner columns and is out of scope for 2.0.0.
### PostgreSQL major upgrades
The vendor binaries cannot open a cluster of another major version and `pg_upgrade` is not in the bundles. A release that changes the major version relies on the data backup the updater already makes before every update (a SQLite snapshot, see below): the new version creates `cluster-<new major>` and restores into it with the same copier, then keeps the old cluster until the user confirms.
## Bundling options checked
Checked on 2026-11-28 through the PyPI JSON API (`https://pypi.org/pypi/<name>/json`) and Maven Central (`maven-metadata.xml` and `HEAD` requests). The two Zonky archives for 18.7.0 were downloaded into a scratch folder, the Windows one checked against Maven's published `.sha256`, and both listed with the Python standard library (no file was run). Nothing is pinned yet; S46 pins a release that is at least two weeks old at that time.
| Option | What was found | Verdict |
|---|---|---|
| Zonky `io.zonky.test.postgres:embedded-postgres-binaries-<platform>` (Maven Central) | Latest release 19.0.0; 18.7.0 and 17.12.0 published 2026-11-16. 18.7.0 Windows: 24.4 MB jar, `postgres-windows-x86_64.txz` unpacks to 106.7 MB in 1504 files (bin 72.6, share 26.0, lib 8.0; 13.4 MB of wx and test DLLs not needed). Linux x86_64: 14.4 MB jar, unpacks to 56.5 MB in 1022 files. Both hold `initdb`, `pg_ctl` and `postgres` only: no `pg_dump`, no `psql`. The Linux build bundles OpenSSL 1.1 (`libcrypto.so.1.1`) and ICU 60. A `linux-arm64v8` artifact exists (release 19.0.0, not inspected). No VC++ runtime DLL is in the Windows archive. | Recommended source, with the caveats listed under risks. Not checked: that the Windows build runs without the VC++ redistributable, and that the Linux build runs on current Kali. |
| `pgserver` (PyPI) | 0.1.4, last upload 2024-06-08, PostgreSQL 16.2 with pgvector, wheels for CPython 3.9 to 3.12 on win_amd64 (12.2 MB), manylinux2014 x86_64 (10.7 MB) and macOS. | Rejected: no wheels for Python 3.13 and 3.14, which LOYA supports, and no release for over two years. |
| `pgembed` (PyPI) | 0.2.0, uploaded 2026-03-18, PostgreSQL 17, requires Python 3.12 or later; win_amd64 13.2 to 13.7 MB, manylinux_2_28 x86_64 65.0 MB. | Not recommended: no Python 3.10 and 3.11, a 65 MB Linux wheel, a young project. A fallback if the Zonky builds fail on Windows. |
| `postgresql-wheel` (PyPI) | 14.1.2 from 2021, Linux only, Python below 3.10. | Rejected. |
| EnterpriseDB Windows binary zip | Not checked in this session. | Unverified; only worth a look if `pg_dump` must be shipped. |
| Installed server: Kali or Debian `postgresql` package, Windows EDB installer | Not checked in this session (Kali is known to ship PostgreSQL for Metasploit; the version was not verified). | The advanced option (b); no bundling needed. |
| Driver: `psycopg` and `psycopg-binary` (PyPI) | 3.3.9 uploaded 2026-11-12, Python 3.10 or later; `psycopg-binary` wheels for CPython 3.10 to 3.15 on win_amd64 (2.8 to 2.9 MB) and manylinux2014 x86_64 (3.7 to 3.8 MB). `psycopg-pool` 3.3.3 (2026-09-22) is pure Python. | Recommended for S44; pin a version at least two weeks old with its hashes, like `sqlcipher3`. |
## Encryption at rest options
Today encryption at rest on means one SQLCipher file keyed by the random data key that only the PIN unwraps: notes, commands, reports, evidence, chats, scrollback, loot, secrets, the JSON stores and the audit content are all ciphertext, and a copied `Data/` without the PIN shows nothing. Community PostgreSQL has no encryption of its data files.
| | Option A: secret columns encrypted by LOYA, PostgreSQL for everyone | Option B: PostgreSQL only with encryption at rest off, SQLCipher stays the encrypted mode |
|---|---|---|
| What the PIN protects | Only columns marked secret: loot `secret`, `Secrets`, secret element values, credential callouts. Note text, commands, reports, evidence (terminal output), AI chats, scrollback, Quick Space, drafts, target names and IPs, chain runs, CVE lookups and audit content are plaintext in `Data/pg/` files and in the WAL. A password pasted into a note is readable from a copied data folder. | Everything, as today. |
| Lock | Closes LOYA's connections and wipes the key, but the server keeps serving plaintext tables to anyone holding the server password, and its memory holds plaintext pages. Stopping the server on lock costs a start on every unlock. | Unchanged in encrypted mode; in PostgreSQL mode the lock is an app lock, as it is today with encryption off. |
| Backups | The snapshot holds ciphertext secret columns and plaintext rest, inside the encrypted `.loyabak`. | Unchanged: encrypted installs back up as today; PostgreSQL installs back up a SQLite snapshot under the backup password. |
| Search, sorting, dedupe | Encrypted columns cannot be searched, sorted or compared in SQL; loot dedupe on (target, kind, username, secret) needs an extra keyed HMAC column. | No change. |
| Performance | AES-GCM per value in Python is microseconds; no measurable cost at LOYA's sizes. | No change. |
| Complexity | Classify every column, a secret column type in the layer with HMAC companions, a rewrite of those columns when encryption is turned on or off, the security audit findings re-checked, and the S48 test "a copied data folder reveals no secret values" only holds for classified columns. | Two engines in production for good (already true if SQLite stays as fallback). Turning encryption on in a PostgreSQL install first copies the data back to SQLite with the same copier as S47, then runs today's `storage_migration.enable()`. |
| Users who get PostgreSQL | All. | Those without encryption at rest (the default). |
Option C, an encrypted volume (BitLocker, VeraCrypt, LUKS) or a TDE build such as Percona's `pg_tde`, was not checked for Windows and is not in the Zonky builds; LOYA can recommend a volume but cannot make one.
**Recommendation (waiting for the owner's sign-off): option B.** It keeps every promise the storage rebuild and the security audit made, it needs no new cryptography, the PIN keeps protecting all of the data for the users who asked for it, and SQLite has to stay anyway as the fallback. Option A gives PostgreSQL to encrypted installs at the price of leaving most sensitive text readable on disk, which is a step back from 1.0.4. If the owner prefers A, the extra work lands in S48 and the copied data folder test must be narrowed in writing.
## Backup and restore
- **Format.** A PostgreSQL install backs up into a SQLite snapshot: the S47 copier copies every table, inside one `REPEATABLE READ READ ONLY` transaction (a consistent snapshot while the app keeps working), into a fresh SQLite file at the current schema. The zip then looks exactly like today's (`Data/Note_LOYA_V1.db`, stores, attachments, key file) and goes into the same `.loyabak` container under the backup password (or the PIN key in encrypted mode). The header gains `"engine":"postgres"` for information only.
- **Why not `pg_dump`.** It is not in the bundles, its archives are tied to PostgreSQL versions, they cannot be restored into the SQLite fallback or by an older LOYA, and every restore check that exists today (size limits, entry checks, chain history merge, audit merge) already works on a SQLite file.
- **Why not copy `Data/pg/`.** A running cluster's files are not consistent, they are tied to one major version and they carry free space. `Data/pg/` joins the folders a backup skips (`cve_index`, `.migrate`, `_backups`).
- **Restore, replace mode.** Checks as today, then one PostgreSQL transaction: `TRUNCATE` every table, copy from the backup's SQLite file, reset the identity sequences, verify counts. A failure rolls back to the state before the restore, which is better than today's file swap.
- **Restore, merge mode.** Keeps the live database and adds the backup's chain diagrams and run history through `chain_history.merge_from_db`, which already reads a SQLite file.
- **Audit log.** Unchanged rules: `security_audit.jsonl` keeps every live entry and only gains the backup's missing lines; `AuditEvents` rows exist only in encrypted mode, which stays SQLite under option B.
- **Old backups** (plain zips and `.loyabak` from 1.0.x) restore into PostgreSQL through the same copier. Backups made on PostgreSQL restore into SQLite installs and into older versions.
- **Before an update** `prepare_update_backups` already makes a data backup; it also covers a PostgreSQL major version change.
## Migration journal and numbering
### The one way move (S47)
`Cores/pg_migration.py`, modelled on `storage_migration.py`, journals each step in `Data/pg_migration.json` (plaintext, never a secret) and changes nothing in the SQLite install before `switched`.
| Step | Work | Resume or roll back |
|---|---|---|
| `prepared` | binaries present and hashed, server started, empty target database, about 3 times the data size free, no orphan counts above the user confirmed limit | delete the target database and start again |
| `backed_up` | `Backups/pre-postgres-<stamp>.loyabak`, verified chunk by chunk | as above |
| `schema_created` | PostgreSQL schema at the SQLite install's version, from the numbered steps | drop and recreate |
| `tables_copied` | table by table in dependency order, each in its own transaction; per table row count and SHA-256 of a canonical row encoding (ints, floats as `repr`, text, bytes as hex, NULL) ordered by primary key, both computed on both engines; orphans to `migration_orphans`; sequences set to the copied maximum | a table whose copy did not commit is truncated and copied again |
| `stores_imported` | every `doc_store` store into its new table, with item counts per store | truncate the store tables and import again |
| `verified` | counts and hashes again, foreign keys validated, a smoke test through the services | back to `tables_copied` |
| `switched` | `settings.json`: `storage.engine=postgres`, `storage.confirm_pending=true` | before confirmation the user can go back to SQLite; changes made on PostgreSQL since the switch are offered to be copied back with the same copier, else they are lost and the dialog says so |
| `confirmed` | the user confirms; the SQLite file is renamed `Note_LOYA_V1.db.pre-postgres` and kept until the user deletes it from Settings | done |
`recover()` runs at startup like `storage_migration.recover()`: before `switched` it deletes the work, after it finishes the switch. The copier is engine neutral (source and target are layer connections), so the same code serves S47, backups, restores, the move back to SQLite before turning encryption on, and a PostgreSQL major upgrade. Under option B an encrypted install does not move until the user turns encryption off; under option A it moves with its data key.
### Schema numbering
- The rule stays: numbered, additive steps, never edit an old one. Steps 22 to 29 are reserved for AI Futures, S50 takes the next free one, and S45 takes the steps after that (to be checked against the real schema when S45 starts).
- Each step becomes one module with an SQLite function and a PostgreSQL function under the same number (for example `Cores/migrations/0031_target_tables.py`), so both engines always sit at the same version. `common_db.apply_migrations` keeps steps 1 to the current one for SQLite.
- PostgreSQL starts from a baseline step that creates every table at the schema the move starts from, recorded as that version in `schema_migrations(version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL, checksum TEXT NOT NULL)`; the checksum of each step's SQL catches an edited old step. SQLite keeps `SchemaMigrations` and `user_version` as they are.
- The new JSON store tables are created on both engines, so services read and write them the same way whatever the engine, and `AppDocs` plus the plain JSON files retire after the move (the importer reads them one last time).
## Storage layer contract for S44
- `Cores/db_dialect.py`: `connect()` and `connection()` for both engines from `settings.json`, `?` to `%s` translation outside literals (with `%` doubling), one `Row` type, `insert_returning_id`, `upsert(table, key_columns, values)`, `try_execute` with a savepoint, `table_exists` and `columns`, `lower_order(column)` for the NOCASE sorts, and one error class tree (`Error`, `IntegrityError`, `OperationalError`, `DatabaseLocked`) that both drivers' errors map onto.
- `common_db.connection()` keeps its contract: commit on success, roll back on error, always release. With psycopg the connection goes back to the pool instead of being closed.
- `Requirements.json` pins `psycopg` and `psycopg-binary` (and `psycopg-pool` if used) with hashes.
- `tests/_isolate.py` gets the engine switch.
## Test strategy for two engines
- **Engine switch.** `LOYA_TEST_ENGINE=sqlite` (default) or `postgres`. For PostgreSQL each test process creates its own throwaway cluster in its temp folder on a free port (other agents run tests at the same time, so nothing is shared), creates a template database with the schema once, and gives each test a fresh database from the template. Without binaries, or with `LOYA_TEST_PG_DSN` pointing at a server, the PostgreSQL tests use that server or are skipped with a visible reason, never passed silently.
- **Same tests, both engines.** Database tests use a mixin that runs each case on both engines. The whole suite keeps passing on SQLite unchanged at every session (the about 55 known Windows failures in `DEVELOPMENT.md` stay the baseline).
- **Behaviour difference tests.** `LIKE` case, NULL ordering, NOCASE order, NUL characters in scrollback and evidence, 64 bit counters, non ASCII text, a failing statement inside a transaction, error class mapping.
- **Migration tests.** A seeded install fixture with every table and store (including orphans, wrong type values and legacy `Targes.json`) moves with matching counts and hashes; an interruption injected at every journal step resumes or rolls back; a SQLCipher install follows the chosen option.
- **Runtime tests.** First start, start and stop, crash recovery with a live and a stale `postmaster.pid`, port in use, wrong password, root or elevated account fallback, folder permissions, the hidden windows scan.
- **Backup tests.** A PostgreSQL backup restores into PostgreSQL and SQLite; a 1.0.4 backup restores into PostgreSQL; the audit merge rules; replace mode rolls back on a failure halfway.
- **Dialect audit.** `tests/test_sql_dialect_audit.py` covers the tool. CI runs `python tools/sql_dialect_audit.py --check` as a report from S44 and as a blocking step from S49.
- **Performance.** A large data set (10 000 notes, 100 000 chain run log lines, 50 000 terminal jobs) timed for list, search and dashboard on both engines.
- **Platforms.** Windows and Linux both, in CI and by hand; nothing is recorded as tested on a platform it did not run on.
## Size and updater limits
| Item | Size |
|---|---|
| Updater limits (`Update/update_helpers.py` 26 to 32) | package 200 MB, 100 MB per entry, 600 MB unpacked, compression ratio 200 |
| Tracked files today | about 13.9 MB unpacked; the release also carries the CVE index (about 20 MB compressed). The 1.0.4 release zip was not measured here. |
| PostgreSQL archives added to the zip (18.7.0) | 24.4 MB Windows plus 14.4 MB Linux, already compressed, about 39 MB; largest entry 24.4 MB |
| Unpacked on the user's disk | about 107 MB on Windows (about 90 MB with the allowlist), about 57 MB on Linux, in `Runtime/pg/` |
| Empty cluster after `initdb` | not measured (PostgreSQL clusters usually start around 40 MB) |
| Driver wheels | `psycopg-binary` 2.8 to 3.8 MB per platform, installed by `RunNote.py` like other packages |
| Code snapshots (`OldVersions`, last 2) | each grows by the 39 MB of archives unless `Assets/pg` is skipped; skipping is safe because `Runtime/pg` keeps the unpacked binaries per version |
| First start | unpacking plus `initdb`: not measured; expect seconds to tens of seconds on Windows with Defender scanning, shown with progress |
The release stays far under the 200 MB limit. A per platform release zip would halve the PostgreSQL part but changes the release asset name the updater checks (`LOYA-NG-vX.Y.Z.zip`), so one zip for both platforms is proposed.
## Risks
| Risk | Impact | Mitigation |
|---|---|---|
| 203 SQL calls rely on errors being swallowed inside a transaction | PostgreSQL aborts the transaction; the next statements fail in odd places | `try_execute` with savepoints, `IF NOT EXISTS` DDL, the two engine suite |
| Root on Linux, elevated LOYA on Windows | the embedded server refuses to start | detect before `initdb`, fall back to SQLite with a message |
| Two engines to maintain | every feature and test twice | the layer, the dialect audit in CI, shared migration modules, the both engine mixin |
| Plaintext on disk if option A is chosen | a copied data folder reveals note text, evidence, chats | recommend option B |
| Bundled binaries: OpenSSL 1.1 and ICU 60 in the Linux build, unknown VC++ runtime needs on Windows, third party packaging | security updates depend on Zonky; a missing DLL stops the server | pin and hash, track releases, test on clean Windows and current Kali VMs, SQLite fallback |
| Orphans and wrong typed values in existing SQLite files | foreign keys or casts fail during the move | count first, `migration_orphans`, coerce with a report, the move is confirmable and reversible |
| NUL characters in text | PostgreSQL refuses the row | strip or escape on copy and on write, with a test |
| Watchers rely on file mtimes (`store_signature`, Mini window, dashboard) | the UI stops noticing changes | `store_revisions` bumped in the same transaction |
| Connection cost | per call connects become slow | a small pool in the layer |
| Postmaster left running after a crash | port held, a second start fails | adopt or stop it through `postmaster.pid` at start, recovery console entry |
| An old updater ignores new top level folders | binaries missing after the first update to 2.0.0 | ship them under `Assets/pg/`, unpack into `Runtime/` |
| PostgreSQL major version changes | the cluster cannot be opened by the new binaries | per major cluster folders, restore from the pre update SQLite snapshot |
| Remote or shared servers | jobs of one client marked orphaned by another, data leaves the machine | one client per database through an advisory lock, TLS `verify-full`, a clear Settings warning |
| `Data/` inside a synced folder (OneDrive) | cluster corruption | warn when the install path is inside a known sync folder (the same risk exists for SQLite) |
| Sort and match differences (`LIKE`, NULL order, collation) | lists and searches change order or results | `--locale=C`, `lower()` sorts, NULLS FIRST where needed, behaviour tests |
## Decisions waiting for the owner's sign-off
| Id | Decision | Options | Recommendation | Status |
|---|---|---|---|---|
| D1 | Where PostgreSQL runs | (a) embedded server in `Data/pg/` started by LOYA; (b) a server the user installs; (c) a remote server | (a) as the default, (b) and (c) as advanced options; (c) limited to one LOYA client per database for 2.0.0 | Waiting for the owner's sign-off |
| D2 | Encryption at rest | A: secret columns encrypted in the app, PostgreSQL for everyone; B: PostgreSQL only with encryption at rest off, SQLCipher stays the encrypted mode | B (see [Encryption at rest options](#encryption-at-rest-options)) | Waiting for the owner's sign-off |
| D3 | SQLite after 2.0.0 | keep as a supported engine and fallback, or remove after the move | keep: it is the encrypted mode under B, the fallback for root and elevated accounts and failed starts, and the backup format | Waiting for the owner's sign-off |
| D4 | Source of the PostgreSQL binaries | Zonky Maven builds, `pgembed`, a build of our own | Zonky, a release at least two weeks old, PostgreSQL 17 or 18, hashes pinned | Waiting for the owner's sign-off |
| D5 | Attachments | keep on disk with database references, or move into the database as blobs | keep on disk | Waiting for the owner's sign-off |
| D6 | Backup format on PostgreSQL | SQLite snapshot inside `.loyabak`, or `pg_dump` | SQLite snapshot | Waiting for the owner's sign-off |
| D7 | Release packaging | one zip with both platforms' archives, or one zip per platform | one zip (about 39 MB more) | Waiting for the owner's sign-off |
| D8 | Default engine for existing installs | move automatically at the first 2.0.0 start, or offer the move in Settings | offer it in Settings with a backup first; new installs without encryption start on PostgreSQL | Waiting for the owner's sign-off |
| D9 | Saved and recent searches | migrate into `saved_searches`, or drop them if they are no longer used | confirm use in S45 first, drop if unused | Waiting for the owner's sign-off |
## What each later session takes from here
- **S44:** the layer contract above, the psycopg pins, the engine switch in `_isolate.py`, `try_execute`, the error class tree; the dialect audit in CI as a report.
- **S45:** the PostgreSQL DDL with the type mapping and foreign keys above, the store tables, `store_revisions`, the shared migration modules and the baseline.
- **S46:** `pg_runtime.py` as described, the binaries under `Assets/pg/` unpacked into `Runtime/pg/`, the root and elevated fallback, health check and recovery entries, hidden windows.
- **S47:** the engine neutral copier, the journal, orphans and type checks, confirmation and the way back.
- **S48:** the chosen encryption option, lock closing the pool, the SQLite snapshot backups and restores.
- **S49:** remove the 108 findings outside the allowed list, make `--check` blocking, the PostgreSQL CI job, the performance check, the docs.
