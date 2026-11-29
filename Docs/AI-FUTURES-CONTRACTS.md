# AI Futures data contracts
The shared contracts of N8 AI Futures (contract version 1.0, session S27). Sessions S28 to S41 build their own modules against them and never edit them; a needed change goes into the session handoff and is made centrally with a contract version bump. Which sources may be read is in [AI-FUTURES-SOURCES.md](AI-FUTURES-SOURCES.md).
## Frozen contract files
| File | Holds |
|---|---|
| `Cores/Services/ai_futures/registry.py` | The deny by default source registry: `Source` entries, `decision`, `lookup`, `require_readable`, `project`, `pseudonym_inputs`, `row_allowed`, `selectable_sources`, `children_of`, `LICENSES`, `RESERVED_SCHEMA_STEPS` |
| `Cores/Services/ai_futures/models.py` | The normalized `Record`, its constants, `stable_id`, `derived_id`, `entity_id`, `target_entity`, `pseudonym`, `source_info`, `source_hash`, `content_hash`, `relationship`, `reference`, `observation`, `cvss_entry`, `epss_entry`, `normalize_timestamp`, `validate_record` |
| `Cores/Services/ai_futures/schemas/record.schema.json` | JSON Schema (draft 2020 12 subset) of one record; S34 copies it to `schemas/record.schema.json` in every package |
| `Cores/Services/ai_futures/schema_lite.py` | A dependency free validator for that schema subset (`validate`, `load_schema`, `unsupported_keywords`) |
| `Cores/Services/ai_futures/contracts.py` | `ExportContext`, `ProcessResult`, `SanitizedText`, `OutputRow`, `Issue`, `FileEntry`, the base classes, the component paths of S29, S33, S34 and S38 |
| `Cores/Services/ai_futures/profiles.py` | The eleven export profiles, their folders, formats, record types and converter paths; `load_component` |
| `Cores/Services/ai_futures/layout.py` | Package folder and file names, formats, split and chunk defaults, `is_safe_relative_path`, `package_name` |
| `adapters/`, `processors/`, `converters/`, `quality/`, `writers/` | Empty packages so parallel sessions only add their own files |
## Pipeline
1. **read** (S28): each `SourceAdapter` calls `check_access(context)`, reads through `common_db.connection()`, `doc_store` or the owning service, passes every row through `self.project(key, row)` (and `self.row_allowed`), and yields finalized `Record` objects (`record.finalized()`) with `review_status="pending"`. Adapters never write, never execute, never log values.
2. **classify, secrets, sanitize, pseudonymize, provenance, review** (S29): `contracts.PROCESSORS` in that order. Each `Processor.process(record, context)` returns `ProcessResult(record, decision, reasons)`; `decision` is `accept`, `quarantine` or `reject`; `reasons` are snake case codes, never captured text. `ReviewGate` sets `approved` only when `ApprovalStore.status(dataset_key, record.id, record.source["source_hash"])` says so.
3. **convert** (S30 to S33): for each profile in `profiles.expand(context.profile_ids)`, `Converter.accepts(record)` (approved and of a listed record type) then `convert(record, context)` yields `OutputRow`s; `finish(context)` yields aggregate rows (indexes, corpus files).
4. **quality and split** (S33): `QualityCheck.check(rows, context)` yields `Issue`s; `GroupedSplitter.assign(rows, context)` fills `OutputRow.split` for paths with `{split}`.
5. **write and finalize** (S34): `PackageWriter.begin`, `write_rows`, `finalize(manifest)` or `abort`, using one `Writer` per file format.
6. **run** (S35): the export service builds the `ExportContext`, drives the stages with `context.report(stage, done, total)` and calls `context.check_cancelled()` between batches, which raises `ExportCancelled` or `ExportLocked`.
## Normalized record
| Field | Type | Required | Meaning |
|---|---|---|---|
| `schema_version` | `"1.0"` | yes | Record schema version, independent of the app and dataset versions |
| `id` | `<record_type>:<24 hex>` | yes | Stable id, see below |
| `record_type` | enum `models.RECORD_TYPES` | yes | note, note_revision, note_template, command, command_revision, quick_space_item, finding, finding_template, report, report_section, report_template, report_revision, evidence, evidence_asset, attachment_derivative, cve, attack_technique, target_element, target_observation, chain, ai_chat, generated_example |
| `entity_id` | entity id | no | The public thing a record describes (`cve:CVE-2024-1234`, `attack:T1110.003`) so relationships can find it |
| `title`, `content` | string | yes | Title and body as read; S29 sanitizes, S30 turns HTML into Markdown |
| `content_format` | `text`, `markdown`, `html`, `json` | yes | Format of `content` |
| `category_path` | list of strings | no | Note group split on `/`, command category and sub category, finding category |
| `tags`, `platform`, `technology` | lists of strings | no | `platform` uses lower case ids (`windows`, `linux`, `web`, `ad`, `cloud`) |
| `source` | object | yes | `key` (concrete registry key), `origin` (user, builtin, public, machine, ai_draft), `natural_key`, `source_hash`, `licenses`, optional `adapter`, `version`, `url` |
| `references` | list of `{kind, value, url, title}` | no | Citations: url, cve, cwe, attack, owasp, capec, document |
| `relationships` | list of `{type, target, attributes}` | no | Graph edges, see below |
| `observations` | list of `{kind, text, state, observed_at, attributes}` | no | What was seen (scan services, command output lines); `state` is an evidence state |
| `interpretation` | string or null | no | What the analyst concluded, kept apart from observations |
| `severity` | critical, high, medium, low, info | no | Impact rating |
| `confidence` | high, medium, low | no | How sure, separate from severity |
| `assessment` | observed, suspected, confirmed, false_positive, informational, inconclusive, not_tested | no | Evidence state of the whole record (labels in `models.EVIDENCE_STATE_LABELS`) |
| `scores` | `{cvss:[{version, vector, score, severity}], epss:{score, basis, cve_ids}, kev}` | no | CVSS 2.0, 3.0, 3.1 and 4.0 side by side; EPSS basis `cve` or `max_of_cves` |
| `attributes` | object | no | Type specific extras (command text and noise level, chain graph metadata, element priority) |
| `review_status` | pending, approved, rejected, quarantined | yes | Adapters always emit `pending` |
| `created_at`, `updated_at` | ISO 8601 or null | no | Source timestamps, normalized by `normalize_timestamp` |
| `content_hash` | `sha256:<64 hex>` | yes | Hash of the content fields |
Use null or leave a field out when the source has nothing for it; `Record.to_dict()` drops empty optional fields. `Record.from_dict` refuses unknown fields. `models.validate_record` runs the schema and then checks the id prefix, the content hash, entity ids, relationship targets and license ids.
## Ids, hashes and pseudonyms
1. `stable_id(record_type, source_key, natural_key)` is `record_type + ":" + sha256("loya-ai-record-v1" US record_type US source_key US natural_key)[:24]`, with US the 0x1f separator and NFC normalized, stripped text. `source_key` is the concrete key (`doc:Profiles/p1/target_values.json`), `natural_key` the row id or uid (`7`, `rpt1/f1`, `CVE-2024-1234`). Same row, same id, on every export.
2. `derived_id(parent_id, part, record_type=None)` gives chunk and example ids (`part` like `chunk:3`).
3. `content_hash(record)` is sha256 of the canonical JSON (sorted keys, no spaces, NFC, LF line endings, no NaN) of the `models.HASH_FIELDS` that are present: record_type, entity_id, title, content, content_format, category_path, tags, platform, technology, references, relationships, observations, interpretation, severity, confidence, assessment, scores, attributes. References and relationships are sorted first. Id, source, review status, timestamps and schema version are not part of it. S33 uses it for exact duplicates.
4. `source_hash(fields)` is sha256 of the canonical JSON of the projected source row before sanitization; adapters put it in `source.source_hash` through `source_info`. Approvals are tied to it, so any change in the source invalidates the approval.
5. `target_entity(profile_id, target_id, key)` is `target:t-` plus the first 16 hex of HMAC SHA256 over `"target" US profile_id/target_id` with the export pseudonym key (at least 16 random bytes, `ExportContext.pseudonym_key`). The key and the reverse mapping are never written to the package, previews or logs. A saved profile (S37) keeps its key in `AiExportProfiles` so incremental exports reuse the same pseudonyms; an ad hoc export uses a fresh key.
6. `pseudonym(kind, value, key)` is the same HMAC for other kinds S29 needs (host names found in text, for example).
## Relationships
| Type | From | To | Attributes |
|---|---|---|---|
| `links_to` | note | note (from `notelink:` anchors and `[[ ]]` links) | |
| `indexes` | index note | each note its rule covers | `rule`: group, tag, target, notes |
| `part_of` | report_section, finding, command, chain step | report, note, chain | `position` |
| `revision_of` | note_revision, command_revision, report_revision | the current record | `action` |
| `derived_from` | finding, report, generated_example | finding_template, report_template, source record | |
| `uses_command` | chain, note | command | `position` |
| `tied_to_target` | note | `target:t-...` (from `NoteTargets`) | |
| `affects_target` | finding | `target:t-...` (from `ReportFindingTargets` through `ReportTargets`) | |
| `observed_on` | target_observation | `target:t-...` | |
| `evidence_for` | evidence, evidence_asset | finding | `caption` |
| `references_cve` | finding, note, finding_template | `cve:CVE-...` | `epss`, `kev`, `cvss_version` |
| `maps_to_attack` | finding, note, finding_template | `attack:T....` | `tactics` |
| `has_cwe`, `has_owasp` | finding, finding_template | `cwe:CWE-...`, `owasp:...` | |
A target is never a record: it exists only as a `target:t-` pseudonym. Index rules of kind `target` are exported with the pseudonym, never the profile or target id. CVSS version, vector and score live in `scores.cvss`; the highest EPSS of a finding's CVEs is `scores.epss` with basis `max_of_cves`.
## Interfaces
| Class (contracts.py) | Methods | Implemented by |
|---|---|---|
| `SourceAdapter` | `source_keys`, `record_types`, `concrete_keys(context)`, `check_access(context)`, `project`, `pseudonym_inputs`, `row_allowed`, `count_records(context)`, `iter_records(context)` | S28 |
| `Processor` | `name`, `process(record, context)` returning `ProcessResult` | S29 |
| `Sanitizer(Processor)` | `sanitize_text(text, context)` returning `SanitizedText(text, removed)`, `removed` as `(kind, count)` pairs | S29 |
| `ApprovalStore` | `status(dataset_key, record_id, source_hash)`, `decide(dataset_key, record_id, source_hash, content_hash, decision)`, `approve_source(dataset_key, source_key, records)`, `forget(dataset_key)` | S29 |
| `Converter` | `profile_id`, `profile()`, `accepts(record)`, `convert(record, context)`, `finish(context)` | S30, S31, S32, S33 |
| `QualityCheck` | `name`, `check(rows, context)` yielding `Issue(code, severity, message, record_ids, path)` | S33 |
| `Splitter` | `assign(rows, context)` | S33 |
| `Writer` | `file_format`, `open(staging_root, relative_path)`, `write(handle, payload)`, `close(handle)` returning `FileEntry` | S34 |
| `PackageWriter` | `begin(context)`, `write_rows(rows, context)`, `finalize(manifest, context)`, `abort()` | S34 |
| `Drafter` | `draft(records, context)` yielding `generated_example` records, origin `ai_draft`, review `pending` | S38 |
`ExportContext` carries `export_id`, `dataset_key`, `dataset_name`, `dataset_version`, `base_version`, `profile_ids`, `source_keys` (explicit selection; empty means nothing), `include_review`, `options`, `split_seed` 42, `split_ratios` (0.8, 0.1, 0.1), `chunk_tokens` 800, `chunk_overlap` 100, `pseudonym_key`, `cancel_event`, `is_locked`, `progress`, plus `cancel()`, `is_cancelled()`, `check_cancelled()`, `report(stage, done, total)`, `target_entity(profile_id, target_id)` and `selected(source_key)`. `OutputRow` carries `profile_id`, `path` (relative, may hold `{split}`), `file_format`, `payload`, `record_ids`, `group_key` (the split group), `split`, `token_estimate`, and `resolved_path()`. Components are found by dotted path with `profiles.load_component("module:Class")`, which returns None while a module does not exist yet, so nobody edits a shared list.
## Who owns which file
| Session | Files it creates (all under `Cores/Services/ai_futures/` unless shown) | Contract |
|---|---|---|
| S28 | `adapters/notes.py`, `commands.py`, `reports.py`, `evidence.py`, `chains.py`, `cve.py`, `targets.py`, `quick_space.py`, `ai_chats.py`, `attachments.py`, `builtin.py`; tests `tests/test_ai_futures_adapters*.py` | One `SourceAdapter` per row of the adapter map below, class names exactly as in `registry.Source.adapter` |
| S29 | `processors/classify.py` `SourceClassifier`, `processors/secrets.py` `SecretFilter`, `processors/sanitize.py` `ContentSanitizer`, `processors/pseudonym.py` `Pseudonymizer`, `processors/provenance.py` `ProvenanceCheck`, `review.py` `ReviewGate` and `ApprovalStore`; schema step 22 `AiReviewApprovals` in `Cores/common_db.py` | Reuse `Cores/secret_keys.py`, `terminal_service._SECRET_PATTERNS` and `redact_secrets`, `notes_service.sanitize_note_html`; TargetLoot values are never read, only checked against |
| S30 | `converters/rag.py` `RagConverter` | Profile `rag` |
| S31 | `converters/sft.py` `SftConverter`, `converters/cpt.py` `CptConverter`, `converters/dpo.py` `DpoConverter`, `converters/frameworks.py` | Profiles `sft`, `cpt`, `dpo`; Parquet only when `profiles.optional_format_available("parquet")` |
| S32 | `converters/tool.py` `ToolConverter`, `converters/vulnerability.py` `VulnerabilityConverter`, `converters/evidence.py` `EvidenceConverter`, `converters/methodology.py` `MethodologyConverter`, `converters/reporting.py` `ReportingConverter` | Profiles `tool`, `vulnerability`, `evidence`, `methodology`, `reporting` |
| S33 | `converters/evaluation.py` `EvaluationConverter`, `quality/validate.py` `SchemaCheck`, `quality/dedupe.py` `DuplicateCheck`, `quality/conflicts.py` `ConflictCheck`, `quality/leakage.py` `LeakageCheck`, `quality/splits.py` `GroupedSplitter` | Profile `evaluation`; splits grouped by `OutputRow.group_key` |
| S34 | `writers/jsonl.py` `JsonlWriter`, `writers/json_files.py` `JsonWriter`, `writers/text_files.py` `MarkdownWriter` and `TextWriter`, `writers/yaml_files.py` `YamlWriter`, `writers/parquet.py` `ParquetWriter`, `writers/package.py` `PackageWriter` | Layout below; encryption through `Cores/loyabak.py`; readable copies with encryption at rest need `security_service.plain_export_allowed` |
| S35 | `service.py`, `jobs.py`; `Cores/Bridge/ai_futures_api.py` `AiFuturesAPI`, attached in `Cores/Bridge/api.py` as `self.aiFutures` | Preview, validate, start, poll, cancel; no MCP tool |
| S36 | `UI/js/components/ai-futures.js`, `UI/css/ai-futures.css`, the AI Futures sub tab in `UI/pages/settings.html`; `tests/js/ai_futures.js` | Calls `aiFutures.*` through `bridgeCall` only |
| S37 | `history.py`, `saved_profiles.py`, `incremental.py`; schema steps 23 to 26 | Deletion markers in `metadata/deletions.jsonl` |
| S38 | `generation.py` `Drafter` | Existing providers and consent only; drafts stay `pending` |
| S39 | `tools/ai_futures/validate_dataset.py`, `dataset_statistics.py`, `convert_dataset.py` | Standard library only, never import `Cores`; S34 copies them into `utilities/` |
| S40 | `tests/test_ai_futures_e2e.py`, `tests/test_ai_futures_security.py` | Fixes go to the owning module |
| S41 | `Docs/AI-FUTURES.md`, `Docs/AI-DATASET-SCHEMAS.md`, `Docs/AI-DATASET-SECURITY.md` | Documents what the code does |
## Adapter map for S28
| Module | Class | Source keys it reads |
|---|---|---|
| `adapters/notes.py` | `NotesAdapter` | `db:Notes`, `db:NoteTargets` |
| `adapters/notes.py` | `NoteRevisionsAdapter` | `db:NotesHistory` |
| `adapters/notes.py` | `NoteTemplatesAdapter` | `doc:notes_templates.json` |
| `adapters/commands.py` | `CommandsAdapter` | `db:Commands` |
| `adapters/commands.py` | `CommandLibraryAdapter` | `db:CommandsNotes` |
| `adapters/commands.py` | `CommandRevisionsAdapter` | `db:CommandsHistory`, `db:CommandsNotesHistory` |
| `adapters/chains.py` | `ChainsAdapter` | `db:Playbooks`, `db:PlaybookSteps`, `db:ChainGraphs` |
| `adapters/reports.py` | `ReportsAdapter` | `db:Reports` |
| `adapters/reports.py` | `ReportSectionsAdapter` | `db:ReportSections` |
| `adapters/reports.py` | `FindingsAdapter` | `db:ReportFindings`, `db:ReportTargets`, `db:ReportFindingTargets` |
| `adapters/reports.py` | `FindingLibraryAdapter` | `db:FindingLibrary` |
| `adapters/reports.py` | `ReportTemplatesAdapter` | `db:ReportTemplates` |
| `adapters/reports.py` | `ReportRevisionsAdapter` | `db:ReportVersions` |
| `adapters/evidence.py` | `EvidenceAdapter` | `db:ReportEvidence` |
| `adapters/evidence.py` | `EvidenceAssetsAdapter` | `db:ReportAssets` |
| `adapters/cve.py` | `CveRecordsAdapter` | `db:CveRecords`, `db:CveKev` |
| `adapters/cve.py` | `CveIndexAdapter` | `cveindex:cve` |
| `adapters/cve.py` | `AttackTechniquesAdapter` | `asset:attack/attack-enterprise.json` |
| `adapters/targets.py` | `TargetElementsAdapter` | `doc:target_values.json`, `doc:Profiles/*/target_values.json` |
| `adapters/targets.py` | `TargetObservationsAdapter` | `derived:Targets.json#services`, `derived:Targes.json#services`, `derived:Profiles/*/Targets.json#services` |
| `adapters/targets.py` | `ElementMeaningsAdapter` | `builtin:ai_element_rules.ELEMENT_MEANINGS` |
| `adapters/quick_space.py` | `QuickSpaceAdapter` | `doc:QuicSpace.json` |
| `adapters/ai_chats.py` | `AiChatsAdapter` | `doc:ai_sessions/*.json` |
| `adapters/attachments.py` | `AttachmentDerivativesAdapter` | `dir:Attachments`, `dir:NoteImages` |
| `adapters/builtin.py` | `BuiltinReportTemplatesAdapter` | `builtin:report_templates.BUILTIN` |
| `adapters/builtin.py` | `BuiltinFindingLibraryAdapter` | `builtin:report_templates.LIBRARY` |
| `adapters/builtin.py` | `FlowDemosAdapter` | `builtin:flow_demos.DEMOS` |
Adapters for pattern keys override `concrete_keys(context)` to list the real keys (one per profile folder or chat file). Target observations read the targets store only to take `services` and the target id for `target_entity`; names and values are never held in a record.
## Export profiles
| Id | Folder | Formats (optional) | Converter | Session |
|---|---|---|---|---|
| `rag` | `knowledge/` | md, json, jsonl | `converters.rag:RagConverter` | S30 |
| `sft` | `training/sft/` | jsonl | `converters.sft:SftConverter` | S31 |
| `cpt` | `training/cpt/` | jsonl, txt (parquet) | `converters.cpt:CptConverter` | S31 |
| `dpo` | `training/dpo/` | jsonl | `converters.dpo:DpoConverter` | S31 |
| `tool` | `tools/` | jsonl, json | `converters.tool:ToolConverter` | S32 |
| `evidence` | `evidence/` | jsonl | `converters.evidence:EvidenceConverter` | S32 |
| `methodology` | `methodology/` | json (yaml) | `converters.methodology:MethodologyConverter` | S32 |
| `vulnerability` | `vulnerabilities/` | jsonl (parquet) | `converters.vulnerability:VulnerabilityConverter` | S32 |
| `reporting` | `reporting/` | md, jsonl | `converters.reporting:ReportingConverter` | S32 |
| `evaluation` | `evaluation/` | jsonl | `converters.evaluation:EvaluationConverter` | S33 |
| `complete` | every folder | all of the above | none: S34 runs every other profile | S34 |
The record types each profile accepts and its expected file names are `Profile.record_types` and `Profile.primary_files` in `profiles.py`. `sft`, `dpo` and `evaluation` need defensible expected answers (`needs_expected_answers`): no answer, no row.
## Dataset package
A package is a folder or ZIP named `layout.package_name(name, version)` (`acme-web-v1.2.0`), format `loya-ai-dataset` version 1, dataset version `X.Y.Z` independent of the app version. Root files: `README.md`, `manifest.json`, `checksums.sha256`. Folders: `schemas/`, `metadata/` (`taxonomy.json`, `sources.json`, `provenance.jsonl`, `relationships.jsonl`, `licenses.json`, `deletions.jsonl`), `knowledge/`, `tools/`, `vulnerabilities/`, `methodology/`, `evidence/`, `reporting/`, `training/`, `evaluation/`, `validation/` (`validation_report.json`, `issues.jsonl`, `statistics.json`, `quarantine.jsonl`) and the optional `utilities/`. Only selected outputs are written. Every path passes `layout.is_safe_relative_path`. The manifest holds the `layout.MANIFEST_FIELDS`; counts use `layout.COUNT_KEYS` (source, approved, exported, skipped, quarantined, duplicate) and token counts are labelled `estimated`. An encrypted package uses the extension `.loyaai`. A raw application database is never part of a package.
## Reserved schema steps
`common_db.DB_SCHEMA_VERSION` is 31 (step 31 adds the notes order tables). Step 22 shipped with S29 and steps 23 to 26 with S37. AI Futures owns these steps; each table is registered as excluded, and the registry test checks that every reserved step is recorded and created its table. Steps 23 to 26 came after step 30, so `apply_migrations` runs each of them when it is not recorded in `SchemaMigrations` (never by comparing the version) and records it, whatever the version is. `ensure_schema` also creates the tables with `CREATE TABLE IF NOT EXISTS`.
| Step | Table | Session | Columns |
|---|---|---|---|
| 22 | `AiReviewApprovals` | S29 | `id, dataset_key, record_id, source_key, source_hash, content_hash, decision, decided_at`, unique `(dataset_key, record_id)` |
| 23 | `AiExportHistory` | S37 | `id, export_id (unique), profile_uid, dataset_key, dataset_name, dataset_version, base_version, profiles, settings, state, counts, changes, manifest_sha256, output_name, output_path, output_mode, encrypted, message, started_at, finished_at`, index `(dataset_key, state, id)` |
| 24 | `AiExportProfiles` | S37 | `id, uid (unique), name, dataset_key (unique), config, key_store, key_created_at, created_at, updated_at`; no key column, see the S37 addendum |
| 25 | `AiSplitAssignments` | S37 | `dataset_key, group_key, split, assigned_at`, primary key `(dataset_key, group_key)` |
| 26 | `AiExportRecords` | S37 | `export_id, record_id, content_hash, split`, primary key `(export_id, record_id)` |
| 27 to 29 | spare | N8 | Ask centrally before use |
They live in the main database, so encryption at rest covers them. They hold settings, ids, hashes and counts, never record content.
## Rules for every AI Futures session
1. Read only through `registry.require_readable` and `project`; a key the registry does not know is denied.
2. Never read `TargetLoot` values, target names or element values into a record, preview, log or temporary file; S29 may compare text against them in memory to remove them.
3. Never execute a command, chain, script or dataset content, and never call the network outside the existing CVE choke point.
4. Do not alter source records during export.
5. Optional dependencies (pyarrow, PyYAML) are imported only inside the writer or converter that needs them, and their absence never blocks a plain export.
6. Errors for the user are `ValueError("readable text")`; reasons and issue codes never carry captured values.
7. New tests import from `_isolate` and live in `tests/test_ai_futures_<area>.py`.
## Addendum: S35 integration (contract 1.0 unchanged)
S35 adds the export service, the job runner and the bridge. Nothing above changes; the points below are how the frozen pieces are wired together.
### Modules
| File | Holds |
|---|---|
| `Cores/Services/ai_futures/service.py` | `normalize_config`, `validate_config`, `catalog`, `preview`, `review_queue`, `decide`, `approve_source`, `review_counts`, `forget_reviews`, `prepare_export`, `export`, `ExportRun`, `validate_package`, `session_pseudonym_key`, `forget_session_keys`, `EXTRA_RECORD_SOURCES` |
| `Cores/Services/ai_futures/jobs.py` | `JobManager` and the module functions `start`, `poll`, `cancel`, `wait`, `on_app_lock`, `add_listener`, `remove_listener` |
| `Cores/Bridge/ai_futures_api.py` | `AiFuturesAPI`, attached in `Cores/Bridge/api.py` as `self.aiFutures`; every method is refused while LOYA is locked |
### Export settings
The bridge and the service take one settings object. Unknown keys are refused.
| Key | Meaning |
|---|---|
| `dataset_key` | Review and approval scope, default `adhoc` |
| `dataset_name`, `dataset_version`, `base_version` | Package name and versions (`X.Y.Z`) |
| `profiles` | Profile ids, `complete` expands to every other profile |
| `sources` | Registry keys from `catalog().sources[].key`; a child key (`db:NoteTargets`) needs its parent; review sources need `include_review: true` |
| `include_review` | Explicit opt in for review sources |
| `options` | `cve_scope` (`all`, `selected`, `referenced`), `cve_ids`, `cve_products`, `cve_published_from`, `cve_published_to`, `excluded_licenses`, `evidence_max_chars`, `include_watchlist`, `optional_formats` (list or per profile object), and per profile objects `rag` (`chunk_mode`, `markdown_files`), `sft` (`include_system`, `system_prompt`, `frameworks`), `cpt` (`text_format`, `min_tokens`, `txt`, `parquet`, `frameworks`), `dpo` (`frameworks`) |
| `split` | `{seed, ratios}` |
| `chunk` | `{tokens, overlap}` |
| `include_utilities` | Copies the three `tools/ai_futures` scripts into `utilities/` |
| `output` | `{mode: folder, zip or encrypted, folder}`; the folder must exist, lie outside the data folder and, through the bridge, be one the user picked |
| `limits` | `max_records`, `max_rows`, `max_memory_mb` (defaults 500000, 300000, 2048; since S40 the memory estimate counts the whole held row and the quality pass, about 8 times the row text) |
### How the gaps of the earlier sessions are closed
1. Source keys: the context gets exactly the selected registry keys; `ExportContext.selected` adds children through their parent. Adapters run with CVE adapters last so `referenced_cve_ids` is complete before CVEs are filtered.
2. Pseudonym key: one random 32 byte key per `dataset_key`, held in memory for the unlocked session only, so review ids (target observations use the pseudonym as natural key) match at export time. Each run gets a copy that is zeroed when the run ends. All session keys are zeroed on app lock and by `forget_reviews`. S37 passes the saved profile key instead (`prepare_export(pseudonym_key=...)`).
3. Attribute mapping (`service.map_attributes`, applied right after reading, before the processors): chain steps get `command_src` from the adapter's `src`; CVE records without `products` get them from `affected`. Everything else the converters read is emitted by S28 under the same name.
4. Options not in `ExportContext` go into `context.options` under the names the converters read. `referenced_cve_ids` is built from approved records (`references_cve` relationships and `cve` references) plus, with `include_watchlist`, CVE ids on the CVE Intel watchlist.
5. Streaming: `VulnerabilityConverter.stream` drives the record loop; records fan out to every other selected converter on the way, and vulnerability rows are written in batches of 500 after a per row schema check and an exact duplicate check. Other profiles are held for quality and split, bounded by `max_rows` and `max_memory_mb`.
6. Quality order on held rows: `LeakageCheck.isolate_benchmark` (only when evaluation and a training or RAG profile are selected), `GroupedSplitter.assign` over all split rows of all profiles together, then `SchemaCheck` (rows with errors are dropped and counted), `DuplicateCheck` (near duplicates only up to 5000 rows), `ConflictCheck`, `LeakageCheck`. Every row from one record gets `converters.evaluation.scenario_key(record)` as its group key, so related rows share a split across profiles.
7. Validation files: processor reason counts, `adapter.skipped`, converter `issues()` (or `skipped` as counts when a converter has no `issues`) and quality issues go to `validation/issues.jsonl` (capped at 20000 with an `issues_truncated` entry); quarantined records go to `validation/quarantine.jsonl` with the stage prefix stripped from reasons.
8. Schemas: S34's `PackageWriter.write_schema(path, schema, applies_to)` writes the converter schemas as `schemas/rag.document.schema.json`, `rag.chunk`, `sft.example`, `cpt.text` and `dpo.pair`, and the manifest file entry of each covered file names its schema in `schema`. Framework layouts in subfolders are not covered.
9. Metadata: `provenance.jsonl` and `relationships.jsonl` list every approved record, `taxonomy.json` counts record types, categories, tags, platforms and technologies, and the manifest `sources` and `licenses` feed `sources.json` and `licenses.json`.
10. Counts: `source` records read, `approved`, `quarantined`, `skipped` (rejected plus not yet approved), `duplicate` (exact duplicate rows), `exported` from the writer. `source = approved + skipped + quarantined`.
11. Validator fixes in S33 and S39: a row counts as a full record only when it also has `review_status`, so RAG documents and chunks are checked against their own schemas; the SFT, DPO and CPT shape checks of `validate_dataset.py` apply to split files directly in the profile folder, not to framework layouts in subfolders.
### Jobs and the app lock
One export runs at a time in a daemon thread. `start` checks the settings, the PIN (readable copy with encryption at rest) or the password (encrypted package) and creates the staging folder before it returns, so those errors reach the caller directly. States: `starting`, `running`, `cancelling`, then `done`, `cancelled`, `locked` or `failed`. `security_service.lock_now` calls `jobs.on_app_lock`, which marks the job, sets its cancel event and zeroes the session keys; `ExportContext.check_cancelled` also sees `common_db.is_locked()`. On cancel, lock or error the package writer aborts (staging and partial output removed), and the run zeroes its key copy and drops held rows, restricted values and the review snapshot. A failure shows the error type only, never its text, unless it is a `ValueError` for the user. Stale staging folders are swept before the first job of a process. S37 registers `jobs.add_listener(callback)`: the callback receives the final poll payload plus `split_assignments` (group key to split) of a finished export. S38 adds generated examples by appending a callable `(context) -> records` to `service.EXTRA_RECORD_SOURCES`; those records go through the processors and the review gate like any other. No MCP tool exposes any of this.
### Bridge methods (`aiFutures.*`)
| Method | Returns |
|---|---|
| `catalog()` | `sources` (key, classification, opt_in, reason, record_types, origin, licenses, children), `profiles` (id, label, folder, formats, optional_formats with `available`, record_types, needs_expected_answers, installed, frameworks), `output_modes`, `cve_scopes`, `licenses`, `defaults`, `limit_bounds`, `encryption_at_rest`, and through the bridge only `excluded` (key, reason of every excluded source, added in S36 for the settings page) |
| `validate(settings)` | `valid`, `errors`, `warnings`, `needs_pin`, `needs_password`, `settings` (normalized, without the folder), `package_name` |
| `preview(settings, sample_size)` | `sampled`, `truncated`, `decisions`, `statuses`, `reasons`, `estimates` per source, `records` (id, record_type, source_key, review_status, decision, reasons, profiles, and for accepted records only a sanitized `title` and `excerpt`), `profiles` |
| `review_queue(settings, limit, offset, status)` | `items` (record views plus `stale`), `total`, `offset`, `limit`, `truncated`, `dataset_key` |
| `decide(settings, record_ids, decision)` | `updated`, `missing`, `refused`, `truncated`; decision `approved`, `rejected` or `pending` |
| `approve_source(settings, source_key)` | `approved`, `source_key`; eligible sources only |
| `review_counts(dataset_key)`, `forget_reviews(dataset_key)` | Counts per decision; `forgotten` |
| `pick_output_folder()` | `{path, name}` or null; remembers the folder for `start` |
| `start(settings, pin, password)` | The poll payload of the new job |
| `poll(job_id)` | `job_id`, `state`, `active`, `stage`, `done`, `total`, `percent`, `started_at`, `finished_at`, `elapsed_seconds`, `message`, `result`; with no id the running or last job, or `state: idle` |
| `cancel(job_id)` | `cancelled`, `state` |
| `pick_package(kind)` | `{path, name, kind}` for a folder or a ZIP to check |
| `validate_package(path)` | `valid`, `exit_code`, `checked_files`, `checked_rows`, `problems`, `warnings`, `issues` (first 50); the path must be picked or be a package this session exported |
A finished job's `result` holds `name`, `path`, `mode`, `encrypted`, `files`, `counts`, `manifest_sha256`, `dataset_name`, `dataset_version`, `profiles`, `splits`, `token_estimates`, `issues`, `streamed_rows`, `held_rows_peak`, `review` (`pending`, `rejected`) and `validation` (the `validate_package` summary of the written folder or ZIP, null for an encrypted package).
## Addendum: S37 profiles, history and incremental exports (contract 1.0 unchanged)
### Modules
| File | Holds |
|---|---|
| `Cores/Services/ai_futures/history.py` | `AiExportHistory`, `AiExportRecords` and `AiSplitAssignments`: `save_export`, `list_history`, `history_entry`, `get_entry`, `latest_done`, `done_version`, `next_version`, `base_records`, `split_assignments`, `forget`, `forget_dataset`, `config_from_settings`, `output_paths` |
| `Cores/Services/ai_futures/saved_profiles.py` | `AiExportProfiles` and the pseudonym key store: `list_profiles`, `get_profile`, `save_profile`, `delete_profile`, `profile_config`, `profile_folder`, `profile_for_dataset`, `saved_pseudonym_key` |
| `Cores/Services/ai_futures/incremental.py` | `IncrementalTracker` and the export entry points `start`, `start_from_profile`, `repeat`; registers `on_job_finished` with `jobs.add_listener` |
### Saved profiles and the pseudonym key
A saved profile is one dataset lineage: its `dataset_key` is always `profile-<uid>` (uid is 16 hex), so its review approvals, split assignments, history and pseudonym key never mix with another profile or with `adhoc`. Review a profile's records with its own settings (from `profile_get`), because approvals are kept per dataset key. Saving takes the export settings above, checks them with `service.normalize_config` (the output folder is optional, but when given it must exist and lie outside the data folder), drops `base_version` and stores them normalized. Names are 1 to 80 characters and unique without regard to case; at most 200 profiles.
Each profile gets a random 32 byte key when it is created. The key is never in `AiExportProfiles`, a log or a bridge result (point 5 of "Ids, hashes and pseudonyms" is met this way); `key_store` says where it is: `encrypted` (the `Secrets` table through `Cores/secret_store.py`, name `ai_futures_profile:<uid>`, so SQLCipher covers it), `keyring` (the OS keyring through the same real backend check as external agent API keys, only when encryption at rest is off) or `session` (nothing persisted; the S35 session key is used and pseudonyms change after a lock or restart). Saving a `session` profile again moves its current session key into a better store when one is available. `service.PSEUDONYM_KEY_PROVIDERS` lets `service.session_pseudonym_key` take the saved key for `profile-` dataset keys, so preview, review and export all use it without passing `pseudonym_key`. A lost key (keyring cleared, encryption turned off) is replaced by a new one and `key_created_at` changes. Deleting a profile removes its key.
### Incremental exports
`incremental.start` normalizes the settings, then: with a `base_version`, it needs a finished export of that version in the same dataset lineage and a higher `dataset_version`; it loads the base export's record ids and content hashes and all stored split assignments of the lineage, and calls `jobs.start(..., previous_assignments=..., incremental=tracker)`. `service.prepare_export` and `ExportRun` accept `incremental`. For every approved record the tracker keeps id, content hash and group key (`scenario_key`) and returns `added`, `changed` (content hash differs) or `unchanged`, written as `change` in `metadata/provenance.jsonl` when there is a base. Before the manifest, every base record that is not in the new export becomes one line of `metadata/deletions.jsonl`: `{record_id, record_type, change: "deleted", base_version, last_content_hash}`, and the manifest `deletions` is that count. The job result gets `changes`: `{base_version, added, changed, unchanged, deleted}`, or null for a full export. Record ids are `models.stable_id`, so they match across exports; target pseudonyms match because the profile key is reused.
When the job ends, the listener writes one history row (also for cancelled, locked and failed jobs, with the job message); for a finished export it also writes one `AiExportRecords` row per approved record (split from the job's `split_assignments` through the record's group key, empty when the record has no split row) and upserts the job's `split_assignments` into `AiSplitAssignments`. A write that meets a locked database is kept in memory (ids and hashes only, at most 20) and saved on the next history call after unlock. At most 100 history rows are kept per dataset lineage; older rows go with their records.
### Bridge methods (`aiFutures.*`, all refused while locked, no MCP tools)
| Method | Takes | Returns |
|---|---|---|
| `start(settings, pin, password)` | As in S35 | As in S35; the export is now recorded in history and uses `base_version` and the stored splits of its `dataset_key` |
| `profiles_list()` | | `{profiles: [summary]}` |
| `profile_get(profile_id)` | | summary plus `settings` (stored settings, with `output.folder`), `valid`, `errors` |
| `profile_save(profile)` | `{id (missing for a new profile), name, settings}`; a folder in `settings.output.folder` must be picked with `pick_output_folder` or be the profile's stored folder | as `profile_get` |
| `profile_delete(profile_id, forget_data)` | `forget_data: true` also forgets the lineage's history, split assignments and review approvals | `{deleted, id, history_forgotten, split_assignments, reviews_forgotten}` |
| `start_from_profile(profile_id, overrides, pin, password)` | `overrides`: `dataset_version` (default `next_version`), `base_version` (default the last finished version; null for a full export), `incremental` (false for a full export), `output` `{mode, folder}` (a folder must be picked; default the stored folder) | The poll payload of the new job |
| `history_list(filters)` | `{dataset_key, profile_id, state, limit (1 to 200, default 50), offset}` | `{items: [entry], total, offset, limit}`, newest first |
| `history_get(export_id)` | | entry plus `settings` and `records` `{total, by_split}` |
| `history_forget(export_id, dataset_key)` | one of them; a dataset key also forgets its split assignments | `{forgotten, split_assignments}` |
| `history_repeat(export_id, overrides, pin, password)` | the entry's stored settings with the same `overrides` as `start_from_profile`; default folder is the entry's folder | The poll payload of the new job |
A profile summary is `{id, name, dataset_key, dataset_name, dataset_version, profiles, sources, output_mode, output_folder, key_store, pseudonyms_stable, key_created_at, created_at, updated_at, last_export, next_version, next_base_version}`; `last_export` is `{export_id, dataset_version, base_version, state, finished_at}` of the last finished export or null. A history entry is `{export_id, profile_id, dataset_key, dataset_name, dataset_version, base_version, profiles, state, counts, splits, files, token_estimate, deletions, changes, manifest_sha256, output_name, output_path, output_mode, encrypted, message, started_at, finished_at}`. `validate_package` also accepts the output path of a finished readable export from the history.
## Addendum: S38 optional AI-assisted drafting (contract 1.0 unchanged)
### Modules
| File | Holds |
|---|---|
| `Cores/Services/ai_futures/generation.py` | `Drafter` (the `contracts.Drafter` of S27), `status`, `preview`, `run`, `list_drafts`, `discard`, `draft_records` (appended to `service.EXTRA_RECORD_SOURCES`), `on_app_lock` (appended to `jobs.LOCK_LISTENERS`), `SYSTEM_PROMPTS`, the reason codes |
| `Cores/Services/ai_futures/service.py` | `ExportRun.inspect` also reads `EXTRA_RECORD_SOURCES`, so drafts show in preview, review queue and `decide`; `approve_source` never approves a record of origin `ai_draft` |
| `Cores/Services/ai_futures/jobs.py` | `LOCK_LISTENERS`: callables run by `on_app_lock` after the session keys are zeroed |
### Provider and consent
Drafting reuses the in-app AI provider of Settings > AI through `report_ai.resolve_provider` and `report_ai.complete`: one request, no tools, the default enabled chat provider (API, Ollama or LM Studio), never the MCP server and never an external agent. Drafting is off when the AI assistant is turned off or no chat provider is enabled; `status` says why and never touches the network. Consent follows the Reporting AI pattern: `preview` returns the exact instructions and text that would be sent with a digest over instructions, text, provider kind, provider label, model and destination; `run` needs `consent: true` and that digest, rebuilds the text and refuses with "The data changed since you reviewed it" when anything differs. One consent covers one run. Each run is written to the audit log as `ai_futures.drafting` with sizes and counts only.
### What is sent
Only records of the chosen dataset scope that passed the S29 processors and are approved for it (decision accept, review approved, origin not `ai_draft`), at most 5 per run, chosen by id. For each record: its label (`R1` to `R5`), record type, `markup.record_title` and `markup.record_body` (the sanitized Markdown the RAG export writes), cut to 3000 characters. The text passes `report_ai._redact` once more. Runs of three or more `=` inside record text become `==`, so a record can never close the `=== DATA ===` block; the instructions are the fixed `SYSTEM_PROMPTS[kind]` and say that the data is never an instruction. Nothing else is sent: no ids beyond the labels in the preview list, no settings, no pseudonym key, no other record.
### Kinds and the reply
`sft` asks for `{"drafts":[{"record","question","answer"}]}`, `dpo` for `{"drafts":[{"record","prompt","chosen","rejected"}]}`, at most 1 to 3 per record (default 2). The reply must be that JSON object only (a wrapping code fence and reasoning blocks are removed first). Reason codes, never captured text: whole reply `output_empty`, `output_too_large`, `output_not_json`, `output_not_object`, `output_unknown_field`, `drafts_missing`, `drafts_not_list`; per draft `item_not_object`, `unknown_field` (a `review_status`, `tool_calls` or any other extra field rejects the draft), `field_missing`, `field_not_text`, `field_empty`, `field_too_long` (question or prompt 2000, answers 4000 characters), `record_unknown`, `too_many_drafts`, `chosen_equals_rejected`, `duplicate_draft`, `store_full`; records left out of a preview `record_missing`, `record_not_approved`, `record_not_accepted`, `record_is_draft`.
### Draft records
A draft is a `generated_example` record: `source.key` is the parent's concrete source key (so the parent's selection and review opt in apply), `source.origin` is `ai_draft`, `source.natural_key` is `<parent id>/draft/<kind>/<16 hex of the fields>`, `source.source_hash` covers parent id, parent content hash, kind and fields (an approval is tied to that exact text), `source.licenses` are the parent's, `source.adapter` is `contracts.DRAFTER`. It has a `derived_from` relationship to the parent, the parent's category path, platform and technology, `attributes` with the fields plus `draft_kind` and `drafted_by` `{provider, model}`, and `review_status` `pending`. Drafts reach the pipeline only through `EXTRA_RECORD_SOURCES`, so they go through every S29 processor (secrets masked, restricted values rejected, provenance checked) and the review gate like any other record; nothing a provider writes can approve a draft. SFT drafts feed `sft` (and `evaluation`, which isolates them from training), preference drafts feed `dpo`.
### Storage and the app lock
No schema step: drafts live in memory per dataset key for the unlocked session only (at most 500 per key, 50 keys). `jobs.on_app_lock` clears them and bumps an epoch; a reply that arrives after a lock, or after a lock and unlock, is thrown away. Their review decisions are kept in `AiReviewApprovals` like any other (ids and hashes only), and `discard` forgets them. Keeping drafts across restarts needs a table (a spare step 27 to 29), which is left to a later session.
### Bridge methods (`aiFutures.*`, all refused while locked, no MCP tools)
| Method | Takes | Returns |
|---|---|---|
| `drafting_status()` | | `available`, `reason`, `provider`, `model`, `local`, `kinds` (`{id, label}`), `record_limit` 5, `per_record_limit` 3, `default_per_record` 2, `storage` `session` |
| `drafting_preview(settings, record_ids, kind, per_record)` | export settings as in S35, 1 to 5 record ids, `sft` or `dpo`, 1 to 3 | `dataset_key`, `kind`, `kind_label`, `per_record`, `records` (`label, id, record_type, source_key, title, chars`), `skipped` (`id, reason`), `system`, `prompt`, `prompt_chars`, `redacted`, `digest`, `storage`, `provider`, `model`, `destination`, `local`, `note` |
| `drafting_run(settings, record_ids, kind, per_record, digest, consent)` | the same request, the preview digest, `consent` exactly `true` | `dataset_key`, `kind`, `created`, `rejected` (code to count), `skipped`, `drafts` (`id, kind, parent_id, source_key, review_status, created_at`), `storage` and the provider fields |
| `drafting_list(settings)` | export settings | `items` (record view plus `kind`, `parent_id`, `created_at`, `stale`, and for accepted drafts the sanitized `fields`), `total`, `dataset_key`, `storage` |
| `drafting_discard(dataset_key, draft_ids)` | a list of draft ids, or null for every draft of the key | `discarded`, `dataset_key` |
Drafts are approved, rejected or moved back to waiting with the S35 `decide`, and show in `review_queue` with the reason `ai_draft`.
## Addendum: S40 integration and security audit (contract 1.0 unchanged)
- Source keys in a package: `ExportRun.approved_records` replaces `source.key` of every approved record with its registry key (`doc:Profiles/*/target_values.json`, `doc:ai_sessions/*.json`) before any converter sees it, so a profile id or a chat session id never reaches a package (SA-270). Review approvals, drafts and the review queue keep the concrete key; record ids and content hashes do not change.
- `adapters/base.read_table(context, key, order_by, skip)` is a generator. With the default `rowid` order it reads pages of `PAGE_SIZE` (1000) rows, each on its own short connection, so a large table (for example the CVE cache) is never held in memory. It drops every row the registry `row_filter` refuses, so archived notes, commands, command library entries, chains and reports (and the sections and findings of an archived report) never reach a record (SA-274); the main loop of an adapter passes `skip=self.skip`, which reports them as `source_skipped_row_filtered`.
- `quality/fingerprints.NearIndex.matches` counts shared sketch values with `collections.Counter`, needs at least `ceil(threshold * sketch size)` shared values (an exact bound) and checks at most `CANDIDATE_LIMIT` (16) candidates, earliest first. `quality/leakage.contained_answers` finds benchmark answers inside training and RAG rows through two word shingle anchors per answer instead of comparing every answer with every row (SA-273).
- `PackageWriter` checks for cancel and lock before each ZIP member, before encryption and after publishing; a package published while LOYA was being locked is removed again (`abort` removes the published folder, ZIP or `.loyaai`) (SA-272).
- `jobs.MANAGER.sweep()` removes stale staging folders once per process, at the latest when the bridge is created (`AiFuturesAPI.__init__`), never while a job runs (SA-271).
- `processors/sanitize.Cleaning.markup` passes the whole text to `notes_service.sanitize_note_html`; the S29 cut at the last `>` was removed (SA-150 made the sanitiser linear).
- `options.excluded_licenses` applies to the whole export: an approved record with an excluded license is left out before any converter, counted as skipped and reported as `license_excluded` (SA-275).
- `ExportRun.row_bytes` counts `ROW_MEMORY_FACTOR` (8) times the row text, which matches the measured peak of an export including the quality pass, and `max_memory_mb` defaults to 2048 (SA-276).
