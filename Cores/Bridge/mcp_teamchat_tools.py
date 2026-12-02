from Cores.Services import ai_service as _ai
PERMISSION_KEY="teamchat_read"
TOOL_NAMES=("teamchat_summary",)
ROOM_KEYS=("name","kind","project_uid","members","unread","last_activity")
def register_permissions():
    tools=_ai.PERMISSION_TOOL_MAP.get(PERMISSION_KEY)
    if tools is None:
        _ai.register_permission(PERMISSION_KEY,"Team chat","Read",list(TOOL_NAMES),sensitive=True)
        return
    for name in TOOL_NAMES:
        if name not in tools:tools.append(name)
def all_tool_names():return list(TOOL_NAMES)
register_permissions()
def summary_result(chat=None):
    from Cores.Services.teamchat import service as _service
    raw=(chat or _service.default()).summary()
    rooms=[{key:room.get(key) for key in ROOM_KEYS} for room in raw.get("rooms") or []]
    pending={str(kind):int(count) for kind,count in (raw.get("pending_shares") or {}).items()}
    return {"enabled":bool(raw.get("enabled")),"listening":bool(raw.get("listening")),"paired_devices":int(raw.get("paired_devices") or 0),"rooms":rooms,"pending_shares":pending,"note":"Counts and times only. Team chat messages, shares and files are never available to AI."}
def register(server,check):
    @server.tool(description="Team chat overview, counts and times only: whether Team chat is on and listening, how many devices are paired, each room's name, kind, project uid, member count, unread count and last activity time, and pending share counts per kind. It never returns message text, share labels, file names, addresses or fingerprints, and there is no tool to read or send chat.")
    def teamchat_summary() -> dict:
        check("teamchat_summary",{})
        return summary_result()
