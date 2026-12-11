import copy,json
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import html_guard as _html_guard
from Cores.Services.projects import model as _project_model
from Cores.Services.projects import store as _project_store
from Cores.Services.sync import store as _store
KIND_LABELS={"project":"Project","profile":"Profile","note":"Note","report":"Report","task":"Task","event":"Timeline entry","link":"Link","time":"Time entry","element":"Project element value","loot":"Loot","scope":"Scope","tags":"Tags"}
KINDS=tuple(KIND_LABELS)
EXTERNAL_KINDS=("profile","scope","tags")
DELETABLE=("task","event","link","time","element")
LINK_KINDS=("target","report","note")
PROJECT_FIELDS=("name","client","code","status","color","start_date","end_date","scope_note","description","contacts","default_target_id","default_report_uid")
TASK_FIELDS=("title","done","due","position","created_at","done_at")
TASK_EXTRA=("phase","template_uid","template_task")
EVENT_FIELDS=("ts","kind","title","detail","ref_kind","ref","source")
TIME_FIELDS=("started_at","ended_at","seconds","source","operator","note","created_at")
LOOT_FIELDS=("kind","username","secret","hash_type","hashcat_mode","source","note","verified")
REPORT_VOLATILE=("created_at","updated_at","epss","id","report_id","targets","profile_id","versions","stats")
NOTE_NAME_MAX=180
LOCAL_EVENT_KIND="sync"
def now():return datetime.now(timezone.utc).isoformat()
def _text(value):return _project_model.text(value)
def flags(space):
    include=space.get("include") if isinstance(space.get("include"),dict) else {}
    return {"loot":bool(include.get("loot")),"secrets":bool(include.get("secrets")),"personal":bool(include.get("personal"))}
def enabled(kind,space):
    if kind=="loot":return flags(space)["loot"]
    return kind in KINDS
def _table_exists(cur,table):return bool(_common_db.table_cols(cur,table))
def _optional(module_name):
    try:
        module=__import__(module_name,fromlist=["_"])
    except Exception:return None
    return module
def scope_module():
    module=_optional("Cores.Services.scope.store")
    return module if module is not None and hasattr(module,"export_owner") and hasattr(module,"import_owner") else None
def tags_module():
    module=_optional("Cores.Services.tags_service")
    return module if module is not None and hasattr(module,"export_links") and hasattr(module,"import_links") else None
class RefMap:
    def __init__(self,cur,space_id):
        self.by_ref={};self.by_uid={}
        for (kind,uid),state in _store.records(cur,space_id).items():
            if state["local_ref"]:
                self.by_ref.setdefault(kind,{})[state["local_ref"]]=uid
                self.by_uid.setdefault(kind,{})[uid]=state["local_ref"]
        self.fresh={}
    def uid(self,kind,local_ref,default=None):
        local_ref=str(local_ref)
        found=self.by_ref.get(kind,{}).get(local_ref)
        if found:return found
        found=self.fresh.get((kind,local_ref))
        if found:return found
        made=default if default else _store.new_record_uid()
        self.fresh[(kind,local_ref)]=made
        return made
    def local(self,kind,uid):return self.by_uid.get(kind,{}).get(str(uid))
def _strip(value,keys):
    if isinstance(value,dict):return {key:_strip(item,keys) for key,item in value.items() if key not in keys}
    if isinstance(value,list):return [_strip(item,keys) for item in value]
    return value
def _profile_store(workspace_id):
    from Cores.Services import targets_service as _targets_service
    return _targets_service.Store(workspace_id)
def _profile_config():
    from Cores.Services.profiles import element_config as _element_config
    return _element_config.load()
def without_personal(profile):
    from Cores.Services import osint_privacy as _privacy
    return _privacy.strip_profile(profile)[0]
def profile_data(row,config,secrets,personal=False):
    from Cores.Services.profiles import transfer as _profile_transfer
    exported=_profile_transfer.export_profile(row,config,include_secret_values=secrets)
    return {"name":exported["name"],"kind":exported["kind"],"engagement_status":exported["engagement_status"],"profile":exported["profile"] if personal else without_personal(exported["profile"])}
def report_data(report_uid):
    from Cores.Services import reports_service as _reports
    try:rep=_reports.get_report(report_uid)
    except ValueError:return None
    return _strip(_reports._report_snapshot(rep),REPORT_VOLATILE)
def _personal():
    from Cores.Services import personal_share as _personal_share
    return _personal_share
def mask_note(data,masker):
    data=dict(data)
    for key in ("name","group","tags"):
        if isinstance(data.get(key),str):data[key]=masker.plain(data[key])
    if isinstance(data.get("content"),str):data["content"]=masker.html(data["content"])
    return data
def mask_report(data,masker):
    data=dict(data)
    if isinstance(data.get("title"),str):data["title"]=masker.plain(data["title"])
    for key in ("sections","findings"):
        if isinstance(data.get(key),list):data[key]=masker.tree(data[key])
    return data
def mask_scope(data,masker):
    data=dict(data)
    if isinstance(data.get("value"),dict):data["value"]=_personal().scope_without_identities(data["value"],masker)[0]
    return data
def incoming_masker(records):
    terms=_personal().workspace_terms()
    for op in records or []:
        data=op.get("data") if isinstance(op,dict) else None
        if op.get("kind")=="profile" and isinstance(data,dict):terms.add_profile(data.get("profile"))
    return _personal().Masker(terms)
def drops_loot(data,personal,loot_ids=()):return not personal and _personal().is_osint_loot(data,loot_ids)
def _record(kind,uid,local_ref,data):return {"kind":kind,"uid":str(uid),"local_ref":str(local_ref),"data":data}
def collect(space):
    project=_project_store.by_uid(space["project_uid"]) if space.get("project_uid") else None
    if project is None:return None,{}
    secrets=flags(space)["secrets"]
    personal=flags(space)["personal"]
    terms=_personal().workspace_terms(project["workspace_id"]) if not personal else None
    masker=_personal().Masker(terms) if not personal else None
    out={}
    def put(record):out[(record["kind"],record["uid"])]=record
    with _store.connection() as con:
        cur=con.cursor()
        refs=RefMap(cur,space["id"])
        links=_project_store._link_rows(cur,project["id"])
        target_ids=[row["ref"] for row in links if row["kind"]=="target"]
        note_ids=[row["ref"] for row in links if row["kind"]=="note" and str(row["ref"]).isdigit()]
        report_uids=[row["ref"] for row in links if row["kind"]=="report"]
        profile_uids={target_id:refs.uid("profile",target_id,target_id) for target_id in target_ids}
        row=cur.execute("SELECT "+",".join(PROJECT_FIELDS)+" FROM Projects WHERE id=?",(project["id"],)).fetchone()
        data=dict(zip(PROJECT_FIELDS,row))
        try:data["contacts"]=json.loads(data["contacts"] or "[]")
        except ValueError:data["contacts"]=[]
        data["default_target_id"]=profile_uids.get(data["default_target_id"],data["default_target_id"]) if data["default_target_id"] else ""
        put(_record("project",project["uid"],project["id"],data))
        if note_ids:
            for note_id,name,group,tags,content in cur.execute(f"SELECT id,note_name,group_name,tags,content FROM Notes WHERE id IN ({','.join('?'*len(note_ids))})",[int(value) for value in note_ids]).fetchall():
                data={"name":_text(name),"group":_text(group),"tags":_text(tags),"content":content or ""}
                put(_record("note",refs.uid("note",note_id),note_id,data if personal else mask_note(data,masker)))
        note_uids={str(record["local_ref"]):record["uid"] for record in out.values() if record["kind"]=="note"}
        task_columns=set(_common_db.table_cols(cur,"ProjectTasks"))
        extra=[name for name in TASK_EXTRA if name in task_columns]
        for item in cur.execute("SELECT id,"+",".join(TASK_FIELDS+tuple(extra))+" FROM ProjectTasks WHERE project_id=? ORDER BY position,id",(project["id"],)).fetchall():
            data=dict(zip(TASK_FIELDS+tuple(extra),item[1:]));data["done"]=bool(data["done"])
            put(_record("task",refs.uid("task",item[0]),item[0],data))
        for item in cur.execute("SELECT id,"+",".join(EVENT_FIELDS)+" FROM ProjectEvents WHERE project_id=? ORDER BY ts,id",(project["id"],)).fetchall():
            data=dict(zip(EVENT_FIELDS,item[1:]))
            if data["kind"]==LOCAL_EVENT_KIND or data["ref_kind"]==LOCAL_EVENT_KIND:continue
            put(_record("event",refs.uid("event",item[0]),item[0],data))
        for link in links:
            if link["kind"] not in LINK_KINDS:continue
            ref_uid={"target":profile_uids.get(link["ref"]),"note":note_uids.get(str(link["ref"])),"report":link["ref"]}[link["kind"]]
            if not ref_uid:continue
            put(_record("link",link["kind"]+":"+ref_uid,link["kind"]+":"+str(link["ref"]),{"kind":link["kind"],"ref_uid":ref_uid,"label":link["label"]}))
        if _table_exists(cur,"ProjectTime"):
            for item in cur.execute("SELECT id,"+",".join(TIME_FIELDS)+" FROM ProjectTime WHERE project_id=? AND ended_at<>'' ORDER BY started_at,id",(project["id"],)).fetchall():
                put(_record("time",refs.uid("time",item[0]),item[0],dict(zip(TIME_FIELDS,item[1:]))))
        if _table_exists(cur,"ProjectElementValues"):
            for key,name,value,secret,note in cur.execute("SELECT element_key,element_name,value,secret,note FROM ProjectElementValues WHERE project_id=? ORDER BY element_key",(project["id"],)).fetchall():
                if secret and not secrets:continue
                put(_record("element",key,key,{"element_name":name,"value":value,"secret":bool(secret),"note":note or ""}))
        if flags(space)["loot"] and target_ids:
            rows=cur.execute(f"SELECT id,target_id,{','.join(LOOT_FIELDS)} FROM TargetLoot WHERE profile_id=? AND target_id IN ({','.join('?'*len(target_ids))}) ORDER BY id",[project["workspace_id"]]+target_ids).fetchall()
            for item in rows:
                data=dict(zip(LOOT_FIELDS,item[2:]));data["verified"]=bool(data["verified"]);data["target_uid"]=profile_uids.get(item[1],item[1])
                if drops_loot(dict(data,id=item[0]),personal,terms.loot_ids if terms else ()):continue
                put(_record("loot",refs.uid("loot",item[0]),item[0],data))
    for report_uid in report_uids:
        data=report_data(report_uid)
        if data is not None:put(_record("report",report_uid,report_uid,data if personal else mask_report(data,masker)))
    if target_ids:
        config=_profile_config()
        store=_profile_store(project["workspace_id"])
        for row in store.targets:
            target_id=_text(row.get("id"))
            if target_id in profile_uids:put(_record("profile",profile_uids[target_id],target_id,profile_data(row,config,secrets,flags(space)["personal"])))
    scope=scope_module()
    if scope is not None:
        try:
            data={"value":scope.export_owner(project["uid"])}
            put(_record("scope",project["uid"],project["uid"],data if personal else mask_scope(data,masker)))
        except Exception:pass
    tags=tags_module()
    if tags is not None:
        try:
            value=tags.export_links("project",[project["uid"]])
            put(_record("tags",project["uid"],project["uid"],{"value":{"tags":value.get("tags") or [],"links":{key:labels for key,labels in (value.get("links") or {}).items() if key==project["uid"]}}}))
        except Exception:pass
    return project,out
def sanitize_incoming(kind,data,personal=False,masker=None):
    if not isinstance(data,dict):return data
    data=copy.deepcopy(data)
    if kind=="profile" and not personal and isinstance(data.get("profile"),dict):data["profile"]=without_personal(data["profile"])
    if not personal and kind in ("note","report","scope"):
        masker=masker or _personal().masker()
        data={"note":mask_note,"report":mask_report,"scope":mask_scope}[kind](data,masker)
    if kind=="note":
        from Cores.Services import notes_service as _notes
        data["content"]=_notes.sanitize_note_html(_html_guard.defuse_markup_declarations(str(data.get("content") or "")))
    if kind=="report":
        from Cores.Services import reports_service as _reports
        for section in data.get("sections") if isinstance(data.get("sections"),list) else []:
            if isinstance(section,dict):section["content"]=_reports.sanitize_html(_html_guard.defuse_markup_declarations(str(section.get("content") or "")))
        for finding in data.get("findings") if isinstance(data.get("findings"),list) else []:
            if not isinstance(finding,dict):continue
            finding.pop("targets",None)
            for key in ("description","impact","steps","remediation","retest_notes"):
                if key in finding:finding[key]=_reports.sanitize_html(_html_guard.defuse_markup_declarations(str(finding.get(key) or "")))
    return data
def _profile_match(store,uid,data,local_ref):
    rows=[row for row in store.targets if isinstance(row,dict)]
    if local_ref:
        found=next((row for row in rows if _text(row.get("id"))==local_ref),None)
        if found is not None:return found
    name=_text(data.get("name")).lower()
    found=next((row for row in rows if _text(row.get("id"))==uid and _text(row.get("name")).lower()==name),None)
    if found is not None:return found
    found=next((row for row in rows if _text(row.get("id"))==uid),None)
    if found is not None:return found
    return next((row for row in rows if _text(row.get("name")).lower()==name),None)
def _free_profile_name(store,name,skip_id=""):
    taken={_text(row.get("name")).lower() for row in store.targets if _text(row.get("id"))!=skip_id}
    if name.lower() not in taken:return name
    number=1
    while True:
        candidate=f"{name} (team)" if number==1 else f"{name} (team {number})"
        if candidate.lower() not in taken:return candidate
        number+=1
def apply_profile(workspace_id,uid,data,local_ref,secrets,personal=False):
    from Cores.Services import osint_privacy as _privacy
    from Cores.Services import targets_service as _targets_service
    from Cores.Services.profiles import catalog as _catalog
    from Cores.Services.profiles import model as _profile_model
    from Cores.Services.profiles import transfer_merge as _transfer_merge
    store=_profile_store(workspace_id)
    config=_profile_config()
    warnings=[]
    name=" ".join(_text(data.get("name")).split())[:200] or "Team profile"
    clean=_transfer_merge.validated_profile(name,data.get("kind"),data.get("profile"),config,warnings)
    if clean is None:raise ValueError(f"The profile {name} from the team could not be read.")
    if not personal:clean=without_personal(clean)
    if not secrets:
        from Cores.Services.profiles import element_config as _element_config
        for key in [key for key in clean.get("element_values") or {} if (_element_config.element_from(config,key) or {}).get("secret")]:clean["element_values"].pop(key,None)
    kind=_catalog.normalize_kind(data.get("kind"))
    status=_targets_service._norm_engagement_status(data.get("engagement_status"))
    found=_profile_match(store,uid,data,local_ref)
    if found is not None:
        if found.get("archived_at"):raise ValueError(f"The profile {found.get('name')} is archived here, so the team change was not applied.")
        target_id=_text(found.get("id"))
        def change(work):
            old=copy.deepcopy(work.get("profile") or {})
            work["profile"]=copy.deepcopy(clean)
            if not secrets:_transfer_merge.keep_secret_values(work["profile"],old,config)
            if not personal:_privacy.keep_local_personal(work["profile"],old)
            work["kind"]=kind;work["engagement_status"]=status
            work["name"]=_free_profile_name(store,name,target_id)
            _profile_model.project(work,config)
            return target_id
        ok,message,_result=store.mutate(target_id,change,"sync")
        if not ok:raise ValueError(f"The profile {name} could not be saved: {message}")
        return target_id
    stamp=now()
    target_id=uid if uid and len(uid)<=64 and not any(_text(row.get("id"))==uid for row in store.targets) else _targets_service._sid(name+stamp)
    row={"id":target_id,"name":_free_profile_name(store,name),"status":"not_used","engagement_status":status,"values":{},"created":stamp,"updated":stamp,"schema":_profile_model.SCHEMA_VERSION,"kind":kind,"revision":1,"profile":copy.deepcopy(clean)}
    if _profile_model.check_size(row):raise ValueError(f"The profile {name} from the team is larger than 8 MB.")
    _profile_model.project(row,config)
    store.targets.append(row)
    if not store.save_targets():raise ValueError(f"The profile {name} could not be saved.")
    return target_id
def merged_profile(workspace_id,local_ref,remote):
    from Cores.Services.profiles import transfer_merge as _transfer_merge
    store=_profile_store(workspace_id)
    found=next((row for row in store.targets if _text(row.get("id"))==str(local_ref)),None)
    if found is None:raise ValueError("The profile is no longer here.")
    config=_profile_config()
    warnings=[]
    clean=_transfer_merge.validated_profile(remote.get("name"),remote.get("kind"),remote.get("profile"),config,warnings)
    if clean is None:raise ValueError("The team version of the profile could not be read.")
    work=copy.deepcopy(found)
    _transfer_merge.merge_profile(work,clean,config)
    return {"name":_text(found.get("name")),"kind":found.get("kind"),"engagement_status":found.get("engagement_status"),"profile":work["profile"]}
def apply_external(kind,project_uid,data,personal=True):
    value=(data or {}).get("value")
    if kind=="scope":
        module=scope_module()
        if module is None:return False
        if not personal:
            local=module.export_owner(project_uid)
            value=_personal().scope_keep_local_identities(_personal().restore(value,local,_personal().masker()),local)
        module.import_owner(project_uid,value if isinstance(value,dict) else {})
        return True
    if kind=="tags":
        module=tags_module()
        if module is None:return False
        value=value if isinstance(value,dict) else {}
        links=value.get("links") if isinstance(value.get("links"),dict) else {}
        module.import_links("project",{project_uid:project_uid},{"tags":value.get("tags") or [],"links":{project_uid:links.get(project_uid) or []}})
        return True
    return False
class ApplyContext:
    def __init__(self,cur,space,project):
        self.cur=cur
        self.space=space
        self.project_id=int(project["id"]) if project else None
        self.workspace_id=project["workspace_id"] if project else _project_store.active_workspace_id()
        self.notes_touched=[]
        self.created_project=False
        self.personal_masker=None
    def masker(self):
        if self.personal_masker is None:self.personal_masker=_personal().masker(self.workspace_id)
        return self.personal_masker
    def local(self,kind,uid):
        state=_store.record(self.cur,self.space["id"],kind,uid)
        return state["local_ref"] if state else ""
def _free_project_name(cur,workspace_id,name,skip_id=None):
    taken={_text(row[1]).lower() for row in cur.execute("SELECT id,name FROM Projects WHERE workspace_id=?",(workspace_id,)).fetchall() if skip_id is None or int(row[0])!=int(skip_id)}
    if name.lower() not in taken:return name
    number=1
    while True:
        tail=" (team)" if number==1 else f" (team {number})"
        candidate=name[:_project_model.NAME_MAX-len(tail)]+tail
        if candidate.lower() not in taken:return candidate
        number+=1
def _apply_project(ctx,uid,data,local_ref):
    cur=ctx.cur
    clean,errors=_project_model.normalize_project({key:data.get(key) for key in PROJECT_FIELDS if key not in ("default_target_id","default_report_uid")})
    for error in errors:
        if error["field"]=="name":raise ValueError(error["message"])
        clean[error["field"]]=[] if error["field"]=="contacts" else ("active" if error["field"]=="status" else ("blue" if error["field"]=="color" else ""))
    default_target=_text(data.get("default_target_id"))
    if default_target:default_target=ctx.local("profile",default_target) or default_target
    default_report=_text(data.get("default_report_uid"))
    row=cur.execute("SELECT id,workspace_id FROM Projects WHERE uid=?",(uid,)).fetchone()
    if row:
        name=_free_project_name(cur,row[1],clean["name"],row[0])
        cur.execute("UPDATE Projects SET name=?,client=?,code=?,status=?,color=?,start_date=?,end_date=?,scope_note=?,description=?,contacts=?,default_target_id=?,default_report_uid=?,revision=revision+1,updated_at=? WHERE id=?",(name,clean["client"],clean["code"],clean["status"],clean["color"],clean["start_date"],clean["end_date"],clean["scope_note"],clean["description"],json.dumps(clean["contacts"],ensure_ascii=False),default_target,default_report,now(),int(row[0])))
        ctx.project_id=int(row[0]);ctx.workspace_id=row[1]
        return str(row[0])
    if not _project_model.is_uid(uid):raise ValueError("The team project has an invalid id.")
    workspace_id=ctx.workspace_id
    stamp=now()
    cur.execute("INSERT INTO Projects(uid,workspace_id,name,client,code,status,color,start_date,end_date,default_target_id,default_report_uid,scope_note,description,contacts,revision,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)",(uid,workspace_id,_free_project_name(cur,workspace_id,clean["name"]),clean["client"],clean["code"],clean["status"],clean["color"],clean["start_date"],clean["end_date"],default_target,default_report,clean["scope_note"],clean["description"],json.dumps(clean["contacts"],ensure_ascii=False),stamp,stamp))
    ctx.project_id=int(cur.lastrowid);ctx.created_project=True
    return str(ctx.project_id)
def _int_ref(value):
    try:return int(value)
    except (TypeError,ValueError):return None
def _apply_task(ctx,uid,data,local_ref):
    cur=ctx.cur
    title=_project_model.normalize_task_title(data.get("title"))
    due=_text(data.get("due")) if _project_model.valid_date(data.get("due")) else ""
    columns=set(_common_db.table_cols(cur,"ProjectTasks"))
    extra=[name for name in TASK_EXTRA if name in columns]
    values=[title,1 if data.get("done") else 0,due,_int_ref(data.get("position")) or 0,_text(data.get("created_at")) or now(),_text(data.get("done_at"))]+[_text(data.get(name)) for name in extra]
    task_id=_int_ref(local_ref)
    if task_id is not None and cur.execute("SELECT 1 FROM ProjectTasks WHERE id=? AND project_id=?",(task_id,ctx.project_id)).fetchone():
        cur.execute("UPDATE ProjectTasks SET "+",".join(name+"=?" for name in TASK_FIELDS+tuple(extra))+" WHERE id=?",values+[task_id])
        return str(task_id)
    cur.execute("INSERT INTO ProjectTasks(project_id,"+",".join(TASK_FIELDS+tuple(extra))+") VALUES(?"+",?"*len(values)+")",[ctx.project_id]+values)
    return str(cur.lastrowid)
def _apply_event(ctx,uid,data,local_ref):
    cur=ctx.cur
    kind=_text(data.get("kind")).lower()
    if kind==LOCAL_EVENT_KIND:raise ValueError("Sync entries stay on each install.")
    clean=_project_model.normalize_event(kind,data.get("title"),data.get("detail"),data.get("ref_kind"),data.get("ref"),data.get("source") or "user")
    stamp=_text(data.get("ts")) or now()
    event_id=_int_ref(local_ref)
    if event_id is not None and cur.execute("SELECT 1 FROM ProjectEvents WHERE id=? AND project_id=?",(event_id,ctx.project_id)).fetchone():
        cur.execute("UPDATE ProjectEvents SET ts=?,kind=?,title=?,detail=?,ref_kind=?,ref=?,source=? WHERE id=?",(stamp,clean["kind"],clean["title"],clean["detail"],clean["ref_kind"],clean["ref"],clean["source"],event_id))
        return str(event_id)
    cur.execute("INSERT INTO ProjectEvents(project_id,ts,kind,title,detail,ref_kind,ref,source) VALUES(?,?,?,?,?,?,?,?)",(ctx.project_id,stamp,clean["kind"],clean["title"],clean["detail"],clean["ref_kind"],clean["ref"],clean["source"]))
    return str(cur.lastrowid)
def _link_target(ctx,data):
    kind=_text(data.get("kind")).lower();ref_uid=_text(data.get("ref_uid"))
    if kind not in LINK_KINDS or not ref_uid:raise ValueError("The team link is not valid.")
    if kind=="target":return kind,ctx.local("profile",ref_uid) or ref_uid
    if kind=="note":return kind,ctx.local("note",ref_uid)
    return kind,ref_uid
def _apply_link(ctx,uid,data,local_ref):
    cur=ctx.cur
    kind,ref=_link_target(ctx,data)
    if not ref:raise ValueError("The linked note has not arrived yet.")
    if kind=="report":
        other=cur.execute("SELECT project_id FROM ProjectLinks WHERE kind='report' AND ref=? AND project_id<>?",(ref,ctx.project_id)).fetchone()
        if other:raise ValueError("The report belongs to another project here.")
    if len(cur.execute("SELECT 1 FROM ProjectLinks WHERE project_id=?",(ctx.project_id,)).fetchall())>=_project_model.LINKS_MAX:raise ValueError("The project holds the most links it can.")
    position=int(cur.execute("SELECT COALESCE(MAX(position),0) FROM ProjectLinks WHERE project_id=?",(ctx.project_id,)).fetchone()[0])+1
    cur.execute("INSERT OR IGNORE INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,?,?,?,?,?,'import')",(ctx.project_id,kind,str(ref),_text(data.get("label"))[:_project_model.LABEL_MAX],position,now()))
    return kind+":"+str(ref)
def _delete_link(ctx,local_ref):
    kind,_sep,ref=str(local_ref).partition(":")
    if kind in LINK_KINDS and ref:
        ctx.cur.execute("DELETE FROM ProjectLinks WHERE project_id=? AND kind=? AND ref=?",(ctx.project_id,kind,ref))
        if kind=="target":ctx.cur.execute("UPDATE Projects SET default_target_id='' WHERE id=? AND default_target_id=?",(ctx.project_id,ref))
        if kind=="report":ctx.cur.execute("UPDATE Projects SET default_report_uid='' WHERE id=? AND default_report_uid=?",(ctx.project_id,ref))
def _apply_time(ctx,uid,data,local_ref):
    cur=ctx.cur
    if not _table_exists(cur,"ProjectTime"):raise ValueError("Time tracking is not on this install yet.")
    started=_text(data.get("started_at"));ended=_text(data.get("ended_at"))
    if not started or not ended:raise ValueError("A team time entry needs a start and an end.")
    seconds=max(0,_int_ref(data.get("seconds")) or 0)
    values=[started,ended,seconds,_text(data.get("source"))[:40] or "manual",_text(data.get("operator"))[:120],_project_model.multiline(data.get("note"))[:2000],_text(data.get("created_at")) or now()]
    row_id=_int_ref(local_ref)
    if row_id is not None and cur.execute("SELECT 1 FROM ProjectTime WHERE id=? AND project_id=?",(row_id,ctx.project_id)).fetchone():
        cur.execute("UPDATE ProjectTime SET "+",".join(name+"=?" for name in TIME_FIELDS)+" WHERE id=?",values+[row_id])
        return str(row_id)
    cur.execute("INSERT INTO ProjectTime(project_id,"+",".join(TIME_FIELDS)+") VALUES(?"+",?"*len(values)+")",[ctx.project_id]+values)
    return str(cur.lastrowid)
def _apply_element(ctx,uid,data,local_ref):
    cur=ctx.cur
    if not _table_exists(cur,"ProjectElementValues"):raise ValueError("Project element values are not on this install yet.")
    secret=bool(data.get("secret"))
    if secret and not flags(ctx.space)["secrets"]:raise ValueError("Secret element values are not shared in this space.")
    name=_text(data.get("element_name"))[:120]
    if not name or not uid:raise ValueError("The team element value has no name.")
    cur.execute("INSERT INTO ProjectElementValues(project_id,element_key,element_name,value,secret,note,updated_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(project_id,element_key) DO UPDATE SET element_name=excluded.element_name,value=excluded.value,secret=excluded.secret,note=excluded.note,updated_at=excluded.updated_at",(ctx.project_id,uid,name,str(data.get("value") if data.get("value") is not None else "")[:20000],1 if secret else 0,_text(data.get("note"))[:2000],now()))
    return uid
def _apply_loot(ctx,uid,data,local_ref):
    cur=ctx.cur
    if not flags(ctx.space)["loot"]:raise ValueError("Loot is not shared in this space.")
    if drops_loot(data,flags(ctx.space)["personal"]):raise ValueError("Loot from OSINT is not shared in this space.")
    from Cores.Services import loot_service as _loot
    target_uid=_text(data.get("target_uid"))
    target_id=ctx.local("profile",target_uid) or target_uid
    kind=_text(data.get("kind")).lower()
    if kind not in _loot.KINDS:raise ValueError("Unknown loot kind from the team.")
    try:mode=int(data["hashcat_mode"]) if data.get("hashcat_mode") not in (None,"") else None
    except (TypeError,ValueError):mode=None
    clean={"target_id":target_id[:64],"kind":kind,"username":_text(data.get("username"))[:_loot.USERNAME_MAX],"secret":str(data.get("secret") or "")[:_loot.SECRET_MAX],"hash_type":_text(data.get("hash_type"))[:_loot.HASH_TYPE_MAX],"hashcat_mode":mode,"source":_text(data.get("source"))[:_loot.SOURCE_MAX],"note":_text(data.get("note"))[:_loot.NOTE_MAX],"verified":1 if data.get("verified") else 0}
    if not clean["username"] and not clean["secret"]:raise ValueError("The team loot entry is empty.")
    stamp=now()
    row_id=_int_ref(local_ref)
    if row_id is None or not cur.execute("SELECT 1 FROM TargetLoot WHERE id=? AND profile_id=?",(row_id,ctx.workspace_id)).fetchone():row_id=_loot._find_duplicate(cur,ctx.workspace_id,clean)
    if row_id:
        cur.execute("UPDATE TargetLoot SET target_id=?,kind=?,username=?,secret=?,hash_type=?,hashcat_mode=?,source=?,note=?,verified=?,updated_at=? WHERE id=?",(clean["target_id"],clean["kind"],clean["username"],clean["secret"],clean["hash_type"],clean["hashcat_mode"],clean["source"],clean["note"],clean["verified"],stamp,row_id))
        return str(row_id)
    cur.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,hash_type,hashcat_mode,source,note,verified,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(ctx.workspace_id,clean["target_id"],clean["kind"],clean["username"],clean["secret"],clean["hash_type"],clean["hashcat_mode"],clean["source"],clean["note"],clean["verified"],stamp,stamp))
    return str(cur.lastrowid)
def _free_note_name(cur,name,skip_id=None):
    base=name[:NOTE_NAME_MAX]
    rows=cur.execute("SELECT id FROM Notes WHERE note_name=?",(base,)).fetchall()
    if not any(skip_id is None or int(row[0])!=int(skip_id) for row in rows):return base
    number=1
    while True:
        candidate=f"{name[:NOTE_NAME_MAX-12]} (team)" if number==1 else f"{name[:NOTE_NAME_MAX-14]} (team {number})"
        if not cur.execute("SELECT 1 FROM Notes WHERE note_name=?",(candidate,)).fetchone():return candidate
        number+=1
def _apply_note(ctx,uid,data,local_ref):
    from Cores.Services import notes_service as _notes
    cur=ctx.cur
    name=" ".join(_text(data.get("name")).split())[:NOTE_NAME_MAX] or "Team note"
    group=" ".join(_text(data.get("group")).split())[:180]
    tags=" ".join(_text(data.get("tags")).split())[:500]
    content=str(data.get("content") or "")
    stamp=now()
    note_id=_int_ref(local_ref)
    local=cur.execute("SELECT note_name,group_name,tags,content FROM Notes WHERE id=?",(note_id,)).fetchone() if note_id is not None else None
    if local and not flags(ctx.space)["personal"]:
        restored=_personal().restore({"name":name,"group":group,"tags":tags,"content":content},dict(zip(("name","group","tags","content"),local)),ctx.masker())
        name,group,tags,content=restored["name"],restored["group"],restored["tags"],restored["content"]
    if local:
        name=_free_note_name(cur,name,note_id)
        cur.execute("UPDATE Notes SET note_name=?,group_name=?,tags=?,content=?,updated_at=? WHERE id=?",(name,group,tags,content,stamp,note_id))
        _notes._insert_note_history(cur,note_id,name,group,content,"update",stamp)
    else:
        name=_free_note_name(cur,name)
        cur.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?)",(name,group,tags,content,stamp,stamp))
        note_id=int(cur.lastrowid)
        _notes._insert_note_history(cur,note_id,name,group,content,"insert",stamp)
    ctx.notes_touched.append((note_id,name,content))
    return str(note_id)
def _apply_report(ctx,uid,data,local_ref):
    from Cores.Services import reports_service as _reports
    cur=ctx.cur
    stamp=_reports._now()
    status=data.get("status") if data.get("status") in _reports.REPORT_STATUSES else "draft"
    title=_reports._s(data.get("title"),_reports.TITLE_MAX) or "Untitled report"
    snap={"sections":data.get("sections") if isinstance(data.get("sections"),list) else [],"findings":[dict(item,targets=[]) for item in data.get("findings") or [] if isinstance(item,dict)]}
    row=cur.execute("SELECT id FROM Reports WHERE uid=?",(uid,)).fetchone()
    if row and not flags(ctx.space)["personal"]:
        restored=_personal().restore({"title":title,"snap":snap},{"snap":_reports._report_snapshot(_reports._load_report(cur,int(row[0])))},ctx.masker())
        title,snap=restored["title"],restored["snap"]
    if row:
        rid=int(row[0])
        _reports._version_create(cur,rid,"Before a team sync change",stamp)
        kept={item["uid"]:item["targets"] for item in _reports._load_findings(cur,rid) if item.get("targets")}
        cur.execute("UPDATE Reports SET title=?,status=?,template_id=?,meta=?,branding=?,options=?,updated_at=? WHERE id=?",(title,status,_reports._s(data.get("template_id"),64),_reports._dump(_reports._norm_meta(data.get("meta"))),_reports._dump(_reports._norm_branding(data.get("branding"))),_reports._dump(_reports._norm_options(data.get("options"))),stamp,rid))
        cur.execute("DELETE FROM ReportSections WHERE report_id=?",(rid,))
        _reports._delete_report_targets(cur,rid,links=False)
        cur.execute("DELETE FROM ReportFindings WHERE report_id=?",(rid,))
        _reports._restore_snapshot_rows(cur,rid,snap,stamp)
        for finding_id,finding_uid in cur.execute("SELECT id,uid FROM ReportFindings WHERE report_id=?",(rid,)).fetchall():
            if finding_uid in kept:_reports._set_finding_targets(cur,int(finding_id),rid,[{"uid":item["uid"],"keys":item.get("keys") or []} for item in kept[finding_uid]])
        return uid
    if not _reports._UID_RX.match(uid):raise ValueError("The team report has an invalid id.")
    cur.execute("INSERT INTO Reports(uid,title,status,template_id,profile_id,meta,branding,options,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(uid,title,status,_reports._s(data.get("template_id"),64),ctx.workspace_id,_reports._dump(_reports._norm_meta(data.get("meta"))),_reports._dump(_reports._norm_branding(data.get("branding"))),_reports._dump(_reports._norm_options(data.get("options"))),stamp,stamp))
    _reports._restore_snapshot_rows(cur,int(cur.lastrowid),snap,stamp)
    return uid
APPLIERS={"project":_apply_project,"task":_apply_task,"event":_apply_event,"link":_apply_link,"time":_apply_time,"element":_apply_element,"loot":_apply_loot,"note":_apply_note,"report":_apply_report}
def apply_db(ctx,kind,uid,op,data,local_ref):
    if kind not in APPLIERS:raise ValueError("Unknown change kind.")
    if kind!="project" and kind not in ("note","report") and ctx.project_id is None:raise ValueError("The project of this space has not arrived yet.")
    if op=="delete":
        if kind not in DELETABLE:raise ValueError("Deleting this kind is not shared.")
        if kind=="link":_delete_link(ctx,local_ref)
        elif kind=="task" and _int_ref(local_ref) is not None:ctx.cur.execute("DELETE FROM ProjectTasks WHERE id=? AND project_id=?",(_int_ref(local_ref),ctx.project_id))
        elif kind=="event" and _int_ref(local_ref) is not None:ctx.cur.execute("DELETE FROM ProjectEvents WHERE id=? AND project_id=? AND kind IN ("+",".join("?"*len(_project_model.USER_EVENT_KINDS))+")",(_int_ref(local_ref),ctx.project_id)+tuple(_project_model.USER_EVENT_KINDS))
        elif kind=="time" and _int_ref(local_ref) is not None and _table_exists(ctx.cur,"ProjectTime"):ctx.cur.execute("DELETE FROM ProjectTime WHERE id=? AND project_id=?",(_int_ref(local_ref),ctx.project_id))
        elif kind=="element" and _table_exists(ctx.cur,"ProjectElementValues"):ctx.cur.execute("DELETE FROM ProjectElementValues WHERE project_id=? AND element_key=?",(ctx.project_id,uid))
        return ""
    return APPLIERS[kind](ctx,uid,data,local_ref)
def rebuild_note_commands(notes):
    if not notes:return
    from Cores.Services import notes_service as _notes
    for note_id,name,content in notes:
        try:
            with _common_db.connection(_common_db.db_path(),timeout=10) as con:_notes._sync_commands(con,int(note_id),name,_notes.extract_editor_cmd_cards(content,name),now())
        except Exception:continue
