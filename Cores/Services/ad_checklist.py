import json,threading
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores.Services.projects import store as _store
TEMPLATE_UID="builtin:ad"
TABLES=("CREATE TABLE IF NOT EXISTS AdChecklistTicks(project_uid TEXT NOT NULL,task_key TEXT NOT NULL,state TEXT NOT NULL,proof TEXT NOT NULL DEFAULT '{}',updated_at TEXT NOT NULL,PRIMARY KEY(project_uid,task_key))",)
STATES=("auto","dismissed")
FORMAT_LABELS={"bloodhound":"BloodHound","kerberos":"Kerberos tickets","metasploit":"Metasploit"}
SECTION_WORDS={"ad_users":"user","ad_groups":"group","ad_computers":"computer","ad_domains":"domain","kerberos_tickets":"ticket"}
CHAINS_SHOWN=4
LINKS={
"ad-05":{"builder":[],"intel":["bloodhound.py","python-ldapdomaindump","enum4linux-ng"],"chains":["bloodhound","ldap","enum4linux"]},
"ad-06":{"builder":[],"intel":["bloodhound.py","bloodhound"],"chains":["bloodhound","sharphound"]},
"ad-07":{"builder":[],"intel":["netexec","enum4linux-ng"],"chains":["password policy","pass-pol","enum4linux"]},
"ad-08":{"builder":[],"intel":["bloodhound.py","impacket-scripts"],"chains":["trust"]},
"ad-09":{"builder":[],"intel":["impacket-scripts","rubeus"],"chains":["asrep","as-rep","roast"]},
"ad-10":{"builder":[],"intel":["impacket-scripts","rubeus"],"chains":["kerberoast","spn","roast"]},
"ad-11":{"builder":[],"intel":["certipy-ad"],"chains":["certipy","adcs"]},
"ad-12":{"builder":["nmap"],"intel":["netexec","nmap"],"chains":["signing","smb"]},
"ad-13":{"builder":[],"intel":["impacket-scripts","bloodhound.py"],"chains":["delegation"]},
"ad-14":{"builder":[],"intel":["smbmap","netexec","gpp-decrypt"],"chains":["sysvol","share"]},
"ad-15":{"builder":[],"intel":["lapsdumper","netexec"],"chains":["laps"]},
"ad-16":{"builder":["hashcat","john"],"intel":["hashcat","john"],"chains":["hashcat","crack"]},
"ad-17":{"builder":[],"intel":["sprayhound","netexec"],"chains":["spray"]},
"ad-18":{"builder":[],"intel":["certipy-ad"],"chains":["certipy","esc"]},
"ad-19":{"builder":[],"intel":["bloodhound","impacket-scripts"],"chains":["acl","dacl"]},
"ad-20":{"builder":[],"intel":["responder","impacket-scripts","coercer"],"chains":["relay","responder"]},
"ad-21":{"builder":[],"intel":["evil-winrm","netexec","impacket-scripts"],"chains":["lateral","psexec","winrm"]},
"ad-22":{"builder":[],"intel":["impacket-scripts","mimikatz","netexec"],"chains":["secretsdump","dump"]},
}
PROOFS={
"ad-05":({"format":"bloodhound","fields":(("ad_users","account_name"),("ad_groups","group_name"),("ad_computers","computer_name")),"what":"the users, groups and computers"},),
"ad-06":({"format":"bloodhound","fields":(("ad_computers","sessions"),("ad_computers","local_admins"),("ad_groups","members"),("ad_users","control_from"),("ad_groups","control_from"),("ad_computers","control_from")),"what":"sessions, ACLs and group membership"},),
"ad-09":({"format":"bloodhound","fields":(("ad_users","dont_require_preauth"),),"what":"the pre authentication flag","count_value":("ad_users","dont_require_preauth","Yes","without pre authentication")},),
"ad-10":({"format":"bloodhound","fields":(("ad_users","has_spn"),),"what":"the SPN flag","count_value":("ad_users","has_spn","Yes","with an SPN")},{"format":"kerberos","values":(("kerberos_tickets","ticket_type","Service ticket"),),"what":"service tickets"}),
"ad-13":({"format":"bloodhound","fields":(("ad_users","unconstrained_delegation"),("ad_computers","unconstrained_delegation")),"what":"the delegation flags","count_value":("ad_computers","unconstrained_delegation","Yes","with unconstrained delegation")},),
"ad-15":({"format":"bloodhound","fields":(("ad_computers","laps"),),"what":"LAPS coverage","count_value":("ad_computers","laps","Yes","with LAPS")},),
"ad-22":({"format":"metasploit","loot":("hash","password"),"what":"credentials from compromised hosts"},{"format":"kerberos","values":(("kerberos_tickets","ticket_type","Keytab key"),),"what":"keytab keys"}),
}
_ready=set()
_schema_lock=threading.Lock()
_sync_lock=threading.RLock()
def _now():return datetime.now(timezone.utc).isoformat()
def _text(value):return " ".join(str(value if value is not None else "").split())
def ensure(con):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _schema_lock:
        if key in _ready:return
        for statement in TABLES:con.execute(statement)
        con.commit()
        _ready.add(key)
def forget():
    with _schema_lock:_ready.clear()
class _Connection:
    def __enter__(self):
        self.inner=_store.connection()
        con=self.inner.__enter__()
        try:ensure(con)
        except Exception:
            self.inner.__exit__(None,None,None)
            raise
        return con
    def __exit__(self,kind,value,trace):return self.inner.__exit__(kind,value,trace)
def connection():return _Connection()
def _ticks(project_uid):
    with connection() as con:rows=con.execute("SELECT task_key,state,proof,updated_at FROM AdChecklistTicks WHERE project_uid=?",(project_uid,)).fetchall()
    out={}
    for key,state,proof,updated_at in rows:
        try:proof=json.loads(proof or "{}")
        except ValueError:proof={}
        out[key]={"state":state,"proof":proof if isinstance(proof,dict) else {},"updated_at":updated_at}
    return out
def _set_tick(project_uid,task_key,state,proof):
    with connection() as con:
        con.execute("INSERT INTO AdChecklistTicks(project_uid,task_key,state,proof,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(project_uid,task_key) DO UPDATE SET state=excluded.state,proof=excluded.proof,updated_at=excluded.updated_at",(project_uid,task_key,state,json.dumps(proof or {},sort_keys=True),_now()))
        con.commit()
def _clear_tick(project_uid,task_key):
    with connection() as con:
        con.execute("DELETE FROM AdChecklistTicks WHERE project_uid=? AND task_key=?",(project_uid,task_key))
        con.commit()
def forget_project(project_uid):
    with connection() as con:
        con.execute("DELETE FROM AdChecklistTicks WHERE project_uid=?",(_text(project_uid),))
        con.commit()
def _entries(stored):
    if isinstance(stored,list):return [item for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return [stored]
    return []
def _records(row,section):
    profile=row.get("profile") if isinstance(row,dict) else None
    records=((profile or {}).get("records") or {}).get(section) if isinstance(profile,dict) else None
    return [record for record in records or [] if isinstance(record,dict)]
def _field_entries(record,field):return _entries((record.get("fields") or {}).get(field))
def _imports(row,fmt):
    profile=row.get("profile") if isinstance(row,dict) else None
    items=(profile or {}).get("imports") if isinstance(profile,dict) else None
    return [item for item in items or [] if isinstance(item,dict) and _text(item.get("format")).lower()==fmt]
def _from_import(entries,import_ids):return [entry for entry in entries if not import_ids or _text(entry.get("import_id")) in import_ids]
def _proof_text(rule,target,latest,counts,extra):
    from Cores.Services.profiles.importers import active_directory as _active_directory
    label=_text(latest.get("label"))
    named=label and label!=_text(_active_directory.LABELS.get(rule["format"]))
    when=_text(latest.get("imported_at"))[:10]
    parts=[str(count)+" "+SECTION_WORDS.get(section,"record")+("" if count==1 else "s") for section,count in counts if count]
    text=FORMAT_LABELS.get(rule["format"],rule["format"])+" import"+(" \""+label+"\"" if named else "")+(" on "+when if when else "")+" into "+(_text(target.get("name")) or "a target")+" holds "+rule["what"]
    if parts:text+=" ("+", ".join(parts)+")"
    if extra:text+=". "+extra
    return text+"."
def _check_rule(rule,target,loot_items):
    imports=_imports(target,rule["format"])
    if not imports:return None
    import_ids={_text(item.get("id")) for item in imports if _text(item.get("id"))}
    latest=max(imports,key=lambda item:_text(item.get("imported_at")))
    counts={};extra=""
    if rule.get("fields"):
        for section,field in rule["fields"]:
            found=sum(1 for record in _records(target,section) if _from_import(_field_entries(record,field),import_ids))
            if found:counts[section]=max(counts.get(section,0),found)
        if not counts:return None
        if rule.get("count_value"):
            section,field,wanted,words=rule["count_value"]
            matched=sum(1 for record in _records(target,section) if any(_text(entry.get("value"))==wanted for entry in _from_import(_field_entries(record,field),import_ids)))
            extra=str(matched)+" "+SECTION_WORDS.get(section,"record")+("" if matched==1 else "s")+" "+words
    if rule.get("values"):
        for section,field,wanted in rule["values"]:
            found=sum(1 for record in _records(target,section) if any(_text(entry.get("value"))==wanted for entry in _from_import(_field_entries(record,field),import_ids)))
            if found:counts[section]=counts.get(section,0)+found
        if not counts:return None
    if rule.get("loot"):
        found=[item for item in loot_items if _text(item.get("target_id"))==_text(target.get("id")) and _text(item.get("source")).lower()==rule["format"] and item.get("kind") in rule["loot"]]
        if not found:return None
        extra=str(len(found))+" credential"+("" if len(found)==1 else "s")+" in Loot"
    return {"format":rule["format"],"target_id":_text(target.get("id")),"target_name":_text(target.get("name")),"import_id":_text(latest.get("id")),"import_label":_text(latest.get("label")),"imported_at":_text(latest.get("imported_at")),"text":_proof_text(rule,target,latest,sorted(counts.items()),extra)}
def _project_targets(project):
    from Cores import doc_store as _doc_store
    from Cores import target_profiles as _workspaces
    workspace=_text(project.get("workspace_id"))
    if not workspace or not _store.workspace_exists(workspace):return [],False
    data=_doc_store.read_json(_workspaces.profile_targets_json_path(workspace),[])
    rows=[row for row in data if isinstance(row,dict) and _text(row.get("id"))] if isinstance(data,list) else []
    wanted={_text(link.get("ref")) for link in _store.links(project["id"],"target")}
    if _text(project.get("default_target_id")):wanted.add(_text(project.get("default_target_id")))
    linked=[row for row in rows if _text(row.get("id")) in wanted]
    return (linked,True) if linked else (rows,False)
def _loot(project,targets):
    if not any(rule.get("loot") for rules in PROOFS.values() for rule in rules):return []
    from Cores.Services import loot_service as _loot_service
    ids={_text(row.get("id")) for row in targets}
    try:items=_loot_service.list_loot(_text(project.get("workspace_id")),"*",["hash","password"])
    except Exception:return []
    return [item for item in items if _text(item.get("target_id")) in ids]
def proofs(project):
    targets,linked=_project_targets(project)
    loot_items=_loot(project,targets)
    found={}
    for key,rules in PROOFS.items():
        for rule in rules:
            for target in targets:
                proof=_check_rule(rule,target,loot_items)
                if proof and (key not in found or proof["imported_at"]>found[key]["imported_at"]):found[key]=proof
    return found,linked
def _chains(keywords,linked_ids,chains):
    words=[word.lower() for word in keywords]
    picked=[chain for chain in chains if str(chain["id"]) in linked_ids and any(word in (chain["name"]+" "+chain["caller"]).lower() for word in words)]
    picked+=[chain for chain in chains if chain not in picked and any(word in (chain["name"]+" "+chain["caller"]).lower() for word in words)]
    return [{"id":chain["id"],"name":chain["name"],"caller":chain["caller"],"linked":str(chain["id"]) in linked_ids} for chain in picked[:CHAINS_SHOWN]]
def _all_chains():
    from Cores.Services import playbooks_service as _playbooks
    try:return [{"id":item["id"],"name":_text(item.get("name")),"caller":_text(item.get("caller"))} for item in _playbooks.list_playbooks()]
    except Exception:return []
def _ad_tasks(project_id):return [task for task in _store.tasks(project_id) if task.get("template_uid")==TEMPLATE_UID and _text(task.get("template_task"))]
def _view(project,tasks,ticks,found,linked,ticked=None):
    chains=_all_chains()
    linked_chains={_text(link.get("ref")) for link in _store.links(project["id"],"chain")}
    rows=[]
    for task in tasks:
        key=_text(task.get("template_task"))
        links=LINKS.get(key) or {"builder":[],"intel":[],"chains":[]}
        tick=ticks.get(key) or {}
        proof=found.get(key) or (tick.get("proof") if tick.get("state") else None) or None
        rows.append({"id":task["id"],"key":key,"title":task["title"],"phase":task.get("phase") or "","done":bool(task["done"]),"done_at":task.get("done_at") or "","tick":tick.get("state") or "","proof":proof,"proof_current":key in found,"provable":key in PROOFS,"builder":list(links["builder"]),"intel":list(links["intel"]),"chain_words":list(links["chains"]),"chains":_chains(links["chains"],linked_chains,chains) if links["chains"] else []})
    return {"project_id":project["id"],"project_uid":project["uid"],"archived":bool(project.get("archived")),"applied":bool(tasks),"template_uid":TEMPLATE_UID,"linked_targets":linked,"tasks":rows,"done":sum(1 for row in rows if row["done"]),"auto":sum(1 for row in rows if row["tick"]=="auto" and row["done"]),"ticked":ticked or []}
def _event(project,ticked):
    if not ticked:return
    title=("AD checklist: "+str(len(ticked))+" step"+("" if len(ticked)==1 else "s")+" ticked by an import")[:200]
    detail="\n".join(item["title"]+": "+item["proof"]["text"] for item in ticked)[:4000]
    try:_store.add_event(project["id"],"entry",title,detail,"","","import")
    except ValueError:pass
def sync(project_id):
    with _sync_lock:
        project=_store.get(project_id)
        tasks=_ad_tasks(project["id"])
        if not tasks:return _view(project,[],{},{},False)
        ticks=_ticks(project["uid"])
        found,linked=proofs(project)
        ticked=[]
        if not project.get("archived"):
            for task in tasks:
                key=_text(task.get("template_task"))
                proof=found.get(key)
                tick=ticks.get(key) or {}
                if not proof or task["done"] or tick.get("state")=="dismissed":continue
                _store.task_update(task["id"],{"done":True})
                _set_tick(project["uid"],key,"auto",proof)
                ticked.append({"task_id":task["id"],"key":key,"title":task["title"],"proof":proof})
            if ticked:
                _event(project,ticked)
                tasks=_ad_tasks(project["id"])
                ticks=_ticks(project["uid"])
        return _view(project,tasks,ticks,found,linked,ticked)
def state(project_id):
    project=_store.get(project_id)
    tasks=_ad_tasks(project["id"])
    if not tasks:return _view(project,[],{},{},False)
    found,linked=proofs(project)
    return _view(project,tasks,_ticks(project["uid"]),found,linked)
def _task(project,task_key):
    key=_text(task_key)
    task=next((item for item in _ad_tasks(project["id"]) if _text(item.get("template_task"))==key),None)
    if task is None:raise ValueError("That step is not in this project's Active Directory checklist.")
    return task
def _writable(project):
    if project.get("archived"):raise ValueError("This project is archived. Restore it to change its checklist.")
    return project
def untick(project_id,task_key):
    with _sync_lock:
        project=_writable(_store.get(project_id))
        task=_task(project,task_key)
        tick=_ticks(project["uid"]).get(task["template_task"]) or {}
        _store.task_update(task["id"],{"done":False})
        _set_tick(project["uid"],task["template_task"],"dismissed",tick.get("proof") or {})
    return state(project_id)
def allow_auto(project_id,task_key):
    with _sync_lock:
        project=_writable(_store.get(project_id))
        task=_task(project,task_key)
        _clear_tick(project["uid"],task["template_task"])
    return sync(project_id)
def sync_workspace(workspace_id=""):
    workspace=_text(workspace_id) or _store.active_workspace_id()
    results=[]
    with _store.connection() as con:
        rows=con.execute("SELECT DISTINCT p.id FROM Projects p JOIN ProjectTasks t ON t.project_id=p.id WHERE p.workspace_id=? AND t.template_uid=? AND (p.archived_at IS NULL OR p.archived_at='')",(workspace,TEMPLATE_UID)).fetchall()
    for (project_id,) in rows:
        try:view=sync(project_id)
        except ValueError:continue
        if view["ticked"]:
            project=_store.get(project_id)
            results.append({"project_id":project_id,"project_uid":project["uid"],"project_name":project["name"],"ticked":[{"key":item["key"],"title":item["title"],"proof":item["proof"]["text"]} for item in view["ticked"]]})
    return {"workspace_id":workspace,"projects":results,"ticked":sum(len(item["ticked"]) for item in results)}
