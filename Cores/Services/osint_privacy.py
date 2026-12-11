import copy,os,re
from Cores import common_db
from Cores import settings_lock as _settings_file
SETTINGS_KEY="osint"
SECTIONS_FALLBACK=("company","online","social_accounts","employees","domains","network","hosts","certificates","documents","identity","asns","breaches")
PERSONAL_SECTIONS=("employees","social_accounts","identity","breaches")
PERSONAL_FIELDS=("company.business_emails","company.main_phone_numbers")
PERSONAL_RECORD_FIELDS={"documents":("authors","internal_paths")}
REPORT_MODES=("masked","full","omitted")
AI_MODES=("never","pseudonymized","local_only")
REVIEW_MODES=("always","held_only")
DEFAULTS={"held_days":14,"retention_days_after_project":90,"report_personal":"masked","ai_personal":"never","keep_gps":False,"review_tool_results":"always"}
LIMITS={"held_days":(1,60),"retention_days_after_project":(0,3650)}
CHOICES={"report_personal":REPORT_MODES,"ai_personal":AI_MODES,"review_tool_results":REVIEW_MODES}
FIELD_KINDS={"employees.full_name":"name","employees.work_emails":"email","employees.work_phones":"phone","employees.work_account_names":"handle","employees.professional_profiles":"url","social_accounts.handle":"handle","social_accounts.profile_url":"url","identity.account_name":"handle","company.business_emails":"email","company.main_phone_numbers":"phone","documents.authors":"name"}
ELEMENT_KINDS={"email":"email","employee":"name"}
OMITTED_TEXT="[personal data omitted]"
_EMAIL=re.compile(r"[A-Za-z0-9._%+'*-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}")
_PHONE=re.compile(r"\+?\d[\d\s().-]{5,}\d")
_SPLIT=re.compile(r"[,;\n]+")
_WORDS=re.compile(r"[\s,;]+")
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _osint_constant(names,fallback):
    try:
        from Cores.Services.osint import model as _model
        for name in names:
            found=getattr(_model,name,None)
            if isinstance(found,(list,tuple)) and found and all(isinstance(item,str) for item in found):return tuple(found)
    except Exception:pass
    return fallback
def sections():return _osint_constant(("OSINT_SECTIONS","SECTIONS"),SECTIONS_FALLBACK)
def personal_sections():return _osint_constant(("PERSONAL_SECTIONS",),PERSONAL_SECTIONS)
def personal_fields():return _osint_constant(("PERSONAL_FIELDS",),PERSONAL_FIELDS)
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _clamp(key,value):
    low,high=LIMITS[key]
    if isinstance(value,bool):return DEFAULTS[key]
    try:number=int(value)
    except (TypeError,ValueError):return DEFAULTS[key]
    return max(low,min(high,number))
def normalize_settings(raw):
    raw=raw if isinstance(raw,dict) else {}
    out=dict(DEFAULTS)
    for key in LIMITS:
        if key in raw:out[key]=_clamp(key,raw[key])
    for key,allowed in CHOICES.items():
        value=_text(raw.get(key)).lower()
        if value in allowed:out[key]=value
    if "keep_gps" in raw:out["keep_gps"]=raw["keep_gps"] is True
    return out
def settings():
    try:
        from Cores.Services.osint import model as _model
        return normalize_settings(_model.settings())
    except Exception:pass
    try:data=_settings_file.read_settings(_settings_path())
    except Exception:data={}
    return normalize_settings(data.get(SETTINGS_KEY) if isinstance(data,dict) else {})
def mask_email(value):
    text=_text(value)
    local,at,domain=text.rpartition("@")
    if not at or not local or not domain:return mask_handle(text)
    return local[0].lower()+"***@"+domain.lower()
def mask_name(value):
    parts=[part for part in re.split(r"\s+",_text(value)) if part]
    initials=[next((character for character in part if character.isalpha()),"") for part in parts]
    return " ".join(initial.upper()+"." for initial in initials if initial) or "***"
def mask_phone(value):
    text=_text(value)
    digits=sum(1 for character in text if character.isdigit())
    if digits==0:return "***"
    keep=max(0,min(6,digits-2))
    out=[];seen=0
    for character in text:
        if character.isdigit():
            seen+=1
            out.append(character if seen<=keep else "*")
        else:out.append(character)
    return "".join(out)
def mask_handle(value):
    text=_text(value).lstrip("@")
    return (text[0] if text else "")+"***"
def mask_url(value):
    text=_text(value)
    scheme,separator,rest=text.partition("://")
    if not separator:return mask_handle(text)
    host,slash,path=rest.partition("/")
    host=host.rsplit("@",1)[-1]
    segments=[mask_handle(segment) for segment in re.split(r"[/?#]",path) if segment]
    return scheme+"://"+host+("/"+"/".join(segments) if segments else "/")
def mask_value(value,kind):
    text=_text(value)
    if not text:return ""
    if kind=="email":return _EMAIL.sub(lambda match:mask_email(match.group(0)),text) if _EMAIL.search(text) else mask_handle(text)
    if kind=="phone":return _PHONE.sub(lambda match:mask_phone(match.group(0)),text) if _PHONE.search(text) else mask_phone(text)
    if kind=="name":return ", ".join(mask_name(part) for part in _SPLIT.split(text) if part.strip())
    if kind=="url":return " ".join(mask_url(part) for part in _WORDS.split(text) if part)
    if _EMAIL.search(text):return _EMAIL.sub(lambda match:mask_email(match.group(0)),text)
    return " ".join(mask_handle(part) for part in _WORDS.split(text) if part)
def _element_kinds():
    try:
        from Cores.Services.profiles import element_config as _element_config
        elements=_element_config.load().get("elements") or {}
    except Exception:return dict(ELEMENT_KINDS)
    out=dict(ELEMENT_KINDS)
    for lower,definition in elements.items():
        if not isinstance(definition,dict) or definition.get("secret"):continue
        feeds=[_text(feed) for feed in definition.get("feeds") or [] if _text(feed)]
        kind=next((FIELD_KINDS[feed] for feed in feeds if feed in FIELD_KINDS),None)
        operational=any(not re.match(r"^[a-z_]+\.[a-z0-9_]+$",feed) for feed in feeds)
        if kind and not operational:out[_text(lower).lower()]=kind
        else:out.pop(_text(lower).lower(),None)
    return out
class Classifier:
    def __init__(self):self.elements=None
    def kind(self,key):
        lower=_text(key).lower()
        if not lower or lower.startswith("@"):return None
        if lower in FIELD_KINDS:return FIELD_KINDS[lower]
        if self.elements is None:self.elements=_element_kinds()
        return self.elements.get(lower)
def personal_kind(key):return Classifier().kind(key)
def report_mode(options=None):
    options=options if isinstance(options,dict) else {}
    chosen=_text(options.get("osint_personal")).lower()
    if chosen in REPORT_MODES:return chosen
    stored=settings()["report_personal"]
    return "masked" if stored=="full" else stored
def _drop_record_fields(records):
    removed=0
    for section,names in PERSONAL_RECORD_FIELDS.items():
        if section in personal_sections():continue
        for record in records.get(section) or [] if isinstance(records.get(section),list) else []:
            fields=record.get("fields") if isinstance(record,dict) and isinstance(record.get("fields"),dict) else {}
            for name in names:
                if fields.pop(name,None) is not None:removed+=1
    return removed
def _is_personal_field(key):
    lower=_text(key).lower()
    return lower.split(".",1)[0] in personal_sections() or lower in personal_fields() or any(lower==section_name+"."+field for section_name,names in PERSONAL_RECORD_FIELDS.items() for field in names)
def strip_profile(profile):
    if not isinstance(profile,dict):return profile,0
    profile=copy.deepcopy(profile)
    removed=0
    fields=profile.get("fields") if isinstance(profile.get("fields"),dict) else {}
    for key in [key for key in fields if _is_personal_field(key)]:
        fields.pop(key,None);removed+=1
    records=profile.get("records") if isinstance(profile.get("records"),dict) else {}
    for section in personal_sections():
        found=records.pop(section,None)
        if isinstance(found,list):removed+=len(found)
    removed+=_drop_record_fields(records)
    return profile,removed
def strip_document(document):
    if not isinstance(document,dict):return document,0
    document=copy.deepcopy(document)
    removed=0
    for item in document.get("profiles") if isinstance(document.get("profiles"),list) else []:
        if isinstance(item,dict) and isinstance(item.get("profile"),dict):
            item["profile"],count=strip_profile(item["profile"])
            removed+=count
    return document,removed
def keep_local_personal(new_profile,old_profile):
    if not isinstance(new_profile,dict) or not isinstance(old_profile,dict):return new_profile
    old_fields=old_profile.get("fields") if isinstance(old_profile.get("fields"),dict) else {}
    if not isinstance(new_profile.get("fields"),dict):new_profile["fields"]={}
    new_fields=new_profile["fields"]
    for key,value in old_fields.items():
        if _is_personal_field(key):new_fields[key]=copy.deepcopy(value)
    old_records=old_profile.get("records") if isinstance(old_profile.get("records"),dict) else {}
    if not isinstance(new_profile.get("records"),dict):new_profile["records"]={}
    for section in personal_sections():
        if isinstance(old_records.get(section),list):new_profile["records"][section]=copy.deepcopy(old_records[section])
    for section,names in PERSONAL_RECORD_FIELDS.items():
        if section in personal_sections():continue
        old_by_id={_text(record.get("id")):record for record in old_records.get(section) or [] if isinstance(record,dict) and _text(record.get("id"))}
        for record in new_profile["records"].get(section) or []:
            old=old_by_id.get(_text(record.get("id"))) if isinstance(record,dict) else None
            old_fields_of=old.get("fields") if isinstance(old,dict) and isinstance(old.get("fields"),dict) else {}
            if not isinstance(record.get("fields"),dict):continue
            for name in names:
                if name in old_fields_of:record["fields"][name]=copy.deepcopy(old_fields_of[name])
    return new_profile
def has_personal(profile):
    if not isinstance(profile,dict):return False
    fields=profile.get("fields") if isinstance(profile.get("fields"),dict) else {}
    if any(_is_personal_field(key) and value for key,value in fields.items()):return True
    records=profile.get("records") if isinstance(profile.get("records"),dict) else {}
    return any(isinstance(records.get(section),list) and records[section] for section in personal_sections())
