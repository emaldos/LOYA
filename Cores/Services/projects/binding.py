from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
def _text(value):return _model.text(value)
def _targets(cur,resolver,project_id):
    out=[]
    for link in _store._link_rows(cur,project_id,"target"):
        found=resolver.lookup("target",link["ref"])
        if found is None:out.append({"target_id":link["ref"],"name":link["label"] or link["ref"],"live":False,"state":"missing"})
        else:out.append({"target_id":link["ref"],"name":found["label"],"live":found["extra"]["live"],"state":found["state"]})
    return out
def _report(cur,report_uid):
    report_uid=_text(report_uid)
    if not report_uid:return None
    row=cur.execute("SELECT id,uid,title,status,archived_at FROM Reports WHERE uid=?",(report_uid,)).fetchone()
    if not row:return None
    return {"uid":row[1],"id":int(row[0]),"title":_text(row[2]) or "Untitled report","status":_text(row[3]) or "draft","archived":bool(_text(row[4]))}
def binding_options():
    workspace_id=_store.active_workspace_id()
    projects=[]
    with _store.connection() as con:
        cur=con.cursor()
        resolver=_store.Resolver(cur,workspace_id)
        rows=[dict(zip(_store.PROJECT_COLUMNS,row)) for row in cur.execute("SELECT "+",".join(_store.PROJECT_COLUMNS)+" FROM Projects WHERE workspace_id=? AND (archived_at IS NULL OR archived_at='') ORDER BY name COLLATE NOCASE",(workspace_id,)).fetchall()]
        for row in rows:
            projects.append({"id":int(row["id"]),"uid":row["uid"],"name":row["name"],"color":row["color"] if row["color"] in _model.COLORS else "blue","status":row["status"] if row["status"] in _model.STATUSES else "active","default_target_id":row["default_target_id"] or "","scope_note":row["scope_note"] or "","targets":_targets(cur,resolver,row["id"]),"report":_report(cur,row["default_report_uid"])})
    return {"workspace_id":workspace_id,"projects":projects}
def binding_state(project_uid,target_id=""):
    project_uid=_text(project_uid);target_id=_text(target_id)
    empty={"state":"deleted","project":None,"target":None,"targets":[],"report":None}
    if not _model.is_uid(project_uid):return empty
    names=_store.workspace_names()
    with _store.connection() as con:
        cur=con.cursor()
        row=_store._row_by_uid(cur,project_uid)
        if row is None:return empty
        project={"id":int(row["id"]),"uid":row["uid"],"name":row["name"],"color":row["color"] if row["color"] in _model.COLORS else "blue","scope_note":row["scope_note"] or "","workspace_id":row["workspace_id"],"workspace_name":names.get(row["workspace_id"],""),"archived":bool(_text(row["archived_at"]))}
        report=_report(cur,row["default_report_uid"])
        if row["workspace_id"]!=_store.active_workspace_id():return {"state":"other_workspace","project":project,"target":None,"targets":[],"report":report}
        targets=[target for target in _targets(cur,_store.Resolver(cur,row["workspace_id"]),row["id"]) if target["state"]!="missing"]
    wanted=target_id or row["default_target_id"] or ""
    chosen=next((target for target in targets if target["target_id"]==wanted),None)
    if chosen is None and not target_id and not wanted and targets:chosen=targets[0]
    if chosen is None:state="target_missing"
    elif project["archived"]:state="archived"
    else:state="ok"
    return {"state":state,"project":project,"target":{"target_id":chosen["target_id"],"name":chosen["name"]} if chosen else None,"targets":targets,"report":report}
