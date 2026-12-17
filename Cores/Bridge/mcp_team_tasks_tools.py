from Cores.Bridge import mcp_approval as _approval
from Cores.Bridge import mcp_project_tools as _project_tools
from Cores.Services import ai_service as _ai
READ_KEY="projects_read"
WRITE_KEY="projects_edit"
READ_TOOLS=("my_tasks_list","purple_runs_list")
WRITE_TOOLS=("purple_run_record",)
TOOL_NAMES=READ_TOOLS+WRITE_TOOLS
TASK_KEYS=("uid","kind","kind_label","title","detail","note","due","overdue","state","state_label","created_at","updated_at","done_at")
RUN_KEYS=("uid","technique_id","technique_name","tactic","ran_at","target","expected","outcome","outcome_label","detection_source","blue_notes","notes","from_terminal","source","url")
SUMMARY_KEYS=("runs","reported","counts","techniques","seen_percent","alerted_percent","blocked_percent","missed_percent","coverage")
NEEDS_TERMINAL="Linking a terminal job needs AI Roles > Terminal > Read."
def register_permissions():
    for key,action,names in ((READ_KEY,"Read",READ_TOOLS),(WRITE_KEY,"Edit",WRITE_TOOLS)):
        tools=_ai.PERMISSION_TOOL_MAP.get(key)
        if tools is None:
            _ai.register_permission(key,"Projects",action,list(names))
            continue
        for name in names:
            if name not in tools:tools.append(name)
def all_tool_names():return list(TOOL_NAMES)
register_permissions()
def _assignments():
    from Cores.Services.projects import assignments
    return assignments
def _purple():
    from Cores.Services.projects import purple
    return purple
def task_view(item):
    out={key:item.get(key) for key in TASK_KEYS}
    out["project"]={"id":item["project"]["id"],"uid":item["project"]["uid"],"name":item["project"]["name"]}
    out["assigned_by"]=item["assigner"]["label"]
    return out
def my_tasks(state="open"):
    found=_assignments().my_tasks(_project_tools._norm(state).lower() or "open")
    return _project_tools._scrub({"tasks":[task_view(item) for item in found["items"]],"count":found["count"],"open":found["open"],"overdue":found["overdue"],"note":"Tasks assigned to the operator of this device, by the operator or by a paired teammate over team chat. Read only: the operator marks a task done on the Projects page, My tasks."})
def run_view(run,show_terminal):
    out={key:run.get(key) for key in RUN_KEYS}
    out["command"]=_project_tools.HIDDEN_COMMAND if run.get("from_terminal") and not show_terminal else _project_tools._redacted(run.get("command"))
    return out
def purple_runs(project_id):
    view=_project_tools.active_project(project_id)
    data=_purple().list_runs(view["id"],False)
    show=_project_tools.terminal_visible()
    return _project_tools._scrub({"project":{"id":view["id"],"name":view.get("name","")},"runs":[run_view(run,show) for run in data["runs"]],"count":data["count"],"summary":{key:data["summary"][key] for key in SUMMARY_KEYS},"coverage_by_technique":[{key:row[key] for key in ("technique_id","technique_name","tactic","runs","coverage")} for row in data["summary"]["by_technique"]],"outcomes":[item["id"] for item in data["outcomes"]]})
def register(server,check):
    @server.tool(description="List the tasks assigned to the operator of this LOYA NG device: findings, checklist tasks and hosts that the operator took or that a paired teammate assigned over team chat. Each task: uid, kind (finding, task, host), title, detail, note, due, overdue, state (open, done, unassigned), the project and who assigned it. state filters by open (default), done or all. Read only. Needs Projects > Read.")
    def my_tasks_list(state: str="open") -> dict:
        check("my_tasks_list",{"state":state})
        return my_tasks(state)
    @server.tool(description="List the purple team runs of one project of the active workspace, newest first, with the coverage summary. Each run: ATT&CK technique_id, technique_name and tactic, ran_at (UTC), target, command (secrets masked; hidden without Terminal > Read when it came from the terminal history), expected detection, outcome (pending, detected, alerted, blocked, missed), detection_source and the blue team notes. summary counts runs per outcome and the share that was seen, alerted, blocked and missed. Read only. Needs Projects > Read.")
    def purple_runs_list(project_id: int) -> dict:
        check("purple_runs_list",{"project_id":project_id})
        return purple_runs(project_id)
    @server.tool(description="Record one purple team run on a project of the active workspace: technique_id is an ATT&CK id from the bundled index (T1110 or T1110.003), command is what was run, expected is the detection the blue team should have, outcome is what the blue team saw (pending by default, or detected, alerted, blocked, missed), with optional target, detection_source (the tool or rule that saw it), blue_notes, notes and ran_at (ISO time, now by default). job_key links the run to a terminal job of the project (from project_runs) and takes its command and time; that needs Terminal > Read. Nothing is run by this call. The run is marked as recorded by the AI. Needs Projects > Edit.")
    def purple_run_record(project_id: int,technique_id: str,command: str="",expected: str="",outcome: str="pending",target: str="",detection_source: str="",blue_notes: str="",notes: str="",ran_at: str="",job_key: str="") -> dict:
        _approval.locked()
        arguments={"project_id":project_id,"technique_id":_project_tools._norm(technique_id).upper(),"outcome":_project_tools._norm(outcome).lower() or "pending"}
        if _ai.tool_decision("purple_run_record")=="deny":check("purple_run_record",arguments)
        view=_project_tools.active_project(project_id)
        payload={"technique_id":arguments["technique_id"],"command":command,"expected":expected,"outcome":arguments["outcome"],"target":target,"detection_source":detection_source,"blue_notes":blue_notes,"notes":notes,"ran_at":ran_at}
        if _project_tools._norm(job_key):
            if not _project_tools.terminal_visible():raise ValueError(NEEDS_TERMINAL)
            payload.update(history_kind="job",history_ref=_project_tools._norm(job_key))
        shown=[("Technique",arguments["technique_id"]),("Command",_project_tools._redacted(_project_tools._norm(command)[:300]) or ("terminal job "+_project_tools._norm(job_key) if _project_tools._norm(job_key) else "")),("Expected detection",_project_tools._norm(expected)[:300]),("Blue team result",arguments["outcome"])]
        check("purple_run_record",dict({"project":view.get("name","")},**arguments),shown=shown)
        run=_purple().save(view["id"],payload,"ai")
        return _project_tools._scrub({"run":run_view(run,_project_tools.terminal_visible())})
