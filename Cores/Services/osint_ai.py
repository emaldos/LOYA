import contextvars,ipaddress,re,secrets
from Cores.Services import osint_privacy as _privacy
MODES=_privacy.AI_MODES
LOCAL_PROVIDERS=("ollama","lmstudio")
PERSONAL_SECTIONS=("employees","social_accounts","identity","ad_users")
KEEP_TYPES=("select","multi_select","date","number","record_ref","record_ref_list","boolean","checkbox")
KEEP_FIELDS=("job_title","other_platform","domain_or_tenant","recovery_policy","retention_period","redacted_evidence_reference","business_roles","groups")
RECORD_FIELDS={"documents":("authors","internal_paths")}
TYPE_KINDS={"person":"name","email":"email","phone":"phone","username":"handle","account":"handle"}
HELD_TYPE_KINDS={"email":"email","person":"name","phone":"phone","username":"handle","account":"handle"}
PSEUDONYM_PREFIX={"name":"person","phone":"phone","handle":"handle","url":"link","value":"value"}
NOTE={"never":"Personal values (names, work emails, phones, handles) are masked for AI: Settings > Security > OSINT and privacy, Personal data sent to AI.","pseudonymized":"Personal values are replaced by pseudonyms that stay the same for this session; the real values never leave LOYA NG.","local_only":"Real personal values are shown because the AI runs on this computer (Ollama or LM Studio)."}
SUBSTRING_MIN=4
VALUES_MAX=20000
_EMAIL_RX=re.compile(r"(?<![\w.+-])([A-Za-z0-9._%+'-]{1,64})@((?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24})(?![\w-])")
_PROVIDER=contextvars.ContextVar("loya_osint_ai_provider",default=None)
_SESSION_KEY=secrets.token_bytes(32)
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _local_host(host):
    name=_text(host).rsplit("@",1)[-1]
    if name.startswith("["):name=name[1:].split("]",1)[0]
    elif name.count(":")==1:name=name.split(":",1)[0]
    name=name.lower()
    if name in ("localhost","localhost.localdomain"):return True
    try:return ipaddress.ip_address(name).is_loopback
    except ValueError:return False
def provider_state(provider_kind,config=None):
    kind=_text(provider_kind).lower()
    config=config if isinstance(config,dict) else {}
    word=kind
    if kind=="api":word=_text(config.get("provider_kind")).lower() or "api"
    local=kind in LOCAL_PROVIDERS and _local_host(_text(config.get("host")) or "localhost") and not re.search(r"(^|[:\-])cloud$",_text(config.get("model")))
    return {"provider":word or "other","local":bool(local)}
def use_provider(provider_kind,config=None):return _PROVIDER.set(provider_state(provider_kind,config))
def reset_provider(token):
    try:_PROVIDER.reset(token)
    except Exception:pass
def current_provider():
    try:
        from Cores.Services import ai_service as _ai
        client=_ai.current_client()
    except Exception:client=None
    if client:return {"provider":_text((client or {}).get("provider")).lower() or "other","local":False,"external":True}
    state=_PROVIDER.get()
    if state:return dict(state,external=False)
    return {"provider":"other","local":False,"external":False}
def setting_mode():
    mode=_privacy.settings().get("ai_personal")
    return mode if mode in MODES else "never"
def effective_mode(state=None):
    mode=setting_mode()
    state=state or current_provider()
    if mode=="local_only" and not state.get("local"):return "never"
    return mode
def _pseudonym(kind,value):
    from Cores.Services.ai_futures import models as _models
    return _models.pseudonym("osint-"+kind,_text(value).lower(),_SESSION_KEY,12)
class Masker:
    def __init__(self,mode=None):
        self.mode=mode if mode in MODES else effective_mode()
        self.real=self.mode=="local_only"
        self.values={}
        self.pattern=None
        self.lower={}
    def replace(self,value,kind="value"):
        text=_text(value)
        if self.real or not text:return value if self.real else text
        if text in self.values:return self.values[text]
        if self.mode=="pseudonymized":out=self._pseudonym(text,kind)
        else:out=_privacy.mask_value(text,kind if kind in ("email","phone","name","url") else "handle")
        if len(self.values)<VALUES_MAX:
            self.values[text]=out;self.pattern=None
        return out
    def _pseudonym(self,text,kind):
        if kind=="email" or (kind=="value" and _EMAIL_RX.fullmatch(text)):
            found=_EMAIL_RX.fullmatch(text)
            if found:return "user-"+_pseudonym("email",text)+"@"+found.group(2).lower()
        if kind=="url":
            scheme,separator,rest=text.partition("://")
            if separator:return scheme+"://"+rest.split("/",1)[0].rsplit("@",1)[-1]+"/link-"+_pseudonym("url",text)
        if kind=="email":kind="handle"
        return PSEUDONYM_PREFIX.get(kind,"value")+"-"+_pseudonym(kind,text)
    def learn(self,value,kind="value"):
        if self.real:return
        if isinstance(value,(list,tuple)):
            for item in value:self.learn(item,kind)
            return
        if isinstance(value,dict):
            self.learn(value.get("value"),kind)
            return
        if isinstance(value,str) and _text(value):self.replace(value,kind)
    def learn_row(self,row):
        if self.real or not isinstance(row,dict):return self
        profile=row.get("profile") if isinstance(row.get("profile"),dict) else {}
        from Cores.Services.profiles import catalog as _catalog
        for path,stored in (profile.get("fields") or {}).items():
            if path in _privacy.personal_fields():self.learn(stored,_privacy.FIELD_KINDS.get(path,"value"))
        records=profile.get("records") if isinstance(profile.get("records"),dict) else {}
        for section_id in PERSONAL_SECTIONS:
            for record in records.get(section_id) or []:
                if not isinstance(record,dict):continue
                for field_id,stored in (record.get("fields") or {}).items():
                    path=section_id+"."+str(field_id)
                    spec=_catalog.field(path) or {}
                    if path not in _privacy.FIELD_KINDS and (field_id in KEEP_FIELDS or spec.get("type") in KEEP_TYPES):continue
                    self.learn(stored,_privacy.FIELD_KINDS.get(path,"value"))
                for item in record.get("extra") or []:
                    if isinstance(item,dict):self.learn(item.get("value"),"value")
        for section_id,names in RECORD_FIELDS.items():
            for record in records.get(section_id) or []:
                fields=record.get("fields") if isinstance(record,dict) and isinstance(record.get("fields"),dict) else {}
                for name in names:self.learn(fields.get(name),"name" if name=="authors" else "value")
        return self
    def _regex(self):
        if self.pattern is None:
            words=sorted((value for value in self.values if len(value)>=SUBSTRING_MIN),key=len,reverse=True)
            self.lower={value.lower():self.values[value] for value in words}
            self.pattern=re.compile("(?<![\\w])("+"|".join(re.escape(value) for value in words)+")(?![\\w])",re.I) if words else False
        return self.pattern
    def text(self,value):
        if self.real or not isinstance(value,str) or not value:return value
        if value in self.values:return self.values[value]
        pattern=self._regex()
        out=pattern.sub(lambda match:self.lower.get(match.group(0).lower(),match.group(0)),value) if pattern else value
        return _EMAIL_RX.sub(lambda match:self.replace(match.group(0),"email"),out)
    def scrub(self,value):
        if self.real:return value
        if isinstance(value,str):return self.text(value)
        if isinstance(value,list):return [self.scrub(item) for item in value]
        if isinstance(value,tuple):return [self.scrub(item) for item in value]
        if isinstance(value,dict):return {key:self.scrub(item) for key,item in value.items()}
        return value
    def notice(self):return {"mode":self.mode,"setting":setting_mode(),"note":NOTE[self.mode]}
def masker_for(row=None,mode=None):return Masker(mode).learn_row(row) if row is not None else Masker(mode)
def _path_kind(path):
    path=_text(path)
    if path in _privacy.FIELD_KINDS:return _privacy.FIELD_KINDS[path]
    section,_dot,field_id=path.partition(".")
    if section in RECORD_FIELDS and field_id in RECORD_FIELDS[section]:return "name" if field_id=="authors" else "value"
    if path in _privacy.personal_fields():return "value"
    if section in PERSONAL_SECTIONS and field_id not in KEEP_FIELDS:
        from Cores.Services.profiles import catalog as _catalog
        spec=_catalog.field(path) or {}
        if spec.get("type") not in KEEP_TYPES:return "value"
    return ""
def mask_entity(masker,entity):
    if masker.real or not isinstance(entity,dict):return entity
    out=dict(entity)
    kind=TYPE_KINDS.get(out.get("type"))
    if kind:out["label"]=masker.replace(out.get("label"),kind)
    fields={}
    section=_text(out.get("section"))
    for field_id,value in (out.get("fields") or {}).items():
        path_kind=_path_kind(section+"."+str(field_id)) if section else ""
        if field_id=="value" and kind:fields[field_id]=[masker.replace(item,kind) for item in value] if isinstance(value,list) else masker.replace(value,kind)
        elif path_kind:fields[field_id]=[masker.replace(item,path_kind) for item in value] if isinstance(value,list) else masker.replace(value,path_kind)
        else:fields[field_id]=value
    out["fields"]=fields
    out.pop("key",None)
    return masker.scrub(out)
def mask_change(masker,item):
    if masker.real or not isinstance(item,dict):return item
    out=dict(item)
    kind=_path_kind(out.get("path"))
    if kind:
        for key in ("old_value","new_value"):
            if out.get(key):out[key]=masker.replace(out[key],kind)
    type_kind=TYPE_KINDS.get(out.get("type"))
    if type_kind and out.get("label"):out["label"]=masker.replace(out["label"],type_kind)
    return masker.scrub(out)
def mask_held(masker,item):
    if masker.real or not isinstance(item,dict):return item
    out={key:value for key,value in item.items() if key!="batch"}
    kind=HELD_TYPE_KINDS.get(_text(out.get("type")).lower())
    if out.get("kind")=="credential":kind=None
    elif kind is None and out.get("reason") in ("personal","out_of_scope") and out.get("kind")=="value":kind="value"
    if kind and out.get("label"):out["label"]=masker.replace(out["label"],kind)
    return masker.scrub(out)
def mask_profile_view(view,row,mode=None):
    masker=masker_for(row,mode)
    if masker.real or not isinstance(view,dict):return view
    out=dict(view)
    fields=out.get("fields") if isinstance(out.get("fields"),dict) else {}
    out["fields"]={path:([masker.replace(item,_path_kind(path)) for item in value] if isinstance(value,list) else masker.replace(value,_path_kind(path))) if _path_kind(path) and value not in (None,"") else value for path,value in fields.items()}
    records=out.get("records") if isinstance(out.get("records"),dict) else {}
    masked_records={}
    for section_id,page in records.items():
        if not isinstance(page,dict) or section_id not in PERSONAL_SECTIONS+tuple(RECORD_FIELDS):
            masked_records[section_id]=page;continue
        items=[]
        for record in page.get("items") or []:
            if not isinstance(record,dict):
                items.append(record);continue
            record=dict(record)
            record_fields=record.get("fields") if isinstance(record.get("fields"),dict) else {}
            record["fields"]={field_id:([masker.replace(item,_path_kind(section_id+"."+field_id)) for item in value] if isinstance(value,list) else masker.replace(value,_path_kind(section_id+"."+field_id))) if _path_kind(section_id+"."+field_id) and value not in (None,"") and not isinstance(value,dict) else value for field_id,value in record_fields.items()}
            items.append(record)
        masked_records[section_id]=dict(page,items=items)
    out["records"]=masked_records
    out=masker.scrub(out)
    out["osint_personal"]=masker.notice()
    return out
READ_PROBE_TOOL="osint_entities"
EVIDENCE_NOTE="This is raw OSINT tool output. It can hold personal data, so its text is not sent to the AI. Read the profile through the osint tools instead."
def osint_read_denied():
    try:
        from Cores.Services import ai_service as _ai
        return _ai.tool_decision(READ_PROBE_TOOL)=="deny"
    except Exception:return True
def side_mode():return "never" if osint_read_denied() else effective_mode()
def side_masker(row=None):return masker_for(row,side_mode())
def is_osint_evidence(evidence):
    if not isinstance(evidence,dict):return False
    meta=evidence.get("meta") if isinstance(evidence.get("meta"),dict) else {}
    tags=meta.get("tags") if isinstance(meta.get("tags"),list) else []
    return _text(evidence.get("source")).lower()=="osint" or any(_text(tag).lower()=="osint" for tag in tags)
def evidence_text_allowed():return side_mode()=="local_only"
def audit_read(target_id,masker,counts,state=None):
    state=state or current_provider()
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event("osint_ai_read",True,profile=target_id,mode=masker.mode,provider=state.get("provider") or "other",counts=counts)
    except Exception:pass
