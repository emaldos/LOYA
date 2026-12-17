import os
import time
from contextlib import contextmanager
from datetime import datetime,timezone
from Cores import db_driver
from Cores import settings_lock
DB_SCHEMA_VERSION=48
FIRST_3X_SCHEMA_VERSION=47
LOCKED_MESSAGE="LOYA NG is locked. Unlock it to continue."
ENCRYPTED_MESSAGE="The database is encrypted. Unlock LOYA NG to continue."
def _abs(*p):
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),*p)
def data_dir():
    d=_abs("..","Data")
    # H-02: a new Data/ is private to the user (0700; the mode is ignored on Windows, where the ACL hardening applies).
    os.makedirs(d,mode=0o700,exist_ok=True)
    return d
def logs_dir():
    folder=os.path.normpath(_abs("..","Logs"))
    os.makedirs(folder,exist_ok=True)
    return folder
def db_path():
    return os.path.join(data_dir(),"Note_LOYA_V1.db")
def backups_dir():
    """Where data backups go: <app>/Backups for this installation's Data/. Overridable like data_dir (tests/_isolate.py does);
    when Data/ was moved or isolated without an override, a private Data/_backups so a scratch run never writes into the
    app's real Backups/."""
    try:
        from Cores.Update import health_check as _hc
        same=os.path.normcase(os.path.abspath(_hc.data_dir()))==os.path.normcase(os.path.abspath(data_dir()))
        d=_hc.backups_dir() if same else os.path.join(data_dir(),"_backups")
    except Exception:
        d=os.path.join(data_dir(),"_backups")
    os.makedirs(d,mode=0o700,exist_ok=True)
    return d
def key_path():
    """The envelope key file (crypto_store format): the PIN-wrapped data key. It exists whenever a PIN is set."""
    return os.path.join(data_dir(),"Note_LOYA_V1.key")
class DatabaseLocked(RuntimeError):pass
_LOCKED=False
def set_locked(v):
    global _LOCKED
    _LOCKED=bool(v)
def is_locked():return _LOCKED
# ---------------------------------------------------------------- encryption state
# The session data key (crypto_store.DataKey) while unlocked with encryption at rest on; None otherwise. Owned by security_service.
_SESSION_KEY=None
def set_session_key(dek):
    global _SESSION_KEY
    _SESSION_KEY=dek
def clear_session_key():
    global _SESSION_KEY
    k=_SESSION_KEY;_SESSION_KEY=None
    try:
        if k is not None:k.wipe()
    except Exception:pass
def session_key():return _SESSION_KEY
_SEC_CACHE={"sig":None,"sec":{}}
def _security_section():
    try:
        from Cores.Update import health_check as _hc
        p=_hc.settings_path()
    except Exception:
        p=os.path.join(data_dir(),"settings.json")
    try:
        st=os.stat(p);sig=(p,st.st_mtime_ns,st.st_size)
    except FileNotFoundError:
        return {}
    except OSError:
        sig=None
    if sig and _SEC_CACHE["sig"]==sig:return _SEC_CACHE["sec"]
    try:sec=settings_lock.known_settings(p).get("security",{})
    except settings_lock.SettingsUnreadable:return unknown_security()
    if not isinstance(sec,dict):sec={}
    if sig and not settings_lock.is_unreadable(p):_SEC_CACHE["sec"]=sec;_SEC_CACHE["sig"]=sig
    return sec
def unknown_security():
    encrypted=db_driver.file_kind(db_path())=="encrypted"
    legacy=os.path.isfile(db_path()+".enc")
    return {"app_lock_enabled":encrypted or legacy or os.path.isfile(key_path()),"enc_enabled":encrypted or legacy,"enc_version":2 if encrypted else 0}
def encryption_configured():
    """True when encryption at rest (v2: SQLCipher + envelope key) is the configured mode."""
    sec=_security_section()
    try:return bool(sec.get("enc_enabled")) and int(sec.get("enc_version") or 0)>=2
    except Exception:return False
def _is_main(path):
    try:return os.path.normcase(os.path.abspath(path))==os.path.normcase(os.path.abspath(db_path()))
    except Exception:return False
def at_rest_locked(path=None):
    """Opening the DB now would either fail (encrypted, no key) or start an empty plain DB in its place (the S5 guard)."""
    p=path or db_path()
    kind=db_driver.file_kind(p)
    if kind=="encrypted":return _SESSION_KEY is None
    if kind in ("missing","empty"):
        if os.path.isfile(p+".enc"):return True  # legacy (v1 Fernet) copy waiting for its one-time migration
        if _is_main(p) and _SESSION_KEY is None and encryption_configured():return True
    return False
def db_locked(path=None):return _LOCKED or at_rest_locked(path)
def connect(path=None,timeout=5,**kwargs):
    """Open the main DB (or another SQLite file) through db_driver. An encrypted file is opened with the session key; a missing
    main DB is created encrypted when encryption at rest is on. Raises DatabaseLocked instead of ever creating a plain empty
    DB where an encrypted one belongs."""
    p=path or db_path()
    kind=db_driver.file_kind(p)
    if kind=="encrypted":
        if _SESSION_KEY is None:raise DatabaseLocked(ENCRYPTED_MESSAGE)
        return db_driver.connect(p,key=_SESSION_KEY,timeout=timeout,**kwargs)
    if kind in ("missing","empty") and _is_main(p):
        if os.path.isfile(p+".enc"):raise DatabaseLocked(ENCRYPTED_MESSAGE)
        if encryption_configured():
            if _SESSION_KEY is None:raise DatabaseLocked(ENCRYPTED_MESSAGE)
            return db_driver.connect(p,key=_SESSION_KEY,timeout=timeout,**kwargs)
    return db_driver.connect(p,timeout=timeout,**kwargs)
@contextmanager
def connection(path=None,timeout=5,row_factory=None,**kwargs):
    """with common_db.connection() as con: commit on success, rollback on error, ALWAYS close (unlike `with sqlite3.connect()`)."""
    con=connect(path,timeout=timeout,**kwargs)
    if row_factory is not None:con.row_factory=row_factory
    try:
        yield con
        con.commit()
    except BaseException:
        try:con.rollback()
        except Exception:pass
        raise
    finally:
        con.close()
def wait_idle(timeout=10.0):
    """Wait until no db_driver connection is open (lock/migration need the file to themselves, Windows above all)."""
    end=time.time()+max(0.0,timeout)
    while True:
        if db_driver.open_count(collect=True)==0:return True
        if time.time()>=end:return False
        time.sleep(0.05)
def db_has_data(path):
    """True when the SQLite file at path holds at least one row in any user table. Missing, 0-byte, corrupt, locked or schema-only files are False."""
    try:
        if not path or not os.path.isfile(path) or os.path.getsize(path)==0:return False
        con=connect(path,timeout=5)
        try:
            tables=[r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name<>'SchemaMigrations'")]
            for t in tables:
                if con.execute(f'SELECT 1 FROM "{t}" LIMIT 1').fetchone():return True
            return False
        finally:con.close()
    except Exception:return False
def table_cols(cur,table):
    try:
        cur.execute(f"PRAGMA table_info({table})")
        return [r[1] for r in cur.fetchall()]
    except Exception:
        return []
def _ensure_columns(cur,table,columns):
    cols=set(table_cols(cur,table))
    for name,spec in columns:
        if name not in cols:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {name} {spec}")
def _record_migration(cur,version,applied_at):
    try:
        cur.execute(
            "INSERT OR IGNORE INTO SchemaMigrations(version,applied_at) VALUES(?,?)",
            (int(version),str(applied_at)),
        )
    except Exception:
        pass
def _dedupe_notes_for_unique_name(cur,con):
    try:
        cur.execute("SELECT note_name,MAX(id) FROM Notes GROUP BY note_name HAVING COUNT(*)>1")
        rows=cur.fetchall()
    except Exception:
        rows=[]
    for note_name,keep_id in rows:
        try:
            if note_name is None:
                cur.execute("DELETE FROM Notes WHERE note_name IS NULL AND id<>?",(keep_id,))
            else:
                cur.execute("DELETE FROM Notes WHERE note_name=? AND id<>?",(note_name,keep_id))
        except Exception:
            continue
    try:
        con.commit()
    except Exception:
        pass
_REPORTING_TABLES=(
    "CREATE TABLE IF NOT EXISTS Reports(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,title TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'draft',template_id TEXT,profile_id TEXT,meta TEXT,branding TEXT,options TEXT,created_at TEXT,updated_at TEXT)",
    "CREATE TABLE IF NOT EXISTS ReportSections(id INTEGER PRIMARY KEY AUTOINCREMENT,report_id INTEGER NOT NULL,uid TEXT NOT NULL,kind TEXT NOT NULL DEFAULT 'custom',title TEXT,content TEXT,position INTEGER NOT NULL DEFAULT 0,hidden INTEGER NOT NULL DEFAULT 0,options TEXT,updated_at TEXT)",
    "CREATE INDEX IF NOT EXISTS idx_report_sections_report ON ReportSections(report_id,position)",
    "CREATE TABLE IF NOT EXISTS ReportFindings(id INTEGER PRIMARY KEY AUTOINCREMENT,report_id INTEGER NOT NULL,uid TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,title TEXT,severity TEXT NOT NULL DEFAULT 'info',cvss_vector TEXT,cvss_score REAL,status TEXT NOT NULL DEFAULT 'open',data TEXT,created_at TEXT,updated_at TEXT)",
    "CREATE INDEX IF NOT EXISTS idx_report_findings_report ON ReportFindings(report_id,position)",
    "CREATE TABLE IF NOT EXISTS FindingLibrary(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,title TEXT,category TEXT,severity TEXT NOT NULL DEFAULT 'info',cvss_vector TEXT,cvss_score REAL,data TEXT,created_at TEXT,updated_at TEXT)",
    "CREATE TABLE IF NOT EXISTS ReportTemplates(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,name TEXT NOT NULL,description TEXT,data TEXT,created_at TEXT,updated_at TEXT)",
    "CREATE TABLE IF NOT EXISTS ReportVersions(id INTEGER PRIMARY KEY AUTOINCREMENT,report_id INTEGER NOT NULL,label TEXT,snapshot TEXT NOT NULL,created_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_report_versions_report ON ReportVersions(report_id,created_at)",
    "CREATE TABLE IF NOT EXISTS ReportEvidence(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,kind TEXT NOT NULL,title TEXT,source TEXT,session_id TEXT,profile_id TEXT,target TEXT,command TEXT,exit_code INTEGER,cwd TEXT,started_at TEXT,ended_at TEXT,content TEXT,meta TEXT,created_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_report_evidence_kind ON ReportEvidence(kind,created_at)",
    "CREATE INDEX IF NOT EXISTS idx_report_evidence_session ON ReportEvidence(session_id)",
    "CREATE TABLE IF NOT EXISTS ReportEvidenceEvents(id INTEGER PRIMARY KEY AUTOINCREMENT,evidence_id INTEGER NOT NULL,seq INTEGER NOT NULL,ts TEXT NOT NULL,kind TEXT NOT NULL,data TEXT)",
    "CREATE INDEX IF NOT EXISTS idx_report_evidence_events ON ReportEvidenceEvents(evidence_id,seq)",
    "CREATE TABLE IF NOT EXISTS ReportAssets(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,name TEXT,mime TEXT NOT NULL,data BLOB NOT NULL,width INTEGER,height INTEGER,sha256 TEXT,created_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_report_assets_sha ON ReportAssets(sha256)",
    # v17: targets linked to a report as its scope (a snapshot of the target's non-secret values), and the findings that affect them.
    "CREATE TABLE IF NOT EXISTS ReportTargets(id INTEGER PRIMARY KEY AUTOINCREMENT,report_id INTEGER NOT NULL,uid TEXT NOT NULL,target_id TEXT,profile_id TEXT,name TEXT,snapshot TEXT,allowed_secret_keys TEXT,position INTEGER NOT NULL DEFAULT 0,linked_at TEXT,updated_at TEXT)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_report_targets_uid ON ReportTargets(report_id,uid)",
    "CREATE INDEX IF NOT EXISTS idx_report_targets_report ON ReportTargets(report_id,position)",
    "CREATE TABLE IF NOT EXISTS ReportFindingTargets(id INTEGER PRIMARY KEY AUTOINCREMENT,finding_id INTEGER NOT NULL,report_target_uid TEXT NOT NULL,keys TEXT,position INTEGER NOT NULL DEFAULT 0)",
    "CREATE INDEX IF NOT EXISTS idx_report_finding_targets ON ReportFindingTargets(finding_id,position)",
)
def _create_reporting_tables(cur):
    # Reporting (v13). Everything, screenshots included, lives inside the DB so the at-rest encryption covers it.
    for sql in _REPORTING_TABLES:
        try:cur.execute(sql)
        except Exception:pass
# CVE Intel (v15): a local cache of public vulnerability data (NVD / CISA KEV / FIRST EPSS). Kept in the main DB so lookups work offline
# and the at-rest encryption covers which CVEs the operator looked at.
_CVE_TABLES=(
    "CREATE TABLE IF NOT EXISTS CveRecords(cve_id TEXT PRIMARY KEY,data TEXT NOT NULL,published TEXT,modified TEXT,severity TEXT,score REAL,kev INTEGER DEFAULT 0,epss REAL,search TEXT,source TEXT,partial INTEGER DEFAULT 0,fetched_at TEXT NOT NULL,in_feed INTEGER DEFAULT 0,feed_kind TEXT,feed_at TEXT,is_read INTEGER DEFAULT 0,notified INTEGER DEFAULT 1,notify_kind TEXT,watch_hit TEXT)",
    "CREATE INDEX IF NOT EXISTS idx_cve_records_feed ON CveRecords(in_feed,published)",
    "CREATE INDEX IF NOT EXISTS idx_cve_records_fetched ON CveRecords(fetched_at)",
    "CREATE TABLE IF NOT EXISTS CveKev(cve_id TEXT PRIMARY KEY,data TEXT NOT NULL,date_added TEXT,seen_at TEXT)",
    "CREATE TABLE IF NOT EXISTS CveMeta(key TEXT PRIMARY KEY,value TEXT)",
)
def _create_cve_tables(cur):
    for sql in _CVE_TABLES:
        try:cur.execute(sql)
        except Exception:pass
# Chain Diagrams (v16): the node graph of an Action Chain and the history of its runs. Additive: a chain without a ChainGraphs
# row stays a plain linear chain (Playbooks/PlaybookSteps are not touched).
_CHAIN_GRAPH_TABLES=(
    "CREATE TABLE IF NOT EXISTS ChainGraphs(playbook_id INTEGER PRIMARY KEY,graph TEXT NOT NULL,schema_version INTEGER NOT NULL DEFAULT 1,ai_made INTEGER NOT NULL DEFAULT 0,ai_reviewed INTEGER NOT NULL DEFAULT 1,ai_client TEXT,created_at TEXT,updated_at TEXT)",
    "CREATE TABLE IF NOT EXISTS ChainRuns(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL UNIQUE,playbook_id INTEGER,chain_name TEXT,mode TEXT NOT NULL,state TEXT NOT NULL,source TEXT,target TEXT,started_at TEXT NOT NULL,ended_at TEXT,data TEXT)",
    "CREATE INDEX IF NOT EXISTS idx_chain_runs_playbook ON ChainRuns(playbook_id,started_at)",
    "CREATE INDEX IF NOT EXISTS idx_chain_runs_started ON ChainRuns(started_at)",
    "CREATE TABLE IF NOT EXISTS ChainRunLogs(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL,seq INTEGER NOT NULL,ts TEXT NOT NULL,node TEXT,level TEXT NOT NULL,kind TEXT NOT NULL,text TEXT,data TEXT)",
    "CREATE INDEX IF NOT EXISTS idx_chain_run_logs_run ON ChainRunLogs(run_id,seq)",
    "CREATE TABLE IF NOT EXISTS ChainDiffBaselines(playbook_id INTEGER NOT NULL,node_id TEXT NOT NULL,target_key TEXT NOT NULL,value TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(playbook_id,node_id,target_key))",
)
def _create_chain_graph_tables(cur):
    for sql in _CHAIN_GRAPH_TABLES:
        try:cur.execute(sql)
        except Exception:pass
def _migrate_chain_callers(cur):
    # v14: action chains get a /caller; chain jobs remember the chain name and why a step was skipped. Additive only.
    for sql in ("ALTER TABLE Playbooks ADD COLUMN caller TEXT","ALTER TABLE TerminalJobs ADD COLUMN skip_reason TEXT","ALTER TABLE TerminalJobs ADD COLUMN chain_name TEXT"):
        try:cur.execute(sql)
        except Exception:pass
    try:
        from Cores import chain_callers as _cc
        cur.execute("SELECT id,name,caller FROM Playbooks ORDER BY id ASC")
        rows=cur.fetchall()
        taken={str(r[2]).lower() for r in rows if r[2]}
        for pid,name,caller in rows:
            if caller:continue
            # Existing chains get a caller from their name so /name works straight away.
            suggestion=_cc.suggest_caller(name,taken)
            taken.add(suggestion)
            cur.execute("UPDATE Playbooks SET caller=? WHERE id=?",(suggestion,pid))
    except Exception:
        pass
    try:cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_playbooks_caller ON Playbooks(caller) WHERE caller IS NOT NULL AND caller<>''")
    except Exception:pass
# v18 (storage rebuild): the JSON stores that used to sit as plaintext files in Data/ live here while encryption at rest is on
# (Cores/doc_store.py), and API keys that are neither in the OS keyring nor session-only (Secrets).
_STORAGE_TABLES=(
    "CREATE TABLE IF NOT EXISTS AppDocs(name TEXT PRIMARY KEY,data TEXT NOT NULL,mtime REAL NOT NULL,size INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS Secrets(name TEXT PRIMARY KEY,value TEXT NOT NULL,hint TEXT,updated_at TEXT)",
    "CREATE TABLE IF NOT EXISTS AuditEvents(id INTEGER PRIMARY KEY AUTOINCREMENT,ts TEXT NOT NULL,event TEXT NOT NULL,detail TEXT,success INTEGER NOT NULL DEFAULT 1)",
    "CREATE INDEX IF NOT EXISTS idx_audit_events_ts ON AuditEvents(ts)",
)
def _create_storage_tables(cur):
    for sql in _STORAGE_TABLES:
        try:cur.execute(sql)
        except Exception:pass
_LOOT_TABLES=(
    "CREATE TABLE IF NOT EXISTS TargetLoot(id INTEGER PRIMARY KEY AUTOINCREMENT,profile_id TEXT NOT NULL,target_id TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,username TEXT NOT NULL DEFAULT '',secret TEXT NOT NULL DEFAULT '',hash_type TEXT NOT NULL DEFAULT '',hashcat_mode INTEGER,source TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',verified INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_target_loot_target ON TargetLoot(profile_id,target_id)",
    "CREATE INDEX IF NOT EXISTS idx_target_loot_kind ON TargetLoot(profile_id,kind)",
)
def _create_loot_tables(cur):
    for sql in _LOOT_TABLES:
        try:cur.execute(sql)
        except Exception:pass
_NOTE_TARGET_TABLES=(
    "CREATE TABLE IF NOT EXISTS NoteTargets(note_id INTEGER NOT NULL,profile_id TEXT NOT NULL,target_id TEXT NOT NULL,PRIMARY KEY(note_id,profile_id,target_id))",
    "CREATE INDEX IF NOT EXISTS idx_note_targets_target ON NoteTargets(profile_id,target_id)",
)
def _create_note_target_tables(cur):
    for sql in _NOTE_TARGET_TABLES:
        try:cur.execute(sql)
        except Exception:pass
_NOTE_ORDER_TABLES=(
    "CREATE TABLE IF NOT EXISTS NoteOrder(note_id INTEGER PRIMARY KEY,position REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS NoteGroupOrder(id INTEGER PRIMARY KEY AUTOINCREMENT,scope TEXT NOT NULL,group_key TEXT NOT NULL,position REAL NOT NULL,UNIQUE(scope,group_key))",
)
def _create_note_order_tables(cur):
    for sql in _NOTE_ORDER_TABLES:
        try:cur.execute(sql)
        except Exception:pass
_AI_REVIEW_TABLES=(
    "CREATE TABLE IF NOT EXISTS AiReviewApprovals(id INTEGER PRIMARY KEY AUTOINCREMENT,dataset_key TEXT NOT NULL,record_id TEXT NOT NULL,source_key TEXT NOT NULL DEFAULT '',source_hash TEXT NOT NULL,content_hash TEXT NOT NULL DEFAULT '',decision TEXT NOT NULL,decided_at TEXT NOT NULL,UNIQUE(dataset_key,record_id))",
    "CREATE INDEX IF NOT EXISTS idx_ai_review_approvals_source ON AiReviewApprovals(dataset_key,source_key)",
)
TARGETS_BACKUP_TABLE_SQL="CREATE TABLE IF NOT EXISTS TargetsV1Backup(workspace_id TEXT NOT NULL,doc_name TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(workspace_id,doc_name))"
RUN_PROFILE_COLUMNS=(("target_id","TEXT"),("profile","TEXT"))
RUN_PROFILE_TABLES=("CommandRuns","TerminalJobs")
def _add_run_profile_columns(cur):
    for table in RUN_PROFILE_TABLES:
        try:_ensure_columns(cur,table,RUN_PROFILE_COLUMNS)
        except Exception:pass
def _create_targets_backup_table(cur):
    try:cur.execute(TARGETS_BACKUP_TABLE_SQL)
    except Exception:pass
def _create_ai_review_tables(cur):
    for sql in _AI_REVIEW_TABLES:
        try:cur.execute(sql)
        except Exception:pass
AI_EXPORT_STEPS=(
    (23,("CREATE TABLE IF NOT EXISTS AiExportHistory(id INTEGER PRIMARY KEY AUTOINCREMENT,export_id TEXT NOT NULL UNIQUE,profile_uid TEXT NOT NULL DEFAULT '',dataset_key TEXT NOT NULL,dataset_name TEXT NOT NULL DEFAULT '',dataset_version TEXT NOT NULL,base_version TEXT,profiles TEXT NOT NULL DEFAULT '[]',settings TEXT NOT NULL DEFAULT '{}',state TEXT NOT NULL,counts TEXT NOT NULL DEFAULT '{}',changes TEXT NOT NULL DEFAULT '{}',manifest_sha256 TEXT NOT NULL DEFAULT '',output_name TEXT NOT NULL DEFAULT '',output_path TEXT NOT NULL DEFAULT '',output_mode TEXT NOT NULL DEFAULT '',encrypted INTEGER NOT NULL DEFAULT 0,message TEXT NOT NULL DEFAULT '',started_at TEXT,finished_at TEXT)","CREATE INDEX IF NOT EXISTS idx_ai_export_history_dataset ON AiExportHistory(dataset_key,state,id)")),
    (24,("CREATE TABLE IF NOT EXISTS AiExportProfiles(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,name TEXT NOT NULL,dataset_key TEXT NOT NULL UNIQUE,config TEXT NOT NULL,key_store TEXT NOT NULL DEFAULT '',key_created_at TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",)),
    (25,("CREATE TABLE IF NOT EXISTS AiSplitAssignments(dataset_key TEXT NOT NULL,group_key TEXT NOT NULL,split TEXT NOT NULL,assigned_at TEXT NOT NULL,PRIMARY KEY(dataset_key,group_key))",)),
    (26,("CREATE TABLE IF NOT EXISTS AiExportRecords(export_id TEXT NOT NULL,record_id TEXT NOT NULL,content_hash TEXT NOT NULL,split TEXT NOT NULL DEFAULT '',PRIMARY KEY(export_id,record_id))",)),
)
PROJECT_TASK_COLUMNS=(("phase","TEXT NOT NULL DEFAULT ''"),("template_uid","TEXT NOT NULL DEFAULT ''"),("template_task","TEXT NOT NULL DEFAULT ''"))
def _add_project_task_columns(cur):_ensure_columns(cur,"ProjectTasks",PROJECT_TASK_COLUMNS)
LAZY_TABLE_STEPS=(
    (35,("CREATE TABLE IF NOT EXISTS AlertMarks(item_key TEXT NOT NULL,channel TEXT NOT NULL,fired_at TEXT NOT NULL,PRIMARY KEY(item_key,channel))",)),
    (36,("CREATE TABLE IF NOT EXISTS AuditEventChain(event_id INTEGER PRIMARY KEY,prev TEXT NOT NULL,hash TEXT NOT NULL)",)),
    (37,("CREATE TABLE IF NOT EXISTS ProfileDrafts(workspace_id TEXT NOT NULL,draft_key TEXT NOT NULL,data TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,saved_at TEXT NOT NULL,PRIMARY KEY(workspace_id,draft_key))",)),
    (38,("CREATE TABLE IF NOT EXISTS ScopeRules(id INTEGER PRIMARY KEY AUTOINCREMENT,owner_kind TEXT NOT NULL,owner_ref TEXT NOT NULL,mode TEXT NOT NULL,type TEXT NOT NULL,value TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL)","CREATE INDEX IF NOT EXISTS idx_scope_rules_owner ON ScopeRules(owner_kind,owner_ref)","CREATE TABLE IF NOT EXISTS ScopeWindows(id INTEGER PRIMARY KEY AUTOINCREMENT,owner_kind TEXT NOT NULL,owner_ref TEXT NOT NULL,days TEXT NOT NULL DEFAULT '[]',start_time TEXT NOT NULL DEFAULT '',end_time TEXT NOT NULL DEFAULT '',tz TEXT NOT NULL DEFAULT 'local',valid_from TEXT NOT NULL DEFAULT '',valid_to TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '')","CREATE TABLE IF NOT EXISTS ScopeSettings(owner_kind TEXT NOT NULL,owner_ref TEXT NOT NULL,enforcement TEXT NOT NULL DEFAULT 'warn',check_typed INTEGER NOT NULL DEFAULT 1,updated_at TEXT NOT NULL,PRIMARY KEY(owner_kind,owner_ref))","CREATE TABLE IF NOT EXISTS ScopeOverrides(id INTEGER PRIMARY KEY AUTOINCREMENT,ts TEXT NOT NULL,workspace_id TEXT NOT NULL DEFAULT '',project_uid TEXT NOT NULL DEFAULT '',target_id TEXT NOT NULL DEFAULT '',path TEXT NOT NULL,hosts TEXT NOT NULL DEFAULT '[]',reasons TEXT NOT NULL DEFAULT '[]',fingerprint TEXT NOT NULL,reason TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT 'user')","CREATE INDEX IF NOT EXISTS idx_scope_overrides_project ON ScopeOverrides(project_uid,ts)")),
    (39,("CREATE TABLE IF NOT EXISTS Tags(id INTEGER PRIMARY KEY AUTOINCREMENT,key TEXT NOT NULL UNIQUE,label TEXT NOT NULL,color TEXT NOT NULL DEFAULT '',description TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)","CREATE TABLE IF NOT EXISTS TagLinks(tag_id INTEGER NOT NULL,kind TEXT NOT NULL,ref TEXT NOT NULL,workspace_id TEXT NOT NULL DEFAULT '',linked_at TEXT NOT NULL,PRIMARY KEY(tag_id,kind,ref))","CREATE INDEX IF NOT EXISTS idx_taglinks_ref ON TagLinks(kind,ref)")),
    (40,("CREATE TABLE IF NOT EXISTS LootChecks(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,loot_id INTEGER NOT NULL,target_id TEXT NOT NULL DEFAULT '',host_record_id TEXT NOT NULL DEFAULT '',host TEXT NOT NULL,service TEXT NOT NULL DEFAULT '',port INTEGER,result TEXT NOT NULL,admin INTEGER NOT NULL DEFAULT 0,source TEXT NOT NULL DEFAULT '',import_id TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',checked_at TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(workspace_id,loot_id,host,service,port))","CREATE INDEX IF NOT EXISTS idx_loot_checks_loot ON LootChecks(workspace_id,loot_id)","CREATE INDEX IF NOT EXISTS idx_loot_checks_host ON LootChecks(workspace_id,host)")),
    (41,(_add_project_task_columns,"CREATE TABLE IF NOT EXISTS ProjectTaskTemplates(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,name TEXT NOT NULL,engagement TEXT NOT NULL DEFAULT '',description TEXT NOT NULL DEFAULT '',data TEXT NOT NULL DEFAULT '[]',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)")),
    (42,("CREATE TABLE IF NOT EXISTS ProjectTime(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,started_at TEXT NOT NULL,ended_at TEXT NOT NULL DEFAULT '',seconds INTEGER NOT NULL DEFAULT 0,source TEXT NOT NULL DEFAULT 'manual',operator TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL)","CREATE INDEX IF NOT EXISTS idx_project_time_project ON ProjectTime(project_id,started_at)")),
    (43,("CREATE TABLE IF NOT EXISTS ProjectElementValues(project_id INTEGER NOT NULL,element_key TEXT NOT NULL,element_name TEXT NOT NULL,value TEXT NOT NULL,secret INTEGER NOT NULL DEFAULT 0,note TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL,PRIMARY KEY(project_id,element_key))",)),
    (44,("CREATE TABLE IF NOT EXISTS ProfileStoreBackups(workspace_id TEXT NOT NULL,kind TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(workspace_id,kind))",)),
    (45,("CREATE TABLE IF NOT EXISTS RunSchedules(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,name TEXT NOT NULL,kind TEXT NOT NULL,chain_id INTEGER,command_id INTEGER,project_uid TEXT NOT NULL DEFAULT '',workspace_id TEXT NOT NULL,target_ids TEXT NOT NULL DEFAULT '[]',spec TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,approval TEXT NOT NULL DEFAULT '{}',state TEXT NOT NULL DEFAULT 'ok',last_run_at TEXT NOT NULL DEFAULT '',next_run_at TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)","CREATE TABLE IF NOT EXISTS RunScheduleLog(id INTEGER PRIMARY KEY AUTOINCREMENT,schedule_id INTEGER NOT NULL,planned_at TEXT NOT NULL,started_at TEXT NOT NULL DEFAULT '',ended_at TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,run_ref TEXT NOT NULL DEFAULT '',summary TEXT NOT NULL DEFAULT '{}',message TEXT NOT NULL DEFAULT '')","CREATE INDEX IF NOT EXISTS idx_run_schedule_log_schedule ON RunScheduleLog(schedule_id,planned_at)")),
    (46,("CREATE TABLE IF NOT EXISTS SyncSpaces(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,project_uid TEXT NOT NULL,folder TEXT NOT NULL,transport TEXT NOT NULL DEFAULT 'folder',device_id TEXT NOT NULL,device_label TEXT NOT NULL DEFAULT '',kdf TEXT NOT NULL,include TEXT NOT NULL DEFAULT '{}',epoch INTEGER NOT NULL DEFAULT 1,last_export_seq INTEGER NOT NULL DEFAULT 0,last_sync_at TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)","CREATE TABLE IF NOT EXISTS SyncPeers(space_id INTEGER NOT NULL,device_id TEXT NOT NULL,label TEXT NOT NULL DEFAULT '',public_key TEXT NOT NULL,last_seq INTEGER NOT NULL DEFAULT 0,last_seen_at TEXT NOT NULL DEFAULT '',revoked INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(space_id,device_id))","CREATE TABLE IF NOT EXISTS SyncRecords(space_id INTEGER NOT NULL,kind TEXT NOT NULL,uid TEXT NOT NULL,local_ref TEXT NOT NULL DEFAULT '',local_hash TEXT NOT NULL DEFAULT '',base_hash TEXT NOT NULL DEFAULT '',remote_hash TEXT NOT NULL DEFAULT '',remote_device TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL,PRIMARY KEY(space_id,kind,uid))","CREATE TABLE IF NOT EXISTS SyncConflicts(id INTEGER PRIMARY KEY AUTOINCREMENT,space_id INTEGER NOT NULL,kind TEXT NOT NULL,uid TEXT NOT NULL,base TEXT NOT NULL DEFAULT '',local TEXT NOT NULL DEFAULT '',remote TEXT NOT NULL DEFAULT '',remote_device TEXT NOT NULL DEFAULT '',detected_at TEXT NOT NULL,resolved_at TEXT NOT NULL DEFAULT '',resolution TEXT NOT NULL DEFAULT '')","CREATE INDEX IF NOT EXISTS idx_sync_records_ref ON SyncRecords(space_id,kind,local_ref)","CREATE INDEX IF NOT EXISTS idx_sync_conflicts_space ON SyncConflicts(space_id,resolved_at)")),
    (47,("CREATE TABLE IF NOT EXISTS TeamChatSettings(key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_at TEXT NOT NULL)","CREATE TABLE IF NOT EXISTS TeamChatPeers(device_id TEXT PRIMARY KEY,label TEXT NOT NULL DEFAULT '',public_key TEXT NOT NULL,spki_sha256 TEXT NOT NULL UNIQUE,cert_pem TEXT NOT NULL,beacon_key TEXT NOT NULL DEFAULT '',address TEXT NOT NULL DEFAULT '',port INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL DEFAULT 'active',allow_secrets INTEGER NOT NULL DEFAULT 0,peer_allows_secrets INTEGER NOT NULL DEFAULT 0,paired_at TEXT NOT NULL,paired_method TEXT NOT NULL DEFAULT 'sas',revoked_at TEXT NOT NULL DEFAULT '',last_seen_at TEXT NOT NULL DEFAULT '')","CREATE TABLE IF NOT EXISTS TeamChatRooms(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,kind TEXT NOT NULL,name TEXT NOT NULL,project_uid TEXT NOT NULL DEFAULT '',owner_device TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,state_sig TEXT NOT NULL DEFAULT '',allow_secrets INTEGER NOT NULL DEFAULT 0,muted INTEGER NOT NULL DEFAULT 0,left_at TEXT NOT NULL DEFAULT '',last_read_id INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)","CREATE INDEX IF NOT EXISTS idx_teamchat_rooms_project ON TeamChatRooms(project_uid)","CREATE TABLE IF NOT EXISTS TeamChatMembers(room_uid TEXT NOT NULL,device_id TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'member',allows_secrets INTEGER NOT NULL DEFAULT 0,joined_at TEXT NOT NULL,removed_at TEXT NOT NULL DEFAULT '',PRIMARY KEY(room_uid,device_id))","CREATE TABLE IF NOT EXISTS TeamChatMessages(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,room_uid TEXT NOT NULL,sender_device TEXT NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL DEFAULT '',ref_uid TEXT NOT NULL DEFAULT '',reply_to TEXT NOT NULL DEFAULT '',sent_at TEXT NOT NULL,received_at TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'received')","CREATE INDEX IF NOT EXISTS idx_teamchat_messages_room ON TeamChatMessages(room_uid,id)","CREATE TABLE IF NOT EXISTS TeamChatReceipts(message_uid TEXT NOT NULL,device_id TEXT NOT NULL,delivered_at TEXT NOT NULL DEFAULT '',read_at TEXT NOT NULL DEFAULT '',PRIMARY KEY(message_uid,device_id))","CREATE TABLE IF NOT EXISTS TeamChatShares(uid TEXT PRIMARY KEY,message_uid TEXT NOT NULL,direction TEXT NOT NULL,kind TEXT NOT NULL,label TEXT NOT NULL DEFAULT '',counts TEXT NOT NULL DEFAULT '{}',secret INTEGER NOT NULL DEFAULT 0,size INTEGER NOT NULL DEFAULT 0,sha256 TEXT NOT NULL DEFAULT '',payload BLOB,state TEXT NOT NULL DEFAULT 'offered',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)","CREATE TABLE IF NOT EXISTS TeamChatFiles(uid TEXT PRIMARY KEY,message_uid TEXT NOT NULL,direction TEXT NOT NULL,name TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,mime TEXT NOT NULL DEFAULT '',chunk_size INTEGER NOT NULL,chunks_total INTEGER NOT NULL,chunks_done INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)","CREATE TABLE IF NOT EXISTS TeamChatFileChunks(file_uid TEXT NOT NULL,idx INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(file_uid,idx))","CREATE TABLE IF NOT EXISTS TeamChatOutbox(id INTEGER PRIMARY KEY AUTOINCREMENT,device_id TEXT NOT NULL,frame_type INTEGER NOT NULL,ref_uid TEXT NOT NULL DEFAULT '',body BLOB NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,expires_at TEXT NOT NULL)","CREATE INDEX IF NOT EXISTS idx_teamchat_outbox_device ON TeamChatOutbox(device_id,id)")),
    (48,("CREATE TABLE IF NOT EXISTS OsintLinks(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,from_ref TEXT NOT NULL,to_ref TEXT NOT NULL,relation TEXT NOT NULL,confidence TEXT NOT NULL DEFAULT 'unrated',source TEXT NOT NULL DEFAULT 'manual',import_id TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',first_seen TEXT NOT NULL,last_seen TEXT NOT NULL,created_by TEXT NOT NULL DEFAULT 'operator',UNIQUE(workspace_id,target_id,from_ref,to_ref,relation))","CREATE INDEX IF NOT EXISTS idx_osint_links_target ON OsintLinks(workspace_id,target_id)","CREATE TABLE IF NOT EXISTS OsintHistory(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,ref TEXT NOT NULL,path TEXT NOT NULL,change TEXT NOT NULL,old_value TEXT NOT NULL DEFAULT '',new_value TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT '',import_id TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT 'operator',at TEXT NOT NULL)","CREATE INDEX IF NOT EXISTS idx_osint_history_target ON OsintHistory(workspace_id,target_id,at)","CREATE TABLE IF NOT EXISTS OsintHeld(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,import_id TEXT NOT NULL DEFAULT '',source TEXT NOT NULL,reason TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL,expires_at TEXT NOT NULL)","CREATE INDEX IF NOT EXISTS idx_osint_held_target ON OsintHeld(workspace_id,target_id)","CREATE TABLE IF NOT EXISTS OsintAuthorizations(workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,project_uid TEXT NOT NULL,reference TEXT NOT NULL,valid_until TEXT NOT NULL,recorded_at TEXT NOT NULL,recorded_by TEXT NOT NULL DEFAULT 'operator',PRIMARY KEY(workspace_id,target_id))","CREATE TABLE IF NOT EXISTS ProjectCloseout(project_id INTEGER PRIMARY KEY,project_uid TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT '{}',started_at TEXT NOT NULL,updated_at TEXT NOT NULL,completed_at TEXT NOT NULL DEFAULT '')","CREATE TABLE IF NOT EXISTS ProjectCloseoutItems(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,origin TEXT NOT NULL DEFAULT 'manual',origin_ref TEXT NOT NULL,category TEXT NOT NULL DEFAULT 'other',description TEXT NOT NULL,target TEXT NOT NULL DEFAULT '',evidence_kind TEXT NOT NULL DEFAULT '',evidence_ref TEXT NOT NULL DEFAULT '',evidence_label TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT 'todo',note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(project_id,origin,origin_ref))","CREATE INDEX IF NOT EXISTS idx_project_closeout_items ON ProjectCloseoutItems(project_id,state)","CREATE TABLE IF NOT EXISTS EvidenceManifests(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_ref TEXT NOT NULL,title TEXT NOT NULL,fingerprint TEXT NOT NULL,manifest TEXT NOT NULL,signature TEXT NOT NULL,folder TEXT NOT NULL DEFAULT '')","CREATE TABLE IF NOT EXISTS ChainDiffBaselines(playbook_id INTEGER NOT NULL,node_id TEXT NOT NULL,target_key TEXT NOT NULL,value TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(playbook_id,node_id,target_key))")),
)
def _create_ai_export_step(cur,statements):
    for sql in statements:
        try:
            if callable(sql):sql(cur)
            else:cur.execute(sql)
        except Exception:pass
def _create_ai_export_tables(cur):
    for _step,statements in AI_EXPORT_STEPS:_create_ai_export_step(cur,statements)
def _create_lazy_tables(cur):
    for _step,statements in LAZY_TABLE_STEPS:_create_ai_export_step(cur,statements)
def _recorded_migrations(cur):
    try:
        cur.execute("SELECT version FROM SchemaMigrations")
        return {int(row[0]) for row in cur.fetchall()}
    except Exception:return set()
JOB_RUNNER_COLUMNS=(("runner_pid","INTEGER"),("runner_result","TEXT"))
def _add_job_runner_columns(cur):
    for name,kind in JOB_RUNNER_COLUMNS:
        try:cur.execute("ALTER TABLE TerminalJobs ADD COLUMN "+name+" "+kind)
        except Exception:pass
ARCHIVE_TABLES=("Notes","Commands","CommandsNotes","Reports","Playbooks","ChainGraphs")
ARCHIVE_COLUMNS=(("archived_at","TEXT"),("archived_reason","TEXT"),("last_used_at","TEXT"))
def _add_archive_columns(cur):
    for table in ARCHIVE_TABLES:
        try:_ensure_columns(cur,table,ARCHIVE_COLUMNS)
        except Exception:pass
        try:cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table.lower()}_archived ON {table}(archived_at)")
        except Exception:pass
_PROJECT_TABLES=(
    "CREATE TABLE IF NOT EXISTS Projects(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,workspace_id TEXT NOT NULL,name TEXT NOT NULL,client TEXT NOT NULL DEFAULT '',code TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'active',color TEXT NOT NULL DEFAULT 'blue',start_date TEXT NOT NULL DEFAULT '',end_date TEXT NOT NULL DEFAULT '',default_target_id TEXT NOT NULL DEFAULT '',default_report_uid TEXT NOT NULL DEFAULT '',scope_note TEXT NOT NULL DEFAULT '',description TEXT NOT NULL DEFAULT '',contacts TEXT NOT NULL DEFAULT '[]',revision INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,archived_at TEXT,archived_reason TEXT,last_used_at TEXT)",
    "CREATE INDEX IF NOT EXISTS idx_projects_workspace ON Projects(workspace_id)",
    "CREATE TABLE IF NOT EXISTS ProjectLinks(project_id INTEGER NOT NULL,kind TEXT NOT NULL,ref TEXT NOT NULL,label TEXT NOT NULL DEFAULT '',position INTEGER NOT NULL DEFAULT 0,linked_at TEXT NOT NULL,linked_by TEXT NOT NULL DEFAULT 'user',PRIMARY KEY(project_id,kind,ref))",
    "CREATE INDEX IF NOT EXISTS idx_project_links_ref ON ProjectLinks(kind,ref)",
    "CREATE TABLE IF NOT EXISTS ProjectTasks(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,title TEXT NOT NULL,done INTEGER NOT NULL DEFAULT 0,due TEXT NOT NULL DEFAULT '',position INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,done_at TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS idx_project_tasks_project ON ProjectTasks(project_id,position)",
    "CREATE TABLE IF NOT EXISTS ProjectEvents(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,ts TEXT NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',ref_kind TEXT NOT NULL DEFAULT '',ref TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT 'user')",
    "CREATE INDEX IF NOT EXISTS idx_project_events_project ON ProjectEvents(project_id,ts)",
)
PROJECT_UID_COLUMNS=(("TerminalJobs","project_uid"),("CommandRuns","project_uid"),("ReportEvidence","project_uid"))
def _create_project_tables(cur):
    for sql in _PROJECT_TABLES:
        try:cur.execute(sql)
        except Exception:pass
def _add_project_uid_columns(cur):
    for table,column in PROJECT_UID_COLUMNS:
        try:_ensure_columns(cur,table,((column,"TEXT"),))
        except Exception:pass
        try:cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table.lower()}_project ON {table}({column})")
        except Exception:pass
def _upgrade_pre_3_0(cur,now):
    try:_ensure_columns(cur,"AppDocs",(("mtime","REAL NOT NULL DEFAULT 0"),("size","INTEGER NOT NULL DEFAULT 0")))
    except Exception:pass
    recorded=_recorded_migrations(cur)
    for step,statements in AI_EXPORT_STEPS:
        if step in recorded:continue
        _create_ai_export_step(cur,statements)
        _record_migration(cur,step,now)
def apply_migrations(con):
    try:
        cur=con.cursor()
    except Exception:
        return
    try:
        cur.execute("PRAGMA user_version")
        row=cur.fetchone()
        ver=int(row[0]) if row and str(row[0]).isdigit() else 0
    except Exception:
        ver=0
    start_ver=ver
    now=datetime.now(timezone.utc).isoformat()
    try:
        cur.execute("CREATE TABLE IF NOT EXISTS SchemaMigrations(version INTEGER PRIMARY KEY,applied_at TEXT)")
    except Exception:
        pass
    if ver<1:
        _record_migration(cur,1,now)
        ver=1
    if ver<2:
        try:
            cur.execute("CREATE TABLE IF NOT EXISTS NotesHistory(id INTEGER PRIMARY KEY AUTOINCREMENT,note_id INTEGER,note_name TEXT,group_name TEXT,content TEXT,action TEXT,action_at TEXT)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notes_hist_note_id ON NotesHistory(note_id)")
        except Exception:
            pass
        try:
            cur.execute("CREATE TABLE IF NOT EXISTS CommandsNotesHistory(id INTEGER PRIMARY KEY AUTOINCREMENT,cmd_id INTEGER,note_name TEXT,category TEXT,sub_category TEXT,command TEXT,tags TEXT,description TEXT,action TEXT,action_at TEXT)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmdn_hist_cmd_id ON CommandsNotesHistory(cmd_id)")
        except Exception:
            pass
        try:
            cur.execute("CREATE TABLE IF NOT EXISTS CommandsHistory(id INTEGER PRIMARY KEY AUTOINCREMENT,cmd_id INTEGER,note_id INTEGER,note_name TEXT,cmd_note_title TEXT,category TEXT,sub_category TEXT,description TEXT,tags TEXT,command TEXT,action TEXT,action_at TEXT)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmd_hist_cmd_id ON CommandsHistory(cmd_id)")
        except Exception:
            pass
        _record_migration(cur,2,now)
        ver=2
    if ver<3:
        try:
            _ensure_columns(cur,"Notes",(
                ("note_name","TEXT"),
                ("content","TEXT"),
                ("created_at","TEXT"),
                ("updated_at","TEXT"),
            ))
        except Exception:
            pass
        try:
            _ensure_columns(cur,"CommandsNotes",(
                ("note_name","TEXT"),
                ("category","TEXT"),
                ("sub_category","TEXT"),
                ("command","TEXT"),
                ("tags","TEXT"),
                ("description","TEXT"),
                ("created_at","TEXT"),
                ("updated_at","TEXT"),
            ))
        except Exception:
            pass
        try:
            _ensure_columns(cur,"Commands",(
                ("note_id","INTEGER"),
                ("note_name","TEXT"),
                ("cmd_note_title","TEXT"),
                ("category","TEXT"),
                ("sub_category","TEXT"),
                ("description","TEXT"),
                ("tags","TEXT"),
                ("command","TEXT"),
                ("created_at","TEXT"),
                ("updated_at","TEXT"),
            ))
        except Exception:
            pass
        _record_migration(cur,3,now)
        ver=3
    if ver<4:
        _dedupe_notes_for_unique_name(cur,con)
        try:
            cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_notes_name ON Notes(note_name)")
        except Exception:
            pass
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notes_note_name ON Notes(note_name)")
        except Exception:
            pass
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notes_updated ON Notes(updated_at)")
        except Exception:
            pass
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmdn_note_name ON CommandsNotes(note_name)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmdn_category ON CommandsNotes(category)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmdn_sub_category ON CommandsNotes(sub_category)")
        except Exception:
            pass
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmd_note_id ON Commands(note_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmd_note_name ON Commands(note_name)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmd_category ON Commands(category)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cmd_sub_category ON Commands(sub_category)")
        except Exception:
            pass
        _record_migration(cur,4,now)
        ver=4
    if ver<5:
        try:
            _ensure_columns(cur,"Notes",(
                ("group_name","TEXT"),
            ))
        except Exception:
            pass
        try:
            _ensure_columns(cur,"NotesHistory",(
                ("group_name","TEXT"),
            ))
        except Exception:
            pass
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notes_group_name ON Notes(group_name)")
        except Exception:
            pass
        _record_migration(cur,5,now)
        ver=5
    if ver<6:
        try:
            cur.execute("CREATE TABLE IF NOT EXISTS RecycleBin(id INTEGER PRIMARY KEY AUTOINCREMENT,entity_type TEXT NOT NULL,entity_key TEXT,label TEXT,payload TEXT NOT NULL,source TEXT,deleted_at TEXT NOT NULL,expires_at TEXT NOT NULL)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_recycle_type ON RecycleBin(entity_type)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_recycle_deleted_at ON RecycleBin(deleted_at)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_recycle_expires_at ON RecycleBin(expires_at)")
        except Exception:
            pass
        _record_migration(cur,6,now)
        ver=6
    if ver<7:
        try:
            _ensure_columns(cur,"Notes",(
                ("tags","TEXT"),
            ))
        except Exception:
            pass
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notes_tags ON Notes(tags)")
        except Exception:
            pass
        _record_migration(cur,7,now)
        ver=7
    if ver<8:
        try:
            _ensure_columns(cur,"CommandsNotes",(
                ("command_type","TEXT DEFAULT 'other'"),
            ))
        except Exception:
            pass
        try:
            _ensure_columns(cur,"Commands",(
                ("command_type","TEXT DEFAULT 'other'"),
            ))
        except Exception:
            pass
        _record_migration(cur,8,now)
        ver=8
    if ver<9:
        try:
            _ensure_columns(cur,"CommandsNotes",(
                ("noise_level","TEXT DEFAULT 'normal'"),
            ))
        except Exception:
            pass
        try:
            _ensure_columns(cur,"Commands",(
                ("noise_level","TEXT DEFAULT 'normal'"),
            ))
        except Exception:
            pass
        try:
            cur.execute("CREATE TABLE IF NOT EXISTS CommandRuns(id INTEGER PRIMARY KEY AUTOINCREMENT,command_id INTEGER,src TEXT,text TEXT,target_snapshot TEXT,ran_at TEXT NOT NULL)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_command_runs_cmd ON CommandRuns(command_id,src)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_command_runs_ran_at ON CommandRuns(ran_at)")
        except Exception:
            pass
        _record_migration(cur,9,now)
        ver=9
    if ver<10:
        try:
            cur.execute("CREATE TABLE IF NOT EXISTS Playbooks(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,created_at TEXT,updated_at TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS PlaybookSteps(id INTEGER PRIMARY KEY AUTOINCREMENT,playbook_id INTEGER NOT NULL,command_id INTEGER NOT NULL,command_src TEXT NOT NULL,position INTEGER NOT NULL)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_playbook_steps_playbook ON PlaybookSteps(playbook_id,position)")
        except Exception:
            pass
        _record_migration(cur,10,now)
        ver=10
    if ver<11:
        try:
            cur.execute("CREATE TABLE IF NOT EXISTS TerminalJobs(id INTEGER PRIMARY KEY AUTOINCREMENT,job_key TEXT NOT NULL UNIQUE,session_id TEXT,label TEXT,command TEXT,source TEXT,state TEXT NOT NULL,exit_code INTEGER,started_at TEXT NOT NULL,ended_at TEXT,cwd TEXT,bytes_out INTEGER DEFAULT 0)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_terminal_jobs_started ON TerminalJobs(started_at)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_terminal_jobs_state ON TerminalJobs(state)")
        except Exception:
            pass
        _record_migration(cur,11,now)
        ver=11
    if ver<12:
        try:
            cur.execute("ALTER TABLE TerminalJobs ADD COLUMN chain_id TEXT")
        except Exception:
            pass
        try:
            cur.execute("ALTER TABLE TerminalJobs ADD COLUMN chain_pos INTEGER")
        except Exception:
            pass
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS idx_terminal_jobs_chain ON TerminalJobs(chain_id,chain_pos)")
        except Exception:
            pass
        _record_migration(cur,12,now)
        ver=12
    if ver<13:
        _create_reporting_tables(cur)
        _record_migration(cur,13,now)
        ver=13
    if ver<14:
        _migrate_chain_callers(cur)
        _record_migration(cur,14,now)
        ver=14
    if ver<15:
        _create_cve_tables(cur)
        _record_migration(cur,15,now)
        ver=15
    if ver<16:
        _create_chain_graph_tables(cur)
        _record_migration(cur,16,now)
        ver=16
    if ver<17:
        # Report scope from Targets: two new tables in _REPORTING_TABLES. Additive only.
        _create_reporting_tables(cur)
        _record_migration(cur,17,now)
        ver=17
    if ver<18:
        _create_storage_tables(cur)
        _record_migration(cur,18,now)
        ver=18
    if ver<19:
        _create_loot_tables(cur)
        _record_migration(cur,19,now)
        ver=19
    if ver<20:
        _create_note_target_tables(cur)
        _record_migration(cur,20,now)
        ver=20
    if ver<21:
        _add_job_runner_columns(cur)
        _record_migration(cur,21,now)
        ver=21
    if ver<22:
        _create_ai_review_tables(cur)
        _record_migration(cur,22,now)
        ver=22
    if ver<30:
        _add_archive_columns(cur)
        _record_migration(cur,30,now)
        ver=30
    if ver<31:
        _create_note_order_tables(cur)
        _record_migration(cur,31,now)
        ver=31
    if ver<32:
        _create_targets_backup_table(cur)
        _record_migration(cur,32,now)
        ver=32
    if ver<33:
        _add_run_profile_columns(cur)
        _record_migration(cur,33,now)
        ver=33
    if ver<34:
        _create_project_tables(cur)
        _add_project_uid_columns(cur)
        _record_migration(cur,34,now)
        ver=34
    for step,statements in LAZY_TABLE_STEPS:
        if ver>=step:continue
        _create_ai_export_step(cur,statements)
        _record_migration(cur,step,now)
        ver=step
    if start_ver<FIRST_3X_SCHEMA_VERSION:_upgrade_pre_3_0(cur,now)
    # Writing user_version rewrites the DB header (new mtime) even when unchanged; Mini and the targets cache poll that mtime.
    if start_ver!=DB_SCHEMA_VERSION:
        try:
            cur.execute(f"PRAGMA user_version={DB_SCHEMA_VERSION}")
        except Exception:
            pass
    try:
        con.commit()
    except Exception:
        pass
def ensure_schema(con):
    if _LOCKED:raise DatabaseLocked(LOCKED_MESSAGE)
    if at_rest_locked():raise DatabaseLocked(ENCRYPTED_MESSAGE)
    cur=con.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS Notes(id INTEGER PRIMARY KEY AUTOINCREMENT,note_name TEXT,group_name TEXT,tags TEXT,content TEXT,created_at TEXT,updated_at TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS CommandsNotes(id INTEGER PRIMARY KEY AUTOINCREMENT,note_name TEXT,category TEXT,sub_category TEXT,command TEXT,tags TEXT,description TEXT,command_type TEXT DEFAULT 'other',noise_level TEXT DEFAULT 'normal',created_at TEXT,updated_at TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS Commands(id INTEGER PRIMARY KEY AUTOINCREMENT,note_id INTEGER,note_name TEXT,cmd_note_title TEXT,category TEXT,sub_category TEXT,description TEXT,tags TEXT,command TEXT,command_type TEXT DEFAULT 'other',noise_level TEXT DEFAULT 'normal',created_at TEXT,updated_at TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS RecycleBin(id INTEGER PRIMARY KEY AUTOINCREMENT,entity_type TEXT NOT NULL,entity_key TEXT,label TEXT,payload TEXT NOT NULL,source TEXT,deleted_at TEXT NOT NULL,expires_at TEXT NOT NULL)")
    cur.execute("CREATE TABLE IF NOT EXISTS CommandRuns(id INTEGER PRIMARY KEY AUTOINCREMENT,command_id INTEGER,src TEXT,text TEXT,target_snapshot TEXT,ran_at TEXT NOT NULL,target_id TEXT,profile TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS Playbooks(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,created_at TEXT,updated_at TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS TerminalJobs(id INTEGER PRIMARY KEY AUTOINCREMENT,job_key TEXT NOT NULL UNIQUE,session_id TEXT,label TEXT,command TEXT,source TEXT,state TEXT NOT NULL,exit_code INTEGER,started_at TEXT NOT NULL,ended_at TEXT,cwd TEXT,bytes_out INTEGER DEFAULT 0)")
    cur.execute("CREATE TABLE IF NOT EXISTS PlaybookSteps(id INTEGER PRIMARY KEY AUTOINCREMENT,playbook_id INTEGER NOT NULL,command_id INTEGER NOT NULL,command_src TEXT NOT NULL,position INTEGER NOT NULL)")
    _create_reporting_tables(cur)
    _create_chain_graph_tables(cur)
    _create_storage_tables(cur)
    _create_loot_tables(cur)
    _create_note_target_tables(cur)
    _create_note_order_tables(cur)
    _create_targets_backup_table(cur)
    _create_ai_review_tables(cur)
    _create_ai_export_tables(cur)
    _create_project_tables(cur)
    _create_lazy_tables(cur)
    apply_migrations(con)
    try:
        con.commit()
    except Exception:
        pass
