from Cores.Services import ai_service as _ai
PERMISSION_KEY="app_read"
TOOL_NAMES=("workspace_health",)
CHECK_KEYS=("id","area","state","title","detail")
def register_permissions():
    from Cores.Bridge import mcp_app_tools as _app_tools
    _app_tools.register_permissions()
    tools=_ai.PERMISSION_TOOL_MAP[PERMISSION_KEY]
    for name in TOOL_NAMES:
        if name not in tools:tools.append(name)
def all_tool_names():return list(TOOL_NAMES)
register_permissions()
def _hide(value):
    try:
        from Cores.Bridge import mcp_profile_tools as _profile_tools
        return _profile_tools.secret_hider()(value)
    except Exception:return value
def health_result():
    from Cores.Services import health_service as _health
    found=_health.summary()
    items=[]
    for check in found["checks"]:
        item={key:check.get(key) for key in CHECK_KEYS}
        action=check.get("action") or {}
        item["where"]=str(action.get("label") or "")
        items.append(item)
    return {"overall":found["overall"],"counts":found["counts"],"checks":items,"note":"Read only. An AI can never change a setting, make a backup or approve a schedule from here: the operator does that in the app."}
def register(server,check):
    @server.tool(description="Workspace health of this LOYA NG installation, computed locally with no network: encryption at rest, app lock and auto-lock, last backup age, database size and free disk space, quick integrity check, scheduled run approvals that expired or expire soon, failed scheduled runs, held OSINT items and Recycle Bin items about to be deleted, whether the local MCP server is reachable from the network, Team chat listening and a known app update. Each check has id, area, state (ok, warn, bad or info), title, detail and where the operator fixes it. Read only: no secrets, no file paths, no tool changes a setting.")
    def workspace_health() -> dict:
        check("workspace_health",{})
        return _hide(health_result())
