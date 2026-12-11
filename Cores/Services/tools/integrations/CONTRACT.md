# Tools integration contract, version 1
A tool integration adds behaviour to the tools whose record names it in the `integration` slot. This file is the contract between LOYA NG and an integration module. `Cores/Services/tools/registry.py` enforces it (`CONTRACT_VERSION = 1`).
## Where integrations come from
- Integrations are Python modules inside this package (`Cores/Services/tools/integrations/`), shipped in the repository and updated with the app.
- `registry.SHIPPED_MODULES` is the fixed list of module names that load. Names must match `^[a-z][a-z0-9_]{0,40}$` and are imported only as `Cores.Services.tools.integrations.<name>`.
- LOYA NG never loads integration code from the user's data folder, a tool library file, an import, a plugin folder or the network. A tool record can only point at an integration that ships here.
- A module that fails to load or validate is skipped and logged (`registry.load_shipped()` returns the errors). The rest of Tools keeps working.
## The module
Each module defines one dict named `INTEGRATION`:
| Key | Type | Rule |
|---|---|---|
| `contract` | int | must be `1` |
| `key` | str | `^[a-z0-9][a-z0-9_.-]{0,63}$`, unique |
| `label` | str | shown in the UI, up to 60 characters |
| `version` | int | 1 or more, raise it when `config` changes shape |
| `description` | str | up to 300 characters |
| `formats` | tuple of str | import format ids from `Cores.Services.scan_import.FORMATS`; required when `parse_output` is set |
| `parse_output` | function, optional | `parse_output(text, config) -> dict` |
| `before_launch` | function, optional | `before_launch(view, plan) -> dict` |
| `touches` | str, optional | `local`, `passive`, `contacts_target` or `contacts_third_parties`; the last one shows a badge and asks before the first run per profile |
| `inputs` | tuple of str, optional | `username`, `email`, `domain`, `url`, `file`; `username` and `email` are sent to the scope check with the program name |
| `contacts` | tuple of str, optional | what the tool contacts, for the privacy panel (8 lines at most) |
| `sends` | str, optional | what the tool sends there |
| `key_tool` | str, optional | a tool of `tools/osint_keys.TOOLS`; its stored API keys reach the tool in a private config file |
| `key_note` | str, optional | where the tool keeps its keys when LOYA NG cannot pass them |
| `reads_folder` | bool, optional | the parser can read a report folder (screenshots) |
Unknown keys are kept and ignored.
## The tool slot
A tool record holds `"integration": {"key": str, "version": int, "config": dict}` (16 KB at most as JSON). The store keeps it untouched, export and import carry it. A slot whose `version` is higher than the module `version` is not applied (a newer LOYA NG wrote it). The hooks get a deep copy of `config`, never the stored object.
## parse_output: tool output into profiles
- Input: the text the user pasted or the file they chose (the same size cap as the scan import), and the slot config.
- Output: a parsed scan in the shape of `scan_import.parse()`: `{"format": <one of formats>, "hosts": [...], ...}`. Raise `ValueError` with a plain message when the text is not output of this tool.
- LOYA NG turns the result into a profile batch with `scan_import.profile_batch()` and sends it through the normal profile ingest (`profiles.ingest.preview` then `apply`). The user sees the preview card and chooses Import; nothing is written before that. The import is logged in the profile import log and audited as `tool_output_import` (tool id, profile id and counts, no output text).
- Bridge: `tools.output_preview(tool_id, target_id, text, from_file)`, `tools.output_apply(plan_id, choices, tool_id)`, `tools.output_targets()`.
- `parse_output` may take a third argument, `options` (`email`, `username`, `base_url`, `folder`, `file_name`). With `reads_folder` the text may be empty when `folder` is set.
- OSINT formats keep the raw output as sealed evidence and go through the OSINT policy step; screenshots found in a report folder are attached as sealed image evidence after the import.
## before_launch: change a launch plan
- Called by `launch.cli_plan` with the CLI plan (`line`, `shell_id`, `cwd`, ...) and by `launch.launch_gui` with `{"argv": [...], "cwd": ...}`.
- Return the changed plan or the same one. A GUI hook returns an argv list, never a shell string. The risk confirm and the audit run on the result.
- `osint_common.key_injector` writes the stored keys of `key_tool` into a 0600 file (the app run folder on Linux, `~/.cache/loya_osint_keys` inside WSL), adds the config flag and `; rm -- <file>` to the line, and returns `osint_keys.token`. The key is never in the line. The file is removed when the job ends, when the launch is cancelled (`tools.osint_release`), after 30 minutes, and at app start (`osint_keys.cleanup_stale`).
## UI
- `tools.integrations()` lists each integration as `{key, label, version, contract, description, formats, parses_output, changes_launch}`; hooks never cross the bridge.
- `LoyaTools` registers one card action, "Import output into a profile", for every integration with `parses_output` on the tools whose slot names it. `LoyaTools.registerIntegration(key, {cardActions})` stays the way to add more card actions from shipped JS.
## Sample
`nmap.py` reads nmap normal (`-oN`), grepable (`-oG`) and XML (`-oX`) output with the existing nmap parsers. The built-in Nmap tool carries `{"key": "nmap", "version": 1, "config": {}}`; a user tool can carry the same slot.
## Adding an integration
1. Add `<name>.py` here with `INTEGRATION`.
2. Add `<name>` to `registry.SHIPPED_MODULES`.
3. Add tests next to `tests/test_tools_integrations.py`.
4. Set the slot on the built-in tool in `builtin_tools.json` when it belongs to one.
