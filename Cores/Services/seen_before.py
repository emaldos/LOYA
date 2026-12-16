import json,re
from Cores import common_db as _common_db
from Cores import target_profiles as _workspaces
from Cores.Services import search_service as _search
from Cores.Services import terminal_service as _terminal
from Cores.Services.projects import store as _project_store
SETTINGS_KEY="seen_before"
DEFAULT_SETTINGS={"enabled":True,"all_workspaces":False}
MATCH_CAP=24
KIND_CAP=8
TEXT_MAX=20000
TITLE_MAX=160
TIER_EXACT=3
TIER_PRODUCT=2
TIER_SERVICE=1
TIER_LABELS={TIER_EXACT:"Same product and version",TIER_PRODUCT:"Same product",TIER_SERVICE:"Same service"}
KINDS=("finding","note","command")
GENERIC_PRODUCT_WORDS={"httpd","server","service","daemon","smbd","sshd","ftpd","database","db","http","https","the"}
GENERIC_SERVICE_NAMES={"unknown","tcpwrapped","http","https","ssl","tcp","udp","www","web"}
OSINT_TAG="osint"
PORT_REF="port:"
NOT_FOUND="That target or service was not found in this workspace."
LOCKED="LOYA NG is locked. Unlock it to continue."
_TAG_RX=re.compile(r"<[^>]+>")
_SPACE_RX=re.compile(r"\s+")
_TOKEN_RX=re.compile(r"[a-z0-9]+")
_VERSION_RX=re.compile(r"\d+(?:\.\d+)+[0-9a-z]*|\d+[a-z]\d*")
def _safe_title(text):
    try:return _terminal.redact_secrets(str(text or ""))[0]
    except Exception:return str(text or "")
def _text(value):return (str(value) if value is not None else "").strip()
def _lower(value):return _SPACE_RX.sub(" ",_text(value)).lower()
def _plain(value):return _SPACE_RX.sub(" ",_TAG_RX.sub(" ",_text(value)))[:TEXT_MAX].lower()
def _loads(value,default):
    try:found=json.loads(value) if value else default
    except (TypeError,ValueError):return default
    return found if isinstance(found,type(default)) else default
def _tags(value):
    if isinstance(value,(list,tuple)):return [_lower(tag) for tag in value if _lower(tag)]
    return [tag for tag in (_lower(part) for part in re.split(r"[,;\n]+",_text(value))) if tag]
def _workspace_entry(workspace_id,profiles=None):
    workspace_id=_text(workspace_id) or _workspaces.active_profile_id()
    for profile in profiles if profiles is not None else _workspaces.list_profiles():
        if _text(profile.get("id"))==workspace_id:return profile
    return None
def settings(workspace_id=None):
    entry=_workspace_entry(workspace_id) or {}
    stored=entry.get(SETTINGS_KEY) if isinstance(entry.get(SETTINGS_KEY),dict) else {}
    return {"workspace_id":_text(entry.get("id")) or _text(workspace_id),"enabled":stored.get("enabled",DEFAULT_SETTINGS["enabled"]) is not False,"all_workspaces":stored.get("all_workspaces",DEFAULT_SETTINGS["all_workspaces"]) is True}
def set_settings(patch,workspace_id=None):
    if _common_db.is_locked():raise ValueError(LOCKED)
    patch=patch if isinstance(patch,dict) else {}
    profiles=_workspaces.list_profiles()
    entry=_workspace_entry(workspace_id,profiles)
    if entry is None:raise ValueError("Workspace not found.")
    stored=dict(entry.get(SETTINGS_KEY)) if isinstance(entry.get(SETTINGS_KEY),dict) else {}
    for key in DEFAULT_SETTINGS:
        if key in patch:stored[key]=patch[key] is True
    entry[SETTINGS_KEY]={key:stored.get(key,default) is True for key,default in DEFAULT_SETTINGS.items()} if stored else dict(DEFAULT_SETTINGS)
    if not _workspaces._write_json(_workspaces._profiles_index_path(),profiles):raise ValueError("The setting could not be saved.")
    return settings(entry.get("id"))
def _signature():return (_search._database_signature(),)
def _project_links(cur):
    projects={int(row[0]):{"id":int(row[0]),"name":_text(row[1]) or "Untitled project","workspace_id":_text(row[2]),"archived":bool(_text(row[3]))} for row in cur.execute("SELECT id,name,workspace_id,archived_at FROM Projects").fetchall()}
    links={}
    for project_id,kind,ref in cur.execute("SELECT project_id,kind,ref FROM ProjectLinks WHERE kind IN ('report','note','target')").fetchall():
        if int(project_id) in projects:links.setdefault((kind,_text(ref)),[]).append(int(project_id))
    return projects,links
def _columns(cur,table):return {row[1] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()}
def _finding_entries(cur,links):
    report_columns=_columns(cur,"Reports")
    archived="r.archived_at" if "archived_at" in report_columns else "NULL"
    report_targets={}
    if _columns(cur,"ReportTargets"):
        for report_id,target_id in cur.execute("SELECT report_id,target_id FROM ReportTargets").fetchall():report_targets.setdefault(int(report_id),set()).add(_text(target_id))
    out=[]
    for finding_id,report_id,title,severity,data,updated_at,report_uid,report_title,workspace_id,archived_at in cur.execute(f"SELECT f.id,f.report_id,f.title,f.severity,f.data,f.updated_at,r.uid,r.title,r.profile_id,{archived} FROM ReportFindings f JOIN Reports r ON r.id=f.report_id ORDER BY f.updated_at DESC,f.id DESC").fetchall():
        if _text(archived_at):continue
        data=_loads(data,{})
        tags=_tags(data.get("tags"))
        source=data.get("source") if isinstance(data.get("source"),dict) else {}
        if OSINT_TAG in tags or _lower(source.get("kind"))==OSINT_TAG:continue
        affected=" ".join(" ".join(_text(item.get(key)) for key in ("name","value","host","port")) if isinstance(item,dict) else _text(item) for item in (data.get("affected") or []) if item)
        cves=" ".join(_text(item.get("id") if isinstance(item,dict) else item) for item in (data.get("cves") or []))
        narrow=" ".join((_lower(title)," ".join(tags)))
        out.append({"kind":"finding","id":int(finding_id),"report_id":int(report_id),"title":_text(title) or "Untitled finding","severity":_lower(severity) or "info","context":_text(report_title) or "Untitled report","narrow":narrow,"affected":_lower(affected),"wide":" ".join((narrow,_lower(affected),_lower(cves),_lower(data.get("cwe")),_plain(data.get("description")),_plain(data.get("steps")))),"workspace_id":_text(workspace_id),"projects":links.get(("report",_text(report_uid)),[]),"targets":report_targets.get(int(report_id),set()),"when":_text(updated_at)})
    return out
def _note_entries(cur,links):
    columns=_columns(cur,"Notes")
    archived="archived_at" if "archived_at" in columns else "NULL"
    tags_column="tags" if "tags" in columns else "''"
    group_column="group_name" if "group_name" in columns else "''"
    out=[]
    for note_id,name,group_name,tags,content,updated_at,archived_at in cur.execute(f"SELECT id,note_name,{group_column},{tags_column},content,updated_at,{archived} FROM Notes ORDER BY updated_at DESC,id DESC").fetchall():
        if _text(archived_at):continue
        tags=_tags(tags)
        group_name=_text(group_name)
        if OSINT_TAG in tags or _lower(group_name).split("/")[0]==OSINT_TAG:continue
        narrow=" ".join((_lower(name)," ".join(tags),_lower(group_name)))
        out.append({"kind":"note","id":int(note_id),"title":_text(name) or "Untitled","context":group_name,"narrow":narrow,"affected":"","wide":narrow+" "+_plain(content),"workspace_id":"","projects":links.get(("note",str(int(note_id))),[]),"targets":set(),"when":_text(updated_at)})
    return out
def _command_entries():
    _path,commands=_search._load_cmds(None,False)
    out=[]
    for command in commands:
        text=_text(command.get("command"))
        tool=_lower(text.split()[0].rsplit("/",1)[-1]) if text.split() else ""
        title=_text(command.get("title")) or "Untitled"
        narrow=" ".join((_lower(title),_lower(command.get("tags")).replace(","," "),tool,_lower(command.get("category")),_lower(command.get("sub"))))
        out.append({"kind":"command","id":int(command.get("id")),"src":_text(command.get("src")),"title":title,"context":" / ".join(part for part in (_text(command.get("category")),_text(command.get("sub"))) if part),"narrow":narrow,"affected":"","wide":" ".join((narrow,_lower(command.get("description")),_lower(text)[:2000])),"workspace_id":"","projects":[],"targets":set(),"when":""})
    return out
def _tokens(text):return frozenset(_TOKEN_RX.findall(text))
def _build_index():
    with _project_store.connection() as con:
        cur=con.cursor()
        projects,links=_project_links(cur)
        entries=_finding_entries(cur,links)+_note_entries(cur,links)
    entries+=_command_entries()
    for entry in entries:entry["words"]=_tokens(entry["wide"])
    return [{"projects":projects,"target_links":{ref:ids for (kind,ref),ids in links.items() if kind=="target"},"entries":entries}]
def _index():
    found=_search._source_entries("seen_before",_signature,_build_index)
    return found[0] if found else {"projects":{},"target_links":{},"entries":[]}
def _word_rx(term):return re.compile(r"(?<![a-z0-9])"+re.escape(term)+r"(?![a-z0-9])")
def _version_rx(version):return re.compile(r"(?<![a-z0-9.])"+re.escape(version)+r"(?![a-z0-9])(?!\.[0-9])")
def _product_terms(product):
    product=_lower(product)
    if len(product)<3:return []
    terms=[product]
    words=[word for word in re.split(r"[^a-z0-9.+#-]+",product) if word]
    kept=[word for word in words if word not in GENERIC_PRODUCT_WORDS]
    short=" ".join(kept)
    if short and short!=product and len(short)>=3:terms.append(short)
    return terms
def describe(service):
    service=service if isinstance(service,dict) else {}
    version=_lower(service.get("version"))
    found=_VERSION_RX.search(version)
    name=_lower(service.get("service") or service.get("name"))
    try:port=int(service.get("port"))
    except (TypeError,ValueError):port=None
    return {"product_terms":_product_terms(service.get("product")),"version":found.group(0) if found else "","service":name if len(name)>=2 and name not in GENERIC_SERVICE_NAMES else "","port":port if port is not None and 0<port<=65535 else None,"protocol":_lower(service.get("protocol")) or "tcp"}
def _matchers(described):
    products=[(_tokens(term),_word_rx(term)) for term in described["product_terms"]]
    version=_version_rx(described["version"]) if described["version"] and products else None
    service=(_tokens(described["service"]),_word_rx(described["service"])) if described["service"] else None
    port=re.compile(r"(?<![0-9a-z.])"+str(described["port"])+r"(?![0-9a-z.])") if described["port"] is not None else None
    return products,version,service,port
def _tier(entry,products,version,service,port):
    if products and any(words<=entry["words"] and rx.search(entry["wide"]) for words,rx in products):return TIER_EXACT if version is not None and version.search(entry["wide"]) else TIER_PRODUCT
    if service is not None and service[0]<=entry["words"] and service[1].search(entry["narrow"]):return TIER_SERVICE
    if port is not None and entry["affected"] and port.search(entry["affected"]):return TIER_SERVICE
    return 0
def _visible(entry,index,workspace_id,all_workspaces,own_projects,target_id):
    if target_id and target_id in entry["targets"]:return False
    if own_projects and any(project_id in own_projects for project_id in entry["projects"]):return False
    if all_workspaces:return True
    project_workspaces={index["projects"][project_id]["workspace_id"] for project_id in entry["projects"] if project_id in index["projects"]}
    if entry["workspace_id"]:return entry["workspace_id"]==workspace_id or workspace_id in project_workspaces
    return not project_workspaces or workspace_id in project_workspaces
def _view(entry,tier,index):
    project=next((index["projects"][project_id] for project_id in entry["projects"] if project_id in index["projects"]),None)
    out={"kind":entry["kind"],"id":entry["id"],"title":_safe_title(entry["title"])[:TITLE_MAX],"tier":tier,"tier_label":TIER_LABELS[tier],"project":project["name"] if project else "","context":entry["context"][:TITLE_MAX]}
    if entry["kind"]=="finding":out.update({"report_id":entry["report_id"],"severity":entry["severity"]})
    if entry["kind"]=="command":out["src"]=entry["src"]
    return out
def _empty(enabled=True):return {"enabled":enabled,"total":0,"counts":{kind:0 for kind in KINDS},"matches":[],"truncated":False}
def match_service(service,target_id="",workspace_id=None,config=None,index=None,count_only=False):
    config=config or settings(workspace_id)
    if not config["enabled"]:return _empty(False)
    described=describe(service)
    products,version,service_rx,port=_matchers(described)
    if not products and service_rx is None:return _empty()
    index=index or _index()
    workspace_id=config["workspace_id"]
    target_id=_text(target_id)
    own_projects={project_id for project_id in index["target_links"].get(target_id,[]) if index["projects"].get(project_id,{}).get("workspace_id")==workspace_id} if target_id else set()
    found=[]
    for entry in index["entries"]:
        tier=_tier(entry,products,version,service_rx,port)
        if tier and _visible(entry,index,workspace_id,config["all_workspaces"],own_projects,target_id):found.append((tier,entry))
    counts={kind:sum(1 for _tier_value,entry in found if entry["kind"]==kind) for kind in KINDS}
    out={"enabled":True,"total":len(found),"counts":counts,"matches":[],"truncated":False}
    if count_only:return out
    found.sort(key=lambda item:item[1]["when"],reverse=True)
    found.sort(key=lambda item:(-item[0],KINDS.index(item[1]["kind"])))
    taken={kind:0 for kind in KINDS}
    for tier,entry in found:
        if len(out["matches"])>=MATCH_CAP or taken[entry["kind"]]>=KIND_CAP:continue
        taken[entry["kind"]]+=1
        out["matches"].append(_view(entry,tier,index))
    out["truncated"]=len(out["matches"])<len(found)
    out["all_workspaces"]=config["all_workspaces"]
    out["service"]={"product":_text((service or {}).get("product")),"version":_text((service or {}).get("version")),"service":_text((service or {}).get("service")),"port":described["port"],"protocol":described["protocol"]}
    return out
def _target(target_id,workspace_id):
    target_id=_text(target_id)
    for row in _project_store.workspace_targets(workspace_id):
        if _text(row.get("id"))==target_id:return row
    raise ValueError(NOT_FOUND)
def _ports(target):
    profile=target.get("profile") if isinstance(target.get("profile"),dict) else {}
    return [port for port in (profile.get("ports") or []) if isinstance(port,dict) and _text(port.get("id"))]
def for_service(target_id,record_ref):
    if _common_db.is_locked():raise ValueError(LOCKED)
    config=settings()
    if not config["enabled"]:return _empty(False)
    record_ref=_text(record_ref)
    port_id=record_ref[len(PORT_REF):] if record_ref.startswith(PORT_REF) else record_ref
    port=next((item for item in _ports(_target(target_id,config["workspace_id"])) if _text(item.get("id"))==port_id),None)
    if port is None:raise ValueError(NOT_FOUND)
    return match_service(port,target_id,config=config)
def for_target(target_id):
    if _common_db.is_locked():raise ValueError(LOCKED)
    config=settings()
    if not config["enabled"]:return {"enabled":False,"all_workspaces":config["all_workspaces"],"ports":{}}
    index=_index()
    cache={};counts={}
    for port in _ports(_target(target_id,config["workspace_id"])):
        key=(_lower(port.get("service")),_lower(port.get("product")),_lower(port.get("version")),port.get("port"),_lower(port.get("protocol")))
        if key not in cache:cache[key]=match_service(port,target_id,config=config,index=index,count_only=True)["total"]
        if cache[key]:counts[_text(port.get("id"))]=cache[key]
    return {"enabled":True,"all_workspaces":config["all_workspaces"],"ports":counts}
