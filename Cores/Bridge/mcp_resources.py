import json
from mcp.server.mcpserver.exceptions import ResourceError
from Cores.Services import ai_service as _ai
PROFILE_URI="loya://live/profile-summary"
FINDINGS_URI="loya://live/findings"
SCOPE_URI="loya://live/scope"
RESOURCE_TOOLS={"loya://app/context":"app_context","loya://targets/live":"targets_live_get",PROFILE_URI:"profile_get",FINDINGS_URI:"profile_get",SCOPE_URI:"scope_get"}
TEMPLATE_TOOLS={"loya://reports/{report_id}/outline":"reports_get"}
CLOSED_STATUSES=("resolved","accepted")
HOSTS_SHOWN=50
PORTS_SHOWN=200
FINDINGS_SHOWN=500
NO_LIVE_TARGET="No live target. The operator sets one in LOYA (Targets, Set live) first."
NOT_IN_WORKSPACE="The live target is not in the active workspace."
def readable(tool_name):return _ai.tool_decision(tool_name)!="deny"
def visible_uri(uri):
    tool=RESOURCE_TOOLS.get(str(uri))
    return tool is None or readable(tool)
def visible_template(uri_template):
    tool=TEMPLATE_TOOLS.get(str(uri_template))
    return tool is None or readable(tool)
def install_gate(server):
    if getattr(server,"_loya_resource_gate",False):return server
    list_resources=server.list_resources
    list_templates=server.list_resource_templates
    async def gated_resources():return [resource for resource in await list_resources() if visible_uri(resource.uri)]
    async def gated_templates():return [template for template in await list_templates() if visible_template(template.uri_template)]
    server.list_resources=gated_resources
    server.list_resource_templates=gated_templates
    server._loya_resource_gate=True
    return server
def live_target():
    from Cores.Bridge import api as _api
    live=_api.SearchAPI().live_target() or {}
    target_id=str(live.get("target_id") or "").strip()
    if not target_id:raise ValueError(NO_LIVE_TARGET)
    return target_id,str(live.get("name") or "")
def profile_row(target_id):
    from Cores.Bridge.profiles_api import ProfilesAPI
    row=ProfilesAPI()._get_store().get_target(target_id)
    if row is None:raise ValueError(NOT_IN_WORKSPACE)
    return row
def profile_view(row,sections,limit):
    from Cores.Bridge import mcp_profile_tools as _profile_tools
    from Cores.Services import osint_ai as _osint_ai
    from Cores.Services.profiles import element_config as _element_config
    return _osint_ai.mask_profile_view(_profile_tools.profile_view(row,_element_config.load(),sections,False,0,limit),row)
def first_text(value):
    if isinstance(value,list):value=value[0] if value else ""
    if isinstance(value,dict):value=value.get("value","")
    return str(value if value is not None else "").strip()
def is_open(finding):return first_text((finding.get("fields") or {}).get("status")).lower() not in CLOSED_STATUSES
def profile_summary_view():
    target_id,name=live_target()
    view=profile_view(profile_row(target_id),["hosts","ports"],PORTS_SHOWN)
    hosts=(view.get("records") or {}).get("hosts") or {"items":[],"total":0}
    return {"target_id":target_id,"name":name,"summary":view.get("summary"),"elements":view.get("elements"),"hosts":dict(hosts,items=list(hosts.get("items") or [])[:HOSTS_SHOWN]),"ports":view.get("ports"),"note":"Secret values are hidden. profile_get reads the whole profile."}
def open_findings_view():
    target_id,name=live_target()
    view=profile_view(profile_row(target_id),["findings"],FINDINGS_SHOWN)
    page=(view.get("records") or {}).get("findings") or {"items":[],"total":0}
    found=[item for item in page.get("items") or [] if is_open(item)]
    return {"target_id":target_id,"name":name,"open":found,"open_total":len(found),"findings_total":page.get("total",len(page.get("items") or [])),"closed_statuses":["Resolved","Accepted"],"note":"Findings of the live profile that are not Resolved or Accepted. Report findings live in Reporting (reports_get)."}
def scope_view():
    from Cores.Bridge import mcp_scope_tools as _scope_tools
    target_id,name=live_target()
    return dict(_scope_tools.scope_view("",target_id),target_id=target_id,name=name)
def masked_json(value):
    text=json.dumps(value,default=str)
    try:
        from Cores.Services import mcp_local_service as _mcp_local
        return _mcp_local.mask_live_secrets(text)
    except Exception:return text
def serve(check,uri,build):
    try:
        check(RESOURCE_TOOLS[uri],{"resource":uri})
        return masked_json(build())
    except (PermissionError,ValueError) as error:raise ResourceError(str(error)) from None
def register(server,check):
    @server.resource(PROFILE_URI,name="live-profile-summary",description="The live target's profile summary: counts, element values (secrets hidden), hosts and open ports. Needs Targets > Read in AI Roles, like profile_get.",mime_type="application/json")
    def resource_live_profile_summary() -> str:
        return serve(check,PROFILE_URI,profile_summary_view)
    @server.resource(FINDINGS_URI,name="live-open-findings",description="The open findings of the live target's profile (every status but Resolved and Accepted) with severity, status and affected hosts. Needs Targets > Read in AI Roles, like profile_get.",mime_type="application/json")
    def resource_live_open_findings() -> str:
        return serve(check,FINDINGS_URI,open_findings_view)
    @server.resource(SCOPE_URI,name="live-scope",description="The scope that applies to runs on the live target: include and exclude rules, test windows, dates and the enforcement. Read only. Needs Targets > Read in AI Roles, like scope_get.",mime_type="application/json")
    def resource_live_scope() -> str:
        return serve(check,SCOPE_URI,scope_view)
    return install_gate(server)
