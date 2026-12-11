---
name: loya-projects
description: Work with LOYA projects, one per client engagement - find the project the operator means, read its overview and timeline, link profiles, reports, notes, chains and evidence to it, keep its tasks, and build its report. Use when a request names a client, an engagement or a project.
---
<!-- loya-skill-version: 3 -->
# Projects in LOYA
A project is one client engagement inside the active workspace. It links profiles (targets), reports, notes, chains, saved terminal sessions and evidence without moving them: every item stays in its own tab, and archiving or deleting a project never touches a linked item.
## Find the project
- `app_context` shows the project open on the Projects page and the project the active terminal tab is bound to. When the operator says "this project" or "this engagement", that is the one.
- Otherwise `app_search` with the client or project name, or `projects_list`. Only the active workspace's projects can be read or changed; `projects_list` counts the ones in other workspaces, and only the operator switches workspace.
## Read it
- `projects_get`: fields (client, code, status, dates, scope reminder, contacts, default target and report) and links as kind, ref, label and state.
- `project_overview`: linked profiles with their engagement status, reports with findings by severity, open tasks, notes, saved sessions, Loot and evidence counts and the latest runs.
- `project_timeline` and `project_runs`: what happened, newest first. Run commands show only when the operator allows Terminal > Read.
- `projects_of_item(kind, ref)`: which projects hold a profile, report, note, chain, session or evidence item.
- `monitor_changes(project_id)`: what changed since the last runs (new or closed ports, subdomains, OSINT values, diff results), personal values masked.
- `project_closeout_status(project_id)`: the close-out wizard of a done engagement: each step (cleanup, schedules, report, manifest, osint, archive) and the cleanup items still to do (accounts, services, uploads, scheduled tasks left on client systems). Remind the operator of open items; only the operator marks them or finishes the close-out.
- `evidence_manifest_preview(project_id)` shows what a signed evidence manifest of the project would hold, `evidence_manifest_list` the manifests already signed and `evidence_manifest_verify(manifest_id)` whether the evidence still matches one. Only the operator signs and exports one.
- A link gives you a reference, not the item: read the item with its own tools (`profile_get`, `reports_get`, `notes_get`), which need their own permissions.
## Change it
- `projects_create(name, client, code, status, start_date, end_date, scope_note)` with the target ids of the profiles to link; the first becomes the default target.
- `projects_update(project_id, patch, revision)`: read the project first and send its revision. A conflict means it changed elsewhere: read it again.
- `project_link(project_id, items)` and `project_unlink(project_id, kind, ref)` for profiles, reports, notes, chains, sessions and evidence. Moving a report from another project always asks the operator.
- Tasks: `project_task_add`, `project_task_update`. Timeline entries: `project_event_add` with kind milestone or entry. Your entries are marked as written by the AI.
- `projects_archive` / `projects_unarchive`. Deleting a project or a task needs Projects > Delete, which is off by default.
- Task templates: `project_task_templates_list` shows the built in and saved checklists (external, internal, web, Active Directory, wireless, retest) by phase; `project_task_template_apply(project_id, template_id, task_ids)` adds their tasks and skips the ones already applied.
- Element values per project: `project_elements_list` reads them with secret values masked; `project_element_set(project_id, name, value)` sets a value for one element, for example a User Agent per client. Secret elements are refused: the operator sets those.
- Time and activity: `project_time_summary` gives the hours per day and week, `project_activity(project_id, since, until)` the runs, chains, evidence, scope overrides and schedule runs in time order. Commands show with their placeholders.
## Reports and evidence for a project
- `reports_create(title, template_id, project_id)` makes a project report in one call; pass the target ids of the profiles in scope and `fill_from` with one of them to fill client, scope and dates (see `loya-reporting`).
- `report_evidence_add_text` and `report_evidence_add_image` take `project_id`, so the evidence shows on the project's timeline.
## Terminal tabs and runs
- The operator binds a terminal tab to a project. Commands and chains run in that tab fill from the project's target, and their runs and evidence carry the project. You cannot bind a tab.
- `terminal_run`, `quickrun_run`, `chains_run` and `chain_run` take an optional `project_uid` (from `projects_get`): the run then uses the project's scope and element values and carries the project. The project must be in the active workspace and not archived.
- Scope: `scope_get` reads the project's scope rules and test windows, `scope_check(command, project_id)` tells which hosts of a command are in scope. Call it before a run. A run against out of scope hosts or outside the test window always asks the operator, and with block enforcement it is refused. You can never change scope or override a warning.
- The scope reminder (`scope_note`) is shown on bound tabs. Stay inside it; when a request goes beyond it, ask the operator first.
## Only the operator
Binding terminal tabs, exporting and importing project files, purging projects from the Recycle Bin, switching workspace, moving a project to another workspace, the timer, scope rules and overrides, schedules, team sync, the pivot profile, the close-out wizard, OSINT authorizations and erase, and the findings board have no tool.
