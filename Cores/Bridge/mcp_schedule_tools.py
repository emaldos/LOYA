from Cores.Services import ai_service as _ai
PERMISSION_KEY="chains_read"
TOOL_NAMES=("schedules_list",)
LIST_KEYS=("id","name","kind","chain_id","command_id","project_uid","target_ids","spec_text","enabled","state","last_run_at","next_run_at")
LOG_KEYS=("planned_at","started_at","ended_at","state","message")
def register_permissions():
    tools=_ai.PERMISSION_TOOL_MAP.get(PERMISSION_KEY)
    if tools is None:
        _ai.register_permission(PERMISSION_KEY,"Action Chains","Read",list(TOOL_NAMES))
        return
    for name in TOOL_NAMES:
        if name not in tools:tools.append(name)
def all_tool_names():return list(TOOL_NAMES)
register_permissions()
def _hide(value):
    try:
        from Cores.Bridge import mcp_profile_tools as _profile_tools
        return _profile_tools.secret_hider()(value)
    except Exception:return value
def schedule_rows():
    from Cores.Services import run_schedules as _schedules
    rows=[]
    for row in _schedules.list_schedules({}):
        item={key:row.get(key) for key in LIST_KEYS}
        item["approval_expires_at"]=row["approval"]["expires_at"]
        item["approval_expired"]=row["approval"]["expired"]
        last=row.get("last_log")
        item["last_run"]={key:last.get(key) for key in LOG_KEYS} if last else None
        rows.append(item)
    return rows
def register(server,check):
    @server.tool(description="List the operator's scheduled runs (Action Chains, chain diagrams and rescans that run on a timer while LOYA is open): id, name, kind, chain or command id, project uid, profile ids, when it runs, enabled, state, last and next run time, approval expiry and the last run result. Read only: an AI can never create, edit, approve, enable or start a schedule.")
    def schedules_list() -> dict:
        check("schedules_list",{})
        from Cores.Services import run_schedules as _schedules
        return _hide({"items":schedule_rows(),"enabled":_schedules.get_settings()["enabled"]})
