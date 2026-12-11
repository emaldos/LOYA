from Cores.Services import ai_service as _ai
TOOLS=("evidence_manifest_preview","evidence_manifest_list","evidence_manifest_verify")
PERMISSION_KEY="reports_read"
ROWS_SHOWN=200
def register_permissions():
    tools=_ai.PERMISSION_TOOL_MAP.get(PERMISSION_KEY)
    if tools is None:return
    for name in TOOLS:
        if name not in tools:tools.append(name)
def all_tool_names():return list(TOOLS)
register_permissions()
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _manifest():
    from Cores.Services import evidence_manifest
    return evidence_manifest
def _project_uid(project_id):
    if project_id in (None,"",0,"0"):return None
    from Cores.Bridge import mcp_project_tools as _project_tools
    return _project_tools.active_project(project_id)["uid"]
def _rows(entries):return [{"name":entry.get("name",""),"kind":entry.get("kind",""),"size":entry.get("size",0),"sha256":entry.get("sha256",""),"sealed_at":entry.get("sealed_at",""),"integrity":entry.get("integrity","")} for entry in entries[:ROWS_SHOWN]]
def preview_view(project_id="",report_id=""):
    project_uid=_project_uid(project_id)
    report=None if report_id in (None,"",0,"0") else report_id
    if project_uid is None and report is None:raise ValueError("Give a project_id or a report_id.")
    manifest=_manifest().preview(None if report is not None else project_uid,report)
    return {"signed":False,"scope":manifest["scope"],"counts":manifest["counts"],"evidence":_rows(manifest["evidence"]),"evidence_total":len(manifest["evidence"]),"key_fingerprint":manifest["signing"]["key_fingerprint"],"note":"This is an unsigned preview. Only the operator can sign and export a manifest, from Reporting > Export or from the project page. Items marked secret are counted as withheld and never listed."}
def list_view(limit=20):
    try:limit=max(1,min(50,int(limit)))
    except (TypeError,ValueError):limit=20
    return [{"manifest_id":row["uid"],"created_at":row["created_at"],"scope":row["scope_kind"],"title":row["title"],"key_fingerprint":row["fingerprint"],"counts":row["counts"],"exported":row["exported"]} for row in _manifest().history(limit)]
def verify_view(manifest_id):
    result=_manifest().verify_stored(_text(manifest_id))
    return {"manifest_id":result["uid"],"created_at":result["created_at"],"intact":result["intact"],"signature_valid":result["signature"]["valid"],"key_known":result["signature"]["known_key"],"key_fingerprint":result["signature"]["fingerprint"],"reason":result["signature"]["reason"],"evidence_counts":result["evidence_counts"],"evidence_problems":[item for item in result["evidence"] if item["state"]!="ok"][:ROWS_SHOWN],"files_checked":result["files_checked"],"file_counts":result["file_counts"],"file_problems":[item for item in result["files"] if item["state"]!="ok"][:ROWS_SHOWN],"note":result["note"]}
def register(server,check):
    @server.tool(description="Preview the evidence manifest of a project (project_id from projects_list) or a report (report_id from reports_list): every evidence item with its name, kind, size, SHA-256 seal and whether it still matches the seal, plus counts of withheld and missing items. Unsigned and read only: nothing is signed, stored or exported, and no signing key is made. Only the operator can sign and export a manifest.")
    def evidence_manifest_preview(project_id: int|str="",report_id: int|str="") -> dict:
        check("evidence_manifest_preview",{"project_id":project_id,"report_id":report_id})
        return preview_view(project_id,report_id)
    @server.tool(description="List the signed evidence manifests this install has made, newest first: manifest_id, when, for which project or report, the key fingerprint and the counts. Read only.")
    def evidence_manifest_list(limit: int=20) -> list:
        check("evidence_manifest_list",{"limit":limit})
        return list_view(limit)
    @server.tool(description="Verify a stored signed evidence manifest (manifest_id from evidence_manifest_list): checks the Ed25519 signature against the public keys of this install, re-hashes every listed evidence item, and re-hashes the exported files when the export folder is still there. Returns intact, the counts and the items that changed or are missing. Read only; the signing key is never used or returned.")
    def evidence_manifest_verify(manifest_id: str) -> dict:
        check("evidence_manifest_verify",{"manifest_id":manifest_id})
        return verify_view(manifest_id)
