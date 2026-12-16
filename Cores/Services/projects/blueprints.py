import json,re,threading,uuid
from datetime import date,timedelta
from Cores import common_db as _common_db
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
from Cores.Services.projects import templates as _templates
UID_PREFIX="pb_"
UID_PATTERN=re.compile(r"^pb_[0-9a-f]{16}$")
NAME_MAX=120
DESCRIPTION_MAX=2000
BLUEPRINTS_MAX=200
CHAINS_MAX=200
RULES_MAX=500
REPORT_TEMPLATE_MAX=80
REPORT_REF_KIND="report_template"
NOT_FOUND="Project template not found."
NAME_TAKEN="A project template with that name already exists."
TABLES=("CREATE TABLE IF NOT EXISTS ProjectBlueprints(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,name TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',data TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",)
COLUMNS=("uid","name","description","data","created_at","updated_at")
_ready=set()
_schema_lock=threading.Lock()
def _text(value):return _model.text(value)
def ensure(con):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _schema_lock:
        if key in _ready:return
        for statement in TABLES:con.execute(statement)
        con.commit()
        _ready.add(key)
def forget():
    with _schema_lock:_ready.clear()
class _Connection:
    def __enter__(self):
        self.inner=_store.connection()
        con=self.inner.__enter__()
        try:ensure(con)
        except Exception:
            self.inner.__exit__(None,None,None)
            raise
        return con
    def __exit__(self,kind,value,trace):return self.inner.__exit__(kind,value,trace)
def connection():return _Connection()
def _audit(event,detail):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,True)
    except Exception:pass
def _scope_store():
    try:
        from Cores.Services.scope import store as _scope
        return _scope
    except Exception:return None
def due_rule(due,start_date):
    if not _model.valid_date(due) or not _text(due) or not _model.valid_date(start_date) or not _text(start_date):return ""
    days=(date.fromisoformat(_text(due))-date.fromisoformat(_text(start_date))).days
    if abs(days)>999:return ""
    return "start" if not days else f"start{'+' if days>0 else '-'}{abs(days)}"
def _clean_tasks(items):
    out=[]
    for item in items if isinstance(items,list) else []:
        if not isinstance(item,dict):continue
        try:title=_model.normalize_task_title(item.get("title"))
        except ValueError:continue
        try:rule=_templates.normalize_due_rule(item.get("due"))
        except ValueError:rule=""
        try:phase=_model.normalize_phase(item.get("phase"))
        except ValueError:phase=""
        out.append({"title":title,"phase":phase,"due":rule})
        if len(out)>=_model.TASKS_MAX:break
    return out
def _clean_scope(raw):
    raw=raw if isinstance(raw,dict) else {}
    settings=raw.get("settings") if isinstance(raw.get("settings"),dict) else {}
    windows=[{"days":[day for day in item.get("days") or [] if isinstance(day,str)][:7],"start_time":_text(item.get("start_time"))[:5],"end_time":_text(item.get("end_time"))[:5],"tz":_text(item.get("tz"))[:40] or "local"} for item in raw.get("windows") or [] if isinstance(item,dict)][:50]
    rules=[{"mode":_text(item.get("mode"))[:20],"type":_text(item.get("type"))[:20],"value":_text(item.get("value"))[:500],"note":_text(item.get("note"))[:300]} for item in raw.get("rules") or [] if isinstance(item,dict) and _text(item.get("value"))][:RULES_MAX]
    return {"settings":{"enforcement":_text(settings.get("enforcement"))[:20],"check_typed":bool(settings.get("check_typed"))},"windows":windows,"rules":rules,"has_settings":bool(raw.get("has_settings"))}
def clean_data(raw):
    raw=raw if isinstance(raw,dict) else {}
    chains=[{"ref":_text(item.get("ref"))[:_model.REF_MAX],"label":_text(item.get("label"))[:_model.LABEL_MAX]} for item in raw.get("chains") or [] if isinstance(item,dict) and _text(item.get("ref"))][:CHAINS_MAX]
    try:duration=max(0,min(3660,int(raw.get("duration_days") or 0)))
    except (TypeError,ValueError):duration=0
    return {"color":_text(raw.get("color")) if _text(raw.get("color")) in _model.COLORS else "blue","tasks":_clean_tasks(raw.get("tasks")),"chains":chains,"report_template":re.sub(r"[^A-Za-z0-9_.:-]","",_text(raw.get("report_template")))[:REPORT_TEMPLATE_MAX],"scope":_clean_scope(raw.get("scope")),"duration_days":duration}
def _view(row,full=False):
    stored=dict(zip(COLUMNS,row))
    data=clean_data(_store._loads(stored["data"],{}))
    out={"uid":stored["uid"],"name":stored["name"],"description":stored["description"] or "","created_at":stored["created_at"],"updated_at":stored["updated_at"],"counts":{"tasks":len(data["tasks"]),"chains":len(data["chains"]),"scope_rules":len(data["scope"]["rules"]),"windows":len(data["scope"]["windows"])},"report_template":data["report_template"],"duration_days":data["duration_days"],"color":data["color"],"holds_scope_rules":bool(data["scope"]["rules"])}
    if full:out["data"]=data
    return out
def _row(cur,uid):
    uid=_text(uid)
    row=cur.execute("SELECT "+",".join(COLUMNS)+" FROM ProjectBlueprints WHERE uid=?",(uid,)).fetchone() if UID_PATTERN.match(uid) else None
    if not row:raise ValueError(NOT_FOUND)
    return row
def list_blueprints():
    with connection() as con:return [_view(row) for row in con.execute("SELECT "+",".join(COLUMNS)+" FROM ProjectBlueprints ORDER BY name COLLATE NOCASE").fetchall()]
def get(uid):
    with connection() as con:return _view(_row(con.cursor(),uid),True)
def _clean_name(value):
    name=" ".join(_text(value).split())[:NAME_MAX]
    if not name:raise ValueError("Give the project template a name.")
    return name
def _report_template(cur,project):
    if not _common_db.table_cols(cur,"Reports"):return ""
    row=cur.execute("SELECT template_id FROM Reports WHERE uid=?",(_text(project["default_report_uid"]),)).fetchone() if _text(project["default_report_uid"]) else None
    if not row:row=cur.execute("SELECT r.template_id FROM ProjectLinks l JOIN Reports r ON r.uid=l.ref WHERE l.project_id=? AND l.kind='report' ORDER BY l.position,l.linked_at LIMIT 1",(int(project["id"]),)).fetchone()
    return _text(row[0]) if row else ""
def _scope_of(project_uid,include_rules):
    scope=_scope_store()
    if scope is None:return {}
    try:state=scope.get("project",project_uid)
    except Exception:return {}
    settings=state.get("settings") or {}
    return {"settings":settings,"windows":state.get("windows") or [],"rules":(state.get("rules") or []) if include_rules else [],"has_settings":bool(settings.get("updated_at"))}
def collect(project_id,include_scope_rules=False):
    with _store.connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        tasks=[{"title":title,"phase":phase,"due":due_rule(due,project["start_date"])} for title,phase,due in cur.execute("SELECT title,phase,due FROM ProjectTasks WHERE project_id=? ORDER BY position,id",(project["id"],)).fetchall()]
        chains=[{"ref":ref,"label":label} for ref,label in cur.execute("SELECT ref,label FROM ProjectLinks WHERE project_id=? AND kind='chain' ORDER BY position,linked_at",(project["id"],)).fetchall()]
        report_template=_report_template(cur,project)
    duration=0
    if _text(project["start_date"]) and _text(project["end_date"]) and _model.valid_date(project["start_date"]) and _model.valid_date(project["end_date"]):duration=max(0,(date.fromisoformat(project["end_date"])-date.fromisoformat(project["start_date"])).days)
    return project,clean_data({"color":project["color"],"tasks":tasks,"chains":chains,"report_template":report_template,"scope":_scope_of(project["uid"],bool(include_scope_rules)),"duration_days":duration})
def save_from_project(project_id,name,description="",options=None):
    options=options if isinstance(options,dict) else {}
    name=_clean_name(name)
    description=_model.multiline(description)[:DESCRIPTION_MAX]
    project,data=collect(project_id,options.get("include_scope_rules") is True)
    stamp=_store.now()
    with _store._LOCK,connection() as con:
        cur=con.cursor()
        if int(cur.execute("SELECT COUNT(*) FROM ProjectBlueprints").fetchone()[0])>=BLUEPRINTS_MAX:raise ValueError(f"You can keep up to {BLUEPRINTS_MAX} project templates.")
        if cur.execute("SELECT 1 FROM ProjectBlueprints WHERE name=? COLLATE NOCASE",(name,)).fetchone():raise ValueError(NAME_TAKEN)
        uid=UID_PREFIX+uuid.uuid4().hex[:16]
        cur.execute("INSERT INTO ProjectBlueprints(uid,name,description,data,created_at,updated_at) VALUES(?,?,?,?,?,?)",(uid,name,description,json.dumps(data,ensure_ascii=False),stamp,stamp))
        con.commit()
        view=_view(_row(cur,uid),True)
    _audit("project_template_saved",f"project template {uid} saved from project {project['uid']}")
    return view
def update(uid,patch):
    patch=patch if isinstance(patch,dict) else {}
    with _store._LOCK,connection() as con:
        cur=con.cursor()
        current=dict(zip(COLUMNS,_row(cur,uid)))
        name=_clean_name(patch.get("name")) if "name" in patch else current["name"]
        description=_model.multiline(patch.get("description"))[:DESCRIPTION_MAX] if "description" in patch else current["description"]
        if cur.execute("SELECT 1 FROM ProjectBlueprints WHERE name=? COLLATE NOCASE AND uid<>?",(name,current["uid"])).fetchone():raise ValueError(NAME_TAKEN)
        cur.execute("UPDATE ProjectBlueprints SET name=?,description=?,updated_at=? WHERE uid=?",(name,description,_store.now(),current["uid"]))
        con.commit()
        return _view(_row(cur,current["uid"]),True)
def delete(uid):
    with _store._LOCK,connection() as con:
        cur=con.cursor()
        current=_row(cur,uid)
        cur.execute("DELETE FROM ProjectBlueprints WHERE uid=?",(current[0],))
        con.commit()
    _audit("project_template_deleted",f"project template {current[0]} deleted")
    return {"deleted":True,"uid":current[0]}
def _apply_scope(project_uid,scope_data):
    scope=_scope_store()
    if scope is None or not (scope_data["has_settings"] or scope_data["windows"] or scope_data["rules"]):return False
    payload={}
    if scope_data["has_settings"]:payload["settings"]={"enforcement":scope_data["settings"]["enforcement"],"check_typed":scope_data["settings"]["check_typed"]}
    if scope_data["windows"]:payload["windows"]=scope_data["windows"]
    if scope_data["rules"]:payload["rules"]=scope_data["rules"]
    try:scope.save("project",project_uid,payload)
    except Exception:return False
    return True
def create_project(uid,payload):
    payload=payload if isinstance(payload,dict) else {}
    blueprint=get(uid)
    data=blueprint["data"]
    start_date=_text(payload.get("start_date"));end_date=_text(payload.get("end_date"))
    if start_date and not end_date and data["duration_days"] and _model.valid_date(start_date):end_date=(date.fromisoformat(start_date)+timedelta(days=data["duration_days"])).isoformat()
    project=_store.create({"name":payload.get("name"),"client":payload.get("client"),"code":payload.get("code"),"start_date":start_date,"end_date":end_date,"color":data["color"],"status":"planned"})
    added=0
    for task in data["tasks"]:
        try:
            _store.task_add(project["id"],task["title"],_templates.due_date(task["due"],start_date,end_date),task["phase"])
            added+=1
        except ValueError:continue
    linked=0;missing=[]
    for chain in data["chains"]:
        try:
            _store.link(project["id"],[{"kind":"chain","ref":chain["ref"]}],"user")
            linked+=1
        except ValueError:missing.append(chain["label"] or chain["ref"])
    scope_applied=_apply_scope(project["uid"],data["scope"])
    detail=", ".join(part for part in (f"{added} task(s)",f"{linked} chain(s)","scope settings" if scope_applied else "",f"report template {data['report_template']}" if data["report_template"] else "") if part)
    try:_store.add_event(project["id"],"template_applied",f"Created from the project template {blueprint['name']}"[:_model.EVENT_TITLE_MAX],detail,REPORT_REF_KIND if data["report_template"] else "template",data["report_template"] or blueprint["uid"],"system")
    except Exception:pass
    _audit("project_template_used",f"project {project['uid']} created from project template {blueprint['uid']}")
    return {"project":_store.get(project["id"]),"template":{"uid":blueprint["uid"],"name":blueprint["name"]},"tasks_added":added,"chains_linked":linked,"chains_missing":missing,"scope_applied":scope_applied,"report_template":data["report_template"]}
def report_choice(project_id):
    with _store.connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        row=cur.execute("SELECT ref FROM ProjectEvents WHERE project_id=? AND kind='template_applied' AND ref_kind=? ORDER BY id DESC LIMIT 1",(project["id"],REPORT_REF_KIND)).fetchone()
    return {"report_template":_text(row[0]) if row else ""}
