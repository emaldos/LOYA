# AI Futures dataset utilities
Three standalone Python scripts for dataset packages written by LOYA AI Futures (format `loya-ai-dataset` version 1, folder or ZIP). They need Python 3.9 or newer and the standard library only; Parquet conversion also needs the optional `pyarrow`. They never import LOYA code, never run, evaluate or unpickle dataset content, and never touch the network. The package writer copies them into the optional `utilities/` folder of a package.
| Script | What it does |
|---|---|
| `validate_dataset.py` | Checks `manifest.json`, every file against `checksums.sha256`, missing and extra files, safe relative paths, JSON lines, the record schema in `schemas/record.schema.json`, profile row shapes and schemas, row counts and split leaks |
| `dataset_statistics.py` | Counts files, rows and documents per profile, rows per split, record type and tag, token estimates and duplicates |
| `convert_dataset.py` | Converts JSONL to JSON and back, JSONL or JSON to Markdown for RAG, and to or from Parquet when `pyarrow` is installed |
## Running them
Run them with `python -I` so nothing from the current folder or the environment can change how Python starts. Every script prints its full usage with `--help`.
```
python -I validate_dataset.py acme-web-v1.2.0.zip
python -I validate_dataset.py acme-web-v1.2.0 --json --max-issues 0
python -I dataset_statistics.py acme-web-v1.2.0.zip --top 50
python -I dataset_statistics.py acme-web-v1.2.0.zip --json
python -I convert_dataset.py knowledge/chunks.jsonl --to json --output chunks.json
python -I convert_dataset.py acme-web-v1.2.0.zip --to md --output rag-markdown --file knowledge/chunks.jsonl
python -I convert_dataset.py acme-web-v1.2.0 --to parquet --output parquet-copy
```
A package source is validated before it is converted (`--no-verify` skips that) and its output goes to a folder outside the package that mirrors the package paths. A file source writes one file. Existing output is kept unless `--force` is given. Markdown cannot be converted back into rows.
## Exit codes
| Code | validate_dataset.py | dataset_statistics.py | convert_dataset.py |
|---|---|---|---|
| 0 | Valid, warnings may be printed | Statistics printed | Converted |
| 2 | Wrong command line | Wrong command line | Wrong command line, or an unsupported conversion |
| 3 | Cannot read the package: missing, not a folder or ZIP, encrypted `.loyaai`, damaged | Same | Same, for the source |
| 4 | Unsafe path: absolute, `..`, drive letter, backslash, link, duplicate ZIP name or outside the layout | | Package failed validation with this code |
| 5 | `manifest.json` missing or malformed | | Package failed validation with this code |
| 6 | Checksum mismatch, missing file, or a file not in `checksums.sha256` | | Package failed validation with this code |
| 7 | A line is not valid JSON, or a row breaks the record or profile schema, or a row count differs from the manifest | | Same, or a row that cannot be written in the target format |
| 8 | Split leak: one record id in two of train, validation and test, or an evaluation record in train or validation | | Package failed validation with this code |
| 9 | | | Parquet asked for but `pyarrow` is not installed |
| 10 | | | Output exists, lies inside the package, or cannot be written |
When several problems are found the lowest code wins, so an unsafe path is reported before a checksum and a checksum before a bad line.
## What the validator expects
| Item | Rule |
|---|---|
| `checksums.sha256` | One line per file, `<64 hex>  <path>` like `sha256sum`, covering every file in the package except itself (`manifest.json` and `README.md` included) |
| `manifest.json` | A JSON object with `format` `loya-ai-dataset`, `format_version` 1, `dataset_name`, `dataset_version` like `1.0.0`, `created_at` in ISO 8601, `profiles` (known profile ids) and `files`; other manifest fields are warned about when missing |
| `files` entries | Objects with `path`, optional `sha256` (hex, `sha256:` prefix allowed), `size_bytes`, `rows` (checked for JSONL) and `profile` (LOYA writes it; `profile_id` is read too, and the folder decides when neither is set); a listed file must exist and match |
| Paths | Relative, `/` separated, each part starts with a letter or digit, first folder one of the package folders; a ZIP may wrap everything in one top folder |
| Records | A JSONL row with `record_type` and `schema_version` is checked against `schemas/record.schema.json`; a content hash that does not match is a warning |
| Profile rows | `training/sft` split rows need `messages` with `role` and `content`, `training/dpo` rows need `prompt`, `chosen` and `rejected`, `training/cpt` JSONL rows need `text`; `schemas/<profile>.schema.json`, or a `schema` path in the file entry, is applied to every row of that profile |
| Splits | A file named `train`, `validation` or `test` (or inside such a folder) is that split, files under `evaluation/` are the evaluation split; ids come from `id`, `record_id`, `record_ids` and `source_record_ids`, also inside `metadata` |
Error messages name the file, the line and the field, never the content of the row.
