# Working on AI Futures
How the AI Futures dataset export is put together and how to extend it without breaking its guarantees. Read [AI-FUTURES-CONTRACTS.md](AI-FUTURES-CONTRACTS.md) for the frozen interfaces and [AI-FUTURES-SOURCES.md](AI-FUTURES-SOURCES.md) for the source decisions first. The general house rules in [DEVELOPMENT.md](DEVELOPMENT.md) apply as everywhere.
## Where things live
| Path | What it holds |
|---|---|
| `Cores/Services/ai_futures/registry.py` | The deny by default source registry, field allow lists, row filters, licenses and the reserved schema steps |
| `models.py`, `contracts.py`, `profiles.py`, `layout.py`, `schema_lite.py`, `schemas/record.schema.json` | The frozen contract: record model, ids and hashes, interfaces, profiles, package layout, the dependency free schema validator |
| `adapters/` | One `SourceAdapter` per registry adapter path, read only |
| `processors/` | Classify, secrets, sanitize, pseudonymize, provenance (`pipeline.ProcessorChain` runs them with `review.ReviewGate`) |
| `review.py` | `ApprovalStore` (table `AiReviewApprovals`) and `ReviewGate` |
| `converters/` | One converter per profile, plus `markup.py`, `technical.py`, `training.py` and `frameworks.py` |
| `quality/` | Schema check, exact and near duplicates, conflicts, leakage and benchmark isolation, the grouped splitter |
| `writers/` | Streaming writers per format and `PackageWriter` (staging, manifest, checksums, folder, ZIP, `.loyaai`) |
| `service.py`, `jobs.py` | Settings normalization, catalog, preview, review, `ExportRun`, the job manager and the lock hook |
| `history.py`, `saved_profiles.py`, `incremental.py` | Saved profiles and their keys, export history, split assignments, incremental changes and deletions |
| `generation.py` | Optional AI drafting with consent |
| `Cores/Bridge/ai_futures_api.py` | `AiFuturesAPI`, the `aiFutures` bridge namespace |
| `UI/pages/ai-futures*.html`, `UI/js/components/ai-futures*.js`, `UI/css/ai-futures.css` | The Settings > Import & Export > AI Futures sub tab, the profiles and history panel and the drafting panel |
| `tools/ai_futures/` | The standalone validator, statistics and converter scripts, copied into packages |
| `Docs/examples/ai-futures-example/` | The committed example package, rebuilt by `tests/_ai_futures_example.py` |
## The pipeline in one run
`ExportRun.execute` in `service.py`: load the adapters of the selected keys (CVE adapters last), read records, `map_attributes`, run the processor chain, keep only accepted and approved records, drop excluded licenses, replace the concrete source key with the registry key (SA-270), write provenance and relationships, fan each record out to every selected converter, stream vulnerability rows in batches of 500, hold the other rows, then `isolate_benchmark`, the grouped splitter, the schema, duplicate, conflict and leakage checks, write the held rows, the issues, the taxonomy and the deletions, and finalize the manifest. `context.check_cancelled()` runs between batches and raises on cancel or lock; any exception aborts the writer and `wipe()` zeroes the key copy and drops held rows.
## Contract freeze and addenda
The contract files above are frozen at contract version 1.0 (`contracts.CONTRACT_VERSION`). Later sessions build their own modules against them and never edit them. When a change is needed:
1. Write down the gap and the proposed change in the session handoff, not in the frozen file.
2. The change is made centrally: either as an addendum in [AI-FUTURES-CONTRACTS.md](AI-FUTURES-CONTRACTS.md) that adds wiring without changing a frozen meaning (S35, S37, S38 and S40 did this, contract still 1.0), or as a contract version bump that updates the frozen files, the record schema, the package `schema_versions` and the validator together.
3. Components are found by dotted path through `profiles.load_component("module:Class")`, so a new module never needs an edit to a shared list.
4. Schema steps 22 to 26 are used by AI Futures; 27 to 29 are spare and are allocated centrally. A reserved step must be guarded by `SchemaMigrations`, because the schema version is already past it.
## The registry decision rule
Every place LOYA keeps data has exactly one decision, and anything unknown is excluded.
| Decision | Use it when | Effect |
|---|---|---|
| `eligible` | The content is the user's own knowledge or public reference data, holds no target, loot, client or machine data by design, and its secrets can be masked by the processors | Offered by default; a whole source can be approved in one step |
| `review` | The content is useful but can carry engagement details (reports, evidence, revisions, chats, chain graphs, attachments, target services) | Read only with `include_review`; every record approved on its own |
| `excluded` | Credentials, loot, targets, settings, keys, logs, audit, sessions, job output, backups, raw databases, or anything you are not sure about | Never read; `require_readable` raises |
When in doubt, exclude. A readable source lists every column or JSON field in exactly one of `allowed_fields`, `pseudonymized_fields` (only feeds a pseudonym) and `denied_fields` (looked at and refused); the registry test fails otherwise. Values that identify a target, a profile or a client are never allowed fields.
## Recipes
### Add a source
1. Add a `Source` to `registry.SOURCES`: key, classification, a reason a user can read, record types, adapter path, parent for a child source, origin, licenses (ids from `registry.LICENSES`), field lists and a `row_filter` (for example `NOT_ARCHIVED` when the table has archive columns).
2. Add the same row to [AI-FUTURES-SOURCES.md](AI-FUTURES-SOURCES.md) and update its counts line; `tests/test_ai_futures_registry.py` compares the two.
3. Give the source a label in `AIF_SOURCE_LABELS` in `UI/js/components/ai-futures.js`.
4. An excluded source needs nothing else. A readable one needs an adapter.
### Add an adapter
1. Subclass `adapters/base.BaseAdapter` with `source_keys` and `record_types`, at the class name and module of `Source.adapter`.
2. Read only through `base.read_table(context, key, order_by, skip=self.skip)` (paged, honours the row filter) or `doc_store`, pass every row through `self.project(key, row)`, and emit records with `self.emit(...)` so ids, source hashes and `review_status="pending"` are set the same way everywhere.
3. Pattern keys (`doc:Profiles/*/...`) override `concrete_keys(context)`. Targets are only ever `context.target_entity(profile_id, target_id)`.
4. Never write, execute, log values or call the network. Count skipped rows with `self.skip("reason")`.
5. Add fixtures to `tests/test_ai_futures_adapters.py` (plain and SQLCipher) and check that `Data/` hashes are unchanged after a run.
### Add a processor
1. Implement `contracts.Processor` (`name`, `process(record, context)` returning `ProcessResult`) in `processors/`. Reasons are snake case codes; never put captured text in a reason, an issue or a log.
2. Add it to `contracts.PROCESSORS` in the right order. That list is part of the contract, so this is a central change (see the freeze above).
3. Test with synthetic secrets in structured fields, nested text and attachments, and check that previews and every package file stay clean.
### Add a converter or a profile
1. A converter subclasses `contracts.Converter` (or `training.TrainingConverter`) with `profile_id`, `accepts`, `convert` yielding `OutputRow`s and `finish` for aggregate files. Give every row the record id and `evaluation.scenario_key(record)` as group key so splits stay grouped. Skip, never invent: a row without a defensible answer is not written, and the skip reason shows up through `issues()` or `skipped`.
2. A new profile is a contract change: add it to `profiles.PROFILES` (folder, formats, record types, converter path, primary files), to `layout` if it needs a new folder, and to the copied constants in `tools/ai_futures/validate_dataset.py` (`PROFILE_FOLDERS`, `PACKAGE_FOLDERS`); `tests/test_ai_futures_utilities.py` checks that the copies match.
3. If its rows have a JSON schema, add it to `service.SCHEMA_FILES`. Options go into `service.PROFILE_OPTIONS`; a profile that can be very large can stream like `vulnerability` (`service.STREAMED_PROFILES` and a `stream` method).
4. Add the profile to the purposes and labels in `UI/js/components/ai-futures.js`, the profile table of [AI-FUTURES.md](AI-FUTURES.md) and its files to [AI-DATASET-SCHEMAS.md](AI-DATASET-SCHEMAS.md), then rebuild the example package.
5. Optional formats (Parquet, YAML) import their library only inside the writer or converter that needs it, and their absence never blocks an export.
### Add a bridge method
Add a thin method to `AiFuturesAPI` that calls a service function. It is refused while LOYA is locked; do not add it to `_LOCK_OPEN`. Paths from the page must be ones the user picked in this session (`_picked`). Add it to the right `*_BRIDGE_METHODS` list in the UI script that calls it and to the table below; `tests/test_ai_futures_docs.py` checks both directions. No MCP tool may expose AI Futures.
## Bridge methods
| Method | Used by | What it does |
|---|---|---|
| `aiFutures.catalog` | settings page | Sources, excluded sources, profiles, output modes, licenses, defaults and limit bounds |
| `aiFutures.validate` | settings page, profiles panel | Normalizes and checks settings, says whether the LOYA password or an export password is needed |
| `aiFutures.preview` | settings page | A sanitized sample of each selected source |
| `aiFutures.review_queue` | settings page, drafting panel | A page of records waiting, approved or all |
| `aiFutures.decide` | settings page, drafting panel | Approve, reject or move records back to waiting |
| `aiFutures.approve_source` | settings page | Approve every record of one eligible source |
| `aiFutures.review_counts` | settings page | Decision counts of a review scope |
| `aiFutures.forget_reviews` | settings page | Forget every decision and the session key of a review scope |
| `aiFutures.pick_output_folder` | settings page, profiles panel | Folder dialog; remembers the folder for `start` |
| `aiFutures.start` | settings page | Start an export job (recorded in the history) |
| `aiFutures.poll` | settings page | Job state, stage, progress and result |
| `aiFutures.cancel` | settings page | Cancel the running job |
| `aiFutures.pick_package` | settings page | Folder or ZIP dialog for validation |
| `aiFutures.validate_package` | settings page, profiles panel | Run the validator on a picked or exported package |
| `aiFutures.profiles_list` | profiles panel | Saved profiles |
| `aiFutures.profile_get` | profiles panel | One profile with its settings |
| `aiFutures.profile_save` | profiles panel | Create or update a profile |
| `aiFutures.profile_delete` | profiles panel | Delete a profile, optionally with its history and reviews |
| `aiFutures.start_from_profile` | profiles panel | Incremental or full export from a profile |
| `aiFutures.history_list` | profiles panel | Export history, newest first |
| `aiFutures.history_get` | profiles panel | One history entry with record counts per split |
| `aiFutures.history_forget` | profiles panel | Forget one export or a whole dataset lineage |
| `aiFutures.history_repeat` | profiles panel | Repeat a finished export |
| `aiFutures.drafting_status` | drafting panel | Whether drafting is available and with which provider |
| `aiFutures.drafting_preview` | drafting panel | The exact text that would be sent and its digest |
| `aiFutures.drafting_run` | drafting panel | Send it, with consent and the digest |
| `aiFutures.drafting_list` | drafting panel | Drafts of a review scope |
| `aiFutures.drafting_discard` | drafting panel | Discard drafts |
Payloads and results are listed in the addenda of [AI-FUTURES-CONTRACTS.md](AI-FUTURES-CONTRACTS.md).
## Tests to run
```bash
python -m unittest discover -s tests -p "test_ai_futures_*.py"
node tests/js/run_all.js ai_futures.js ai_futures_profiles.js ai_futures_drafting.js
```
| File | Covers |
|---|---|
| `test_ai_futures_registry.py`, `test_ai_futures_models.py` | Registry coverage, deny by default, the inventory page, record model, ids and hashes |
| `test_ai_futures_adapters.py`, `test_ai_futures_processors.py`, `test_ai_futures_review.py` | Reading, secrets, sanitizing, pseudonyms, provenance and approvals |
| `test_ai_futures_rag.py`, `test_ai_futures_training.py`, `test_ai_futures_technical.py`, `test_ai_futures_quality.py` | Converters, splits and quality checks |
| `test_ai_futures_package.py`, `test_ai_futures_export.py`, `test_ai_futures_service.py` | Writers, packages, the export service, jobs, limits and the lock |
| `test_ai_futures_history.py`, `test_ai_futures_generation.py`, `test_ai_futures_ui.py` | Profiles, history, incremental exports, drafting (mock provider, no network) and UI payloads |
| `test_ai_futures_utilities.py` | The standalone scripts and their copied constants |
| `test_ai_futures_integration.py` | End to end on plain and SQLCipher installs with a leak scan, and the S40 findings |
| `test_ai_futures_docs.py` | The example package, and that these docs match the code |
Then run the full suites as usual. Tests never call a real AI provider or the network: drafting tests patch `ai_chat_service._open` to fail.
## The example package
`tests/_ai_futures_example.py` seeds an isolated SQLite data folder with fake example data, approves it, makes two drafts through a mock provider and exports a `complete` folder package. After a change to the package format or a converter, rebuild the committed copy and run the docs test:
```bash
python tests/_ai_futures_example.py
python -m unittest discover -s tests -p "test_ai_futures_docs.py"
```
`Docs/examples/ai-futures-example/.gitattributes` turns off line ending conversion for the package, so its checksums hold on every checkout. Fake values must say example, fake or test, as everywhere in the repository.
