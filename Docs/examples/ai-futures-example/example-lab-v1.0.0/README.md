# Example lab

LOYA AI dataset package, format `loya-ai-dataset` version 1, dataset version 1.0.0.
Created 2026-11-28T05:42:06Z by LOYA NG 1.0.4. The dataset version is independent of the app version. Nothing in this package was run while it was built.

## Profiles

| Profile | Folder | Rows | Estimated tokens |
|---|---|---|---|
| RAG knowledge | `knowledge/` | 18 | 588 |
| Supervised fine tuning | `training/sft/` | 5 | 334 |
| Continued pretraining | `training/cpt/` | 8 | 286 |
| Preference pairs | `training/dpo/` | 1 | 48 |
| Tool intelligence | `tools/` | 4 | 178 |
| Evidence analysis | `evidence/` | 2 | 38 |
| Methodology intelligence | `methodology/` | 2 | 251 |
| Vulnerability knowledge | `vulnerabilities/` | 3 | 76 |
| Reporting intelligence | `reporting/` | 4 | 182 |
| Evaluation | `evaluation/` | 4 | 277 |

## Counts

| Count | Records |
|---|---|
| source | 15 |
| approved | 13 |
| exported | 13 |
| skipped | 1 |
| quarantined | 1 |
| duplicate | 0 |

## Splits

Grouped by source, scenario and near duplicates, seed 42, ratios train 0.8, validation 0.1, test 0.1.

| Profile | Train | Validation | Test |
|---|---|---|---|
| cpt | 4 | 0 | 0 |
| dpo | 1 | 0 | 0 |
| sft | 5 | 0 | 0 |

## Checking the files

`manifest.json` lists every file with its size, rows and SHA-256. `checksums.sha256` holds the same hashes in `sha256sum` format: run `sha256sum -c checksums.sha256` inside the package folder.

## Notes

- Token counts are estimates (about 4 characters per token), labelled `estimated` in the manifest.
- Schema validity is not technical correctness: commands, findings and expected answers were checked by people, not proven.
- Items in `evaluation/` are for testing only. Keep them and their answers out of training and RAG sources.
- A published CVE is not proof that it applies to any system.
- Targets appear only as pseudonyms (`target:t-...`). The mapping back to real targets is not part of this package.
- This copy is not encrypted. Anyone with the files can read them.
