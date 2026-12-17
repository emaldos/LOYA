from Cores.Services import ai_service as _ai
from Cores.Services.plugins import service as _plugins
PERMISSION_KEY="plugins_read"
TOOL_NAMES=("plugins_list",)
def register_permissions():
    tools=_ai.PERMISSION_TOOL_MAP.get(PERMISSION_KEY)
    if tools is None:
        _ai.register_permission(PERMISSION_KEY,"Plugins","Read",list(TOOL_NAMES),default="allow")
        return
    for name in TOOL_NAMES:
        if name not in tools:tools.append(name)
def all_tool_names():return list(TOOL_NAMES)
register_permissions()
def register(server,check):
    @server.tool(description="List the LOYA NG plugins installed by the operator: id, name, version, author, kinds (finding_pack, checklist, report_theme, chain_pack), the permissions each one declared, whether it is turned on, its signature status and the fingerprint of the key that signed it. Read only: an AI client can never install, turn on, turn off or remove a plugin, or trust a signing key.")
    def plugins_list() -> dict:
        check("plugins_list",{})
        return _plugins.read_only_listing()
