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
`common_db.DB_SCHEMA_VERSION` is 21. AI Futures owns these steps; each table is already registered as excluded, and the registry test checks that a shipped step created its table.
| Step | Table | Session | Suggested columns |
|---|---|---|---|
| 22 | `AiReviewApprovals` | S29 | `id, dataset_key, record_id, source_key, source_hash, content_hash, decision, decided_at`, unique `(dataset_key, record_id)` |
| 23 | `AiExportHistory` | S37 | `id, export_id, dataset_key, dataset_version, base_version, profiles, state, counts, manifest_sha256, output_name, started_at, finished_at` |
| 24 | `AiExportProfiles` | S37 | `id, uid, name, config, pseudonym_key, created_at, updated_at` |
| 25 | `AiSplitAssignments` | S37 | `dataset_key, group_key, split, assigned_at`, primary key `(dataset_key, group_key)` |
| 26 | `AiExportRecords` | S37 | `export_id, record_id, content_hash, split`, primary key `(export_id, record_id)` |
| 27 to 29 | spare | N8 | Ask centrally before use |
They live in the main database, so encryption at rest covers them. S29 and S37 add them as new numbered steps in `apply_migrations` and `ensure_schema`, never by editing an old step.
## Rules for every AI Futures session
1. Read only through `registry.require_readable` and `project`; a key the registry does not know is denied.
2. Never read `TargetLoot` values, target names or element values into a record, preview, log or temporary file; S29 may compare text against them in memory to remove them.
3. Never execute a command, chain, script or dataset content, and never call the network outside the existing CVE choke point.
4. Do not alter source records during export.
5. Optional dependencies (pyarrow, PyYAML) are imported only inside the writer or converter that needs them, and their absence never blocks a plain export.
6. Errors for the user are `ValueError("readable text")`; reasons and issue codes never carry captured values.
7. New tests import from `_isolate` and live in `tests/test_ai_futures_<area>.py`.
