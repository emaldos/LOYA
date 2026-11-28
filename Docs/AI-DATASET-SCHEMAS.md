# AI Futures dataset schemas
The layout of an AI Futures dataset package and the shape of every file and row in it, profile by profile. Package format `loya-ai-dataset` version 1, record schema 1.0, contract 1.0. The field lists below come from the code: the JSON schemas in `Cores/Services/ai_futures/schemas/record.schema.json` and the converter modules, and the rows of the [example package](#example-package). `tests/test_ai_futures_docs.py` fails when a schema property, a row field of the example or a file of the example is missing from this page. How to use the export is in [AI-FUTURES.md](AI-FUTURES.md), what is protected in [AI-DATASET-SECURITY.md](AI-DATASET-SECURITY.md).
## Package layout
```text
example-lab-v1.0.0/              <slug of the dataset name>-v<dataset version>, or the same name with .zip or .loyaai
  README.md                      what is inside, counts, splits, notes on use
  manifest.json                  format, versions, profiles, sources, counts, splits, every file with size, rows and SHA-256
  checksums.sha256               sha256sum format, every file except itself
  schemas/                       record.schema.json and the JSON schemas of the RAG and training rows
  metadata/                      taxonomy.json, sources.json, provenance.jsonl, relationships.jsonl, licenses.json, deletions.jsonl
  knowledge/                     rag
  training/sft/ cpt/ dpo/        sft, cpt, dpo
  tools/                         tool
  evidence/                      evidence
  methodology/                   methodology
  vulnerabilities/               vulnerability
  reporting/                     reporting
  evaluation/                    evaluation
  validation/                    validation_report.json, issues.jsonl, statistics.json, quarantine.jsonl
  utilities/                     optional copies of the three standalone scripts
```
Only the folders of the selected profiles are written, and a file that would be empty is left out (no `metadata/deletions.jsonl` without an incremental base, no `validation/quarantine.jsonl` when nothing was quarantined). A ZIP holds the same tree under one top folder. An encrypted `.loyaai` is the ZIP sealed in the LOYA backup container; decrypt it before reading.
## Conventions
- **Encoding.** UTF-8, LF line endings. A `.jsonl` file holds one JSON object per line. JSON files are indented with 2 spaces and keep key order.
- **Paths.** Relative, `/` separated, every segment starts with a letter or digit, the first folder is one of the package folders.
- **Record ids** are `<record_type>:<24 hex>` and stay the same for the same source row on every export. Ids of rows derived from a record (chunks, examples, pairs) have the same shape, made from the parent id and a part name. A row names the record it came from in `source_record_id`, `source_record_ids`, `parent_id` or `provenance.record_id`.
- **Hashes** are `sha256:<64 hex>`. `content_hash` covers the content fields of the record, `source_hash` the source row as read, so a changed source gives a new `source_hash` and a stale approval.
- **Targets** appear only as `target:t-<16 hex>` pseudonyms. Host names, addresses and e-mail addresses found in text appear as pseudonyms such as `ipv4-<12 hex>` or `host-<12 hex>`. The key and the reverse mapping are never in a package.
- **Token estimates** are objects `{tokens, label, method}` with `label` `estimated` and `method` `ascii_chars_div_4_plus_other_chars_v1` (about 4 characters per token), or plain numbers in summaries that the README calls estimates.
- **Provenance object.** The technical profiles end every row with `provenance`: `record_id`, `record_type`, `source_key` (the registry key, never a profile or chat session id), `origin` (`user`, `builtin`, `public`, `machine` or `ai_draft`), `licenses`, `source_hash` and `content_hash`.
- **Splits.** Files named `train`, `validation` and `test` (or inside such a folder) are that split; everything under `evaluation/` is the evaluation split. Rows of one record or scenario share a split across every profile.
## Root files
### `README.md`
Markdown written for people: dataset name, format and versions, the creation time and the LOYA version, a table of rows and estimated tokens per profile, the counts, the splits, how to check the files, and fixed notes on use (token counts are estimates, schema validity is not technical correctness, evaluation items are for testing only, a CVE is not proof of applicability, targets are pseudonyms, and whether the copy is encrypted).
### `manifest.json`
| Field | Meaning |
|---|---|
| `format`, `format_version` | `loya-ai-dataset`, `1` |
| `dataset_name`, `dataset_version`, `base_version` | Your name and version; `base_version` is the base of an incremental export, else null |
| `created_at`, `app_version` | UTC time of the export and the LOYA version that wrote it |
| `profiles` | The profile ids written (`complete` is expanded) |
| `sources` | One object per selected source: `key`, `classification`, `origin`, `licenses`, `records`, `approved`, `quarantined`, `rejected`, `pending` |
| `counts` | `source`, `approved`, `exported`, `skipped`, `quarantined`, `duplicate`; `source = approved + skipped + quarantined` |
| `splits` | `ratios`, `by_profile` and `total` rows per split |
| `split_seed` | The seed of the grouped splitter (42 by default) |
| `files` | Every file except `manifest.json` and `checksums.sha256`: `path`, `format`, `sha256` (hex), `size_bytes`, `rows`, `profile` (empty for shared files) and, for files covered by a profile schema, `schema` |
| `token_estimates` | `label`, `method`, `total`, `by_profile` |
| `schema_versions` | `record` 1.0, `contract` 1.0, `package` 1 |
| `licenses` | License ids of the exported records |
| `encrypted` | Whether this package was sealed as `.loyaai` |
| `deletions` | Number of lines in `metadata/deletions.jsonl` |
```json
{"path": "training/sft/train.jsonl", "format": "jsonl", "sha256": "fe8ac631...", "size_bytes": 4529, "rows": 5, "profile": "sft", "schema": "schemas/sft.example.schema.json"}
```
### `checksums.sha256`
One line per file, `<64 hex>  <path>`, like `sha256sum`: every file of the package except itself, `README.md` and `manifest.json` included. Check it with `sha256sum -c checksums.sha256` inside the package folder, or with `validate_dataset.py`.
## Schemas
### `schemas/record.schema.json`
JSON Schema (draft 2020-12 subset) of the normalized record every adapter produces. It is shipped for reference and as the contract between the stages; the profile files below are views of approved records, not records. The validator applies it to any row that has `record_type`, `schema_version` and `review_status`.
| Field | Type | Meaning |
|---|---|---|
| `schema_version` | `"1.0"` | Record schema version |
| `id` | `<record_type>:<24 hex>` | Stable record id |
| `record_type` | enum | note, note_revision, note_template, command, command_revision, quick_space_item, finding, finding_template, report, report_section, report_template, report_revision, evidence, evidence_asset, attachment_derivative, cve, attack_technique, target_element, target_observation, chain, ai_chat, generated_example |
| `entity_id` | string | The public thing described: `cve:CVE-2024-1234`, `attack:T1110.003`, `cwe:CWE-89`, `owasp:A03:2021` |
| `title`, `content` | string | Title (at most 1000 characters) and body |
| `content_format` | enum | `text`, `markdown`, `html`, `json` |
| `category_path`, `tags`, `platform`, `technology` | string lists | Group path, tags, lower case platform ids, technologies |
| `source` | object | `key` (concrete registry key), `origin`, `natural_key`, `source_hash`, `licenses`, optional `adapter`, `version`, `url` |
| `references` | list | `{kind, value, url, title}` with kind url, cve, cwe, attack, owasp, capec or document |
| `relationships` | list | `{type, target, attributes}`, see `metadata/relationships.jsonl` |
| `observations` | list | `{kind, text, state, observed_at, attributes}`; `state` is an evidence state |
| `interpretation` | string or null | What the analyst concluded, kept apart from the observations |
| `severity` | enum or null | critical, high, medium, low, info |
| `confidence` | enum or null | high, medium, low (separate from severity) |
| `assessment` | enum or null | observed, suspected, confirmed, false_positive, informational, inconclusive, not_tested |
| `scores` | object | `cvss` (list of `{version, vector, score, severity}` for 2.0, 3.0, 3.1 and 4.0), `epss` (`{score, basis, cve_ids}`, basis `cve` or `max_of_cves`), `kev` |
| `attributes` | object | Type specific extras |
| `review_status` | enum | pending, approved, rejected, quarantined |
| `created_at`, `updated_at` | ISO 8601 or null | Source timestamps |
| `content_hash` | `sha256:<64 hex>` | Hash of the content fields |
### `schemas/rag.document.schema.json`, `schemas/rag.chunk.schema.json`, `schemas/sft.example.schema.json`, `schemas/cpt.text.schema.json`, `schemas/dpo.pair.schema.json`
The JSON schemas of the RAG and training rows, written only for the selected profiles and named in the `schema` field of each file they cover (`rag.document` for `knowledge/documents.jsonl`, `rag.chunk` for `knowledge/chunks.jsonl`, `sft.example`, `cpt.text` and `dpo.pair` for the split files of their profile). Their fields are listed with the files below. Framework layouts in subfolders are not covered by a schema.
## Metadata
### `metadata/taxonomy.json`
Counts of the exported records: `record_types` (every type), `categories` (the first three levels of the category path), `tags`, `platform` and `technology` (at most 5000 entries each, most common first).
### `metadata/sources.json`
`sources`, the same per source objects as the manifest `sources`.
### `metadata/provenance.jsonl`
One line per approved record: `record_id`, `record_type`, `source_key`, `origin`, `licenses`, `source_hash`, `content_hash`, `review_status`, `created_at`, `updated_at` and, in an incremental export, `change` (`added`, `changed` or `unchanged`).
```json
{"record_id":"note:9a58c5a255649de5c77fe712","record_type":"note","source_key":"db:Notes","origin":"user","licenses":["user-content"],"source_hash":"sha256:5354c9e2...","content_hash":"sha256:4d696a0f...","review_status":"approved","created_at":"2026-01-02T10:00:00Z","updated_at":"2026-01-03T09:00:00Z"}
```
### `metadata/relationships.jsonl`
One line per edge of an approved record: `source` (record id), `type`, `target` and optional `attributes`.
| Type | From | To |
|---|---|---|
| `links_to` | note | note (`[[ ]]` links and note link anchors) |
| `indexes` | index note | each note its rule covers (`attributes.rule`) |
| `part_of` | report section, finding, command, chain step | report, note, chain (`attributes.position`) |
| `revision_of` | revisions | the current record |
| `derived_from` | finding, report, generated example | template or parent record |
| `uses_command` | chain, note | command |
| `tied_to_target`, `affects_target`, `observed_on` | note, finding, target observation | `target:t-...` pseudonym |
| `evidence_for` | evidence, evidence file | finding |
| `references_cve`, `maps_to_attack`, `has_cwe`, `has_owasp` | finding, note, finding template | `cve:...`, `attack:...`, `cwe:...`, `owasp:...` |
### `metadata/licenses.json`
`licenses`, a list of `{id, name, url, notice}` for every license of an exported record: `user-content`, `loya-community`, `mitre-attack`, `cve-terms`, `nvd-terms`, `cisa-kev`, `first-epss`.
### `metadata/deletions.jsonl`
Incremental exports only. One line per record of the base version that is not in this export: `record_id`, `record_type`, `change` (`deleted`), `base_version`, `last_content_hash`.
## RAG knowledge (`rag`)
### `knowledge/documents.jsonl`
One whole document per record, in Markdown (schema `rag.document`).
| Field | Meaning |
|---|---|
| `schema_version`, `id`, `record_type`, `entity_id` | As in the record |
| `title`, `content`, `content_format` | Sanitized title and Markdown body (`content_format` is always `markdown`) |
| `path` | The Markdown copy under `knowledge/documents/`, when Markdown files are on |
| `category_path`, `tags`, `platform`, `technology` | From the record |
| `headings` | `{level, text}` of every heading |
| `links` | Record ids of linked notes |
| `references`, `relationships` | From the record |
| `source` | `key`, `origin`, `natural_key`, `licenses`, `source_hash`, optional `version` and `url` |
| `content_hash`, `created_at`, `updated_at` | From the record |
| `token_estimate` | Estimated tokens of `content` |
| `chunk_count` | Chunks written for it in `knowledge/chunks.jsonl` |
| `removed` | Counts of what cleanup removed: `credential_markup`, `executable_markup`, `command_cards`, `images` |
### `knowledge/chunks.jsonl`
Heading aware chunks of each document (schema `rag.chunk`): 800 estimated tokens with 100 overlap by default, code blocks and tables kept whole when they fit.
| Field | Meaning |
|---|---|
| `schema_version`, `id`, `record_type`, `title` | Chunk id and the document's type and title |
| `parent_id`, `parent_content_hash` | The document it belongs to |
| `chunk_index`, `chunk_count` | Position, starting at 0 |
| `text` | The chunk in Markdown |
| `heading_path` | Headings above the chunk, the document title first |
| `contains` | Any of `heading`, `text`, `code`, `table` |
| `offsets` | `start`, `end`, `unit` (`unicode_code_points`), `verbatim`, `overlap_chars` into the document content |
| `part` | When a code block or table had to be cut: `index`, `count`, `of` |
| `category_path`, `tags`, `links`, `source` | As in the document |
| `token_estimate` | Estimated tokens of `text` |
| `chunking` | `mode` (`heading`, `token` or `none`), `max_tokens`, `overlap_tokens`, `strategy` |
```json
{"schema_version":"1.0","id":"note:e1d12e2e14005ae3a2322c67","parent_id":"note:9a58c5a255649de5c77fe712","record_type":"note","title":"Example SMB signing check","chunk_index":1,"chunk_count":3,"text":"## How to check it\n\n```\nnmap --script smb2-security-mode -p445 {IPv4}\n```\n\nLab note: password=[REDACTED] was seen on the example share.\n\nNext read [[Example SPN scan]].","heading_path":["Example SMB signing check","How to check it"],"contains":["code","heading","text"]}
```
### `knowledge/documents/*.md`
One Markdown file per document, named after the record id with `:` replaced by `-` (`note-9a58c5a255649de5c77fe712.md`, `finding_template-<24 hex>.md`), with YAML style front matter (`id`, `record_type`, `title`, `path`, `category_path`, `tags`, `content_hash`, `source_key`, `token_estimate` marked `# estimated`) followed by the document content. Off with "Also write each document as a Markdown file".
### `knowledge/index.json`
`format` `loya-rag-index` with `format_version` 1, the `chunking` settings with the offset unit, `token_estimate` totals for documents and chunks, `counts` (documents, chunks, skipped), `files` (paths of the documents, chunks and Markdown folder), `documents` with one entry per document (`id`, `record_type`, `title`, `path`, `source_key`, `content_hash`, `chunk_count`, `tokens`) and `skipped`, the skipped records with their reason. When an evaluation benchmark in the same export removes documents or chunks, the index is rebuilt from what remains, so its entries, counts and token totals match the files.
## Training profiles (`sft`, `cpt`, `dpo`)
### Training metadata object
Every SFT, CPT and DPO row carries `metadata`: `task` (for example `command_from_purpose`, `purpose_from_command`, `finding_remediation`, `finding_impact`, `interpret_evidence`, `note_question:<n>`, `conversation`, `reviewed_example`, `corpus_text`, `preference_pair`), `source_record_id`, `record_type`, `source_key`, `origin`, `licenses`, `content_hash`, `answer_source` (the field the answer was taken from, such as `attributes.command` or `attributes.remediation`), `title`, `tags` and `token_estimate`.
### `training/sft/train.jsonl`, `training/sft/validation.jsonl`, `training/sft/test.jsonl`
Chat conversations (schema `sft.example`): `id`, `messages` and `metadata`. `messages` is a list of `{role, content}` with roles `system` (optional, first), `user` and `assistant`, alternating and ending with the assistant. A row exists only when the record holds the answer.
```json
{"id":"command:5658206560290e6489fb3527","messages":[{"role":"system","content":"You are a penetration testing assistant. Answer accurately and only for authorized security testing."},{"role":"user","content":"Which command does this?\n\nCheck signing\n\nCheck whether SMB signing is required on a host"},{"role":"assistant","content":"```\nnmap --script smb2-security-mode -p445 {IPv4}\n```"}],"metadata":{"task":"command_from_purpose","source_record_id":"command:65a275e333d4a748324aa951","record_type":"command","source_key":"db:Commands","answer_source":"attributes.command"}}
```
Optional layouts, written next to the standard files when chosen: `training/sft/sharegpt/<split>.jsonl` (`conversations` of `{from, value}` with `system`, `human`, `gpt`) and `training/sft/alpaca/<split>.jsonl` (`system`, `instruction`, `input`, `output`; single turn examples only).
### `training/cpt/train.jsonl`, `training/cpt/validation.jsonl`, `training/cpt/test.jsonl`
Clean text for continued pretraining (schema `cpt.text`): `id`, `text` (Markdown or plain text) and `metadata` with task `corpus_text`. Texts shorter than the minimum (8 estimated tokens by default) are skipped.
### `training/cpt/corpus.txt`
Every CPT text in one plain file, separated by a blank line. Off with "Also write a TXT corpus". Optional layouts: `training/cpt/text_only/<split>.jsonl` (`text` only) and, with `pyarrow`, `training/cpt/<split>.parquet` with the columns `id`, `text`, `record_type`, `source_record_id`, `source_key`, `licenses`, `content_hash`, `token_estimate`.
### `training/dpo/train.jsonl`, `training/dpo/validation.jsonl`, `training/dpo/test.jsonl`
Preference pairs (schema `dpo.pair`): `id`, `prompt`, `chosen`, `rejected` and `metadata` with task `preference_pair`. Only reviewed preferences are used, which today means approved AI drafts of the preference kind; chosen and rejected must differ.
```json
{"id":"generated_example:eedb94a4f2e7a1a4b411e7c2","prompt":"What should be checked on port 445 of an example host?","chosen":"Check whether SMB signing is required, because a host that only enables it allows NTLM relay.","rejected":"Nothing, SMB on port 445 is always safe.","metadata":{"task":"preference_pair","origin":"ai_draft","answer_source":"attributes"}}
```
Optional layout: `training/dpo/trl_conversational/<split>.jsonl` with `prompt`, `chosen` and `rejected` as message lists.
## Tool intelligence (`tool`)
### `tools/tools.jsonl`
Every row has `schema` `loya.tool.v1`, `id`, `kind` and `provenance`.
| Kind | Fields |
|---|---|
| `command` | `tool`, `title`, `description`, `syntax` (the command with `{Element}` placeholders, never real values), `syntax_review`, `syntax_status` (`generic`, or `syntax_withheld_real_value` when the command held a real value, in which case `syntax` is left out), `parameters` (`{name, kind}`), `command_type`, `noise_level`, `category`, `capabilities`, `limitations` (`{code, text}`), `tags`, `related_notes` |
| `command_revision` | `tool`, `title`, `syntax`, `syntax_review`, `syntax_status`, `parameters`, `limitations`, `revision_of` |
| `tool_guide` | A note that explains commands: `title`, `summary`, `commands`, `category`, `tags` |
| `parameter` | A target element definition: `parameter` (`{IPv4}`), `meaning`, `aliases`, `priority`, `value_policy` (`generic_placeholder_only`) |
### `tools/tools.json`
`schema` `loya.tool.v1.catalog`: `tools` (per tool name its `commands`, `parameters`, `platform`, `categories`, `noise_levels`), `parameters` (each placeholder with the element `definitions` that describe it) and `guides` (note to command links).
## Evidence analysis (`evidence`)
### `evidence/evidence.jsonl`
Every row has `schema` `loya.evidence.v1`, `id`, `kind`, `title`, `assessment` (evidence state), `assessment_label`, `assessment_basis` (`record` when the record states it, `observations` when it comes from the observation states, `captured_evidence` for captured output, which counts as `observed`, and `not_stated` otherwise, which gives `inconclusive`, never `confirmed`) and `provenance`. Severity and confidence stay separate fields.
| Kind | Extra fields |
|---|---|
| `evidence` | `evidence_kind`, `observations` (`{kind, text, state, state_label, observed_at, attributes}`), `interpretation`, `content` (cut to the evidence text limit), `command` (generic syntax), `command_status`, `parameters`, `exit_code`, `captions`, `evidence_for`, `redacted`, `tags`, `observed_at` |
| `evidence_asset` | `captions`, `content` (a description, never the file), `evidence_for`, `observed_at` |
| `finding` | `severity`, `summary`, `cve`, `targets` (pseudonyms), `tags`, `observed_at` |
| `target_observation` | `observations` (services with port, protocol, service and version), `content`, `targets` (pseudonyms) |
## Methodology intelligence (`methodology`)
### `methodology/index.json`
`schema` `loya.methodology.v1.index`, `declarative` true, `executable` false, and `workflows`: `id`, `kind`, `name`, `structure`, `steps` (count), `files`, `tags`.
### `methodology/workflows/*.json` and `methodology/workflows/*.yaml`
One declarative workflow per chain, procedure note or report template, named `<record type with dashes>-<24 hex>.json` (`chain-...`, `note-...`, `report-template-...`; and `.yaml` with PyYAML when chosen): `schema` `loya.methodology.v1`, `id`, `kind`, `name`, `description`, `declarative` true, `executable` false, `tags`, `category`, `platform`, `uses_command`, `provenance`, `structure` (`graph` for chain diagrams, `linear` for step chains, `procedure` for notes with numbered steps, `report_outline` for templates), `entry_steps`, `inputs`, `steps`, `notes`, `outcomes` and, for outlines, `methodology`. A step has `id`, `type`, `title`, `next` (`{port, to}`) and only declarative `settings`; command lines, script code, URLs, headers and bodies are dropped and listed in `omitted_fields`, a script step says `executable_content: omitted`, and steps that would run something say `executes_at_run_time`.
## Vulnerability knowledge (`vulnerability`)
### `vulnerabilities/vulnerabilities.jsonl`
Every row has `schema` `loya.vulnerability.v1`, `id`, `kind` (`cve`, `finding`, `finding_template`, `attack_technique`), `title`, `description`, `references`, `applicability` and `provenance`. `applicability` is `{status: not_assessed, basis, proof_of_applicability: false, note}`: a published CVE or a template is not proof that a system is affected.
| Kind | Extra fields |
|---|---|
| `cve` | `entity_id`, `severity`, `cvss` (every version side by side), `epss` (`{score, basis, cve_ids}`), `kev`, `cve`, `cwe`, `published`, `modified`, `products` |
| `finding` | `severity`, `cvss`, `epss` (highest of its CVEs, basis `max_of_cves`), `kev`, `cve`, `cve_context` (per CVE EPSS, KEV and CVSS version), `cwe`, `owasp`, `attack`, `tactics`, `remediation`, `tags`, `modified` |
| `finding_template` | `severity`, `cvss`, `cwe`, `owasp`, `category`, `remediation`, `tags` |
| `attack_technique` | `entity_id`, `attack`, `tactics`, `category`, `modified` |
With `pyarrow` and the option chosen, `vulnerabilities/vulnerabilities.parquet` holds the same rows.
## Reporting intelligence (`reporting`)
### `reporting/findings.jsonl`
`schema` `loya.reporting.v1`, `id`, `kind` (`finding` or `finding_template`), `title`, `severity`, `cvss`, `write_up` (`description`, `impact`, `likelihood`, `steps`, `remediation`, `retest_notes` as present), `remediation_language`, `category`, `cwe`, `owasp`, `attack`, `cve`, `references`, `tags`, `provenance`; findings also have `report`, `position`, `status` and `derived_from`.
### `reporting/sections.jsonl`
`schema` `loya.reporting.v1`, `id`, `kind` (`section` or `template_section`), `section_kind`, `title`, `position`, `content` (Markdown), `words`, `report`, `provenance`.
### `reporting/reports/*.md`
One Markdown outline per report, report version or report template, named `report-<24 hex>.md`, `report-revision-<24 hex>.md` or `report-template-<24 hex>.md`: the title, the kind, the methodology and report type, every visible section and the list of findings with severity. Client names, contacts, authors and branding are never in it.
## Evaluation (`evaluation`)
### `evaluation/benchmark.jsonl`
Questions with expected answers, for testing only (`use` `evaluation_only`). Their source records and answers are kept out of training and RAG rows of the same export.
| Field | Meaning |
|---|---|
| `id`, `task` | `reference_answer`, `finding_rating`, `evidence_state` or `cve_knowledge` |
| `record_type`, `source_record_ids`, `group`, `content_hash`, `licenses` | Where it came from; `group` is the split scenario |
| `question` | The question as asked |
| `expected_answer` | Text, or labels such as `{"severity": "medium"}` |
| `answer_format` | `text`, `labels` or `structured` |
| `criteria` | `{id, kind, field, expected, options, weight, description}`; kinds `label_match`, `set_match`, `reference_match` |
| `grading_note` | A matching format is not a correct answer |
| `notices`, `category_path`, `tags` | When present |
## Validation
### `validation/validation_report.json`
`format`, `dataset_version`, `passed`, `issues` (`total`, `by_severity`, `by_code`) and `note`, which says that schema validity is not technical correctness.
### `validation/issues.jsonl`
One issue per line: `code` (snake case), `severity` (`error`, `warning`, `info`), `message`, `record_ids` and `path`. Issues never quote record content. Processor reasons appear as `<step>_<reason>` (`secrets_possible_secret`, `review_review_rejected`), skipped source rows as `source_skipped_<reason>`, profile skips under the converter reason (`missing_expected_answer`, `no_reviewed_preference`), and quality findings as `exact_duplicate`, `benchmark_rows_removed` and the leak codes. At most 20000 lines, then `issues_truncated`.
### `validation/statistics.json`
`rows_by_profile`, `splits`, `token_estimates`, `counts` and `quarantined_rows`.
### `validation/quarantine.jsonl`
One line per quarantined record: `record_id`, `record_type`, `source_key`, `stage` and `reasons`. No content.
```json
{"record_id":"note:85f2c91673fab7c9541542fe","record_type":"note","source_key":"db:Notes","stage":"secrets","reasons":["possible_secret","removed_possible_secret"]}
```
## Utilities
### `utilities/validate_dataset.py`, `utilities/dataset_statistics.py`, `utilities/convert_dataset.py`
Byte for byte copies of `tools/ai_futures/`, written when "Add the standalone Python utilities" is on. See [`tools/ai_futures/README.md`](../tools/ai_futures/README.md).
## Example package
`Docs/examples/ai-futures-example/example-lab-v1.0.0/` is a `complete` folder export of fake example data, written by the real export service (`tests/_ai_futures_example.py`, run it with the LOYA venv Python to rebuild it after a format change). `tests/test_ai_futures_docs.py` checks it with `validate_dataset.py` under `python -I`, rebuilds it in a temporary folder and compares the file list, the row counts and the row fields with the committed copy, and checks that this page names every file in it. The tests also check that no fake secret, client, host or address of the seed data is in it.
| What it shows | Where |
|---|---|
| A fake password in a note masked as `[REDACTED]` | `knowledge/chunks.jsonl`, the SMB note |
| A note with an unclear token quarantined, no text kept | `validation/quarantine.jsonl` |
| A finding template rejected in review, counted as skipped | `manifest.json` `counts`, `validation/issues.jsonl` (`review_review_rejected`) |
| Two approved drafts from a mock provider, origin `ai_draft` | `metadata/provenance.jsonl`, `training/dpo/train.jsonl`, `evaluation/benchmark.jsonl` |
| Benchmark isolation (the SFT draft became an evaluation item, so the note text with its answer left RAG and SFT) | `validation/issues.jsonl` (`benchmark_rows_removed`), `knowledge/documents.jsonl` |
| A linear chain as a declarative workflow | `methodology/workflows/*.json` |
| A command with `{IPv4}` kept as a generic parameter | `tools/tools.jsonl`, `tools/tools.json` |
| A fake CVE that is not proof of applicability | `vulnerabilities/vulnerabilities.jsonl` |
| The client name, host name, address and session of the report and evidence left out | every file |
With so few records every split row lands in `train`; a real dataset fills validation and test as well.
