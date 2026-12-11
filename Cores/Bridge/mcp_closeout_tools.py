from Cores.Services import ai_service as _ai
PERMISSION_KEY="projects_read"
TOOL_NAMES=("project_closeout_status",)
def register_permissions():
    tools=_ai.PERMISSION_TOOL_MAP.get(PERMISSION_KEY)
    if tools is None:
        _ai.register_permission(PERMISSION_KEY,"Projects","Read",list(TOOL_NAMES))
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
def closeout_status(project_id):
    from Cores.Services.projects import closeout as _closeout
    return _hide(_closeout.progress(project_id))
def register(server,check):
    @server.tool(description="Read the engagement close-out of a project: whether it was started, the state of each step (cleanup checklist, pause schedules, final report, evidence manifest, OSINT retention, archive) and the cleanup items still to do on the client's systems (category, description, target, where it was found). Read only: an AI can never change a cleanup item, finish a step, erase data or archive the project.")
    def project_closeout_status(project_id: int) -> dict:
        check("project_closeout_status",{"project_id":project_id})
        return closeout_status(project_id)
