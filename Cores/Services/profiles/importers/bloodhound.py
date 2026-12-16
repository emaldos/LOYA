import io,json,re,struct,zipfile,zlib
from datetime import datetime,timezone
FORMAT="bloodhound"
ZIP_MEMBERS_MAX=64
ZIP_MEMBER_MAX=32*1024*1024
ZIP_TOTAL_MAX=64*1024*1024
ZIP_RATIO_MAX=200
OBJECTS_MAX=50000
EDGES_MAX=100000
RECORD_EDGES_MAX=1000
NAME_MAX=300
SPNS_MAX=50
KINDS=("users","groups","computers","domains")
SKIPPED_KINDS=("gpos","ous","containers","certtemplates","rootcas","aiacas","enterprisecas","ntauthstores","issuancepolicies","azure")
RIGHTS=("GenericAll","GenericWrite","WriteDacl","WriteOwner","Owns","ForceChangePassword","AddMember","AllExtendedRights","DCSync")
DCSYNC_PARTS=("GetChanges","GetChangesAll")
SECTIONS={"users":"ad_users","groups":"ad_groups","computers":"ad_computers","domains":"ad_domains"}
TITLE_FIELDS={"ad_users":"account_name","ad_groups":"group_name","ad_computers":"computer_name","ad_domains":"domain_name"}
TYPE_WORDS={"user":"users","users":"users","group":"groups","groups":"groups","computer":"computers","computers":"computers","domain":"domains","domains":"domains"}
ZIP_ERRORS=(zipfile.BadZipFile,zlib.error,struct.error,RuntimeError,ValueError,OSError,EOFError,NotImplementedError,KeyError,IndexError,OverflowError)
_SID_RX=re.compile(r"^(?:[A-Z0-9.-]{1,255}-)?S-1-[0-9-]{1,200}$",re.I)
_UNSAFE_NAME_RX=re.compile(r"(^|[\\/])\.\.([\\/]|$)|^[\\/]|^[A-Za-z]:")
def _text(value,limit=NAME_MAX):return " ".join(str(value if value is not None else "").split())[:limit]
def _dict(value):return value if isinstance(value,dict) else {}
def _list(value):return value if isinstance(value,list) else []
def _yes_no(value):return "Yes" if value is True else "No" if value is False else ""
def _date(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or value<=0:return ""
    try:return datetime.fromtimestamp(min(float(value),253402214400.0),timezone.utc).date().isoformat()
    except (OverflowError,OSError,ValueError):return ""
def _sid(value):
    text=_text(value,260).upper()
    return text if _SID_RX.match(text) else ""
def looks_like(item):
    if not isinstance(item,dict):return False
    meta=_dict(item.get("meta"))
    kind=str(meta.get("type") or "").lower()
    return kind in KINDS+SKIPPED_KINDS and (isinstance(item.get("data"),list) or isinstance(item.get(kind),list))
def _documents_from_zip(raw,warnings):
    try:archive=zipfile.ZipFile(io.BytesIO(raw))
    except ZIP_ERRORS as error:raise ValueError("The BloodHound zip could not be opened (%s)."%str(error)[:120]) from None
    documents=[];total=0
    with archive:
        members=archive.infolist()
        if len(members)>ZIP_MEMBERS_MAX:raise ValueError("The BloodHound zip holds more than %d files."%ZIP_MEMBERS_MAX)
        for member in members:
            name=member.filename
            if member.is_dir():continue
            if _UNSAFE_NAME_RX.search(name) or "\x00" in name:
                warnings.append({"path":"bloodhound","value":_text(name,200),"reason":"A file name that points outside the zip: skipped"});continue
            if not name.lower().endswith(".json"):
                warnings.append({"path":"bloodhound","value":_text(name,200),"reason":"Not a JSON file: skipped"});continue
            if member.flag_bits&0x1:raise ValueError("The BloodHound zip is protected with a password. Export it again without one.")
            if member.file_size>ZIP_MEMBER_MAX or total+member.file_size>ZIP_TOTAL_MAX:raise ValueError("The BloodHound zip unpacks to more than %d MB."%(ZIP_TOTAL_MAX//(1024*1024)))
            if member.compress_size and member.file_size/member.compress_size>ZIP_RATIO_MAX:raise ValueError("The BloodHound zip is packed too tightly to be a real collection (a zip bomb guard).")
            try:
                with archive.open(member) as handle:data=handle.read(ZIP_MEMBER_MAX+1)
            except ZIP_ERRORS as error:raise ValueError("A file in the BloodHound zip could not be read (%s)."%str(error)[:120]) from None
            if len(data)>ZIP_MEMBER_MAX or total+len(data)>ZIP_TOTAL_MAX:raise ValueError("The BloodHound zip unpacks to more than %d MB."%(ZIP_TOTAL_MAX//(1024*1024)))
            total+=len(data)
            documents.append((name,data.decode("utf-8-sig","replace")))
    if not documents:raise ValueError("The zip holds no BloodHound JSON files.")
    return documents
def _load(name,text,warnings):
    try:value=json.loads(text)
    except (ValueError,RecursionError):
        warnings.append({"path":"bloodhound","value":_text(name,200),"reason":"Not valid JSON: skipped"});return None
    if not looks_like(value):
        warnings.append({"path":"bloodhound","value":_text(name,200),"reason":"Not a BloodHound users, groups, computers or domains file: skipped"});return None
    return value
class _Graph:
    def __init__(self,warnings):
        self.objects={kind:[] for kind in KINDS}
        self.names={}
        self.warnings=warnings
        self.edge_total=0
        self.object_total=0
        self.dropped_edges=0
    def add_document(self,document):
        meta=_dict(document.get("meta"))
        kind=str(meta.get("type") or "").lower()
        items=document.get("data") if isinstance(document.get("data"),list) else _list(document.get(kind))
        if kind in SKIPPED_KINDS:
            if items:self.warnings.append({"path":"bloodhound","value":"%d %s"%(len(items),kind),"reason":"LOYA does not import this BloodHound object type"})
            return
        for item in items:
            if not isinstance(item,dict):continue
            if self.object_total>=OBJECTS_MAX:
                self.warnings.append({"path":"bloodhound","value":kind,"reason":"More than %d objects: the rest was skipped"%OBJECTS_MAX});return
            properties=_dict(item.get("Properties"))
            sid=_sid(item.get("ObjectIdentifier") or properties.get("objectid") or properties.get("objectsid"))
            name=_text(properties.get("name"))
            if not name and not sid:continue
            self.objects[kind].append((sid,name,item,properties));self.object_total+=1
            if sid and name:self.names[sid]=name
    def label(self,sid):return self.names.get(sid,sid)
    def take(self,count=1):
        if self.edge_total+count>EDGES_MAX:
            self.dropped_edges+=count;return False
        self.edge_total+=count;return True
def _members(raw):
    out=[]
    for member in _list(raw):
        member=_dict(member)
        sid=_sid(member.get("ObjectIdentifier") or member.get("MemberId") or member.get("MemberSid"))
        if sid:out.append(sid)
    return out
def _results(raw):
    if isinstance(raw,dict):return _list(raw.get("Results"))
    return _list(raw)
def _session_users(item):
    out=[]
    for key in ("Sessions","PrivilegedSessions","RegistrySessions"):
        for session in _results(item.get(key)):
            sid=_sid(_dict(session).get("UserSID") or _dict(session).get("UserId"))
            if sid and sid not in out:out.append(sid)
    return out
def _rights(graph,item):
    found={}
    for ace in _list(item.get("Aces")):
        ace=_dict(ace)
        sid=_sid(ace.get("PrincipalSID"));right=_text(ace.get("RightName"),60)
        if not sid or not right:continue
        found.setdefault(sid,set()).add(right)
    out=[]
    for sid in sorted(found):
        rights=found[sid]
        if all(part in rights for part in DCSYNC_PARTS):rights=rights|{"DCSync"}
        for right in RIGHTS:
            if right in rights:out.append("%s: %s"%(right,graph.label(sid)))
    return out
def _cap(graph,values,record_label):
    values=list(dict.fromkeys(value for value in values if value))
    if len(values)>RECORD_EDGES_MAX:
        graph.warnings.append({"path":"bloodhound","value":_text(record_label,200),"reason":"More than %d links on one object: the rest was skipped"%RECORD_EDGES_MAX})
        values=values[:RECORD_EDGES_MAX]
    if not graph.take(len(values)):return []
    return values
def _put(fields,key,value):
    if value not in ("",None,[]):fields[key]=value
def _match(sid,section,name):return {"object_sid":sid} if sid else {TITLE_FIELDS[section]:name}
def _user(graph,sid,name,item,properties,primary):
    fields={}
    _put(fields,"account_name",name or sid)
    _put(fields,"sam_account_name",_text(properties.get("samaccountname"),120))
    _put(fields,"display_name",_text(properties.get("displayname")))
    _put(fields,"domain",_text(properties.get("domain"),255))
    _put(fields,"object_sid",sid)
    _put(fields,"enabled",_yes_no(properties.get("enabled")))
    _put(fields,"admin_count",_yes_no(properties.get("admincount")))
    _put(fields,"has_spn",_yes_no(properties.get("hasspn")))
    _put(fields,"service_principal_names",[_text(spn,255) for spn in _list(properties.get("serviceprincipalnames"))[:SPNS_MAX] if _text(spn,255)])
    _put(fields,"dont_require_preauth",_yes_no(properties.get("dontreqpreauth")))
    _put(fields,"unconstrained_delegation",_yes_no(properties.get("unconstraineddelegation")))
    _put(fields,"password_last_set",_date(properties.get("pwdlastset")))
    _put(fields,"last_logon",_date(properties.get("lastlogontimestamp") or properties.get("lastlogon")))
    if primary:_put(fields,"primary_group",graph.label(primary))
    _put(fields,"control_from",_cap(graph,_rights(graph,item),name))
    return {"match":_match(sid,"ad_users",name),"fields":fields}
def _group(graph,sid,name,item,properties):
    fields={}
    _put(fields,"group_name",name or sid)
    _put(fields,"domain",_text(properties.get("domain"),255))
    _put(fields,"object_sid",sid)
    _put(fields,"high_value",_yes_no(properties.get("highvalue") if "highvalue" in properties else properties.get("admincount")))
    members=_cap(graph,[graph.label(member) for member in _members(item.get("Members"))],name)
    _put(fields,"members",members)
    if members:fields["member_count"]=len(members)
    _put(fields,"control_from",_cap(graph,_rights(graph,item),name))
    return {"match":_match(sid,"ad_groups",name),"fields":fields}
def _computer(graph,sid,name,item,properties):
    fields={}
    _put(fields,"computer_name",name or sid)
    _put(fields,"domain",_text(properties.get("domain"),255))
    _put(fields,"object_sid",sid)
    _put(fields,"operating_system",_text(properties.get("operatingsystem"),200))
    _put(fields,"enabled",_yes_no(properties.get("enabled")))
    _put(fields,"unconstrained_delegation",_yes_no(properties.get("unconstraineddelegation")))
    _put(fields,"laps",_yes_no(properties.get("haslaps")))
    _put(fields,"local_admins",_cap(graph,[graph.label(member) for member in _members(_results(item.get("LocalAdmins")) or _results(item.get("LocalGroups")))],name))
    _put(fields,"sessions",_cap(graph,[graph.label(user) for user in _session_users(item)],name))
    _put(fields,"control_from",_cap(graph,_rights(graph,item),name))
    return {"match":_match(sid,"ad_computers",name),"fields":fields}
def _domain(graph,sid,name,item,properties):
    fields={}
    _put(fields,"domain_name",name or sid)
    _put(fields,"domain_sid",sid)
    _put(fields,"functional_level",_text(properties.get("functionallevel"),60))
    _put(fields,"control_from",_cap(graph,_rights(graph,item),name))
    return {"match":{"domain_name":name} if name else {"domain_sid":sid},"fields":fields}
def documents(text,unpack):
    warnings=[]
    found=unpack(text)
    if found is not None:
        kind,raw=found
        if kind!="zip":raise ValueError("This file is not a BloodHound zip or JSON file.")
        pairs=_documents_from_zip(raw,warnings)
    else:pairs=[("input",text)]
    loaded=[value for value in (_load(name,body,warnings) for name,body in pairs) if value is not None]
    if not loaded:raise ValueError("This is not BloodHound output (users, groups, computers or domains JSON from SharpHound or bloodhound-python).")
    return loaded,warnings
def parse(text,collector,options=None,unpack=None):
    loaded,warnings=documents(text,unpack or (lambda value:None))
    graph=_Graph(warnings)
    for document in loaded:graph.add_document(document)
    records={section:[] for section in SECTIONS.values()}
    domains=set()
    for sid,name,item,properties in graph.objects["users"]:
        records["ad_users"].append(_user(graph,sid,name,item,properties,_sid(item.get("PrimaryGroupSID") or properties.get("primarygroupsid"))))
        domains.add(_text(properties.get("domain"),255).lower())
    for sid,name,item,properties in graph.objects["groups"]:
        records["ad_groups"].append(_group(graph,sid,name,item,properties));domains.add(_text(properties.get("domain"),255).lower())
    for sid,name,item,properties in graph.objects["computers"]:
        records["ad_computers"].append(_computer(graph,sid,name,item,properties));domains.add(_text(properties.get("domain"),255).lower())
    for sid,name,item,properties in graph.objects["domains"]:
        records["ad_domains"].append(_domain(graph,sid,name,item,properties));domains.add(name.lower())
    if graph.dropped_edges:warnings.append({"path":"bloodhound","value":"%d links"%graph.dropped_edges,"reason":"More than %d links in one import: the rest was skipped"%EDGES_MAX})
    fields={}
    names=sorted(name for name in domains if name and "." in name)
    if names:fields={"identity_policy.ad_domain_fqdns":names,"identity_policy.directory_services":["Active Directory"]}
    if not any(records.values()):warnings.append({"path":"bloodhound","value":"","reason":"The BloodHound files hold no users, groups, computers or domains"})
    return {"records":{section:items for section,items in records.items() if items},"fields":fields,"warnings":warnings[:500],"held":[],"credentials":[]}
