from Cores.Bridge import mcp_app_tools as _app_tools
from Cores.Services import ai_service as _ai
from Cores.Services import graph_service as _graph
TOOL_KEY="targets_read"
TOOLS=("graph_paths",)
LOOT_ENTITY="Loot"
LOOT_DENIED="graph_paths lists credentials, so it also needs AI Roles > Loot > Read. Nothing was read."
STEP_KEYS=("kind","from","to","from_label","to_label","admin","services","text")
def register_permissions():
    if TOOL_KEY not in _ai.PERMISSION_TOOL_MAP:return
    for tool in TOOLS:
        if _ai.permission_key(tool) is None:_ai.PERMISSION_TOOL_MAP[TOOL_KEY].append(tool)
def all_tool_names():return list(TOOLS)
register_permissions()
def _norm(value):return (str(value) if value is not None else "").strip()
def loot_decision():
    try:
        from Cores.Bridge import mcp_loot_reuse_tools as _loot_tools
        _loot_tools.register_permissions()
    except Exception:pass
    key=(_ai._ENTITY_ACTIONS.get(LOOT_ENTITY) or {}).get("Read")
    if not key:return "allow"
    tools=_ai.PERMISSION_TOOL_MAP.get(key) or []
    return _ai.tool_decision(tools[0]) if tools else _ai.get_permission_levels().get(key,"deny")
def _credential_id(node_id):
    text=_norm(node_id)
    return int(text[2:]) if text.startswith("c:") and text[2:].isdigit() else None
def path_view(path):
    steps=[]
    for step in path.get("steps") or []:
        row={key:step.get(key) for key in STEP_KEYS}
        row["loot_id"]=_credential_id(step.get("credential"))
        steps.append(row)
    return {"length":path.get("length",0),"nodes":list(path.get("nodes") or []),"steps":steps,"text":path.get("text","")}
def _scrub(value):
    from Cores.Services import mcp_local_service as _mcp_local
    return _mcp_local.mask_live_secrets(_app_tools._cap(value))
def register(server,check):
    @server.tool(description='Attack paths in the host graph of the active workspace, or of one project with project_id from projects_list. A path follows two kinds of steps: a credential found on a host (Loot saved on that profile) and a credential that works on a host (a successful Loot check, marked admin when it gave admin rights). start is "owned" (every host with an admin check or a profile marked Compromised), a host IP or name, a credential as loot:<id>, or a user name. end is a host IP or name, a credential as loot:<id> or a user name. Returns the shortest paths, at most max_paths (1 to 20), as steps with labels and loot ids. Credentials are shown by user name, kind and hash type only, never their values. Needs Targets > Read and Loot > Read.')
    def graph_paths(start: str="owned",end: str="",project_id: int=0,max_paths: int=5) -> dict:
        arguments={"start":_norm(start)[:200],"end":_norm(end)[:200],"project_id":project_id,"max_paths":max_paths}
        check("graph_paths",arguments)
        decision=loot_decision()
        if decision=="deny":raise ValueError(LOOT_DENIED)
        if decision=="ask":check("graph_paths",dict(arguments,credentials="user names, kinds and hash types of Loot"),force_ask=True)
        scope={}
        if project_id not in (None,"",0,"0"):
            from Cores.Bridge import mcp_project_tools as _project_tools
            scope["project_uid"]=_norm(_project_tools.active_project(project_id).get("uid"))
        result=_graph.paths(scope,start,end,max_paths)
        return _scrub({"paths":[path_view(path) for path in result["paths"]],"start":result["start"],"end":result["end"],"reachable":result["reachable"],"message":result["message"]})
    return server
