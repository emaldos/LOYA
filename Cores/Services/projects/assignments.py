import secrets,threading
from datetime import date
from Cores import common_db as _common_db
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
KINDS=("finding","task","host")
KIND_LABELS={"finding":"Finding","task":"Checklist task","host":"Host"}
STATES=("open","done","unassigned")
STATE_LABELS={"open":"Open","done":"Done","unassigned":"Withdrawn"}
SCOPES=("mine","by_me","team")
SELF="self"
SELF_LABEL="Me (this device)"
TITLE_MAX=300
DETAIL_MAX=120
NOTE_MAX=2000
NAME_MAX=200
LIST_MAX=1000
PEER_ROWS_MAX=5000
NOT_FOUND="Assignment not found."
HINT_NO_ENCRYPTION="Team chat needs encryption at rest, so teammates cannot be reached yet. You can still assign items to yourself."
HINT_OFF="Team chat is off. Assignments to teammates stay on this device until you turn Team chat on and press Send."
HINT_NO_PEERS="No paired devices yet. Pair a teammate in Team chat to assign work to them."
HINT_NOT_REACHED="{label} is offline and the outbox is off, so nothing was sent. Press Send when they are online."
TABLES=(
    "CREATE TABLE IF NOT EXISTS ProjectAssignments(uid TEXT PRIMARY KEY,project_uid TEXT NOT NULL DEFAULT '',project_name TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,ref TEXT NOT NULL DEFAULT '',title TEXT NOT NULL DEFAULT '',detail TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',due TEXT NOT NULL DEFAULT '',assignee_device TEXT NOT NULL DEFAULT '',assignee_label TEXT NOT NULL DEFAULT '',assigner_device TEXT NOT NULL DEFAULT '',assigner_label TEXT NOT NULL DEFAULT '',origin TEXT NOT NULL DEFAULT 'own',mine INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL DEFAULT 'open',delivery TEXT NOT NULL DEFAULT 'none',room_uid TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,done_at TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS idx_project_assignments_project ON ProjectAssignments(project_uid,kind,ref)",
    "CREATE INDEX IF NOT EXISTS idx_project_assignments_mine ON ProjectAssignments(mine,state)",
)
COLUMNS=("uid","project_uid","project_name","kind","ref","title","detail","note","due","assignee_device","assignee_label","assigner_device","assigner_label","origin","mine","state","delivery","room_uid","created_at","updated_at","done_at")
_ready=set()
_schema_lock=threading.Lock()
def ensure_cursor(cur):
    for statement in TABLES:cur.execute(statement)
def ensure(con):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _schema_lock:
        if key in _ready:return
        ensure_cursor(con)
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
def new_uid():return secrets.token_hex(16)
def _text(value):return _model.text(value)
def _flat(value,cap):return " ".join(_text(value).split())[:cap]
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,success)
    except Exception:pass
def _chat():
    try:
        from Cores.Services.teamchat import service as _service
        return _service.default()
    except Exception:return None
def _tasks():
    from Cores.Services.teamchat import tasks
    return tasks
def chat_state():
    out={"encryption":False,"enabled":False,"ready":False}
    chat=_chat()
    if chat is None:return out
    try:
        from Cores.Services.teamchat import store as _chat_store
        out["encryption"]=bool(_chat_store.encryption_ready())
        if not out["encryption"]:return out
        out["enabled"]=bool(chat.status().get("enabled"))
        out["ready"]=_tasks().ready(chat)
    except Exception:pass
    return out
def _peers():
    chat=_chat()
    if chat is None:return []
    try:return [peer for peer in chat.peers() if peer.get("state")=="active"]
    except Exception:return []
def teammates():
    state=chat_state()
    people=[{"id":SELF,"label":SELF_LABEL,"fingerprint":"","online":True,"self":True}]
    for peer in _peers():people.append({"id":peer["device_id"],"label":peer.get("label") or peer.get("short_fingerprint") or peer["device_id"][:16],"fingerprint":peer.get("short_fingerprint") or "","online":bool(peer.get("online")),"self":False})
    hint=""
    if not state["encryption"]:hint=HINT_NO_ENCRYPTION
    elif not state["ready"]:hint=HINT_OFF
    elif len(people)==1:hint=HINT_NO_PEERS
    return {"people":people,"chat":state,"hint":hint}
def _get(cur,uid):
    row=cur.execute("SELECT "+",".join(COLUMNS)+" FROM ProjectAssignments WHERE uid=?",(_text(uid),)).fetchone()
    return dict(zip(COLUMNS,row)) if row else None
def _put(cur,row):cur.execute("INSERT OR REPLACE INTO ProjectAssignments("+",".join(COLUMNS)+") VALUES("+",".join("?"*len(COLUMNS))+")",[row[column] for column in COLUMNS])
def _set(cur,uid,**fields):
    fields["updated_at"]=_store.now()
    cur.execute("UPDATE ProjectAssignments SET "+",".join(f"{key}=?" for key in fields)+" WHERE uid=?",list(fields.values())+[uid])
def _rows(cur,where="",params=()):return [dict(zip(COLUMNS,row)) for row in cur.execute("SELECT "+",".join(COLUMNS)+" FROM ProjectAssignments"+(" WHERE "+where if where else "")+" ORDER BY state='open' DESC,due='' ASC,due ASC,updated_at DESC LIMIT ?",list(params)+[LIST_MAX]).fetchall()]
def _local_projects(cur):
    out={}
    for project_id,uid,name,color,archived_at,workspace_id in cur.execute("SELECT id,uid,name,color,archived_at,workspace_id FROM Projects").fetchall():out[uid]={"id":int(project_id),"uid":uid,"name":name,"color":color if color in _model.COLORS else "blue","archived":bool(_text(archived_at)),"workspace_id":workspace_id}
    return out
def _view(row,projects):
    local=projects.get(row["project_uid"])
    own=row["origin"]=="own"
    to_self=row["assignee_device"]==SELF
    return {"uid":row["uid"],"kind":row["kind"],"kind_label":KIND_LABELS.get(row["kind"],row["kind"]),"ref":row["ref"],"title":row["title"],"detail":row["detail"],"note":row["note"],"due":row["due"],"overdue":bool(row["due"]) and row["state"]=="open" and row["due"]<date.today().isoformat(),
        "project":{"id":local["id"] if local else None,"uid":row["project_uid"],"name":local["name"] if local else row["project_name"],"color":local["color"] if local else "grey","archived":bool(local and local["archived"]),"local":bool(local)},
        "assignee":{"id":row["assignee_device"],"label":"You" if row["mine"] else row["assignee_label"],"self":bool(row["mine"])},"assigner":{"id":row["assigner_device"],"label":"You" if own else row["assigner_label"],"self":own},
        "origin":row["origin"],"mine":bool(row["mine"]),"state":row["state"],"state_label":STATE_LABELS.get(row["state"],row["state"]),"delivery":row["delivery"],"sendable":own and not to_self and row["delivery"]!="sent","can_unassign":own and row["state"]!="unassigned","can_finish":row["state"]!="unassigned" and (own or bool(row["mine"])),"can_remove":row["state"]!="open" or (own and row["delivery"]!="sent"),"created_at":row["created_at"],"updated_at":row["updated_at"],"done_at":row["done_at"]}
def _item(cur,project,kind,ref):
    ref=_text(ref)
    if kind=="task":
        row=cur.execute("SELECT id,title,phase FROM ProjectTasks WHERE id=? AND project_id=?",(_store._int_id(ref,"Task not found."),project["id"])).fetchone()
        if not row:raise ValueError("That task is not in this project.")
        return {"ref":str(row[0]),"title":_flat(row[1],TITLE_MAX),"detail":_model.PHASE_LABELS.get(row[2],"")}
    if kind=="host":
        for link in _store._links(cur,project,"target"):
            if link["ref"]==ref and link["state"]!="missing":return {"ref":ref,"title":_flat(link["label"],TITLE_MAX),"detail":_flat((link.get("extra") or {}).get("kind"),DETAIL_MAX)}
        raise ValueError("That host is not linked to this project.")
    if kind=="finding":
        row=cur.execute("SELECT f.uid,f.title,f.severity FROM ReportFindings f JOIN Reports r ON r.id=f.report_id JOIN ProjectLinks l ON l.kind='report' AND l.ref=r.uid WHERE l.project_id=? AND f.uid=?",(project["id"],ref)).fetchone()
        if not row:raise ValueError("That finding is not in a report of this project.")
        return {"ref":row[0],"title":_flat(row[1],TITLE_MAX) or "Untitled finding","detail":_flat(row[2],DETAIL_MAX)}
    raise ValueError("Assign a finding, a checklist task or a host.")
def _candidates(cur,project):
    tasks=[{"kind":"task","ref":str(row[0]),"title":_flat(row[1],TITLE_MAX),"detail":_model.PHASE_LABELS.get(row[2],""),"closed":bool(row[3]),"group":""} for row in cur.execute("SELECT id,title,phase,done FROM ProjectTasks WHERE project_id=? ORDER BY position,id",(project["id"],)).fetchall()]
    hosts=[{"kind":"host","ref":link["ref"],"title":_flat(link["label"],TITLE_MAX),"detail":_flat((link.get("extra") or {}).get("kind"),DETAIL_MAX),"closed":link["state"]=="archived","group":""} for link in _store._links(cur,project,"target") if link["state"]!="missing"]
    findings=[{"kind":"finding","ref":row[0],"title":_flat(row[1],TITLE_MAX) or "Untitled finding","detail":_flat(row[2],DETAIL_MAX),"closed":_text(row[3]).lower() in ("fixed","closed","resolved","accepted","false_positive"),"group":_flat(row[4],NAME_MAX) or "Untitled report"} for row in cur.execute("SELECT f.uid,f.title,f.severity,f.status,r.title FROM ReportFindings f JOIN Reports r ON r.id=f.report_id JOIN ProjectLinks l ON l.kind='report' AND l.ref=r.uid WHERE l.project_id=? ORDER BY l.position,r.id,f.position,f.id",(project["id"],)).fetchall()]
    return {"finding":findings,"task":tasks,"host":hosts}
def project_view(project_id):
    with connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        groups=_candidates(cur,project)
        rows=_rows(cur,"project_uid=?",(project["uid"],))
        projects=_local_projects(cur)
    matched={}
    for row in rows:
        if row["state"]!="open" or (row["origin"]!="own" and row["kind"]!="finding"):continue
        key=(row["kind"],row["ref"])
        if key not in matched or (row["origin"]=="own" and matched[key]["origin"]!="own"):matched[key]=row
    used={row["uid"] for row in matched.values()}
    for kind in KINDS:
        for item in groups[kind]:
            found=matched.get((kind,item["ref"]))
            item["assignment"]=_view(found,projects) if found else None
    return {"project":{"id":int(project["id"]),"uid":project["uid"],"name":project["name"],"archived":bool(_text(project["archived_at"]))},"groups":[{"kind":kind,"label":KIND_LABELS[kind],"items":groups[kind]} for kind in KINDS],"others":[_view(row,projects) for row in rows if row["uid"] not in used],"assigned":len(matched),"team":teammates()}
def list_all(scope="mine",state="open"):
    scope=_text(scope).lower() or "mine"
    state=_text(state).lower() or "open"
    if scope not in SCOPES:raise ValueError("Show tasks assigned to me, by me or to the team.")
    if state not in STATES+("all",):raise ValueError("Filter by open, done or all.")
    with connection() as con:
        cur=con.cursor()
        rows=_rows(cur)
        projects=_local_projects(cur)
    def in_scope(row,name):
        if name=="mine":return bool(row["mine"])
        if name=="by_me":return row["origin"]=="own" and not row["mine"]
        return row["origin"]=="peer" and not row["mine"]
    counts={name:sum(1 for row in rows if in_scope(row,name) and row["state"]=="open") for name in SCOPES}
    shown=[row for row in rows if in_scope(row,scope) and (state=="all" or row["state"]==state or (state=="done" and row["state"]=="unassigned"))]
    return {"scope":scope,"state":state,"items":[_view(row,projects) for row in shown],"count":len(shown),"counts":counts,"overdue":sum(1 for row in rows if row["mine"] and row["state"]=="open" and row["due"] and row["due"]<date.today().isoformat()),"team":teammates()}
def my_tasks(state="open"):
    found=list_all("mine",state)
    return {"items":found["items"],"count":found["count"],"open":found["counts"]["mine"],"overdue":found["overdue"]}
def _peer(device_id):
    for peer in _peers():
        if peer["device_id"]==device_id:return peer
    raise ValueError("Pick yourself or a paired device.")
def _deliver(row,action,target=None):
    target=target or row["assignee_device"]
    chat=_chat()
    tasks=_tasks()
    if chat is None or not tasks.ready(chat):return {"sent":False,"hint":chat_state()["encryption"] and HINT_OFF or HINT_NO_ENCRYPTION}
    def record(cur,room_uid,reached,label):
        ensure_cursor(cur)
        stored=dict(row,room_uid=room_uid)
        if row["origin"]=="own":stored.update(delivery="sent" if reached else "local",assignee_label=label)
        _put(cur,stored)
    result=tasks.send(chat,target,row["project_uid"],lambda label:tasks.body(action,row,"done" if row["state"]=="done" else "open"),record)
    return {"sent":bool(result["reached"]),"hint":"" if result["reached"] else HINT_NOT_REACHED.format(label=result["label"])}
def _try_deliver(row,action,target=None):
    try:return _deliver(row,action,target)
    except ValueError as error:return {"sent":False,"hint":str(error)}
def _save(row):
    with _store._LOCK,connection() as con:
        _put(con.cursor(),row)
        con.commit()
def _result(uid,delivery):
    with connection() as con:
        cur=con.cursor()
        return {"assignment":_view(_get(cur,uid),_local_projects(cur)),"sent":delivery["sent"],"hint":delivery["hint"]}
def _where(row):return "this device" if row["assignee_device"]==SELF else f"{row['assignee_label']} ({row['assignee_device'][:16]})"
def assign(project_id,payload):
    payload=payload if isinstance(payload,dict) else {}
    kind=_text(payload.get("kind")).lower()
    if kind not in KINDS:raise ValueError("Assign a finding, a checklist task or a host.")
    assignee=_text(payload.get("assignee")) or SELF
    note=_model.multiline(payload.get("note"))[:NOTE_MAX]
    due=_model.normalize_due(payload.get("due"))
    label=SELF_LABEL if assignee==SELF else (_peer(assignee).get("label") or assignee[:16])
    with connection() as con:
        cur=con.cursor()
        project=_store._writable(_store._row(cur,project_id))
        item=_item(cur,project,kind,payload.get("ref"))
        current=[row for row in _rows(cur,"project_uid=? AND kind=? AND ref=? AND origin='own' AND state='open'",(project["uid"],kind,item["ref"]))]
    same=next((row for row in current if row["assignee_device"]==assignee),None)
    for row in current:
        if row is not same:unassign(row["uid"])
    stamp=_store.now()
    row={"uid":same["uid"] if same else new_uid(),"project_uid":project["uid"],"project_name":_flat(project["name"],NAME_MAX),"kind":kind,"ref":item["ref"],"title":item["title"],"detail":item["detail"],"note":note,"due":due,"assignee_device":assignee,"assignee_label":label,"assigner_device":"","assigner_label":"","origin":"own","mine":1 if assignee==SELF else 0,"state":"open","delivery":"none" if assignee==SELF else "local","room_uid":same["room_uid"] if same else "","created_at":same["created_at"] if same else stamp,"updated_at":stamp,"done_at":""}
    _save(row)
    delivery={"sent":False,"hint":""} if assignee==SELF else _try_deliver(row,"assign")
    _audit("project_task_assigned",f"project {project['uid']} {kind} {item['ref']} assigned to {_where(row)}; {'sent by team chat' if delivery['sent'] else 'kept on this device'}")
    return _result(row["uid"],delivery)
def _own(uid):
    with connection() as con:row=_get(con.cursor(),uid)
    if row is None:raise ValueError(NOT_FOUND)
    return row
def unassign(uid):
    row=_own(uid)
    if row["origin"]!="own":raise ValueError("Only the person who assigned it can withdraw it.")
    if row["state"]=="unassigned":raise ValueError("This assignment was already withdrawn.")
    was_sent=row["delivery"]=="sent"
    row=dict(row,state="unassigned",updated_at=_store.now(),delivery="local" if was_sent else "none")
    _save(row)
    delivery=_try_deliver(row,"unassign") if was_sent else {"sent":False,"hint":""}
    _audit("project_task_unassigned",f"project {row['project_uid']} {row['kind']} {row['ref']} withdrawn from {_where(row)}; {'sent by team chat' if delivery['sent'] else 'kept on this device'}")
    return _result(uid,delivery)
def set_state(uid,state):
    state=_text(state).lower()
    if state not in ("open","done"):raise ValueError("Mark it open or done.")
    row=_own(uid)
    own=row["origin"]=="own"
    if row["state"]=="unassigned" or not (own or row["mine"]):raise ValueError("This assignment cannot be changed here.")
    if row["state"]==state:return _result(uid,{"sent":False,"hint":""})
    stamp=_store.now()
    row=dict(row,state=state,done_at=stamp if state=="done" else "",updated_at=stamp)
    target="" if row["assignee_device"]==SELF else (row["assignee_device"] if own else row["assigner_device"])
    _save(row)
    delivery={"sent":False,"hint":""}
    if target and not (own and row["delivery"]!="sent"):
        delivery=_try_deliver(row,"status",target)
        if not delivery["sent"] and not own:delivery["hint"]="Saved here. The person who assigned it could not be told yet."
    _audit("project_task_state",f"project {row['project_uid']} {row['kind']} {row['ref']} marked {state}")
    return _result(uid,delivery)
def send(uid):
    row=_own(uid)
    if row["origin"]!="own" or row["assignee_device"]==SELF:raise ValueError("Only an assignment to a teammate can be sent.")
    if row["delivery"]=="sent":raise ValueError("This assignment was already sent.")
    _peer(row["assignee_device"])
    delivery=_try_deliver(row,"unassign" if row["state"]=="unassigned" else "assign")
    if delivery["sent"]:_audit("project_task_assigned",f"project {row['project_uid']} {row['kind']} {row['ref']} sent to {_where(row)} by team chat")
    return _result(uid,delivery)
def remove(uid):
    row=_own(uid)
    if row["state"]=="open" and not (row["origin"]=="own" and row["delivery"]!="sent"):raise ValueError("Finish or withdraw this assignment before removing it.")
    with _store._LOCK,connection() as con:
        con.execute("DELETE FROM ProjectAssignments WHERE uid=?",(row["uid"],))
        con.commit()
    if row["state"]=="open":_audit("project_task_unassigned",f"project {row['project_uid']} {row['kind']} {row['ref']} removed before it was sent")
    return {"removed":True}
def receive(cur,own_devices,sender,labels,room_uid,members,task):
    ensure_cursor(cur)
    if sender in own_devices:return None
    row=_get(cur,task["uid"])
    stamp=_store.now()
    if task["action"]=="assign":
        if task["assignee"] not in members:return None
        if row is not None and (row["origin"]!="peer" or row["assigner_device"]!=sender):return None
        if row is None and int(cur.execute("SELECT COUNT(*) FROM ProjectAssignments WHERE origin='peer'").fetchone()[0])>=PEER_ROWS_MAX:return None
        mine=task["assignee"] in own_devices
        _put(cur,{"uid":task["uid"],"project_uid":task["project_uid"],"project_name":task["project_name"],"kind":task["kind"],"ref":task["ref"],"title":task["title"],"detail":task["detail"],"note":task["note"],"due":task["due"],"assignee_device":task["assignee"],"assignee_label":"" if mine else _flat(labels.get(task["assignee"]) or task["assignee"][:16],NAME_MAX),"assigner_device":sender,"assigner_label":_flat(labels.get(sender) or sender[:16],NAME_MAX),"origin":"peer","mine":1 if mine else 0,"state":task["state"],"delivery":"none","room_uid":room_uid,"created_at":row["created_at"] if row else stamp,"updated_at":stamp,"done_at":stamp if task["state"]=="done" else ""})
        return {"action":"assign","uid":task["uid"],"mine":mine,"item":task["kind"]}
    if row is None or row["state"]=="unassigned":return None
    if task["action"]=="unassign":
        if row["origin"]!="peer" or row["assigner_device"]!=sender:return None
        _set(cur,row["uid"],state="unassigned")
        return {"action":"unassign","uid":row["uid"],"mine":bool(row["mine"]),"item":row["kind"]}
    if sender not in (row["assignee_device"],row["assigner_device"]) or row["state"]==task["state"]:return None
    _set(cur,row["uid"],state=task["state"],done_at=stamp if task["state"]=="done" else "")
    return {"action":"status","uid":row["uid"],"mine":bool(row["mine"]),"item":row["kind"],"state":task["state"]}
