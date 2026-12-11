import copy,re
from Cores.Services import osint_privacy as _privacy
TERM_FIELDS={"employees.full_name":"name","employees.preferred_name":"name","employees.manager":"name","employees.work_emails":"email","employees.work_phones":"phone","employees.work_account_names":"handle","social_accounts.account_name":"handle","social_accounts.handle":"handle","social_accounts.employee":"name","identity.account_name":"handle","identity.account_owner":"name","documents.authors":"name","breaches.affected_employees":"name","breaches.affected_accounts":"handle","company.business_emails":"email","company.main_phone_numbers":"phone"}
TERM_KINDS=("name","handle","phone")
NAME_MIN=3
HANDLE_MIN=4
PHONE_DIGITS_MIN=6
TERMS_MAX=5000
GENERIC_HANDLES=frozenset(("admin","administrator","root","guest","user","users","test","support","info","contact","service","system","default","everyone","anonymous","nobody"))
KEEP_KEYS=frozenset(("uid","id","severity","status","cvss_vector","cvss_score","cwe","owasp","likelihood","template_id","position","kind","type","created_at","updated_at","state","version","v","format","app","sha256","hash","evidence_uid","report_id","finding_uid","asset_uid","target_uid","profile_id","workspace_id","color","mode"))
OSINT_SOURCES_FALLBACK=("theharvester","holehe","sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail","osint","amass","subfinder","assetfinder","crtsh","dnsx")
IDENTITY_RULE_TYPES=("email","username")
_TAG=re.compile(r"(<[^>]*>)")
_EMAIL=re.compile(r"[A-Za-z0-9._%+'*-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}")
_EMAIL_MASKED=re.compile(r"^[A-Za-z0-9]?\*\*\*@")
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _strings(value):
    if isinstance(value,str):
        if value.strip():yield value.strip()
    elif isinstance(value,dict):
        if "value" in value:yield from _strings(value["value"])
    elif isinstance(value,(list,tuple)):
        for item in value:yield from _strings(item)
def _osint_sources():
    try:
        from Cores.Services.osint import model as _osint_model
        found=getattr(_osint_model,"OSINT_SOURCES",None)
        if isinstance(found,(list,tuple)) and found:return tuple(str(item).lower() for item in found)
    except Exception:pass
    return OSINT_SOURCES_FALLBACK
def _term_ok(value,kind):
    if kind=="phone":return sum(1 for character in value if character.isdigit())>=PHONE_DIGITS_MIN
    if kind=="handle":
        clean=value.lstrip("@")
        return len(clean)>=HANDLE_MIN and clean.lower() not in GENERIC_HANDLES and "@" not in clean
    return len(value)>=NAME_MIN and "@" not in value
class Terms:
    def __init__(self):
        self.values={}
        self.loot_ids=set()
    def add(self,value,kind):
        if kind not in TERM_KINDS or len(self.values)>=TERMS_MAX:return
        for part in ([value] if kind!="name" else [piece for piece in re.split(r"[,;\n]+",value)]):
            part=" ".join(part.split())
            if _term_ok(part,kind):self.values.setdefault(part.lower(),(part,kind))
    def add_field(self,path,stored):
        kind=TERM_FIELDS.get(path) or _privacy.FIELD_KINDS.get(path)
        if kind:
            for value in _strings(stored):self.add(value,kind)
    def add_profile(self,profile):
        if not isinstance(profile,dict):return self
        fields=profile.get("fields") if isinstance(profile.get("fields"),dict) else {}
        for key,stored in fields.items():self.add_field(_text(key).lower(),stored)
        records=profile.get("records") if isinstance(profile.get("records"),dict) else {}
        for section,items in records.items():
            for record in items if isinstance(items,list) else []:
                values=record.get("fields") if isinstance(record,dict) and isinstance(record.get("fields"),dict) else {}
                for name,stored in values.items():self.add_field(_text(section).lower()+"."+_text(name).lower(),stored)
                if _text(section).lower()=="breaches":self.loot_ids.update(_text(item) for item in _strings(values.get("loot_ids")))
        return self
def workspace_terms(workspace_id=None):
    terms=Terms()
    try:
        from Cores.Services import targets_service as _targets
        store=_targets.Store(workspace_id) if workspace_id else _targets.Store(_targets.active_profile_id())
        rows=list(store.targets)
    except Exception:return terms
    for row in rows:
        if isinstance(row,dict):terms.add_profile(row.get("profile"))
    return terms
class Masker:
    def __init__(self,terms=None):
        self.terms=terms if isinstance(terms,Terms) else Terms()
        self.count=0
        known=sorted(self.terms.values.values(),key=lambda item:len(item[0]),reverse=True)
        self.kinds={value.lower():kind for value,kind in known}
        pattern="|".join(r"\s+".join(re.escape(piece) for piece in value.split(" ")) for value,_kind in known)
        self.pattern=re.compile(r"(?<![\w@.])(?:"+pattern+r")(?![\w@])",re.IGNORECASE) if pattern else None
    def _email(self,match):
        text=match.group(0)
        if _EMAIL_MASKED.match(text):return text
        self.count+=1
        return _privacy.mask_email(text)
    def _term(self,match):
        text=match.group(0)
        kind=self.kinds.get(" ".join(text.split()).lower(),"handle")
        self.count+=1
        if kind=="name":return _privacy.mask_name(text)
        if kind=="phone":return _privacy.mask_phone(text)
        return _privacy.mask_handle(text)
    def plain(self,value):
        if not isinstance(value,str) or not value:return value
        out=_EMAIL.sub(self._email,value)
        return self.pattern.sub(self._term,out) if self.pattern is not None else out
    def html(self,value):
        if not isinstance(value,str) or not value:return value
        return "".join(_EMAIL.sub(self._email,part) if part.startswith("<") else self.plain(part) for part in _TAG.split(value))
    def text(self,value):
        if not isinstance(value,str) or not value or value.startswith("data:"):return value
        return self.html(value) if "<" in value else self.plain(value)
    def tree(self,value,keep=KEEP_KEYS):
        if isinstance(value,dict):return {key:(item if key in keep else self.tree(item,keep)) for key,item in value.items()}
        if isinstance(value,list):return [self.tree(item,keep) for item in value]
        return self.text(value)
def masker(workspace_id=None):return Masker(workspace_terms(workspace_id))
def is_osint_loot(item,loot_ids=()):
    if not isinstance(item,dict):return False
    if item.get("id") is not None and _text(item.get("id")) in set(loot_ids):return True
    note=_text(item.get("note")).lower()
    source=_text(item.get("source")).lower().replace("-","_").replace(" ","_")
    return note.startswith("osint") or source.startswith("osint") or source in _osint_sources()
def is_identity_rule(rule):
    if not isinstance(rule,dict):return False
    kind=_text(rule.get("type")).lower()
    if kind=="username":return True
    return kind=="email" and not _text(rule.get("value")).startswith("*@")
def scope_without_identities(value,active_masker=None):
    if not isinstance(value,dict):return value,0
    value=copy.deepcopy(value)
    rules=value.get("rules") if isinstance(value.get("rules"),list) else []
    kept=[rule for rule in rules if not is_identity_rule(rule)]
    removed=len(rules)-len(kept)
    if active_masker is not None:
        for rule in kept:
            if isinstance(rule,dict) and isinstance(rule.get("note"),str):rule["note"]=active_masker.plain(rule["note"])
    if "rules" in value:value["rules"]=kept
    return value,removed
def scope_keep_local_identities(incoming,local):
    incoming=copy.deepcopy(incoming) if isinstance(incoming,dict) else {}
    local_rules=[rule for rule in (local or {}).get("rules") or [] if is_identity_rule(rule)] if isinstance(local,dict) else []
    if not local_rules:return incoming
    rules=[rule for rule in incoming.get("rules") or [] if isinstance(rule,dict) and not is_identity_rule(rule)]
    seen={(_text(rule.get("mode")),_text(rule.get("type")),_text(rule.get("value")).lower()) for rule in rules}
    for rule in local_rules:
        key=(_text(rule.get("mode")),_text(rule.get("type")),_text(rule.get("value")).lower())
        if key not in seen:
            seen.add(key);rules.append(copy.deepcopy(rule))
    incoming["rules"]=rules
    return incoming
def _restore_map(local_texts,active_masker):
    found={}
    probe=Masker(active_masker.terms if active_masker is not None else None)
    for text in local_texts:
        if not isinstance(text,str) or not text:continue
        originals=[match.group(0) for match in _EMAIL.finditer(text) if not _EMAIL_MASKED.match(match.group(0))]
        if probe.pattern is not None:originals+=[match.group(0) for match in probe.pattern.finditer(text)]
        for original in originals:
            masked=probe.plain(original)
            if masked==original:continue
            found.setdefault(masked,set()).add(original)
    return {masked:next(iter(values)) for masked,values in found.items() if len(values)==1}
def _all_strings(value):
    if isinstance(value,str):yield value
    elif isinstance(value,dict):
        for item in value.values():yield from _all_strings(item)
    elif isinstance(value,list):
        for item in value:yield from _all_strings(item)
def restore(incoming,local,active_masker=None):
    mapping=_restore_map(list(_all_strings(local)),active_masker)
    if not mapping:return incoming
    pattern=re.compile("(?:"+"|".join(re.escape(masked) for masked in sorted(mapping,key=len,reverse=True))+r")(?![\w@])")
    def put(value):
        if isinstance(value,str):return pattern.sub(lambda match:mapping[match.group(0)],value)
        if isinstance(value,dict):return {key:(item if key in KEEP_KEYS else put(item)) for key,item in value.items()}
        if isinstance(value,list):return [put(item) for item in value]
        return value
    return put(incoming)
