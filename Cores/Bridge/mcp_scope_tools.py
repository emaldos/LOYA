from Cores.Services import ai_service as _ai
TOOLS=("scope_get","scope_check")
PERMISSION_KEY="targets_read"
RULES_SHOWN=300
def register_permissions():
    tools=_ai.PERMISSION_TOOL_MAP.get(PERMISSION_KEY)
    if tools is None:return
    for name in TOOLS:
        if name not in tools:tools.append(name)
def all_tool_names():return list(TOOLS)
register_permissions()
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _project_uid(project_id):
    if project_id in (None,"",0,"0"):return ""
    from Cores.Bridge import mcp_project_tools as _project_tools
    return _project_tools.active_project(project_id)["uid"]
def _target(target_id):
    target=_text(target_id)
    if not target:return ""
    from Cores.Services.profiles import resolve as _resolve
    if not any(_text(row.get("id"))==target for row in _resolve.workspace_rows(None)):raise ValueError("That profile is not in the active workspace.")
    return target
def _secrets(target_id):
    try:
        from Cores.Services.profiles import resolve as _resolve
        return list(_resolve.RunContext(target_id=target_id or None).secret_values)
    except Exception:return []
def scope_view(project_id="",target_id=""):
    from Cores.Services.scope import gate as _gate
    from Cores.Services.scope import windows as _windows
    project_uid=_project_uid(project_id)
    target=_target(target_id)
    scope=_gate.build_scope({"project_uid":project_uid,"target_id":target})
    return {"scope":scope.label,"enforcement":scope.enforcement,"sources":scope.sources,"rules":[{"mode":rule["mode"],"type":rule["type"],"value":rule.get("value",""),"from":rule.get("label","")} for rule in scope.rules[:RULES_SHOWN]],"rules_total":len(scope.rules),"test_windows":[_windows.text_of(window) for window in scope.windows],"dates":[{"start":start,"end":end,"of":label} for start,end,label in scope.dates],"empty":scope.empty(),"note":"Scope is read only for the AI. Runs out of scope go to the operator; the AI cannot override a scope warning."}
def scope_check_view(command,project_id="",target_id=""):
    from Cores.Services.scope import gate as _gate
    project_uid=_project_uid(project_id)
    target=_target(target_id)
    evaluation=_gate.evaluate([_text(command)],{"project_uid":project_uid,"target_id":target,"path":"mcp","secrets":_secrets(target)})
    return {"status":evaluation["status"],"enforcement":evaluation["enforcement"],"scope":evaluation["scope_label"],"hosts":[{key:item[key] for key in ("host","kind","verdict","rule_label")} for item in evaluation["items"]],"window":evaluation["window"],"summary":_gate.summary(evaluation),"capped":evaluation["capped"]}
def register(server,check):
    @server.tool(description="Read the scope that applies to runs: with project_id (from projects_list or app_context) the project's own rules and test windows plus the scope of every profile linked to it and the project dates; with target_id only, that profile's scope section; with neither, the live profile's. Returns include and exclude rules, test windows, dates and the enforcement (off, warn or block). Read only: no MCP tool changes scope.")
    def scope_get(project_id: int|str="",target_id: str="") -> dict:
        check("scope_get",{"project_id":project_id,"target_id":target_id})
        return scope_view(project_id,target_id)
    @server.tool(description="Check a command against the scope before asking to run it: every IP, CIDR, range, host name and URL in it gets a verdict (in, excluded, not_included or partial) and the test window is checked. status is no_scope, in_scope, out_of_scope, outside_window or blocked. A run that is not in scope always goes to the operator, and blocked runs fail. Secret values are never returned.")
    def scope_check(command: str,project_id: int|str="",target_id: str="") -> dict:
        check("scope_check",{"command":"[checked]","project_id":project_id,"target_id":target_id})
        return scope_check_view(command,project_id,target_id)
