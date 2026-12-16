import ipaddress,json,os,re
from collections import deque
from contextlib import contextmanager
from datetime import datetime,timezone
from urllib.parse import urlsplit
from Cores import common_db
from Cores import doc_store as _doc_store
from Cores import target_profiles as _workspaces
NODE_KINDS=("host","service","credential","finding","segment","domain","principal")
EDGE_KINDS=("has_service","affects","found_on","works_on","in_segment","in_domain","member_of","admin_to","has_session","controls","logs_in_as")
AD_SECTIONS={"ad_users":("account_name","object_sid","user"),"ad_groups":("group_name","object_sid","group"),"ad_domains":("domain_name","domain_sid","domain")}
AD_TYPE_LABELS={"user":"AD user","group":"AD group","domain":"AD domain"}
AD_PATH_KINDS=("member_of","admin_to","has_session","controls","logs_in_as")
AD_EDGES_MAX=20000
AD_FOLD_MEMBERS=40
SEVERITIES=("critical","high","medium","low","info")
SEVERITY_ALIASES={"informational":"info","information":"info","none":"info","crit":"critical","med":"medium","moderate":"medium"}
OPEN_STATUSES=("open","open|filtered","unknown")
CLUSTER_MODES=("auto","on","off")
CLUSTER_THRESHOLD=600
MAX_NODES=2000
LABEL_MAX=120
SUB_MAX=200
LIST_MAX=20
SERVICE_SUMMARY_MAX=40
SEGMENTS_MAX=500
EXPAND_MAX=50
PATHS_MAX=20
PATHS_DEFAULT=5
ENDPOINT_MAX=300
LAYOUT_NAME="graph_layouts.json"
LAYOUT_VERSION=1
LAYOUT_KEYS_MAX=200
LAYOUT_PINS_MAX=2000
LAYOUT_COORDINATE_MAX=1000000
EXPORT_BYTES_MAX=20*1024*1024
OWNED_WORDS=("owned","anything we own","anything","")
COMPROMISED="compromised"
LOOT_KIND_LABELS={"password":"Password","hash":"Hash","token":"Token","key":"Key","username":"Username","other":"Other"}
_HOSTNAME_RX=re.compile(r"^(?=.{1,253}$)[a-z0-9_](?:[a-z0-9_-]{0,62})(?:\.[a-z0-9_](?:[a-z0-9_-]{0,62}))*$")
_SPLIT_RX=re.compile(r"[\s,;]+")
_KIND_ORDER={kind:index for index,kind in enumerate(("cluster",)+NODE_KINDS)}
_SEVERITY_RANK={severity:index for index,severity in enumerate(SEVERITIES)}
_NODE_ID_RX=re.compile(r"^[hscfgdkp]:[^\s]{1,400}$")
def _now():return datetime.now(timezone.utc).isoformat()
def _text(value,limit=LABEL_MAX):return " ".join(str(value if value is not None else "").split())[:limit]
@contextmanager
def _db():
    with common_db.connection(common_db.db_path(),timeout=5) as con:
        common_db.ensure_schema(con)
        yield con
def _entry_values(stored):
    items=stored if isinstance(stored,list) else [stored] if isinstance(stored,dict) else []
    out=[]
    for item in items:
        if not isinstance(item,dict) or item.get("masked"):continue
        value=item.get("value")
        if isinstance(value,bool) or not isinstance(value,(str,int,float)):continue
        text=str(value).strip()
        if text:out.append(text)
    return out
def _first(stored):
    values=_entry_values(stored)
    return values[0] if values else ""
def _fields(record):return record.get("fields") if isinstance(record,dict) and isinstance(record.get("fields"),dict) else {}
def _records(profile,section):
    records=(profile.get("records") or {}).get(section) if isinstance(profile.get("records"),dict) else None
    return [record for record in records if isinstance(record,dict) and isinstance(record.get("id"),str) and record.get("id")] if isinstance(records,list) else []
def _ip(text):
    try:return str(ipaddress.ip_address(str(text or "").strip().strip("[]")))
    except ValueError:return ""
def _hostname(text):
    name=str(text or "").strip().lower().rstrip(".")
    return name if name and not _ip(name) and _HOSTNAME_RX.match(name) else ""
def host_token(text):
    raw=str(text or "").strip()
    if not raw:return ""
    if "://" in raw:
        try:raw=urlsplit(raw).hostname or ""
        except ValueError:raw=""
    else:
        raw=raw.split("/")[0]
        if _ip(raw):return "ip:"+_ip(raw)
        if raw.startswith("[") and "]" in raw:raw=raw[1:raw.index("]")]
        elif raw.count(":")==1:raw=raw.split(":")[0]
    if _ip(raw):return "ip:"+_ip(raw)
    name=_hostname(raw)
    return "name:"+name if name else ""
def _tokens_of(*texts):
    keys=[]
    for text in texts:
        whole=host_token(text)
        candidates=[whole] if whole else [host_token(part) for part in _SPLIT_RX.split(str(text or "")) if part]
        for key in candidates:
            if key and key not in keys:keys.append(key)
    return keys
def severity_of(value):
    text=str(value or "").strip().lower()
    text=SEVERITY_ALIASES.get(text,text)
    return text if text in _SEVERITY_RANK else "info"
def _worse(first,second):
    if not first:return second
    if not second:return first
    return first if _SEVERITY_RANK[first]<=_SEVERITY_RANK[second] else second
class _HostIndex:
    def __init__(self):
        self.seeds=[];self.parent=[];self.owner={}
    def add(self,keys,**info):
        index=len(self.seeds)
        seed={"keys":list(keys),"label":"","ips":[],"names":[],"os":"","status":"","profiles":{},"record":None,"owned":False,"segments":[]}
        seed.update(info)
        self.seeds.append(seed);self.parent.append(index)
        for key in seed["keys"]:
            if key in self.owner:self.union(self.owner[key],index)
            else:self.owner[key]=index
        return index
    def find(self,index):
        while self.parent[index]!=index:
            self.parent[index]=self.parent[self.parent[index]]
            index=self.parent[index]
        return index
    def union(self,first,second):
        a,b=self.find(first),self.find(second)
        if a!=b:self.parent[max(a,b)]=min(a,b)
    def lookup(self,keys):
        for key in keys:
            if key in self.owner:return self.find(self.owner[key])
        return None
def _record_host_keys(fields,title):
    ips=[_ip(value) for name in ("ipv4_addresses","ipv6_addresses") for value in _entry_values(fields.get(name))]
    ips=[ip for ip in ips if ip]
    names=[_hostname(value) for value in _entry_values(fields.get("hostnames"))]
    names=[name for name in names if name]
    if _hostname(title) and _hostname(title) not in names:names.append(_hostname(title))
    if _ip(title) and _ip(title) not in ips:ips.append(_ip(title))
    return ips,names
def _profile_host_keys(profile,name):
    fields=profile.get("fields") if isinstance(profile.get("fields"),dict) else {}
    ips=[_ip(value) for path in ("network.ipv4_addresses","network.ipv6_addresses") for value in _entry_values(fields.get(path))]
    ips=[ip for ip in ips if ip]
    names=[_hostname(value) for value in _entry_values(fields.get("network.hostnames"))]
    names=[item for item in names if item]
    if _hostname(name) and _hostname(name) not in names:names.append(_hostname(name))
    if _ip(name) and _ip(name) not in ips:ips.append(_ip(name))
    return ips,names
def _keys(ips,names):return ["ip:"+ip for ip in ips]+["name:"+name for name in names]
def workspace_ids():
    try:return [_text(item.get("id"),64) for item in _workspaces.list_profiles() if isinstance(item,dict) and _text(item.get("id"),64)]
    except Exception:return []
def _profile_rows(workspace_id):
    data=_doc_store.read_json(_workspaces.profile_targets_json_path(workspace_id),[])
    return [row for row in data if isinstance(row,dict) and _text(row.get("id"),64)] if isinstance(data,list) else []
def normalize_scope(scope):
    scope=scope if isinstance(scope,dict) else {}
    project_uid=_text(scope.get("project_uid"),64)
    workspace_id=_text(scope.get("workspace_id"),64)
    project=None
    if project_uid:
        from Cores.Services.projects import store as _project_store
        project=_project_store.by_uid(project_uid)
        if project is None:raise ValueError("That project does not exist.")
        if workspace_id and workspace_id!=project["workspace_id"]:raise ValueError("That project is in another workspace.")
        workspace_id=project["workspace_id"]
    if not workspace_id:workspace_id=_text(_workspaces.active_profile_id(),64)
    if workspace_id not in workspace_ids():raise ValueError("That workspace does not exist.")
    raw_kinds=scope.get("kinds")
    kinds=[kind for kind in NODE_KINDS if kind in raw_kinds] if isinstance(raw_kinds,(list,tuple)) else list(NODE_KINDS)
    collapse=scope.get("collapse",True)
    if isinstance(collapse,(list,tuple)):collapse_services="services" in collapse
    elif isinstance(collapse,dict):collapse_services=bool(collapse.get("services",True))
    else:collapse_services=bool(collapse)
    cluster=_text(scope.get("cluster") or "auto",10).lower()
    if cluster not in CLUSTER_MODES:cluster="auto"
    expand=[_text(item,64) for item in scope.get("expand") or [] if _text(item,64)][:EXPAND_MAX] if isinstance(scope.get("expand"),(list,tuple)) else []
    return {"workspace_id":workspace_id,"project_uid":project["uid"] if project else "","project_id":project["id"] if project else None,"project_name":project["name"] if project else "","target_id":_text(scope.get("target_id"),64),"kinds":kinds,"collapse_services":collapse_services,"cluster":cluster,"expand":expand}
def _project_refs(project_id,kind):
    if project_id is None:return None
    from Cores.Services.projects import store as _project_store
    return [_text(link.get("ref"),200) for link in _project_store.links(project_id,kind) or [] if isinstance(link,dict) and _text(link.get("ref"),200)]
def _loot_rows(workspace_id):
    with _db() as con:rows=con.execute("SELECT id,target_id,kind,username,hash_type,verified FROM TargetLoot WHERE profile_id=? ORDER BY id",(workspace_id,)).fetchall()
    return [{"id":int(row[0]),"target_id":_text(row[1],64),"kind":_text(row[2],20),"username":_text(row[3],LABEL_MAX),"hash_type":_text(row[4],LABEL_MAX),"verified":bool(row[5])} for row in rows]
def _check_rows(workspace_id):
    try:
        from Cores.Services import loot_checks as _loot_checks
        rows=_loot_checks.for_graph(workspace_id,None)
    except Exception:return []
    out=[]
    for row in rows if isinstance(rows,list) else []:
        if not isinstance(row,dict):continue
        try:loot_id=int(row.get("loot_id"))
        except (TypeError,ValueError):continue
        try:port=int(row.get("port")) if row.get("port") not in (None,"") else None
        except (TypeError,ValueError):port=None
        out.append({"loot_id":loot_id,"host":_text(row.get("host"),300),"target_id":_text(row.get("target_id"),64),"host_record_id":_text(row.get("host_record_id"),64),"service":_text(row.get("service"),60),"port":port,"admin":bool(row.get("admin")) or _text(row.get("result"),20).lower()=="admin"})
    return out
def _report_findings(workspace_id,report_uids):
    with _db() as con:
        if report_uids is None:
            reports=con.execute("SELECT id,title FROM Reports WHERE (archived_at IS NULL OR archived_at='') AND (profile_id=? OR id IN (SELECT report_id FROM ReportTargets WHERE profile_id=?)) ORDER BY id",(workspace_id,workspace_id)).fetchall()
        elif report_uids:
            marks=",".join("?"*len(report_uids))
            reports=con.execute(f"SELECT id,title FROM Reports WHERE uid IN ({marks}) ORDER BY id",list(report_uids)).fetchall()
        else:reports=[]
        titles={int(row[0]):_text(row[1]) or "Untitled report" for row in reports}
        if not titles:return []
        marks=",".join("?"*len(titles))
        rows=con.execute(f"SELECT id,report_id,title,severity,status,data FROM ReportFindings WHERE report_id IN ({marks}) ORDER BY report_id,position,id",list(titles)).fetchall()
    out=[]
    for row in rows:
        try:data=json.loads(row[5] or "{}")
        except (TypeError,ValueError):data={}
        affected=data.get("affected") if isinstance(data,dict) and isinstance(data.get("affected"),list) else []
        out.append({"id":int(row[0]),"report_id":int(row[1]),"report_title":titles.get(int(row[1]),""),"title":_text(row[2]) or "Untitled finding","severity":severity_of(row[3]),"status":_text(row[4],40),"affected":[item for item in affected if isinstance(item,dict)][:500]})
    return out
class Graph:
    def __init__(self,scope):
        self.scope=scope;self.nodes={};self.edges={};self.owned=set();self.keys={};self.warnings=[]
    def node(self,node_id,kind,label,**extra):
        if node_id not in self.nodes:self.nodes[node_id]=dict({"id":node_id,"kind":kind,"label":_text(label) or node_id},**extra)
        return self.nodes[node_id]
    def edge(self,source,target,kind,**extra):
        if source not in self.nodes or target not in self.nodes or source==target:return None
        key=(source,target,kind)
        found=self.edges.get(key)
        if found is None:
            found=self.edges[key]=dict({"id":kind+"|"+source+"|"+target,"source":source,"target":target,"kind":kind},**extra)
        else:
            if extra.get("admin"):found["admin"]=True
            for service in extra.get("services") or []:
                if service not in found.setdefault("services",[]) and len(found["services"])<LIST_MAX:found["services"].append(service)
        return found
def _host_label(seeds):
    for seed in seeds:
        if seed["label"]:return seed["label"]
    for seed in seeds:
        if seed["names"]:return seed["names"][0]
    for seed in seeds:
        if seed["ips"]:return seed["ips"][0]
    return "Host"
def _merge_list(target,values,limit=LIST_MAX):
    for value in values:
        if value and value not in target and len(target)<limit:target.append(value)
def _service_label(port):
    text="%s/%s"%(port["port"],port["protocol"])
    return text+(" "+port["service"] if port["service"] else "")
def _clean_port(raw):
    if not isinstance(raw,dict):return None
    try:number=int(raw.get("port"))
    except (TypeError,ValueError):return None
    if isinstance(raw.get("port"),bool) or not 0<=number<=65535:return None
    status=_text(raw.get("status") or "open",20).lower()
    if status not in OPEN_STATUSES:return None
    return {"port":number,"protocol":_text(raw.get("protocol") or "tcp",8).lower(),"service":_text(raw.get("service"),60),"product":_text(raw.get("product"),LABEL_MAX),"version":_text(raw.get("version"),LABEL_MAX),"status":status,"stale":bool(raw.get("stale")),"host_id":_text(raw.get("host_id"),64),"host_address":_text(raw.get("host_address"),300)}
def assemble(scope):
    scope=normalize_scope(scope)
    graph=Graph(scope)
    workspace_id=scope["workspace_id"]
    project_targets=_project_refs(scope["project_id"],"target")
    wanted=set(project_targets) if project_targets is not None else None
    rows=[row for row in _profile_rows(workspace_id) if (wanted is None and not _text(row.get("archived_at"),40)) or (wanted is not None and _text(row.get("id"),64) in wanted)]
    names={_text(row.get("id"),64):_text(row.get("name")) or "Profile" for row in rows}
    index=_HostIndex()
    record_seed={};default_seed={};profile_findings=[];segment_rows=[];domain_rows=[];port_rows=[];directory_rows=[];computer_seed={}
    for row in rows:
        target_id=_text(row.get("id"),64);profile=row.get("profile") if isinstance(row.get("profile"),dict) else {}
        kind=_text(row.get("kind"),40).lower();compromised=_text(row.get("engagement_status"),40).lower()==COMPROMISED
        own=[]
        if kind=="host":
            ips,host_names=_profile_host_keys(profile,names[target_id])
            seed=index.add(_keys(ips,host_names) or ["prof:"+target_id],label=names[target_id],ips=ips,names=host_names,profiles={target_id:names[target_id]},record={"kind":"target","id":target_id})
            own.append(seed)
        for record in _records(profile,"hosts"):
            fields=_fields(record);title=_first(fields.get("host_name"))
            ips,host_names=_record_host_keys(fields,title)
            seed=index.add(_keys(ips,host_names) or ["rec:%s:%s"%(target_id,record["id"])],label=_text(title),ips=ips,names=host_names,os=_text(" ".join(part for part in (_first(fields.get("operating_system")),_first(fields.get("os_version"))) if part)),status=_text(_first(fields.get("host_status")),40),profiles={target_id:names[target_id]},record={"kind":"record","target_id":target_id,"section":"hosts","record_id":record["id"]},segments=[(target_id,value) for value in _entry_values(fields.get("segment"))])
            record_seed[(target_id,record["id"])]=seed;own.append(seed)
        if kind=="host" or len(own)==1:default_seed[target_id]=own[0]
        for record in _records(profile,"ad_computers"):
            fields=_fields(record);title=_first(fields.get("computer_name"));fqdn=_hostname(title)
            computer_seed[(target_id,record["id"])]=index.add(["name:"+fqdn] if fqdn else ["adc:%s:%s"%(target_id,record["id"])],label=_text(title.split(".")[0] if fqdn else title),names=[fqdn] if fqdn else [],os=_text(_first(fields.get("operating_system"))),profiles={target_id:names[target_id]},record={"kind":"record","target_id":target_id,"section":"ad_computers","record_id":record["id"]})
            directory_rows.append((target_id,"ad_computers",record))
        for section in AD_SECTIONS:
            for record in _records(profile,section):directory_rows.append((target_id,section,record))
        if compromised and target_id in default_seed:index.seeds[default_seed[target_id]]["owned"]=True
        for raw in profile.get("ports") if isinstance(profile.get("ports"),list) else []:
            port=_clean_port(raw)
            if port is None:continue
            if port["host_id"] and (target_id,port["host_id"]) in record_seed:seed=record_seed[(target_id,port["host_id"])]
            elif port["host_address"] and _tokens_of(port["host_address"]):
                keys=_tokens_of(port["host_address"])
                seed=index.add(keys,ips=[key[3:] for key in keys if key.startswith("ip:")],names=[key[5:] for key in keys if key.startswith("name:")],profiles={target_id:names[target_id]})
            elif target_id in default_seed:seed=default_seed[target_id]
            else:continue
            port_rows.append((seed,port))
        for record in _records(profile,"findings"):profile_findings.append((target_id,record))
        for record in _records(profile,"segments"):segment_rows.append((target_id,record))
        for record in _records(profile,"domains"):domain_rows.append((target_id,record))
    loot=_loot_rows(workspace_id)
    loot_by_id={item["id"]:item for item in loot}
    checks=[]
    for check in _check_rows(workspace_id):
        if check["loot_id"] not in loot_by_id:continue
        seed=record_seed.get((check["target_id"],check["host_record_id"])) if check["host_record_id"] else None
        if seed is None:
            keys=_tokens_of(check["host"])
            seed=index.lookup(keys)
            if seed is None:
                if not keys or (wanted is not None and check["target_id"] not in wanted):continue
                seed=index.add(keys,ips=[key[3:] for key in keys if key.startswith("ip:")],names=[key[5:] for key in keys if key.startswith("name:")])
        checks.append((seed,check))
    groups={}
    for seed_index in range(len(index.seeds)):groups.setdefault(index.find(seed_index),[]).append(seed_index)
    host_of={}
    for root,members in groups.items():
        seeds=[index.seeds[member] for member in members]
        keys=sorted({key for seed in seeds for key in seed["keys"]},key=lambda key:(0 if key.startswith("ip:") else 1 if key.startswith("name:") else 2,key))
        node_id="h:"+keys[0]
        ips=[];host_names=[];profiles={};segments=[]
        for seed in seeds:
            _merge_list(ips,seed["ips"]);_merge_list(host_names,seed["names"])
            for profile_id,profile_name in seed["profiles"].items():profiles.setdefault(profile_id,profile_name)
            segments.extend(seed["segments"])
        record=next((seed["record"] for seed in seeds if seed["record"]),None)
        os_text=next((seed["os"] for seed in seeds if seed["os"]),"")
        status=next((seed["status"] for seed in seeds if seed["status"]),"")
        label=_host_label(seeds)
        sub=", ".join(item for item in ips[:3]+([host_names[0]] if host_names and host_names[0]!=label.lower() else []) if item and item!=label)
        node=graph.node(node_id,"host",label,sub=_text(sub,SUB_MAX),ips=ips,names=host_names,os=os_text,status=status,profiles=[{"id":key,"name":value} for key,value in list(profiles.items())[:LIST_MAX]],ref=record or ({"kind":"target","id":next(iter(profiles))} if profiles else None),owned=any(seed["owned"] for seed in seeds),admin=False,service_count=0,services=[],finding_count=0,severity="",segment_refs=segments)
        for member in members:host_of[member]=node_id
        for key in keys:graph.keys.setdefault(key,node_id)
    services={}
    for seed,port in port_rows:
        host_id=host_of[seed]
        entry=services.setdefault(host_id,{})
        key=(port["port"],port["protocol"])
        if key not in entry:entry[key]=port
        elif not entry[key]["service"] and port["service"]:entry[key]=port
    for host_id in sorted(services):
        host=graph.nodes[host_id]
        ordered=[services[host_id][key] for key in sorted(services[host_id])]
        host["service_count"]=len(ordered)
        host["services"]=[{"port":port["port"],"protocol":port["protocol"],"service":port["service"],"product":_text(" ".join(part for part in (port["product"],port["version"]) if part)),"status":port["status"],"stale":port["stale"]} for port in ordered[:SERVICE_SUMMARY_MAX]]
        for port in ordered:
            service_id="s:%s:%s/%s"%(host_id[2:],port["port"],port["protocol"])
            graph.node(service_id,"service",_service_label(port),sub=_text(" ".join(part for part in (port["product"],port["version"]) if part),SUB_MAX),host=host_id,port=port["port"],protocol=port["protocol"],status=port["status"],stale=port["stale"])
            graph.edge(host_id,service_id,"has_service")
    used_loot=set()
    for seed,check in checks:used_loot.add(check["loot_id"])
    for item in loot:
        if wanted is not None and item["target_id"] not in wanted and item["id"] not in used_loot:continue
        kind_label=LOOT_KIND_LABELS.get(item["kind"],item["kind"].title() or "Credential")
        sub=", ".join(part for part in (kind_label,item["hash_type"]) if part)
        graph.node("c:%d"%item["id"],"credential",item["username"] or "(no user)",sub=_text(sub,SUB_MAX),username=item["username"],loot_kind=item["kind"],kind_label=kind_label,hash_type=item["hash_type"],verified=item["verified"],profile=names.get(item["target_id"],""),target_id=item["target_id"],ref={"kind":"loot","id":item["id"]})
        if item["target_id"] in default_seed:graph.edge("c:%d"%item["id"],host_of[default_seed[item["target_id"]]],"found_on")
    for seed,check in checks:
        credential="c:%d"%check["loot_id"];host_id=host_of[seed]
        service=" ".join(part for part in (check["service"],str(check["port"]) if check["port"] is not None else "") if part)
        if graph.edge(credential,host_id,"works_on",admin=check["admin"],services=[service] if service else []) is not None and check["admin"]:
            graph.nodes[host_id]["admin"]=True;graph.nodes[host_id]["owned"]=True
    _directory(graph,directory_rows,{key:host_of[seed] for key,seed in computer_seed.items()},names)
    for target_id,record in profile_findings:
        fields=_fields(record);title=_first(fields.get("title")) or "Finding"
        node_id="f:p:%s:%s"%(target_id,record["id"])
        graph.node(node_id,"finding",title,sub=_text("Profile finding, "+names.get(target_id,""),SUB_MAX),severity=severity_of(_first(fields.get("severity"))),status=_text(_first(fields.get("status")),40),source="profile",ref={"kind":"record","target_id":target_id,"section":"findings","record_id":record["id"]})
        hosts=[record_seed[(target_id,value)] for value in _entry_values(fields.get("affected_hosts")) if (target_id,value) in record_seed]
        if not hosts and target_id in default_seed:hosts=[default_seed[target_id]]
        for seed in hosts:graph.edge(node_id,host_of[seed],"affects")
    for finding in _report_findings(workspace_id,_project_refs(scope["project_id"],"report")):
        node_id="f:r:%d"%finding["id"]
        graph.node(node_id,"finding",finding["title"],sub=_text("Report: "+finding["report_title"],SUB_MAX),severity=finding["severity"],status=finding["status"],source="report",ref={"kind":"finding","id":finding["id"],"report_id":finding["report_id"]})
        for affected in finding["affected"]:
            host_id=None
            for key in _tokens_of(affected.get("value"),affected.get("name")):
                if key in graph.keys:host_id=graph.keys[key];break
            if host_id is None and _text(affected.get("target_id"),64) in default_seed:host_id=host_of[default_seed[_text(affected.get("target_id"),64)]]
            if host_id:graph.edge(node_id,host_id,"affects")
    segment_ids={};networks=[]
    for target_id,record in segment_rows[:SEGMENTS_MAX]:
        fields=_fields(record);name=_first(fields.get("segment_name"))
        cidrs=[value for path in ("ipv4_cidrs","ipv6_cidrs") for value in _entry_values(fields.get(path))]
        key=name.lower() if name else ",".join(sorted(cidrs))
        if not key:continue
        node_id="g:"+re.sub(r"\s+","_",key)[:200]
        vlan=_first(fields.get("vlan_id"))
        node=graph.node(node_id,"segment",name or ", ".join(cidrs[:3]),sub=_text(", ".join(cidrs[:4])+(" VLAN "+vlan if vlan else ""),SUB_MAX),cidrs=[],ref={"kind":"record","target_id":target_id,"section":"segments","record_id":record["id"]})
        _merge_list(node["cidrs"],cidrs)
        segment_ids[(target_id,record["id"])]=node_id
        for cidr in cidrs:
            try:networks.append((ipaddress.ip_network(cidr,strict=False),node_id))
            except ValueError:continue
    domains={}
    for target_id,record in domain_rows:
        name=_hostname(_first(_fields(record).get("domain_name")))
        if not name or name in domains:continue
        domains[name]="d:"+name
        graph.node("d:"+name,"domain",name,sub=_text("Domain, "+names.get(target_id,""),SUB_MAX),ref={"kind":"record","target_id":target_id,"section":"domains","record_id":record["id"]})
    for node_id in sorted(node_id for node_id,node in graph.nodes.items() if node["kind"]=="host"):
        host=graph.nodes[node_id]
        for reference in host.pop("segment_refs",[]):
            if tuple(reference) in segment_ids:graph.edge(node_id,segment_ids[tuple(reference)],"in_segment")
        for text in host["ips"]:
            address=ipaddress.ip_address(text)
            for network,segment_id in networks:
                if address.version==network.version and address in network:graph.edge(node_id,segment_id,"in_segment")
        for name in host["names"]:
            parts=name.split(".")
            for start in range(1,max(1,len(parts)-1)):
                suffix=".".join(parts[start:])
                if suffix in domains:graph.edge(node_id,domains[suffix],"in_domain")
            if name in domains and len(parts)>1:graph.edge(node_id,domains[name],"in_domain")
    for edge in graph.edges.values():
        if edge["kind"]=="affects":
            host=graph.nodes[edge["target"]];finding=graph.nodes[edge["source"]]
            host["finding_count"]+=1;host["severity"]=_worse(host["severity"],finding["severity"])
    graph.owned={node_id for node_id,node in graph.nodes.items() if node["kind"]=="host" and node.get("owned")}
    return graph
def _account_parts(text):
    name=str(text or "").strip().split(" ")[0].lower()
    domain=""
    if "\\" in name:domain,_slash,name=name.rpartition("\\")
    if "@" in name:name,_at,domain=name.partition("@")
    return name,domain
def _same_domain(wanted,domain):return not wanted or not domain or wanted==domain or wanted==domain.split(".")[0] or domain==wanted.split(".")[0]
def _ad_edge(graph,source,target,kind,right=""):
    if graph.ad_edges>=AD_EDGES_MAX:
        graph.ad_dropped+=1;return None
    found=graph.edge(source,target,kind)
    if found is None:return None
    if (source,target,kind) not in graph.ad_seen:
        graph.ad_seen.add((source,target,kind));graph.ad_edges+=1
    if right:
        rights=found.setdefault("rights",[])
        if right not in rights and len(rights)<LIST_MAX:rights.append(right)
    return found
def _directory(graph,rows,computer_hosts,names):
    graph.ad_edges=0;graph.ad_dropped=0;graph.ad_seen=set()
    lookup={};placed=[]
    for target_id,section,record in rows:
        fields=_fields(record)
        if section=="ad_computers":
            node_id=computer_hosts.get((target_id,record["id"]))
            if not node_id:continue
            graph.nodes[node_id]["ad_computer"]=True
            title=_first(fields.get("computer_name"))
        else:
            title_field,sid_field,ad_type=AD_SECTIONS[section]
            title=_first(fields.get(title_field));sid=_first(fields.get(sid_field))
            if not title and not sid:continue
            key=(sid or title).lower()
            node_id="p:"+re.sub(r"\s+","_",key)[:300]
            flags=[AD_TYPE_LABELS[ad_type]]
            if _first(fields.get("enabled"))=="No":flags.append("disabled")
            if _first(fields.get("high_value"))=="Yes" or _first(fields.get("admin_count"))=="Yes":flags.append("high value" if ad_type=="group" else "admin count")
            if _first(fields.get("has_spn"))=="Yes":flags.append("has SPN")
            if _first(fields.get("dont_require_preauth"))=="Yes":flags.append("no pre-auth")
            graph.node(node_id,"principal",title or sid,sub=_text(", ".join(flags),SUB_MAX),ad_type=ad_type,sid=sid,account=_text(_first(fields.get("sam_account_name")),LABEL_MAX),profile=names.get(target_id,""),target_id=target_id,ref={"kind":"record","target_id":target_id,"section":section,"record_id":record["id"]})
            if sid:lookup.setdefault(sid.upper(),node_id)
        if title:lookup.setdefault(title.upper(),node_id)
        placed.append((node_id,section,fields))
    def find(text):return lookup.get(_text(text,LABEL_MAX).upper())
    for node_id,section,fields in placed:
        if section=="ad_groups":
            for member in _entry_values(fields.get("members")):
                source=find(member)
                if source:_ad_edge(graph,source,node_id,"member_of")
        if section=="ad_users":
            group=find(_first(fields.get("primary_group")))
            if group:_ad_edge(graph,node_id,group,"member_of")
        if section=="ad_computers":
            for admin in _entry_values(fields.get("local_admins")):
                source=find(admin)
                if source:_ad_edge(graph,source,node_id,"admin_to")
            for user in _entry_values(fields.get("sessions")):
                target=find(user)
                if target:_ad_edge(graph,node_id,target,"has_session")
        for value in _entry_values(fields.get("control_from")):
            right,_colon,principal=value.partition(":")
            source=find(principal.strip())
            if source and right.strip():_ad_edge(graph,source,node_id,"controls",_text(right,60))
    accounts={}
    for node_id,node in graph.nodes.items():
        if node["kind"]=="principal" and node.get("ad_type")=="user":
            name,domain=_account_parts(node["label"])
            for key in {name,_account_parts(node.get("account"))[0]}:
                if key:accounts.setdefault(key,[]).append((node_id,domain))
    for node_id,node in list(graph.nodes.items()):
        if node["kind"]!="credential":continue
        name,domain=_account_parts(node.get("username"))
        for user_id,user_domain in accounts.get(name,[]):
            if _same_domain(domain,user_domain):_ad_edge(graph,node_id,user_id,"logs_in_as")
    if graph.ad_dropped:graph.warnings.append("More than %d directory links: %d were left out."%(AD_EDGES_MAX,graph.ad_dropped))
def _fold_groups(nodes,edges):
    members={}
    for edge in edges:
        if edge["kind"]=="member_of":members[edge["target"]]=members.get(edge["target"],0)+1
    folded={node_id for node_id,count in members.items() if count>AD_FOLD_MEMBERS}
    if not folded:return nodes,edges
    for node in nodes:
        if node["id"] in folded:node["folded_members"]=members[node["id"]];node["sub"]=_text((node.get("sub") or "")+", %d members folded"%members[node["id"]],SUB_MAX)
    return nodes,[edge for edge in edges if not (edge["kind"]=="member_of" and edge["target"] in folded)]
def _cluster(nodes,edges,expand):
    groups={}
    for node in nodes:
        if node["kind"]!="host":continue
        first=next((ip for ip in node["ips"] if ":" not in ip),"")
        if not first:continue
        network=str(ipaddress.ip_network(first+"/24",strict=False))
        if network in expand or "k:"+network in expand:continue
        groups.setdefault(network,[]).append(node)
    member_of={}
    clusters=[]
    for network in sorted(groups,key=lambda text:ipaddress.ip_network(text)):
        members=groups[network]
        if len(members)<2:continue
        cluster_id="k:"+network
        severity=""
        for member in members:
            member_of[member["id"]]=cluster_id;severity=_worse(severity,member.get("severity") or "")
        clusters.append({"id":cluster_id,"kind":"cluster","label":network,"sub":"%d hosts"%len(members),"count":len(members),"members":[member["id"] for member in members],"owned":any(member.get("owned") for member in members),"owned_count":sum(1 for member in members if member.get("owned")),"severity":severity,"service_count":sum(int(member.get("service_count") or 0) for member in members),"finding_count":sum(int(member.get("finding_count") or 0) for member in members)})
    if not clusters:return nodes,edges,False
    hidden={node["id"] for node in nodes if node["kind"]=="service" and node.get("host") in member_of}
    kept=[node for node in nodes if node["id"] not in member_of and node["id"] not in hidden]
    merged={}
    for edge in edges:
        if edge["source"] in hidden or edge["target"] in hidden:continue
        source=member_of.get(edge["source"],edge["source"]);target=member_of.get(edge["target"],edge["target"])
        if source==target:continue
        key=(source,target,edge["kind"])
        if key in merged:
            merged[key]["count"]=merged[key].get("count",1)+1
            if edge.get("admin"):merged[key]["admin"]=True
            continue
        item=dict(edge,source=source,target=target)
        if source!=edge["source"] or target!=edge["target"]:item["id"]=edge["kind"]+"|"+source+"|"+target
        merged[key]=item
    return clusters+kept,list(merged.values()),True
def _priority(node,degree):
    kind=node["kind"]
    if kind in ("host","cluster"):
        if node.get("owned"):return 0
        return 1 if node.get("finding_count") else 4
    if kind=="credential":return 2 if degree.get(node["id"]) else 6
    if kind=="principal":return 3 if degree.get(node["id"]) else 6
    if kind=="finding":return 3
    if kind in ("segment","domain"):return 5
    return 7
def _of_target(node,target_id):
    reference=node.get("ref") if isinstance(node.get("ref"),dict) else {}
    if node.get("target_id")==target_id or reference.get("target_id")==target_id:return True
    if reference.get("kind")=="target" and reference.get("id")==target_id:return True
    return any(profile.get("id")==target_id for profile in node.get("profiles") or [])
def focus_target(nodes,edges,target_id):
    seeds={node["id"] for node in nodes if _of_target(node,target_id)}
    keep=set(seeds)
    for edge in edges:
        if edge["source"] in seeds:keep.add(edge["target"])
        if edge["target"] in seeds:keep.add(edge["source"])
    return [node for node in nodes if node["id"] in keep],[edge for edge in edges if edge["source"] in keep and edge["target"] in keep]
def view(graph):
    scope=graph.scope
    nodes=sorted((dict(node) for node in graph.nodes.values()),key=lambda node:(_KIND_ORDER.get(node["kind"],9),node["id"]))
    edges=sorted((dict(edge) for edge in graph.edges.values()),key=lambda edge:edge["id"])
    owned=sorted(graph.owned)
    if scope.get("target_id"):
        nodes,edges=focus_target(nodes,edges,scope["target_id"])
        shown={node["id"] for node in nodes}
        owned=[node_id for node_id in owned if node_id in shown]
    if scope["collapse_services"]:
        nodes=[node for node in nodes if node["kind"]!="service"]
        edges=[edge for edge in edges if edge["kind"]!="has_service"]
    allowed=set(scope["kinds"])
    nodes=[node for node in nodes if node["kind"] in allowed]
    present={node["id"] for node in nodes}
    edges=[edge for edge in edges if edge["source"] in present and edge["target"] in present]
    nodes,edges=_fold_groups(nodes,edges)
    clustered=False
    if scope["cluster"]=="on" or (scope["cluster"]=="auto" and len(nodes)>CLUSTER_THRESHOLD):
        nodes,edges,clustered=_cluster(nodes,edges,set(scope["expand"]))
    total={kind:0 for kind in ("cluster",)+NODE_KINDS}
    for node in nodes:total[node["kind"]]=total.get(node["kind"],0)+1
    dropped={}
    if len(nodes)>MAX_NODES:
        degree={}
        for edge in edges:
            degree[edge["source"]]=degree.get(edge["source"],0)+1;degree[edge["target"]]=degree.get(edge["target"],0)+1
        ranked=sorted(enumerate(nodes),key=lambda pair:(_priority(pair[1],degree),pair[0]))
        keep={pair[0] for pair in ranked[:MAX_NODES]}
        for position,node in enumerate(nodes):
            if position not in keep:dropped[node["kind"]]=dropped.get(node["kind"],0)+1
        nodes=[node for position,node in enumerate(nodes) if position in keep]
        present={node["id"] for node in nodes}
        edges=[edge for edge in edges if edge["source"] in present and edge["target"] in present]
    counts={kind:0 for kind in ("cluster",)+NODE_KINDS}
    for node in nodes:counts[node["kind"]]=counts.get(node["kind"],0)+1
    return {"scope":{"workspace_id":scope["workspace_id"],"project_uid":scope["project_uid"],"project_name":scope["project_name"],"target_id":scope.get("target_id",""),"kinds":scope["kinds"],"collapse_services":scope["collapse_services"],"cluster":scope["cluster"],"expand":scope["expand"]},"nodes":nodes,"edges":edges,"counts":counts,"totals":total,"owned":owned,"clustered":clustered,"truncated":bool(dropped),"dropped":dropped,"limits":{"cluster_threshold":CLUSTER_THRESHOLD,"max_nodes":MAX_NODES},"built_at":_now()}
def build(scope=None):return view(assemble(scope))
def _adjacency(graph):
    adjacency={}
    for edge in graph.edges.values():
        if edge["kind"]=="found_on":adjacency.setdefault(edge["target"],[]).append((edge["source"],{"kind":"found_on","from":edge["target"],"to":edge["source"],"credential":edge["source"],"host":edge["target"],"admin":False,"services":[]}))
        elif edge["kind"]=="works_on":adjacency.setdefault(edge["source"],[]).append((edge["target"],{"kind":"works_on","from":edge["source"],"to":edge["target"],"credential":edge["source"],"host":edge["target"],"admin":bool(edge.get("admin")),"services":list(edge.get("services") or [])}))
        elif edge["kind"] in AD_PATH_KINDS:adjacency.setdefault(edge["source"],[]).append((edge["target"],{"kind":edge["kind"],"from":edge["source"],"to":edge["target"],"admin":edge["kind"]=="admin_to","services":[],"rights":list(edge.get("rights") or [])}))
    for items in adjacency.values():items.sort(key=lambda pair:pair[0])
    return adjacency
def _resolve(graph,text,allow_owned):
    raw=_text(text,ENDPOINT_MAX)
    lowered=raw.lower()
    if allow_owned and lowered in OWNED_WORDS:
        return sorted(graph.owned),"Anything we own"
    if raw in graph.nodes and graph.nodes[raw]["kind"] in ("host","credential","principal"):return [raw],graph.nodes[raw]["label"]
    found=re.match(r"^(?:c|loot|cred|credential)[:#\s]*(\d+)$",lowered)
    if found and "c:"+found.group(1) in graph.nodes:return ["c:"+found.group(1)],graph.nodes["c:"+found.group(1)]["label"]
    for key in _tokens_of(raw):
        if key in graph.keys:return [graph.keys[key]],graph.nodes[graph.keys[key]]["label"]
    users=sorted(node_id for node_id,node in graph.nodes.items() if node["kind"]=="credential" and lowered and node.get("username","").lower()==lowered)
    if users:return users,raw
    principals=sorted(node_id for node_id,node in graph.nodes.items() if node["kind"]=="principal" and lowered and lowered in (node["label"].lower(),node["label"].lower().partition("@")[0],str(node.get("sid") or "").lower()))
    if principals:return principals[:ENDPOINT_MAX],graph.nodes[principals[0]]["label"] if len(principals)==1 else raw
    hosts=sorted(node_id for node_id,node in graph.nodes.items() if node["kind"]=="host" and node["label"].lower()==lowered)
    if hosts:return hosts[:1],graph.nodes[hosts[0]]["label"]
    raise ValueError("Nothing in the graph matches %s. Use a host IP or name, a credential as loot:<id>, a user name or a node id%s."%(raw or "an empty value"," or owned" if allow_owned else ""))
def _step_text(graph,step):
    first=graph.nodes[step["from"]]["label"];second=graph.nodes[step["to"]]["label"]
    if step["kind"]=="member_of":return "%s is a member of %s"%(first,second)
    if step["kind"]=="admin_to":return "%s is local admin on %s"%(first,second)
    if step["kind"]=="has_session":return "%s has a session of %s"%(first,second)
    if step["kind"]=="controls":return "%s has %s on %s"%(first,", ".join(step.get("rights") or ["rights"]),second)
    if step["kind"]=="logs_in_as":return "%s is the account %s"%(first,second)
    credential=graph.nodes[step["credential"]]["label"];host=graph.nodes[step["host"]]["label"]
    if step["kind"]=="found_on":return "%s found on %s"%(credential,host)
    text="%s works%s on %s"%(credential," as admin" if step["admin"] else "",host)
    return text+(" (%s)"%", ".join(step["services"][:4]) if step["services"] else "")
def find_paths(graph,start,end,max_paths=PATHS_DEFAULT):
    try:limit=max(1,min(PATHS_MAX,int(max_paths)))
    except (TypeError,ValueError):limit=PATHS_DEFAULT
    sources,start_label=_resolve(graph,start,True)
    if not sources:raise ValueError("Nothing is marked as owned yet: set a profile to Compromised or record an admin login in Loot checks.")
    targets,end_label=_resolve(graph,end,False)
    adjacency=_adjacency(graph)
    results=[]
    for target in targets:
        if target in sources:continue
        dist={source:0 for source in sources};predecessors={source:[] for source in sources}
        queue=deque(sorted(sources))
        while queue:
            current=queue.popleft()
            if target in dist and dist[current]>=dist[target]:continue
            for following,step in adjacency.get(current,()):
                if following not in dist:
                    dist[following]=dist[current]+1;predecessors[following]=[(current,step)];queue.append(following)
                elif dist[following]==dist[current]+1:predecessors[following].append((current,step))
        if target not in dist:continue
        stack=[(target,[])]
        while stack and len(results)<limit:
            current,tail=stack.pop()
            if dist[current]==0:
                steps=list(reversed(tail))
                results.append(steps);continue
            for previous,step in reversed(predecessors[current]):stack.append((previous,tail+[step]))
        if len(results)>=limit:break
    paths=[]
    for steps in results:
        rows=[dict(step,from_label=graph.nodes[step["from"]]["label"],to_label=graph.nodes[step["to"]]["label"],text=_step_text(graph,step)) for step in steps]
        paths.append({"length":len(rows),"nodes":[steps[0]["from"]]+[step["to"] for step in steps] if steps else [],"steps":rows,"text":"; ".join(row["text"] for row in rows)})
    paths.sort(key=lambda path:path["length"])
    if paths:message=""
    elif all(target in sources for target in targets):message="%s is already part of the start: %s."%(end_label,"it counts as owned" if _text(start,40).lower() in OWNED_WORDS else "pick another end")
    else:message="No path from %s to %s over credentials, logins and directory rights."%(start_label,end_label)
    return {"paths":paths,"start":{"ids":sources[:ENDPOINT_MAX],"label":start_label},"end":{"ids":targets[:ENDPOINT_MAX],"label":end_label},"reachable":bool(paths),"message":message}
def paths(scope,start,end,max_paths=PATHS_DEFAULT):
    graph=assemble(dict(scope if isinstance(scope,dict) else {},cluster="off"))
    return find_paths(graph,start,end,max_paths)
def _layout_path():return os.path.join(common_db.data_dir(),LAYOUT_NAME)
def layout_storable():return _doc_store.is_doc_path(_layout_path()) or not common_db.encryption_configured()
def layout_key(scope):
    scope=normalize_scope(scope)
    base="project:"+scope["project_uid"] if scope["project_uid"] else "workspace:"+scope["workspace_id"]
    return base+"|target:"+scope["target_id"] if scope["target_id"] else base
def _layout_doc():
    data=_doc_store.read_json(_layout_path(),{}) if layout_storable() else {}
    layouts=data.get("layouts") if isinstance(data,dict) and isinstance(data.get("layouts"),dict) else {}
    return {"version":LAYOUT_VERSION,"layouts":layouts}
def _clean_pins(pins):
    out={}
    for node_id,point in (pins.items() if isinstance(pins,dict) else []):
        node_id=str(node_id or "")
        if not _NODE_ID_RX.match(node_id) or not isinstance(point,(list,tuple)) or len(point)!=2:continue
        try:x,y=float(point[0]),float(point[1])
        except (TypeError,ValueError):continue
        if x!=x or y!=y or abs(x)>LAYOUT_COORDINATE_MAX or abs(y)>LAYOUT_COORDINATE_MAX:continue
        out[node_id]=[round(x,1),round(y,1)]
        if len(out)>=LAYOUT_PINS_MAX:break
    return out
def layout_get(scope):
    key=layout_key(scope)
    entry=_layout_doc()["layouts"].get(key)
    return {"key":key,"pins":_clean_pins(entry.get("pins")) if isinstance(entry,dict) else {},"storable":layout_storable()}
def layout_save(scope,pins):
    key=layout_key(scope)
    if not layout_storable():return {"key":key,"saved":False,"pins":_clean_pins(pins),"message":"Pinned positions stay for this session only until the graph layout store is available."}
    document=_layout_doc()
    clean=_clean_pins(pins)
    layouts=document["layouts"]
    if clean:layouts[key]={"pins":clean,"updated_at":_now()}
    else:layouts.pop(key,None)
    if len(layouts)>LAYOUT_KEYS_MAX:
        for old in sorted(layouts,key=lambda name:str((layouts[name] or {}).get("updated_at") or ""))[:len(layouts)-LAYOUT_KEYS_MAX]:layouts.pop(old,None)
    _doc_store.write_json(_layout_path(),document)
    return {"key":key,"saved":True,"pins":clean}
def export_bytes(fmt,data):
    fmt=_text(fmt,8).lower()
    text=str(data or "")
    if fmt=="svg":
        raw=text.encode("utf-8")
        if len(raw)>EXPORT_BYTES_MAX:raise ValueError("The picture is larger than 20 MB.")
        head=text.lstrip()[:200].lower()
        if not (head.startswith("<svg") or head.startswith("<?xml")):raise ValueError("That is not an SVG picture.")
        lowered=text.lower()
        if any(marker in lowered for marker in ("<script","javascript:","<foreignobject","onload=","onerror=","href=\"http","href='http")):raise ValueError("The SVG holds content that is not allowed in an export.")
        return raw
    if fmt=="png":
        import base64
        if text.startswith("data:"):
            head,_separator,text=text.partition(",")
            if ";base64" not in head:raise ValueError("The PNG data is not base64 encoded.")
        try:raw=base64.b64decode(text,validate=False)
        except Exception:raise ValueError("The PNG data could not be decoded.") from None
        if len(raw)>EXPORT_BYTES_MAX:raise ValueError("The picture is larger than 20 MB.")
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError("That is not a PNG picture.")
        return raw
    raise ValueError("Export as svg or png.")
