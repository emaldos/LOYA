import json,threading
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
FIELDS=("worked","not_worked","tools")
FIELD_LABELS={"worked":"What worked","not_worked":"What did not work","tools":"Tools to add"}
TEXT_MAX=8000
UNASSIGNED="unassigned"
PHASE_KEYS=tuple(_model.PHASES)+(UNASSIGNED,)
PHASE_SECONDS_MAX=3600*100000
LIST_MAX=500
SNIPPET_MAX=220
EMPTY="Write at least one lesson or one phase time before saving."
TABLES=("CREATE TABLE IF NOT EXISTS ProjectLessons(project_uid TEXT PRIMARY KEY,worked TEXT NOT NULL DEFAULT '',not_worked TEXT NOT NULL DEFAULT '',tools TEXT NOT NULL DEFAULT '',phase_time TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",)
COLUMNS=("project_uid","worked","not_worked","tools","phase_time","created_at","updated_at")
_ready=set()
_schema_lock=threading.Lock()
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
def phase_label(phase):return "Not tied to a phase" if phase==UNASSIGNED else _model.PHASE_LABELS.get(phase,str(phase).replace("_"," ").capitalize())
def hours_label(seconds):
    seconds=max(0,int(seconds or 0))
    if not seconds:return "0 h"
    hours,minutes=divmod(round(seconds/60),60)
    if not hours:return f"{minutes} min"
    return f"{hours} h {minutes:02d} min" if minutes else f"{hours} h"
def clean_text(value):return _model.multiline(value)[:TEXT_MAX]
def clean_phase_time(value):
    value=value if isinstance(value,dict) else {}
    out={}
    for phase in PHASE_KEYS:
        raw=value.get(phase)
        if isinstance(raw,bool) or raw in (None,""):continue
        try:seconds=int(round(float(raw)))
        except (TypeError,ValueError):raise ValueError(f"Use a number of hours for {phase_label(phase)}.") from None
        if seconds<0 or seconds>PHASE_SECONDS_MAX:raise ValueError(f"The time for {phase_label(phase)} is out of range.")
        if seconds:out[phase]=seconds
    return out
def _moment(value):
    try:moment=datetime.fromisoformat(str(value or "").replace("Z","+00:00"))
    except ValueError:return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
def phase_split(tasks,entries):
    closes={}
    for phase,done,done_at in tasks:
        phase=str(phase or "")
        if phase not in _model.PHASES:continue
        closed=_moment(done_at) if done else None
        if phase not in closes:closes[phase]=closed if done else None
        elif closes[phase] is not None:closes[phase]=None if not done or closed is None else max(closes[phase],closed)
        if done and closed is None:closes[phase]=None
    order=[phase for phase in _model.PHASES if phase in closes]
    out={}
    for started_at,seconds in entries:
        seconds=max(0,int(seconds or 0))
        started=_moment(started_at)
        if not seconds or started is None:continue
        phase=next((name for name in order if closes[name] is None or closes[name]>started),UNASSIGNED)
        out[phase]=out.get(phase,0)+seconds
    return out
def _phase_rows(phase_time):return [{"phase":phase,"label":phase_label(phase),"seconds":int(phase_time.get(phase,0)),"hours":round(int(phase_time.get(phase,0))/3600,2),"text":hours_label(phase_time.get(phase,0))} for phase in PHASE_KEYS]
def _suggestion(cur,project_id):
    tasks=cur.execute("SELECT phase,done,done_at FROM ProjectTasks WHERE project_id=? AND phase<>''",(int(project_id),)).fetchall()
    entries=cur.execute("SELECT started_at,seconds FROM ProjectTime WHERE project_id=? AND ended_at<>''",(int(project_id),)).fetchall()
    return phase_split(tasks,entries)
def _project_view(project):return {"id":int(project["id"]),"uid":project["uid"],"name":project["name"],"client":project["client"] or "","code":project["code"] or "","color":project["color"] if project["color"] in _model.COLORS else "blue","status":project["status"],"start_date":project["start_date"] or "","end_date":project["end_date"] or "","archived":bool(_store._text(project["archived_at"])),"workspace_id":project["workspace_id"]}
def _stored(cur,uid):
    row=cur.execute("SELECT "+",".join(COLUMNS)+" FROM ProjectLessons WHERE project_uid=?",(uid,)).fetchone()
    return dict(zip(COLUMNS,row)) if row else None
def _view(project,stored,suggestion):
    phase_time=clean_stored_phase_time(stored["phase_time"]) if stored else {}
    out={"project":_project_view(project),"recorded":bool(stored),"created_at":stored["created_at"] if stored else "","updated_at":stored["updated_at"] if stored else ""}
    for field in FIELDS:out[field]=stored[field] if stored else ""
    out["phase_time"]=_phase_rows(phase_time)
    out["total_seconds"]=sum(phase_time.values())
    out["total_text"]=hours_label(out["total_seconds"])
    out["suggestion"]=_phase_rows(suggestion)
    out["tracked_seconds"]=sum(suggestion.values())
    out["tracked_text"]=hours_label(out["tracked_seconds"])
    return out
def clean_stored_phase_time(raw):
    data=_store._loads(raw,{})
    out={}
    for phase in PHASE_KEYS:
        try:seconds=int(data.get(phase) or 0)
        except (TypeError,ValueError):seconds=0
        if 0<seconds<=PHASE_SECONDS_MAX:out[phase]=seconds
    return out
def get(project_id):
    with connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        return _view(project,_stored(cur,project["uid"]),_suggestion(cur,project["id"]))
def save(project_id,payload):
    payload=payload if isinstance(payload,dict) else {}
    texts={field:clean_text(payload.get(field)) for field in FIELDS}
    phase_time=clean_phase_time(payload.get("phase_time"))
    if not any(texts.values()) and not phase_time:raise ValueError(EMPTY)
    with _store._LOCK,connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        stamp=_store.now()
        current=_stored(cur,project["uid"])
        cur.execute("INSERT OR REPLACE INTO ProjectLessons(project_uid,worked,not_worked,tools,phase_time,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",(project["uid"],texts["worked"],texts["not_worked"],texts["tools"],json.dumps(phase_time),current["created_at"] if current else stamp,stamp))
        con.commit()
        view=_view(project,_stored(cur,project["uid"]),_suggestion(cur,project["id"]))
    _audit("project_lessons_saved",f"project {project['uid']} lessons learned saved")
    return view
def delete(project_id):
    with _store._LOCK,connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        removed=cur.execute("DELETE FROM ProjectLessons WHERE project_uid=?",(project["uid"],)).rowcount
        con.commit()
    if removed:_audit("project_lessons_deleted",f"project {project['uid']} lessons learned deleted")
    return {"deleted":bool(removed)}
def _snippet(text,words):
    flat=" ".join(str(text or "").split())
    if len(flat)<=SNIPPET_MAX:return flat
    lower=flat.lower()
    at=min([lower.find(word) for word in words if word and lower.find(word)>=0] or [0])
    start=max(0,at-40)
    return ("..." if start else "")+flat[start:start+SNIPPET_MAX].rstrip()+("..." if start+SNIPPET_MAX<len(flat) else "")
def list_all(query="",all_workspaces=False):
    words=[word for word in _store._text(query).lower().split() if word][:12]
    names=_store.workspace_names()
    active=_store.active_workspace_id()
    out=[]
    with connection() as con:
        cur=con.cursor()
        rows=cur.execute("SELECT "+",".join("l."+column for column in COLUMNS)+","+",".join("p."+column for column in _store.PROJECT_COLUMNS)+" FROM ProjectLessons l JOIN Projects p ON p.uid=l.project_uid ORDER BY l.updated_at DESC").fetchall()
    for row in rows:
        stored=dict(zip(COLUMNS,row[:len(COLUMNS)]))
        project=dict(zip(_store.PROJECT_COLUMNS,row[len(COLUMNS):]))
        if not all_workspaces and project["workspace_id"]!=active:continue
        haystack=" ".join([project["name"] or "",project["client"] or "",project["code"] or ""]+[stored[field] for field in FIELDS]).lower()
        if any(word not in haystack for word in words):continue
        phase_time=clean_stored_phase_time(stored["phase_time"])
        item={"project":dict(_project_view(project),workspace_name=names.get(project["workspace_id"],"")),"updated_at":stored["updated_at"],"created_at":stored["created_at"],"total_seconds":sum(phase_time.values()),"total_text":hours_label(sum(phase_time.values())),"phase_time":[entry for entry in _phase_rows(phase_time) if entry["seconds"]]}
        for field in FIELDS:item[field]=_snippet(stored[field],words)
        out.append(item)
        if len(out)>=LIST_MAX:break
    return {"query":" ".join(words),"count":len(out),"items":out}
