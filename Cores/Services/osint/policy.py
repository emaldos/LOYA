import copy,re
from datetime import date,timedelta
from Cores.Services import event_triggers as _event_triggers
from Cores.Services.osint import held as _held
from Cores.Services.osint import history as _history
from Cores.Services.osint import model as _model
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import model as _profile_model
from Cores.Services.profiles import values as _values
AUTH_STATES=("authorized","not_authorized","expired","project_ended","project_missing")
AUTH_MESSAGES={"not_authorized":"No authorization recorded for this target. Record who authorized OSINT on it before collecting.","expired":"The OSINT authorization for this target has expired. Record a new one before collecting.","project_ended":"The project behind this authorization has ended. Record a new authorization before collecting.","project_missing":"The project of this authorization no longer exists. Record a new authorization before collecting."}
REFERENCE_MAX=120
VALID_DAYS_MAX=1830
CREDENTIALS_MAX=5000
HELD_ITEMS_MAX=5000
RAW_OUTPUT_MAX=8*1024*1024
PREVIEW_HELD_MAX=200
CREDENTIAL_HELD_DETAIL="A credential of a personal account: the secret was discarded and nothing went to Loot"
KEEP_REASONS=("work_contact","public_role","client_confirmed","engagement_need","other")
CREDENTIAL_KEYS=("password","passwords","hash","hashes","password_hash","secret","credential","credentials","cleartext","plaintext")
NAME_ONLY_FIELDS=("full_name","preferred_name","extra")
DOMAIN_SOURCES=(("online.domains",""),("scope.included_domains",""),("domains","domain_name"),("mail_comms","mail_domains"),("identity_policy.ad_domain_fqdns",""))
CHECKED_NAME_PATHS=("network.subdomains","network.hostnames")
_PERSONAL_LABEL_RX=re.compile(r"(birth|\bdob\b|born|family|spouse|partner|child|children|parent|home address|home phone|private|personal)",re.I)
_GPS_LABEL_RX=re.compile(r"(gps|latitude|longitude|geo ?location|coordinates)",re.I)
_GPS_LINE_RX=re.compile(r"(gps|latitude|longitude|geo ?location|coordinates)\s*[:=]|-?\d{1,2}\.\d{4,}\s*,\s*-?\d{1,3}\.\d{4,}",re.I)
def _personal_domains():
    from Cores.Services.profiles.importers import recon as _recon
    return set(_recon.PERSONAL_MAIL_DOMAINS)
def _projects():
    from Cores.Services.projects import store as _projects_store
    return _projects_store
def _audit(event,**fields):
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event(event,True,**fields)
    except Exception:pass
def _import_source(by,clean):
    if by in ("ai","chain","schedule"):return by
    if clean.get("format")=="quick_add":return "quick_add"
    if clean.get("format")=="paste":return "paste"
    return "tool" if clean.get("source") in _model.OSINT_SOURCES else "import"
NOTICE_VERSION="1"
NOTICE_SETTINGS_KEY="osint_notice"
NOTICE_WORKSPACES_MAX=500
def _settings_file():
    from Cores import settings_lock as _settings_lock
    from Cores.Update import health_check as _health_check
    return _settings_lock,_health_check.settings_path()
def notice_acknowledged(workspace_id):
    try:
        lock,path=_settings_file()
        stored=lock.read_settings(path).get(NOTICE_SETTINGS_KEY)
    except Exception:return False
    entry=stored.get(str(workspace_id)) if isinstance(stored,dict) else None
    return isinstance(entry,dict) and entry.get("version")==NOTICE_VERSION
def acknowledge_notice(workspace_id):
    workspace=_model.text(workspace_id,120)
    if not workspace:raise ValueError("Choose a workspace.")
    lock,path=_settings_file()
    def mutate(data):
        stored=data.get(NOTICE_SETTINGS_KEY) if isinstance(data.get(NOTICE_SETTINGS_KEY),dict) else {}
        stored[workspace]={"version":NOTICE_VERSION,"at":_model.now()}
        if len(stored)>NOTICE_WORKSPACES_MAX:
            for old in sorted(stored,key=lambda name:str((stored[name] or {}).get("at") or ""))[:len(stored)-NOTICE_WORKSPACES_MAX]:stored.pop(old,None)
        data[NOTICE_SETTINGS_KEY]=stored
    if not lock.update_json(path,mutate):raise ValueError("The acknowledgement could not be saved.")
    _audit("osint_notice_ack",version=NOTICE_VERSION,profile=workspace)
    return {"workspace_id":workspace,"acknowledged":True,"version":NOTICE_VERSION}
def _blank_authorization():return {"state":"not_authorized","project_uid":"","project_name":"","reference":"","valid_until":"","project_end_date":"","retention_date":"","recorded_at":""}
def _stored_authorization(workspace_id,target_id):
    if not _model.tables_ready():return None
    with _model.connection() as con:return con.execute("SELECT project_uid,reference,valid_until,recorded_at FROM OsintAuthorizations WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()
def _retention(end_date):
    if not end_date:return ""
    try:return (date.fromisoformat(end_date)+timedelta(days=_model.settings()["retention_days_after_project"])).isoformat()
    except ValueError:return ""
def _stored_authorizations(workspace_id):
    if not _model.tables_ready():return {}
    with _model.connection() as con:return {target_id:(project_uid,reference,valid_until,recorded_at) for target_id,project_uid,reference,valid_until,recorded_at in con.execute("SELECT target_id,project_uid,reference,valid_until,recorded_at FROM OsintAuthorizations WHERE workspace_id=?",(workspace_id,)).fetchall()}
def authorizations(workspace_id):
    try:rows=_stored_authorizations(workspace_id)
    except Exception:rows={}
    projects={}
    return {target_id:_authorization_from(workspace_id,row,projects) for target_id,row in rows.items()}
def authorization(workspace_id,target_id):
    try:row=_stored_authorization(workspace_id,target_id)
    except Exception:row=None
    return _authorization_from(workspace_id,row)
def _authorization_from(workspace_id,row,projects=None):
    if not row:return _blank_authorization()
    project_uid,reference,valid_until,recorded_at=row
    if projects is not None and project_uid in projects:project=projects[project_uid]
    else:
        try:project=_projects().by_uid(project_uid)
        except Exception:project=None
        if projects is not None:projects[project_uid]=project
    out={"state":"authorized","project_uid":project_uid,"project_name":(project or {}).get("name",""),"reference":reference,"valid_until":valid_until,"project_end_date":(project or {}).get("end_date",""),"retention_date":_retention((project or {}).get("end_date","")),"recorded_at":recorded_at}
    today=_model.today().isoformat()
    if project is None or project.get("workspace_id")!=workspace_id:out["state"]="project_missing"
    elif valid_until<today:out["state"]="expired"
    elif out["project_end_date"] and out["project_end_date"]<today:out["state"]="project_ended"
    return out
def authorize(workspace_id,target_id,project_uid,reference,valid_until,by="operator"):
    project_uid=_model.text(project_uid,40)
    if not project_uid:
        with _model.connection() as con:removed=con.execute("DELETE FROM OsintAuthorizations WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
        if removed:_audit("osint_authorize",action="removed",profile=target_id)
        return authorization(workspace_id,target_id)
    project=_projects().by_uid(project_uid)
    if project is None or project.get("workspace_id")!=workspace_id:raise ValueError("Choose a project of this workspace.")
    if project.get("archived"):raise ValueError("This project is archived. Restore it first.")
    reference=_model.text(reference,REFERENCE_MAX+1)
    if not reference:raise ValueError("Enter the authorization reference, for example SOW-2026-014.")
    if len(reference)>REFERENCE_MAX:raise ValueError(f"Keep the reference to {REFERENCE_MAX} characters.")
    until=_model.clean_date(valid_until)
    today=_model.today()
    if until<today.isoformat():raise ValueError("The authorization must be valid today or later.")
    if until>(today+timedelta(days=VALID_DAYS_MAX)).isoformat():raise ValueError("An authorization can run at most five years.")
    with _model.connection() as con:con.execute("INSERT INTO OsintAuthorizations(workspace_id,target_id,project_uid,reference,valid_until,recorded_at,recorded_by) VALUES(?,?,?,?,?,?,?) ON CONFLICT(workspace_id,target_id) DO UPDATE SET project_uid=excluded.project_uid,reference=excluded.reference,valid_until=excluded.valid_until,recorded_at=excluded.recorded_at,recorded_by=excluded.recorded_by",(workspace_id,target_id,project_uid,reference,until,_model.now(),by if by in ("operator","ai") else "operator"))
    _audit("osint_authorize",action="recorded",profile=target_id,project=project_uid,valid_until=until)
    return authorization(workspace_id,target_id)
def forget_authorization(workspace_id,target_id,con):return con.execute("DELETE FROM OsintAuthorizations WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
def require_write(workspace_id,target_id):
    _model.require_unlocked()
    state=authorization(workspace_id,target_id)
    if state["state"]!="authorized":raise ValueError(AUTH_MESSAGES[state["state"]])
    return state
def _items(raw):
    if raw is None:return []
    return list(raw) if isinstance(raw,(list,tuple)) else [raw]
def _raw(item):return item.get("value") if isinstance(item,dict) else item
def applies(batch):
    if not isinstance(batch,dict):return False
    source=_model.text(batch.get("source"),40).lower()
    if batch.get("osint") is True or source in _model.OSINT_TOOL_SOURCES:return True
    if batch.get("credentials") or batch.get("held"):return True
    records=batch.get("records") if isinstance(batch.get("records"),dict) else {}
    fields=batch.get("fields") if isinstance(batch.get("fields"),dict) else {}
    if records.get("breaches"):return True
    if source=="osint":return any(records.get(section) for section in _model.PERSONAL_SECTIONS) or any(fields.get(path) for path in _model.PERSONAL_FIELDS)
    return False
def known_domains(profile):
    out=set()
    for path,field_id in DOMAIN_SOURCES:
        if field_id:
            for record in profile["records"].get(path) or []:
                for entry in _model.entries(((record or {}).get("fields") or {}).get(field_id)):out.add(_model.stored_value(entry).lower().lstrip("*."))
        else:
            for entry in _model.entries(profile["fields"].get(path)):out.add(_model.stored_value(entry).lower().lstrip("*."))
    return {name for name in out if name}
def _under(name,domains):
    name=str(name or "").lower().rstrip(".").lstrip("*.")
    return any(name==domain or name.endswith("."+domain) for domain in domains)
def _email_reason(email,domains,personal):
    host=str(email or "").rpartition("@")[2].lower().strip()
    if host in personal:return "personal"
    if domains and host and not _under(host,domains):return "out_of_scope"
    return ""
class _Screen:
    def __init__(self,row,clean,options):
        self.profile=_profile_model.ensure_profile(copy.deepcopy(row))
        self.clean=clean
        self.source=clean.get("source","")
        self.domains=known_domains(self.profile)
        self.personal=_personal_domains()
        self.settings=_model.settings()
        self.options=options
        self.held=[];self.credentials=[];self.dropped=0
        self.counts={reason:0 for reason in _held.REASONS}
    def hold(self,reason,kind,label,batch,type_name="",detail=""):
        if len(self.held)>=HELD_ITEMS_MAX:
            self.dropped+=1;return
        self.counts[reason]+=1
        self.held.append({"reason":reason,"kind":kind,"label":_model.text(label,300) or kind,"type":type_name,"batch":batch,"detail":detail})
    def fields(self,fields):
        out={}
        for path,raw in fields.items():
            spec=_catalog.field(path)
            items=_items(raw)
            if spec is None or spec.get("repeatable"):
                out[path]=raw;continue
            if spec.get("type") in ("email_list","email"):
                kept=[]
                for item in items:
                    reason=_email_reason(_raw(item),self.domains,self.personal)
                    if reason:self.hold(reason,"value",_raw(item),{"fields":{path:[item]}},"email")
                    else:kept.append(item)
                items=kept
            elif path in CHECKED_NAME_PATHS and self.domains:
                kept=[]
                for item in items:
                    if _under(_raw(item),self.domains):kept.append(item)
                    else:self.hold("out_of_scope","value",_raw(item),{"fields":{path:[item]}},"domain")
                items=kept
            elif not _values.is_list_type(spec.get("type")) and items:
                current=_model.entries(self.profile["fields"].get(spec["path"]))
                value,error,_warning=_values.normalize(spec["type"],_raw(items[-1]),spec)
                if current and not error and _values.dedupe_key(spec["type"],current[0].get("value"))!=_values.dedupe_key(spec["type"],value):
                    self.hold("conflict","value",str(value),{"fields":{path:[items[-1]]}},"",spec.get("label",path)+": "+_model.stored_value(current[0])[:120]+" would be replaced")
                    items=[]
            if items:out[path]=items
        return out
    def gps_batch(self,section_id,owner,entry):
        if not owner:return {}
        return {"records":{section_id:[{"match":dict(owner),"fields":dict(owner,extra=[entry])}]}}
    def extra(self,section_id,item,label,owner=None):
        kept=[]
        for entry in item if isinstance(item,list) else []:
            if not isinstance(entry,dict):continue
            name=str(entry.get("label") or "")
            if _GPS_LABEL_RX.search(name):
                if self.settings["keep_gps"]:kept.append(entry)
                else:self.hold("personal","gps",label+": "+name,self.gps_batch(section_id,owner,{"label":_model.text(name,120),"value":_model.text(entry.get("value"),300)}),"image" if section_id=="documents" else "","Location data from the metadata")
            elif _PERSONAL_LABEL_RX.search(name):self.dropped+=1
            else:kept.append(entry)
        return kept
    def text_lines(self,value,label,section_id="",owner=None):
        if not isinstance(value,str) or not _GPS_LINE_RX.search(value) or self.settings["keep_gps"]:return value
        kept=[line for line in value.splitlines() if not _GPS_LINE_RX.search(line)]
        taken=[_model.text(line,300) for line in value.splitlines() if _GPS_LINE_RX.search(line)]
        self.hold("personal","gps",label,self.gps_batch(section_id,owner,{"label":"Location in the metadata","value":"; ".join(taken)[:300]}) if section_id else {},"image","Location data from the metadata")
        return "\n".join(kept)
    def credentials_from(self,fields,breach_name=""):
        for key in list(fields):
            if str(key).lower() not in CREDENTIAL_KEYS:continue
            for item in _items(fields.pop(key)):
                secret=_raw(item)
                if secret not in (None,""):self.credentials.append({"secret":str(secret),"kind":"hash" if "hash" in str(key).lower() else "password","breach":breach_name,"source":self.source})
    def title(self,section,fields,match):
        title_field=section.get("title_field")
        for raw in (fields.get(title_field),(match or {}).get(title_field)):
            for item in _items(raw):
                if _model.text(_raw(item)):return _model.text(_raw(item))
        for raw in list((match or {}).values())+list(fields.values()):
            for item in _items(raw):
                if isinstance(_raw(item),(str,int)) and _model.text(_raw(item)):return _model.text(_raw(item))
        return section.get("record_label","record")
    def record(self,section,item):
        section_id=section["id"]
        fields=dict(item.get("fields")) if isinstance(item.get("fields"),dict) else {}
        match=dict(item.get("match")) if isinstance(item.get("match"),dict) else {}
        label=self.title(section,fields,match)
        if section_id=="breaches":self.credentials_from(fields,label)
        else:self.credentials_from(fields)
        title_field=section.get("title_field")
        title_value=fields.get(title_field) or match.get(title_field)
        owner={title_field:_model.text(_raw(_items(title_value)[0]),300)} if title_field and _items(title_value) and _model.text(_raw(_items(title_value)[0])) else {}
        if "extra" in fields:fields["extra"]=self.extra(section_id,fields["extra"],label,owner)
        for field_id in list(fields):
            spec=_catalog.field(section_id+"."+str(field_id))
            if spec and spec.get("type")=="textarea":fields[field_id]=self.text_lines(_raw(fields[field_id]) if not isinstance(fields[field_id],list) else fields[field_id],label,section_id,owner)
        held_part=False
        for field_id in list(fields)+[key for key in match if key not in fields]:
            spec=_catalog.field(section_id+"."+str(field_id))
            if not spec or spec.get("type")!="email_list":continue
            kept=[]
            for entry in _items(fields.get(field_id))+[entry for entry in _items(match.get(field_id)) if field_id not in fields]:
                reason=_email_reason(_raw(entry),self.domains,self.personal)
                if not reason:
                    kept.append(entry);continue
                owner_match={key:value for key,value in match.items() if key!=field_id} or ({title_field:title_value} if title_value else {})
                part={"records":{section_id:[{"match":owner_match,"fields":dict({title_field:title_value} if title_value else {},**{field_id:[entry]})}]}} if owner_match else {}
                self.hold(reason,"value",_raw(entry),part,"email",label if title_value else "")
                held_part=True
            if field_id in fields:
                if kept:fields[field_id]=kept
                else:fields.pop(field_id,None)
            if field_id in match:
                left=[entry for entry in _items(match[field_id]) if not _email_reason(_raw(entry),self.domains,self.personal)]
                if left:match[field_id]=left
                else:match.pop(field_id,None)
        clean={"fields":fields,"match":match}
        if item.get("record_id"):clean["record_id"]=item["record_id"]
        if not fields and not match and not item.get("record_id"):return None
        if held_part and section_id=="employees" and set(fields)|set(match)<=set(NAME_ONLY_FIELDS) and not self.options.get("names_ok"):return None
        reason=self.record_reason(section_id,fields,match)
        if reason:
            self.hold(reason,"record",label,{"records":{section_id:[clean]}},self.type_of(section_id,fields))
            return None
        return self.conflicts(section,clean,label)
    def type_of(self,section_id,fields):
        if section_id=="documents" and any(_raw(item)=="Image" for item in _items(fields.get("document_type"))):return "image"
        return {"employees":"person","social_accounts":"account","identity":"username","domains":"domain","hosts":"host","asns":"asn","certificates":"certificate","documents":"document","breaches":"breach"}.get(section_id,"")
    def record_reason(self,section_id,fields,match):
        if section_id=="employees" and not self.options.get("names_ok") and set(fields)|set(match)<=set(NAME_ONLY_FIELDS):return "low_confidence"
        if section_id=="social_accounts" and self.source in ("sherlock","maigret"):
            platforms=[_model.text(_raw(item)) for item in _items(fields.get("platform"))]
            if not platforms or any(platform not in _model.WORK_PLATFORMS for platform in platforms):return "personal"
        if section_id=="domains" and self.domains:
            names=[_raw(item) for item in _items(fields.get("domain_name") or match.get("domain_name"))]
            if names and not any(_under(name,self.domains) for name in names):return "out_of_scope"
        return ""
    def conflicts(self,section,clean,label):
        existing=None
        if clean.get("record_id"):existing=_profile_model._find_record(self.profile,section["id"],clean["record_id"])
        elif clean["match"]:existing=_profile_model._match_record(self.profile,section,clean["match"])
        if existing is None:return clean
        stored=existing.get("fields") or {}
        for field_id in list(clean["fields"]):
            spec=_catalog.field(section["id"]+"."+str(field_id))
            if not spec or _values.is_list_type(spec.get("type")) or field_id==section.get("title_field") or field_id in clean["match"]:continue
            current=_model.entries(stored.get(field_id))
            items=_items(clean["fields"][field_id])
            if not current or not items:continue
            value,error,_warning=_values.normalize(spec["type"],_raw(items[-1]),spec)
            if error or spec.get("type") in ("record_ref",):continue
            if _values.dedupe_key(spec["type"],current[0].get("value"))!=_values.dedupe_key(spec["type"],value):
                self.hold("conflict","value",label+": "+str(value),{"records":{section["id"]:[{"record_id":existing["id"],"fields":{field_id:items[-1]}}]}},self.type_of(section["id"],clean["fields"]),spec.get("label",field_id)+": "+_model.stored_value(current[0])[:120]+" would be replaced")
                clean["fields"].pop(field_id,None)
        return clean
    def run(self):
        batch=copy.deepcopy({key:self.clean[key] for key in ("source","format","label","collected_at","fields","records","ports","warnings","rescan") if key in self.clean})
        batch["fields"]=self.fields(batch.get("fields") or {})
        records={}
        for section_id,items in (batch.get("records") or {}).items():
            section=_catalog.section(section_id)
            if not section or not section.get("repeatable"):
                records[section_id]=items;continue
            kept=[]
            for item in _items(items):
                if not isinstance(item,dict):
                    kept.append(item);continue
                found=self.record(section,item)
                if found is not None:kept.append(found)
            if kept:records[section_id]=kept
        batch["records"]=records
        for item in _items(self.clean.get("held")):
            if isinstance(item,dict) and item.get("reason") in _held.REASONS:
                batch_part=item.get("batch") if isinstance(item.get("batch"),dict) else {}
                if _model.text(item.get("kind"),30).lower()=="gps" and self.settings["keep_gps"] and isinstance(batch_part.get("records"),dict) and batch_part["records"]:
                    for section_id,parts in batch_part["records"].items():
                        if _catalog.section(section_id) and isinstance(parts,list):batch["records"].setdefault(section_id,[]).extend(copy.deepcopy(part) for part in parts if isinstance(part,dict))
                    continue
                self.hold(item["reason"],_model.text(item.get("kind"),30).lower() or "value",_model.text(item.get("label"),300),batch_part,_model.text(item.get("type"),30).lower(),_model.text(item.get("detail"),300))
        for item in _items(self.clean.get("credentials"))[:CREDENTIALS_MAX]:
            if not isinstance(item,dict) or not (item.get("secret") or item.get("username")):continue
            reason=_model.text(item.get("held_reason"),40).lower()
            if reason:
                user=_model.text(item.get("username"),200)
                self.hold(reason if reason in _held.REASONS else "personal","credential",(user[:1]+"***"+("@"+user.rpartition("@")[2] if "@" in user else "")) if user else "credential",{},"",CREDENTIAL_HELD_DETAIL)
                continue
            self.credentials.append({key:value for key,value in item.items() if key!="held_reason"}|{"source":_model.text(item.get("source"),40) or self.source})
        self.counts["credentials"]=len(self.credentials)
        self.counts["dropped"]=self.dropped
        return {"batch":batch,"held":self.held,"credentials":self.credentials[:CREDENTIALS_MAX],"dropped":self.dropped,"counts":self.counts}
def screen(row,clean,options=None):return _Screen(row,clean,options or {}).run()
def prepare(workspace_id,row,clean):
    require_write(workspace_id,row.get("id",""))
    return screen(row,clean)
def preview_summary(screened,workspace_id="",target_id=""):
    return {"held":len(screened["held"]),"held_reasons":{key:value for key,value in screened["counts"].items() if key in _held.REASONS and value},"held_rows":[{"reason":item["reason"],"reason_text":_held.REASON_TEXT[item["reason"]],"kind":item["kind"],"label":item["label"]} for item in screened["held"][:PREVIEW_HELD_MAX]],"credentials":len(screened["credentials"]),"dropped":screened["dropped"],"authorization":authorization(workspace_id,target_id) if workspace_id and target_id else None}
def review_wanted(clean):return bool(clean.get("unchecked")) and _model.settings()["review_tool_results"]=="always"
def decorate(row,import_id,confidence,unchecked):
    profile=_profile_model.ensure_profile(row)
    marked=0
    def mark(item):
        if "confidence" not in item:_profile_model.set_confidence(item,confidence)
        if unchecked:item["unchecked"]=True
        return 1
    for stored in profile["fields"].values():
        for entry in _model.entries(stored):
            if entry.get("import_id")==import_id:marked+=mark(entry)
    for records in profile["records"].values():
        for record in records or []:
            if not isinstance(record,dict):continue
            if record.get("import_id")==import_id:marked+=mark(record)
            for stored in (record.get("fields") or {}).values():
                for entry in _model.entries(stored):
                    if entry.get("import_id")==import_id:marked+=mark(entry)
    return marked
def _store_credentials(workspace_id,target_id,credentials,source,import_id=""):
    if not credentials:return {"ids":[],"new_ids":[],"by_breach":{}}
    from Cores.Services import loot_service as _loot
    items=[{"kind":item.get("kind") or "","username":item.get("username") or "","secret":item.get("secret") or "","hash_type":item.get("hash_type") or "","source":item.get("source") or source,"note":_loot.OSINT_NOTE} for item in credentials]
    result=_loot.add_bulk(items,target_id,source,workspace_id,import_id)
    by_breach={}
    for item,loot_id in zip(credentials,result.get("ids") or []):
        if loot_id is None:continue
        if item.get("breach"):by_breach.setdefault(str(item["breach"]).lower(),[]).append(str(loot_id))
    return {"ids":[str(loot_id) for loot_id in result.get("ids") or [] if loot_id is not None],"new_ids":list(result.get("new_ids") or []),"by_breach":by_breach}
def _attach_loot(batch,by_breach):
    if not by_breach:return
    for item in (batch.get("records") or {}).get("breaches") or []:
        if not isinstance(item,dict) or not isinstance(item.get("fields"),dict):continue
        names=[str(_raw(entry)).lower() for entry in _items(item["fields"].get("breach_name") or (item.get("match") or {}).get("breach_name"))]
        ids=[loot_id for name in names for loot_id in by_breach.get(name,[])]
        if ids:item["fields"]["loot_ids"]=_items(item["fields"].get("loot_ids"))+ids
RAW_SECRET_MIN=4
RAW_REDACTION="[redacted]"
RAW_NOTE="Passwords, hashes, tokens and other secrets were removed from this output before it was sealed."
def batch_secrets(clean,screened=None):
    found=set()
    def take(value):
        for item in _items(value):
            text=str(_raw(item) if _raw(item) is not None else "").strip()
            if len(text)>=RAW_SECRET_MIN:found.add(text)
    for source in (clean.get("credentials"),(screened or {}).get("credentials")):
        for item in _items(source):
            if isinstance(item,dict):take(item.get("secret"))
    for items in (clean.get("records") or {}).values():
        for item in _items(items):
            for part in ((item.get("fields"),item.get("match")) if isinstance(item,dict) else ()):
                for key,value in (part.items() if isinstance(part,dict) else ()):
                    if str(key).lower() in CREDENTIAL_KEYS:take(value)
    return sorted(found,key=len,reverse=True)
def redact_raw(text,secrets=()):
    from Cores.Services import terminal_service as _terminal
    safe,hits=_terminal.redact_secrets(str(text or ""))
    count=sum(int(item.get("count",0) or 0) for item in hits)
    safe=_terminal.scrub_known_secrets(safe)
    for secret in secrets:
        if secret in safe:
            count+=safe.count(secret);safe=safe.replace(secret,RAW_REDACTION)
    return safe,count
def _store_raw(clean,authorization_state,secrets=()):
    raw=clean.get("raw_output")
    if not isinstance(raw,str) or not raw.strip():return ""
    try:
        from Cores.Services import evidence_service as _evidence
        safe,count=redact_raw(raw[:RAW_OUTPUT_MAX],secrets)
        if not safe.strip():return ""
        saved=_evidence.save_text({"content":safe,"redacted":count,"notes":RAW_NOTE,"title":("OSINT output: "+(clean.get("label") or clean.get("source") or "import"))[:200],"source":"osint","tags":["osint",clean.get("source") or "osint","secrets-removed"],"project_uid":authorization_state.get("project_uid","")})
        return str(saved.get("uid") or "")
    except Exception:return ""
def _undo_side_stores(loot_ids,evidence_uid):
    try:
        from Cores.Services import loot_service as _loot
        _loot.purge(loot_ids)
    except Exception:pass
    if not evidence_uid:return
    try:
        from Cores.Services import evidence_service as _evidence
        _evidence.delete(evidence_uid)
        with _model.connection() as con:con.execute("DELETE FROM RecycleBin WHERE entity_type=? AND entity_key=?",(_evidence.RECYCLE_TYPE,evidence_uid))
    except Exception:pass
def _project_event(workspace_id,target_id,summary):
    try:
        from Cores.Services import osint_glue as _glue
        _glue.project_event_import(workspace_id,target_id,summary)
    except Exception:pass
def commit(store,target_id,clean,by="operator",screen_batch=True,unchecked=None,options=None,project_event=True):
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import import_log as _import_log
    from Cores.Services.profiles import ingest as _ingest
    workspace_id=store.profile_id
    state=require_write(workspace_id,target_id)
    row=_ingest._row_of(store,target_id)
    screened=screen(row,clean,options) if screen_batch else {"batch":copy.deepcopy(clean),"held":[],"credentials":[],"dropped":0,"counts":{}}
    review=unchecked if unchecked is not None else _model.settings()["review_tool_results"]=="always"
    confidence=clean.get("confidence") or _model.default_confidence(clean["source"])
    loot=_store_credentials(workspace_id,target_id,screened["credentials"],clean["source"])
    _attach_loot(screened["batch"],loot["by_breach"])
    evidence_uid=_store_raw(clean,state,batch_secrets(clean,screened))
    config=_element_config.load()
    snapshots={}
    def change(work):
        snapshots["before"]=_history.snapshot(work)
        import_id=_profile_model.add_import(work,clean["source"],clean["format"],clean["label"],by)
        result=_ingest.run(work,screened["batch"],import_id,config)
        _profile_model.set_import_counts(work,import_id,_ingest._import_counts(result["counts"]))
        _import_log.remember_stale(work,import_id,result["stale_ids"])
        meta=_import_log.find(work,import_id)
        if meta is not None:
            meta["osint"]={"held":len(screened["held"]),"credentials":len(loot["ids"])}
            if evidence_uid:meta["evidence_uid"]=evidence_uid
        decorate(work,import_id,confidence,review)
        snapshots["after"]=_history.snapshot(work)
        result["import_id"]=import_id
        return result
    ok,message,result=store.mutate(target_id,change,clean["source"])
    if not ok:
        _undo_side_stores(loot["new_ids"],evidence_uid)
        raise ValueError(message)
    with _model.connection() as con:
        held_result=_held.add_many(workspace_id,target_id,screened["held"],clean["source"],result["import_id"],con)
        changes=_history.record(workspace_id,target_id,_history.diff(snapshots["before"],snapshots["after"]),clean["source"],result["import_id"],by if by in _history.BY else "operator",con)
    _event_triggers.held_added(workspace_id,target_id,held_result["held"],clean["source"])
    counts=result["counts"]
    _audit("osint_import",tool=str(clean["source"]).replace("_","-"),profile=target_id,source=_import_source(by,clean),counts={"values":counts["values_new"],"records":counts["records_new"]+counts["records_updated"],"held":held_result["held"],"credential":len(loot["ids"])})
    summary={"target_id":target_id,"import_id":result["import_id"],"source":clean["source"],"format":clean["format"],"counts":counts,"invalid":result["invalid"][:50],"warnings":result["warnings"][:50],"osint":{"held":held_result["held"],"held_reasons":{key:value for key,value in screened["counts"].items() if key in _held.REASONS and value},"credentials":len(loot["ids"]),"loot_ids":loot["ids"],"dropped":screened["dropped"],"evidence_uid":evidence_uid,"history":changes,"unchecked":bool(review)}}
    if project_event:_project_event(workspace_id,target_id,summary)
    return summary
