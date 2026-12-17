import re
from contextlib import contextmanager
from datetime import date,datetime,timedelta,timezone
from Cores import common_db as _common_db
from Cores.Services.profiles import model as _profile_model
SECTIONS=("company","online","social_accounts","employees","domains","network","hosts","certificates","documents","identity","asns","breaches")
PERSONAL_SECTIONS=("employees","social_accounts","identity","breaches","documents")
PERSONAL_FIELDS=("company.business_emails","company.main_phone_numbers")
INFRA_SECTIONS=("online","domains","network","hosts","certificates","asns")
ENTITY_TYPES=("organization","target","person","email","username","account","phone","domain","host","asn","certificate","document","image","breach","finding")
NODE_TYPES=ENTITY_TYPES+("text",)
CREATE_TYPES=("text","person","email","phone","domain","host","account","username","asn","document","image","breach","certificate")
PERSONAL_TYPES=("person","email","username","account","phone","breach")
PERSONAL_LABEL_TYPES=("person","email","username","account","phone")
RELATIONS=("works_for","member_of","has_email","has_phone","has_account","uses_username","owns_domain","registered_to","resolves_to","announced_by","issued_for","authored","appears_in","mentions","located_at","same_as","related_to")
SYMMETRIC_RELATIONS=("same_as","related_to")
RELATION_LABELS={"works_for":"works for","member_of":"member of","has_email":"has email","has_phone":"has phone","has_account":"has account","uses_username":"uses username","owns_domain":"owns domain","registered_to":"registered to","resolves_to":"resolves to","announced_by":"announced by","issued_for":"issued for","authored":"authored","appears_in":"appears in","mentions":"mentions","located_at":"located at","same_as":"same as","related_to":"related to"}
ORIGINS=("structural","stored","derived")
CONFIDENCE_LEVELS=_profile_model.CONFIDENCE_LEVELS
CONFIDENCE_DEFAULT=_profile_model.CONFIDENCE_DEFAULT
CONFIDENCE_RANK={level:position for position,level in enumerate(CONFIDENCE_LEVELS)}
OSINT_TOOL_SOURCES=("theharvester","holehe","sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail")
OSINT_SOURCES=OSINT_TOOL_SOURCES+("osint","amass","subfinder","assetfinder","crtsh","dnsx")
THIRD_PARTY_SOURCES=("holehe","sherlock","maigret")
DEFAULT_CONFIDENCE={"theharvester":"medium","amass":"high","subfinder":"high","assetfinder":"high","dnsx":"high","crtsh":"high","holehe":"medium","sherlock":"low","maigret":"low","spiderfoot":"medium","recon_ng":"medium","exiftool":"high","metagoofil":"high","whois":"high","dnsrecon":"high","asnmap":"high","h8mail":"medium","ai":"low"}
WORK_PLATFORMS=("LinkedIn","GitHub","GitLab","Bitbucket")
SETTINGS_DEFAULTS={"held_days":14,"retention_days_after_project":90,"report_personal":"masked","ai_personal":"never","keep_gps":False,"review_tool_results":"always"}
SETTINGS_CHOICES={"report_personal":("masked","full","omitted"),"ai_personal":("never","pseudonymized","local_only"),"review_tool_results":("always","held_only")}
SETTINGS_RANGES={"held_days":(1,60),"retention_days_after_project":(0,3650)}
LOCKED_MESSAGE="LOYA NG is locked. Unlock it to continue."
TEXT_MAX=300
NOTE_MAX=500
REF_MAX=200
REFS_MAX=2000
IDS_MAX=2000
QUERY_MAX=200
REF_RX=re.compile(r"^(?:rec:[a-z_]{1,40}:r_[0-9a-f]{12}|val:[a-z_]{1,40}\.[a-z0-9_]{1,60}:v_[0-9a-f]{12}|tgt:[A-Za-z0-9_.-]{1,120}|loot:[0-9]{1,12}|ev:[A-Za-z0-9_.-]{1,80}|fnd:[A-Za-z0-9_.:-]{1,120}|note:[0-9]{1,12}|txt:[0-9]{1,12})$")
TARGET_ID_RX=re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
SOURCE_RX=re.compile(r"^[a-z0-9_]{1,40}$")
DATE_RX=re.compile(r"^\d{4}-\d{2}-\d{2}$")
STAMP_RX=re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ][0-9:.+Z-]{0,30})?$")
TABLE_SQL=(
    "CREATE TABLE IF NOT EXISTS OsintLinks(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,from_ref TEXT NOT NULL,to_ref TEXT NOT NULL,relation TEXT NOT NULL,confidence TEXT NOT NULL DEFAULT 'unrated',source TEXT NOT NULL DEFAULT 'manual',import_id TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',first_seen TEXT NOT NULL,last_seen TEXT NOT NULL,created_by TEXT NOT NULL DEFAULT 'operator',UNIQUE(workspace_id,target_id,from_ref,to_ref,relation))",
    "CREATE INDEX IF NOT EXISTS idx_osint_links_target ON OsintLinks(workspace_id,target_id)",
    "CREATE TABLE IF NOT EXISTS OsintHistory(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,ref TEXT NOT NULL,path TEXT NOT NULL,change TEXT NOT NULL,old_value TEXT NOT NULL DEFAULT '',new_value TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT '',import_id TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT 'operator',at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_osint_history_target ON OsintHistory(workspace_id,target_id,at)",
    "CREATE TABLE IF NOT EXISTS OsintHeld(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,import_id TEXT NOT NULL DEFAULT '',source TEXT NOT NULL,reason TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL,expires_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_osint_held_target ON OsintHeld(workspace_id,target_id)",
    "CREATE TABLE IF NOT EXISTS OsintAuthorizations(workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,project_uid TEXT NOT NULL,reference TEXT NOT NULL,valid_until TEXT NOT NULL,recorded_at TEXT NOT NULL,recorded_by TEXT NOT NULL DEFAULT 'operator',PRIMARY KEY(workspace_id,target_id))",
)
STUDIO_SQL=(
    "CREATE TABLE IF NOT EXISTS OsintNodes(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,value TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,created_by TEXT NOT NULL DEFAULT 'operator')",
    "CREATE INDEX IF NOT EXISTS idx_osint_nodes_target ON OsintNodes(workspace_id,target_id)",
    "CREATE TABLE IF NOT EXISTS OsintSuggestions(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,ref TEXT NOT NULL,kind TEXT NOT NULL,signature TEXT NOT NULL,text TEXT NOT NULL,confidence TEXT NOT NULL DEFAULT 'sure',proposed TEXT NOT NULL DEFAULT '{}',status TEXT NOT NULL DEFAULT 'open',created_at TEXT NOT NULL,decided_at TEXT NOT NULL DEFAULT '',UNIQUE(workspace_id,target_id,signature))",
    "CREATE INDEX IF NOT EXISTS idx_osint_suggestions_target ON OsintSuggestions(workspace_id,target_id,status)",
    "CREATE TABLE IF NOT EXISTS OsintThumbs(workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,ref TEXT NOT NULL,mime TEXT NOT NULL,data BLOB NOT NULL,evidence_uid TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,PRIMARY KEY(workspace_id,target_id,ref))",
)
STUDIO_TABLES=("OsintNodes","OsintSuggestions","OsintThumbs")
STUDIO_SETTINGS_KEY="osint_studio"
STUDIO_DEFAULTS={"apply_sure_suggestions":False}
TABLES=("OsintLinks","OsintHistory","OsintHeld","OsintAuthorizations")
def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def today():return datetime.now(timezone.utc).date()
def later(days):return (datetime.now(timezone.utc)+timedelta(days=int(days))).isoformat(timespec="seconds")
def text(value,limit=TEXT_MAX):return " ".join(str(value if value is not None else "").replace("\x00","").split())[:limit]
def clean_target_id(value):
    target_id=text(value,200)
    if not TARGET_ID_RX.match(target_id):raise ValueError("Choose a profile.")
    return target_id
def clean_ref(value):
    ref=str(value if value is not None else "").strip()
    if len(ref)>REF_MAX or not REF_RX.match(ref):raise ValueError("That entity reference is not valid.")
    return ref
def clean_refs(values,limit=REFS_MAX):
    if isinstance(values,str):values=[values]
    if not isinstance(values,(list,tuple)):raise ValueError("Send a list of entity references.")
    if len(values)>limit:raise ValueError(f"Send at most {limit} entity references at a time.")
    out=[]
    for value in values:
        ref=clean_ref(value)
        if ref not in out:out.append(ref)
    return out
def clean_ids(values,limit=IDS_MAX):
    if isinstance(values,(int,str)) and not isinstance(values,bool):values=[values]
    if not isinstance(values,(list,tuple)):raise ValueError("Send a list of ids.")
    if len(values)>limit:raise ValueError(f"Send at most {limit} ids at a time.")
    out=[]
    for value in values:
        if isinstance(value,bool):raise ValueError("An id is a whole number.")
        try:number=int(str(value).strip())
        except (TypeError,ValueError):raise ValueError("An id is a whole number.") from None
        if number<1 or number>10**12:raise ValueError("An id is a whole number.")
        if number not in out:out.append(number)
    return out
def clean_relation(value):
    relation=text(value,40).lower()
    if relation not in RELATIONS:raise ValueError("Choose a relation from the list.")
    return relation
def clean_confidence(value):
    try:return _profile_model.clean_confidence(value)
    except ValueError:raise ValueError("Confidence is one of: "+", ".join(CONFIDENCE_LEVELS)+".") from None
def clean_source(value,default="manual"):
    source=text(value,40).lower() or default
    if not SOURCE_RX.match(source):raise ValueError("That source name is not valid.")
    return source
def clean_note(value):return text(value,NOTE_MAX)
def clean_stamp(value):
    stamp=text(value,40)
    if stamp and not STAMP_RX.match(stamp):raise ValueError("Use a date like 2026-12-01.")
    return stamp
def clean_date(value,required=True):
    stamp=text(value,20)
    if not stamp:
        if required:raise ValueError("Enter a date like 2026-12-31.")
        return ""
    if not DATE_RX.match(stamp):raise ValueError("Use a date like 2026-12-31.")
    try:date.fromisoformat(stamp)
    except ValueError:raise ValueError("That date does not exist.") from None
    return stamp
def parse_ref(ref):
    kind,_colon,rest=str(ref).partition(":")
    if kind=="rec":
        section,_colon,record_id=rest.partition(":")
        return {"kind":"rec","section":section,"id":record_id}
    if kind=="val":
        path,_colon,value_id=rest.rpartition(":")
        section,_dot,field_id=path.partition(".")
        return {"kind":"val","section":section,"field":field_id,"path":path,"id":value_id}
    return {"kind":kind,"id":rest}
def record_ref(section_id,record_id):return "rec:"+section_id+":"+record_id
def value_ref(path,value_id):return "val:"+path+":"+value_id
def target_ref(target_id):return "tgt:"+target_id
def ordered(from_ref,to_ref,relation):
    if relation in SYMMETRIC_RELATIONS and to_ref<from_ref:return to_ref,from_ref
    return from_ref,to_ref
def confidence_rank(level):return CONFIDENCE_RANK.get(level,0)
def default_confidence(source):return DEFAULT_CONFIDENCE.get(text(source,40).lower(),CONFIDENCE_DEFAULT)
def settings():
    out=dict(SETTINGS_DEFAULTS)
    try:
        from Cores import settings_lock as _settings_lock
        from Cores.Update import health_check as _health_check
        raw=_settings_lock.read_settings(_health_check.settings_path()).get("osint")
    except Exception:raw=None
    raw=raw if isinstance(raw,dict) else {}
    for key,(low,high) in SETTINGS_RANGES.items():
        try:out[key]=min(high,max(low,int(raw.get(key,out[key]))))
        except (TypeError,ValueError):pass
    for key,choices in SETTINGS_CHOICES.items():
        if raw.get(key) in choices:out[key]=raw[key]
    if isinstance(raw.get("keep_gps"),bool):out["keep_gps"]=raw["keep_gps"]
    return out
def require_unlocked():
    if _common_db.is_locked() or not tables_ready():raise ValueError(LOCKED_MESSAGE)
def workspace_id(value=None):
    workspace=text(value,120)
    if workspace:return workspace
    from Cores import target_profiles as _target_profiles
    return text(_target_profiles.active_profile_id(),120)
def ensure_tables(con):
    for sql in TABLE_SQL+STUDIO_SQL:con.execute(sql)
def text_ref(node_id):return "txt:"+str(int(node_id))
def studio_settings():
    out=dict(STUDIO_DEFAULTS)
    try:
        from Cores import settings_lock as _settings_lock
        from Cores.Update import health_check as _health_check
        raw=_settings_lock.read_settings(_health_check.settings_path()).get(STUDIO_SETTINGS_KEY)
    except Exception:raw=None
    for key in STUDIO_DEFAULTS:
        if isinstance(raw,dict) and isinstance(raw.get(key),bool):out[key]=raw[key]
    return out
def save_studio_settings(patch):
    if not isinstance(patch,dict):raise ValueError("Send the settings to change.")
    unknown=[key for key in patch if key not in STUDIO_DEFAULTS]
    if unknown:raise ValueError("Unknown setting "+text(unknown[0],40)+".")
    if any(not isinstance(value,bool) for value in patch.values()):raise ValueError("Apply sure suggestions is on or off.")
    from Cores import settings_lock as _settings_lock
    from Cores.Update import health_check as _health_check
    def mutate(data):
        stored=data.get(STUDIO_SETTINGS_KEY) if isinstance(data.get(STUDIO_SETTINGS_KEY),dict) else {}
        stored.update(patch)
        data[STUDIO_SETTINGS_KEY]=stored
    if patch and not _settings_lock.update_json(_health_check.settings_path(),mutate):raise ValueError("The setting could not be saved.")
    return studio_settings()
@contextmanager
def connection():
    with _common_db.connection(_common_db.db_path(),timeout=5) as con:
        _common_db.ensure_schema(con)
        ensure_tables(con)
        yield con
def tables_ready():
    try:return not _common_db.db_locked()
    except Exception:return False
def entries(stored):
    if isinstance(stored,list):return [item for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return [stored]
    return []
def stored_value(entry):
    value=entry.get("value") if isinstance(entry,dict) else entry
    return "" if value is None else str(value)
