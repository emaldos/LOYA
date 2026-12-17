import json,os,re,threading,time
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import db_driver as _db_driver
from Cores import doc_store as _doc_store
ITEM_LIMIT=20
SAMPLE_IDS=5
SQLITE_ROWS=50
STATES=("ok","info","warn","bad")
RELATIONS=(
    ("ReportSections","report_id","Reports","id","report"),
    ("ReportFindings","report_id","Reports","id","report"),
    ("ReportVersions","report_id","Reports","id","report"),
    ("ReportTargets","report_id","Reports","id","report"),
    ("ReportFindingTargets","finding_id","ReportFindings","id","finding"),
    ("ReportEvidenceEvents","evidence_id","ReportEvidence","id","evidence item"),
    ("PlaybookSteps","playbook_id","Playbooks","id","action chain"),
    ("ChainGraphs","playbook_id","Playbooks","id","action chain"),
    ("ChainRunLogs","run_id","ChainRuns","run_id","chain run"),
    ("Commands","note_id","Notes","id","note"),
    ("NoteTargets","note_id","Notes","id","note"),
    ("NoteOrder","note_id","Notes","id","note"),
    ("ProjectLinks","project_id","Projects","id","project"),
    ("ProjectTasks","project_id","Projects","id","project"),
    ("ProjectEvents","project_id","Projects","id","project"),
    ("ProjectTime","project_id","Projects","id","project"),
    ("ProjectElementValues","project_id","Projects","id","project"),
    ("ProjectCloseout","project_id","Projects","id","project"),
    ("ProjectCloseoutItems","project_id","Projects","id","project"),
    ("TagLinks","tag_id","Tags","id","tag"),
    ("LootChecks","loot_id","TargetLoot","id","loot item"),
    ("RunScheduleLog","schedule_id","RunSchedules","id","schedule"),
    ("SyncPeers","space_id","SyncSpaces","id","sync space"),
    ("SyncRecords","space_id","SyncSpaces","id","sync space"),
    ("SyncConflicts","space_id","SyncSpaces","id","sync space"),
    ("TeamChatMembers","room_uid","TeamChatRooms","uid","chat room"),
    ("TeamChatMessages","room_uid","TeamChatRooms","uid","chat room"),
    ("TeamChatFileChunks","file_uid","TeamChatFiles","uid","shared file"),
    ("AuditEventChain","event_id","AuditEvents","id","audit event"),
    ("AiExportRecords","export_id","AiExportHistory","export_id","AI export"),
)
COMMAND_SOURCES=("Commands","CommandsNotes")
JSON_COLUMNS=(
    ("AppDocs","data"),("Reports","meta"),("Reports","branding"),("Reports","options"),("ReportFindings","data"),("FindingLibrary","data"),
    ("ReportTemplates","data"),("ReportVersions","snapshot"),("ChainGraphs","graph"),("ChainRuns","data"),("RecycleBin","payload"),
    ("ProfileDrafts","data"),("Projects","contacts"),("ProjectTaskTemplates","data"),("AiExportProfiles","config"),("RunSchedules","spec"),
    ("RunSchedules","target_ids"),("EvidenceManifests","manifest"),
)
ATTACHMENT_RX=re.compile(r'data-attachment-id="([0-9A-Fa-f]{8,32})"')
_LAST={"report":None}
_LOCK=threading.Lock()
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _check(check_id,title,state,detail,items=()):
    items=list(items)
    return {"id":check_id,"title":title,"state":state,"detail":detail,"count":len(items),"items":items[:ITEM_LIMIT]}
def _plural(count,word):return f"{count} {word}{'' if count==1 else 's'}"
def _quote(name):return '"'+str(name).replace('"','""')+'"'
def _tables(con):return {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
def _columns(con,table):return {row[1] for row in con.execute(f"PRAGMA table_info({_quote(table)})")}
def _sqlite_check(con,encrypted):
    rows=[str(row[0]) for row in con.execute(f"PRAGMA integrity_check({SQLITE_ROWS})").fetchall()]
    problems=[] if rows==["ok"] else rows
    if encrypted:
        try:problems+=["Encrypted page "+" ".join(str(part) for part in row) for row in con.execute("PRAGMA cipher_integrity_check").fetchall()]
        except Exception:pass
    if not problems:return _check("sqlite","SQLite integrity check","ok","SQLite found no damage in the database file.")
    return _check("sqlite","SQLite integrity check","bad","SQLite found damage in the database file. Restore the last good backup or rollback copy.",problems)
def _relation_check(con,tables):
    items=[];checked=0
    for child,column,parent,parent_column,label in RELATIONS:
        if child not in tables or parent not in tables:continue
        if column not in _columns(con,child) or parent_column not in _columns(con,parent):continue
        checked+=1
        where=f"c.{_quote(column)} IS NOT NULL AND c.{_quote(column)}<>'' AND NOT EXISTS(SELECT 1 FROM {_quote(parent)} p WHERE p.{_quote(parent_column)}=c.{_quote(column)})"
        count=con.execute(f"SELECT COUNT(*) FROM {_quote(child)} c WHERE {where}").fetchone()[0]
        if not count:continue
        sample=[str(row[0]) for row in con.execute(f"SELECT c.rowid FROM {_quote(child)} c WHERE {where} ORDER BY c.rowid LIMIT {SAMPLE_IDS}")]
        items.append(f"{child}: {_plural(count,'row')} point at a {label} that is not there (row {', '.join(sample)}{', ...' if count>len(sample) else ''})")
    if not items:return _check("orphans","Rows without their parent","ok",f"Every row points at a parent that exists ({_plural(checked,'link')} checked).")
    return _check("orphans","Rows without their parent","warn","Some rows point at a parent that is gone. LOYA does not change them; restore a backup if something you need is missing.",items)
def _reference_check(con,tables):
    if "PlaybookSteps" not in tables:return _check("references","Chain steps and their commands","ok","No action chain steps yet.")
    items=[]
    for source in COMMAND_SOURCES:
        if source not in tables:continue
        rows=con.execute(f"SELECT s.id,s.playbook_id FROM PlaybookSteps s WHERE s.command_src=? AND NOT EXISTS(SELECT 1 FROM {_quote(source)} c WHERE c.id=s.command_id) ORDER BY s.id",(source,)).fetchall()
        items+=[f"Chain {row[1]}, step {row[0]}: its command ({source}) is gone" for row in rows]
    if not items:return _check("references","Chain steps and their commands","ok","Every chain step points at a command that exists.")
    return _check("references","Chain steps and their commands","warn","Some action chain steps point at a command that was deleted. Open the chain and pick another command or remove the step.",items)
def _json_check(con,tables):
    items=[];checked=0
    for table,column in JSON_COLUMNS:
        if table not in tables or column not in _columns(con,table):continue
        checked+=1
        key="name" if table=="AppDocs" else "rowid"
        for ref,value in con.execute(f"SELECT {key},{_quote(column)} FROM {_quote(table)} WHERE {_quote(column)} IS NOT NULL AND {_quote(column)}<>''"):
            if isinstance(value,bytes):value=value.decode("utf-8","replace")
            try:json.loads(value)
            except (TypeError,ValueError):items.append(f"{table}.{column}: {'document' if key=='name' else 'row'} {ref} does not parse")
    if not items:return _check("json","Stored JSON","ok",f"All stored JSON parses ({_plural(checked,'column')} checked).")
    return _check("json","Stored JSON","bad","Some stored JSON does not parse, so the screens that read it show defaults instead. Restore a backup to get it back.",items)
def _doc_files_check():
    if _common_db.encryption_configured():return _check("documents","Data files","ok","With encryption at rest on, the data documents live in the database and are part of the JSON check.")
    items=[];count=0
    for rel,path in _doc_store.iter_files():
        count+=1
        try:
            with open(path,"r",encoding="utf-8-sig") as handle:json.load(handle)
        except (OSError,ValueError):items.append(f"Data/{rel} does not parse")
    settings=os.path.join(_common_db.data_dir(),"settings.json")
    if os.path.isfile(settings):
        count+=1
        try:
            with open(settings,"r",encoding="utf-8-sig") as handle:
                if not isinstance(json.load(handle),dict):raise ValueError()
        except (OSError,ValueError):items.append("Data/settings.json does not parse")
    if not items:return _check("documents","Data files","ok",f"{_plural(count,'data file')} parse.")
    return _check("documents","Data files","bad","Some data files do not parse. Restore a backup or rollback copy to get them back.",items)
def _attachment_ids():
    root=os.path.join(_common_db.data_dir(),"Attachments")
    found=set()
    try:folders=os.listdir(root)
    except OSError:return found
    for folder in folders:
        full=os.path.join(root,folder)
        if not os.path.isdir(full):continue
        try:names=os.listdir(full)
        except OSError:continue
        found.update(name.split(".",1)[0].lower() for name in names)
    return found
def _attachment_check(con,tables):
    if "Notes" not in tables:return _check("attachments","Attachments","ok","No notes yet.")
    present=_attachment_ids();items=[];referenced=0
    for note_id,content in con.execute("SELECT id,content FROM Notes WHERE content LIKE '%data-attachment-id%' ORDER BY id"):
        for attachment in sorted({match.lower() for match in ATTACHMENT_RX.findall(content or "")}):
            referenced+=1
            if attachment not in present:items.append(f"Note {note_id}: attachment {attachment} has no file in Data/Attachments")
    if not items:return _check("attachments","Attachments","ok",f"Every attachment a note uses has its file ({_plural(referenced,'attachment')} checked).")
    return _check("attachments","Attachments","warn","Some notes use an attachment whose file is missing. Restore a backup to get the files back.",items)
def _workspace_ids():
    from Cores import target_profiles as _profiles
    found=_doc_store.read_json(_profiles._profiles_index_path(),None)
    ids=[str(row.get("id")).strip() for row in found if isinstance(row,dict) and str(row.get("id") or "").strip()] if isinstance(found,list) else []
    return ids or ["default"]
def _shard_check():
    from Cores.Services.profiles import shards as _shards
    items=[];count=0
    for workspace in _workspace_ids():
        try:state=_shards.status(workspace)
        except Exception as error:
            items.append(f"Workspace {workspace}: its targets could not be read ({type(error).__name__})");continue
        count+=1
        if state.get("damage"):items.append(f"Workspace {workspace}: part of its split targets document is damaged")
        elif state.get("last_error"):items.append(f"Workspace {workspace}: the last split of its targets failed")
    if not items:return _check("targets","Targets documents","ok",f"{_plural(count,'workspace')} read without problems.")
    return _check("targets","Targets documents","warn","Some targets documents report damage. Settings > Targets storage shows the details.",items)
def _overall(checks):
    worst="ok"
    for check in checks:
        if STATES.index(check["state"])>STATES.index(worst):worst=check["state"]
    return worst
def _safe(checks,check_id,title,function,*arguments):
    try:checks.append(function(*arguments))
    except _common_db.DatabaseLocked:raise
    except Exception as error:checks.append(_check(check_id,title,"warn",f"This check could not run ({type(error).__name__}: {error})."))
def run(file_checks_only=False):
    started=time.time()
    report={"started_at":_now(),"state":"ok","seconds":0,"checks":[],"tables":0,"database":"missing","encrypted":False}
    checks=report["checks"]
    path=_common_db.db_path()
    kind=_db_driver.file_kind(path)
    report["encrypted"]=kind=="encrypted"
    database_ready=kind in ("plain","encrypted") and not _common_db.db_locked() and not file_checks_only
    if kind in ("missing","empty"):checks.append(_check("sqlite","SQLite integrity check","info","There is no database yet."))
    elif not database_ready:
        report["database"]="locked"
        checks.append(_check("sqlite","SQLite integrity check","info","The database is encrypted or LOYA NG is locked, so the database checks did not run. Unlock LOYA NG and run the check from Settings > Backup."))
    else:
        report["database"]="checked"
        con=_common_db.connect(path,timeout=10)
        try:
            tables=_tables(con)
            report["tables"]=len(tables)
            _safe(checks,"sqlite","SQLite integrity check",_sqlite_check,con,report["encrypted"])
            _safe(checks,"orphans","Rows without their parent",_relation_check,con,tables)
            _safe(checks,"references","Chain steps and their commands",_reference_check,con,tables)
            _safe(checks,"json","Stored JSON",_json_check,con,tables)
            _safe(checks,"attachments","Attachments",_attachment_check,con,tables)
        finally:con.close()
    _safe(checks,"documents","Data files",_doc_files_check)
    if database_ready or not _common_db.encryption_configured():_safe(checks,"targets","Targets documents",_shard_check)
    report["state"]=_overall(checks)
    report["seconds"]=round(time.time()-started,2)
    if not file_checks_only:
        with _LOCK:_LAST["report"]=report
    return report
def last():
    with _LOCK:return _LAST["report"]
def summary_line(report):
    problems=[check for check in report["checks"] if check["state"] in ("warn","bad")]
    if not problems:return "Data check: no problems found."
    return f"Data check: {_plural(sum(max(1,check['count']) for check in problems),'problem')} in {', '.join(check['title'] for check in problems)}."
def report_text(report):
    lines=["LOYA NG data check","Run at: "+report["started_at"]+f" ({report['seconds']} s)","Database: "+report["database"]+(" (encrypted)" if report["encrypted"] else "")+(f", {report['tables']} tables" if report["tables"] else ""),summary_line(report)]
    for check in report["checks"]:
        lines.append(f"[{check['state']}] {check['title']}: {check['detail']}")
        lines+=["    "+item for item in check["items"]]
        if check["count"]>len(check["items"]):lines.append(f"    ... and {check['count']-len(check['items'])} more")
    return "\n".join(lines)
