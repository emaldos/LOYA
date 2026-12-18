# AI Futures data sources
Every place LOYA NG keeps data, and whether AI Futures (Settings > Import & Export > AI Futures) may turn it into dataset records. The code twin of this page is the source registry in [`Cores/Services/ai_futures/registry.py`](../Cores/Services/ai_futures/registry.py); `tests/test_ai_futures_registry.py` fails when the two disagree, when a new table appears without a decision, or when a readable table gets a column nobody decided on. Interfaces, ids, hashes and session ownership are in [AI-FUTURES-CONTRACTS.md](AI-FUTURES-CONTRACTS.md).
## Decisions
| Decision | Meaning |
|---|---|
| eligible | Offered in the source picker by default. Records still go through classification, secret removal, sanitization and pseudonyms (S29), and need a dataset approval tied to their source hash. A whole source can be approved in one step. |
| review | Off by default. Read only when the user selects the source and confirms review (`include_review`). Every record is approved on its own and starts as `pending`. |
| excluded | Never read by any adapter, preview, log or temporary file. `registry.require_readable` raises. |
Anything that is not listed here is excluded: `registry.decision(key)` returns an unregistered, excluded entry for every unknown key, so a new table, JSON store, file or folder stays out until someone classifies it here and in the registry.
## Counts
176 registered sources: 18 eligible, 20 review, 138 excluded.
## Source keys
| Prefix | What it names |
|---|---|
| `db:` | A table of the main database `Data/Note_LOYA_V1.db`, read through `common_db.connection()` so SQLCipher works |
| `cveindex:` | A table of the plain public CVE index `Data/cve_index/cve_index.sqlite`, read through `cve_index` |
| `doc:` | A JSON store under `Data/`, read through `doc_store.read_json` (plain file, or an `AppDocs` row with encryption at rest) |
| `derived:` | Part of a JSON store that is safe on its own (`<doc>#<part>`), read through the same store |
| `file:` and `dir:` | Files and folders under `Data/`; a file inside a listed folder takes the folder's decision |
| `external:` | Runtime folders and files outside `Data/` |
| `asset:` | Data shipped under `Assets/` |
| `builtin:` | Content defined in code (`module.CONSTANT`) |
| `settings:` and `keyring` | Parts of `settings.json` and the OS keyring |
## Field rules
Readable sources carry a field allow list (`allowed_fields`), the fields that only feed pseudonyms (`pseudonymized_fields`) and the fields that were looked at and refused (`denied_fields`). `registry.project(key, row)` keeps only the allow list, parses JSON columns that have nested paths (`data.cves`, `snapshot.findings[].title`) and drops everything else, including fields added later. The registry test checks that every column of every readable table is in exactly one of the three lists.
| Source | Kept | Never kept |
|---|---|---|
| `db:ReportFindings` | title, severity, CVSS vector and score, status, and the `data` keys cwe, owasp, references, description, impact, likelihood, steps, remediation, evidence links, tags, retest notes, source, cves (with EPSS and KEV), attack, and the retest keys retest_status, retest_date, retest_evidence, original_status, original_number, retest_of | `data.affected` (target names and values) |
| `db:Reports` | title, status, template, `meta.report_type`, `meta.methodology`, `meta.classification` | client, client contact, engagement, project code, rules of engagement, version, authors, reviewers, authorization reference, emergency contact, approved scope, project and profile snapshots, branding, options; `profile_id` only as pseudonym input |
| `db:ReportVersions` | the same report and finding fields inside `snapshot` | snapshot targets, meta client fields, branding, options, finding `affected` and `targets` |
| `db:ReportTargets`, `db:ReportFindingTargets`, `db:NoteTargets` | the link itself, as a `target:t-<16 hex>` pseudonym | target names, snapshots, element keys, allowed secret keys |
| `db:ReportEvidence` | kind command, text or image; title, command, exit code, content (redacted at capture), redaction count, notes, tags | recordings, session id, profile, target, working folder, project, job key, shell, session label |
| `db:CveRecords` | CVE id, record data, dates, severity, score, KEV, EPSS, source | search text, watchlist hits, read and notified flags, feed state, fetch time |
| `derived:...Targets.json#services` | port, protocol, service, version of each scanned service | target name, element values, status, engagement status, timestamps |
| `doc:ai_sessions/*.json` | title, timestamps, message role and content | provider, anything else in a message |
| `db:Notes`, `db:Commands`, `db:CommandsNotes`, `db:Playbooks`, `db:ChainGraphs`, `db:Reports` | rows that are not archived (the row filter skips a row with `archived_at` set) | `archived_at`, `archived_reason`, `last_used_at` |
## Inventory: main database
| Source key | Decision | Why | Record types | Licenses | Notes |
|---|---|---|---|---|---|
| `db:Notes` | eligible | Notes are the user's own cybersecurity knowledge. Text is sanitized for secrets, credential callouts and target values before preview. | note | user-content |  |
| `db:NotesHistory` | review | Older note revisions can hold text the user later removed on purpose, so they need explicit selection and review. | note_revision | user-content |  |
| `db:NoteTargets` | eligible | Explicit note to target links. Only the pseudonymous relationship is exported, never the target itself. |  | user-content | pseudonymized: profile_id, target_id; read with db:Notes; relationships only |
| `db:NoteOrder` | excluded | The order the user gave the notes of a group: interface state. |  |  |  |
| `db:NoteGroupOrder` | excluded | The order the user gave the note groups: interface state. |  |  |  |
| `db:Commands` | eligible | Commands kept inside notes, with their {Element} placeholders. Values typed into a command line are sanitized. | command | user-content |  |
| `db:CommandsNotes` | eligible | The command library: generic tool syntax with placeholders. | command | user-content |  |
| `db:CommandsHistory` | review | Older command revisions, only on explicit selection. | command_revision | user-content |  |
| `db:CommandsNotesHistory` | review | Older command library revisions, only on explicit selection. | command_revision | user-content |  |
| `db:CommandRuns` | excluded | Run log of commands with the target snapshot each run used. |  |  |  |
| `db:Playbooks` | review | Action chain names and callers. Exported only as declarative, non executable methodology after review. | chain | user-content |  |
| `db:PlaybookSteps` | review | The ordered steps of a linear chain, read with its chain. |  | user-content | read with db:Playbooks |
| `db:ChainGraphs` | review | Chain diagrams. Script and command nodes are reduced to declarative metadata, nothing is executed. |  | user-content | read with db:Playbooks |
| `db:ChainRuns` | excluded | Chain run history holds run variables, approvals, live targets and raw step output. |  |  |  |
| `db:ChainRunLogs` | excluded | Raw chain run logs and step output. |  |  |  |
| `db:ChainDiffBaselines` | excluded | Diff node baselines: copies of run output kept to compare the next run. |  |  |  |
| `db:OsintLinks` | excluded | OSINT personal data. |  |  |  |
| `db:OsintHistory` | excluded | OSINT personal data. |  |  |  |
| `db:OsintHeld` | excluded | OSINT personal data. |  |  |  |
| `db:OsintAuthorizations` | excluded | OSINT personal data. |  |  |  |
| `db:OsintNodes` | excluded | OSINT personal data. |  |  |  |
| `db:OsintSuggestions` | excluded | OSINT personal data. |  |  |  |
| `db:OsintThumbs` | excluded | OSINT personal data. |  |  |  |
| `db:ProjectBlueprints` | excluded | Project templates saved from engagements: checklist, chain links, report template choice and scope structure. |  |  |  |
| `db:ProjectLessons` | excluded | Internal lessons learned per engagement, never part of client reports. |  |  |  |
| `db:OsintLibraryPrefs` | excluded | OSINT library settings per target, such as the scan data switch. |  |  |  |
| `db:OsintLayers` | excluded | OSINT library layers: names and reference ids of OSINT personal data, positions and filters. |  |  |  |
| `db:OsintFolders` | excluded | OSINT library folders per target: names of folders around OSINT personal data. |  |  |  |
| `db:PhysicalThumbs` | excluded | Photo thumbnails of physical map items, may show people. |  |  |  |
| `db:PhysicalItems` | excluded | Pins, devices, cameras and other items of physical maps; may hold personal data. |  |  |  |
| `db:PhysicalFloors` | excluded | Floors of physical maps. |  |  |  |
| `db:PhysicalMaps` | excluded | Physical maps of authorized engagements: building and floor layouts, personal and physical security data. |  |  |  |
| `db:AdChecklistTicks` | excluded | AD checklist auto ticks with their import proof, per project. |  |  |  |
| `db:ReportWordTemplates` | excluded | Word report templates: .docx files with the owner's branding, not AI data. |  |  |  |
| `db:DataModelSteps` | excluded | Machine state: which data clean up steps ran on this install. |  |  |  |
| `db:PurpleRuns` | excluded | Purple team runs of a client engagement: commands and blue team notes. |  |  |  |
| `db:ProjectAssignments` | excluded | Task assignments between paired devices, device ids and delivery state. |  |  |  |
| `db:ProjectCloseout` | excluded | Engagement close-out progress per project. |  |  |  |
| `db:ProjectCloseoutItems` | excluded | Cleanup items left on client systems, with targets and commands. |  |  |  |
| `db:EvidenceManifests` | excluded | Signed evidence manifests: hashes and signatures, no content. |  |  |  |
| `db:TerminalJobs` | excluded | Terminal jobs: raw command lines, working folders and runner state of this machine. |  |  |  |
| `db:RecycleBin` | excluded | Deleted items. The user removed them, so they never reach a dataset. |  |  |  |
| `db:Reports` | review | Reports describe one engagement. Client, contact, authors and rules of engagement never leave. | report | user-content | pseudonymized: profile_id |
| `db:ReportSections` | review | Report sections: engagement text, sanitized and reviewed per record. | report_section | user-content |  |
| `db:ReportFindings` | review | Findings of a report. Affected assets are target values and are dropped; linked targets become pseudonyms. | finding | user-content |  |
| `db:FindingLibrary` | eligible | Reusable finding templates: generic vulnerability knowledge. | finding_template | user-content |  |
| `db:ReportTemplates` | eligible | User report templates: structure and boilerplate text. | report_template | user-content |  |
| `db:ReportVersions` | review | Saved report versions are historical revisions: explicit selection, the same field rules as live reports. | report_revision | user-content |  |
| `db:ReportTargets` | eligible | Report scope links. Only the pseudonymous link survives; names, snapshots and allowed secret keys hold target values. |  | user-content | pseudonymized: profile_id, target_id; read with db:ReportFindings; relationships only |
| `db:ReportFindingTargets` | eligible | Finding to target links, exported as pseudonymous relationships. |  | user-content | read with db:ReportFindings; relationships only |
| `db:ReportEvidence` | review | Saved command output and pasted text, already redacted at capture. Recordings are raw terminal sessions and stay out. | evidence | user-content | rows: kind in command, text, image |
| `db:ReportEvidenceEvents` | excluded | The event stream of terminal recordings: raw terminal sessions. |  |  |  |
| `db:ReportAssets` | review | Report images and screenshots. Only reviewed, redacted derivatives with their caption, never the raw blob. | evidence_asset | user-content |  |
| `db:CveRecords` | eligible | Cached public CVE records with CVSS, KEV and EPSS. Which CVEs the user watched or read is private. | cve | cve-terms, nvd-terms, cisa-kev, first-epss |  |
| `db:CveKev` | eligible | Public CISA KEV entries, read with their CVE. |  | cisa-kev | read with db:CveRecords |
| `db:CveMeta` | excluded | CVE Intel sync state and cursors of this install. |  |  |  |
| `db:TargetLoot` | excluded | Collected credentials and hashes. Never part of any dataset, preview or log. |  |  |  |
| `db:Projects` | excluded | Client engagement records, contacts and links. |  |  |  |
| `db:ProjectLinks` | excluded | Client engagement records, contacts and links: the items linked to a project. |  |  |  |
| `db:ProjectTasks` | excluded | Client engagement records, contacts and links: the tasks of a project. |  |  |  |
| `db:ProjectEvents` | excluded | Client engagement records, contacts and links: the timeline of a project. |  |  |  |
| `db:TargetKeyStats` | excluded | When each element was last used on this machine. |  |  |  |
| `db:TargetsV1Backup` | excluded | Copy of the targets and elements from before the 3.0.0 profile upgrade: real targets and their values. |  |  |  |
| `db:AppDocs` | excluded | Raw encrypted store of JSON documents. Each document has its own doc: entry and is read through doc_store. |  |  |  |
| `db:Secrets` | excluded | Stored API keys, agent credentials and device keys (teamchat:device_key, teamchat:beacon_key). |  |  |  |
| `db:AuditEvents` | excluded | Security audit log. |  |  |  |
| `db:SchemaMigrations` | excluded | Database bookkeeping. |  |  |  |
| `db:sqlite_sequence` | excluded | Database bookkeeping. |  |  |  |
| `db:AiReviewApprovals` | excluded | AI Futures review decisions (reserved step 22). Metadata about exports, never inside one. |  |  |  |
| `db:AiExportHistory` | excluded | AI Futures export history (reserved step 23). |  |  |  |
| `db:AiExportProfiles` | excluded | Saved AI Futures export configurations (reserved step 24). Holds the pseudonym key. |  |  |  |
| `db:AiSplitAssignments` | excluded | Stable split assignments (reserved step 25). |  |  |  |
| `db:AiExportRecords` | excluded | Per export record ids and hashes for incremental exports (reserved step 26). |  |  |  |
| `db:AlertMarks` | excluded | Which reminders and notices already fired on this install. |  |  |  |
| `db:AuditEventChain` | excluded | Hash chain of the security audit log. |  |  |  |
| `db:ProfileDrafts` | excluded | Unsaved profile drafts. |  |  |  |
| `db:ScopeRules` | excluded | Client scope and override log: the include and exclude rules of a project. |  |  |  |
| `db:ScopeWindows` | excluded | Client scope and override log: the test windows of a project. |  |  |  |
| `db:ScopeSettings` | excluded | Client scope and override log: scope enforcement settings. |  |  |  |
| `db:ScopeOverrides` | excluded | Client scope and override log: runs started against out of scope hosts. |  |  |  |
| `db:Tags` | excluded | Labels of client items. |  |  |  |
| `db:TagLinks` | excluded | Labels of client items: which project, report, chain or Loot item carries a tag. |  |  |  |
| `db:LootChecks` | excluded | Credential test results: where a collected credential worked. |  |  |  |
| `db:ProjectTaskTemplates` | excluded | Client engagement records, contacts and links: task templates saved from projects. |  |  |  |
| `db:ProjectTime` | excluded | Client engagement records, contacts and links: time entries of a project. |  |  |  |
| `db:ProjectElementValues` | excluded | Element values set per project. May hold secrets. |  |  |  |
| `db:ProfileStoreBackups` | excluded | Copy of a workspace from before it was split into one document per profile: real targets. |  |  |  |
| `db:RunSchedules` | excluded | Scheduled runs of this install: chains, profiles and approvals. |  |  |  |
| `db:RunScheduleLog` | excluded | Log of scheduled runs of this install. |  |  |  |
| `db:SyncSpaces` | excluded | Team sync state, conflict copies may hold secrets: the sync spaces of this install. |  |  |  |
| `db:SyncPeers` | excluded | Team sync state, conflict copies may hold secrets: the devices of a space. |  |  |  |
| `db:SyncRecords` | excluded | Team sync state, conflict copies may hold secrets: what was exchanged. |  |  |  |
| `db:SyncConflicts` | excluded | Team sync state, conflict copies may hold secrets: both versions of a conflict. |  |  |  |
| `db:TeamChatSettings` | excluded | Team chat messages, shares and files: the Team chat settings of this install. |  |  |  |
| `db:TeamChatPeers` | excluded | Team chat messages, shares and files: the paired devices and their pinned certificates. |  |  |  |
| `db:TeamChatRooms` | excluded | Team chat messages, shares and files: the rooms of this install. |  |  |  |
| `db:TeamChatMembers` | excluded | Team chat messages, shares and files: who is in each room. |  |  |  |
| `db:TeamChatMessages` | excluded | Team chat messages, shares and files: the messages. |  |  |  |
| `db:TeamChatReceipts` | excluded | Team chat messages, shares and files: delivery and read receipts. |  |  |  |
| `db:TeamChatShares` | excluded | Team chat messages, shares and files: offered and received shares, may hold secrets. |  |  |  |
| `db:TeamChatFiles` | excluded | Team chat messages, shares and files: offered and received files. |  |  |  |
| `db:TeamChatFileChunks` | excluded | Team chat messages, shares and files: the content of received files. |  |  |  |
| `db:TeamChatOutbox` | excluded | Team chat messages, shares and files: messages queued for offline devices. |  |  |  |
## Inventory: offline CVE index
| Source key | Decision | Why | Record types | Licenses | Notes |
|---|---|---|---|---|---|
| `cveindex:cve` | eligible | The offline public CVE index (CVE List). Streamed for full corpus exports where the license allows. | cve | cve-terms |  |
| `cveindex:meta` | excluded | Index build state. |  |  |  |
| `cveindex:cve_fts` | excluded | Full text search index, rebuilt from cve. |  |  |  |
| `cveindex:cve_fts_*` | excluded | Storage tables of the full text search index. |  |  |  |
## Inventory: JSON stores
| Source key | Decision | Why | Record types | Licenses | Notes |
|---|---|---|---|---|---|
| `doc:profiles.json` | excluded | Target profile names are often client names. Only profile ids are used, as pseudonym input. |  |  |  |
| `doc:Targets.json` | excluded | Real targets: names and element values of the default profile. |  |  |  |
| `doc:Targes.json` | excluded | Old misspelt name of Targets.json: real targets. |  |  |  |
| `doc:Profiles/*/Targets.json` | excluded | Real targets of a profile: names and element values. |  |  |  |
| `doc:Profiles/*/targets/*.json` | excluded | One profile of a workspace stored as its own document: real targets and element values. |  |  |  |
| `doc:target_values.json` | eligible | Generic element definitions ({IPv4}, {Ports}): names and order only, no values. | target_element | user-content |  |
| `doc:Profiles/*/target_values.json` | eligible | Generic element definitions of a profile: names and order only. | target_element | user-content |  |
| `doc:notes_meta.json` | excluded | Pinned, recent and collapsed notes: interface state. Groups come from Notes.group_name. |  |  |  |
| `doc:notes_templates.json` | eligible | Note templates written by the user. | note_template | user-content |  |
| `doc:note_draft_recovery.json` | excluded | Unsaved drafts. |  |  |  |
| `doc:terminal_sessions.json` | excluded | Raw terminal sessions and scrollback. |  |  |  |
| `doc:knowledge_user.json` | excluded | Library favourites and the user's own resource links, settings data. |  |  |  |
| `doc:QuicSpace.json` | review | Quick Space is one scratch pad document that often holds pasted output, so it is reviewed before use. | quick_space_item | user-content |  |
| `doc:ai_sessions/*.json` | review | AI chats can hold pasted secrets and tool output. Explicit selection and review only. The index.json list is skipped. | ai_chat | user-content |  |
| `doc:search_index/index.json` | excluded | Derived copy of note text for search, rebuilt from notes. |  |  |  |
| `doc:saved_searches.json` | excluded | Saved search queries: interface state. |  |  |  |
| `doc:recent_searches.json` | excluded | Recent searches of this machine. |  |  |  |
| `doc:palette_recent.json` | excluded | Command palette history. |  |  |  |
| `doc:tag_colors.json` | excluded | Tag colours: interface state. |  |  |  |
| `doc:graph_layouts.json` | excluded | Pinned node positions of the host graph per project: interface state tied to client hosts. |  |  |  |
| `doc:profile_config.json` | excluded | Element and port settings: element choices can hold real paths, addresses and names. |  |  |  |
| `doc:ai_command_review.json` | excluded | Which commands the operator has to review: row ids and keyed hashes. |  |  |  |
| `doc:tools.json` | excluded | Tool library: local binary paths, working folders and hot keys. |  |  |  |
| `doc:external_agents/usage.json` | excluded | External agent usage counters. |  |  |  |
| `doc:external_agents/sessions.json` | excluded | External agent session map. |  |  |  |
| `derived:Targets.json#services` | review | Scan observations (port, protocol, service, version) of a target, tied to its pseudonym. Names and values stay out. | target_observation | user-content | pseudonymized: id |
| `derived:Targes.json#services` | review | Scan observations kept in the old misspelt Targets file, tied to target pseudonyms. | target_observation | user-content | pseudonymized: id |
| `derived:Profiles/*/Targets.json#services` | review | Scan observations of a profile's targets, tied to their pseudonyms. | target_observation | user-content | pseudonymized: id |
## Inventory: files and folders
| Source key | Decision | Why | Record types | Licenses | Notes |
|---|---|---|---|---|---|
| `file:Note_LOYA_V1.db` | excluded | The raw application database is never copied into a dataset. |  |  |  |
| `file:Note_LOYA_V1.db-wal` | excluded | Raw database journal. |  |  |  |
| `file:Note_LOYA_V1.db-shm` | excluded | Raw database journal. |  |  |  |
| `file:Note_LOYA_V1.key` | excluded | Password wrapped data key. |  |  |  |
| `file:settings.json` | excluded | Full settings: password data, API key hints, provider configs, paths, shells, window geometry, the teamchat_install_marker key. |  |  |  |
| `file:security_audit.jsonl` | excluded | Security audit log. |  |  |  |
| `file:deps_state.json` | excluded | Dependency state of this machine. |  |  |  |
| `file:loya.pid` | excluded | Process id file. |  |  |  |
| `file:storage_migration.json` | excluded | Encryption migration journal. |  |  |  |
| `dir:Attachments` | review | Note attachments. Only reviewed, redacted text or image derivatives, never raw files or executables. | attachment_derivative | user-content |  |
| `dir:Attachments/_pending` | excluded | Uploads of notes that were never saved. |  |  |  |
| `dir:NoteImages` | review | Legacy note images from the original app, handled like attachments. | attachment_derivative | user-content |  |
| `dir:chain` | excluded | Chain HTML files saved by the user: executable markup, and the chain itself comes from ChainGraphs. |  |  |  |
| `dir:job_output` | excluded | Raw job output of the terminal. |  |  |  |
| `dir:external_agents` | excluded | Agent credentials, connection tokens, configs, workspaces and sessions. |  |  |  |
| `dir:Plugins` | excluded | Installed plugins, trusted plugin signing keys and their on or off state. |  |  |  |
| `dir:cve_index` | excluded | The raw index file. Its cve table is read as cveindex:cve. |  |  |  |
| `dir:search_index` | excluded | Search index, rebuildable. |  |  |  |
| `dir:.migrate` | excluded | Encryption migration staging. |  |  |  |
| `dir:_backups` | excluded | Backups. |  |  |  |
| `dir:.loya_backup_restore` | excluded | Journal of a backup restore in progress. |  |  |  |
| `dir:shell` | excluded | Shell history guard files of the terminal. |  |  |  |
| `dir:ai_sessions` | excluded | Anything in ai_sessions that is not a chat JSON file. |  |  |  |
| `dir:Profiles` | excluded | Anything in a profile folder other than its target_values.json element list. |  |  |  |
| `external:Logs` | excluded | Application logs. |  |  |  |
| `external:Backups` | excluded | Encrypted data backups. |  |  |  |
| `external:Cores/Update/state.json` | excluded | Updater state. |  |  |  |
| `external:Cores/Update/OldVersions` | excluded | Code snapshots. |  |  |  |
| `keyring` | excluded | OS keyring entries (API keys, backup password) are never read. |  |  |  |
| `settings:mini_window.favorites` | excluded | Quick Run favourites live in settings and only point at commands, which come from Commands. |  |  |  |
| `settings:portable` | excluded | Settings never go into AI datasets, not even the portable subset. |  |  |  |
## Inventory: shipped and built in content
| Source key | Decision | Why | Record types | Licenses | Notes |
|---|---|---|---|---|---|
| `asset:attack/attack-enterprise.json` | eligible | Shipped MITRE ATT&CK Enterprise technique list. The MITRE notice travels with every export that uses it. | attack_technique | mitre-attack |  |
| `asset:cvss/cvss-v4-lookup.json` | excluded | Scoring lookup table, not knowledge. Records carry their CVSS version and vector instead. |  |  |  |
| `asset:cve` | excluded | Compressed seed of the CVE index. Read only through cveindex:cve. |  |  |  |
| `asset:icons` | excluded | Interface icons. |  |  |  |
| `asset:fonts` | excluded | Interface fonts. |  |  |  |
| `builtin:report_templates.BUILTIN` | eligible | Built in report templates shipped with LOYA. | report_template | loya-community |  |
| `builtin:report_templates.LIBRARY` | eligible | Built in finding library shipped with LOYA. | finding_template | loya-community |  |
| `builtin:ai_element_rules.ELEMENT_MEANINGS` | eligible | What each generic element means and its common aliases. | target_element | loya-community |  |
| `builtin:flow_demos.DEMOS` | review | Demo chains shipped with LOYA. They hold sample scan output and script nodes, so only reviewed declarative metadata. | chain | loya-community |  |
| `builtin:AI Template` | excluded | Authoring instructions for outside AI tools, not knowledge records. |  |  |  |
## Licenses
| Id | Applies to | Notice the package must carry |
|---|---|---|
| `user-content` | Everything the user wrote | The user decides who may receive it |
| `loya-community` | Built in templates, library, element meanings, demo chains | LOYA NG Community License, repository `LICENSE` |
| `mitre-attack` | ATT&CK techniques | The MITRE copyright line and license from `Assets/attack/LICENSE.txt` |
| `cve-terms` | CVE records (cache and offline index) | CVE Terms of Use |
| `nvd-terms` | CVE records fetched from NVD | "This product uses data from the NVD API but is not endorsed or certified by the NVD." |
| `cisa-kev` | KEV status | Public CISA KEV catalog |
| `first-epss` | EPSS scores | Credit to FIRST.org |
The exact third party terms are verified again in S41 before the documentation is final. A published CVE is never proof that a target is affected: adapters keep CVE records and findings as separate records joined by relationships.
## How S27 found these
The table list comes from `common_db` (every `CREATE TABLE` in the migrations and `ensure_schema`), `targets_service` (`TargetKeyStats`) and `cve_index` (`_SCHEMA`, the FTS5 table); the JSON stores from `doc_store.DOC_PATTERNS`; the files and folders from every `data_dir()` path in `Cores/` and from `work_export.CLASSIFICATION`, which this registry covers in full and never loosens (everything that work export treats as machine state is excluded here too); the built in content from `report_templates`, `ai_element_rules` and `flow_demos`; field shapes from `reports_service` (`_DATA_KEYS`, `_META_STR`, `_report_snapshot`), `evidence_service`, `targets_service.norm_services`, `ai_sessions_service` and `quick_space_service`.
