from Cores.Services import ai_service as _ai
PERMISSION_KEY="projects_read"
TOOL_NAMES=("monitor_changes",)
LIMIT_MAX=100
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
def _filters(kind,target_id,source,severity,since,until,limit,offset):
    out={"limit":max(1,min(LIMIT_MAX,int(limit or 50))),"offset":max(0,int(offset or 0))}
    for key,value in (("kinds",kind),("sources",source),("severities",severity)):
        if str(value or "").strip():out[key]=str(value)
    for key,value in (("target_id",target_id),("since",since),("until",until)):
        if str(value or "").strip():out[key]=str(value).strip()
    return out
def changes(project_id=0,kind="",target_id="",source="",severity="",since="",until="",limit=50,offset=0):
    from Cores.Services import monitor_feed as _feed
    return _hide(_feed.feed(project_id or None,_filters(kind,target_id,source,severity,since,until,limit,offset)))
def register(server,check):
    @server.tool(description="Read the 'What changed' feed of a project (project_id) or of the whole active workspace (project_id 0): new and removed ports, subdomains, hosts, certificates, accounts, leaks and header changes, newest first, each with a severity (high, medium, low). Sources: OSINT history, chain Diff nodes, scheduled runs, profile ports and screenshot compare (a web screenshot that differs from the last one of the same URL; the item names the two evidence ids, never the image). Filters: kind, source and severity take comma separated lists; target_id is one profile; since and until are dates like 2026-12-01. Personal values (names, emails, handles) are always masked. Read only.")
    def monitor_changes(project_id: int = 0, kind: str = "", target_id: str = "", source: str = "", severity: str = "", since: str = "", until: str = "", limit: int = 50, offset: int = 0) -> dict:
        check("monitor_changes",{"project_id":project_id,"kind":kind,"target_id":target_id,"source":source,"severity":severity,"since":since,"until":until,"limit":limit,"offset":offset})
        return changes(project_id,kind,target_id,source,severity,since,until,limit,offset)
