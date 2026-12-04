import json,os,threading,time,uuid
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
FORMAT="loya-project"
VERSION=1
FILE_EXTENSION="loyaproject"
FILE_MAX=64*1024*1024
TOKEN_TTL_SECONDS=1800
TOKENS_MAX=8
BUNDLE_KINDS=("reports","profiles","notes")
STATUS_FOUND="found"
STATUS_FOUND_BY_NAME="found_by_name"
STATUS_BUNDLE="bundle"
STATUS_MISSING="missing"
_tokens={}
_tokens_lock=threading.Lock()
def _text(value):return _model.text(value)
def _lower(value):return _text(value).lower()
def _now():return datetime.now(timezone.utc).isoformat()
def encryption_on():return bool(_common_db.encryption_configured())
def export_allowed(pin):
    if not encryption_on():return True,""
    from Cores.Services import security_service as _security
    return _security.plain_export_allowed(pin,"project export",log_success=False)
def audit_export(count):
    if not encryption_on():return
    from Cores.Services import security_service as _security
    _security.log_audit_event("plain_export",f"project export: {count} link(s), unencrypted export confirmed with the password",True)
def bundle_kinds(options):
    options=options if isinstance(options,dict) else {}
    chosen=options.get("bundle")
    kinds=set()
    if isinstance(chosen,(list,tuple,set)):kinds={_lower(item) for item in chosen}
    elif isinstance(chosen,dict):kinds={_lower(key) for key,value in chosen.items() if value}
    elif chosen is True:kinds=set(BUNDLE_KINDS)
    for kind in BUNDLE_KINDS:
        if options.get(kind) is True or options.get("include_"+kind) is True:kinds.add(kind)
    return {kind for kind in kinds if kind in BUNDLE_KINDS}
def _match(link):
    extra=link.get("extra") or {}
    if link["kind"]=="target":return {"name":link["label"]}
    if link["kind"]=="report":return {"uid":link["ref"],"title":link["label"]}
    if link["kind"]=="note":return {"name":link["label"],"group":_text(extra.get("group"))}
    if link["kind"]=="evidence":return {"uid":link["ref"],"title":link["label"]}
    return {"name":link["label"]}
def _project_fields(project):
    keys=("uid","name","client","code","status","color","start_date","end_date","default_target_id","default_report_uid","scope_note","description","contacts","created_at","updated_at")
    return {key:project.get(key) for key in keys}
def _events(project_id):
    with _store.connection() as con:
        rows=con.execute("SELECT ts,kind,title,detail,ref_kind,ref,source FROM ProjectEvents WHERE project_id=? ORDER BY ts,id",(int(project_id),)).fetchall()
    return [dict(zip(("ts","kind","title","detail","ref_kind","ref","source"),row)) for row in rows]
def _bundle_reports(links):
    from Cores.Services import report_export as _report_export
    from Cores.Services import reports_service as _reports
    reports=[]
    for link in links:
        if link["kind"]!="report" or link["state"]=="missing":continue
        try:reports.append(_reports.get_report(link["ref"]))
        except ValueError:continue
    return _report_export.build_bundle(reports) if reports else None
def _bundle_profiles(project,links):
    wanted=[link["ref"] for link in links if link["kind"]=="target" and link["state"]!="missing"]
    if not wanted:return None
    from Cores.Services import targets_service as _targets
    from Cores.Services.profiles import transfer as _profile_transfer
    store=_targets.Store(project["workspace_id"])
    rows=[row for row in store.targets if _text(row.get("id")) in wanted]
    return _profile_transfer.build_document(rows,None,include_secret_values=False) if rows else None
def _bundle_notes(links):
    ids=[int(link["ref"]) for link in links if link["kind"]=="note" and link["state"]!="missing" and link["ref"].isdigit()]
    if not ids:return None
    with _store.connection() as con:
        rows=con.execute(f"SELECT id,note_name,group_name,tags,content FROM Notes WHERE id IN ({','.join('?'*len(ids))})",ids).fetchall()
    return [{"id":int(row[0]),"name":_text(row[1]),"group":_text(row[2]),"tags":_text(row[3]),"content":row[4] or ""} for row in rows]
def _extras_document(project,tasks):
    out={}
    with _store.connection() as con:
        rows=con.execute("SELECT started_at,ended_at,seconds,source,operator,note FROM ProjectTime WHERE project_id=? AND ended_at<>'' ORDER BY started_at,id",(int(project["id"]),)).fetchall()
    out["time"]=[dict(zip(("started_at","ended_at","seconds","source","operator","note"),row)) for row in rows]
    from Cores.Services.projects import elements as _elements
    out["elements"]=_elements.export_values(project["id"],include_secrets=False)
    template_uids={_text(task.get("template_uid")) for task in tasks if _text(task.get("template_uid")).startswith("tt_")}
    if template_uids:
        from Cores.Services.projects import templates as _templates
        out["task_templates"]=_templates.export_user_templates(template_uids)
    external=_store.external_export(project["uid"])
    if external.get("scope"):out["scope"]=external["scope"]
    if external.get("tags"):out["tags"]=external["tags"]
    return out
def export_document(project_id,options=None):
    project=_store.get(project_id)
    links=_store.links(project["id"])
    tasks=[{key:task.get(key) for key in ("title","done","due","position","created_at","done_at","phase","template_uid","template_task")} for task in _store.tasks(project["id"])]
    document={"format":FORMAT,"version":VERSION,"app":"LOYA NG","exported_at":_now(),"project":_project_fields(project),"links":[{"kind":link["kind"],"ref":link["ref"],"label":link["label"],"match":_match(link)} for link in links],"tasks":tasks,"events":_events(project["id"]),"bundle":{}}
    document.update(_extras_document(project,tasks))
    kinds=bundle_kinds(options)
    if "reports" in kinds:
        reports=_bundle_reports(links)
        if reports:document["bundle"]["reports"]=reports
    if "profiles" in kinds:
        profiles=_bundle_profiles(project,links)
        if profiles:document["bundle"]["profiles"]=profiles
    if "notes" in kinds:
        notes=_bundle_notes(links)
        if notes:document["bundle"]["notes"]=notes
    return document
def export_file(path,project_id,options=None):
    options=options if isinstance(options,dict) else {}
    ok,message=export_allowed(options.get("pin"))
    if not ok:raise ValueError(message)
    document=export_document(project_id,options)
    from Cores import crypto_store as _crypto_store
    with _crypto_store.atomic_write(path) as handle:handle.write(json.dumps(document,ensure_ascii=False,indent=2).encode("utf-8"))
    audit_export(len(document["links"]))
    return {"path":path,"count":len(document["links"])}
def default_filename(project_id):
    name=_store.get(project_id)["name"]
    stem="".join(char if char.isalnum() or char in "-_ " else "_" for char in name).strip().replace(" ","_")[:60] or "project"
    return stem+"."+FILE_EXTENSION
def parse_document(document):
    if isinstance(document,(bytes,bytearray)):document=document.decode("utf-8-sig","replace")
    if isinstance(document,str):
        try:document=json.loads(document)
        except ValueError:raise ValueError("The file is not valid JSON.") from None
    if not isinstance(document,dict) or _lower(document.get("format"))!=FORMAT:raise ValueError("This is not a LOYA project file.")
    try:version=int(document.get("version") or VERSION)
    except (TypeError,ValueError):version=VERSION
    if version>VERSION:raise ValueError("This project file was made by a newer version of LOYA NG.")
    project=document.get("project")
    if not isinstance(project,dict) or not _text(project.get("name")):raise ValueError("The project file has no project name.")
    links=[]
    for item in document.get("links") or []:
        try:link=_model.normalize_link(item)
        except ValueError:continue
        match=item.get("match") if isinstance(item.get("match"),dict) else {}
        links.append({"kind":link["kind"],"ref":link["ref"],"label":link["label"],"match":{key:_text(value) for key,value in match.items()}})
    if len(links)>_model.LINKS_MAX:raise ValueError(f"A project can hold up to {_model.LINKS_MAX} links.")
    bundle=document.get("bundle") if isinstance(document.get("bundle"),dict) else {}
    return {"project":project,"links":links,"tasks":[task for task in document.get("tasks") or [] if isinstance(task,dict)][:_model.TASKS_MAX],"events":[event for event in document.get("events") or [] if isinstance(event,dict)],"bundle":bundle,"time":[entry for entry in document.get("time") or [] if isinstance(entry,dict)][:5000],"elements":[item for item in document.get("elements") or [] if isinstance(item,dict) and not item.get("secret")][:500],"task_templates":[item for item in document.get("task_templates") or [] if isinstance(item,dict)][:50],"scope":document.get("scope") if isinstance(document.get("scope"),(dict,list)) else None,"tags":document.get("tags") if isinstance(document.get("tags"),(dict,list)) else None}
def read_file(path):
    if os.path.getsize(path)>FILE_MAX:raise ValueError(f"The file is larger than {FILE_MAX//(1024*1024)} MB.")
    with open(path,"rb") as handle:data=handle.read()
    parse_document(data)
    return data.decode("utf-8-sig","replace")
def _remember(item):
    stamp=time.time()
    with _tokens_lock:
        for old in [key for key,value in _tokens.items() if stamp-value["at"]>TOKEN_TTL_SECONDS]:_tokens.pop(old,None)
        while len(_tokens)>=TOKENS_MAX:_tokens.pop(min(_tokens,key=lambda key:_tokens[key]["at"]),None)
        token=uuid.uuid4().hex
        item["at"]=stamp
        _tokens[token]=item
    return token
def _recall(token):
    with _tokens_lock:
        item=_tokens.get(_text(token))
        if item is None or time.time()-item["at"]>TOKEN_TTL_SECONDS:raise ValueError("This import preview has expired. Choose the file again.")
        return item
def forget(token):
    with _tokens_lock:return _tokens.pop(_text(token),None) is not None
def _bundle_profile_rows(bundle):
    profiles=bundle.get("profiles") if isinstance(bundle.get("profiles"),dict) else {}
    return [row for row in profiles.get("profiles") or [] if isinstance(row,dict) and _text(row.get("name"))]
def _bundle_report_rows(bundle):
    reports=bundle.get("reports") if isinstance(bundle.get("reports"),dict) else {}
    return [row for row in reports.get("reports") or [] if isinstance(row,dict)]
def _bundle_note_rows(bundle):return [row for row in bundle.get("notes") or [] if isinstance(row,dict) and _text(row.get("name"))]
class _Local:
    def __init__(self,cur,workspace_id):
        self.cur=cur
        self.resolver=_store.Resolver(cur,workspace_id)
        self.target_names={_lower(row.get("name")):target_id for target_id,row in self.resolver.targets().items()}
        self.report_titles={}
        for uid,title in cur.execute("SELECT uid,title FROM Reports ORDER BY id").fetchall():self.report_titles.setdefault(_lower(title),uid)
        self.notes={}
        for note_id,name,group in cur.execute("SELECT id,note_name,group_name FROM Notes").fetchall():self.notes[_lower(name)]=(str(note_id),_lower(group))
        self.chains={}
        for chain_id,name in cur.execute("SELECT id,name FROM Playbooks ORDER BY id").fetchall():self.chains.setdefault(_lower(name),str(chain_id))
        self.sessions={}
        for session_id,item in self.resolver.sessions().items():self.sessions.setdefault(_lower(item.get("name")),session_id)
def _resolve(local,link,bundle):
    kind=link["kind"];ref=link["ref"];match=link["match"]
    name=_lower(match.get("name") or match.get("title") or link["label"])
    found=local.resolver.lookup(kind,ref)
    if kind in ("note","chain","session") and found is not None and _lower(found["label"])!=name and name:found=None
    if found is not None:return STATUS_FOUND,ref
    by_name={"target":local.target_names,"report":local.report_titles,"chain":local.chains,"session":local.sessions}.get(kind)
    if kind=="note" and name in local.notes:return STATUS_FOUND_BY_NAME,local.notes[name][0]
    if by_name is not None and name and name in by_name:return STATUS_FOUND_BY_NAME,by_name[name]
    if kind=="target" and any(_text(row.get("id"))==ref or _lower(row.get("name"))==name for row in _bundle_profile_rows(bundle)):return STATUS_BUNDLE,""
    if kind=="report" and any(_text(row.get("uid"))==ref for row in _bundle_report_rows(bundle)):return STATUS_BUNDLE,""
    if kind=="note" and any(str(row.get("id"))==ref or _lower(row.get("name"))==name for row in _bundle_note_rows(bundle)):return STATUS_BUNDLE,""
    return STATUS_MISSING,""
def _plan_links(parsed,workspace_id):
    with _store.connection() as con:
        local=_Local(con.cursor(),workspace_id)
        out=[]
        for index,link in enumerate(parsed["links"]):
            status,local_ref=_resolve(local,link,parsed["bundle"])
            out.append({"index":index,"kind":link["kind"],"ref":link["ref"],"label":link["label"] or link["match"].get("name") or link["match"].get("title") or link["ref"],"status":status,"local_ref":local_ref})
    return out
def _final_name(workspace_id,name):
    with _store.connection() as con:return _store._free_name(con.cursor(),workspace_id,_text(name)[:_model.NAME_MAX],"imported")
def import_preview(document,label=""):
    parsed=parse_document(document)
    workspace_id=_store.active_workspace_id()
    links=_plan_links(parsed,workspace_id)
    project=parsed["project"]
    final_name=_final_name(workspace_id," ".join(_text(project.get("name")).split()))
    counts={status:sum(1 for link in links if link["status"]==status) for status in (STATUS_FOUND,STATUS_FOUND_BY_NAME,STATUS_BUNDLE,STATUS_MISSING)}
    token=_remember({"parsed":parsed,"label":_text(label)[:200],"workspace_id":workspace_id})
    return {"token":token,"format":FORMAT,"label":_text(label)[:200],"workspace_id":workspace_id,"workspace_name":_store.workspace_names().get(workspace_id,""),"project":{"name":_text(project.get("name")),"final_name":final_name,"clash":final_name!=" ".join(_text(project.get("name")).split()),"client":_text(project.get("client")),"code":_text(project.get("code")),"status":_text(project.get("status")),"color":_text(project.get("color")),"start_date":_text(project.get("start_date")),"end_date":_text(project.get("end_date"))},"links":links,"counts":counts,"tasks":len(parsed["tasks"]),"events":len(parsed["events"]),"bundle":{"reports":len(_bundle_report_rows(parsed["bundle"])),"profiles":len(_bundle_profile_rows(parsed["bundle"])),"notes":len(_bundle_note_rows(parsed["bundle"]))}}
def _import_reports(parsed,needed):
    rows=[row for row in _bundle_report_rows(parsed["bundle"]) if _text(row.get("uid")) in needed]
    if not rows:return {}
    from Cores.Services import report_import as _report_import
    from Cores.Services import reports_service as _reports
    bundle=dict(parsed["bundle"]["reports"],reports=rows)
    result=_report_import.import_reports(bundle)
    mapping={}
    for row,report_id in zip(rows,result.get("report_ids") or []):mapping[_text(row.get("uid"))]=_reports.get_report(report_id)["uid"]
    return mapping
def _import_profiles(parsed,needed_links,workspace_id):
    rows=_bundle_profile_rows(parsed["bundle"])
    wanted=[row for row in rows if any(_text(row.get("id"))==link["ref"] or _lower(row.get("name"))==_lower(link["match"].get("name") or link["label"]) for link in needed_links)]
    if not wanted:return {},0
    from Cores.Services import targets_service as _targets
    from Cores.Services.profiles import transfer as _profile_transfer
    document=dict(parsed["bundle"]["profiles"],profiles=wanted)
    store=_targets.Store(workspace_id)
    preview=_profile_transfer.preview_parsed(_profile_transfer.parse_text(json.dumps(document,ensure_ascii=False)),store,"Project import")
    decisions={str(item["index"]):"Skip" for item in preview["dups"]}
    result=_profile_transfer.apply(preview["plan_id"],decisions,store)
    fresh=_targets.Store(workspace_id)
    by_id={_text(row.get("id")):row for row in fresh.targets}
    by_name={_lower(row.get("name")):row for row in fresh.targets}
    mapping={}
    for link in needed_links:
        source=next((row for row in wanted if _text(row.get("id"))==link["ref"]),None) or next((row for row in wanted if _lower(row.get("name"))==_lower(link["match"].get("name") or link["label"])),None)
        if source is None:continue
        found=by_id.get(_text(source.get("id")))
        if found is None or _lower(found.get("name"))!=_lower(source.get("name")):found=by_name.get(_lower(source.get("name")))
        if found is not None:mapping[link["ref"]]=_text(found.get("id"))
    return mapping,int(result.get("added") or 0)+int(result.get("copied") or 0)
def _import_notes(parsed,needed_links):
    rows=_bundle_note_rows(parsed["bundle"])
    if not rows:return {}
    from Cores.Services import notes_service as _notes
    database_path=_notes._db_path()
    mapping={}
    for link in needed_links:
        source=next((row for row in rows if str(row.get("id"))==link["ref"]),None) or next((row for row in rows if _lower(row.get("name"))==_lower(link["match"].get("name") or link["label"])),None)
        if source is None:continue
        with _store.connection() as con:taken={_lower(row[0]) for row in con.execute("SELECT note_name FROM Notes").fetchall()}
        name=_text(source.get("name"))[:180]
        number=1
        while _lower(name) in taken:
            name=f"{_text(source.get('name'))[:160]} (imported)" if number==1 else f"{_text(source.get('name'))[:160]} (imported {number})"
            number+=1
        content=_notes.prepare_note_html(_notes.sanitize_note_html(source.get("content") or ""),name,database_path)
        if _notes.note_html_is_empty(content):content="<p>"+name.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")+"</p>"
        saved=_notes.save_note(database_path,None,name,_text(source.get("group")),content,None,_text(source.get("tags")))
        if saved:mapping[link["ref"]]=str(saved[0])
    return mapping
def _insert_extras(project_id,parsed):
    stamp=_now()
    with _store.connection() as con:
        cur=con.cursor()
        position=0
        for task in parsed["tasks"]:
            try:title=_model.normalize_task_title(task.get("title"));due=_model.normalize_due(task.get("due"))
            except ValueError:continue
            position+=1
            cur.execute("INSERT INTO ProjectTasks(project_id,title,done,due,position,created_at,done_at,phase,template_uid,template_task) VALUES(?,?,?,?,?,?,?,?,?,?)",(int(project_id),title,1 if task.get("done") else 0,due,position,_text(task.get("created_at")) or stamp,_text(task.get("done_at")),_model.normalize_phase(task.get("phase")),_text(task.get("template_uid"))[:80],_text(task.get("template_task"))[:80]))
        for entry in parsed.get("time") or []:
            try:seconds=max(0,min(86400,int(entry.get("seconds") or 0)))
            except (TypeError,ValueError):continue
            if not _text(entry.get("started_at")) or not seconds:continue
            cur.execute("INSERT INTO ProjectTime(project_id,started_at,ended_at,seconds,source,operator,note,created_at) VALUES(?,?,?,?,'import',?,?,?)",(int(project_id),_text(entry.get("started_at"))[:40],_text(entry.get("ended_at"))[:40] or _text(entry.get("started_at"))[:40],seconds,_text(entry.get("operator"))[:120],_model.multiline(entry.get("note"))[:1000],stamp))
        for event in parsed["events"]:
            try:clean=_model.normalize_event(event.get("kind"),event.get("title"),event.get("detail"),event.get("ref_kind"),event.get("ref"),event.get("source") or "user")
            except ValueError:continue
            cur.execute("INSERT INTO ProjectEvents(project_id,ts,kind,title,detail,ref_kind,ref,source) VALUES(?,?,?,?,?,?,?,?)",(int(project_id),_text(event.get("ts")) or stamp,clean["kind"],clean["title"],clean["detail"],clean["ref_kind"],clean["ref"],clean["source"]))
def _import_extras(project,parsed,source_uid):
    from Cores.Services.projects import elements as _elements
    from Cores.Services.projects import templates as _templates
    _elements.import_values(project["id"],parsed.get("elements"))
    if parsed.get("task_templates"):_templates.import_user_templates(parsed["task_templates"])
    uid=_store.get(project["id"])["uid"]
    if parsed.get("scope"):
        try:
            from Cores.Services.scope import store as _scope_store
            _scope_store.import_owner(uid,parsed["scope"])
        except Exception:pass
    if parsed.get("tags"):
        try:
            from Cores.Services import tags_service as _tags
            _tags.import_links("project",{source_uid or uid:uid},parsed["tags"])
        except Exception:pass
def import_apply(token,decisions=None):
    decisions=decisions if isinstance(decisions,dict) else {}
    plan=_recall(token)
    parsed=plan["parsed"]
    workspace_id=_store.active_workspace_id()
    drop={str(item) for item in decisions.get("drop") or []} if isinstance(decisions.get("drop"),list) else set()
    links=_plan_links(parsed,workspace_id)
    source=parsed["project"]
    dropped=[];created={"reports":0,"profiles":0,"notes":0}
    keep=[link for link in links if str(link["index"]) not in drop]
    dropped+=[{"kind":link["kind"],"label":link["label"],"reason":"Left out"} for link in links if str(link["index"]) in drop]
    by_index={index:link for index,link in enumerate(parsed["links"])}
    bundle_links={kind:[by_index[link["index"]] for link in keep if link["status"]==STATUS_BUNDLE and link["kind"]==kind] for kind in ("target","report","note")}
    report_map=_import_reports(parsed,{link["ref"] for link in bundle_links["report"]}) if bundle_links["report"] else {}
    created["reports"]=len(report_map)
    target_map,created["profiles"]=_import_profiles(parsed,bundle_links["target"],workspace_id) if bundle_links["target"] else ({},0)
    note_map=_import_notes(parsed,bundle_links["note"]) if bundle_links["note"] else {}
    created["notes"]=len(note_map)
    maps={"report":report_map,"target":target_map,"note":note_map}
    name=_text(decisions.get("name")) or " ".join(_text(source.get("name")).split())
    payload={key:source.get(key) for key in ("client","code","status","color","start_date","end_date","scope_note","description","contacts")}
    payload["name"]=_final_name(workspace_id,name)
    for error in _model.normalize_project(payload)[1]:
        if error["field"]=="name":raise ValueError(error["message"])
        payload[error["field"]]=[] if error["field"]=="contacts" else ""
    if payload.get("status") not in _model.STATUSES:payload["status"]="active"
    if payload.get("color") not in _model.COLORS:payload["color"]="blue"
    project=_store.create(payload)
    uid=_text(source.get("uid"))
    if _model.is_uid(uid) and _store.by_uid(uid) is None:
        with _store.connection() as con:con.execute("UPDATE Projects SET uid=? WHERE id=?",(uid,project["id"]))
    local_refs={}
    for link in keep:
        original=by_index[link["index"]]
        ref=link["local_ref"] if link["status"] in (STATUS_FOUND,STATUS_FOUND_BY_NAME) else maps.get(link["kind"],{}).get(original["ref"],"")
        if link["status"]==STATUS_FOUND:ref=original["ref"]
        if not ref:
            dropped.append({"kind":link["kind"],"label":link["label"],"reason":"Not found" if link["status"]==STATUS_MISSING else "Not imported"})
            continue
        if link["kind"]=="report" and any(other["id"]!=project["id"] for other in _store.projects_of("report",ref)):
            dropped.append({"kind":"report","label":link["label"],"reason":"In another project"})
            continue
        try:_store.link(project["id"],[{"kind":link["kind"],"ref":ref}],"import")
        except ValueError as error:
            dropped.append({"kind":link["kind"],"label":link["label"],"reason":str(error)})
            continue
        local_refs[(link["kind"],original["ref"])]=ref
    default_target=local_refs.get(("target",_text(source.get("default_target_id"))))
    if default_target:_store.set_default_target(project["id"],default_target)
    default_report=local_refs.get(("report",_text(source.get("default_report_uid"))))
    if default_report:_store.set_default_report(project["id"],default_report)
    _insert_extras(project["id"],parsed)
    _import_extras(project,parsed,_text(source.get("uid")))
    _store.add_event(project["id"],"entry",f"Imported from {plan['label']}" if plan["label"] else "Imported from a project file","","","","import")
    forget(token)
    return {"project_id":project["id"],"project":_store.get(project["id"]),"created":created,"linked":len(local_refs),"dropped":dropped}
