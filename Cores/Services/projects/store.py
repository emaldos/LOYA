import json,os,threading,time
from contextlib import contextmanager
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores import target_profiles as _workspaces
from Cores.Services.projects import model as _model
from Cores.Services.projects import schema as _schema
_LOCK=threading.RLock()
PROJECT_COLUMNS=("id","uid","workspace_id","name","client","code","status","color","start_date","end_date","default_target_id","default_report_uid","scope_note","description","contacts","revision","created_at","updated_at","archived_at","archived_reason","last_used_at")
TASK_COLUMNS=("id","project_id","title","done","due","position","created_at","done_at","phase","template_uid","template_task")
EVENT_COLUMNS=("id","project_id","ts","kind","title","detail","ref_kind","ref","source")
LESSON_COLUMNS=("worked","not_worked","tools","phase_time","created_at","updated_at")
LINK_COLUMNS=("project_id","kind","ref","label","position","linked_at","linked_by")
TIME_COLUMNS=("id","project_id","started_at","ended_at","seconds","source","operator","note","created_at")
ELEMENT_COLUMNS=("project_id","element_key","element_name","value","secret","note","updated_at")
CLOSEOUT_COLUMNS=("project_uid","state","started_at","updated_at","completed_at")
CLOSEOUT_ITEM_COLUMNS=("origin","origin_ref","category","description","target","evidence_kind","evidence_ref","evidence_label","state","note","created_at","updated_at")
CHIPS_REFS_MAX=2000
NOT_FOUND="Project not found."
CONFLICT="conflict: This project was changed elsewhere and was reloaded."
ARCHIVED="This project is archived. Restore it to change its links."
NAME_TAKEN="A project with that name already exists in this workspace."
def now():return datetime.now(timezone.utc).isoformat()
def _text(value):return _model.text(value)
@contextmanager
def connection():
    with _common_db.connection(_common_db.db_path(),timeout=5) as con:
        _common_db.ensure_schema(con)
        _schema.ensure(con)
        yield con
def _int_id(value,message=NOT_FOUND):
    if isinstance(value,bool):raise ValueError(message)
    try:return int(value)
    except (TypeError,ValueError):raise ValueError(message) from None
def workspace_list():
    try:return [item for item in _workspaces.list_profiles() if isinstance(item,dict)]
    except Exception:return []
def workspace_names():return {_text(item.get("id")):_text(item.get("name")) or "Workspace" for item in workspace_list()}
def active_workspace_id():return _workspaces.active_profile_id()
def workspace_exists(workspace_id):return _text(workspace_id) in workspace_names()
def workspace_targets(workspace_id):
    if not workspace_exists(workspace_id):return []
    data=_doc_store.read_json(_workspaces.profile_targets_json_path(_text(workspace_id)),[])
    return [row for row in data if isinstance(row,dict) and _text(row.get("id"))] if isinstance(data,list) else []
def saved_sessions():
    from Cores import settings_lock as _settings_lock
    data=_settings_lock.read_json(os.path.join(_common_db.data_dir(),"terminal_sessions.json"),{})
    items=data.get("saved") if isinstance(data,dict) else None
    return [item for item in items if isinstance(item,dict) and _text(item.get("id"))] if isinstance(items,list) else []
def _loads(value,default):
    try:
        data=json.loads(value or "")
        return data if isinstance(data,type(default)) else default
    except (TypeError,ValueError):return default
def _row(cur,project_id):
    row=cur.execute("SELECT "+",".join(PROJECT_COLUMNS)+" FROM Projects WHERE id=?",(_int_id(project_id),)).fetchone()
    if not row:raise ValueError(NOT_FOUND)
    return dict(zip(PROJECT_COLUMNS,row))
def _row_by_uid(cur,uid):
    row=cur.execute("SELECT "+",".join(PROJECT_COLUMNS)+" FROM Projects WHERE uid=?",(_text(uid),)).fetchone()
    return dict(zip(PROJECT_COLUMNS,row)) if row else None
def _view(row,names=None):
    names=names if names is not None else workspace_names()
    return {"id":int(row["id"]),"uid":row["uid"],"workspace_id":row["workspace_id"],"workspace_name":names.get(row["workspace_id"],""),"name":row["name"],"client":row["client"] or "","code":row["code"] or "","status":row["status"] if row["status"] in _model.STATUSES else "active","color":row["color"] if row["color"] in _model.COLORS else "blue","start_date":row["start_date"] or "","end_date":row["end_date"] or "","default_target_id":row["default_target_id"] or "","default_report_uid":row["default_report_uid"] or "","scope_note":row["scope_note"] or "","description":row["description"] or "","contacts":_loads(row["contacts"],[]),"revision":int(row["revision"] or 1),"archived":bool(_text(row["archived_at"])),"archived_at":row["archived_at"] or "","created_at":row["created_at"] or "","updated_at":row["updated_at"] or ""}
def _link_counts(cur):
    counts={}
    for project_id,kind,count in cur.execute("SELECT project_id,kind,COUNT(*) FROM ProjectLinks GROUP BY project_id,kind").fetchall():counts.setdefault(int(project_id),{})[kind]=int(count)
    for project_id,ref in cur.execute("SELECT project_id,ref FROM ProjectLinks WHERE kind='target' ORDER BY position").fetchall():counts.setdefault(int(project_id),{}).setdefault("_target_ids",[]).append(str(ref))
    return counts
def _summary(row,counts,names):
    own=counts.get(int(row["id"]),{})
    return {"id":int(row["id"]),"uid":row["uid"],"name":row["name"],"client":row["client"] or "","code":row["code"] or "","status":row["status"] if row["status"] in _model.STATUSES else "active","color":row["color"] if row["color"] in _model.COLORS else "blue","workspace_id":row["workspace_id"],"workspace_name":names.get(row["workspace_id"],""),"start_date":row["start_date"] or "","end_date":row["end_date"] or "","archived":bool(_text(row["archived_at"])),"updated_at":row["updated_at"] or "","counts":{"targets":own.get("target",0),"reports":own.get("report",0),"notes":own.get("note",0)},"target_ids":list(own.get("_target_ids",[]))}
def _event(cur,project_id,kind,title,detail="",ref_kind="",ref="",source="system",ts=""):
    clean=_model.normalize_event(kind,title,detail,ref_kind,ref,source)
    stamp=_event_ts(ts)
    cur.execute("INSERT INTO ProjectEvents(project_id,ts,kind,title,detail,ref_kind,ref,source) VALUES(?,?,?,?,?,?,?,?)",(int(project_id),stamp,clean["kind"],clean["title"],clean["detail"],clean["ref_kind"],clean["ref"],clean["source"]))
    return {"id":int(cur.lastrowid),"project_id":int(project_id),"ts":stamp,**clean}
def _event_ts(ts):
    value=_text(ts)
    if not value:return now()
    if _model.DATE_PATTERN.match(value):
        if not _model.valid_date(value):raise ValueError("Use a date like 2026-12-01.")
        return value+"T00:00:00+00:00"
    try:
        moment=datetime.fromisoformat(value.replace("Z","+00:00"))
        return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).isoformat()
    except ValueError:raise ValueError("Invalid timeline date.") from None
def _bump(cur,project_id,sets=None,values=None):
    sets=list(sets or []);values=list(values or [])
    cur.execute("UPDATE Projects SET "+",".join(sets+["revision=revision+1","updated_at=?"])+" WHERE id=?",values+[now(),int(project_id)])
def _check_name(cur,workspace_id,name,exclude_id=None):
    for row_id,other in cur.execute("SELECT id,name FROM Projects WHERE workspace_id=?",(workspace_id,)).fetchall():
        if exclude_id is not None and int(row_id)==int(exclude_id):continue
        if _text(other).lower()==name.lower():raise ValueError(NAME_TAKEN)
def _free_name(cur,workspace_id,name,suffix):
    taken={_text(row[0]).lower() for row in cur.execute("SELECT name FROM Projects WHERE workspace_id=?",(workspace_id,)).fetchall()}
    if name.lower() not in taken:return name
    number=1
    while True:
        tail=f" ({suffix})" if number==1 else f" ({suffix} {number})"
        candidate=name[:_model.NAME_MAX-len(tail)]+tail
        if candidate.lower() not in taken:return candidate
        number+=1
def _new_uid(cur):
    while True:
        uid=_model.new_uid()
        if not cur.execute("SELECT 1 FROM Projects WHERE uid=?",(uid,)).fetchone():return uid
class Resolver:
    def __init__(self,cur,workspace_id):
        self.cur=cur
        self.workspace_id=_text(workspace_id)
        self._targets=None
        self._sessions=None
    def targets(self):
        if self._targets is None:self._targets={_text(row.get("id")):row for row in workspace_targets(self.workspace_id)}
        return self._targets
    def sessions(self):
        if self._sessions is None:
            try:self._sessions={_text(item.get("id")):item for item in saved_sessions()}
            except Exception:self._sessions={}
        return self._sessions
    def lookup(self,kind,ref):
        ref=_text(ref)
        if kind=="target":
            row=self.targets().get(ref)
            if row is None:return None
            return {"label":_text(row.get("name")),"state":"archived" if _text(row.get("archived_at")) else "ok","extra":{"engagement_status":_text(row.get("engagement_status")) or "not_started","live":_text(row.get("status")).lower()=="live","kind":_text(row.get("kind"))}}
        if kind=="report":
            row=self.cur.execute("SELECT id,title,status,archived_at FROM Reports WHERE uid=?",(ref,)).fetchone()
            if not row:return None
            return {"label":_text(row[1]) or "Untitled report","state":"archived" if _text(row[3]) else "ok","extra":{"id":int(row[0]),"status":_text(row[2]) or "draft"}}
        if kind=="note":
            row=self.cur.execute("SELECT id,note_name,group_name,archived_at FROM Notes WHERE id=?",(_int_id(ref,"Invalid note id."),)).fetchone()
            if not row:return None
            return {"label":_text(row[1]),"state":"archived" if _text(row[3]) else "ok","extra":{"id":int(row[0]),"group":_text(row[2])}}
        if kind=="chain":
            row=self.cur.execute("SELECT id,name,caller,archived_at FROM Playbooks WHERE id=?",(_int_id(ref,"Invalid chain id."),)).fetchone()
            if not row:return None
            return {"label":_text(row[1]),"state":"archived" if _text(row[3]) else "ok","extra":{"id":int(row[0]),"caller":_text(row[2])}}
        if kind=="session":
            item=self.sessions().get(ref)
            if item is None:return None
            return {"label":_text(item.get("name")) or "Session","state":"ok","extra":{"shell_id":_text(item.get("shell_id")),"project_uid":_text(item.get("project_uid"))}}
        if kind=="evidence":
            row=self.cur.execute("SELECT id,title,kind,created_at FROM ReportEvidence WHERE uid=?",(ref,)).fetchone()
            if not row:return None
            return {"label":_text(row[1]) or "Evidence","state":"ok","extra":{"id":int(row[0]),"evidence_kind":_text(row[2]),"created_at":_text(row[3])}}
        return None
def _link_view(row,resolver):
    found=resolver.lookup(row["kind"],row["ref"])
    if found is None:return {"kind":row["kind"],"ref":row["ref"],"label":row["label"] or row["ref"],"state":"missing","linked_at":row["linked_at"],"linked_by":row["linked_by"],"extra":{}}
    return {"kind":row["kind"],"ref":row["ref"],"label":found["label"] or row["label"] or row["ref"],"state":found["state"],"linked_at":row["linked_at"],"linked_by":row["linked_by"],"extra":found["extra"]}
def _link_rows(cur,project_id,kind=None):
    if kind:rows=cur.execute("SELECT "+",".join(LINK_COLUMNS)+" FROM ProjectLinks WHERE project_id=? AND kind=? ORDER BY position,linked_at",(int(project_id),kind)).fetchall()
    else:rows=cur.execute("SELECT "+",".join(LINK_COLUMNS)+" FROM ProjectLinks WHERE project_id=? ORDER BY kind,position,linked_at",(int(project_id),)).fetchall()
    return [dict(zip(LINK_COLUMNS,row)) for row in rows]
def _links(cur,project,kind=None):
    resolver=Resolver(cur,project["workspace_id"])
    return [_link_view(row,resolver) for row in _link_rows(cur,project["id"],kind)]
def _missing_message(kind):
    return {"target":"That target is not in this project's workspace.","report":"That report was not found.","note":"That note was not found.","chain":"That chain was not found.","session":"That saved terminal session was not found.","evidence":"That evidence was not found."}[kind]
def _linked(cur,project_id,kind,ref):return cur.execute("SELECT 1 FROM ProjectLinks WHERE project_id=? AND kind=? AND ref=?",(int(project_id),kind,_text(ref))).fetchone() is not None
def _remove_link(cur,project,kind,ref):
    cur.execute("DELETE FROM ProjectLinks WHERE project_id=? AND kind=? AND ref=?",(int(project["id"]),kind,ref))
    if not cur.rowcount:return False
    sets=[]
    if kind=="target" and project["default_target_id"]==ref:sets.append("default_target_id=''")
    if kind=="report" and project["default_report_uid"]==ref:sets.append("default_report_uid=''")
    if sets:_bump(cur,project["id"],sets)
    return True
def _add_links(cur,project,items,linked_by="user"):
    linked_by=_text(linked_by).lower()
    if linked_by not in _model.LINKED_BY:linked_by="user"
    source="ai" if linked_by=="ai" else ("import" if linked_by=="import" else "user")
    resolver=Resolver(cur,project["workspace_id"])
    count=int(cur.execute("SELECT COUNT(*) FROM ProjectLinks WHERE project_id=?",(int(project["id"]),)).fetchone()[0])
    position=int(cur.execute("SELECT COALESCE(MAX(position),0) FROM ProjectLinks WHERE project_id=?",(int(project["id"]),)).fetchone()[0])
    added=[]
    for item in items if isinstance(items,list) else [items]:
        link=_model.normalize_link(item)
        if _linked(cur,project["id"],link["kind"],link["ref"]):continue
        found=resolver.lookup(link["kind"],link["ref"])
        if found is None:raise ValueError(_missing_message(link["kind"]))
        if link["kind"]=="report":
            other=cur.execute("SELECT p.id,p.name FROM ProjectLinks l JOIN Projects p ON p.id=l.project_id WHERE l.kind='report' AND l.ref=? AND l.project_id<>?",(link["ref"],int(project["id"]))).fetchone()
            if other:
                if not link["move"]:raise ValueError(f"moved: The report {found['label']} belongs to the project {other[1]}. Move it to this project?")
                other_project=_row(cur,other[0])
                _remove_link(cur,other_project,"report",link["ref"])
                _event(cur,other[0],"unlink",f"Report {found['label']} moved to {project['name']}","","report",link["ref"],source)
        if count>=_model.LINKS_MAX:raise ValueError(f"A project can hold up to {_model.LINKS_MAX} links.")
        position+=1;count+=1
        label=(found["label"] or link["label"] or link["ref"])[:_model.LABEL_MAX]
        cur.execute("INSERT INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,?,?,?,?,?,?)",(int(project["id"]),link["kind"],link["ref"],label,position,now(),linked_by))
        _event(cur,project["id"],"link",f"Linked {link['kind']} {label}"[:_model.EVENT_TITLE_MAX],"",link["kind"],link["ref"],source)
        added.append(link)
    fresh=_row(cur,project["id"])
    sets=[];values=[]
    if not fresh["default_target_id"]:
        target=next((link["ref"] for link in added if link["kind"]=="target"),"")
        if target:sets.append("default_target_id=?");values.append(target)
    if not fresh["default_report_uid"]:
        report=next((link["ref"] for link in added if link["kind"]=="report"),"")
        if report:sets.append("default_report_uid=?");values.append(report)
    if sets:_bump(cur,project["id"],sets,values)
    return added
def _source(payload):
    value=_text((payload or {}).get("source")).lower() if isinstance(payload,dict) else ""
    return value if value in ("user","ai") else "user"
def create(payload):
    payload=payload if isinstance(payload,dict) else {}
    clean,errors=_model.normalize_project(payload)
    if errors:raise ValueError(_model.errors_message(errors))
    target_ids=[_text(item) for item in payload.get("target_ids") or [] if _text(item)] if isinstance(payload.get("target_ids"),list) else []
    source=_source(payload)
    workspace_id=active_workspace_id()
    stamp=now()
    with _LOCK,connection() as con:
        cur=con.cursor()
        _check_name(cur,workspace_id,clean["name"])
        uid=_new_uid(cur)
        cur.execute("INSERT INTO Projects(uid,workspace_id,name,client,code,status,color,start_date,end_date,default_target_id,default_report_uid,scope_note,description,contacts,revision,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,'','',?,?,?,1,?,?)",(uid,workspace_id,clean["name"],clean["client"],clean["code"],clean["status"],clean["color"],clean["start_date"],clean["end_date"],clean["scope_note"],clean["description"],json.dumps(clean["contacts"],ensure_ascii=False),stamp,stamp))
        project_id=int(cur.lastrowid)
        _event(cur,project_id,"created",f"Project {clean['name']} created","","","",source)
        if target_ids:
            _add_links(cur,_row(cur,project_id),[{"kind":"target","ref":target_id} for target_id in target_ids],"ai" if source=="ai" else "user")
            if clean["default_target_id"] in target_ids:cur.execute("UPDATE Projects SET default_target_id=? WHERE id=?",(clean["default_target_id"],project_id))
        cur.execute("UPDATE Projects SET revision=1 WHERE id=?",(project_id,))
        project_view=_view(_row(cur,project_id))
    return project_view
def get(project_id):
    with connection() as con:return _view(_row(con.cursor(),project_id))
def by_uid(uid):
    uid=_text(uid)
    if not _model.is_uid(uid):return None
    with connection() as con:
        row=_row_by_uid(con.cursor(),uid)
        return _view(row) if row else None
def uid_of(project_id):
    with connection() as con:return _row(con.cursor(),project_id)["uid"]
def list_projects(include_archived=False,all_workspaces=False):
    names=workspace_names()
    active=active_workspace_id()
    with connection() as con:
        cur=con.cursor()
        counts=_link_counts(cur)
        rows=[dict(zip(PROJECT_COLUMNS,row)) for row in cur.execute("SELECT "+",".join(PROJECT_COLUMNS)+" FROM Projects ORDER BY updated_at DESC,id DESC").fetchall()]
    out=[]
    for row in rows:
        if not include_archived and _text(row["archived_at"]):continue
        if not all_workspaces and row["workspace_id"]!=active:continue
        out.append(_summary(row,counts,names))
    return out
def update(project_id,patch,revision=None):
    patch=patch if isinstance(patch,dict) else {}
    with _LOCK,connection() as con:
        cur=con.cursor()
        current=_row(cur,project_id)
        if revision not in (None,""):
            if _int_id(revision,"Invalid revision.")!=int(current["revision"] or 1):raise ValueError(CONFLICT)
        base=_view(current,{})
        clean,errors=_model.normalize_project(patch,base)
        if errors:raise ValueError(_model.errors_message(errors))
        if clean["name"].lower()!=current["name"].lower():_check_name(cur,current["workspace_id"],clean["name"],current["id"])
        if "default_target_id" in patch and clean["default_target_id"] and not _linked(cur,current["id"],"target",clean["default_target_id"]):raise ValueError("The default target must be one of the project's targets.")
        if "default_report_uid" in patch and clean["default_report_uid"] and not _linked(cur,current["id"],"report",clean["default_report_uid"]):raise ValueError("The default report must be one of the project's reports.")
        changed={key:clean[key] for key in _model.PATCH_FIELDS if key in patch and clean[key]!=base.get(key)}
        if changed:
            sets=[];values=[]
            for key,value in changed.items():
                sets.append(key+"=?");values.append(json.dumps(value,ensure_ascii=False) if key=="contacts" else value)
            _bump(cur,current["id"],sets,values)
            if "status" in changed:_event(cur,current["id"],"status",f"Status changed to {_model.STATUS_LABELS[changed['status']]}",f"{_model.STATUS_LABELS.get(base['status'],base['status'])} to {_model.STATUS_LABELS[changed['status']]}","","",_source(patch))
        project_view=_view(_row(cur,current["id"]))
    return project_view
def set_status(project_id,status):return update(project_id,{"status":status})
def _payload(cur,row):
    links=[dict(zip(LINK_COLUMNS,item)) for item in cur.execute("SELECT "+",".join(LINK_COLUMNS)+" FROM ProjectLinks WHERE project_id=? ORDER BY kind,position",(int(row["id"]),)).fetchall()]
    tasks=[dict(zip(TASK_COLUMNS,item)) for item in cur.execute("SELECT "+",".join(TASK_COLUMNS)+" FROM ProjectTasks WHERE project_id=? ORDER BY position,id",(int(row["id"]),)).fetchall()]
    events=[dict(zip(EVENT_COLUMNS,item)) for item in cur.execute("SELECT "+",".join(EVENT_COLUMNS)+" FROM ProjectEvents WHERE project_id=? ORDER BY ts,id",(int(row["id"]),)).fetchall()]
    time_rows=[dict(zip(TIME_COLUMNS,item)) for item in cur.execute("SELECT "+",".join(TIME_COLUMNS)+" FROM ProjectTime WHERE project_id=? ORDER BY started_at,id",(int(row["id"]),)).fetchall()]
    elements=[dict(zip(ELEMENT_COLUMNS,item)) for item in cur.execute("SELECT "+",".join(ELEMENT_COLUMNS)+" FROM ProjectElementValues WHERE project_id=? ORDER BY element_key",(int(row["id"]),)).fetchall()]
    for group in (links,tasks,events,time_rows,elements):
        for item in group:
            item.pop("project_id",None)
            if group is time_rows:item.pop("id",None)
    out={"project":dict(row),"links":links,"tasks":tasks,"events":events,"time":time_rows,"elements":elements}
    closeout=_closeout_payload(cur,row)
    if closeout:out["closeout"]=closeout
    lessons=_lessons_payload(cur,row)
    if lessons:out["lessons"]=lessons
    return out
def _lessons_payload(cur,row):
    if not _common_db.table_cols(cur,"ProjectLessons"):return None
    found=cur.execute("SELECT "+",".join(LESSON_COLUMNS)+" FROM ProjectLessons WHERE project_uid=?",(row["uid"],)).fetchone()
    return dict(zip(LESSON_COLUMNS,found)) if found else None
def _restore_lessons(cur,uid,data):
    if not isinstance(data,dict) or not _common_db.table_cols(cur,"ProjectLessons"):return
    stamp=now()
    cur.execute("INSERT OR REPLACE INTO ProjectLessons(project_uid,"+",".join(LESSON_COLUMNS)+") VALUES(?,?,?,?,?,?,?)",(uid,str(data.get("worked") or ""),str(data.get("not_worked") or ""),str(data.get("tools") or ""),str(data.get("phase_time") or "{}"),_text(data.get("created_at")) or stamp,_text(data.get("updated_at")) or stamp))
def _closeout_payload(cur,row):
    if not _common_db.table_cols(cur,"ProjectCloseout") or not _common_db.table_cols(cur,"ProjectCloseoutItems"):return None
    found=cur.execute("SELECT "+",".join(CLOSEOUT_COLUMNS)+" FROM ProjectCloseout WHERE project_id=?",(int(row["id"]),)).fetchone()
    if not found or _text(found[0])!=row["uid"]:return None
    items=[dict(zip(CLOSEOUT_ITEM_COLUMNS,item)) for item in cur.execute("SELECT "+",".join(CLOSEOUT_ITEM_COLUMNS)+" FROM ProjectCloseoutItems WHERE project_id=? ORDER BY id",(int(row["id"]),)).fetchall()]
    return {"row":dict(zip(CLOSEOUT_COLUMNS,found)),"items":items}
def _restore_closeout(cur,project_id,uid,data):
    if not isinstance(data,dict) or not isinstance(data.get("row"),dict):return
    if not _common_db.table_cols(cur,"ProjectCloseout") or not _common_db.table_cols(cur,"ProjectCloseoutItems"):return
    row=data["row"]
    cur.execute("DELETE FROM ProjectCloseout WHERE project_id=?",(project_id,))
    cur.execute("DELETE FROM ProjectCloseoutItems WHERE project_id=?",(project_id,))
    stamp=now()
    cur.execute("INSERT INTO ProjectCloseout(project_id,project_uid,state,started_at,updated_at,completed_at) VALUES(?,?,?,?,?,?)",(project_id,uid,str(row.get("state") or "{}"),_text(row.get("started_at")) or stamp,_text(row.get("updated_at")) or stamp,_text(row.get("completed_at"))))
    for item in data.get("items") if isinstance(data.get("items"),list) else []:
        if not isinstance(item,dict) or not _text(item.get("origin_ref")) or not _text(item.get("description")):continue
        cur.execute("INSERT OR IGNORE INTO ProjectCloseoutItems(project_id,"+",".join(CLOSEOUT_ITEM_COLUMNS)+") VALUES(?"+",?"*len(CLOSEOUT_ITEM_COLUMNS)+")",(project_id,)+tuple(_text(item.get(name)) if name!="note" else str(item.get(name) or "") for name in CLOSEOUT_ITEM_COLUMNS))
def external_export(uid,cur=None):
    out={}
    try:
        from Cores.Services.scope import store as _scope_store
        out["scope"]=_scope_store.export_owner(uid,cur)
    except Exception:pass
    try:
        from Cores.Services import tags_service as _tags
        out["tags"]=_tags.export_links("project",[uid])
    except Exception:pass
    try:
        from Cores.Services import pivot_profiles as _pivot
        out.update(_pivot.export_payload(uid))
    except Exception:pass
    return out
def _scope_delete(uid,cur=None):
    try:
        from Cores.Services.scope import store as _scope_store
        _scope_store.delete_owner(uid,cur)
    except Exception:pass
def external_delete(uid,scope_done=False):
    if not scope_done:_scope_delete(uid)
    try:
        from Cores.Services import tags_service as _tags
        _tags.set_tags("project",uid,[])
    except Exception:pass
    try:
        from Cores.Services import pivot_profiles as _pivot
        _pivot.delete_owner(uid)
    except Exception:pass
def external_restore(uid,data):
    data=data if isinstance(data,dict) else {}
    if data.get("scope"):
        try:
            from Cores.Services.scope import store as _scope_store
            _scope_store.restore_owner(uid,data["scope"])
        except Exception:pass
    if data.get("tags"):
        try:
            from Cores.Services import tags_service as _tags
            _tags.import_links("project",{uid:uid},data["tags"])
        except Exception:pass
    if data.get("pivot"):
        try:
            from Cores.Services import pivot_profiles as _pivot
            _pivot.restore_owner(uid,data["pivot"])
        except Exception:pass
_pending=[]
_pending_lock=threading.Lock()
def _after_commit(uid,data,wait_seconds=10.0):
    if not data or not any(data.values()):return
    def run():
        deadline=time.time()+wait_seconds
        while time.time()<deadline:
            try:
                if by_uid(uid) is not None:
                    external_restore(uid,data)
                    return
            except Exception:pass
            time.sleep(0.2)
    worker=threading.Thread(target=run,name="loya-project-restore",daemon=True)
    with _pending_lock:
        _pending[:]=[item for item in _pending if item.is_alive()]
        _pending.append(worker)
    worker.start()
def wait_pending(timeout=15.0):
    with _pending_lock:workers=list(_pending)
    for worker in workers:worker.join(timeout)
def _delete_rows(cur,project_id):
    for table in ("ProjectLinks","ProjectTasks","ProjectEvents","ProjectTime","ProjectElementValues"):cur.execute(f"DELETE FROM {table} WHERE project_id=?",(int(project_id),))
    for table in ("ProjectCloseout","ProjectCloseoutItems"):
        if _common_db.table_cols(cur,table):cur.execute(f"DELETE FROM {table} WHERE project_id=?",(int(project_id),))
    if _common_db.table_cols(cur,"ProjectLessons"):cur.execute("DELETE FROM ProjectLessons WHERE project_uid IN (SELECT uid FROM Projects WHERE id=?)",(int(project_id),))
    cur.execute("DELETE FROM Projects WHERE id=?",(int(project_id),))
def _recycle(cur,row,external=None):
    from Cores import recycle_bin as _recycle_bin
    payload=_payload(cur,row)
    if external:payload["external"]=external
    _recycle_bin.put_entry_cur(cur,_recycle_bin.TYPE_PROJECT,row["name"],payload,source="Projects",entity_key=row["uid"])
    _delete_rows(cur,row["id"])
def delete(project_id):
    uid=uid_of(project_id)
    external=external_export(uid)
    with _LOCK,connection() as con:
        cur=con.cursor()
        _recycle(cur,_row(cur,project_id),external)
        _scope_delete(uid,cur)
    external_delete(uid,True)
    return {"recycled":True}
def restore_from_bin(cur,payload):
    payload=payload if isinstance(payload,dict) else {}
    project=payload.get("project") if isinstance(payload.get("project"),dict) else None
    if not project or not _text(project.get("name")):raise ValueError("Recycle Bin project payload is invalid.")
    uid=_text(project.get("uid"))
    if not _model.is_uid(uid):uid=_new_uid(cur)
    if cur.execute("SELECT 1 FROM Projects WHERE uid=?",(uid,)).fetchone():raise ValueError("This project is already in the project list.")
    workspace_id=_text(project.get("workspace_id"))
    moved=not workspace_exists(workspace_id)
    if moved:workspace_id=active_workspace_id()
    name=_free_name(cur,workspace_id,_text(project.get("name"))[:_model.NAME_MAX],"restored")
    old_id=project.get("id")
    try:old_id=int(old_id)
    except (TypeError,ValueError):old_id=None
    if old_id is not None and cur.execute("SELECT 1 FROM Projects WHERE id=?",(old_id,)).fetchone():old_id=None
    stamp=now()
    status=_text(project.get("status")) if _text(project.get("status")) in _model.STATUSES else "active"
    color=_text(project.get("color")) if _text(project.get("color")) in _model.COLORS else "blue"
    contacts=project.get("contacts") if isinstance(project.get("contacts"),str) else json.dumps(project.get("contacts") or [],ensure_ascii=False)
    values=(uid,workspace_id,name,_text(project.get("client")),_text(project.get("code")),status,color,_text(project.get("start_date")),_text(project.get("end_date")),_text(project.get("default_target_id")),_text(project.get("default_report_uid")),_text(project.get("scope_note")),_text(project.get("description")),contacts,int(project.get("revision") or 1),_text(project.get("created_at")) or stamp,stamp,project.get("archived_at") or None,project.get("archived_reason") or None,project.get("last_used_at") or None)
    columns="uid,workspace_id,name,client,code,status,color,start_date,end_date,default_target_id,default_report_uid,scope_note,description,contacts,revision,created_at,updated_at,archived_at,archived_reason,last_used_at"
    if old_id is not None:cur.execute("INSERT INTO Projects(id,"+columns+") VALUES(?,"+",".join("?"*20)+")",(old_id,)+values)
    else:cur.execute("INSERT INTO Projects("+columns+") VALUES("+",".join("?"*20)+")",values)
    project_id=int(cur.lastrowid) if old_id is None else old_id
    for link in payload.get("links") or []:
        if not isinstance(link,dict) or _text(link.get("kind")) not in _model.LINK_KINDS or not _text(link.get("ref")):continue
        if link.get("kind")=="report" and cur.execute("SELECT 1 FROM ProjectLinks WHERE kind='report' AND ref=?",(_text(link.get("ref")),)).fetchone():continue
        cur.execute("INSERT OR IGNORE INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,?,?,?,?,?,?)",(project_id,_text(link.get("kind")),_text(link.get("ref")),_text(link.get("label")),int(link.get("position") or 0),_text(link.get("linked_at")) or stamp,_text(link.get("linked_by")) or "user"))
    if not cur.execute("SELECT 1 FROM ProjectLinks WHERE project_id=? AND kind='report' AND ref=?",(project_id,_text(project.get("default_report_uid")))).fetchone():cur.execute("UPDATE Projects SET default_report_uid='' WHERE id=?",(project_id,))
    _schema.ensure(cur.connection,commit=False)
    for task in payload.get("tasks") or []:
        if isinstance(task,dict) and _text(task.get("title")):cur.execute("INSERT INTO ProjectTasks(project_id,title,done,due,position,created_at,done_at,phase,template_uid,template_task) VALUES(?,?,?,?,?,?,?,?,?,?)",(project_id,_text(task.get("title"))[:_model.TASK_TITLE_MAX],1 if task.get("done") else 0,_text(task.get("due")),int(task.get("position") or 0),_text(task.get("created_at")) or stamp,_text(task.get("done_at")),_model.normalize_phase(task.get("phase")),_text(task.get("template_uid"))[:80],_text(task.get("template_task"))[:80]))
    for entry in payload.get("time") or []:
        if isinstance(entry,dict) and _text(entry.get("started_at")):cur.execute("INSERT INTO ProjectTime(project_id,started_at,ended_at,seconds,source,operator,note,created_at) VALUES(?,?,?,?,?,?,?,?)",(project_id,_text(entry.get("started_at")),_text(entry.get("ended_at")) or _text(entry.get("started_at")),max(0,int(entry.get("seconds") or 0)),_text(entry.get("source")) or "manual",_text(entry.get("operator")),_text(entry.get("note")),_text(entry.get("created_at")) or stamp))
    for item in payload.get("elements") or []:
        if isinstance(item,dict) and _text(item.get("element_key")):cur.execute("INSERT OR REPLACE INTO ProjectElementValues(project_id,element_key,element_name,value,secret,note,updated_at) VALUES(?,?,?,?,?,?,?)",(project_id,_text(item.get("element_key")),_text(item.get("element_name")) or _text(item.get("element_key")),str(item.get("value") if item.get("value") is not None else ""),1 if item.get("secret") else 0,_text(item.get("note")),_text(item.get("updated_at")) or stamp))
    _restore_closeout(cur,project_id,uid,payload.get("closeout"))
    _restore_lessons(cur,uid,payload.get("lessons"))
    _after_commit(uid,payload.get("external") if isinstance(payload.get("external"),dict) else {})
    for event in payload.get("events") or []:
        if isinstance(event,dict) and _text(event.get("kind")) in _model.EVENT_KINDS and _text(event.get("title")):cur.execute("INSERT INTO ProjectEvents(project_id,ts,kind,title,detail,ref_kind,ref,source) VALUES(?,?,?,?,?,?,?,?)",(project_id,_text(event.get("ts")) or stamp,_text(event.get("kind")),_text(event.get("title")),_text(event.get("detail")),_text(event.get("ref_kind")),_text(event.get("ref")),_text(event.get("source")) or "user"))
    return {"project_id":project_id,"uid":uid,"workspace_id":workspace_id,"name":name,"moved":moved}
def on_workspace_deleted(workspace_id):
    workspace_id=_text(workspace_id)
    if not workspace_id:return 0
    with _LOCK,connection() as con:
        cur=con.cursor()
        rows=[dict(zip(PROJECT_COLUMNS,row)) for row in cur.execute("SELECT "+",".join(PROJECT_COLUMNS)+" FROM Projects WHERE workspace_id=?",(workspace_id,)).fetchall()]
        externals={row["uid"]:external_export(row["uid"],cur) for row in rows}
    with _LOCK,connection() as con:
        cur=con.cursor()
        for row in rows:
            if _row_by_uid(cur,row["uid"]) is not None:_recycle(cur,row,externals.get(row["uid"]))
            _scope_delete(row["uid"],cur)
    for row in rows:external_delete(row["uid"],True)
    return len(rows)
def _writable(project):
    if _text(project.get("archived_at")):raise ValueError(ARCHIVED)
    return project
def link(project_id,items,linked_by="user"):
    with _LOCK,connection() as con:
        cur=con.cursor()
        project=_writable(_row(cur,project_id))
        _add_links(cur,project,items,linked_by)
        out=_links(cur,_row(cur,project["id"]))
    return out
def unlink(project_id,kind,ref,source="user"):
    kind=_text(kind).lower()
    if kind not in _model.LINK_KINDS:raise ValueError("Unknown link kind.")
    ref=_text(ref)
    with _LOCK,connection() as con:
        cur=con.cursor()
        project=_writable(_row(cur,project_id))
        label=next((row["label"] for row in _link_rows(cur,project["id"],kind) if row["ref"]==ref),ref)
        if _remove_link(cur,project,kind,ref):_event(cur,project["id"],"unlink",f"Removed {kind} {label}"[:_model.EVENT_TITLE_MAX],"",kind,ref,"ai" if source=="ai" else "user")
        out=_links(cur,_row(cur,project["id"]))
    return out
def links(project_id,kind=None):
    kind=_text(kind).lower() or None
    if kind and kind not in _model.LINK_KINDS:raise ValueError("Unknown link kind.")
    with connection() as con:
        cur=con.cursor()
        return _links(cur,_row(cur,project_id),kind)
def projects_of(kind,ref):
    kind=_text(kind).lower()
    if kind not in _model.LINK_KINDS:raise ValueError("Unknown link kind.")
    names=workspace_names();active=active_workspace_id()
    with connection() as con:
        cur=con.cursor()
        counts=_link_counts(cur)
        rows=[dict(zip(PROJECT_COLUMNS,row)) for row in cur.execute("SELECT "+",".join("p."+column for column in PROJECT_COLUMNS)+" FROM ProjectLinks l JOIN Projects p ON p.id=l.project_id WHERE l.kind=? AND l.ref=? ORDER BY p.name COLLATE NOCASE",(kind,_text(ref))).fetchall()]
    return [_summary(row,counts,names) for row in rows if kind!="target" or row["workspace_id"]==active]
def report_projects_map():
    names=workspace_names()
    with connection() as con:
        cur=con.cursor()
        counts=_link_counts(cur)
        rows=cur.execute("SELECT l.ref,"+",".join("p."+column for column in PROJECT_COLUMNS)+" FROM ProjectLinks l JOIN Projects p ON p.id=l.project_id WHERE l.kind='report'").fetchall()
    return {row[0]:_summary(dict(zip(PROJECT_COLUMNS,row[1:])),counts,names) for row in rows}
def set_default_target(project_id,target_id):
    target_id=_text(target_id)
    with _LOCK,connection() as con:
        cur=con.cursor()
        project=_row(cur,project_id)
        if target_id and not _linked(cur,project["id"],"target",target_id):raise ValueError("The default target must be one of the project's targets.")
        if project["default_target_id"]!=target_id:_bump(cur,project["id"],["default_target_id=?"],[target_id])
        out=_view(_row(cur,project["id"]))
    return out
def set_default_report(project_id,report_uid):
    report_uid=_text(report_uid)
    with _LOCK,connection() as con:
        cur=con.cursor()
        project=_row(cur,project_id)
        if report_uid and not _linked(cur,project["id"],"report",report_uid):raise ValueError("The default report must be one of the project's reports.")
        if project["default_report_uid"]!=report_uid:_bump(cur,project["id"],["default_report_uid=?"],[report_uid])
        out=_view(_row(cur,project["id"]))
    return out
def _task_view(row):
    task=dict(zip(TASK_COLUMNS,row))
    task["done"]=bool(task["done"])
    return task
def _task_row(cur,task_id):
    row=cur.execute("SELECT "+",".join(TASK_COLUMNS)+" FROM ProjectTasks WHERE id=?",(_int_id(task_id,"Task not found."),)).fetchone()
    if not row:raise ValueError("Task not found.")
    return row
def tasks(project_id):
    with connection() as con:
        cur=con.cursor()
        project=_row(cur,project_id)
        return [_task_view(row) for row in cur.execute("SELECT "+",".join(TASK_COLUMNS)+" FROM ProjectTasks WHERE project_id=? ORDER BY position,id",(project["id"],)).fetchall()]
def task_add(project_id,title,due="",phase=""):
    title=_model.normalize_task_title(title);due=_model.normalize_due(due);phase=_model.normalize_phase(phase)
    with _LOCK,connection() as con:
        cur=con.cursor()
        project=_row(cur,project_id)
        if int(cur.execute("SELECT COUNT(*) FROM ProjectTasks WHERE project_id=?",(project["id"],)).fetchone()[0])>=_model.TASKS_MAX:raise ValueError(f"A project can hold up to {_model.TASKS_MAX} tasks.")
        position=int(cur.execute("SELECT COALESCE(MAX(position),0) FROM ProjectTasks WHERE project_id=?",(project["id"],)).fetchone()[0])+1
        cur.execute("INSERT INTO ProjectTasks(project_id,title,done,due,position,created_at,done_at,phase) VALUES(?,?,0,?,?,?,'',?)",(project["id"],title,due,position,now(),phase))
        task=_task_view(_task_row(cur,cur.lastrowid))
    return task
def task_update(task_id,patch):
    patch=patch if isinstance(patch,dict) else {}
    with _LOCK,connection() as con:
        cur=con.cursor()
        task=_task_view(_task_row(cur,task_id))
        sets=[];values=[]
        if "title" in patch:sets.append("title=?");values.append(_model.normalize_task_title(patch["title"]))
        if "due" in patch:sets.append("due=?");values.append(_model.normalize_due(patch["due"]))
        if "phase" in patch:sets.append("phase=?");values.append(_model.normalize_phase(patch["phase"]))
        if "done" in patch and bool(patch["done"])!=task["done"]:
            sets+=["done=?","done_at=?"];values+=[1 if patch["done"] else 0,now() if patch["done"] else ""]
        if "position" in patch:sets.append("position=?");values.append(_int_id(patch["position"],"Invalid position."))
        if sets:cur.execute("UPDATE ProjectTasks SET "+",".join(sets)+" WHERE id=?",values+[task["id"]])
        task=_task_view(_task_row(cur,task["id"]))
    return task
def task_delete(task_id):
    with _LOCK,connection() as con:
        cur=con.cursor()
        task=_task_view(_task_row(cur,task_id))
        cur.execute("DELETE FROM ProjectTasks WHERE id=?",(task["id"],))
    return True
def tasks_reorder(project_id,task_ids):
    order=[_int_id(item,"Task not found.") for item in task_ids if item not in (None,"")] if isinstance(task_ids,list) else []
    with _LOCK,connection() as con:
        cur=con.cursor()
        project=_row(cur,project_id)
        own=[int(row[0]) for row in cur.execute("SELECT id FROM ProjectTasks WHERE project_id=? ORDER BY position,id",(project["id"],)).fetchall()]
        ordered=[task_id for task_id in dict.fromkeys(order) if task_id in own]+[task_id for task_id in own if task_id not in order]
        for position,task_id in enumerate(ordered,1):cur.execute("UPDATE ProjectTasks SET position=? WHERE id=?",(position,task_id))
        out=[_task_view(row) for row in cur.execute("SELECT "+",".join(TASK_COLUMNS)+" FROM ProjectTasks WHERE project_id=? ORDER BY position,id",(project["id"],)).fetchall()]
    return out
def add_event(project_id,kind,title,detail="",ref_kind="",ref="",source="system",ts=""):
    with _LOCK,connection() as con:
        cur=con.cursor()
        project=_row(cur,project_id)
        event=_event(cur,project["id"],kind,title,detail,ref_kind,ref,source,ts)
    return event
def delete_event(event_id):
    with _LOCK,connection() as con:
        cur=con.cursor()
        row=cur.execute("SELECT id,kind FROM ProjectEvents WHERE id=?",(_int_id(event_id,"Timeline entry not found."),)).fetchone()
        if not row:raise ValueError("Timeline entry not found.")
        if row[1] not in _model.USER_EVENT_KINDS:raise ValueError("Only milestones and entries can be removed from the timeline.")
        cur.execute("DELETE FROM ProjectEvents WHERE id=?",(int(row[0]),))
    return True
def chips_for(kind,refs):
    kind=_text(kind).lower()
    if kind not in _model.LINK_KINDS:raise ValueError("Unknown link kind.")
    wanted=list(dict.fromkeys(_text(ref) for ref in (refs if isinstance(refs,(list,tuple)) else [refs]) if _text(ref)))[:CHIPS_REFS_MAX]
    out={ref:[] for ref in wanted}
    if not wanted:return out
    active=active_workspace_id()
    with connection() as con:
        cur=con.cursor()
        for start in range(0,len(wanted),400):
            part=wanted[start:start+400]
            rows=cur.execute("SELECT l.ref,p.id,p.uid,p.name,p.color,p.status,p.workspace_id,p.archived_at FROM ProjectLinks l JOIN Projects p ON p.id=l.project_id WHERE l.kind=? AND l.ref IN ("+",".join("?"*len(part))+") ORDER BY p.name COLLATE NOCASE",[kind]+part).fetchall()
            for ref,project_id,uid,name,color,status,workspace_id,archived_at in rows:
                if _text(archived_at):continue
                if kind=="target" and workspace_id!=active:continue
                out.setdefault(ref,[]).append({"id":int(project_id),"uid":uid,"name":name,"color":color if color in _model.COLORS else "blue","status":status if status in _model.STATUSES else "active"})
    return out
