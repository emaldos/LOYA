import json
from Cores.Bridge import mcp_app_tools as _app_tools
from Cores.Bridge import mcp_approval as _approval
from Cores.Services import ai_service as _ai
LINK_KINDS=("target","report","note","chain","session","evidence")
USER_EVENT_KINDS=("milestone","entry")
STATUSES=("planned","active","on_hold","done")
EDITABLE_FIELDS=("name","client","code","status","color","start_date","end_date","scope_note","description","contacts","default_target_id","default_report_uid")
TASK_FIELDS=("title","done","due")
RUN_EVENT_KINDS=("run","job","chain_run","command_run")
EVIDENCE_EVENT_KINDS=("evidence",)
LINK_ITEMS_MAX=200
TIMELINE_MAX=200
RUNS_MAX=200
SHOWN_VALUE_MAX=300
SHOWN_LINKS_MAX=50
LINE_BREAK=chr(10)
OTHER_WORKSPACE="That project is in another workspace. The operator switches workspace on the Targets page."
NOTHING_CHANGES="Nothing changes: every value given is already the same."
CONFLICT="The project changed elsewhere meanwhile, so nothing was saved. Read it again with projects_get and repeat the call."
HIDDEN_COMMAND="[command hidden: needs AI Roles > Terminal > Read]"
HIDDEN_EVIDENCE="[evidence hidden: needs AI Roles > Reports > Read]"
TASK_NOT_FOUND="That task is not in a project of the active workspace."
LINK_VIEW_KEYS=("kind","ref","label","state")
SUMMARY_KEYS=("id","uid","name","client","status","color","workspace_id","archived","counts")
VIEW_KEYS=("id","uid","workspace_id","workspace_name","name","client","code","status","color","start_date","end_date","default_target_id","default_report_uid","scope_note","description","contacts","revision","archived","created_at","updated_at")
RUN_KEYS=("kind","run_id","job_key","command","state","exit_code","started_at","ended_at","target_name","source","session_id","chain_name")
_PERMISSIONS=(
    ("projects_read","Projects","Read",["projects_list","projects_get","project_overview","project_timeline","project_runs","projects_of_item","projects_archived_list","project_task_templates_list","project_activity","project_time_summary","project_elements_list"]),
    ("projects_add","Projects","Add",["projects_create"]),
    ("projects_edit","Projects","Edit",["projects_update","project_link","project_unlink","project_task_add","project_task_update","project_event_add","projects_archive","projects_unarchive","project_task_template_apply","project_element_set"]),
    ("projects_delete","Projects","Delete",["projects_delete","project_task_delete"]),
)
ACTIVITY_MAX=200
COMMAND_ACTIVITY_KINDS=("job","command","chain_run")
DONE_HINT="The project is done. The operator is offered to mark its reports as Final, stop its timer and pause its schedules in the Projects page; reports are not changed by this call."
def register_permissions():
    for key,entity,action,tools in _PERMISSIONS:
        if key not in _ai.PERMISSION_TOOL_MAP:_ai.register_permission(key,entity,action,tools)
        else:_ai.PERMISSION_TOOL_MAP[key].extend([tool for tool in tools if tool not in _ai.PERMISSION_TOOL_MAP[key]])
def all_tool_names():return [tool for _key,_entity,_action,tools in _PERMISSIONS for tool in tools]
register_permissions()
def _store():
    from Cores.Services.projects import store
    return store
def _overview():
    from Cores.Services.projects import overview
    return overview
def _model():
    from Cores.Services.projects import model
    return model
def _templates():
    from Cores.Services.projects import templates
    return templates
def _activity():
    from Cores.Services.projects import activity
    return activity
def _time():
    from Cores.Services.projects import time_store
    return time_store
def _elements():
    from Cores.Services.projects import elements
    return elements
def activity_views(rows):
    show_runs=terminal_visible();show_evidence=evidence_visible()
    out=[]
    for row in rows or []:
        if not isinstance(row,dict):continue
        item=_pick(row,("ts","kind","title","detail","source","operator","ref_kind","ref"))
        kind=_norm(item.get("kind")).lower()
        if kind in COMMAND_ACTIVITY_KINDS:
            if show_runs:item.update(title=_redacted(item.get("title")),detail=_redacted(item.get("detail")))
            else:item.update(title=HIDDEN_COMMAND,detail="")
        elif kind=="evidence" and not show_evidence:item.update(title=HIDDEN_EVIDENCE,detail="")
        out.append(item)
    return out
def _archive():
    from Cores.Services import archive_service
    return archive_service
def _active_workspace():
    from Cores import target_profiles
    return str(target_profiles.active_profile_id() or "")
def _norm(value):return (str(value) if value is not None else "").strip()
def _number(value,name):
    try:return int(value)
    except (TypeError,ValueError):raise ValueError(f"{name} must be a number.") from None
def _limit(value,default,maximum):
    try:return max(1,min(maximum,int(value)))
    except (TypeError,ValueError):return default
def _ids(value,name):
    items=value if isinstance(value,(list,tuple)) else [value]
    out=[]
    for item in items:
        if item is None or _norm(item)=="":continue
        number=_number(item,name)
        if number not in out:out.append(number)
    if not out:raise ValueError(f"Pass at least one {name}.")
    return out
def _scrub(value):
    from Cores.Services import mcp_local_service as _mcp_local
    return _mcp_local.mask_live_secrets(_app_tools._cap(value))
def _redacted(text):
    from Cores.Services import flow_service as _flows
    return _flows._redacted(text)
def _kind(kind):
    text=_norm(kind).lower()
    if text not in LINK_KINDS:raise ValueError("kind is one of "+", ".join(LINK_KINDS)+".")
    return text
def _conflict_safe(function):
    try:return function()
    except ValueError as error:
        if type(error) is ValueError and str(error).lower().startswith("conflict"):raise ValueError(CONFLICT) from None
        raise
def _pick(row,keys):return {key:row.get(key) for key in keys if isinstance(row,dict) and key in row}
def summary_view(row):return _pick(row,SUMMARY_KEYS)
def project_view(row):return _pick(row,VIEW_KEYS)
def link_view(row):return _pick(row,LINK_VIEW_KEYS)
def terminal_visible():return _ai.tool_decision("terminal_jobs_list")=="allow"
def evidence_visible():return _ai.tool_decision("evidence_list")=="allow"
def run_views(rows):
    show=terminal_visible()
    out=[]
    for row in rows or []:
        if not isinstance(row,dict):continue
        item=_pick(row,RUN_KEYS)
        item["command"]=_redacted(item.get("command")) if show else HIDDEN_COMMAND
        out.append(item)
    return out
def timeline_views(rows):
    show_runs=terminal_visible();show_evidence=evidence_visible()
    out=[]
    for row in rows or []:
        if not isinstance(row,dict):continue
        item=_pick(row,("ts","kind","title","detail","ref_kind","ref","source"))
        run=_norm(item.get("kind")).lower() in RUN_EVENT_KINDS or _norm(item.get("ref_kind")).lower() in RUN_EVENT_KINDS
        evidence=_norm(item.get("kind")).lower() in EVIDENCE_EVENT_KINDS or _norm(item.get("ref_kind")).lower() in EVIDENCE_EVENT_KINDS
        if run:
            if show_runs:item.update(title=_redacted(item.get("title")),detail=_redacted(item.get("detail")))
            else:item.update(title=HIDDEN_COMMAND,detail="")
        elif evidence:
            if show_evidence:item.update(title=_redacted(item.get("title")),detail=_redacted(item.get("detail")))
            else:item.update(title=HIDDEN_EVIDENCE,detail="")
        out.append(item)
    return out
def overview_view(data):
    data=dict(data or {})
    out={key:data.get(key) for key in ("findings_total","loot_count","evidence_count","link_counts") if key in data}
    out["project"]=project_view(data.get("project") or {})
    out["targets"]=[_pick(row,("target_id","name","engagement_status","live","default","state")) for row in data.get("targets") or [] if isinstance(row,dict)]
    out["reports"]=[_pick(row,("id","uid","title","status","deadline","findings","default")) for row in data.get("reports") or [] if isinstance(row,dict)]
    out["notes"]=[_pick(row,("id","name","via")) for row in data.get("notes") or [] if isinstance(row,dict)]
    out["tasks_open"]=[row for row in data.get("tasks_open") or [] if isinstance(row,dict)]
    out["sessions"]=[_pick(row,("id","name","shell_id","linked","state")) for row in data.get("sessions") or [] if isinstance(row,dict)]
    out["runs"]=run_views(data.get("runs"))
    return out
def _shown(value):
    text=json.dumps(value,ensure_ascii=False,default=str) if isinstance(value,(dict,list,tuple)) else _norm(value)
    text=" ".join(text.split())
    return text if len(text)<=SHOWN_VALUE_MAX else text[:SHOWN_VALUE_MAX]+f"... [{len(text)-SHOWN_VALUE_MAX} more characters]"
def field_lines(source,keys):
    from Cores.Services import mcp_local_service as _mcp_local
    return _mcp_local.mask_live_secrets("\n".join(f"{key}: {_shown(source.get(key))}" for key in keys) or "(nothing)")
def clean_patch(patch):
    if not isinstance(patch,dict) or not patch:raise ValueError("patch must be an object with at least one field, e.g. {\"status\": \"done\"}.")
    unknown=sorted(str(key) for key in patch if key not in EDITABLE_FIELDS)
    if unknown:raise ValueError("These fields cannot be changed here: "+", ".join(unknown[:10])+". Fields: "+", ".join(EDITABLE_FIELDS)+".")
    out=dict(patch)
    if "status" in out:
        out["status"]=_norm(out["status"]).lower()
        if out["status"] not in STATUSES:raise ValueError("status is one of "+", ".join(STATUSES)+".")
    return out
def link_items(items):
    raw=items if isinstance(items,list) else [items] if isinstance(items,dict) else []
    if not raw:raise ValueError('items is a list like [{"kind": "target", "ref": "<target id>"}, {"kind": "report", "ref": "<report uid>"}].')
    if len(raw)>LINK_ITEMS_MAX:raise ValueError(f"Link at most {LINK_ITEMS_MAX} items at once.")
    out=[]
    for item in raw:
        if not isinstance(item,dict):raise ValueError("Every item needs kind and ref.")
        ref=_norm(item.get("ref"))
        if not ref:raise ValueError("Every item needs a ref.")
        clean={"kind":_kind(item.get("kind")),"ref":ref}
        if _norm(item.get("label")):clean["label"]=_norm(item.get("label"))[:200]
        if item.get("move") is True:clean["move"]=True
        out.append(clean)
    return out
def link_line(item):
    label=_norm(item.get("label"))
    return f"{item['kind']}: {label} ({item['ref']})" if label else f"{item['kind']}: {item['ref']}"
def active_project(project_id):
    view=_store().get(_number(project_id,"project_id"))
    if _norm(view.get("workspace_id"))!=_active_workspace():raise ValueError(OTHER_WORKSPACE)
    return view
def register(server,check):
    _app_tools._ENTITY_KIND.setdefault("Projects","projects")
    _app_tools._NOTIFY_SCRIPTS.setdefault("projects",_app_tools._notify_js("projects","projects"))
    project=active_project
    def task_owner(task_id):
        wanted=_number(task_id,"task_id")
        store=_store()
        for summary in store.list_projects(include_archived=True):
            for task in store.tasks(summary["id"]) or []:
                if int(task.get("id") or 0)==wanted:return summary,dict(task)
        raise ValueError(TASK_NOT_FOUND)
    def precheck(tool_name,arguments):
        _approval.locked()
        if _ai.tool_decision(tool_name)=="deny":check(tool_name,arguments)
    def gate(tool_name,arguments,project_id,force_ask=False,shown=()):
        precheck(tool_name,arguments)
        view=project(project_id)
        check(tool_name,dict({"project":view.get("name","")},**arguments),force_ask=force_ask,shown=shown)
        return view
    def confirmed(tool_name,arguments,build,force_ask=False):
        if not force_ask:return _approval.confirmed(check,tool_name,arguments,build)
        precheck(tool_name,arguments)
        plan=build()
        check(tool_name,dict(plan.get("named") or {},**arguments),force_ask=True,shown=plan["shown"])
        try:again=build()
        except ValueError:raise ValueError(_approval.CHANGED) from None
        if again["final"]!=plan["final"] or again["shown"]!=plan["shown"]:raise ValueError(_approval.CHANGED)
        return again
    @server.tool(description="List the projects of the active workspace. A project is the profile of one client engagement: it links target profiles, reports, notes, chains, saved terminal sessions and evidence. Each row: id, uid, name, client, status (planned, active, on_hold, done), color, archived and counts of linked targets, reports and notes. Archived projects are left out unless include_archived is true. other_workspaces counts the projects the operator keeps in other workspaces.")
    def projects_list(include_archived: bool=False) -> dict:
        check("projects_list",{"include_archived":include_archived})
        store=_store()
        rows=store.list_projects(include_archived=bool(include_archived))
        everywhere=store.list_projects(include_archived=bool(include_archived),all_workspaces=True)
        return _scrub({"items":[summary_view(row) for row in rows],"workspace_id":_active_workspace(),"other_workspaces":max(0,len(everywhere)-len(rows))})
    @server.tool(description="Read one project of the active workspace by project_id from projects_list: its fields (name, client, code, status, color, dates, scope reminder, description, contacts, default target and report, revision) and its links as {kind, ref, label, state}. state is ok, missing or archived. Reading a linked item itself still needs that area's permission (targets_list, reports_get, notes_get ...).")
    def projects_get(project_id: int) -> dict:
        check("projects_get",{"project_id":project_id})
        view=project(project_id)
        links=_store().links(view["id"])
        return _scrub({"project":project_view(view),"links":[link_view(row) for row in links or [] if isinstance(row,dict)]})
    @server.tool(description="The overview of one project: linked targets with their engagement status, reports with findings by severity, findings_total, open tasks (with their ids for project_task_update), notes linked directly or through a target, saved terminal sessions, Loot and evidence counts (never Loot values) and the 10 latest runs tagged with the project. Run commands are shown only when AI Roles > Terminal > Read is Allow.")
    def project_overview(project_id: int) -> dict:
        check("project_overview",{"project_id":project_id})
        view=project(project_id)
        return _scrub(overview_view(_overview().overview(view["id"])))
    @server.tool(description="The timeline of one project, newest first: milestones and entries, status changes, links and unlinks, report status changes, tagged runs and evidence. Each entry: ts, kind, title, detail, ref_kind, ref, source (user, ai, system). before (an ISO time from the last entry you have) pages back; limit is at most 200. Run entries show their command only when Terminal > Read is Allow, evidence details only when Reports > Read is Allow.")
    def project_timeline(project_id: int,before: str="",limit: int=100) -> dict:
        check("project_timeline",{"project_id":project_id,"before":before,"limit":limit})
        view=project(project_id)
        rows=_overview().timeline(view["id"],before=_norm(before),limit=_limit(limit,100,TIMELINE_MAX))
        return _scrub({"items":timeline_views(rows)})
    @server.tool(description="Runs tagged with one project, newest first: terminal jobs, fan out and chain runs started from a terminal tab bound to the project. Each run: job_key, state, exit_code, started and ended, target_name, source, session_id, chain_name and the command (secrets redacted). The command is shown only when AI Roles > Terminal > Read is Allow. limit is at most 200.")
    def project_runs(project_id: int,limit: int=50) -> dict:
        check("project_runs",{"project_id":project_id,"limit":limit})
        view=project(project_id)
        rows=_overview().runs(view["id"],limit=_limit(limit,50,RUNS_MAX))
        return _scrub({"items":run_views(rows),"commands_shown":terminal_visible()})
    @server.tool(description="Which projects an item is linked to. kind is target, report, note, chain, session or evidence; ref is the target id, report uid, note id, chain id, saved session id or evidence uid. Returns project summaries.")
    def projects_of_item(kind: str,ref: str) -> dict:
        check("projects_of_item",{"kind":kind,"ref":ref})
        rows=_store().projects_of(_kind(kind),_norm(ref))
        return _scrub({"items":[summary_view(row) for row in rows or [] if isinstance(row,dict)]})
    @server.tool(description="List the archived projects of the active workspace. projects_unarchive brings one back.")
    def projects_archived_list() -> dict:
        check("projects_archived_list",{})
        rows=_store().list_projects(include_archived=True)
        return _scrub({"items":[summary_view(row) for row in rows if isinstance(row,dict) and row.get("archived")]})
    @server.tool(description="Create a project in the active workspace (a project stays in its workspace). name is required (1 to 120 characters, unique in the workspace); client, code (a free reference such as a PO or SOW id), status (planned, active, on_hold, done; default active), start_date and end_date (YYYY-MM-DD), scope_note (the scope reminder shown on bound terminal tabs) and target_ids (target ids from targets_list to link; the first becomes the default target). Nothing is created when a value is not valid: errors lists what to fix. Needs Projects > Add.")
    def projects_create(name: str,client: str="",code: str="",status: str="active",start_date: str="",end_date: str="",scope_note: str="",target_ids: list|None=None) -> dict:
        arguments={"name":name,"client":client,"code":code,"status":status,"start_date":start_date,"end_date":end_date}
        precheck("projects_create",arguments)
        targets=[]
        for item in (target_ids if isinstance(target_ids,list) else [target_ids] if target_ids else []):
            if _norm(item) and _norm(item) not in targets:targets.append(_norm(item))
        if len(targets)>LINK_ITEMS_MAX:raise ValueError(f"Link at most {LINK_ITEMS_MAX} targets at once.")
        payload={"name":_norm(name),"client":_norm(client),"code":_norm(code),"status":_norm(status).lower() or "active","start_date":_norm(start_date),"end_date":_norm(end_date),"scope_note":str(scope_note or "")}
        _clean,errors=_model().normalize_project(dict(payload))
        if errors:return {"created":False,"errors":list(errors)[:50]}
        shown=[("Project",field_lines(payload,[key for key in ("name","client","code","status","start_date","end_date","scope_note") if payload.get(key)])),("Targets",LINE_BREAK.join(targets[:SHOWN_LINKS_MAX]) or "(none)")]
        check("projects_create",dict(arguments,targets=len(targets)),shown=shown)
        try:view=_store().create(dict(payload,target_ids=targets,source="ai"))
        except ValueError as error:return {"created":False,"errors":[{"field":"","message":str(error)}]}
        return _scrub({"created":True,"project":project_view(view),"errors":[]})
    @server.tool(description='Change fields of one project. patch holds only the fields to change: name, client, code, status (planned, active, on_hold, done), color (blue, green, amber, red, violet, teal, grey), start_date, end_date (YYYY-MM-DD), scope_note, description, contacts (the full new list of {name, role, email, phone, note, primary}), default_target_id (a linked target) and default_report_uid (a linked report). revision is the revision from projects_get: when the project changed since, nothing is saved. The approval shows every changed field before and after. Needs Projects > Edit.')
    def projects_update(project_id: int,patch: dict,revision: int|None=None) -> dict:
        precheck("projects_update",{"project_id":project_id})
        changes=clean_patch(patch)
        def build():
            before=project(project_id)
            changed=[key for key in EDITABLE_FIELDS if key in changes and before.get(key)!=changes[key]]
            if not changed:raise ValueError(NOTHING_CHANGES)
            return {"named":{"project":before.get("name","")},"final":(before.get("revision"),json.dumps({key:changes[key] for key in changed},sort_keys=True,default=str)),"shown":_approval.before_after(field_lines(before,changed),field_lines(changes,changed)),"before":before,"patch":{key:changes[key] for key in changed}}
        plan=confirmed("projects_update",{"project_id":project_id,"fields":sorted(changes)},build)
        before=plan["before"]
        expected=before.get("revision") if revision is None else _number(revision,"revision")
        view=_conflict_safe(lambda:_store().update(before["id"],dict(plan["patch"],source="ai"),expected))
        out={"project":project_view(view),"changed":sorted(plan["patch"])}
        if plan["patch"].get("status")=="done":out["hint"]=DONE_HINT
        return _scrub(out)
    @server.tool(description='Link items to a project. items is a list like [{"kind": "target", "ref": "<target id>"}, {"kind": "report", "ref": "<report uid>"}, {"kind": "note", "ref": "12"}]. kind is target (a profile of the project workspace), report, note, chain, session (a saved terminal session) or evidence. A report belongs to at most one project: when it is in another one the call fails unless that item has "move": true, and a move always asks the operator. Linking never moves or changes the item itself. Needs Projects > Edit.')
    def project_link(project_id: int,items: list) -> dict:
        precheck("project_link",{"project_id":project_id})
        clean=link_items(items)
        moving=any(item.get("move") for item in clean)
        def build():
            before=project(project_id)
            current={(row.get("kind"),_norm(row.get("ref"))) for row in _store().links(before["id"]) or [] if isinstance(row,dict)}
            added=[item for item in clean if (item["kind"],item["ref"]) not in current]
            if not added:raise ValueError("Every item is already linked to this project.")
            lines="\n".join(link_line(item)+(" (moved from its project)" if item.get("move") else "") for item in added[:SHOWN_LINKS_MAX])
            if len(added)>SHOWN_LINKS_MAX:lines+=f"\n... and {len(added)-SHOWN_LINKS_MAX} more not shown"
            return {"named":{"project":before.get("name","")},"final":(before.get("revision"),tuple(sorted(current)),json.dumps(added,sort_keys=True)),"shown":[("Links added",_scrub(lines))],"before":before,"added":added}
        plan=confirmed("project_link",{"project_id":project_id,"items":len(clean),"move":moving},build,force_ask=moving)
        try:links=_store().link(plan["before"]["id"],plan["added"],linked_by="ai")
        except ValueError as error:
            text=str(error)
            if text.lower().startswith("moved:"):raise ValueError(text.split(":",1)[1].strip()+' Pass "move": true on that item to move the report to this project; the operator is asked.') from None
            raise
        return _scrub({"links":[link_view(row) for row in links or [] if isinstance(row,dict)]})
    @server.tool(description="Remove one link from a project (kind and ref as projects_get lists them). The item itself is not changed or deleted. Unlinking the default target or the default report clears that default. Needs Projects > Edit.")
    def project_unlink(project_id: int,kind: str,ref: str) -> dict:
        precheck("project_unlink",{"project_id":project_id,"kind":kind,"ref":ref})
        wanted=(_kind(kind),_norm(ref))
        def build():
            before=project(project_id)
            found=next((row for row in _store().links(before["id"]) or [] if isinstance(row,dict) and (row.get("kind"),_norm(row.get("ref")))==wanted),None)
            if found is None:raise ValueError("That item is not linked to this project.")
            return {"named":{"project":before.get("name","")},"final":(before.get("revision"),wanted),"shown":[("Link removed",_scrub(link_line({"kind":wanted[0],"ref":wanted[1],"label":found.get("label")})))],"before":before}
        plan=confirmed("project_unlink",{"project_id":project_id,"kind":wanted[0],"ref":wanted[1]},build)
        links=_store().unlink(plan["before"]["id"],wanted[0],wanted[1],source="ai")
        return _scrub({"links":[link_view(row) for row in links or [] if isinstance(row,dict)]})
    @server.tool(description="Add a task to a project: title (at most 300 characters) and an optional due date (YYYY-MM-DD). Needs Projects > Edit.")
    def project_task_add(project_id: int,title: str,due: str="") -> dict:
        precheck("project_task_add",{"project_id":project_id})
        if not _norm(title):raise ValueError("Give the task a title.")
        view=gate("project_task_add",{"title":_norm(title)[:300],"due":due},project_id)
        return _scrub({"task":_store().task_add(view["id"],_norm(title),_norm(due))})
    @server.tool(description='Change a task of a project by task_id (from project_overview tasks_open). patch holds only what changes: title, done (true or false) and due (YYYY-MM-DD, empty to clear). The approval shows the task before and after. Needs Projects > Edit.')
    def project_task_update(task_id: int,patch: dict) -> dict:
        precheck("project_task_update",{"task_id":task_id})
        if not isinstance(patch,dict) or not patch:raise ValueError('patch must be an object such as {"done": true}.')
        unknown=sorted(str(key) for key in patch if key not in TASK_FIELDS)
        if unknown:raise ValueError("A task has only title, done and due.")
        clean=dict(patch)
        if "done" in clean:clean["done"]=bool(clean["done"])
        keys=[key for key in TASK_FIELDS if key in clean]
        def build():
            summary,task=task_owner(task_id)
            return {"named":{"project":summary.get("name","")},"final":(json.dumps(task,sort_keys=True,default=str),json.dumps(clean,sort_keys=True,default=str)),"shown":_approval.before_after(field_lines(task,keys),field_lines(clean,keys)),"task":task}
        plan=confirmed("project_task_update",{"task_id":task_id,"fields":keys},build)
        return _scrub({"task":_store().task_update(plan["task"]["id"],clean)})
    @server.tool(description="Add an entry to a project timeline: kind milestone or entry, a title (at most 300 characters) and an optional detail (at most 4000). It is marked as written by the AI. Needs Projects > Edit.")
    def project_event_add(project_id: int,kind: str,title: str,detail: str="") -> dict:
        precheck("project_event_add",{"project_id":project_id,"kind":kind})
        event_kind=_norm(kind).lower()
        if event_kind not in USER_EVENT_KINDS:raise ValueError("kind is milestone or entry.")
        if not _norm(title):raise ValueError("Give the entry a title.")
        view=gate("project_event_add",{"kind":event_kind,"title":_norm(title)[:300]},project_id,shown=[("Entry",field_lines({"title":title,"detail":detail},["title","detail"]))])
        event=_store().add_event(view["id"],event_kind,_norm(title),str(detail or ""),"","",source="ai")
        return _scrub({"event":event})
    @server.tool(description="Archive projects by id. An archived project is kept with its links, leaves the project list and pickers, and comes back with projects_unarchive. Nothing linked to it is archived. Needs Projects > Edit.")
    def projects_archive(project_ids: list) -> dict:
        precheck("projects_archive",{"project_ids":project_ids})
        ids=_ids(project_ids,"project id")
        names=[project(identifier).get("name","") for identifier in ids]
        check("projects_archive",{"project_ids":ids,"projects":names[:20]})
        return _scrub(_archive().archive("projects",ids,"manual"))
    @server.tool(description="Bring archived projects back into the project list, by id. Needs Projects > Edit.")
    def projects_unarchive(project_ids: list) -> dict:
        precheck("projects_unarchive",{"project_ids":project_ids})
        ids=_ids(project_ids,"project id")
        names=[project(identifier).get("name","") for identifier in ids]
        check("projects_unarchive",{"project_ids":ids,"projects":names[:20]})
        return _scrub(_archive().unarchive("projects",ids))
    @server.tool(description="Delete one project. It goes to the Recycle Bin with its links, tasks and timeline; nothing linked to it (targets, reports, notes, chains, sessions, evidence) is deleted. Needs Projects > Delete, which is Deny by default.")
    def projects_delete(project_id: int) -> dict:
        view=gate("projects_delete",{"project_id":project_id},project_id)
        result=_store().delete(view["id"])
        return {"deleted":True,"recycled":bool((result or {}).get("recycled",True)),"project":view.get("name","")}
    @server.tool(description="Delete one task of a project by task_id. Needs Projects > Delete, which is Deny by default.")
    def project_task_delete(task_id: int) -> dict:
        precheck("project_task_delete",{"task_id":task_id})
        summary,task=task_owner(task_id)
        check("project_task_delete",{"task_id":task_id,"project":summary.get("name",""),"task":_norm(task.get("title"))[:300]})
        _store().task_delete(task["id"])
        return {"deleted":True,"task_id":task["id"]}
    @server.tool(description="List the task checklist templates: built in ones (external, internal, web, Active Directory, wireless, retest) and the operator's own. Each: uid (pass it as template_id), name, engagement, description, builtin, count of tasks and tasks per phase (Pre engagement, Recon, Scanning, Exploitation, Post exploitation, Reporting, Clean up). project_id adds suggested, the checklist that matches the report template of the project's report.")
    def project_task_templates_list(project_id: int|None=None) -> dict:
        check("project_task_templates_list",{"project_id":project_id})
        out={"items":_templates().list_templates()}
        if project_id not in (None,""):
            view=project(project_id)
            out["suggested"]=_templates().suggestion(view["id"])
        return _scrub(out)
    @server.tool(description="Add the tasks of a checklist template to a project. template_id is a uid from project_task_templates_list; task_ids (task keys of the template) limits it to some tasks, empty adds every task. Tasks already added from the same template are skipped, so repeating the call adds nothing twice. Due dates follow the template rules from the project start and end dates. The approval lists the tasks. Needs Projects > Edit.")
    def project_task_template_apply(project_id: int,template_id: str,task_ids: list|None=None) -> dict:
        precheck("project_task_template_apply",{"project_id":project_id,"template_id":template_id})
        wanted=None if not task_ids else [_norm(item) for item in (task_ids if isinstance(task_ids,list) else [task_ids]) if _norm(item)]
        def build():
            before=project(project_id)
            preview=_templates().preview(before["id"],_norm(template_id))
            rows=[task for phase in preview["phases"] for task in phase["tasks"] if not task["applied"] and (wanted is None or task["key"] in wanted)]
            if not rows:raise ValueError("Every task of that checklist is already in the project.")
            lines=LINE_BREAK.join(task["title"]+(" (due "+task["due_date"]+")" if task["due_date"] else "") for task in rows[:SHOWN_LINKS_MAX])
            if len(rows)>SHOWN_LINKS_MAX:lines+=LINE_BREAK+f"... and {len(rows)-SHOWN_LINKS_MAX} more not shown"
            return {"named":{"project":before.get("name",""),"template":preview["template"]["name"]},"final":(before.get("revision"),preview["template"]["uid"],tuple(task["key"] for task in rows)),"shown":[("Tasks added",_scrub(lines))],"before":before,"keys":[task["key"] for task in rows]}
        plan=confirmed("project_task_template_apply",{"project_id":project_id,"template_id":_norm(template_id)},build)
        return _scrub(_templates().apply(plan["before"]["id"],_norm(template_id),plan["keys"],source="ai"))
    @server.tool(description="The operator activity log of one project, newest first: timeline events, terminal jobs, command runs, chain runs, evidence, scope overrides, time entries, scheduled runs and sync imports. since and until are dates (YYYY-MM-DD) or ISO times; limit is at most 200. Commands are shown as stored commands with placeholders or with secrets redacted, and only when AI Roles > Terminal > Read is Allow.")
    def project_activity(project_id: int,since: str="",until: str="",limit: int=100) -> dict:
        check("project_activity",{"project_id":project_id,"since":since,"until":until})
        view=project(project_id)
        data=_activity().activity(view["id"],{"since":_norm(since),"until":_norm(until),"limit":_limit(limit,100,ACTIVITY_MAX)})
        return _scrub({"items":activity_views(data["items"]),"total":data["total"],"counts":data["counts"]})
    @server.tool(description="Time logged on one project: total hours, entries, hours per day and per ISO week, whether a timer is running, and the first and last activity (the testing window).")
    def project_time_summary(project_id: int) -> dict:
        check("project_time_summary",{"project_id":project_id})
        view=project(project_id)
        return _scrub(_time().summary(view["id"]))
    @server.tool(description="Element values set on one project. In a run with the project (a bound terminal tab, a project chain or a call with project_uid) these values are offered first and preselected. Values of secret elements are always hidden.")
    def project_elements_list(project_id: int) -> dict:
        check("project_elements_list",{"project_id":project_id})
        view=project(project_id)
        data=_elements().list_values(view["id"])
        return _scrub({"items":[_pick(item,("name","value","secret","note","value_type","updated_at")) for item in data["items"]]})
    @server.tool(description="Set the project value of one element, for example name User_Agent and the client's agent string. Runs with the project use it as the default value. Secret elements (passwords, tokens, keys) are refused: the operator sets those in the Projects page. The approval shows the value before and after. Needs Projects > Edit.")
    def project_element_set(project_id: int,name: str,value: str) -> dict:
        precheck("project_element_set",{"project_id":project_id,"name":name})
        elements=_elements()
        clean_name=elements.valid_name(name)
        if elements.is_secret(clean_name):raise ValueError("Secret elements are set by the operator in the Projects page.")
        def build():
            before=project(project_id)
            current=next((item for item in elements.list_values(before["id"])["items"] if item["key"]==clean_name.lower()),None)
            old=current["value"] if current else "(not set)"
            if current and current["value"]==str(value):raise ValueError(NOTHING_CHANGES)
            return {"named":{"project":before.get("name",""),"element":clean_name},"final":(before.get("revision"),clean_name.lower(),str(value)),"shown":_approval.before_after(field_lines({clean_name:old},[clean_name]),field_lines({clean_name:str(value)},[clean_name])),"before":before}
        plan=confirmed("project_element_set",{"project_id":project_id,"name":clean_name},build)
        item=elements.set_value(plan["before"]["id"],clean_name,value,"",source="ai")
        return _scrub({"element":_pick(item,("name","value","secret","value_type","updated_at"))})
    return server
