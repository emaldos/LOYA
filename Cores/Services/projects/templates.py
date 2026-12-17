import json,os,re,threading,uuid
from datetime import date,timedelta
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
BUILTIN_PATH=os.path.join(os.path.dirname(os.path.abspath(__file__)),"task_templates.json")
BUILTIN_PREFIX="builtin:"
USER_PREFIX="tt_"
TEMPLATE_NAME_MAX=120
TEMPLATE_DESCRIPTION_MAX=2000
TEMPLATE_TASKS_MAX=200
HINT_MAX=300
KEY_MAX=40
ENGAGEMENTS=("external","internal","web","ad","wireless","retest","other")
DUE_RULE=re.compile(r"^(start|end)(?:([+-])(\d{1,3}))?$")
REPORT_TEMPLATE_MAP={"external_network":"external","internal_network":"internal","web_app":"web","red_team":"ad","retest_short":"retest","retest":"retest"}
NOT_FOUND="Checklist template not found."
_cache={"data":None}
_cache_lock=threading.Lock()
def _text(value):return _model.text(value)
def builtin_templates():
    with _cache_lock:
        if _cache["data"] is None:
            with open(BUILTIN_PATH,"r",encoding="utf-8") as handle:_cache["data"]=json.load(handle)
        data=_cache["data"]
    return [dict(item,uid=BUILTIN_PREFIX+item["id"],builtin=True) for item in data.get("templates") or []]+_plugin_templates()
def _plugin_templates():
    try:from Cores.Services.plugins import registry
    except Exception:return []
    return registry.checklists()
def normalize_due_rule(value):
    rule=_text(value).lower().replace(" ","")
    if not rule:return ""
    if not DUE_RULE.match(rule):raise ValueError("Use a due rule like start, start+3, end or end-2.")
    return rule
def due_date(rule,start_date,end_date):
    match=DUE_RULE.match(_text(rule).lower())
    if not match:return ""
    base=_text(start_date) if match.group(1)=="start" else _text(end_date)
    if not base or not _model.valid_date(base):return ""
    days=int(match.group(3) or 0)*(-1 if match.group(2)=="-" else 1)
    return (date.fromisoformat(base)+timedelta(days=days)).isoformat()
def _clean_task(item,position):
    if not isinstance(item,dict):raise ValueError("Every checklist task needs a title.")
    title=_model.normalize_task_title(item.get("title"))
    key=re.sub(r"[^A-Za-z0-9_.-]","",_text(item.get("key")))[:KEY_MAX] or f"u-{position:02d}"
    return {"key":key,"phase":_model.normalize_phase(item.get("phase")),"title":title,"hint":" ".join(_text(item.get("hint")).split())[:HINT_MAX],"due":normalize_due_rule(item.get("due"))}
def normalize_tasks(items):
    if not isinstance(items,list) or not items:raise ValueError("A checklist template needs at least one task.")
    if len(items)>TEMPLATE_TASKS_MAX:raise ValueError(f"A checklist template can hold up to {TEMPLATE_TASKS_MAX} tasks.")
    out=[];seen=set()
    for position,item in enumerate(items,1):
        task=_clean_task(item,position)
        while task["key"] in seen:task["key"]=(task["key"]+"x")[:KEY_MAX] if len(task["key"])<KEY_MAX else f"u-{position:02d}-{len(seen)}"
        seen.add(task["key"]);out.append(task)
    return out
def _user_rows(cur):return cur.execute("SELECT uid,name,engagement,description,data,created_at,updated_at FROM ProjectTaskTemplates ORDER BY name COLLATE NOCASE").fetchall()
def _user_view(row):
    try:tasks=json.loads(row[4] or "[]")
    except ValueError:tasks=[]
    return {"uid":row[0],"id":row[0],"name":row[1],"engagement":row[2] or "","description":row[3] or "","tasks":[task for task in tasks if isinstance(task,dict)],"report_templates":[],"builtin":False,"created_at":row[5],"updated_at":row[6]}
def _phase_counts(tasks):
    counts={}
    for task in tasks:counts[task.get("phase") or ""]=counts.get(task.get("phase") or "",0)+1
    order=list(_model.PHASES)+sorted(key for key in counts if key not in _model.PHASES)
    return [{"phase":phase,"label":_model.PHASE_LABELS.get(phase,phase.replace("_"," ").capitalize() or "Other"),"count":counts[phase]} for phase in order if phase in counts]
def _summary(template):return {"uid":template["uid"],"name":template["name"],"engagement":template.get("engagement",""),"description":template.get("description",""),"builtin":bool(template.get("builtin")),"count":len(template.get("tasks") or []),"phases":_phase_counts(template.get("tasks") or []),"report_templates":list(template.get("report_templates") or [])}
def list_templates():
    with _store.connection() as con:users=[_user_view(row) for row in _user_rows(con.cursor())]
    return [_summary(item) for item in builtin_templates()]+[_summary(item) for item in users]
def get_template(template_id):
    template_id=_text(template_id)
    if template_id.startswith(BUILTIN_PREFIX) or template_id in {item["id"] for item in builtin_templates()}:
        wanted=template_id[len(BUILTIN_PREFIX):] if template_id.startswith(BUILTIN_PREFIX) else template_id
        found=next((item for item in builtin_templates() if item["id"]==wanted),None)
        if found is None:raise ValueError(NOT_FOUND)
        return found
    with _store.connection() as con:
        row=con.execute("SELECT uid,name,engagement,description,data,created_at,updated_at FROM ProjectTaskTemplates WHERE uid=?",(template_id,)).fetchone()
    if not row:raise ValueError(NOT_FOUND)
    return _user_view(row)
def _applied_keys(cur,project_id,template_uid):return {row[0] for row in cur.execute("SELECT template_task FROM ProjectTasks WHERE project_id=? AND template_uid=?",(int(project_id),template_uid)).fetchall()}
def preview(project_id,template_id):
    template=get_template(template_id)
    project=_store.get(project_id)
    with _store.connection() as con:applied=_applied_keys(con.cursor(),project["id"],template["uid"])
    phases=[]
    for group in _phase_counts(template["tasks"]):
        rows=[{"key":task["key"],"title":task["title"],"hint":task.get("hint",""),"due":task.get("due",""),"due_date":due_date(task.get("due"),project["start_date"],project["end_date"]),"applied":task["key"] in applied} for task in template["tasks"] if (task.get("phase") or "")==group["phase"]]
        phases.append({"phase":group["phase"],"label":group["label"],"tasks":rows})
    return {"template":_summary(template),"project_id":project["id"],"phases":phases,"applied":len(applied),"new":sum(1 for task in template["tasks"] if task["key"] not in applied)}
def apply(project_id,template_id,task_keys=None,source="user"):
    template=get_template(template_id)
    wanted=None if task_keys is None else {_text(key) for key in (task_keys if isinstance(task_keys,(list,tuple,set)) else [task_keys]) if _text(key)}
    source="ai" if source=="ai" else "user"
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        project=_store._writable(_store._row(cur,project_id))
        applied=_applied_keys(cur,project["id"],template["uid"])
        chosen=[task for task in template["tasks"] if task["key"] not in applied and (wanted is None or task["key"] in wanted)]
        count=int(cur.execute("SELECT COUNT(*) FROM ProjectTasks WHERE project_id=?",(project["id"],)).fetchone()[0])
        if count+len(chosen)>_model.TASKS_MAX:raise ValueError(f"A project can hold up to {_model.TASKS_MAX} tasks. Pick fewer tasks.")
        position=int(cur.execute("SELECT COALESCE(MAX(position),0) FROM ProjectTasks WHERE project_id=?",(project["id"],)).fetchone()[0])
        stamp=_store.now()
        for task in chosen:
            position+=1
            cur.execute("INSERT INTO ProjectTasks(project_id,title,done,due,position,created_at,done_at,phase,template_uid,template_task) VALUES(?,?,0,?,?,?,'',?,?,?)",(project["id"],task["title"],due_date(task.get("due"),project["start_date"],project["end_date"]),position,stamp,task.get("phase") or "",template["uid"],task["key"]))
        if chosen:_store._event(cur,project["id"],"template_applied",f"Checklist {template['name']} applied"[:_model.EVENT_TITLE_MAX],f"{len(chosen)} task(s) added","template",template["uid"],source)
    return {"added":len(chosen),"skipped":len(template["tasks"])-len(chosen),"template":_summary(template)}
def _due_rule_from(task,project):
    due=_text(task.get("due"))
    if not due or not _model.valid_date(due):return ""
    for field,name in (("start_date","start"),("end_date","end")):
        base=_text(project.get(field))
        if base and _model.valid_date(base):
            days=(date.fromisoformat(due)-date.fromisoformat(base)).days
            if abs(days)<=999:return name if days==0 else f"{name}{'+' if days>0 else '-'}{abs(days)}"
    return ""
def save_from_project(project_id,name,description="",engagement=""):
    project=_store.get(project_id)
    tasks=_store.tasks(project["id"])
    if not tasks:raise ValueError("This project has no tasks to save.")
    hints=hints_for(tasks)
    items=[{"key":_text(task.get("template_task")) or f"u-{position:02d}","phase":task.get("phase") or "","title":task["title"],"hint":hints.get(int(task["id"]),""),"due":_due_rule_from(task,project)} for position,task in enumerate(tasks,1)]
    return create(name,items,description,engagement)
def _check_name(cur,name,exclude=""):
    builtin={item["name"].lower() for item in builtin_templates()}
    if name.lower() in builtin:raise ValueError("A built in checklist already has that name.")
    for uid,other in cur.execute("SELECT uid,name FROM ProjectTaskTemplates").fetchall():
        if uid!=exclude and _text(other).lower()==name.lower():raise ValueError("A checklist template with that name already exists.")
def _name(value):
    name=" ".join(_text(value).split())
    if not name:raise ValueError("Give the checklist template a name.")
    if len(name)>TEMPLATE_NAME_MAX:raise ValueError(f"A template name can be up to {TEMPLATE_NAME_MAX} characters.")
    return name
def _engagement(value):
    engagement=_text(value).lower()
    return engagement if engagement in ENGAGEMENTS else ("other" if engagement else "")
USER_UID=re.compile(r"^tt_[0-9a-f]{16}$")
def create(name,tasks,description="",engagement="",uid=None):
    name=_name(name);tasks=normalize_tasks(tasks)
    description=_model.multiline(description)[:TEMPLATE_DESCRIPTION_MAX]
    stamp=_store.now()
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        _check_name(cur,name)
        if not uid or not USER_UID.match(str(uid)) or cur.execute("SELECT 1 FROM ProjectTaskTemplates WHERE uid=?",(uid,)).fetchone():uid=USER_PREFIX+uuid.uuid4().hex[:16]
        cur.execute("INSERT INTO ProjectTaskTemplates(uid,name,engagement,description,data,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",(uid,name,_engagement(engagement),description,json.dumps(tasks,ensure_ascii=False),stamp,stamp))
    return _summary(get_template(uid))
def update(template_id,patch):
    patch=patch if isinstance(patch,dict) else {}
    template=get_template(template_id)
    if template.get("builtin"):raise ValueError("Built in checklists cannot be changed. Save a copy as your own template.")
    sets=[];values=[]
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        if "name" in patch:
            name=_name(patch["name"]);_check_name(cur,name,template["uid"])
            sets.append("name=?");values.append(name)
        if "description" in patch:sets.append("description=?");values.append(_model.multiline(patch["description"])[:TEMPLATE_DESCRIPTION_MAX])
        if "engagement" in patch:sets.append("engagement=?");values.append(_engagement(patch["engagement"]))
        if "tasks" in patch:sets.append("data=?");values.append(json.dumps(normalize_tasks(patch["tasks"]),ensure_ascii=False))
        if sets:cur.execute("UPDATE ProjectTaskTemplates SET "+",".join(sets+["updated_at=?"])+" WHERE uid=?",values+[_store.now(),template["uid"]])
    return dict(get_template(template["uid"]),**{"builtin":False})
def delete(template_id):
    template=get_template(template_id)
    if template.get("builtin"):raise ValueError("Built in checklists cannot be deleted.")
    with _store._LOCK,_store.connection() as con:con.execute("DELETE FROM ProjectTaskTemplates WHERE uid=?",(template["uid"],))
    return True
def hints_for(tasks):
    cache={};out={}
    for task in tasks or []:
        uid=_text(task.get("template_uid"));key=_text(task.get("template_task"))
        if not uid or not key:continue
        if uid not in cache:
            try:cache[uid]={item["key"]:item.get("hint","") for item in get_template(uid)["tasks"]}
            except ValueError:cache[uid]={}
        hint=cache[uid].get(key,"")
        if hint:out[int(task["id"])]=hint
    return out
def suggestion(project_id):
    project=_store.get(project_id)
    with _store.connection() as con:
        cur=con.cursor()
        refs=[project["default_report_uid"]]+[row["ref"] for row in _store._link_rows(cur,project["id"],"report")]
        template_ids=[]
        for ref in refs:
            row=cur.execute("SELECT template_id FROM Reports WHERE uid=?",(_text(ref),)).fetchone() if _text(ref) else None
            if row and _text(row[0]) in REPORT_TEMPLATE_MAP:template_ids.append(_text(row[0]))
        used={row[0] for row in cur.execute("SELECT DISTINCT template_uid FROM ProjectTasks WHERE project_id=? AND template_uid<>''",(project["id"],)).fetchall()}
    if not template_ids or used:return None
    template=get_template(BUILTIN_PREFIX+REPORT_TEMPLATE_MAP[template_ids[0]])
    return {"template":_summary(template),"report_template":template_ids[0]}
def export_user_templates(uids=None):
    with _store.connection() as con:rows=[_user_view(row) for row in _user_rows(con.cursor())]
    wanted=None if uids is None else set(uids)
    return [{key:item[key] for key in ("uid","name","engagement","description","tasks")} for item in rows if wanted is None or item["uid"] in wanted]
def import_user_templates(items):
    added=0
    for item in items if isinstance(items,list) else []:
        if not isinstance(item,dict):continue
        uid=_text(item.get("uid"))
        if uid.startswith(BUILTIN_PREFIX):continue
        try:
            get_template(uid)
            continue
        except ValueError:pass
        name=_text(item.get("name"))
        with _store.connection() as con:
            taken={_text(row[0]).lower() for row in con.execute("SELECT name FROM ProjectTaskTemplates").fetchall()}|{entry["name"].lower() for entry in builtin_templates()}
        candidate=name;number=1
        while candidate.lower() in taken:
            candidate=f"{name} (imported)" if number==1 else f"{name} (imported {number})";number+=1
        try:create(candidate,item.get("tasks"),item.get("description",""),item.get("engagement",""),uid);added+=1
        except ValueError:continue
    return added
