# Writing LOYA NG plugins
A plugin is a folder or a `.loyaplugin` zip with flat files only:
- `manifest.json`: you write `id` (3 to 64 lower case letters, digits, dots, dashes or underscores), `name`, `version` (1.2.3), `author`, `description`, `min_loya_version`, `kinds` and `permissions`. The signing tool adds `format`, `files` and `signing`.
- `manifest.sig`: written by the signing tool.
- One content file per kind: `findings.json` (finding_pack), `checklists.json` (checklist), `themes.json` (report_theme), `chains.json` (chain_pack).
- `tests.json`: required, with at least one test per kind. Optional: `README.md`, `LICENSE.txt`.
Each kind needs exactly its permission: finding_pack `findings_library`, checklist `checklists`, report_theme `report_themes`, chain_pack `chains`. A data plugin may not ask for anything else.
## Formats
- `findings.json`: `{"findings":[{"id","title","category","severity","cvss_vector","cwe","owasp","description","impact","likelihood","steps","remediation","references","tags"}]}`. HTML fields are cleaned like any library entry.
- `checklists.json`: `{"checklists":[{"id","name","engagement","description","tasks":[{"key","phase","title","hint","due"}]}]}`. Due rules look like `start`, `start+3`, `end-2`.
- `themes.json`: `{"themes":[{"id","name","description","body","head","cover_style","accent","secondary","text","muted","rule","soft","zebra","head_fill","solid_sev"}]}`. `body` and `head` are sans, text or serif. `cover_style` is band, full or simple. `head_fill` is accent, dark or none. Colours are #rrggbb. Text needs 4.5:1 contrast on white and muted text needs 3:1.
- `chains.json`: a LOYA chain bundle (Chains > export) with chains only, up to 50.
- `tests.json`: `{"tests":[{"name","kind","count":2,"ids":["..."],"values":{"<id>":{"field":"value"}}}]}`. For chains the id is the chain name.
## Signing
1. `python tools/plugin_sign.py keygen --private-key <path outside the plugin and LOYA folders>` makes a passphrase protected key and prints its fingerprint. Give your users that fingerprint over a channel other than the one you ship the plugin on.
2. `python tools/plugin_sign.py sign <folder> --private-key <key> --output <name>.loyaplugin`.
3. `python tools/plugin_sign.py verify <file or folder>`.
Set `LOYA_PLUGIN_SIGNING_PASSPHRASE` to sign without a prompt. A new version must be signed with the same key and have a higher version number. Content is validated again when the user installs and turns the plugin on.
