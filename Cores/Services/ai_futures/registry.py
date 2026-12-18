import dataclasses,json
ELIGIBLE="eligible"
REVIEW="review"
EXCLUDED="excluded"
CLASSIFICATIONS=(ELIGIBLE,REVIEW,EXCLUDED)
APPROVAL_BULK="bulk"
APPROVAL_RECORD="record"
ORIGIN_USER="user"
ORIGIN_BUILTIN="builtin"
ORIGIN_PUBLIC="public"
ORIGIN_MACHINE="machine"
ORIGINS=(ORIGIN_USER,ORIGIN_BUILTIN,ORIGIN_PUBLIC,ORIGIN_MACHINE)
KEY_KINDS=("db","doc","derived","file","dir","cveindex","asset","builtin","settings","keyring","external")
UNREGISTERED_REASON="Not in the AI Futures source registry, so it is denied by default."
ADAPTER_PACKAGE="Cores.Services.ai_futures.adapters"
LICENSES={
    "user-content":{"name":"Content written in this LOYA install","url":"","notice":"Written by the LOYA user. The user decides who may receive it."},
    "loya-community":{"name":"LOYA NG Community License","url":"LICENSE","notice":"Built in LOYA content, under the LOYA NG Community License in the repository LICENSE file."},
    "mitre-attack":{"name":"MITRE ATT&CK Terms of Use","url":"https://attack.mitre.org/resources/legal-and-branding/terms-of-use/","notice":"(c) The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation. See Assets/attack/LICENSE.txt."},
    "cve-terms":{"name":"CVE Terms of Use","url":"https://www.cve.org/Legal/TermsOfUse","notice":"CVE records are from the CVE List, used under the CVE Terms of Use."},
    "nvd-terms":{"name":"NVD Terms of Use","url":"https://nvd.nist.gov/developers/terms-of-use","notice":"This product uses data from the NVD API but is not endorsed or certified by the NVD."},
    "cisa-kev":{"name":"CISA Known Exploited Vulnerabilities Catalog","url":"https://www.cisa.gov/known-exploited-vulnerabilities-catalog","notice":"Known exploited status from the public CISA KEV catalog."},
    "first-epss":{"name":"FIRST EPSS","url":"https://www.first.org/epss/","notice":"EPSS scores from FIRST.org, credited to FIRST."},
}
@dataclasses.dataclass(frozen=True)
class Source:
    key:str
    classification:str
    reason:str
    record_types:tuple=()
    adapter:str=""
    parent:str=""
    origin:str=ORIGIN_USER
    licenses:tuple=()
    allowed_fields:tuple=()
    pseudonymized_fields:tuple=()
    denied_fields:tuple=()
    row_filter:tuple=()
    relationship_only:bool=False
    registered:bool=True
    @property
    def kind(self):return self.key.split(":",1)[0]
    @property
    def name(self):return self.key.split(":",1)[1] if ":" in self.key else ""
    @property
    def readable(self):return self.registered and self.classification in (ELIGIBLE,REVIEW)
    @property
    def opt_in(self):return self.classification==REVIEW
    @property
    def approval(self):return {ELIGIBLE:APPROVAL_BULK,REVIEW:APPROVAL_RECORD}.get(self.classification,"")
def _adapter(module,class_name):return ADAPTER_PACKAGE+"."+module+":"+class_name
def _excluded(key,reason,origin=ORIGIN_MACHINE,denied=()):return Source(key,EXCLUDED,reason,origin=origin,denied_fields=denied)
FINDING_DATA_ALLOWED=("cwe","owasp","references","description","impact","likelihood","steps","remediation","evidence","tags","retest_notes","source","cves","attack","retest_status","retest_date","retest_evidence","original_status","original_number","retest_of")
FINDING_DATA_DENIED=("affected",)
REPORT_META_ALLOWED=("report_type","methodology","classification")
REPORT_META_DENIED=("client","client_contact","engagement","project_code","rules_of_engagement","version","authors","reviewers","authorization_reference","emergency_contact","approved_scope")
SNAPSHOT_FINDING_ALLOWED=("uid","position","title","severity","cvss_vector","cvss_score","status","epss","created_at","updated_at")+FINDING_DATA_ALLOWED
SNAPSHOT_FINDING_DENIED=("affected","targets")
TARGET_OBSERVATION_FIELDS=("services[].port","services[].proto","services[].service","services[].version")
ARCHIVE_FIELDS=("archived_at","archived_reason","last_used_at")
NOT_ARCHIVED=(("archived_at",(None,"")),)
TARGET_OBSERVATION_DENIED=("name","values","status","engagement_status","created","updated","services[].state")
SOURCES=(
    Source("db:Notes",ELIGIBLE,"Notes are the user's own cybersecurity knowledge. Text is sanitized for secrets, credential callouts and target values before preview.",("note",),_adapter("notes","NotesAdapter"),licenses=("user-content",),allowed_fields=("id","note_name","group_name","tags","content","created_at","updated_at"),denied_fields=ARCHIVE_FIELDS,row_filter=NOT_ARCHIVED),
    Source("db:NotesHistory",REVIEW,"Older note revisions can hold text the user later removed on purpose, so they need explicit selection and review.",("note_revision",),_adapter("notes","NoteRevisionsAdapter"),licenses=("user-content",),allowed_fields=("id","note_id","note_name","group_name","content","action","action_at")),
    Source("db:NoteTargets",ELIGIBLE,"Explicit note to target links. Only the pseudonymous relationship is exported, never the target itself.",(),"","db:Notes",licenses=("user-content",),allowed_fields=("note_id",),pseudonymized_fields=("profile_id","target_id"),relationship_only=True),
    Source("db:NoteOrder",EXCLUDED,"The order the user gave the notes of a group: interface state."),
    Source("db:NoteGroupOrder",EXCLUDED,"The order the user gave the note groups: interface state."),
    Source("db:Commands",ELIGIBLE,"Commands kept inside notes, with their {Element} placeholders. Values typed into a command line are sanitized.",("command",),_adapter("commands","CommandsAdapter"),licenses=("user-content",),allowed_fields=("id","note_id","note_name","cmd_note_title","category","sub_category","description","tags","command","command_type","noise_level","created_at","updated_at"),denied_fields=ARCHIVE_FIELDS,row_filter=NOT_ARCHIVED),
    Source("db:CommandsNotes",ELIGIBLE,"The command library: generic tool syntax with placeholders.",("command",),_adapter("commands","CommandLibraryAdapter"),licenses=("user-content",),allowed_fields=("id","note_name","category","sub_category","command","tags","description","command_type","noise_level","created_at","updated_at"),denied_fields=ARCHIVE_FIELDS,row_filter=NOT_ARCHIVED),
    Source("db:CommandsHistory",REVIEW,"Older command revisions, only on explicit selection.",("command_revision",),_adapter("commands","CommandRevisionsAdapter"),licenses=("user-content",),allowed_fields=("id","cmd_id","note_id","note_name","cmd_note_title","category","sub_category","description","tags","command","action","action_at")),
    Source("db:CommandsNotesHistory",REVIEW,"Older command library revisions, only on explicit selection.",("command_revision",),_adapter("commands","CommandRevisionsAdapter"),licenses=("user-content",),allowed_fields=("id","cmd_id","note_name","category","sub_category","command","tags","description","action","action_at")),
    Source("db:CommandRuns",EXCLUDED,"Run log of commands with the target snapshot each run used.",denied_fields=("text","target_snapshot","project_uid")),
    Source("db:Playbooks",REVIEW,"Action chain names and callers. Exported only as declarative, non executable methodology after review.",("chain",),_adapter("chains","ChainsAdapter"),licenses=("user-content",),allowed_fields=("id","name","caller","created_at","updated_at"),denied_fields=ARCHIVE_FIELDS,row_filter=NOT_ARCHIVED),
    Source("db:PlaybookSteps",REVIEW,"The ordered steps of a linear chain, read with its chain.",(),"","db:Playbooks",licenses=("user-content",),allowed_fields=("id","playbook_id","command_id","command_src","position")),
    Source("db:ChainGraphs",REVIEW,"Chain diagrams. Script and command nodes are reduced to declarative metadata, nothing is executed.",(),"","db:Playbooks",licenses=("user-content",),allowed_fields=("playbook_id","graph","schema_version","ai_made","ai_reviewed","created_at","updated_at"),denied_fields=("ai_client",)+ARCHIVE_FIELDS),
    Source("db:ChainRuns",EXCLUDED,"Chain run history holds run variables, approvals, live targets and raw step output.",denied_fields=("data","target")),
    Source("db:ChainRunLogs",EXCLUDED,"Raw chain run logs and step output."),
    Source("db:ChainDiffBaselines",EXCLUDED,"Diff node baselines: copies of run output kept to compare the next run."),
    Source("db:OsintLinks",EXCLUDED,"OSINT personal data."),
    Source("db:OsintHistory",EXCLUDED,"OSINT personal data."),
    Source("db:OsintHeld",EXCLUDED,"OSINT personal data."),
    Source("db:OsintAuthorizations",EXCLUDED,"OSINT personal data."),
    Source("db:OsintNodes",EXCLUDED,"OSINT personal data."),
    Source("db:OsintSuggestions",EXCLUDED,"OSINT personal data."),
    Source("db:OsintThumbs",EXCLUDED,"OSINT personal data."),
    Source("db:ProjectBlueprints",EXCLUDED,"Project templates saved from engagements: checklist, chain links, report template choice and scope structure."),
    Source("db:ProjectLessons",EXCLUDED,"Internal lessons learned per engagement, never part of client reports."),
    Source("db:OsintLibraryPrefs",EXCLUDED,"OSINT library settings per target, such as the scan data switch."),
    Source("db:OsintLayers",EXCLUDED,"OSINT library layers: names and reference ids of OSINT personal data, positions and filters."),
    Source("db:OsintFolders",EXCLUDED,"OSINT library folders per target: names of folders around OSINT personal data."),
    Source("db:PhysicalThumbs",EXCLUDED,"Photo thumbnails of physical map items, may show people."),
    Source("db:PhysicalItems",EXCLUDED,"Pins, devices, cameras and other items of physical maps; may hold personal data."),
    Source("db:PhysicalFloors",EXCLUDED,"Floors of physical maps."),
    Source("db:PhysicalMaps",EXCLUDED,"Physical maps of authorized engagements: building and floor layouts, personal and physical security data."),
    Source("db:AdChecklistTicks",EXCLUDED,"AD checklist auto ticks with their import proof, per project."),
    Source("db:ReportWordTemplates",EXCLUDED,"Word report templates: .docx files with the owner's branding, not AI data."),
    Source("db:DataModelSteps",EXCLUDED,"Machine state: which data clean up steps ran on this install."),
    Source("db:ProjectAssignments",EXCLUDED,"Task assignments between paired devices, device ids and delivery state."),
    Source("db:PurpleRuns",EXCLUDED,"Purple team runs of a client engagement: commands and blue team notes."),
    Source("db:ProjectCloseout",EXCLUDED,"Engagement close-out progress per project."),
    Source("db:ProjectCloseoutItems",EXCLUDED,"Cleanup items left on client systems, with targets and commands."),
    Source("db:EvidenceManifests",EXCLUDED,"Signed evidence manifests: hashes and signatures, no content."),
    Source("db:TerminalJobs",EXCLUDED,"Terminal jobs: raw command lines, working folders and runner state of this machine.",denied_fields=("project_uid",)),
    Source("db:RecycleBin",EXCLUDED,"Deleted items. The user removed them, so they never reach a dataset."),
    Source("db:Reports",REVIEW,"Reports describe one engagement. Client, contact, authors and rules of engagement never leave.",("report",),_adapter("reports","ReportsAdapter"),licenses=("user-content",),allowed_fields=("id","uid","title","status","template_id","created_at","updated_at")+tuple("meta."+k for k in REPORT_META_ALLOWED),pseudonymized_fields=("profile_id",),denied_fields=("branding","options")+tuple("meta."+k for k in REPORT_META_DENIED)+ARCHIVE_FIELDS,row_filter=NOT_ARCHIVED),
    Source("db:ReportSections",REVIEW,"Report sections: engagement text, sanitized and reviewed per record.",("report_section",),_adapter("reports","ReportSectionsAdapter"),licenses=("user-content",),allowed_fields=("id","report_id","uid","kind","title","content","position","hidden","updated_at"),denied_fields=("options",)),
    Source("db:ReportFindings",REVIEW,"Findings of a report. Affected assets are target values and are dropped; linked targets become pseudonyms.",("finding",),_adapter("reports","FindingsAdapter"),licenses=("user-content",),allowed_fields=("id","report_id","uid","position","title","severity","cvss_vector","cvss_score","status","created_at","updated_at")+tuple("data."+k for k in FINDING_DATA_ALLOWED),denied_fields=tuple("data."+k for k in FINDING_DATA_DENIED)),
    Source("db:FindingLibrary",ELIGIBLE,"Reusable finding templates: generic vulnerability knowledge.",("finding_template",),_adapter("reports","FindingLibraryAdapter"),licenses=("user-content",),allowed_fields=("id","uid","title","category","severity","cvss_vector","cvss_score","data","created_at","updated_at")),
    Source("db:ReportTemplates",ELIGIBLE,"User report templates: structure and boilerplate text.",("report_template",),_adapter("reports","ReportTemplatesAdapter"),licenses=("user-content",),allowed_fields=("id","uid","name","description","data.sections","data.meta.report_type","data.meta.methodology","data.meta.classification","data.meta.rules_of_engagement","created_at","updated_at"),denied_fields=("data.options",)),
    Source("db:ReportVersions",REVIEW,"Saved report versions are historical revisions: explicit selection, the same field rules as live reports.",("report_revision",),_adapter("reports","ReportRevisionsAdapter"),licenses=("user-content",),allowed_fields=("id","report_id","label","created_at","snapshot.v","snapshot.title","snapshot.status","snapshot.template_id","snapshot.sections")+tuple("snapshot.meta."+k for k in REPORT_META_ALLOWED)+tuple("snapshot.findings[]."+k for k in SNAPSHOT_FINDING_ALLOWED),denied_fields=("snapshot.profile_id","snapshot.branding","snapshot.options","snapshot.targets")+tuple("snapshot.meta."+k for k in REPORT_META_DENIED)+tuple("snapshot.findings[]."+k for k in SNAPSHOT_FINDING_DENIED)),
    Source("db:ReportTargets",ELIGIBLE,"Report scope links. Only the pseudonymous link survives; names, snapshots and allowed secret keys hold target values.",(),"","db:ReportFindings",licenses=("user-content",),allowed_fields=("id","report_id","uid","position"),pseudonymized_fields=("profile_id","target_id"),denied_fields=("name","snapshot","allowed_secret_keys","linked_at","updated_at"),relationship_only=True),
    Source("db:ReportFindingTargets",ELIGIBLE,"Finding to target links, exported as pseudonymous relationships.",(),"","db:ReportFindings",licenses=("user-content",),allowed_fields=("id","finding_id","report_target_uid","position"),denied_fields=("keys",),relationship_only=True),
    Source("db:ReportEvidence",REVIEW,"Saved command output and pasted text, already redacted at capture. Recordings are raw terminal sessions and stay out.",("evidence",),_adapter("evidence","EvidenceAdapter"),licenses=("user-content",),allowed_fields=("id","uid","kind","title","source","command","exit_code","content","started_at","ended_at","created_at","meta.redacted","meta.notes","meta.tags","meta.truncated"),denied_fields=("session_id","profile_id","target","cwd","project_uid","meta.job_key","meta.shell","meta.session_label"),row_filter=(("kind",("command","text","image")),)),
    Source("db:ReportEvidenceEvents",EXCLUDED,"The event stream of terminal recordings: raw terminal sessions."),
    Source("db:ReportAssets",REVIEW,"Report images and screenshots. Only reviewed, redacted derivatives with their caption, never the raw blob.",("evidence_asset",),_adapter("evidence","EvidenceAssetsAdapter"),licenses=("user-content",),allowed_fields=("id","uid","name","mime","width","height","sha256","created_at"),denied_fields=("data",)),
    Source("db:CveRecords",ELIGIBLE,"Cached public CVE records with CVSS, KEV and EPSS. Which CVEs the user watched or read is private.",("cve",),_adapter("cve","CveRecordsAdapter"),origin=ORIGIN_PUBLIC,licenses=("cve-terms","nvd-terms","cisa-kev","first-epss"),allowed_fields=("cve_id","data","published","modified","severity","score","kev","epss","source"),denied_fields=("search","partial","fetched_at","in_feed","feed_kind","feed_at","is_read","notified","notify_kind","watch_hit")),
    Source("db:CveKev",ELIGIBLE,"Public CISA KEV entries, read with their CVE.",(),"","db:CveRecords",origin=ORIGIN_PUBLIC,licenses=("cisa-kev",),allowed_fields=("cve_id","data","date_added"),denied_fields=("seen_at",)),
    Source("db:CveMeta",EXCLUDED,"CVE Intel sync state and cursors of this install."),
    Source("db:TargetLoot",EXCLUDED,"Collected credentials and hashes. Never part of any dataset, preview or log."),
    Source("db:Projects",EXCLUDED,"Client engagement records, contacts and links."),
    Source("db:ProjectLinks",EXCLUDED,"Client engagement records, contacts and links: the items linked to a project."),
    Source("db:ProjectTasks",EXCLUDED,"Client engagement records, contacts and links: the tasks of a project."),
    Source("db:ProjectEvents",EXCLUDED,"Client engagement records, contacts and links: the timeline of a project."),
    Source("db:TargetKeyStats",EXCLUDED,"When each element was last used on this machine."),
    Source("db:TargetsV1Backup",EXCLUDED,"Copy of the targets and elements from before the 3.0.0 profile upgrade: real targets and their values."),
    Source("db:AppDocs",EXCLUDED,"Raw encrypted store of JSON documents. Each document has its own doc: entry and is read through doc_store."),
    Source("db:Secrets",EXCLUDED,"Stored API keys, agent credentials and device keys (teamchat:device_key, teamchat:beacon_key)."),
    Source("db:AuditEvents",EXCLUDED,"Security audit log."),
    Source("db:SchemaMigrations",EXCLUDED,"Database bookkeeping."),
    Source("db:sqlite_sequence",EXCLUDED,"Database bookkeeping."),
    Source("db:AiReviewApprovals",EXCLUDED,"AI Futures review decisions (reserved step 22). Metadata about exports, never inside one."),
    Source("db:AiExportHistory",EXCLUDED,"AI Futures export history (reserved step 23)."),
    Source("db:AiExportProfiles",EXCLUDED,"Saved AI Futures export configurations (reserved step 24). Holds the pseudonym key."),
    Source("db:AiSplitAssignments",EXCLUDED,"Stable split assignments (reserved step 25)."),
    Source("db:AiExportRecords",EXCLUDED,"Per export record ids and hashes for incremental exports (reserved step 26)."),
    Source("db:AlertMarks",EXCLUDED,"Which reminders and notices already fired on this install."),
    Source("db:AuditEventChain",EXCLUDED,"Hash chain of the security audit log."),
    Source("db:ProfileDrafts",EXCLUDED,"Unsaved profile drafts."),
    Source("db:ScopeRules",EXCLUDED,"Client scope and override log: the include and exclude rules of a project."),
    Source("db:ScopeWindows",EXCLUDED,"Client scope and override log: the test windows of a project."),
    Source("db:ScopeSettings",EXCLUDED,"Client scope and override log: scope enforcement settings."),
    Source("db:ScopeOverrides",EXCLUDED,"Client scope and override log: runs started against out of scope hosts."),
    Source("db:Tags",EXCLUDED,"Labels of client items."),
    Source("db:TagLinks",EXCLUDED,"Labels of client items: which project, report, chain or Loot item carries a tag."),
    Source("db:LootChecks",EXCLUDED,"Credential test results: where a collected credential worked."),
    Source("db:ProjectTaskTemplates",EXCLUDED,"Client engagement records, contacts and links: task templates saved from projects."),
    Source("db:ProjectTime",EXCLUDED,"Client engagement records, contacts and links: time entries of a project."),
    Source("db:ProjectElementValues",EXCLUDED,"Element values set per project. May hold secrets."),
    Source("db:ProfileStoreBackups",EXCLUDED,"Copy of a workspace from before it was split into one document per profile: real targets."),
    Source("db:RunSchedules",EXCLUDED,"Scheduled runs of this install: chains, profiles and approvals."),
    Source("db:RunScheduleLog",EXCLUDED,"Log of scheduled runs of this install."),
    Source("db:SyncSpaces",EXCLUDED,"Team sync state, conflict copies may hold secrets: the sync spaces of this install."),
    Source("db:SyncPeers",EXCLUDED,"Team sync state, conflict copies may hold secrets: the devices of a space."),
    Source("db:SyncRecords",EXCLUDED,"Team sync state, conflict copies may hold secrets: what was exchanged."),
    Source("db:SyncConflicts",EXCLUDED,"Team sync state, conflict copies may hold secrets: both versions of a conflict."),
    Source("db:TeamChatSettings",EXCLUDED,"Team chat messages, shares and files: the Team chat settings of this install."),
    Source("db:TeamChatPeers",EXCLUDED,"Team chat messages, shares and files: the paired devices and their pinned certificates."),
    Source("db:TeamChatRooms",EXCLUDED,"Team chat messages, shares and files: the rooms of this install."),
    Source("db:TeamChatMembers",EXCLUDED,"Team chat messages, shares and files: who is in each room."),
    Source("db:TeamChatMessages",EXCLUDED,"Team chat messages, shares and files: the messages."),
    Source("db:TeamChatReceipts",EXCLUDED,"Team chat messages, shares and files: delivery and read receipts."),
    Source("db:TeamChatShares",EXCLUDED,"Team chat messages, shares and files: offered and received shares, may hold secrets."),
    Source("db:TeamChatFiles",EXCLUDED,"Team chat messages, shares and files: offered and received files."),
    Source("db:TeamChatFileChunks",EXCLUDED,"Team chat messages, shares and files: the content of received files."),
    Source("db:TeamChatOutbox",EXCLUDED,"Team chat messages, shares and files: messages queued for offline devices."),
    Source("cveindex:cve",ELIGIBLE,"The offline public CVE index (CVE List). Streamed for full corpus exports where the license allows.",("cve",),_adapter("cve","CveIndexAdapter"),origin=ORIGIN_PUBLIC,licenses=("cve-terms",),allowed_fields=("id","pub","mod","state","sev","score","ver","vec","cwe","kev","title","vp")),
    Source("cveindex:meta",EXCLUDED,"Index build state."),
    Source("cveindex:cve_fts",EXCLUDED,"Full text search index, rebuilt from cve."),
    Source("cveindex:cve_fts_*",EXCLUDED,"Storage tables of the full text search index."),
    Source("doc:profiles.json",EXCLUDED,"Target profile names are often client names. Only profile ids are used, as pseudonym input."),
    Source("doc:Targets.json",EXCLUDED,"Real targets: names and element values of the default profile."),
    Source("doc:Targes.json",EXCLUDED,"Old misspelt name of Targets.json: real targets."),
    Source("doc:Profiles/*/Targets.json",EXCLUDED,"Real targets of a profile: names and element values."),
    Source("doc:Profiles/*/targets/*.json",EXCLUDED,"One profile of a workspace stored as its own document: real targets and element values."),
    Source("derived:Targets.json#services",REVIEW,"Scan observations (port, protocol, service, version) of a target, tied to its pseudonym. Names and values stay out.",("target_observation",),_adapter("targets","TargetObservationsAdapter"),licenses=("user-content",),allowed_fields=TARGET_OBSERVATION_FIELDS,pseudonymized_fields=("id",),denied_fields=TARGET_OBSERVATION_DENIED),
    Source("derived:Targes.json#services",REVIEW,"Scan observations kept in the old misspelt Targets file, tied to target pseudonyms.",("target_observation",),_adapter("targets","TargetObservationsAdapter"),licenses=("user-content",),allowed_fields=TARGET_OBSERVATION_FIELDS,pseudonymized_fields=("id",),denied_fields=TARGET_OBSERVATION_DENIED),
    Source("derived:Profiles/*/Targets.json#services",REVIEW,"Scan observations of a profile's targets, tied to their pseudonyms.",("target_observation",),_adapter("targets","TargetObservationsAdapter"),licenses=("user-content",),allowed_fields=TARGET_OBSERVATION_FIELDS,pseudonymized_fields=("id",),denied_fields=TARGET_OBSERVATION_DENIED),
    Source("doc:target_values.json",ELIGIBLE,"Generic element definitions ({IPv4}, {Ports}): names and order only, no values.",("target_element",),_adapter("targets","TargetElementsAdapter"),licenses=("user-content",),allowed_fields=("key","priority","manual")),
    Source("doc:Profiles/*/target_values.json",ELIGIBLE,"Generic element definitions of a profile: names and order only.",("target_element",),_adapter("targets","TargetElementsAdapter"),licenses=("user-content",),allowed_fields=("key","priority","manual")),
    Source("doc:notes_meta.json",EXCLUDED,"Pinned, recent and collapsed notes: interface state. Groups come from Notes.group_name."),
    Source("doc:notes_templates.json",ELIGIBLE,"Note templates written by the user.",("note_template",),_adapter("notes","NoteTemplatesAdapter"),licenses=("user-content",),allowed_fields=("id","name","content_html")),
    Source("doc:note_draft_recovery.json",EXCLUDED,"Unsaved drafts."),
    Source("doc:terminal_sessions.json",EXCLUDED,"Raw terminal sessions and scrollback."),
    Source("doc:knowledge_user.json",EXCLUDED,"Library favourites and the user's own resource links, settings data."),
    Source("doc:QuicSpace.json",REVIEW,"Quick Space is one scratch pad document that often holds pasted output, so it is reviewed before use.",("quick_space_item",),_adapter("quick_space","QuickSpaceAdapter"),licenses=("user-content",),allowed_fields=("html","text"),denied_fields=("wrap",)),
    Source("doc:ai_sessions/*.json",REVIEW,"AI chats can hold pasted secrets and tool output. Explicit selection and review only. The index.json list is skipped.",("ai_chat",),_adapter("ai_chats","AiChatsAdapter"),licenses=("user-content",),allowed_fields=("id","title","messages[].role","messages[].content","created_at","updated_at"),denied_fields=("provider_kind",)),
    Source("doc:search_index/index.json",EXCLUDED,"Derived copy of note text for search, rebuilt from notes."),
    Source("doc:saved_searches.json",EXCLUDED,"Saved search queries: interface state."),
    Source("doc:recent_searches.json",EXCLUDED,"Recent searches of this machine."),
    Source("doc:palette_recent.json",EXCLUDED,"Command palette history."),
    Source("doc:tag_colors.json",EXCLUDED,"Tag colours: interface state."),
    Source("doc:graph_layouts.json",EXCLUDED,"Pinned node positions of the host graph per project: interface state tied to client hosts."),
    Source("doc:profile_config.json",EXCLUDED,"Element and port settings: element choices can hold real paths, addresses and names."),
    Source("doc:ai_command_review.json",EXCLUDED,"Which commands the operator has to review: row ids and keyed hashes."),
    Source("doc:tools.json",EXCLUDED,"Tool library: local binary paths, working folders and hot keys."),
    Source("doc:external_agents/usage.json",EXCLUDED,"External agent usage counters."),
    Source("doc:external_agents/sessions.json",EXCLUDED,"External agent session map."),
    Source("file:Note_LOYA_V1.db",EXCLUDED,"The raw application database is never copied into a dataset."),
    Source("file:Note_LOYA_V1.db-wal",EXCLUDED,"Raw database journal."),
    Source("file:Note_LOYA_V1.db-shm",EXCLUDED,"Raw database journal."),
    Source("file:Note_LOYA_V1.key",EXCLUDED,"Password wrapped data key."),
    Source("file:settings.json",EXCLUDED,"Full settings: password data, API key hints, provider configs, paths, shells, window geometry, the teamchat_install_marker key."),
    Source("file:security_audit.jsonl",EXCLUDED,"Security audit log."),
    Source("file:deps_state.json",EXCLUDED,"Dependency state of this machine."),
    Source("file:loya.pid",EXCLUDED,"Process id file."),
    Source("file:storage_migration.json",EXCLUDED,"Encryption migration journal."),
    Source("dir:Attachments",REVIEW,"Note attachments. Only reviewed, redacted text or image derivatives, never raw files or executables.",("attachment_derivative",),_adapter("attachments","AttachmentDerivativesAdapter"),licenses=("user-content",),allowed_fields=("note_id","name","kind","text","caption")),
    Source("dir:Attachments/_pending",EXCLUDED,"Uploads of notes that were never saved."),
    Source("dir:NoteImages",REVIEW,"Legacy note images from the original app, handled like attachments.",("attachment_derivative",),_adapter("attachments","AttachmentDerivativesAdapter"),licenses=("user-content",),allowed_fields=("name","kind","caption")),
    Source("dir:chain",EXCLUDED,"Chain HTML files saved by the user: executable markup, and the chain itself comes from ChainGraphs."),
    Source("dir:Plugins",EXCLUDED,"Installed plugins, trusted plugin signing keys and their on or off state."),
    Source("dir:job_output",EXCLUDED,"Raw job output of the terminal."),
    Source("dir:external_agents",EXCLUDED,"Agent credentials, connection tokens, configs, workspaces and sessions."),
    Source("dir:cve_index",EXCLUDED,"The raw index file. Its cve table is read as cveindex:cve."),
    Source("dir:search_index",EXCLUDED,"Search index, rebuildable."),
    Source("dir:.migrate",EXCLUDED,"Encryption migration staging."),
    Source("dir:_backups",EXCLUDED,"Backups."),
    Source("dir:.loya_backup_restore",EXCLUDED,"Journal of a backup restore in progress."),
    Source("dir:shell",EXCLUDED,"Shell history guard files of the terminal."),
    Source("dir:ai_sessions",EXCLUDED,"Anything in ai_sessions that is not a chat JSON file."),
    Source("dir:Profiles",EXCLUDED,"Anything in a profile folder other than its target_values.json element list."),
    Source("external:Logs",EXCLUDED,"Application logs."),
    Source("external:Backups",EXCLUDED,"Encrypted data backups."),
    Source("external:Cores/Update/state.json",EXCLUDED,"Updater state."),
    Source("external:Cores/Update/OldVersions",EXCLUDED,"Code snapshots."),
    Source("keyring",EXCLUDED,"OS keyring entries (API keys, backup password) are never read."),
    Source("settings:mini_window.favorites",EXCLUDED,"Quick Run favourites live in settings and only point at commands, which come from Commands."),
    Source("settings:portable",EXCLUDED,"Settings never go into AI datasets, not even the portable subset."),
    Source("asset:attack/attack-enterprise.json",ELIGIBLE,"Shipped MITRE ATT&CK Enterprise technique list. The MITRE notice travels with every export that uses it.",("attack_technique",),_adapter("cve","AttackTechniquesAdapter"),origin=ORIGIN_PUBLIC,licenses=("mitre-attack",),allowed_fields=("attack_version","modified","techniques[].id","techniques[].name","techniques[].tactics","techniques[].url"),denied_fields=("name","source","notice")),
    Source("asset:cvss/cvss-v4-lookup.json",EXCLUDED,"Scoring lookup table, not knowledge. Records carry their CVSS version and vector instead."),
    Source("asset:cve",EXCLUDED,"Compressed seed of the CVE index. Read only through cveindex:cve."),
    Source("asset:icons",EXCLUDED,"Interface icons."),
    Source("asset:fonts",EXCLUDED,"Interface fonts."),
    Source("builtin:report_templates.BUILTIN",ELIGIBLE,"Built in report templates shipped with LOYA.",("report_template",),_adapter("builtin","BuiltinReportTemplatesAdapter"),origin=ORIGIN_BUILTIN,licenses=("loya-community",),allowed_fields=("id","name","description","sections","meta"),denied_fields=("options",)),
    Source("builtin:report_templates.LIBRARY",ELIGIBLE,"Built in finding library shipped with LOYA.",("finding_template",),_adapter("builtin","BuiltinFindingLibraryAdapter"),origin=ORIGIN_BUILTIN,licenses=("loya-community",),allowed_fields=("uid","title","category","severity","cvss_vector","cwe","owasp","references","description","impact","likelihood","steps","remediation","tags","retest_notes","source")),
    Source("builtin:ai_element_rules.ELEMENT_MEANINGS",ELIGIBLE,"What each generic element means and its common aliases.",("target_element",),_adapter("targets","ElementMeaningsAdapter"),origin=ORIGIN_BUILTIN,licenses=("loya-community",),allowed_fields=("meaning","element","aliases")),
    Source("builtin:flow_demos.DEMOS",REVIEW,"Demo chains shipped with LOYA. They hold sample scan output and script nodes, so only reviewed declarative metadata.",("chain",),_adapter("builtin","FlowDemosAdapter"),origin=ORIGIN_BUILTIN,licenses=("loya-community",),allowed_fields=("id","name","tags","description","graph")),
    Source("builtin:AI Template",EXCLUDED,"Authoring instructions for outside AI tools, not knowledge records."),
)
BY_KEY={source.key:source for source in SOURCES}
RESERVED_SCHEMA_STEPS={22:("AiReviewApprovals","S29"),23:("AiExportHistory","S37"),24:("AiExportProfiles","S37"),25:("AiSplitAssignments","S37"),26:("AiExportRecords","S37")}
SPARE_SCHEMA_STEPS=(27,28,29)
PATH_KINDS=("doc","derived","file","dir","asset")
def _segment(part,piece):
    if part in ("",".",".."):return False
    if "*" not in piece:return part==piece
    head,tail=piece.split("*",1)
    return len(part)>len(head)+len(tail) and part.startswith(head) and part.endswith(tail)
def _match(name,pattern):
    if "*" not in pattern:return name==pattern
    parts,pieces=name.split("/"),pattern.split("/")
    return len(parts)==len(pieces) and all(_segment(part,piece) for part,piece in zip(parts,pieces))
def _clean_key(key):
    text=str(key or "").replace("\\","/").strip()
    if ":" not in text:return text
    kind,_,name=text.partition(":")
    kind=kind.strip()
    return kind+":"+name.strip().strip("/") if kind in PATH_KINDS else kind+":"+name.strip()
def _enclosing_directory(kind,name):
    parts=name.split("/")
    for size in range(len(parts)-1,0,-1):
        candidate=BY_KEY.get("dir:"+"/".join(parts[:size]))
        if candidate is None:continue
        if kind in ("file","dir") or candidate.classification==EXCLUDED:return candidate
        return None
    return None
def lookup(key):
    key=_clean_key(key)
    if key in BY_KEY:return BY_KEY[key]
    kind,_,name=key.partition(":")
    for source in SOURCES:
        if source.kind==kind and "*" in source.name and _match(name,source.name):return source
    if kind in ("file","dir","doc"):return _enclosing_directory(kind,name)
    if kind=="asset":
        candidate=BY_KEY.get("asset:"+name.split("/",1)[0])
        if candidate is not None and candidate.classification==EXCLUDED:return candidate
    return None
def _deny(key):return Source(str(key or ""),EXCLUDED,UNREGISTERED_REASON,origin=ORIGIN_MACHINE,registered=False)
def decision(key):
    found=lookup(key)
    return found if found is not None else _deny(_clean_key(key))
def is_readable(key,include_review=False):
    source=decision(key)
    return source.classification==ELIGIBLE or (include_review and source.classification==REVIEW)
class SourceDenied(ValueError):
    pass
def require_readable(key,include_review=False):
    source=decision(key)
    if source.classification==ELIGIBLE or (include_review and source.classification==REVIEW):return source
    if source.classification==REVIEW:raise SourceDenied(f"{source.key} needs explicit selection and review before AI Futures can read it.")
    raise SourceDenied(f"AI Futures never reads {source.key or 'this source'}: {source.reason}")
def sources(classification=None):return [source for source in SOURCES if classification is None or source.classification==classification]
def selectable_sources(include_review=False):return [source for source in SOURCES if source.readable and not source.relationship_only and not source.parent and (include_review or source.classification==ELIGIBLE)]
def children_of(key):return [source for source in SOURCES if source.parent==key]
def registered_names(kind):return [source.name for source in SOURCES if source.kind==kind]
def table_key(name):return "db:"+str(name)
def doc_key(relative_path):return "doc:"+str(relative_path).replace("\\","/").strip("/")
def file_key(relative_path):return "file:"+str(relative_path).replace("\\","/").strip("/")
def dir_key(relative_path):return "dir:"+str(relative_path).replace("\\","/").strip("/")
def cve_index_key(name):return "cveindex:"+str(name)
def is_table_registered(name):
    source=lookup(table_key(name))
    return source is not None and source.registered
def _path_tree(paths):
    tree={}
    for path in paths:
        node=tree
        parts=[part for part in str(path).split(".") if part]
        for position,part in enumerate(parts):
            if node is None:break
            if position==len(parts)-1:node[part]=None
            else:
                if part in node and node[part] is None:node=None;break
                node=node.setdefault(part,{})
    return tree
_MISSING=object()
def _parse(value):
    if isinstance(value,(bytes,bytearray)):value=value.decode("utf-8","replace")
    if isinstance(value,str):
        try:return json.loads(value)
        except ValueError:return _MISSING
    return value
def _project(value,tree):
    if tree is None:return value
    value=_parse(value)
    if not isinstance(value,dict):return _MISSING
    out={}
    for name,subtree in tree.items():
        each=name.endswith("[]")
        field=name[:-2] if each else name
        if field not in value:continue
        if each:
            items=_parse(value[field])
            if not isinstance(items,list):continue
            projected=[_project(item,subtree) for item in items]
            out[field]=[item for item in projected if item is not _MISSING]
        else:
            projected=_project(value[field],subtree)
            if projected is not _MISSING:out[field]=projected
    return out
def project(key,row):
    source=decision(key)
    if not source.readable or not isinstance(row,dict):return {}
    return _project(row,_path_tree(source.allowed_fields))
def pseudonym_inputs(key,row):
    source=decision(key)
    if not source.readable or not isinstance(row,dict):return {}
    return _project(row,_path_tree(source.pseudonymized_fields))
def row_allowed(key,row):
    source=decision(key)
    if not source.readable or not isinstance(row,dict):return False
    return all(row.get(field) in allowed for field,allowed in source.row_filter)
