import dataclasses,hashlib,hmac,json,math,re,unicodedata
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures import schema_lite as _schema_lite
RECORD_SCHEMA_VERSION="1.0"
RECORD_SCHEMA_FILE="record.schema.json"
ID_NAMESPACE="loya-ai-record-v1"
RECORD_TYPES=("note","note_revision","note_template","command","command_revision","quick_space_item","finding","finding_template","report","report_section","report_template","report_revision","evidence","evidence_asset","attachment_derivative","cve","attack_technique","target_element","target_observation","chain","ai_chat","generated_example")
CONTENT_FORMATS=("text","markdown","html","json")
SEVERITIES=("critical","high","medium","low","info")
CONFIDENCE_LEVELS=("high","medium","low")
EVIDENCE_STATES=("observed","suspected","confirmed","false_positive","informational","inconclusive","not_tested")
EVIDENCE_STATE_LABELS={"observed":"Observed","suspected":"Suspected","confirmed":"Confirmed","false_positive":"False Positive","informational":"Informational","inconclusive":"Inconclusive","not_tested":"Not Tested"}
REVIEW_PENDING="pending"
REVIEW_APPROVED="approved"
REVIEW_REJECTED="rejected"
REVIEW_QUARANTINED="quarantined"
REVIEW_STATUSES=(REVIEW_PENDING,REVIEW_APPROVED,REVIEW_REJECTED,REVIEW_QUARANTINED)
ORIGIN_AI_DRAFT="ai_draft"
RECORD_ORIGINS=_registry.ORIGINS+(ORIGIN_AI_DRAFT,)
CVSS_VERSIONS=("2.0","3.0","3.1","4.0")
EPSS_BASES=("cve","max_of_cves")
RELATIONSHIP_TYPES=("links_to","indexes","part_of","revision_of","derived_from","uses_command","tied_to_target","affects_target","observed_on","evidence_for","references_cve","maps_to_attack","has_cwe","has_owasp")
INDEX_RULE_KINDS=("group","tag","target","notes")
REFERENCE_KINDS=("url","cve","cwe","attack","owasp","capec","document")
ENTITY_NAMESPACES=("cve","attack","cwe","owasp","target")
RECORD_ID_PATTERN=r"^[a-z_]+:[0-9a-f]{24}$"
ENTITY_ID_PATTERNS={"cve":r"^cve:CVE-\d{4}-\d{4,19}$","attack":r"^attack:T\d{4}(\.\d{3})?$","cwe":r"^cwe:CWE-\d{1,6}$","owasp":r"^owasp:[A-Z0-9][A-Za-z0-9:._]{0,39}$","target":r"^target:t-[0-9a-f]{16}$"}
HASH_PATTERN=r"^sha256:[0-9a-f]{64}$"
TIMESTAMP_PATTERN=r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d{1,9})?)?(Z|[+-]\d{2}:\d{2})?)?$"
OBSERVATION_KIND_PATTERN=r"^[a-z][a-z0-9_]{0,39}$"
FIELD_ORDER=("schema_version","id","record_type","entity_id","title","content","content_format","category_path","tags","platform","technology","source","references","relationships","observations","interpretation","severity","confidence","assessment","scores","attributes","review_status","created_at","updated_at","content_hash")
REQUIRED_FIELDS=("schema_version","id","record_type","title","content","content_format","source","review_status","content_hash")
HASH_FIELDS=("record_type","entity_id","title","content","content_format","category_path","tags","platform","technology","references","relationships","observations","interpretation","severity","confidence","assessment","scores","attributes")
UNORDERED_HASH_FIELDS=("references","relationships")
PSEUDONYM_KEY_MIN_BYTES=16
TARGET_PSEUDONYM_HEX=16
def normalize_text(value):
    if value is None:return None
    text=unicodedata.normalize("NFC",str(value))
    return text.replace("\r\n","\n").replace("\r","\n")
def canonical(value):
    if isinstance(value,dict):return {str(key):canonical(item) for key,item in value.items()}
    if isinstance(value,(list,tuple)):return [canonical(item) for item in value]
    if isinstance(value,str):return normalize_text(value)
    if isinstance(value,bool) or value is None or isinstance(value,int):return value
    if isinstance(value,float):
        if math.isnan(value) or math.isinf(value):raise ValueError("Records cannot hold NaN or infinite numbers.")
        return value
    raise ValueError(f"Records hold only JSON values, not {type(value).__name__}.")
def canonical_json(value):return json.dumps(canonical(value),sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
def sha256_text(text):return hashlib.sha256(text.encode("utf-8")).hexdigest()
def stable_id(record_type,source_key,natural_key):
    if record_type not in RECORD_TYPES:raise ValueError(f"Unknown record type {record_type!r}.")
    material="\x1f".join((ID_NAMESPACE,record_type,normalize_text(source_key).strip(),normalize_text(natural_key).strip()))
    return record_type+":"+sha256_text(material)[:24]
def derived_id(parent_id,part,record_type=None):
    if not re.match(RECORD_ID_PATTERN,str(parent_id or "")):raise ValueError("A derived id needs a valid parent record id.")
    record_type=record_type or parent_id.split(":",1)[0]
    if record_type not in RECORD_TYPES:raise ValueError(f"Unknown record type {record_type!r}.")
    return record_type+":"+sha256_text("\x1f".join((ID_NAMESPACE,"derived",parent_id,normalize_text(part))))[:24]
def entity_id(namespace,value):
    if namespace=="target":raise ValueError("Targets get a pseudonym from target_entity, never a readable id.")
    pattern=ENTITY_ID_PATTERNS.get(namespace)
    if pattern is None:raise ValueError(f"Unknown entity namespace {namespace!r}.")
    text=normalize_text(value).strip() if value is not None else ""
    if namespace in ("cve","attack","cwe"):text=text.upper()
    if namespace=="cwe" and text.isdigit():text="CWE-"+text
    candidate=namespace+":"+text
    if not re.match(pattern,candidate):raise ValueError(f"{text!r} is not a valid {namespace} id.")
    return candidate
def _check_key(pseudonym_key):
    if not isinstance(pseudonym_key,(bytes,bytearray)) or len(pseudonym_key)<PSEUDONYM_KEY_MIN_BYTES:raise ValueError("A pseudonym key of at least 16 random bytes is required.")
    return bytes(pseudonym_key)
def pseudonym(kind,value,pseudonym_key,length=TARGET_PSEUDONYM_HEX):
    material="\x1f".join((str(kind),normalize_text(value).strip()))
    return hmac.new(_check_key(pseudonym_key),material.encode("utf-8"),hashlib.sha256).hexdigest()[:int(length)]
def target_entity(profile_id,target_id,pseudonym_key):
    profile_id=normalize_text(profile_id or "").strip();target_id=normalize_text(target_id or "").strip()
    if not target_id:raise ValueError("A target pseudonym needs a target id.")
    return "target:t-"+pseudonym("target",profile_id+"/"+target_id,pseudonym_key)
def is_record_id(value):return isinstance(value,str) and bool(re.match(RECORD_ID_PATTERN,value))
def is_entity_id(value):
    if not isinstance(value,str) or ":" not in value:return False
    pattern=ENTITY_ID_PATTERNS.get(value.split(":",1)[0])
    return bool(pattern and re.match(pattern,value))
def normalize_timestamp(value):
    if value in (None,""):return None
    text=str(value).strip().replace(" ","T",1)
    if text.endswith("+00:00"):text=text[:-6]+"Z"
    return text if re.match(TIMESTAMP_PATTERN,text) else None
def source_hash(fields):return "sha256:"+sha256_text(canonical_json(fields))
def source_info(key,natural_key,fields,adapter="",version=None,url=None,origin=None,licenses=None):
    entry=_registry.decision(key)
    info={"key":normalize_text(key),"origin":origin or entry.origin,"natural_key":normalize_text(natural_key),"source_hash":source_hash(fields),"licenses":list(licenses if licenses is not None else entry.licenses)}
    if adapter:info["adapter"]=adapter
    if version is not None:info["version"]=str(version)
    if url:info["url"]=str(url)
    return info
def relationship(relationship_type,target,**attributes):
    if relationship_type not in RELATIONSHIP_TYPES:raise ValueError(f"Unknown relationship type {relationship_type!r}.")
    if not (is_record_id(target) or is_entity_id(target)):raise ValueError("A relationship points at a record id or an entity id.")
    item={"type":relationship_type,"target":target}
    if attributes:item["attributes"]=canonical(attributes)
    return item
def reference(kind,value,url=None,title=None):
    if kind not in REFERENCE_KINDS:raise ValueError(f"Unknown reference kind {kind!r}.")
    item={"kind":kind,"value":normalize_text(value)}
    if url:item["url"]=normalize_text(url)
    if title:item["title"]=normalize_text(title)
    return item
def observation(kind,text,state=None,observed_at=None,**attributes):
    if not re.match(OBSERVATION_KIND_PATTERN,str(kind or "")):raise ValueError(f"Invalid observation kind {kind!r}.")
    if state is not None and state not in EVIDENCE_STATES:raise ValueError(f"Unknown evidence state {state!r}.")
    item={"kind":kind,"text":normalize_text(text)}
    if state is not None:item["state"]=state
    stamp=normalize_timestamp(observed_at)
    if stamp:item["observed_at"]=stamp
    if attributes:item["attributes"]=canonical(attributes)
    return item
def cvss_entry(version,vector,score=None,severity=None):
    if version not in CVSS_VERSIONS:raise ValueError(f"Unknown CVSS version {version!r}.")
    item={"version":version,"vector":normalize_text(vector or "")}
    if score is not None:item["score"]=float(score)
    if severity:item["severity"]=severity
    return item
def epss_entry(score,cve_ids=(),basis="max_of_cves"):
    if basis not in EPSS_BASES:raise ValueError(f"Unknown EPSS basis {basis!r}.")
    return {"score":float(score),"basis":basis,"cve_ids":[str(cve).upper() for cve in cve_ids]}
@dataclasses.dataclass
class Record:
    id:str
    record_type:str
    title:str
    content:str
    source:dict
    content_format:str="text"
    entity_id:str=None
    category_path:list=dataclasses.field(default_factory=list)
    tags:list=dataclasses.field(default_factory=list)
    platform:list=dataclasses.field(default_factory=list)
    technology:list=dataclasses.field(default_factory=list)
    references:list=dataclasses.field(default_factory=list)
    relationships:list=dataclasses.field(default_factory=list)
    observations:list=dataclasses.field(default_factory=list)
    interpretation:str=None
    severity:str=None
    confidence:str=None
    assessment:str=None
    scores:dict=None
    attributes:dict=dataclasses.field(default_factory=dict)
    review_status:str=REVIEW_PENDING
    created_at:str=None
    updated_at:str=None
    content_hash:str=None
    schema_version:str=RECORD_SCHEMA_VERSION
    def to_dict(self,omit_empty=True):
        out={}
        for name in FIELD_ORDER:
            value=getattr(self,name)
            if omit_empty and name not in REQUIRED_FIELDS and value in (None,[],{},""):continue
            out[name]=canonical(value)
        return out
    def finalized(self):
        copy=dataclasses.replace(self,created_at=normalize_timestamp(self.created_at),updated_at=normalize_timestamp(self.updated_at))
        copy.content_hash=content_hash(copy)
        return copy
    @classmethod
    def from_dict(cls,data):
        if not isinstance(data,dict):raise ValueError("A record must be a JSON object.")
        unknown=sorted(set(data)-set(FIELD_ORDER))
        if unknown:raise ValueError("Unknown record fields: "+", ".join(unknown))
        missing=[name for name in ("id","record_type","title","content","source") if name not in data]
        if missing:raise ValueError("Missing record fields: "+", ".join(missing))
        return cls(**{name:data[name] for name in FIELD_ORDER if name in data})
def _hash_view(record):
    data=record.to_dict() if isinstance(record,Record) else {name:value for name,value in dict(record).items() if not (name not in REQUIRED_FIELDS and value in (None,[],{},""))}
    view={}
    for name in HASH_FIELDS:
        if name not in data:continue
        value=canonical(data[name])
        if name in UNORDERED_HASH_FIELDS:value=sorted(value,key=canonical_json)
        view[name]=value
    return view
def content_hash(record):return "sha256:"+sha256_text(canonical_json(_hash_view(record)))
def record_schema():return _schema_lite.load_schema(RECORD_SCHEMA_FILE)
def validate_record(data):
    if isinstance(data,Record):data=data.to_dict()
    errors=_schema_lite.validate(data,record_schema())
    if errors:return errors
    if not data["id"].startswith(data["record_type"]+":"):errors.append("$.id: the id prefix must be the record type")
    if data["content_hash"]!=content_hash(data):errors.append("$.content_hash: does not match the record content")
    if data.get("entity_id") is not None and not is_entity_id(data["entity_id"]):errors.append("$.entity_id: not a valid entity id")
    for position,item in enumerate(data.get("relationships") or []):
        if not (is_record_id(item["target"]) or is_entity_id(item["target"])):errors.append(f"$.relationships[{position}].target: not a record id or entity id")
    for license_id in data["source"].get("licenses") or []:
        if license_id not in _registry.LICENSES:errors.append(f"$.source.licenses: unknown license {license_id}")
    return errors
