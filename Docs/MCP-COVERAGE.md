# MCP coverage

This file maps what a LOYA NG user can do to the MCP tools that an AI client can use. It covers the in-app LOYA AI, the External Agents (Claude Agent, OpenAI Codex), your own Claude Code / Codex / Hermes Agent CLI connected under Settings > AI > Agents > Connections, and any MCP client you connect with the bearer token.

How the tools are gated:
- Every tool calls `ai_service.authorize` after the lock check.
- Every tool is registered under exactly one AI Roles permission. A tool that is not registered is denied. `tests/test_ai_roles.py` and `tests/test_mcp_app_tools.py` enforce both rules.

Where the tools live:
- The core tools are in `Cores/Bridge/mcp_server.py`.
- The app-wide tools, resources and prompts are in `Cores/Bridge/mcp_app_tools.py`.
- The index note tools, the placement of new notes and the link report are in `Cores/Bridge/mcp_note_tools.py`, on top of `Cores/Services/ai_note_links.py` (links) and `Cores/Services/ai_placement.py` (one category per request). `tests/test_ai_note_links.py` and `tests/test_ai_placement.py` check them.
- The rules an AI reads about categories, links and what LOYA holds are in `Cores/Services/ai_workspace_rules.py`. The MCP instructions, tool descriptions, in-app prompt, skills and templates all take them from there.
- The element tools are in `Cores/Bridge/mcp_element_tools.py`, on top of `Cores/Services/ai_elements.py`, `ai_element_store.py` and `ai_element_review.py`. `tests/test_ai_elements.py` and `tests/test_ai_elements_strict.py` check them. Approvals of changes are in `Cores/Bridge/mcp_approval.py`.
- The archive tools are in `Cores/Bridge/mcp_archive_tools.py`. `tests/test_archive.py` checks them.
- The profile tools (3.0.0: profiles, their fields, records and ports, element settings) are in `Cores/Bridge/mcp_profile_tools.py`, on top of `Cores/Services/profiles/`. The same module holds the `values=` rules that `quickrun_run`, `chains_run`, `chain_run` and `chain_dry_run` use. `tests/test_mcp_profile_tools.py` checks them.
- The project tools (3.0.0: projects, their links, tasks and timeline) are in `Cores/Bridge/mcp_project_tools.py`, on top of `Cores/Services/projects/`. `tests/test_mcp_project_tools.py` checks them.
- The scope, tag, Loot reuse, host graph, schedule and Team chat tools are in `Cores/Bridge/mcp_scope_tools.py`, `mcp_tag_tools.py`, `mcp_loot_reuse_tools.py`, `mcp_graph_tools.py`, `mcp_schedule_tools.py` and `mcp_teamchat_tools.py`. Each registers its own AI Roles permissions when it is imported.
- The chain Run History and chain/run bundle tools are in `Cores/Bridge/mcp_chain_history_tools.py`. `tests/test_mcp_chain_history.py` checks their gating.
- The chain diagram building tools (node catalog, validate, node-by-node edits, node output) are in `Cores/Bridge/mcp_flow_tools.py`. `tests/test_flow_nodes.py` checks their gating, redaction and size caps.

Status key:
- **yes**: covered by a tool.
- **new**: added in S31.
- **operator only**: deliberately not exposed. The reason is given in the table.
- **planned (other team)**: another team is adding it.

Coverage, before and after S31:
- MCP tools: **55 → 112**. That is 49 app-wide tools from S31 plus the Chains team's chain-diagram tools.
- After S31: 6 Chain History tools (run history list, run, log, export, import, delete). Total: **118**.
- Chains studio: 7 chain diagram tools (`chain_node_types`, `chain_validate`, `chain_node_add`, `chain_node_set`, `chain_node_delete`, `chain_connect`, `chain_run_output`). Total: **125**. They use the existing Chain Diagrams > Read and Edit permissions; no new AI Roles entity was added.
- Elements: 1 tool (`parameter_match`) that maps the element names an AI plans to write onto the elements that already exist, by meaning. Total: **126**. It uses the existing Parameter > Read permission.
- Scan import (S11): 1 tool (`targets_import_scan`) that turns nmap, masscan, nuclei or ffuf output into targets. Total: **127**. It uses the existing Targets > Edit permission.
- Loot (S13): 2 tools (`loot_list`, `loot_add`) for the credentials collected per target. Total: **129**. `loot_list` uses Targets > Read and hides every secret; `reveal=true` also needs Targets > Secrets. `loot_add` uses Targets > Edit. `recycle_list` now hides the secret of deleted loot too.
- Archive (S50): 15 tools, three per area: `notes_archive`, `notes_unarchive`, `notes_archived_list`, and the same for `commands`, `reports`, `targets` and `chains`. Total: **144**. Archive and unarchive use the area's existing Edit permission (chains: Chain Diagrams > Edit), the archived lists its Read permission. `notes_list`, `commands_list`, `targets_list`, `reports_list` and `chains_list` leave archived items out unless `include_archived` is true, and AI search, completions and attached context never show them.
- Index notes and links (2.0.1, P16): 2 tools (`notes_index_create`, `notes_index_add`) that build a note, or the end of a note, with buttons to other notes. Total: **146**. `notes_index_create` uses Notes > Add and `notes_index_add` Notes > Edit; both also need Notes > Read because they return note names, and `list_target` also needs Targets > Read. No permission was added.
- Categories (2.0.1, P16 phase 2): 3 tools, `notes_groups_reorder`, `notes_reorder` (Notes > Edit, also Notes > Read) and `notes_group_delete` (Notes > Delete, Deny by default). Total: **149**. A category that is not empty is deleted only after the operator approved that call, also with Allow or a session grant. No permission was added.
- Element marks (2.0.1): 3 tools, `command_elements` and `command_elements_mark` (Commands > Read) and `command_elements_save` (Commands > Edit). Total: **152**. A command block in a note also needs Notes > Read to look at and Notes > Edit to change. Whether an element exists and whether the live target has a value are shown only when Parameter > Read and Targets > Read are Allow. No permission was added.
- Profiles (3.0.0): 15 tools, `profile_catalog`, `profile_get`, `profile_run_candidates` (Targets > Read), `profile_create` (Targets > Add), `profile_values_add`, `profile_record_upsert`, `profile_ports_set`, `profile_set_default`, `profile_ingest` (Targets > Edit), `profile_values_remove`, `profile_record_remove`, `profile_ports_remove` (Targets > Delete, Deny by default), `element_config_get` (Parameter > Read), `element_config_set` and `element_config_reset` (Parameter > Edit). Total: **167** (152 + 15). No permission was added. `quickrun_list`, `quickrun_run`, `chains_run`, `chain_run` and `chain_dry_run` gain `target_id` and `values=`; `targets_add` and `targets_update` write through the profile model (source ai); `targets_import_scan` gains `destination` and `target_id`; `targets_live_get` adds `target_id`, `kind` and `choices`; `targets_secret_values` also returns the direct values of secret elements. Profile export and import to files stay operator only.
- Projects (3.0.0): 18 tools under the new AI Roles entity Projects. Projects > Read (Allow): `projects_list`, `projects_get`, `project_overview`, `project_timeline`, `project_runs`, `projects_of_item`, `projects_archived_list`. Projects > Add (Allow): `projects_create`. Projects > Edit (Allow): `projects_update`, `project_link`, `project_unlink`, `project_task_add`, `project_task_update`, `project_event_add`, `projects_archive`, `projects_unarchive`. Projects > Delete (Deny): `projects_delete`, `project_task_delete`. Total: **185** (167 + 18). Linked items come back as `{kind, ref, label, state}` only: reading the item itself still needs its own area's permission. Run commands in `project_runs`, `project_overview` and `project_timeline` show only when Terminal > Read is Allow. `projects_update`, `project_link` and `project_unlink` show a Before and After plan (fields changed, links added or removed by label); moving a report from another project always asks. Events written by an AI have source `ai`, links `linked_by` `ai`. Only the active workspace's projects can be read or changed. Binding terminal tabs, project export and import and purging projects from the Recycle Bin stay operator only.
- Profile imports (3.0.0): 2 tools, `profile_import_detail` (Targets > Read) shows what one import added and still holds and whether it can be undone, `profile_import_undo` (Targets > Edit) takes it out again; its approval lists every value, record and port it will remove. Secret values are masked in both. Total: **187** (185 + 2). No permission was added.
- Scope guard (3.0.0): 2 read tools, `scope_get` and `scope_check` (Targets > Read; with a `project_id` they also need Projects > Read). No MCP tool writes scope or sends an override. `terminal_run`, `quickrun_run`, `chains_run` and `chain_run` take an optional `project_uid` (a project of the active workspace that is not archived): the approval card shows the project, the job is stamped with it and the project's scope and element values apply. Out of scope or outside the test window always asks, also under Allow or a session grant; with block enforcement the tool returns an error. Total: **189** (187 + 2).
- Projects extras (3.0.0): 6 tools. Projects > Read: `project_activity`, `project_time_summary`, `project_elements_list` (secret element values masked), `project_task_templates_list`. Projects > Edit: `project_element_set` (refused for secret elements) and `project_task_template_apply`. Total: **195** (189 + 6). Moving a project, the timer and finalizing reports stay operator only.
- Tags across items (3.0.0): `tags_list` now counts every kind (notes, commands, findings, profiles, projects, reports, chains, Loot) and leaves out kinds whose read permission is not Allow; new `tags_items` (Tags > Read) and `tags_set` (Tags > Edit). `tags_rename`, `tags_merge` and `tags_delete` were removed with the Tags > Delete permission: rename, merge and delete are operator only in Settings > Tags. Total: **194** (195 + 2 - 3).
- Loot reuse (3.0.0): 2 tools under the new AI Roles entity Loot: `loot_reuse_matrix` (Loot > Read) and `loot_check_add` (Loot > Add). Neither ever returns or takes a secret; a result is success, admin, fail, locked, expired, disabled, error or unknown. Total: **196** (194 + 2).
- Host graph (3.0.0): `graph_paths` (Targets > Read, also needs Loot > Read for credential steps) returns the shortest attack paths with labels and loot ids only. Total: **197** (196 + 1).
- Scheduled runs (3.0.0): `schedules_list` (Action Chains > Read) is read only. An AI can never create, edit, approve, enable or start a schedule, start team sync or move a project. Total: **198** (197 + 1).
- Team chat (3.0.0): `teamchat_summary` under the new AI Roles entity Team chat (Team chat > Read, sensitive: Deny by default, the Full preset gives Ask at most). Summary only, by design: counts and times, never message text, share labels, file names, addresses or fingerprints. No tool reads or sends chat, pairs a device or changes Team chat settings. Total: **199** (198 + 1).
- Workspace health (3.1): `workspace_health` (App > Read) returns the health checks of the workspace (state, title, short detail, where to fix it). No paths, no secrets, no navigation. Total: **200** (199 + 1).
- Engagement close-out (3.1): `project_closeout_status` (Projects > Read) reports close-out progress and open cleanup items (counts, states and short descriptions, passwords masked). Read only: an AI cannot change items, archive or erase. Total: **201** (200 + 1).
- Evidence manifest (3.1): `evidence_manifest_preview` (what a manifest would list, nothing written), `evidence_manifest_list` (stored manifests: title, counts, fingerprint) and `evidence_manifest_verify` (check a stored manifest) under Reports > Read. An AI can never sign, export, rotate or read the signing key. Total: **204** (201 + 3).
- Chain from history (3.1): `terminal_history_list` (Terminal > Read, denied by default) lists past commands with secrets redacted, and `chain_from_history` (Chain Diagrams > Add) builds a diagram from picked commands with target values turned back into placeholders. The diagram is always marked AI-made and unreviewed, so the operator reviews it before its first run; nothing is executed. Total: **206** (204 + 2).
- OSINT profile (3.1): `osint_summary` (Targets > Read, counts only); `osint_entities`, `osint_entity`, `osint_timeline`, `osint_graph`, `osint_paths`, `osint_held_list` under the new sensitive AI Roles entity OSINT > Read (Deny by default); `osint_quick_add`, `osint_link_add`, `osint_review_decide`, `osint_ingest` under OSINT > Edit (Deny by default; when allowed, every write still asks the operator). Personal values are masked for AI by `osint.ai_personal` (never by default, pseudonymized, or real values only for a local model in the app). Writes need an authorization record, land unchecked with low confidence and are audited with counts only. Total: **217** (206 + 11).
- What changed (3.1): `monitor_changes` (Projects > Read) returns the change feed of a project or the workspace (new and removed ports, subdomains, certificates, accounts, leaks, header changes), personal values always masked. Read only. Total: **218** (217 + 1).
- Codex (dev/v4): `knowledge_search` under the new AI Roles entity Knowledge (Knowledge > Read, Allow by default, read only) searches the offline knowledge packs (OS paths, cheat sheets, resources, ports, filters, cloud, AI security, playbooks, glossary). Total: **219** (218 + 1).
- Projects team and plugins (dev/v4): `my_tasks_list` (task assignments to and from this device) and `purple_runs_list` (purple team runs; commands that came from terminal history are hidden without Terminal > Read) under Projects > Read; `purple_run_record` under Projects > Edit, marked as recorded by the AI, linking a terminal job needs Terminal > Read. `plugins_list` under the new AI Roles entity Plugins (Plugins > Read, Allow by default) lists installed plugins without paths or keys; an AI can never install, turn on or trust a plugin. MCP prompts `loya-triage-scan`, `loya-draft-finding`, `loya-plan-next-step` and resources `loya://live/profile-summary`, `loya://live/findings`, `loya://live/scope` are gated like the matching tools and audited. Total: **223** (219 + 4).
- Physical Map (dev/v4): five tools under the new AI Roles entity Physical maps. `physical_maps_list` and `physical_map_get` under Physical maps > Read (sensitive like OSINT: Deny by default, presets give Ask at most); `physical_map_create` and `physical_items_add` under Physical maps > Add; `physical_item_update` under Physical maps > Edit (both Ask, in effect Deny until Read is allowed). Personal values are masked for AI, photos are never sent, AI items are marked as AI suggested until the operator accepts them, and every read is audited (`physical_ai_read`). Total: **228** (223 + 5).
- Live target and imports (dev/v4): `targets_set_live` is idempotent: calling it for the profile that is already live changes nothing (before, it turned the live target off). No MCP tool clears the live target; that is the operator's new bridge calls `targets.clear_live_target`, `profiles.clear_live` and the Mini Window `targets.clear_live_target`. `targets_import_scan` gains the formats bloodhound, metasploit, kerberos (metadata only), prowler, scoutsuite, mobsf, airodump, kismet and har; binary files (zip, kirbi, ccache, keytab) come as a `LOYA-BINARY-BASE64` first line and base64. No tool or permission was added.
- Operator only bridge calls (dev/v4): no MCP tool was added for them. AI: `ai.auto_approve`, `ai.set_auto_approve`. SSH: `ssh.describe`, `list`, `get`, `save`, `delete`, `connect`, `test`, `prefill`. Terminal: `terminal.session_tag`, `done_notify_settings`, `done_notify_save`, `job_done_notify`, `cast_settings`, `cast_set_mode`, `cast_job`, `cast_undone`. Profiles: `profiles.import_log`, `profiles.clear_live`. Look and feel: `theme.background`, `set_background`, `background_scopes`, `set_background_scope`, `prefs.get`, `prefs.set`. Dashboard: `dashboard.card_stats`, `layouts`, `layout_apply`, `layout_save_as`, `layout_rename`, `layout_delete`, `layout_reset`, `layouts_reset_all`, `layout_restore`, `layouts_dismiss_new`. Intel hub: `knowledge.packs`, `pack`, `search`, `os_match`, `user`, `favourite`, `site_save`, `site_delete` (the AI reads the packs through `knowledge_search`). Reporting: `reportsIO.check`, `data_formats`, `export_data`. OSINT studio: `osint.node_create`, `relations_for`, `linked_types`, `image_attach`, `thumbnail`, `detect`, `suggestions`, `suggestion_decide`, `summary`, `meta`. Projects: `projects.lessons_get`, `lessons_save`, `lessons_delete`, `lessons_list`, `calendar`, `project_templates`, `project_template_get`, `project_template_save`, `project_template_update`, `project_template_delete`, `project_template_create`, `project_template_report`.
- Operator only bridge calls (OSINT library and Physical Map, dev/v4): no MCP tool. OSINT: `osint.data_sources`, `reference_add`, `reference_remove`, `network_view`, `library`, `folder_save`, `folder_delete`, `folder_move`, `layer_save`, `layer_get`, `layer_delete`, `layer_duplicate`, `layer_move`, `library_search`, `layer_search`, `link_note`, `link_accept`, `export_html`, `export_pdf`, `demo_status`, `demo_create`, `demo_remove`. Physical Map: every `physical.*` call (maps, floors, items, cards, photos, exports, import, demo, `data_sources`); the AI reaches maps only through the five Physical maps tools.
- Search, context and reports (3.0.0): `app_search` covers ten kinds (notes, commands, profiles and their records, projects, reports, findings, Action Chains, tools and Loot names) and leaves out every kind whose read permission is not Allow. `app_context` also returns the open project, the profile open in the editor and the active terminal tab with its bound project. `reports_create` takes `project_id`, `target_ids` and `fill_from`; `report_evidence_add_text` and `report_evidence_add_image` take `project_id`. A new skill `loya-projects` sits in `AI Template/skills/`. No tool or permission was added.
- Evidence and retests (3.0.0): the evidence bridge gained `verify` (hash check), `findings`, `link_finding`, `unlink_finding`, `new_finding` and `default_report`, and the reports bridge `start_retest`. They are operator only for now: an AI reads evidence through `evidence_list` and `evidence_get` and writes findings through `findings_*`.
- MCP resources: 0 → 3.
- MCP prompts: 0 → 2.
- User-facing features covered in S31: about 45% → about 85% (an estimate, not counted again since). The rest are operator-only by design.

## Feature matrix

| Area | Feature | Tool(s) | Permission key | Status |
|---|---|---|---|---|
| App | What the user is looking at (page, selected note/report, open project, profile in the editor, active terminal tab with its bound project, live target) | `app_context`, resource `loya://app/context` | `app_read` | new |
| App | Global search over ten kinds (notes, commands, profiles, records, projects, reports, findings, chains, tools, Loot names), each kind only when its read permission is Allow | `app_search` | `app_read` | new |
| App | Dashboard numbers | `dashboard_stats` | `app_read` | new |
| App | Dashboard layout, theme, window, onboarding | - | - | operator only (UI preferences) |
| App | Dashboard layouts, card stats, background, background pins per workspace or project, UI preferences (dev/v4) | - | - | operator only (UI preferences: `dashboard.layout*`, `card_stats`, `theme.background*`, `prefs.*`) |
| Codex | Search the offline knowledge packs (dev/v4) | `knowledge_search` | `knowledge_read` | new (dev/v4) |
| Codex | Favourites and own resource links (dev/v4) | - | - | operator only (`knowledge.favourite`, `site_save`, `site_delete`) |
| OSINT | Graph studio: quick nodes, image drops, type detection, suggestions inbox, missing info summary (dev/v4) | - | - | operator only (`osint.node_create`, `image_attach`, `detect`, `suggestions`, `suggestion_decide`, `summary`) |
| Projects | Lessons learned, engagement calendar, project templates (dev/v4) | - | - | operator only (`projects.lessons_*`, `calendar`, `project_template*`) |
| Notes | List / read / create / append / replace / delete | `notes_list`, `notes_get`, `notes_create`, `notes_append`, `notes_update`, `notes_delete` | `notes_read/add/edit/delete` | yes |
| Notes | Command blocks inside notes | `notes_command_block_html` | `notes_read` | yes |
| Notes | Links to other notes: `[[Note name]]`, `[[Note name|text]]` or `[[id:12]]` in HTML or Markdown content becomes a button that opens the note. The result has `links` (linked, unresolved, ambiguous, not_links) | `notes_create`, `notes_update`, `notes_append` | `notes_add/edit` | new (2.0.1) |
| Notes | Index notes for a category, a tag, a target or a list of notes | `notes_index_create`, `notes_index_add` | `notes_add`, `notes_edit` (also Notes > Read, and Targets > Read for a target) | new (2.0.1) |
| Notes and commands | One category per request: `category` and `sub_category` on the create tools, an existing category with the same meaning is reused, `placement` in the result reports where an item went and when one batch is scattered | `notes_create`, `notes_update`, `notes_move`, `notes_group_create`, `notes_index_create`, `notes_command_block_html`, `commands_create`, `commands_update` | `notes_add/edit`, `commands_add/edit` | new (2.0.1) |
| Notes | Full-text search | `notes_search` | `notes_read` | new |
| Notes | Groups: list, create, rename, move a note | `notes_groups`, `notes_group_create`, `notes_group_rename`, `notes_move` | `notes_read/add/edit` | new |
| Notes | Pin | `notes_pin` | `notes_edit` | new |
| Notes | History: versions, diff, restore | `notes_versions`, `notes_version_diff`, `notes_restore_version` | `notes_read/edit` | new |
| Notes | Attachments (add) | `notes_attachment_add` (base64 content only) | `notes_edit` | new |
| Notes | Attachments from a file path | - | - | operator only (no disk paths; an agent sends the bytes) |
| Notes | Note templates, drafts, sidebar preferences, editor preferences | - | - | operator only (editor state) |
| Notes | Order of categories and notes (shows in Manual order, which only the operator switches on) | `notes_groups_reorder`, `notes_reorder` | `notes_edit` (also Notes > Read) | new (2.0.1) |
| Notes | Delete Group: the category, its sub categories and their notes go to the Recycle Bin | `notes_group_delete` | `notes_delete` (Deny; not empty: always asks) | new (2.0.1) |
| Notes | Manual order on or off, move a category into another, folds, Focus mode, toolbar | - | - | operator only (UI preferences and bulk structure change) |
| Commands | Ids: a standalone command and a command block can have the same id, then `source` (`CommandsNotes` or `Commands`) is needed | every command tool with an id, `quickrun_run` | as the tool | new (2.0.1) |
| Commands | Commands page: Fill for live target, page size, card, command form | - | - | operator only (UI) |
| Mini Window | Open it, its Terminal tab | - | - | operator only (UI; no tool can open or change it) |
| Commands | List / create / update / delete | `commands_*` | `commands_*` | yes |
| Commands | Elements in a command: see every `{ }` with its kind and reason, make it an element or not an element in a text or in a stored command. `commands_update`, `notes_update`, `notes_append`, `chain_update`, `chain_node_set`, `report_section_update` and `findings_update` (command blocks in report text) keep the operator's marks (`marks_kept`, `marks_changed`) | `command_elements`, `command_elements_mark`, `command_elements_save` | `commands_read`, `commands_edit` (command blocks also `notes_read` / `notes_edit`) | new (2.0.1) |
| Commands | Command history, past runs of a command | `commands_history`, `command_runs` | `commands_read` | new |
| Quick Run | List (placeholders filled, `choose` lists elements with several values and their refs), run with approval on the live profile or another one (`target_id`), with `values=` for an element that holds several values (a literal, a list for multi elements, or a ref; secrets only by ref; no run once per value) | `quickrun_list`, `quickrun_run` | `quickrun_read`, `quickrun_run` (shell) | yes |
| Quick Run | Favorites of the Commands tab: read, star/unstar | `quickrun_favorites`, `quickrun_favorite_set` | `quickrun_read`, `quickrun_edit` (Ask) | new |
| Targets | List / add / update / delete (secret values masked; rows carry kind, revision and counts, not the profile document; add and update use the old style write of the profile model with source ai) | `targets_list`, `targets_add`, `targets_update`, `targets_remove` | `targets_*` | yes (masking new) |
| Targets | Live target: read (with `target_id`, `kind` and `choices`), set | `targets_live_get`, `targets_set_live`, resource `loya://targets/live` | `targets_read/edit` | new |
| Targets | Clear the live target (dev/v4; `targets_set_live` on the live profile now changes nothing) | - | - | operator only (`targets.clear_live_target`, `profiles.clear_live`, Mini Window `targets.clear_live_target`) |
| Targets | Import BloodHound, Metasploit, Kerberos (metadata only), Prowler, ScoutSuite, MobSF, airodump-ng, Kismet and HAR files (dev/v4) | `targets_import_scan` | `targets_edit` | changed (dev/v4) |
| Profiles | Incoming strip: the latest imports of a profile with Undo (dev/v4) | - | - | operator only (`profiles.import_log`; the AI uses `profile_import_detail` and `profile_import_undo`) |
| Targets | Engagement status | `targets_set_engagement_status` | `targets_edit` | new |
| Targets | Unmasked secret values | `targets_secret_values` | `targets_secrets` (Deny, sensitive) | new |
| Targets | Import scan output (nmap normal/XML/grepable, masscan list/JSON/XML, nuclei JSONL, ffuf JSON): preview, then create or update targets, elements matched by meaning, scope filter | `targets_import_scan` | `targets_edit` | new (S11) |
| Targets | Loot: list collected credentials (secrets hidden, `reveal` needs Targets > Secrets), add one with hash type and hashcat mode identified, deduplicated | `loot_list`, `loot_add` | `targets_read`, `targets_edit` (reveal: `targets_secrets`) | new (S13) |
| Targets | Workspaces (the old target profiles): list, create, switch | `target_profiles_list`, `target_profile_create`, `target_profile_switch` | `targets_read/add/edit` | new |
| Targets | Workspace rename/delete, CIDR expand, key pattern, bulk rename | - | - | operator only (bulk or destructive) |
| Profiles | Field catalog (the section list with field counts, the fields of one section on request, known ports with section=ports), read a profile (fields, records and ports paged, provenance on request, secret direct values masked), run candidates with refs | `profile_catalog`, `profile_get`, `profile_run_candidates` | `targets_read` | new (3.0.0) |
| Profiles | Create a profile, add values, add or update records, add or update ports (each returned as port, protocol and id), pin a default, ingest a validated batch (source ai, import log) | `profile_create`, `profile_values_add`, `profile_record_upsert`, `profile_ports_set`, `profile_set_default`, `profile_ingest` | `targets_add`, `targets_edit` | new (3.0.0) |
| Profiles | Remove values, records and ports | `profile_values_remove`, `profile_record_remove`, `profile_ports_remove` | `targets_delete` (Deny) | new (3.0.0) |
| Profiles | Import log: what one import added and still holds, and undo it (the approval lists what will be removed, secret values masked) | `profile_import_detail`, `profile_import_undo` | `targets_read`, `targets_edit` | new (3.0.0) |
| Profiles | Export and import of profile files, the profile form, Restore targets from before 3.0.0 | - | - | operator only (they write and read files, password gate) |
| Parameters | List / add / rename / remove (rows carry builtin_id, value_type, multi and hidden; built-in elements can be renamed but not removed) | `parameter_*` | `parameter_*` | yes |
| Parameters | Element settings: read, change (multi, mode, separator, choices, feeds, value type, hidden, port statuses), reset (choices of secret elements masked) | `element_config_get`, `element_config_set`, `element_config_reset` | `parameter_read`, `parameter_edit` | new (3.0.0) |
| Parameters | Elements by meaning: `parameter_list` adds a `meaning` to each element, `parameter_match` maps planned names (IP, Ports, wordlist) onto existing elements such as `{RHOST}`, and the note and command write tools return `elements` (used, new, hard-coded values to replace) | `parameter_list`, `parameter_match`, `notes_create`, `notes_update`, `notes_append`, `commands_create`, `commands_update` | `parameter_read` | new (the element rule text lives in `Cores/Services/ai_element_rules.py`) |
| Reports | List / get / create / update / delete (`reports_create` takes `project_id`, `target_ids` and `fill_from`) | `reports_*` | `reports_*` | yes |
| Reports | Sections add / update | `report_section_add`, `report_section_update` | `reports_add/edit` | yes |
| Reports | Findings add / update / delete / list | `findings_*` | `reports_*` | yes |
| Reports | Finding from CVE | `findings_add_from_cve` | `reports_add` | new |
| Reports | Findings Library: search, add, use | `findings_library_search`, `findings_library_add`, `findings_add_from_library` | `reports_read/add` | new (search existed) |
| Reports | Templates: list, get | `report_templates_list`, `report_template_get` | `reports_read` | new (list existed) |
| Reports | Versions: list, snapshot, restore | `report_versions_list`, `report_version_create`, `report_version_restore` | `reports_read/edit` | new |
| Reports | Schedule / milestones, deadlines | `report_schedule_get`, `report_schedule_set`, `reports_deadlines` | `reports_read/edit` | new |
| Reports | Stats | `reports_stats` | `reports_read` | new |
| Reports | Scope from Targets: available targets, link, unlink, refresh, reorder, targets per finding | `report_targets_available`, `report_targets_list`, `report_target_link`, `report_target_unlink`, `report_target_update`, `report_targets_reorder`, `finding_targets_set` | `reports_read/add/edit` | new (values allowed as secrets are masked) |
| Reports | Copy a secret value into a report scope link, scope undo/restore | - | - | operator only (moves credentials into a report; UI-only undo) |
| Reports | Outline | resource `loya://reports/{report_id}/outline` | `reports_read` | new |
| Reports | Export as text (markdown/html/json/csv/sarif) | `report_export` | `reports_read` | yes |
| Reports | Export to files (PDF/DOCX/XLSX), import, branding/themes | - | - | operator only (writes files to disk / file dialogs) |
| Reports | Report checker before export, ATT&CK Navigator layer, DefectDojo, Jira and GitHub Issues files (dev/v4) | - | - | operator only (`reportsIO.check`, `data_formats`, `export_data`; they write files) |
| Reports | AI report generation inside Reporting | - | - | operator only (has its own AI flow) |
| Archive | Archive, unarchive and list archived notes, commands, reports, targets (optionally with their tied notes and reports) and chains; lists skip archived items unless `include_archived` | `notes_archive`, `notes_unarchive`, `notes_archived_list`, `commands_archive`, `commands_unarchive`, `commands_archived_list`, `reports_archive`, `reports_unarchive`, `reports_archived_list`, `targets_archive`, `targets_unarchive`, `targets_archived_list`, `chains_archive`, `chains_unarchive`, `chains_archived_list` | `notes_edit/read`, `commands_edit/read`, `reports_edit/read`, `targets_edit/read`, `chain_diagrams_edit`, `chains_read` | new (S50) |
| Archive | Archive page bulk delete, profile archive, suggestion settings | - | - | operator only (bulk or destructive) |
| Evidence | List / get (redacted) | `evidence_list`, `evidence_get` | `reports_read` | yes |
| Evidence | Add text / image (with `project_id`) | `report_evidence_add_text`, `report_evidence_add_image` | `reports_add` | new |
| Evidence | Recordings, delete | - | - | operator only |
| Evidence | Hash check, findings of an evidence item, link and unlink a finding, new finding from evidence, the default report | - | - | operator only (evidence bridge `verify`, `findings`, `link_finding`, `unlink_finding`, `new_finding`, `default_report`) |
| Reports | Start a retest of a report (`reports.start_retest`) | - | - | operator only |
| CVE | Lookup | `cve_lookup` | `cve_read` | yes (CVE team) |
| CVE | Search the local index, news feed / watchlist | `cve_search`, `cve_feed` | `cve_read` | new |
| CVE | API key, index update, mark read | - | - | operator only (settings / network) |
| Action Chains | List, run with approval (`target_id`, `values=`), status | `chains_list`, `chains_run`, `chains_status` | `chains_read`, `chains_run` (shell) | yes |
| Chain diagrams | get / templates and demos / create / update / dry run / run / stop | `chain_get`, `chain_templates`, `chain_create`, `chain_update`, `chain_dry_run`, `chain_run`, `chain_run_status`, `chain_run_stop` | `chain_diagrams_*` | yes (Chains team) |
| Chain diagrams | Node catalog: the 39 node types by category (paged, filterable), and one type's parameter schema (ports, defaults, fields, options, presets) | `chain_node_types` | `chain_diagrams_read` | new (Chains studio) |
| Chain diagrams | Validate a graph without saving it | `chain_validate` | `chain_diagrams_read` | new (Chains studio) |
| Chain diagrams | Node-by-node edits: add a node (or a preset) and connect it, change a node's config / title / position, delete a node, connect or disconnect two nodes | `chain_node_add`, `chain_node_set`, `chain_node_delete`, `chain_connect` | `chain_diagrams_edit` | new (Chains studio; the diagram must validate, the chain becomes AI-made and unreviewed) |
| Chain diagrams | Whole-diagram edits with node positions and sticky notes (`comment` nodes) | `chain_create`, `chain_update` | `chain_diagrams_add/edit` | yes |
| Chain diagrams | Run results: the `results` list (Return result nodes), one node's stdout / stderr / parsed value / variables / HTTP status | `chain_run_status` (now with `results`), `chain_run_output` | `chain_diagrams_read` | new (Chains studio; secrets redacted, values under secret-looking keys hidden, size-capped) |
| Chain diagrams | Run gate | `chain_run` | `chain_diagrams_run` (shell) | changed (Chains studio): a chain with an HTTP request node or a file node always asks the operator, like a script node; the prompt lists those actions |
| Chain diagrams | Hot bar pins, canvas layout preferences | - | - | operator only (UI preferences) |
| Chain diagrams | Built-in demo diagrams (7 worked workflows with sticky notes): read them, adapt one into a new chain | `chain_templates` (`demos` field with each graph), then `chain_create` | `chain_diagrams_read`, `chain_diagrams_add` | new (the AI's copy is AI-made and unreviewed) |
| Chain diagrams | New chain chooser (Blank diagram, Start from a demo, Start from a template, Simple step list) and opening a demo from the Demos list (`flows.create_from_demo`: copies it into the user's chains as "Demo copy - review", unreviewed like an import) | - | - | operator only (UI; an AI uses `chain_templates` + `chain_create` instead) |
| Chain history | Run History: list with filters (chain, status, trigger, dates, text), one run with its node timeline, the structured log | `chain_runs_list`, `chain_run_get`, `chain_run_log` | `chain_history_read` | new (after S31; output redacted) |
| Chain history | Export chains and runs as a versioned bundle | `chain_history_export` | `chain_history_read` | new (after S31; redacted, 4 MB cap) |
| Chain history | Import a bundle (chains come in AI-made and unreviewed; name and run id collisions: rename, skip or replace) | `chain_history_import` | `chain_history_add` (Ask) | new (after S31) |
| Chain history | Delete one run, several, a chain's whole history or everything | `chain_runs_delete` | `chain_history_delete` (Deny) | new (after S31; a chain's history or everything always asks) |
| Chain history | Export or import bundles as files, clear from the UI | - | - | operator only (file dialogs) |
| Projects | List, read, overview (targets, reports with findings by severity, open tasks, notes, sessions, Loot and evidence counts), timeline, runs, which projects hold an item, archived list | `projects_list`, `projects_get`, `project_overview`, `project_timeline`, `project_runs`, `projects_of_item`, `projects_archived_list` | `projects_read` | new (3.0.0; run commands need Terminal > Read) |
| Projects | Create with target links | `projects_create` | `projects_add` | new (3.0.0) |
| Projects | Edit fields and contacts, link and unlink items, tasks, timeline entries, archive and unarchive | `projects_update`, `project_link`, `project_unlink`, `project_task_add`, `project_task_update`, `project_event_add`, `projects_archive`, `projects_unarchive` | `projects_edit` | new (3.0.0; Before and After plan, a report move always asks) |
| Projects | Delete a project (to the Recycle Bin, linked items stay) or a task | `projects_delete`, `project_task_delete` | `projects_delete` (Deny) | new (3.0.0) |
| Projects | Bind a terminal tab, export and import `.loyaproject` files, purge from the Recycle Bin | - | - | operator only (terminal binding and files) |
| Terminal | Sessions, read output, queue a command, status, interrupt | `terminal_*` | `terminal_read/run/kill` (shell, Deny) | yes |
| Terminal | Job history and job output (redacted) | `terminal_jobs_list`, `terminal_job_get` | `terminal_read` (Deny) | new |
| Terminal | Session tags (Local, Lab, Client), done notifications, live cast into a profile and its Undo (dev/v4) | - | - | operator only (`terminal.session_tag`, `done_notify_*`, `cast_*`) |
| SSH connections | Saved connections, connect, test, prefill from a profile (dev/v4) | - | - | operator only (secrets in the OS keyring, scope check before connect; no MCP tool) |
| Templates | The import format for notes, commands, profiles (`loya-profiles` v2 with a field guide from the catalog) or element settings as a prompt | `ai_prompt_template` | `templates_read` | yes |
| Tags | List / rename / merge / delete | `tags_*` | `tags_*` | yes |
| Recycle Bin | List / restore / purge | `recycle_*` | `recycle_*` | yes |
| Settings | Read the non-secret settings | `settings_get` | `settings_read` | yes |
| Settings | Any write | - | - | operator only (no safe write is scoped yet) |
| Team chat | Overview only: on or off, listening, paired device count, each room's name, kind, project uid, member count, unread count and last activity time, pending share counts per kind. No message text, share labels, file names, addresses or fingerprints | `teamchat_summary` | `teamchat_read` (Deny, sensitive; the Full preset gives Ask at most) | summary only, by design (3.0.0) |
| Team chat | Read or send messages, shares, files, pairing, settings, panic | - | - | operator only (teammate text is untrusted input; secrets typed in chat never reach a model) |
| Security | Audit log (redacted) | `audit_log_read` | `audit_read` (Deny, sensitive) | new |
| Security | Password, lock, encryption, AI Roles, keys, backups, updates, import/export | - | - | operator only (security boundary) |
| Security | Auto approve AI actions and Also approve deletes (dev/v4) | - | - | operator only (`ai.auto_approve`, `ai.set_auto_approve`; audited, never in Export my work) |

## MCP prompts
- `loya-note-from-output`: turns pasted tool output into a structured LOYA note.
- `loya-finding-from-cve`: adds a finding from a CVE and tailors it to the engagement.

## Every tool with its permission and default

The Default column is the out-of-the-box level for a fresh install. A preset or the operator can change it.

| Tool | Permission key | Entity > Action | Default | Added in S31 |
|---|---|---|---|---|
| `chains_list` | `chains_read` | Action Chains > Read | Allow |  |
| `schedules_list` | `chains_read` | Action Chains > Read | Allow |  |
| `chains_run` | `chains_run` | Action Chains > Run | Deny |  |
| `chains_status` | `chains_read` | Action Chains > Read | Allow |  |
| `app_context` | `app_read` | App > Read | Allow | yes |
| `app_search` | `app_read` | App > Read | Allow | yes |
| `dashboard_stats` | `app_read` | App > Read | Allow | yes |
| `workspace_health` | `app_read` | App > Read | Allow |  |
| `audit_log_read` | `audit_read` | Audit Log > Read | Deny | yes |
| `cve_feed` | `cve_read` | CVE Intel > Read | Allow | yes |
| `cve_lookup` | `cve_read` | CVE Intel > Read | Allow |  |
| `cve_search` | `cve_read` | CVE Intel > Read | Allow | yes |
| `chain_connect` | `chain_diagrams_edit` | Chain Diagrams > Edit | Allow |  |
| `chain_create` | `chain_diagrams_add` | Chain Diagrams > Add | Allow |  |
| `chain_from_history` | `chain_diagrams_add` | Chain Diagrams > Add | Allow |  |
| `chain_dry_run` | `chain_diagrams_read` | Chain Diagrams > Read | Allow |  |
| `chain_get` | `chain_diagrams_read` | Chain Diagrams > Read | Allow |  |
| `chain_node_add` | `chain_diagrams_edit` | Chain Diagrams > Edit | Allow |  |
| `chain_node_delete` | `chain_diagrams_edit` | Chain Diagrams > Edit | Allow |  |
| `chain_node_set` | `chain_diagrams_edit` | Chain Diagrams > Edit | Allow |  |
| `chain_node_types` | `chain_diagrams_read` | Chain Diagrams > Read | Allow |  |
| `chain_run` | `chain_diagrams_run` | Chain Diagrams > Run | Deny |  |
| `chain_run_output` | `chain_diagrams_read` | Chain Diagrams > Read | Allow |  |
| `chain_run_status` | `chain_diagrams_read` | Chain Diagrams > Read | Allow |  |
| `chain_run_stop` | `chain_diagrams_run` | Chain Diagrams > Run | Deny |  |
| `chain_templates` | `chain_diagrams_read` | Chain Diagrams > Read | Allow |  |
| `chain_update` | `chain_diagrams_edit` | Chain Diagrams > Edit | Allow |  |
| `chain_validate` | `chain_diagrams_read` | Chain Diagrams > Read | Allow |  |
| `chain_history_export` | `chain_history_read` | Chain History > Read | Allow |  |
| `chain_history_import` | `chain_history_add` | Chain History > Add | Ask |  |
| `chain_run_get` | `chain_history_read` | Chain History > Read | Allow |  |
| `chain_run_log` | `chain_history_read` | Chain History > Read | Allow |  |
| `chain_runs_delete` | `chain_history_delete` | Chain History > Delete | Deny |  |
| `chain_runs_list` | `chain_history_read` | Chain History > Read | Allow |  |
| `command_elements` | `commands_read` | Commands > Read | Allow |  |
| `command_elements_mark` | `commands_read` | Commands > Read | Allow |  |
| `command_elements_save` | `commands_edit` | Commands > Edit | Allow |  |
| `command_runs` | `commands_read` | Commands > Read | Allow | yes |
| `commands_create` | `commands_add` | Commands > Add | Allow |  |
| `commands_delete` | `commands_delete` | Commands > Delete | Deny |  |
| `commands_history` | `commands_read` | Commands > Read | Allow | yes |
| `commands_list` | `commands_read` | Commands > Read | Allow |  |
| `commands_update` | `commands_edit` | Commands > Edit | Allow |  |
| `notes_append` | `notes_edit` | Notes > Edit | Allow |  |
| `notes_attachment_add` | `notes_edit` | Notes > Edit | Allow | yes |
| `notes_command_block_html` | `notes_read` | Notes > Read | Allow |  |
| `notes_create` | `notes_add` | Notes > Add | Allow |  |
| `notes_delete` | `notes_delete` | Notes > Delete | Deny |  |
| `notes_get` | `notes_read` | Notes > Read | Allow |  |
| `notes_group_create` | `notes_add` | Notes > Add | Allow | yes |
| `notes_group_rename` | `notes_edit` | Notes > Edit | Allow | yes |
| `notes_group_delete` | `notes_delete` | Notes > Delete | Deny |  |
| `notes_groups` | `notes_read` | Notes > Read | Allow | yes |
| `notes_groups_reorder` | `notes_edit` | Notes > Edit | Allow |  |
| `notes_reorder` | `notes_edit` | Notes > Edit | Allow |  |
| `notes_index_add` | `notes_edit` | Notes > Edit | Allow |  |
| `notes_index_create` | `notes_add` | Notes > Add | Allow |  |
| `notes_list` | `notes_read` | Notes > Read | Allow |  |
| `notes_move` | `notes_edit` | Notes > Edit | Allow | yes |
| `notes_pin` | `notes_edit` | Notes > Edit | Allow | yes |
| `notes_restore_version` | `notes_edit` | Notes > Edit | Allow | yes |
| `notes_search` | `notes_read` | Notes > Read | Allow | yes |
| `notes_update` | `notes_edit` | Notes > Edit | Allow |  |
| `notes_version_diff` | `notes_read` | Notes > Read | Allow | yes |
| `notes_versions` | `notes_read` | Notes > Read | Allow | yes |
| `parameter_add` | `parameter_add` | Parameter > Add | Allow |  |
| `parameter_list` | `parameter_read` | Parameter > Read | Allow |  |
| `parameter_match` | `parameter_read` | Parameter > Read | Allow |  |
| `parameter_remove` | `parameter_delete` | Parameter > Delete | Deny |  |
| `parameter_update` | `parameter_edit` | Parameter > Edit | Allow |  |
| `quickrun_favorite_set` | `quickrun_edit` | Quick Run > Edit | Ask | yes |
| `quickrun_favorites` | `quickrun_read` | Quick Run > Read | Allow | yes |
| `quickrun_list` | `quickrun_read` | Quick Run > Read | Allow |  |
| `quickrun_run` | `quickrun_run` | Quick Run > Run | Deny |  |
| `recycle_list` | `recycle_read` | Recycle Bin > Read | Allow |  |
| `recycle_purge` | `recycle_delete` | Recycle Bin > Delete | Deny |  |
| `recycle_restore` | `recycle_restore` | Recycle Bin > Restore | Allow |  |
| `evidence_get` | `reports_read` | Reports > Read | Allow |  |
| `evidence_manifest_preview` | `reports_read` | Reports > Read | Allow |  |
| `evidence_manifest_list` | `reports_read` | Reports > Read | Allow |  |
| `evidence_manifest_verify` | `reports_read` | Reports > Read | Allow |  |
| `evidence_list` | `reports_read` | Reports > Read | Allow |  |
| `finding_targets_set` | `reports_edit` | Reports > Edit | Allow | yes |
| `findings_add` | `reports_add` | Reports > Add | Allow |  |
| `findings_add_from_cve` | `reports_add` | Reports > Add | Allow | yes |
| `findings_add_from_library` | `reports_add` | Reports > Add | Allow | yes |
| `findings_delete` | `reports_delete` | Reports > Delete | Deny |  |
| `findings_library_add` | `reports_add` | Reports > Add | Allow | yes |
| `findings_library_search` | `reports_read` | Reports > Read | Allow |  |
| `findings_list` | `reports_read` | Reports > Read | Allow |  |
| `findings_update` | `reports_edit` | Reports > Edit | Allow |  |
| `report_evidence_add_image` | `reports_add` | Reports > Add | Allow | yes |
| `report_evidence_add_text` | `reports_add` | Reports > Add | Allow | yes |
| `report_export` | `reports_read` | Reports > Read | Allow |  |
| `report_schedule_get` | `reports_read` | Reports > Read | Allow | yes |
| `report_schedule_set` | `reports_edit` | Reports > Edit | Allow | yes |
| `report_section_add` | `reports_add` | Reports > Add | Allow |  |
| `report_section_update` | `reports_edit` | Reports > Edit | Allow |  |
| `report_target_link` | `reports_add` | Reports > Add | Allow | yes |
| `report_target_unlink` | `reports_edit` | Reports > Edit | Allow | yes |
| `report_target_update` | `reports_edit` | Reports > Edit | Allow | yes |
| `report_targets_available` | `reports_read` | Reports > Read | Allow | yes |
| `report_targets_list` | `reports_read` | Reports > Read | Allow | yes |
| `report_targets_reorder` | `reports_edit` | Reports > Edit | Allow | yes |
| `report_template_get` | `reports_read` | Reports > Read | Allow | yes |
| `report_templates_list` | `reports_read` | Reports > Read | Allow |  |
| `report_version_create` | `reports_edit` | Reports > Edit | Allow | yes |
| `report_version_restore` | `reports_edit` | Reports > Edit | Allow | yes |
| `report_versions_list` | `reports_read` | Reports > Read | Allow | yes |
| `reports_create` | `reports_add` | Reports > Add | Allow |  |
| `reports_deadlines` | `reports_read` | Reports > Read | Allow | yes |
| `reports_delete` | `reports_delete` | Reports > Delete | Deny |  |
| `reports_get` | `reports_read` | Reports > Read | Allow |  |
| `reports_list` | `reports_read` | Reports > Read | Allow |  |
| `reports_stats` | `reports_read` | Reports > Read | Allow | yes |
| `reports_update` | `reports_edit` | Reports > Edit | Allow |  |
| `settings_get` | `settings_read` | Settings > Read | Allow |  |
| `tags_list` | `tags_read` | Tags > Read | Allow |  |
| `tags_items` | `tags_read` | Tags > Read | Allow |  |
| `tags_set` | `tags_edit` | Tags > Edit | Allow |  |
| `target_profile_create` | `targets_add` | Targets > Add | Allow | yes |
| `target_profile_switch` | `targets_edit` | Targets > Edit | Allow | yes |
| `target_profiles_list` | `targets_read` | Targets > Read | Allow | yes |
| `targets_add` | `targets_add` | Targets > Add | Allow |  |
| `loot_add` | `targets_edit` | Targets > Edit | Allow |  |
| `loot_list` | `targets_read` | Targets > Read | Allow |  |
| `loot_reuse_matrix` | `loot_read` | Loot > Read | Allow |  |
| `loot_check_add` | `loot_add` | Loot > Add | Allow |  |
| `graph_paths` | `targets_read` | Targets > Read | Allow |  |
| `scope_get` | `targets_read` | Targets > Read | Allow |  |
| `scope_check` | `targets_read` | Targets > Read | Allow |  |
| `targets_import_scan` | `targets_edit` | Targets > Edit | Allow |  |
| `targets_list` | `targets_read` | Targets > Read | Allow |  |
| `targets_live_get` | `targets_read` | Targets > Read | Allow | yes |
| `targets_remove` | `targets_delete` | Targets > Delete | Deny |  |
| `targets_secret_values` | `targets_secrets` | Targets > Secrets | Deny | yes |
| `targets_set_engagement_status` | `targets_edit` | Targets > Edit | Allow | yes |
| `targets_set_live` | `targets_edit` | Targets > Edit | Allow | yes |
| `targets_update` | `targets_edit` | Targets > Edit | Allow |  |
| `teamchat_summary` | `teamchat_read` | Team chat > Read | Deny |  |
| `ai_prompt_template` | `templates_read` | Templates > Read | Allow |  |
| `terminal_job_get` | `terminal_read` | Terminal > Read | Deny | yes |
| `terminal_jobs_list` | `terminal_read` | Terminal > Read | Deny | yes |
| `terminal_kill` | `terminal_kill` | Terminal > Kill | Deny |  |
| `terminal_list_sessions` | `terminal_read` | Terminal > Read | Deny |  |
| `terminal_read` | `terminal_read` | Terminal > Read | Deny |  |
| `terminal_history_list` | `terminal_read` | Terminal > Read | Deny |  |
| `terminal_run` | `terminal_run` | Terminal > Run | Deny |  |
| `terminal_run_status` | `terminal_read` | Terminal > Read | Deny |  |
| `notes_archive` | `notes_edit` | Notes > Edit | Allow |  |
| `notes_unarchive` | `notes_edit` | Notes > Edit | Allow |  |
| `notes_archived_list` | `notes_read` | Notes > Read | Allow |  |
| `commands_archive` | `commands_edit` | Commands > Edit | Allow |  |
| `commands_unarchive` | `commands_edit` | Commands > Edit | Allow |  |
| `commands_archived_list` | `commands_read` | Commands > Read | Allow |  |
| `reports_archive` | `reports_edit` | Reports > Edit | Allow |  |
| `reports_unarchive` | `reports_edit` | Reports > Edit | Allow |  |
| `reports_archived_list` | `reports_read` | Reports > Read | Allow |  |
| `targets_archive` | `targets_edit` | Targets > Edit | Allow |  |
| `targets_unarchive` | `targets_edit` | Targets > Edit | Allow |  |
| `targets_archived_list` | `targets_read` | Targets > Read | Allow |  |
| `chains_archive` | `chain_diagrams_edit` | Chain Diagrams > Edit | Allow |  |
| `chains_unarchive` | `chain_diagrams_edit` | Chain Diagrams > Edit | Allow |  |
| `chains_archived_list` | `chains_read` | Action Chains > Read | Allow |  |
| `profile_catalog` | `targets_read` | Targets > Read | Allow |  |
| `profile_get` | `targets_read` | Targets > Read | Allow |  |
| `osint_summary` | `targets_read` | Targets > Read | Allow |  |
| `osint_entities` | `osint_read` | OSINT > Read | Deny |  |
| `osint_entity` | `osint_read` | OSINT > Read | Deny |  |
| `osint_timeline` | `osint_read` | OSINT > Read | Deny |  |
| `osint_graph` | `osint_read` | OSINT > Read | Deny |  |
| `osint_paths` | `osint_read` | OSINT > Read | Deny |  |
| `osint_held_list` | `osint_read` | OSINT > Read | Deny |  |
| `osint_quick_add` | `osint_write` | OSINT > Edit | Deny |  |
| `osint_link_add` | `osint_write` | OSINT > Edit | Deny |  |
| `osint_review_decide` | `osint_write` | OSINT > Edit | Deny |  |
| `osint_ingest` | `osint_write` | OSINT > Edit | Deny |  |
| `profile_run_candidates` | `targets_read` | Targets > Read | Allow |  |
| `profile_import_detail` | `targets_read` | Targets > Read | Allow |  |
| `profile_create` | `targets_add` | Targets > Add | Allow |  |
| `profile_values_add` | `targets_edit` | Targets > Edit | Allow |  |
| `profile_record_upsert` | `targets_edit` | Targets > Edit | Allow |  |
| `profile_ports_set` | `targets_edit` | Targets > Edit | Allow |  |
| `profile_set_default` | `targets_edit` | Targets > Edit | Allow |  |
| `profile_ingest` | `targets_edit` | Targets > Edit | Allow |  |
| `profile_import_undo` | `targets_edit` | Targets > Edit | Allow |  |
| `profile_values_remove` | `targets_delete` | Targets > Delete | Deny |  |
| `profile_record_remove` | `targets_delete` | Targets > Delete | Deny |  |
| `profile_ports_remove` | `targets_delete` | Targets > Delete | Deny |  |
| `element_config_get` | `parameter_read` | Parameter > Read | Allow |  |
| `element_config_set` | `parameter_edit` | Parameter > Edit | Allow |  |
| `element_config_reset` | `parameter_edit` | Parameter > Edit | Allow |  |
| `projects_list` | `projects_read` | Projects > Read | Allow |  |
| `projects_get` | `projects_read` | Projects > Read | Allow |  |
| `project_overview` | `projects_read` | Projects > Read | Allow |  |
| `project_closeout_status` | `projects_read` | Projects > Read | Allow |  |
| `monitor_changes` | `projects_read` | Projects > Read | Allow |  |
| `knowledge_search` | `knowledge_read` | Knowledge > Read | Allow |  |
| `project_timeline` | `projects_read` | Projects > Read | Allow |  |
| `project_runs` | `projects_read` | Projects > Read | Allow |  |
| `projects_of_item` | `projects_read` | Projects > Read | Allow |  |
| `projects_archived_list` | `projects_read` | Projects > Read | Allow |  |
| `projects_create` | `projects_add` | Projects > Add | Allow |  |
| `projects_update` | `projects_edit` | Projects > Edit | Allow |  |
| `project_link` | `projects_edit` | Projects > Edit | Allow |  |
| `project_unlink` | `projects_edit` | Projects > Edit | Allow |  |
| `project_task_add` | `projects_edit` | Projects > Edit | Allow |  |
| `project_task_update` | `projects_edit` | Projects > Edit | Allow |  |
| `project_event_add` | `projects_edit` | Projects > Edit | Allow |  |
| `projects_archive` | `projects_edit` | Projects > Edit | Allow |  |
| `projects_unarchive` | `projects_edit` | Projects > Edit | Allow |  |
| `projects_delete` | `projects_delete` | Projects > Delete | Deny |  |
| `project_task_delete` | `projects_delete` | Projects > Delete | Deny |  |
| `project_activity` | `projects_read` | Projects > Read | Allow |  |
| `project_time_summary` | `projects_read` | Projects > Read | Allow |  |
| `project_elements_list` | `projects_read` | Projects > Read | Allow |  |
| `project_task_templates_list` | `projects_read` | Projects > Read | Allow |  |
| `project_element_set` | `projects_edit` | Projects > Edit | Allow |  |
| `project_task_template_apply` | `projects_edit` | Projects > Edit | Allow |  |
| `my_tasks_list` | `projects_read` | Projects > Read | Allow |  |
| `purple_runs_list` | `projects_read` | Projects > Read | Allow |  |
| `purple_run_record` | `projects_edit` | Projects > Edit | Allow |  |
| `plugins_list` | `plugins_read` | Plugins > Read | Allow |  |
| `physical_maps_list` | `physical_read` | Physical maps > Read | Deny |  |
| `physical_map_get` | `physical_read` | Physical maps > Read | Deny |  |
| `physical_map_create` | `physical_add` | Physical maps > Add | Deny | Ask once Physical maps > Read is allowed |
| `physical_items_add` | `physical_add` | Physical maps > Add | Deny | Ask once Physical maps > Read is allowed |
| `physical_item_update` | `physical_edit` | Physical maps > Edit | Deny | Ask once Physical maps > Read is allowed |
## Security behaviour (v2.0.0)
How the server behaves after the v2.0.0 security sessions (V06 to V15). The findings, fixes and regression tests are indexed in [SECURITY-AUDIT.md](SECURITY-AUDIT.md#v200-findings-index-v15-2026-11-28). `tests/test_security_v15.py` checks that this table lists every tool of `tools/list` with the permission key and default the code uses, and that the last total above matches.
- **Tokens and sessions** (SA-120 to SA-124): every request needs a bearer token. A session id is bound to the token that opened it, so another client's token gets 404. The `Authorization` header never reaches a tool. Host and Origin must be localhost names with a numeric port. At most 100 headers, 16 KiB of headers and 4 MiB of body.
- **Session grants per owner** (SA-185): "Allow for this session" covers only the client that was asked: the chat session of an external agent, the connection of a connected CLI, or the in-app AI. Every other client still gets the prompt.
- **Approvals** (SA-123, SA-182 to SA-184): a cancel denies that call's pending prompt. A prompt shows every command line in full (up to 20000 characters). A chain run is planned again after the approval and refused when the diagram, the target or the resolved commands changed. A target value with shell syntax, a control character or a leading `-` always sends the run to the operator.
- **Links and placement** (2.0.1): a link in AI content is resolved by the server from a name or an id to LOYA's own note link token, so it can carry no URL, script or event handler, and the saved content goes through the note sanitiser as before. Only live notes and live categories are matched: an archived note is reported like a missing one, `notes_get` shows a link to it as a missing link, and an archived target cannot be indexed. Candidates of an ambiguous name are listed only when Notes > Read is Allow. Categories are matched only when the Read permission of that area is not Deny. Text in double brackets becomes a link only when it names a live note or reads like a note name, and only in a sentence: code, shell tests, POSIX classes, arrays and Lua strings stay byte for byte and are listed in `not_links`, the same in HTML, Markdown and the index intro. `notes_update` and `notes_append` never convert bracket text or link markup the note already holds. A pending link in another note is rewritten to the new note id only when Notes > Edit is Allow (a session grant is not enough); otherwise it works by name. That rewrite keeps the date, the versions and the folds of the note, skips archived notes and a locked app, and makes an AI Futures approval of that note pending again.
- **Deleting a category** (2.0.1): `notes_group_delete` matches the exact name of a category the AI can see, plans the delete, and asks with force_ask when it is not empty. The prompt shows the counts first (archived and pinned included), then the category and up to three note names, each on one line, without control or direction characters, quoted and at most 40 characters. After the approval the lock and the permission are checked again, the confirmation word is sent by the server (the tool has no parameter for it) and the plan token refuses the call when the category changed while it waited.
- **Element marks** (2.0.1): a mark in a command comes from the operator or from an explicit write of the AI, never from a filled value (values are not parsed again) and never from a note or output the AI only read. A mark stays only in the same block (the same id, or the same title and text) and between unchanged text; every other mark that goes or comes through an AI edit is in `marks_changed`. `{!!word}` and `{!=word}` are the operator's text and never become a mark through an AI edit. Which commands an AI changed a mark of is kept per command in `ai_command_review.json` (row ids and hashes keyed with a random value of this installation; inside the encrypted database when encryption at rest is on), written before the command is saved: a save that cannot record it is refused. The next Quick Run or Action Chain run by an AI with that command, or with a copy of it, asks the operator, whatever the level or the session grants say, until the operator approved a run of it or saved that command in LOYA. A chain diagram becomes unreviewed like after any AI edit. Approvals of runs and the audit log show the text that is sent; values of secret elements stay masked, forced ones too.
- **Approvals of changes** (2.0.1): `commands_update`, `notes_update`, `notes_append`, `chain_update`, `chain_node_set`, `report_section_update`, `findings_update` and `command_elements_save` build the text they would save first and show it whole as Before and After (for a command block also the notes that change). Control and format characters are shown as escapes, image data as its length. After the answer the lock and the permission are checked again, in every tool, and these tools build the text again: when it is not the same, nothing is saved. A change too long to be shown whole (a million characters) is refused while the permission is Ask.
- **In-app chat loop** (2.0.1): at most 16 rounds per message. Stop ends the message before the next round, the next tool call or the next streamed line, and denies its pending approval. The loop also stops when LOYA is locked and when the AI repeats the same failing call.
- **Edit tools cannot create** (SA-180): `notes_update` and `targets_update` refuse an id that does not exist or a target of another workspace.
- **Profiles and values** (3.0.0): direct values of secret elements and values under secret-looking names are masked in every tool result (`targets_list`, `targets_add`, `targets_update`, `profile_get`, `profile_run_candidates`, `quickrun_list`, `element_config_get`) and in approvals and the audit log; they are used only by ref. Loot stays the only store of real credentials and is read only through `loot_list reveal=true`. A run that names a value not on the profile always asks the operator. An error that lists candidates shows secrets only as a ref and a label.
- **Workspace secret scrubber** (3.0.0): every tool result and every error message passes through one scrubber that knows every secret the active workspace holds: Loot secrets, direct values and global choices of secret elements on every profile (any element name, live or not), values under secret-looking names and the live map. The set is capped at 5000 values and cached by the workspace file signatures, the element settings and a Loot fingerprint. Secrets of 3 characters and more are replaced inside any text; shorter ones are masked when a whole field holds exactly that value. Only `targets_secret_values` and `loot_list reveal=true` (Targets > Secrets) skip it. `command_runs` also hides the values its stored snapshot holds under secret names and passes text and snapshot through the scrubber. `element_config_set` and `element_config_reset` refuse to take an element away from the secret type: only the operator does that in the app. The approvals of `profile_create` and `profile_ingest` list the first 50 values with their path (secret element values masked, long values cut at 200 characters).
- **Terminal queue owners and expiry** (SA-186): a queued `terminal_run` or `quickrun_run` request records its caller and the prompt says "Requested by ...". Only that caller can read it through `terminal_run_status`. Revoking the client's token (an agent run that ends) denies its queued requests, and a request nobody answers expires after 15 minutes.
- **Chain files and SSRF** (SA-181, SA-189): file nodes refuse `Data/`, `Backups/`, UNC, device and stream paths and names that end in a space or a dot. The HTTP node refuses a redirect to a loopback, private, link-local, reserved, multicast or cloud metadata address, checks the address it really connects to (so a DNS change is caught), gives a host taken from a run value no loopback exception, and drops credential headers when a redirect leaves the origin. An AI run of a chain with an HTTP, file, script or sub-chain node always asks. Command and script nodes can still reach any address and file nodes can write outside `Data/` and `Backups/` (SA-309).
- **Data framing** (SA-240, SA-243 to SA-245): workspace text and tool results are data. The in-app AI system prompt, the MCP server instructions, the `loya-note-from-output` prompt and attached context keep workspace text inside one `<loya-data>` section that the content cannot close (`loya-data` inside the data becomes `loya_data`). No tool description and no server instruction holds user text.
- **Element names in prompts** (SA-241): only short plain element names (at most 40 characters, at most three words of letters, digits, `_`, `.` and `-`) are listed in agent prompts, inside a `loya-data` section. The rest are counted and left to `parameter_list`.
- **Codex instructions** (SA-242): a new Codex thread starts with the LOYA rules.
- **Destructive commands** (SA-246, SA-247): 25 more forms (`rmdir /s`, `rd /s`, `find -delete`, `xargs rm`, `shred`, `wipefs`, `diskpart`, `Format-Volume`, `vssadmin delete shadows`, writes to block devices and others) always go to the operator, in Python and in `flow-rules.js`, and the check runs in linear time. It is a deny list, so an unknown form is not caught (SA-310): Terminal > Run stays Ask by default.
- **Secrets** (SA-210 to SA-213): with encryption at rest on, the in-app AI key is kept in the encrypted `Secrets` table. Stored terminal jobs mask typed passwords and a masked job is never rerun without the secret. Redaction runs in linear time. The SDK logs at WARNING and leaves the root logger alone.
- **Limits** (SA-214, SA-215): at most 256 sessions (503 beyond), a 1800 s idle timeout, and at most 8 running tool calls per client id, so two windows of one connected CLI share the 8 (SA-305). A cancelled call keeps its slot until its thread really ends (SA-308).
- **Agent install** (SA-216): the consented `claude-agent-sdk` install runs with a constraints file built from the `Requirements.json` pins.
- **Process rights** (SA-302): a start with Administrator or root rights is reported as a startup warning in the launcher and the log, because the MCP server and every agent inherit those rights.
