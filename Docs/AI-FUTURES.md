# AI Futures user guide
AI Futures turns knowledge you already keep in LOYA NG (notes, commands, findings, reports, evidence, chains, CVE Intel) into dataset packages for AI assistants, retrieval (RAG), fine tuning and evaluation. It lives in **Settings > Import & Export > AI Futures**, next to Work Data. The export runs offline inside LOYA: nothing is uploaded, no model is trained, and no saved command, chain or script is run. Secrets, loot and real target values never reach a dataset. The package layout and every row format are in [AI-DATASET-SCHEMAS.md](AI-DATASET-SCHEMAS.md), and what is protected and how is in [AI-DATASET-SECURITY.md](AI-DATASET-SECURITY.md).
## The short version
1. Pick a purpose (or the profiles yourself) and the sources to read.
2. Preview the sanitized records and approve them for this dataset.
3. Pick an output folder and a mode (folder, ZIP or encrypted package) and start the export.
4. Check the package with the validator. The result card already shows the validator outcome for readable packages.
Nothing is exported until it is approved for the dataset you are building. A record that changes later needs approval again.
## 1. Purpose and profiles
The purpose picks the export profiles. You can change the profiles below it at any time; the purpose follows what you pick.
| Purpose | Profiles it selects |
|---|---|
| AI assistant knowledge (RAG) | RAG knowledge |
| AI penetration tester | Tool, methodology, vulnerability, evidence and reporting intelligence |
| Fine tuning | Supervised fine tuning and preference pairs |
| Continued pretraining | Continued pretraining |
| Evaluation benchmark | Evaluation |
| Complete dataset | Every profile in one package |
| Choose profiles myself | Any mix |
Each profile writes its own folder and its own row format. Profiles marked "needs answers" only write a row when the record holds a defensible expected answer: no answer, no row. Nothing is invented.
| Id | Profile | Folder | Writes | Needs answers |
|---|---|---|---|---|
| `rag` | RAG knowledge | `knowledge/` | Whole documents as JSONL and Markdown files, heading aware chunks, an index | no |
| `sft` | Supervised fine tuning | `training/sft/` | Chat conversations per split; optional ShareGPT and Alpaca layouts | yes |
| `cpt` | Continued pretraining | `training/cpt/` | Clean text per split, a TXT corpus, optional Parquet and a text only layout | no |
| `dpo` | Preference pairs | `training/dpo/` | Prompt, chosen and rejected per split; optional TRL conversational layout | yes |
| `tool` | Tool intelligence | `tools/` | Commands with generic syntax, element placeholders, tool guides and a tool catalog | no |
| `evidence` | Evidence analysis | `evidence/` | Evidence, findings and scan observations with evidence state, severity and confidence kept apart | no |
| `methodology` | Methodology intelligence | `methodology/` | Chains, procedure notes and report outlines as declarative, non executable workflows; optional YAML | no |
| `vulnerability` | Vulnerability knowledge | `vulnerabilities/` | CVEs, findings, finding templates and ATT&CK techniques; optional Parquet | no |
| `reporting` | Reporting intelligence | `reporting/` | Finding write ups, report sections and one Markdown outline per report | no |
| `evaluation` | Evaluation | `evaluation/` | A benchmark of questions with expected answers and grading criteria, for testing only | yes |
| `complete` | Complete dataset | every folder | Every profile above in one package | |
Where the answers come from: SFT uses a command and its documented purpose, a finding's remediation or impact, evidence interpretation, note headings phrased as questions with the answer below them, answered AI chat turns and approved drafts. DPO uses only reviewed preference pairs, which in practice means approved AI drafts (see section 5). Evaluation uses finding ratings, evidence states, published CVE data and approved drafts.
Optional formats (Parquet, YAML) need `pyarrow` or PyYAML installed. When they are missing the option says so and the export writes the ordinary formats; it never fails because of them.
## 2. Dataset and sources
- **Dataset name** becomes the package name (`Example lab` and version `1.0.0` give `example-lab-v1.0.0`). Only lower case letters, digits and dashes are kept.
- **Dataset version** is yours, like `1.0.0`, and has nothing to do with the LOYA version.
- **Eligible sources** are your own knowledge and public reference data: notes (with note to target links as pseudonyms), commands in notes, the command library, the findings library, report templates, CVE Intel records with KEV flags, the offline CVE index, target element definitions (names, never values), note templates, ATT&CK techniques and the built in templates, library and element meanings. Notes and both command sources are selected the first time you open the page.
- **Sources that need review** are off until you turn on "Include sources that need review": note and command revisions, chains and chain diagrams, reports, report sections, report findings (with their targets as pseudonyms), report versions, evidence and evidence files, target services as pseudonyms, Quick Space, AI chats, text from attachments and the built in demo chains. Their records are approved one by one.
- **Never exported** lists every store that is excluded for good, with the reason: loot and credentials, target names and values, terminal sessions and job output, chain runs, settings, API keys and the secret store, the audit log, the raw database and key files, backups, logs and external agent workspaces, among others. The full inventory is [AI-FUTURES-SOURCES.md](AI-FUTURES-SOURCES.md). A store LOYA does not know about is denied until someone adds a decision for it.
Some sources are read together with a parent (note to target links with notes, chain steps and diagrams with chains, report targets with findings). Choosing a child without its parent is refused. Archived notes, commands, reports and chains are always left out, and so are the sections and findings of an archived report; there is no option yet to include them.
## Advanced settings
| Setting | Default | What it does |
|---|---|---|
| Splits | 80 / 10 / 10, seed 42 | Train, validation and test ratios. Rows from one source record or scenario always land in the same split, across every profile, so related rows do not leak across splits |
| RAG chunking | By heading, then size; 800 tokens, 100 overlap | `heading`, `token` (by size only) or `none` (whole documents only); chunk size 64 to 32768 estimated tokens. Code blocks and tables are not cut when they fit |
| Markdown files | on | Also write each RAG document as a Markdown file with front matter |
| CVE scope | Every eligible CVE | Every eligible CVE, only CVEs your approved records reference, or only the CVE ids you list; optional product names, a published date range and the CVE Intel watchlist |
| Training text | System message on | A system message for SFT conversations (you can change its text), Markdown or plain text for CPT, the shortest CPT text (8 estimated tokens) and the TXT corpus |
| Training layouts | none | ShareGPT and Alpaca for SFT, TRL conversational for DPO, text only for CPT, written next to the standard files |
| Leave out content under these licenses | none | Records under a chosen license leave every profile (for example `mitre-attack` or `nvd-terms`) |
| Limits | 500000 records, 300000 rows, 2048 MB | See [Limits](#limits-and-what-to-do-when-they-hit) |
| Evidence text per record | 20000 characters | How much evidence output each evidence row keeps (200 to 1000000) |
| Package extras | off | Copy the three standalone utilities into `utilities/` |
| Review scope | `adhoc` | The name approvals belong to. Use another name to review a dataset from scratch. A saved profile uses its own scope |
Token counts are estimates (about 4 characters per token) and are labelled `estimated` everywhere.
## 3. Preview and review
**Preview** reads a sample of each selected source (20 records by default, up to 200) for at most 15 seconds and shows what the processors decided: kept, quarantined or rejected, the reason codes, the profiles each record would feed and, for kept records only, a sanitized title and excerpt. Secrets are already masked in the preview, and a rejected or quarantined record shows no text at all.
**Review.** Every record starts as waiting for review.
- **Approve source** approves every current record of one eligible source in one step. It is refused for review sources, it never approves an AI draft, and a very large source that cannot be read within two minutes has to be approved in parts.
- The **review queue** lists records page by page (up to 200 per page): waiting, approved or all. Select records and **Approve selected**, **Reject selected** or **Back to waiting**.
- A record marked **stale** was approved before its source changed. The approval no longer counts; approve it again if the new text is right.
- A quarantined record cannot be approved. Fix the source (for example, remove the unclear token from the note) and it comes back as waiting for review.
- **Forget all review decisions** removes every approval of the review scope and its pseudonym key.
Approvals belong to the review scope (`adhoc` unless you change it, `profile-<id>` for a saved profile). Records approved for one scope need approval again in another.
What the processors do before anything is shown: classify the source, remove secrets, sanitize markup, replace internal host names, IP and MAC addresses and e-mail addresses with pseudonyms, check provenance and apply the review gate. A record that holds a loot value, a target name or value, or a profile name is rejected; a record with something that only looks like a secret is quarantined. Details are in [AI-DATASET-SECURITY.md](AI-DATASET-SECURITY.md).
## 4. Output and export
| Mode | Result | Protection |
|---|---|---|
| Folder | A new folder of readable files | Not encrypted |
| ZIP file | One readable `.zip` | A ZIP is not encrypted |
| Encrypted package | One `.loyaai` file (AES-256-GCM in the LOYA backup container) | Opened only with the password you set (at least 8 characters). LOYA does not keep it |
- **Choose output folder...** opens the folder picker. The folder must exist and lie outside the LOYA data folder, and a package with the same name and version must not already be there.
- With encryption at rest on, a readable folder or ZIP needs your **PIN** now. It is checked against the key file, written to the audit log and never stored.
- **Check settings** runs the same checks as the export and lists errors and warnings (for example "No selected source feeds the Evaluation profile", or a missing optional package).
- **Start export** runs the job in the background. The progress bar shows the stage (read and review, convert, split, quality, write, finalize). **Cancel export** stops it.
- One export runs at a time. When the job is cancelled, fails or LOYA is locked, every partial file is removed, also a package that was already published while the lock happened.
- The result card shows the package name, the counts (source, approved, exported, skipped, quarantined, duplicate), splits, estimated tokens, the number of issues, what is still waiting for review, and the validator outcome of the written folder or ZIP.
Counts always add up: `source = approved + skipped + quarantined`. `skipped` holds rejected records and records not approved yet. `exported` is the number of approved records that produced at least one row.
When a complete or evaluation export also writes training or RAG profiles, rows that share a source record or the answer text with an evaluation question are left out of training and RAG (`benchmark_rows_removed` in the issues). A RAG document can therefore keep only some of its chunks, and `knowledge/index.json` is rebuilt from the documents and chunks that remain. Export the evaluation profile on its own when you want every row in training and RAG.
## Saved profiles and history
**Saved profiles and history** keeps export settings for repeated exports.
- **Save current settings as a profile** stores the settings (never the PIN or password) under a name of 1 to 80 characters, unique without regard to case, up to 200 profiles. Save the profile before you review: a profile has its own review scope, so approvals made for `adhoc` do not carry over.
- Each profile has its own pseudonym key, kept in the encrypted database when encryption at rest is on, else in the OS keyring, else only for the session. With a stored key, record ids, target pseudonyms and split assignments stay the same across exports. The profile list shows whether pseudonyms are stable.
- **Export from this profile...** asks for the new dataset version (the next free one is suggested), the base version, incremental or full, and the output mode and folder.
- **Incremental** compares the new export with a finished export of the base version: every record is `added`, `changed` or `unchanged` in `metadata/provenance.jsonl`, records that are gone are listed in `metadata/deletions.jsonl`, and the result shows the four totals. A full export has no base version but still keeps the stored splits.
- **Export history** lists the last 100 exports per dataset with their state (finished, cancelled, stopped by the app lock, failed), counts, splits and files. From an entry you can repeat the export, validate the package it wrote, or forget it. **Forget the whole history of this dataset** also forgets its split assignments.
- **Delete** removes a profile and its key. Tick the option to also forget its history, split assignments and review decisions.
## 5. AI drafting (optional)
The drafting panel asks the chat provider set up in **Settings > AI** to draft new training examples from records you already approved for this dataset. It is off when the AI assistant is off or no chat provider is enabled, and it never touches the network until you agree.
1. Pick the kind: **Question and answer pairs** (for SFT and evaluation) or **Preference pairs** (a better and a worse answer, for DPO), and 1 to 3 drafts per record.
2. **Load approved records** and pick 1 to 5 of them. Only records that passed every processor and are approved can be picked; drafts cannot be drafted from.
3. **Show what will be sent** shows the exact instructions and text (sanitized Markdown, at most 3000 characters per record, redacted once more), the provider, the model and where the data goes.
4. **Send exactly this text to the provider for this one run** is your consent. It covers one run, and if anything changed since you looked, the run is refused and you review again.
The provider gets no tools and the reply must be strict JSON. Drafts that break the rules are dropped with a reason code. Every draft is a new record that waits for your review in the drafting list and in the review queue; approving a whole source never approves drafts. Drafts live in memory only: locking or closing LOYA throws them away, so review and export them in the same session. Each run is written to the audit log with sizes and counts only.
## Validating a package
**Validate a package** checks a folder or ZIP with the same validator that ships in every package (`validate_dataset.py`): every file against `checksums.sha256` and `manifest.json`, safe paths, JSON lines, the record and profile schemas, row counts and split leaks. Nothing inside the package is run. The result lists the problems by file, line and field, never by content. You can check a folder or ZIP you pick, a package this session exported, or a finished readable export from the history. An encrypted `.loyaai` cannot be checked until it is decrypted.
## Standalone utilities
`tools/ai_futures/` holds three scripts that work without LOYA (Python 3.9 or newer, standard library only; Parquet conversion needs `pyarrow`). Tick "Add the standalone Python utilities" to copy them into the package `utilities/` folder. Run them with `python -I`.
```
python -I validate_dataset.py example-lab-v1.0.0
python -I dataset_statistics.py example-lab-v1.0.0.zip --json
python -I convert_dataset.py example-lab-v1.0.0 --to md --output rag-markdown --file knowledge/chunks.jsonl
```
Usage, options and exit codes are in [`tools/ai_futures/README.md`](../tools/ai_futures/README.md). The validator exits 0 for a valid package and uses fixed codes for each kind of problem (3 unreadable, 4 unsafe path, 5 manifest, 6 integrity, 7 content, 8 split leak).
## Limits and what to do when they hit
| Limit | Default | Range | When it hits |
|---|---|---|---|
| Records read at most (`max_records`) | 500000 | 1 to 5000000 | "The selection holds more than N records." Narrow the sources or the CVE scope, or raise the limit |
| Rows held at most (`max_rows`) | 300000 | 1 to 3000000 | "The export would hold more than N rows." A complete export of about 20000 notes needs more; raise the limit or export fewer profiles |
| Memory for held rows (`max_memory_mb`) | 2048 | 16 to 8192 | "The export needs more than N MB of memory." The estimate counts about 8 times the row text, which matches the real peak including the quality pass |
| Preview | 20 records per source, 15 s | 1 to 200 | The preview says it was cut short; that is only the preview |
| Review queue page | 200 records | | Each page reads the whole selection again, so with thousands of review records a page can take tens of seconds |
| Approve source | 2 minutes of reading | | "This source is too large to approve in one step." Approve in the queue, or narrow the selection |
| Drafting | 5 records per run, 3 drafts per record, 500 drafts per scope | | Run again with other records |
| Near duplicate check | 5000 rows | | Above it only exact duplicates are checked inside each file (`near_duplicates_not_checked`); splits still keep near duplicates together |
| Issues file | 20000 entries | | Further issues are counted in `issues_truncated` |
Vulnerability rows stream to disk in batches of 500, so a large CVE corpus does not count against the held rows. A stopped job removes its partial files and says which limit it met; raise that limit in Advanced settings and start again.
## When something goes wrong
- **"LOYA is locked"**: every AI Futures action is refused while LOYA is locked. Locking during an export stops it and removes the partial package; unlock and start again.
- **A record is missing from the package**: check the issues in `validation/issues.jsonl`. Common reasons are `records_not_approved`, `license_excluded`, a profile skip such as `missing_expected_answer`, or `benchmark_rows_removed`.
- **"Choose the output folder for the dataset package again"**: the folder must be picked in this session (or be the stored folder of a profile).
- **A leftover staging folder** (`Data/.loya_backup_ai_export_*`) from a crash is removed the next time LOYA starts.
- AI Futures reads the SQLite database. The PostgreSQL storage engine is not supported by the AI Futures readers yet.
## Example
`Docs/examples/ai-futures-example/example-lab-v1.0.0/` is a complete package built by the real export service from fake example data: two notes, a command, two finding templates (one rejected in review), a report with a section, a finding and evidence, a linear chain, a fake CVE, one target element, one note quarantined for an unclear token, and two approved drafts from a mock provider. Its files are explained in [AI-DATASET-SCHEMAS.md](AI-DATASET-SCHEMAS.md#example-package).
