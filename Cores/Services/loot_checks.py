import html,ipaddress,re
from contextlib import contextmanager
from datetime import datetime,timezone
from Cores import common_db
from Cores import target_profiles as _profiles
from Cores.Services import loot_service as _loot
RESULTS=("success","admin","fail","locked","expired","disabled","error","unknown")
RESULT_LABELS={"success":"Works","admin":"Works as admin","fail":"Failed","locked":"Locked out","expired":"Expired","disabled":"Disabled","error":"Error","unknown":"Unknown"}
SUCCESS_RESULTS=frozenset(("success","admin"))
RESULT_PRIORITY={"admin":0,"success":1,"locked":2,"expired":3,"disabled":4,"fail":5,"error":6,"unknown":7}
SOURCES=("netexec","manual","chain","import")
RECORD_MANY_MAX=20000
HOST_MAX=255
SERVICE_MAX=40
NOTE_MAX=1000
IMPORT_ID_MAX=80
COLUMNS_MAX=600
CHECKS_PER_CELL=20
REPORT_LOOT_MAX=500
UNMATCHED_GROUP="Not matched to a profile"
TABLE_SQL=(
    "CREATE TABLE IF NOT EXISTS LootChecks(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,loot_id INTEGER NOT NULL,target_id TEXT NOT NULL DEFAULT '',host_record_id TEXT NOT NULL DEFAULT '',host TEXT NOT NULL,service TEXT NOT NULL DEFAULT '',port INTEGER,result TEXT NOT NULL,admin INTEGER NOT NULL DEFAULT 0,source TEXT NOT NULL DEFAULT '',import_id TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',checked_at TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(workspace_id,loot_id,host,service,port))",
    "CREATE INDEX IF NOT EXISTS idx_loot_checks_loot ON LootChecks(workspace_id,loot_id)",
    "CREATE INDEX IF NOT EXISTS idx_loot_checks_host ON LootChecks(workspace_id,host)",
)
COLUMNS=("id","workspace_id","loot_id","target_id","host_record_id","host","service","port","result","admin","source","import_id","note","checked_at","created_at")
_SELECT="SELECT "+",".join(COLUMNS)+" FROM LootChecks"
_HOST_RX=re.compile(r"^[a-z0-9._:%-]{1,255}$")
_SERVICE_RX=re.compile(r"^[a-z0-9._+/-]{0,40}$")
_HOST_FIELDS=("host_name","ipv4_addresses","ipv6_addresses","hostnames")
_VALUE_KEYS=frozenset(("ipv4","ipv6","ip","host","hostname","fqdn","rhost","rhosts","target","dc_ip"))
_LOOT_ROW_SQL="SELECT id,target_id,kind,username,hash_type,hashcat_mode,length(secret) FROM TargetLoot WHERE profile_id=?"
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _text(value,limit):return str(value if value is not None else "").strip()[:limit]
def ensure_table(cur):
    for sql in TABLE_SQL:cur.execute(sql)
@contextmanager
def _db():
    with common_db.connection(common_db.db_path(),timeout=5) as con:
        common_db.ensure_schema(con)
        ensure_table(con.cursor())
        yield con
def normalize_host(value,strict=True):
    host=str(value if value is not None else "").strip().lower()
    if host.startswith("[") and "]" in host:host=host[1:host.index("]")]
    host=host.rstrip(".")
    if _HOST_RX.match(host):return host
    if strict:raise ValueError("Enter a host as an IP address or a host name.")
    return ""
def _service(value):
    service=str(value if value is not None else "").strip().lower()
    if len(service)>SERVICE_MAX or not _SERVICE_RX.match(service):raise ValueError("The service is a short name like smb, winrm or ssh.")
    return service
def _port(value):
    if value in (None,""):return None
    if isinstance(value,bool):raise ValueError("The port is a number from 1 to 65535.")
    try:port=int(str(value).strip())
    except (TypeError,ValueError):raise ValueError("The port is a number from 1 to 65535.") from None
    if not 1<=port<=65535:raise ValueError("The port is a number from 1 to 65535.")
    return port
def _result(value):
    result=str(value if value is not None else "").strip().lower()
    if result not in RESULTS:raise ValueError("Unknown result. Use one of: "+", ".join(RESULTS)+".")
    return result
def _source(value):
    source=str(value if value is not None else "").strip().lower()
    if source not in SOURCES:raise ValueError("Unknown check source. Use one of: "+", ".join(SOURCES)+".")
    return source
def _truthy(value):return value in (True,1,"1","true","yes","on")
def _checked_at(value):
    text=str(value if value is not None else "").strip()
    if not text:return _now()
    try:stamp=datetime.fromisoformat(text.replace("Z","+00:00").replace("z","+00:00"))
    except ValueError:raise ValueError("The check date is not a valid date and time.") from None
    if stamp.tzinfo is None:stamp=stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).isoformat(timespec="seconds")
def _loot_id(value):
    if isinstance(value,bool):raise ValueError("Loot entry not found.")
    try:return int(value)
    except (TypeError,ValueError):raise ValueError("Loot entry not found.") from None
def clean_check(item):
    item=item if isinstance(item,dict) else {}
    result=_result(item.get("result"))
    admin=1 if result=="admin" or (result in SUCCESS_RESULTS and _truthy(item.get("admin"))) else 0
    return {"loot_id":_loot_id(item.get("loot_id")),"host":normalize_host(item.get("host")),"service":_service(item.get("service")),"port":_port(item.get("port")),"result":result,"admin":admin,"checked_at":_checked_at(item.get("checked_at")),"target_id":_text(item.get("target_id"),64),"host_record_id":_text(item.get("host_record_id"),64),"note":_text(item.get("note"),NOTE_MAX)}
def profile_rows(workspace_id):
    data=_profiles._read_json(_profiles.profile_targets_json_path(workspace_id),[])
    return [row for row in data if isinstance(row,dict) and row.get("id")] if isinstance(data,list) else []
def _entry_values(stored):
    for entry in stored if isinstance(stored,list) else [stored]:
        value=entry.get("value") if isinstance(entry,dict) else entry
        if isinstance(value,(str,int)) and not isinstance(value,bool):yield str(value)
def host_index(workspace_id):
    index={};names={}
    def put(value,priority,target_id,record_id=""):
        key=normalize_host(value,False)
        if key:index.setdefault(key,[]).append((priority,target_id,record_id))
    for row in profile_rows(workspace_id):
        target_id=str(row["id"]);names[target_id]=str(row.get("name") or "")
        profile=row.get("profile") if isinstance(row.get("profile"),dict) else {}
        records=profile.get("records") if isinstance(profile.get("records"),dict) else {}
        for record in records.get("hosts") or []:
            if not isinstance(record,dict):continue
            fields=record.get("fields") if isinstance(record.get("fields"),dict) else {}
            for field in _HOST_FIELDS:
                for value in _entry_values(fields.get(field)):put(value,0,target_id,str(record.get("id") or ""))
        fields=profile.get("fields") if isinstance(profile.get("fields"),dict) else {}
        for path,stored in fields.items():
            if str(path).rsplit(".",1)[-1] in _HOST_FIELDS:
                for value in _entry_values(stored):put(value,1,target_id)
        values=row.get("values") if isinstance(row.get("values"),dict) else {}
        for key,value in values.items():
            if str(key).strip().lower() in _VALUE_KEYS:
                for part in re.split(r"[\s,;]+",str(value or "")):put(part,2,target_id)
        put(row.get("name"),3,target_id)
    for key in index:index[key].sort(key=lambda entry:entry[0])
    return index,names
def match_host(index,names,host,target_id=""):
    entries=index.get(host) or []
    if target_id and target_id in names:
        record=next((entry[2] for entry in entries if entry[1]==target_id and entry[2]),"")
        return target_id,record
    if entries:return entries[0][1],entries[0][2]
    return "",""
def _workspace(workspace_id):return _loot._profile_id(workspace_id)
def _loot_owner(cur,loot_id):
    row=cur.execute("SELECT profile_id FROM TargetLoot WHERE id=?",(_loot_id(loot_id),)).fetchone()
    if not row:raise ValueError("Loot entry not found.")
    return str(row[0])
def _loot_ids_in(cur,workspace_id,ids):
    wanted=sorted({value for value in ids if isinstance(value,int)})
    found=set()
    for start in range(0,len(wanted),500):
        part=wanted[start:start+500]
        found|={int(row[0]) for row in cur.execute("SELECT id FROM TargetLoot WHERE profile_id=? AND id IN ("+",".join("?"*len(part))+")",[workspace_id]+part).fetchall()}
    return found
def _view(row,names=None):
    item=dict(zip(COLUMNS,row))
    item["admin"]=bool(item["admin"])
    item["result_label"]=RESULT_LABELS.get(item["result"],item["result"])
    if names is not None:item["target_name"]=names.get(item["target_id"],"") if item["target_id"] else ""
    return item
def _existing(cur,workspace_id,clean):
    return cur.execute(_SELECT+" WHERE workspace_id=? AND loot_id=? AND host=? AND service=? AND port IS ?",(workspace_id,clean["loot_id"],clean["host"],clean["service"],clean["port"])).fetchone()
def _place(clean,index,names):
    if clean["target_id"] and clean["target_id"] not in names:clean["target_id"]=""
    if not clean["target_id"] or not clean["host_record_id"]:
        target_id,record_id=match_host(index,names,clean["host"],clean["target_id"])
        clean["target_id"]=clean["target_id"] or target_id
        clean["host_record_id"]=clean["host_record_id"] or record_id
    return clean
def _upsert(cur,workspace_id,clean,source,import_id,keep_newer=True):
    current=_existing(cur,workspace_id,clean)
    if current:
        old=dict(zip(COLUMNS,current))
        if keep_newer and clean["checked_at"]<old["checked_at"]:return "skipped",old["id"]
        same=all(old[name]==clean[name] for name in ("result","admin","checked_at","target_id","host_record_id")) and (not clean["note"] or old["note"]==clean["note"])
        if same:return "skipped",old["id"]
        cur.execute("UPDATE LootChecks SET result=?,admin=?,checked_at=?,target_id=?,host_record_id=?,source=?,import_id=?,note=? WHERE id=?",(clean["result"],clean["admin"],clean["checked_at"],clean["target_id"],clean["host_record_id"],source,import_id or old["import_id"],clean["note"] or old["note"],old["id"]))
        return "updated",old["id"]
    cur.execute("INSERT INTO LootChecks(workspace_id,loot_id,target_id,host_record_id,host,service,port,result,admin,source,import_id,note,checked_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(workspace_id,clean["loot_id"],clean["target_id"],clean["host_record_id"],clean["host"],clean["service"],clean["port"],clean["result"],clean["admin"],source,import_id,clean["note"],clean["checked_at"],_now()))
    return "added",int(cur.lastrowid)
def record_many(workspace_id,items,source,import_id=""):
    workspace=_workspace(workspace_id)
    source=_source(source)
    if not isinstance(items,list):raise ValueError("Checks must be a list.")
    if len(items)>RECORD_MANY_MAX:raise ValueError("Record at most %d checks at a time."%RECORD_MANY_MAX)
    import_id=_text(import_id,IMPORT_ID_MAX)
    counts={"added":0,"updated":0,"skipped":0}
    cleaned=[]
    for item in items:
        try:cleaned.append(clean_check(item))
        except ValueError:counts["skipped"]+=1
    if not cleaned:return counts
    index,names=host_index(workspace)
    with _db() as con:
        cur=con.cursor()
        known=_loot_ids_in(cur,workspace,[clean["loot_id"] for clean in cleaned])
        for clean in cleaned:
            if clean["loot_id"] not in known:counts["skipped"]+=1;continue
            outcome,_check_id=_upsert(cur,workspace,_place(clean,index,names),source,import_id)
            counts[outcome]+=1
    return counts
def add_check(fields,source="manual"):
    fields=fields if isinstance(fields,dict) else {}
    clean=clean_check(fields)
    source=_source(fields.get("source") or source)
    with _db() as con:
        cur=con.cursor()
        workspace=_loot_owner(cur,clean["loot_id"])
        index,names=host_index(workspace)
        outcome,check_id=_upsert(cur,workspace,_place(clean,index,names),source,"",False)
        row=cur.execute(_SELECT+" WHERE id=?",(check_id,)).fetchone()
    return dict(_view(row,names),outcome=outcome)
def _check_row(cur,check_id):
    try:check_id=int(check_id)
    except (TypeError,ValueError):raise ValueError("Check not found.") from None
    row=cur.execute(_SELECT+" WHERE id=?",(check_id,)).fetchone()
    if not row:raise ValueError("Check not found.")
    return row
def update_check(check_id,patch):
    if not isinstance(patch,dict):raise ValueError("Invalid check data.")
    with _db() as con:
        cur=con.cursor()
        current=dict(zip(COLUMNS,_check_row(cur,check_id)))
        merged={name:current[name] for name in ("loot_id","host","service","port","result","admin","checked_at","target_id","host_record_id","note")}
        for name in ("host","service","port","result","admin","checked_at","target_id","note"):
            if name in patch:merged[name]=patch[name]
        if "host" in patch and "target_id" not in patch and normalize_host(patch["host"],False)!=current["host"]:merged["target_id"]=""
        if "host" in patch or "target_id" in patch:merged["host_record_id"]=""
        clean=clean_check(merged)
        index,names=host_index(current["workspace_id"])
        _place(clean,index,names)
        clash=_existing(cur,current["workspace_id"],clean)
        if clash and int(clash[0])!=current["id"]:raise ValueError("This credential already has a check for that host and service.")
        cur.execute("UPDATE LootChecks SET host=?,service=?,port=?,result=?,admin=?,checked_at=?,target_id=?,host_record_id=?,note=? WHERE id=?",(clean["host"],clean["service"],clean["port"],clean["result"],clean["admin"],clean["checked_at"],clean["target_id"],clean["host_record_id"],clean["note"],current["id"]))
        row=cur.execute(_SELECT+" WHERE id=?",(current["id"],)).fetchone()
    return _view(row,names)
def delete_check(check_id):
    with _db() as con:
        cur=con.cursor()
        row=_check_row(cur,check_id)
        cur.execute("DELETE FROM LootChecks WHERE id=?",(int(row[0]),))
    return True
def checks_of(loot_id):
    with _db() as con:
        cur=con.cursor()
        workspace=_loot_owner(cur,loot_id)
        rows=cur.execute(_SELECT+" WHERE loot_id=? ORDER BY checked_at DESC,id DESC",(_loot_id(loot_id),)).fetchall()
    names=_loot.target_names(workspace)
    return [_view(row,names) for row in rows]
def take_for_bin(cur,loot_id):
    ensure_table(cur)
    rows=cur.execute(_SELECT+" WHERE loot_id=? ORDER BY id",(int(loot_id),)).fetchall()
    cur.execute("DELETE FROM LootChecks WHERE loot_id=?",(int(loot_id),))
    return [dict(zip(COLUMNS,row)) for row in rows]
def restore_from_bin(cur,loot_id,checks):
    ensure_table(cur)
    restored=0
    for check in checks if isinstance(checks,list) else []:
        if not isinstance(check,dict):continue
        try:clean=clean_check(dict(check,loot_id=loot_id))
        except ValueError:continue
        source=str(check.get("source") or "")
        if source not in SOURCES:source="manual"
        workspace=_text(check.get("workspace_id"),64)
        if not workspace:continue
        cur.execute("INSERT OR IGNORE INTO LootChecks(workspace_id,loot_id,target_id,host_record_id,host,service,port,result,admin,source,import_id,note,checked_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(workspace,int(loot_id),clean["target_id"],clean["host_record_id"],clean["host"],clean["service"],clean["port"],clean["result"],clean["admin"],source,_text(check.get("import_id"),IMPORT_ID_MAX),clean["note"],clean["checked_at"],str(check.get("created_at") or _now())))
        restored+=cur.rowcount if cur.rowcount and cur.rowcount>0 else 0
    return restored
def _project_targets(cur,project_uid):
    ref=_text(project_uid,64)
    if not ref:return None,None
    row=cur.execute("SELECT id,workspace_id FROM Projects WHERE uid=?",(ref,)).fetchone()
    if not row and ref.isdigit():row=cur.execute("SELECT id,workspace_id FROM Projects WHERE id=?",(int(ref),)).fetchone()
    if not row:raise ValueError("Project not found.")
    targets={str(item[0]) for item in cur.execute("SELECT ref FROM ProjectLinks WHERE project_id=? AND kind='target'",(int(row[0]),)).fetchall()}
    return str(row[1]),targets
def _host_sort_key(host):
    try:address=ipaddress.ip_address(host)
    except ValueError:return (1,0,0,host)
    return (0,address.version,int(address),host)
def _row_label(kind,username,hash_type):
    return username or (hash_type if kind=="hash" and hash_type else _loot.KIND_LABELS.get(kind,kind))
def _scrubber(cur,workspace):
    secrets=sorted({str(row[0]) for row in cur.execute("SELECT secret FROM TargetLoot WHERE profile_id=? AND length(secret)>=4",(workspace,)).fetchall()},key=len,reverse=True)
    def scrub(text):
        text=str(text or "")
        for secret in secrets:
            if secret in text:text=text.replace(secret,"[hidden]")
        return text
    return scrub
def _filter_set(values):
    if values is None:return None
    if isinstance(values,str):values=[values]
    out={str(value).strip() for value in values if str(value or "").strip()}
    return out
def matrix(workspace_id,target_ids=None,project_uid="",service="",successes_only=False,reused_only=False,split_service=False,focus_target_id=""):
    service=_service(service) if service else ""
    focus=_text(focus_target_id,64)
    wanted=_filter_set(target_ids)
    with _db() as con:
        cur=con.cursor()
        project_workspace,project_targets=_project_targets(cur,project_uid)
        workspace=_workspace(workspace_id if workspace_id else project_workspace)
        if project_workspace is not None and project_workspace!=workspace:raise ValueError("That project is in another workspace.")
        if project_targets is not None:wanted=project_targets if wanted is None else wanted&project_targets
        loot_rows=cur.execute(_LOOT_ROW_SQL+" ORDER BY lower(username),id",(workspace,)).fetchall()
        check_rows=cur.execute(_SELECT+" WHERE workspace_id=? ORDER BY checked_at DESC,id DESC",(workspace,)).fetchall()
        scrub=_scrubber(cur,workspace)
    names=_loot.target_names(workspace)
    all_checks=[dict(zip(COLUMNS,row)) for row in check_rows]
    services=sorted({check["service"] for check in all_checks if check["service"]})
    loot_by_id={int(row[0]):row for row in loot_rows}
    checks=[check for check in all_checks if int(check["loot_id"]) in loot_by_id]
    if wanted is not None:checks=[check for check in checks if check["target_id"] in wanted]
    if focus:checks=[check for check in checks if check["target_id"]==focus or str(loot_by_id[int(check["loot_id"])][1] or "")==focus]
    if service:checks=[check for check in checks if check["service"]==service]
    if successes_only:checks=[check for check in checks if check["result"] in SUCCESS_RESULTS]
    per_loot={}
    for check in checks:per_loot.setdefault(int(check["loot_id"]),[]).append(check)
    def stats(loot_id):
        own=per_loot.get(loot_id) or []
        success={check["host"] for check in own if check["result"] in SUCCESS_RESULTS}
        admin={check["host"] for check in own if check["admin"] and check["result"] in SUCCESS_RESULTS}
        return {"checked_hosts":len({check["host"] for check in own}),"success_hosts":len(success),"admin_hosts":len(admin),"reused":len(success)>=2,"checks":len(own)}
    filtered=wanted is not None or bool(service) or successes_only or bool(focus)
    rows=[]
    for row in loot_rows:
        loot_id=int(row[0])
        figures=stats(loot_id)
        own=str(row[1] or "")
        if filtered and not figures["checks"] and not (not service and not successes_only and ((focus and own==focus) or (not focus and wanted is not None and own in wanted))):continue
        if reused_only and not figures["reused"]:continue
        rows.append(dict({"loot_id":loot_id,"target_id":str(row[1] or ""),"target_name":names.get(str(row[1] or ""),"") if row[1] else "","kind":row[2],"kind_label":_loot.KIND_LABELS.get(row[2],row[2]),"username":row[3] or "","hash_type":row[4] or "","hashcat_mode":row[5],"has_secret":bool(row[6]),"secret_length":int(row[6] or 0),"label":_row_label(row[2],row[3] or "",row[4] or "")},**figures))
    shown={row["loot_id"] for row in rows}
    columns={};cells={}
    for check in checks:
        loot_id=int(check["loot_id"])
        if loot_id not in shown:continue
        key=check["host"] if not split_service else "%s|%s|%s"%(check["host"],check["service"],"" if check["port"] is None else check["port"])
        if key not in columns:columns[key]={"key":key,"host":check["host"],"service":check["service"] if split_service else "","port":check["port"] if split_service else None,"target_id":check["target_id"],"target_name":names.get(check["target_id"],"") if check["target_id"] else "","host_record_id":check["host_record_id"]}
        cell=cells.setdefault("%d:%s"%(loot_id,key),{"loot_id":loot_id,"column":key,"checks":[]})
        cell["checks"].append(check)
    ordered=sorted(columns.values(),key=lambda column:(0 if column["target_id"] else 1,(column["target_name"] or "").lower(),column["target_id"],_host_sort_key(column["host"]),column["service"],column["port"] or 0))
    truncated=len(ordered)>COLUMNS_MAX
    ordered=ordered[:COLUMNS_MAX]
    kept={column["key"] for column in ordered}
    out_cells={}
    for cell_key,cell in cells.items():
        if cell["column"] not in kept:continue
        own=cell["checks"]
        best=min(own,key=lambda check:RESULT_PRIORITY.get(check["result"],9))
        latest=own[0]
        out_cells[cell_key]={"loot_id":cell["loot_id"],"column":cell["column"],"result":best["result"],"result_label":RESULT_LABELS.get(best["result"],best["result"]),"admin":any(check["admin"] and check["result"] in SUCCESS_RESULTS for check in own),"checked_at":latest["checked_at"],"count":len(own),"checks":[{"id":check["id"],"service":check["service"],"port":check["port"],"result":check["result"],"result_label":RESULT_LABELS.get(check["result"],check["result"]),"admin":bool(check["admin"]),"checked_at":check["checked_at"],"source":check["source"],"note":scrub(check["note"])} for check in own[:CHECKS_PER_CELL]]}
    groups=[]
    for column in ordered:
        if groups and groups[-1]["target_id"]==column["target_id"]:groups[-1]["columns"].append(column["key"]);continue
        groups.append({"target_id":column["target_id"],"label":column["target_name"] or ("(deleted profile)" if column["target_id"] else UNMATCHED_GROUP),"columns":[column["key"]]})
    return {"workspace_id":workspace,"rows":rows,"columns":ordered,"groups":groups,"cells":out_cells,"services":services,"results":[{"id":result,"label":RESULT_LABELS[result]} for result in RESULTS],"split_service":bool(split_service),"truncated":truncated,"totals":{"rows":len(rows),"columns":len(ordered),"checks":sum(cell["count"] for cell in out_cells.values()),"reused":sum(1 for row in rows if row["reused"])}}
def for_graph(workspace_id,target_ids=None):
    workspace=_workspace(workspace_id)
    wanted=_filter_set(target_ids)
    with _db() as con:
        rows=con.execute(_SELECT+" WHERE workspace_id=? AND result IN ('success','admin') ORDER BY checked_at DESC,id DESC",(workspace,)).fetchall()
    edges=[]
    for row in rows:
        check=dict(zip(COLUMNS,row))
        if wanted is not None and check["target_id"] not in wanted:continue
        edges.append({"loot_id":int(check["loot_id"]),"host":check["host"],"target_id":check["target_id"],"host_record_id":check["host_record_id"],"service":check["service"],"port":check["port"],"result":check["result"],"admin":bool(check["admin"]),"checked_at":check["checked_at"]})
    return edges
def reuse_rows(loot_ids):
    wanted=[]
    for value in loot_ids if isinstance(loot_ids,list) else []:
        try:wanted.append(int(value))
        except (TypeError,ValueError):continue
    wanted=list(dict.fromkeys(wanted))[:REPORT_LOOT_MAX]
    if not wanted:return []
    marks=",".join("?"*len(wanted))
    with _db() as con:
        loot_rows=con.execute("SELECT id,profile_id,kind,username,hash_type FROM TargetLoot WHERE id IN ("+marks+")",wanted).fetchall()
        check_rows=con.execute(_SELECT+" WHERE loot_id IN ("+marks+") AND result IN ('success','admin') ORDER BY checked_at DESC",wanted).fetchall()
    by_loot={}
    for row in check_rows:
        check=dict(zip(COLUMNS,row))
        by_loot.setdefault(int(check["loot_id"]),[]).append(check)
    names_by_workspace={}
    order={loot_id:position for position,loot_id in enumerate(wanted)}
    out=[]
    for row in sorted(loot_rows,key=lambda item:order.get(int(item[0]),0)):
        own=by_loot.get(int(row[0])) or []
        if not own:continue
        if row[1] not in names_by_workspace:names_by_workspace[row[1]]=_loot.target_names(row[1])
        names=names_by_workspace[row[1]]
        hosts=[];admin_hosts=[]
        for check in sorted(own,key=lambda item:_host_sort_key(item["host"])):
            label=check["host"]+(" ("+names[check["target_id"]]+")" if names.get(check["target_id"]) and names[check["target_id"]].lower()!=check["host"] else "")
            if label not in hosts:hosts.append(label)
            if check["admin"] and label not in admin_hosts:admin_hosts.append(label)
        services=sorted({check["service"]+("/"+str(check["port"]) if check["port"] else "") for check in own if check["service"] or check["port"]})
        out.append({"loot_id":int(row[0]),"user":row[3] or "(no username)","kind":_loot.KIND_LABELS.get(row[2],row[2]),"hash_type":row[4] or "","hosts":hosts,"services":services,"admin_hosts":admin_hosts})
    return out
def callout_html(rows):
    escape=lambda text:html.escape(str(text or ""))
    head="<tr><th>User</th><th>Type</th><th>Works on</th><th>Service</th><th>Admin</th></tr>"
    body="".join("<tr><td>"+escape(row["user"])+"</td><td>"+escape(row["hash_type"] or row["kind"])+"</td><td>"+escape(", ".join(row["hosts"]))+"</td><td>"+escape(", ".join(row["services"]) or "-")+"</td><td>"+escape(("Yes: "+", ".join(row["admin_hosts"])) if row["admin_hosts"] else "No")+"</td></tr>" for row in rows)
    reused=sum(1 for row in rows if len(row["hosts"])>=2)
    summary="%d credential%s worked on more than one host."%(reused,"" if reused==1 else "s") if reused else "Each credential worked on one host."
    return '<div class="note-callout" data-callout="warning"><p><b>Credential reuse</b></p><p>'+escape(summary)+'</p><table class="note-table note-table-head"><thead>'+head+"</thead><tbody>"+body+"</tbody></table></div>"
def reuse_to_report(report_id,loot_ids):
    rows=reuse_rows(loot_ids)
    if not rows:raise ValueError("None of the selected credentials has a successful check yet.")
    from Cores.Services import reports_service as _reports
    section=_reports.add_section(report_id,{"title":"Credential reuse","kind":"custom","content":callout_html(rows)})
    return {"count":len(rows),"section_id":section.get("id"),"report_id":section.get("report_id")}
