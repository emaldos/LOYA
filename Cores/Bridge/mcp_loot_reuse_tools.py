from Cores.Services import ai_service as _ai
CELLS_MAX=2000
AI_NOTE="Added by the AI assistant"
_PERMISSIONS=(
    ("loot_read","Loot","Read",["loot_reuse_matrix"]),
    ("loot_add","Loot","Add",["loot_check_add"]),
)
def register_permissions():
    for key,entity,action,tools in _PERMISSIONS:
        if key not in _ai.PERMISSION_TOOL_MAP:_ai.register_permission(key,entity,action,tools)
        else:
            for tool in tools:
                if tool not in _ai.PERMISSION_TOOL_MAP[key]:_ai.PERMISSION_TOOL_MAP[key].append(tool)
def all_tool_names():return [tool for _key,_entity,_action,tools in _PERMISSIONS for tool in tools]
register_permissions()
def _checks():
    from Cores.Services import loot_checks
    return loot_checks
def _active_workspace():
    from Cores import target_profiles
    return str(target_profiles.active_profile_id() or "")
def compact_matrix(data):
    columns={column["key"]:column for column in data.get("columns") or []}
    rows=[{"loot_id":row["loot_id"],"user":row["username"],"kind":row["kind"],"hash_type":row["hash_type"],"profile":row["target_name"],"success_hosts":row["success_hosts"],"admin_hosts":row["admin_hosts"],"checked_hosts":row["checked_hosts"],"reused":row["reused"]} for row in data.get("rows") or []]
    cells=[]
    for cell in (data.get("cells") or {}).values():
        column=columns.get(cell["column"]) or {}
        cells.append({"loot_id":cell["loot_id"],"host":column.get("host",""),"profile":column.get("target_name",""),"result":cell["result"],"admin":cell["admin"],"services":sorted({check["service"]+("/"+str(check["port"]) if check["port"] else "") for check in cell["checks"] if check["service"] or check["port"]}),"checked_at":cell["checked_at"],"count":cell["count"]})
    cells.sort(key=lambda cell:(cell["loot_id"],cell["host"]))
    truncated=bool(data.get("truncated")) or len(cells)>CELLS_MAX
    return {"workspace_id":data.get("workspace_id",""),"rows":rows,"hosts":[{"host":column["host"],"profile":column["target_name"],"target_id":column["target_id"]} for column in data.get("columns") or []],"cells":cells[:CELLS_MAX],"totals":data.get("totals") or {},"truncated":truncated,"results":"admin and success mean the credential works on that host (admin with administrator rights); fail, locked, expired, disabled, error and unknown do not."}
def register(server,check):
    @server.tool(description="The credential reuse matrix of the active workspace: which Loot credential was tested on which host and service, and the result (success, admin, fail, locked, expired, disabled, error, unknown). rows are credentials by loot_id with the user, kind and hash type, never the secret; cells give the best result per credential and host with the services tried; reused is true when a credential works on two or more hosts. target_id limits it to the hosts of one profile (targets_list), project_id to the profiles linked to one project (projects_list).")
    def loot_reuse_matrix(target_id: str="",project_id: str="") -> dict:
        check("loot_reuse_matrix",{"target_id":target_id,"project_id":project_id})
        data=_checks().matrix(_active_workspace(),[target_id] if str(target_id or "").strip() else None,str(project_id if project_id is not None else "").strip())
        return compact_matrix(data)
    @server.tool(description="Record that one Loot credential (loot_id from loot_list or loot_reuse_matrix) was tried on a host: host is an IP address or a host name, service a short name like smb, winrm, ssh, rdp, mssql or ldap, port a number or empty, result one of success, admin, fail, locked, expired, disabled, error, unknown. The host is matched to a profile of the active workspace when it can be. A check for the same credential, host, service and port is updated. Never send the secret itself.")
    def loot_check_add(loot_id: int,host: str,service: str="",port: int|None=None,result: str="success") -> dict:
        check("loot_check_add",{"loot_id":loot_id,"host":host,"service":service,"port":port,"result":result})
        checks=_checks()
        from Cores.Services import loot_service as _loot
        item=_loot.get(loot_id)
        if str(item.get("profile_id") or "")!=_active_workspace():raise ValueError("That loot entry is in another workspace.")
        saved=checks.add_check({"loot_id":loot_id,"host":host,"service":service,"port":port,"result":result,"note":AI_NOTE},"manual")
        return {"id":saved["id"],"loot_id":saved["loot_id"],"host":saved["host"],"service":saved["service"],"port":saved["port"],"result":saved["result"],"admin":saved["admin"],"profile":saved.get("target_name",""),"outcome":saved.get("outcome","")}
