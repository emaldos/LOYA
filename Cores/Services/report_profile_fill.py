import html,re
from datetime import datetime,timezone
from Cores import secret_keys as _secret_keys
from Cores import settings_lock as _settings_lock
from Cores import target_profiles as _profiles
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import values as _values
ALLOWED_SECTIONS=("overview","company","scope")
FILL_KEYS=(("client","Client"),("client_contact","Client contact"),("engagement","Engagement name"),("project_code","Project code"),("authorization_reference","Authorization reference"),("start_date","Testing started"),("end_date","Testing ended"),("approved_scope","Approved scope"),("scope_in","In scope"),("scope_out","Out of scope"),("emergency_contact","Emergency contact"))
LIST_KEYS=("scope_in","scope_out")
DATE_KEYS=("start_date","end_date")
PROJECT_SNAPSHOT_KEYS=("uid","name","client","code","start_date","end_date")
PROFILE_SOURCE_PREFIX="Profile"
FIELD_VALUE_MAX=20000
FINDING_SOURCE_KIND="import"
FINDING_SOURCE_PREFIX="profile:"
_DATE_RX=re.compile(r"^\d{4}-\d{2}-\d{2}$")
_REPORT_LINK_RX=re.compile(r"^report:([^/\s]+)(?:/finding:\S+)?$")
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _norm(value):return ("" if value is None else str(value)).replace("\x00","").strip()
def _reports():
    from Cores.Services import reports_service
    return reports_service
def _project_store():
    from Cores.Services.projects import store
    return store
def allowed_path(path):
    text=_norm(path)
    return text.split(".",1)[0] in ALLOWED_SECTIONS and not _secret_keys.IDENTITY_KEY_RX.search(text)
def _entries(stored):
    if isinstance(stored,list):return [entry for entry in stored if isinstance(entry,dict) and not entry.get("masked")]
    if isinstance(stored,dict) and not stored.get("masked"):return [stored]
    return []
def _scalar_text(value):
    if isinstance(value,bool):return ""
    if isinstance(value,(int,float)):return str(value)
    if isinstance(value,str):return value.strip()
    return ""
def _stamp(entry):return _norm(entry.get("last_seen_at") or entry.get("added_at"))
def _workspace_ids():
    try:return {_norm(item.get("id")) for item in _profiles.list_profiles() if isinstance(item,dict)}
    except Exception:return set()
def _workspace_rows(workspace_id):
    if _norm(workspace_id) not in _workspace_ids():return []
    try:rows=_settings_lock.read_json(_profiles.profile_targets_json_path(_norm(workspace_id)),[])
    except Exception:rows=[]
    return [row for row in rows if isinstance(row,dict)] if isinstance(rows,list) else []
def target_row(workspace_id,target_id):
    wanted=_norm(target_id)
    if not wanted:return None
    return next((row for row in _workspace_rows(workspace_id) if _norm(row.get("id"))==wanted),None)
def _profile_of(row):
    profile=row.get("profile") if isinstance(row,dict) else None
    if not isinstance(profile,dict):return {"fields":{},"records":{}}
    return {"fields":profile.get("fields") if isinstance(profile.get("fields"),dict) else {},"records":profile.get("records") if isinstance(profile.get("records"),dict) else {}}
def _record_title(section,record):
    fields=record.get("fields") if isinstance(record.get("fields"),dict) else {}
    entries=_entries(fields.get(section.get("title_field")))
    return _scalar_text(entries[0].get("value")) if entries else ""
def _record_names(profile,section_id):
    section=_catalog.section(section_id)
    if not section:return {}
    out={}
    for record in profile["records"].get(section_id) or []:
        if isinstance(record,dict) and _norm(record.get("id")):out[_norm(record.get("id"))]=_record_title(section,record)
    return out
def _field_values(profile,spec,names_cache):
    entries=_entries(profile["fields"].get(spec["path"]))
    if not entries:return []
    if not _values.is_list_type(spec["type"]):entries=[max(entries,key=_stamp)]
    if spec["type"] in ("record_ref","record_ref_list"):
        ref=spec.get("ref","")
        if ref not in names_cache:names_cache[ref]=_record_names(profile,ref)
        found=[names_cache[ref].get(_scalar_text(entry.get("value")),"") for entry in entries]
    else:found=[_scalar_text(entry.get("value")) for entry in entries]
    out=[]
    for value in found:
        if value and value not in out:out.append(value[:FIELD_VALUE_MAX])
    return out
def _field_text(spec,values):
    if not values:return ""
    if not _values.is_list_type(spec["type"]):return values[0]
    return ("\n" if spec["section"]=="scope" else ", ").join(values)
def _profile_values(row):
    profile=_profile_of(row)
    names_cache={}
    out={}
    for spec in _catalog.fields():
        if spec.get("repeatable") or not allowed_path(spec["path"]):continue
        values=_field_values(profile,spec,names_cache)
        if values:out[spec["path"]]=(spec,values)
    return out
def profile_text_fields(workspace_id,target_id):
    row=target_row(workspace_id,target_id)
    if row is None:return {}
    return {path:_field_text(spec,values) for path,(spec,values) in _profile_values(row).items()}
def project_snapshot(project):
    if not isinstance(project,dict) or not _norm(project.get("uid")):return {}
    return {key:_norm(project.get(key)) for key in PROJECT_SNAPSHOT_KEYS}
def primary_contact_text(project):
    contacts=[item for item in (project.get("contacts") if isinstance(project,dict) and isinstance(project.get("contacts"),list) else []) if isinstance(item,dict)]
    contact=next((item for item in contacts if item.get("primary")),None)
    if contact is None:return ""
    return ", ".join(part for part in (_norm(contact.get("name")),_norm(contact.get("email"))) if part)
def _dedupe(lines):
    out=[];seen=set()
    for line in lines:
        text=_norm(line)
        if text and text.lower() not in seen:
            seen.add(text.lower());out.append(text)
    return out
def _lines(text):return [line for line in (part.strip() for part in _norm(text).splitlines()) if line]
def _field_label(path):
    spec=_catalog.field(path)
    return PROFILE_SOURCE_PREFIX+": "+(spec.get("label") if spec else path)
def proposals(fields,project,linked_targets):
    project=project if isinstance(project,dict) else {}
    fields=fields if isinstance(fields,dict) else {}
    def first(*sources):
        for label,value in sources:
            if _norm(value):return _norm(value),label
        return "",""
    def profile(path):return (_field_label(path),fields.get(path,""))
    def project_value(key):return ("Project",project.get(key,""))
    out={}
    out["client"]=first(project_value("client"),profile("overview.client"),profile("company.legal_name"),profile("company.company_name"))
    out["client_contact"]=first(("Project",primary_contact_text(project)),profile("company.security_contact"))
    out["engagement"]=first(project_value("name"),profile("scope.assessment_name"))
    out["project_code"]=first(project_value("code"))
    out["authorization_reference"]=first(profile("scope.authorization_reference"))
    out["start_date"]=first(project_value("start_date"),profile("scope.start_date"))
    out["end_date"]=first(project_value("end_date"),profile("scope.end_date"))
    out["approved_scope"]=first(profile("scope.approved_scope"))
    out["emergency_contact"]=first(profile("scope.emergency_contact"))
    target_lines=[_reports()._target_scope_line(target) for target in linked_targets or [] if isinstance(target,dict) and _norm(target.get("name"))]
    profile_lines=[]
    for path in ("scope.included_ranges","scope.included_domains","scope.included_urls","scope.included_hosts","scope.included_applications"):profile_lines+=_lines(fields.get(path,""))
    scope_in=_dedupe(target_lines+profile_lines)
    out["scope_in"]=(scope_in,"Linked targets" if target_lines else (PROFILE_SOURCE_PREFIX+": Scope" if scope_in else ""))
    scope_out=_dedupe(_lines(fields.get("scope.excluded_assets",""))+_lines(fields.get("scope.exclusions","")))
    out["scope_out"]=(scope_out,_field_label("scope.excluded_assets") if scope_out else "")
    for key in DATE_KEYS:
        if out[key][0] and not _DATE_RX.match(out[key][0]):out[key]=("","")
    return out
def _is_empty(value):
    if isinstance(value,list):return not [item for item in value if _norm(item)]
    return not _norm(value)
def _same(current,proposed):
    if isinstance(proposed,list):return [_norm(item) for item in (current if isinstance(current,list) else []) if _norm(item)]==proposed
    return _norm(current)==_norm(proposed)
def _report_targets(report):
    out=[]
    for link in report.get("targets") or []:
        if not isinstance(link,dict):continue
        snapshot=link.get("snapshot") if isinstance(link.get("snapshot"),dict) else {}
        out.append({"name":_norm(link.get("name")),"values":snapshot.get("values") if isinstance(snapshot.get("values"),dict) else {}})
    return out
def report_project(report):
    uid=_norm(report.get("uid")) if isinstance(report,dict) else ""
    if not uid:return None
    try:
        store=_project_store()
        found=store.projects_of("report",uid)
        if found:return store.get(found[0]["id"])
    except Exception:return None
    return None
def _project_for(report):
    project=report_project(report)
    if project:return project
    snapshot=(report.get("meta") or {}).get("project")
    return snapshot if isinstance(snapshot,dict) and _norm(snapshot.get("uid")) else None
def report_workspace(report,project=None):
    workspace=_norm(report.get("profile_id"))
    if workspace:return workspace
    if isinstance(project,dict) and _norm(project.get("workspace_id")):return _norm(project.get("workspace_id"))
    return _norm(_profiles.active_profile_id())
def _require_target(workspace_id,target_id):
    row=target_row(workspace_id,target_id)
    if row is None:raise ValueError("That profile is not in this report's workspace.")
    return row
def profile_source(workspace_id,row):
    return {"target_id":_norm(row.get("id")),"workspace_id":_norm(workspace_id),"name":_norm(row.get("name")),"filled_at":_now()}
def _rows(meta,proposed):
    out=[]
    for key,label in FILL_KEYS:
        value,source=proposed[key]
        if _is_empty(value):continue
        current=meta.get(key)
        if _same(current,value):continue
        out.append({"key":key,"label":label,"current":list(current) if isinstance(current,list) else _norm(current),"proposed":value,"source":source,"ticked":_is_empty(current)})
    return out
def fill_preview(report_id,target_id):
    report=_reports().get_report(report_id)
    project=_project_for(report)
    workspace=report_workspace(report,project)
    row=_require_target(workspace,target_id)
    fields=profile_text_fields(workspace,_norm(target_id))
    proposed=proposals(fields,project,_report_targets(report))
    snapshot=project_snapshot(project) if project else (report["meta"].get("project") or {})
    return {"rows":_rows(report["meta"],proposed),"profile_fields":fields,"project":snapshot,"profile_source":profile_source(workspace,row),"target":{"target_id":_norm(row.get("id")),"name":_norm(row.get("name"))}}
def fill_apply(report_id,target_id,keys):
    wanted={_norm(key) for key in (keys if isinstance(keys,(list,tuple)) else [])}
    preview=fill_preview(report_id,target_id)
    patch={row["key"]:row["proposed"] for row in preview["rows"] if row["key"] in wanted}
    patch["profile_fields"]=preview["profile_fields"]
    patch["profile_source"]=preview["profile_source"]
    if preview["project"]:patch["project"]=preview["project"]
    _reports().update_report(report_id,{"meta":patch})
    return _reports().get_report(report_id)
def fill_on_create(report,target_id,project):
    report=report if isinstance(report,dict) else {}
    meta=dict(report.get("meta") or {})
    workspace=report_workspace(report,project)
    row=target_row(workspace,target_id) if _norm(target_id) else None
    fields=profile_text_fields(workspace,_norm(target_id)) if row is not None else {}
    proposed=proposals(fields,project,report.get("targets") or [])
    for key,_label in FILL_KEYS:
        value,_source=proposed[key]
        if not _is_empty(value) and _is_empty(meta.get(key)):meta[key]=value
    if project:meta["project"]=project_snapshot(project)
    if row is not None:
        meta["profile_fields"]=fields
        meta["profile_source"]=profile_source(workspace,row)
    return meta
def _record_fields(record):return record.get("fields") if isinstance(record.get("fields"),dict) else {}
def _record_value(record,field_id):
    entries=_entries(_record_fields(record).get(field_id))
    return _scalar_text(max(entries,key=_stamp).get("value")) if entries else ""
def _record_refs(record,field_id,names):
    out=[]
    for entry in _entries(_record_fields(record).get(field_id)):
        name=names.get(_scalar_text(entry.get("value")),"")
        if name and name not in out:out.append(name)
    return out
def _link_points_here(link,report_id):
    text=_norm(link)
    if not text:return True
    match=_REPORT_LINK_RX.match(text)
    return bool(match) and match.group(1)==str(report_id)
def _source_ref(workspace_id,target_id,record_id):return FINDING_SOURCE_PREFIX+workspace_id+"/"+target_id+"/"+record_id
def _imported_refs(report):
    out=set()
    for finding in report.get("findings") or []:
        source=finding.get("source") if isinstance(finding.get("source"),dict) else {}
        if source.get("kind")==FINDING_SOURCE_KIND and _norm(source.get("ref")).startswith(FINDING_SOURCE_PREFIX):out.add(_norm(source.get("ref")))
    return out
def _profile_finding_rows(report):
    imported=_imported_refs(report)
    out=[]
    for link in report.get("targets") or []:
        if not isinstance(link,dict):continue
        workspace=_norm(link.get("profile_id"));target_id=_norm(link.get("target_id"))
        row=target_row(workspace,target_id)
        if row is None:continue
        profile=_profile_of(row)
        hosts=_record_names(profile,"hosts");applications=_record_names(profile,"applications")
        for record in profile["records"].get("findings") or []:
            if not isinstance(record,dict) or not _norm(record.get("id")):continue
            report_link=_record_value(record,"report_link")
            if not _link_points_here(report_link,report["id"]):continue
            title=_record_value(record,"title")
            if not title:continue
            ref=_source_ref(workspace,target_id,_norm(record.get("id")))
            out.append({"workspace_id":workspace,"target_id":target_id,"target_name":_norm(row.get("name")),"link_uid":_norm(link.get("uid")),"record_id":_norm(record.get("id")),"title":title,"severity":_reports()._sev(_record_value(record,"severity"),strict=False),"report_link":report_link,"business_impact":_record_value(record,"business_impact"),"corrective_action":_record_value(record,"corrective_action"),"affected":_record_refs(record,"affected_hosts",hosts)+_record_refs(record,"affected_applications",applications),"imported":ref in imported,"ref":ref})
    return out
def profile_findings(report_id):
    report=_reports().get_report(report_id)
    return [{key:value for key,value in row.items() if key!="ref"} for row in _profile_finding_rows(report)]
def _rich_text(text):
    lines=[line for line in _norm(text).splitlines()]
    return "".join("<p>"+html.escape(line,quote=False)+"</p>" for line in lines if line.strip())
def _draft_finding(row):
    return {"title":row["title"],"severity":row["severity"],"status":"open","impact":_rich_text(row["business_impact"]),"remediation":_rich_text(row["corrective_action"]),"affected":[{"target_id":row["target_id"],"name":name,"value":name} for name in row["affected"]],"targets":[{"uid":row["link_uid"],"keys":[]}] if row["link_uid"] else [],"tags":["profile"],"source":{"kind":FINDING_SOURCE_KIND,"ref":row["ref"]}}
def _write_back(row,report_id,finding_id):
    from Cores.Services import targets_service as _targets_service
    from Cores.Services.profiles import model as _profile_model
    link="report:"+str(report_id)+"/finding:"+str(finding_id)
    def change(work):
        record,_created,errors=_profile_model.upsert_record(work,"findings",{"report_link":link},"manual",row["record_id"])
        if errors:raise ValueError("The profile finding could not be linked.")
        return record
    ok,message,_result=_targets_service.Store(row["workspace_id"]).mutate(row["target_id"],change,"manual")
    if not ok:raise ValueError(_norm(message) or "The profile finding could not be linked.")
def import_profile_findings(report_id,items,write_back=False):
    report=_reports().get_report(report_id)
    wanted={(_norm(item.get("target_id")),_norm(item.get("record_id"))) for item in (items if isinstance(items,(list,tuple)) else []) if isinstance(item,dict)}
    created=0;linked=0;failed=[]
    for row in _profile_finding_rows(report):
        if (row["target_id"],row["record_id"]) not in wanted or row["imported"]:continue
        finding=_reports().add_finding(report["id"],_draft_finding(row))
        created+=1
        if not write_back:continue
        try:
            _write_back(row,report["id"],finding["id"])
            linked+=1
        except Exception as error:failed.append({"title":row["title"],"error":_norm(error)})
    return {"created":created,"linked":linked,"failed":failed}
