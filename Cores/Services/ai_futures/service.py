import collections,dataclasses,html,importlib.util,os,re,secrets,threading,time
from Cores import common_db as _common_db
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures import review as _review
from Cores.Services.ai_futures.converters import evaluation as _evaluation
from Cores.Services.ai_futures.converters import frameworks as _frameworks
from Cores.Services.ai_futures.converters import rag as _rag
from Cores.Services.ai_futures.processors import common as _common
from Cores.Services.ai_futures.processors import pipeline as _pipeline
from Cores.Services.ai_futures.processors import restricted as _restricted
from Cores.Services.ai_futures.quality import conflicts as _conflicts
from Cores.Services.ai_futures.quality import dedupe as _dedupe
from Cores.Services.ai_futures.quality import fingerprints as _fingerprints
from Cores.Services.ai_futures.quality import leakage as _leakage
from Cores.Services.ai_futures.quality import splits as _splits
from Cores.Services.ai_futures.quality import validate as _validate
from Cores.Services.ai_futures.writers import package as _package
DEFAULT_DATASET_KEY="adhoc"
DEFAULT_DATASET_NAME="LOYA dataset"
DATASET_NAME_LIMIT=120
SOURCE_SELECTION_LIMIT=64
DEFAULT_LIMITS={"max_records":500000,"max_rows":300000,"max_memory_mb":2048}
LIMIT_BOUNDS={"max_records":(1,5000000),"max_rows":(1,3000000),"max_memory_mb":(16,8192)}
PSEUDONYM_KEY_BYTES=32
WRITE_BATCH=500
REPORT_EVERY=200
PREVIEW_SAMPLE=20
PREVIEW_SAMPLE_LIMIT=200
PREVIEW_SECONDS=15
REVIEW_PAGE_LIMIT=200
TITLE_CHARS=200
EXCERPT_CHARS=400
ISSUE_LIMIT=20000
TAXONOMY_LIMIT=5000
ROW_OVERHEAD_BYTES=256
ROW_MEMORY_FACTOR=8
NEAR_DUPLICATE_ROW_LIMIT=5000
STREAMED_PROFILES=(_profiles.VULNERABILITY,)
CVE_SOURCE_PREFIXES=("db:Cve","cveindex:")
CVE_SCOPES=("all","selected","referenced")
DATE_PATTERN=re.compile(r"^\d{4}-\d{2}-\d{2}$")
CVE_ID_PATTERN=re.compile(r"^CVE-\d{4}-\d{4,19}$",re.I)
CODE_CLEAN_PATTERN=re.compile(r"[^a-z0-9_]+")
LIST_OPTION_LIMIT=5000
TEXT_OPTION_LIMIT=4000
GLOBAL_OPTIONS=("optional_formats","cve_scope","cve_ids","cve_products","cve_published_from","cve_published_to","excluded_licenses","evidence_max_chars","include_watchlist")
PROFILE_OPTIONS={_profiles.RAG:("chunk_mode","markdown_files"),_profiles.SFT:("include_system","system_prompt","frameworks"),_profiles.CPT:("text_format","min_tokens","txt","parquet","frameworks"),_profiles.DPO:("frameworks",)}
SCHEMA_FILES=(
    (_profiles.RAG,"Cores.Services.ai_futures.converters.rag:DOCUMENT_SCHEMA","schemas/rag.document.schema.json",("knowledge/documents.jsonl",)),
    (_profiles.RAG,"Cores.Services.ai_futures.converters.rag:CHUNK_SCHEMA","schemas/rag.chunk.schema.json",("knowledge/chunks.jsonl",)),
    (_profiles.SFT,"Cores.Services.ai_futures.converters.sft:EXAMPLE_SCHEMA","schemas/sft.example.schema.json",tuple("training/sft/"+split+".jsonl" for split in _layout.SPLITS)),
    (_profiles.CPT,"Cores.Services.ai_futures.converters.cpt:TEXT_SCHEMA","schemas/cpt.text.schema.json",tuple("training/cpt/"+split+".jsonl" for split in _layout.SPLITS)),
    (_profiles.DPO,"Cores.Services.ai_futures.converters.dpo:PAIR_SCHEMA","schemas/dpo.pair.schema.json",tuple("training/dpo/"+split+".jsonl" for split in _layout.SPLITS)),
)
SCHEMA_DIALECT="https://json-schema.org/draft/2020-12/schema"
VALIDATOR_PATH=os.path.join(_package.UTILITIES_SOURCE,"validate_dataset.py")
EXTRA_RECORD_SOURCES=[]
PSEUDONYM_KEY_PROVIDERS=[]
_validator_state={"module":None}
_validator_lock=threading.Lock()
_session_keys={}
_session_lock=threading.Lock()
def rebuild_rag_index(index_row,rows):
    documents={record_id for row in rows if row.path==_rag.DOCUMENTS_PATH for record_id in row.record_ids}
    chunk_counts=collections.Counter();chunk_tokens=collections.Counter()
    for row in rows:
        if row.path!=_rag.CHUNKS_PATH:continue
        for record_id in row.record_ids:
            chunk_counts[record_id]+=1;chunk_tokens[record_id]+=int(row.token_estimate or 0)
    payload=dict(index_row.payload)
    kept=[dict(item,chunk_count=chunk_counts[item["id"]]) for item in payload.get("documents",[]) if item.get("id") in documents]
    payload["documents"]=kept
    payload["counts"]=dict(payload.get("counts",{}),documents=len(kept),chunks=sum(item["chunk_count"] for item in kept))
    payload["token_estimate"]=dict(payload.get("token_estimate",{}),documents=sum(int(item.get("tokens") or 0) for item in kept),chunks=sum(chunk_tokens[item["id"]] for item in kept))
    return dataclasses.replace(index_row,payload=payload,record_ids=tuple(item["id"] for item in kept))
def session_pseudonym_key(dataset_key):
    with _session_lock:
        key=_session_keys.get(dataset_key)
        if key is None:
            key=saved_pseudonym_key(dataset_key) or bytearray(secrets.token_bytes(PSEUDONYM_KEY_BYTES))
            _session_keys[dataset_key]=key
        return bytearray(key)
def saved_pseudonym_key(dataset_key):
    for provider in list(PSEUDONYM_KEY_PROVIDERS):
        key=provider(dataset_key)
        if key:return bytearray(key)
    return None
def forget_session_keys(dataset_key=None):
    with _session_lock:
        names=[dataset_key] if dataset_key is not None else list(_session_keys)
        for name in names:
            key=_session_keys.pop(name,None)
            if key is not None:key[:]=bytes(len(key))
def _text(value,limit=None):
    text=" ".join(str(value if value is not None else "").split())
    return text[:limit] if limit else text
def _whole(value,name,low,high):
    if isinstance(value,bool) or not isinstance(value,int):
        try:value=int(str(value).strip())
        except (TypeError,ValueError):raise ValueError(f"{name} must be a whole number.") from None
    if not low<=value<=high:raise ValueError(f"{name} must be between {low} and {high}.")
    return value
def _flag(value):return value is True or (isinstance(value,str) and value.strip().lower() in ("1","true","yes","on"))
def _string_list(value,name,limit=LIST_OPTION_LIMIT):
    if value in (None,""):return []
    if isinstance(value,str):value=[item for item in re.split(r"[,;\s]+",value) if item]
    if not isinstance(value,(list,tuple,set)):raise ValueError(f"{name} must be a list.")
    out=[]
    for item in value:
        text=_text(item,TEXT_OPTION_LIMIT)
        if text and text not in out:out.append(text)
    if len(out)>limit:raise ValueError(f"{name} holds more than {limit} entries.")
    return out
def _date(value,name):
    if value in (None,""):return None
    text=str(value).strip()[:10]
    if not DATE_PATTERN.match(text):raise ValueError(f"{name} must be a date like 2024-01-31.")
    return text
def _profile_options(profile_id,value):
    if value in (None,{}):return {}
    if not isinstance(value,dict):raise ValueError(f"The {profile_id} options must be an object.")
    unknown=sorted(set(value)-set(PROFILE_OPTIONS[profile_id]))
    if unknown:raise ValueError(f"Unknown {profile_id} options: "+", ".join(unknown))
    out={}
    for name,item in value.items():
        if name=="frameworks":
            chosen=_string_list(item,"frameworks",16)
            for framework_id in chosen:
                if _frameworks.get(framework_id)["profile"]!=profile_id:raise ValueError(f"The {framework_id} layout does not belong to the {profile_id} profile.")
            out[name]=chosen
        elif name in ("markdown_files","include_system","txt","parquet"):out[name]=_flag(item)
        elif name=="min_tokens":out[name]=_whole(item,"The minimum CPT text length",0,100000)
        elif name=="system_prompt":out[name]=str(item or "")[:TEXT_OPTION_LIMIT]
        else:out[name]=_text(item,40)
    return out
def _optional_formats(value):
    if value in (None,"",[],{}):return {}
    if isinstance(value,(str,list,tuple)):
        chosen=_string_list(value,"optional_formats",8)
        value={profile.id:[item for item in chosen if item in profile.optional_formats] for profile in _profiles.PROFILES if profile.optional_formats and profile.id!=_profiles.COMPLETE}
    if not isinstance(value,dict):raise ValueError("optional_formats must be a list or an object per profile.")
    out={}
    for profile_id,formats in value.items():
        profile=_profiles.get(profile_id)
        chosen=_string_list(formats,"optional_formats",8)
        bad=[item for item in chosen if item not in profile.optional_formats]
        if bad:raise ValueError(f"The {profile.label} profile has no optional format "+", ".join(bad)+".")
        if chosen:out[profile_id]=chosen
    return out
def normalize_options(value):
    value=value if isinstance(value,dict) else {}
    unknown=sorted(set(value)-set(GLOBAL_OPTIONS)-set(PROFILE_OPTIONS))
    if unknown:raise ValueError("Unknown export options: "+", ".join(unknown))
    out={}
    for profile_id in PROFILE_OPTIONS:
        options=_profile_options(profile_id,value.get(profile_id))
        if options:out[profile_id]=options
    formats=_optional_formats(value.get("optional_formats"))
    if formats:out["optional_formats"]=formats
    scope=str(value.get("cve_scope") or "all")
    if scope not in CVE_SCOPES:raise ValueError("The CVE scope must be all, selected or referenced.")
    out["cve_scope"]=scope
    cve_ids=[item.upper() for item in _string_list(value.get("cve_ids"),"cve_ids")]
    if any(not CVE_ID_PATTERN.match(item) for item in cve_ids):raise ValueError("Selected CVEs look like CVE-2024-1234.")
    if cve_ids:out["cve_ids"]=cve_ids
    if scope=="selected" and not cve_ids:raise ValueError("Choose at least one CVE for the selected CVE scope.")
    products=_string_list(value.get("cve_products"),"cve_products",200)
    if products:out["cve_products"]=products
    for name in ("cve_published_from","cve_published_to"):
        day=_date(value.get(name),name)
        if day:out[name]=day
    if out.get("cve_published_from") and out.get("cve_published_to") and out["cve_published_from"]>out["cve_published_to"]:raise ValueError("The CVE date range starts after it ends.")
    excluded=_string_list(value.get("excluded_licenses"),"excluded_licenses",50)
    unknown_licenses=[item for item in excluded if item not in _registry.LICENSES]
    if unknown_licenses:raise ValueError("Unknown licenses: "+", ".join(unknown_licenses))
    if excluded:out["excluded_licenses"]=excluded
    if value.get("evidence_max_chars") not in (None,""):out["evidence_max_chars"]=_whole(value.get("evidence_max_chars"),"The evidence text limit",200,1000000)
    if _flag(value.get("include_watchlist")):out["include_watchlist"]=True
    return out
def _selectable_keys():
    keys=[]
    for source in _registry.selectable_sources(True):
        keys.append(source.key)
        keys.extend(child.key for child in _registry.children_of(source.key) if child.readable)
    return keys
def normalize_sources(value,include_review):
    keys=_string_list(value,"sources",SOURCE_SELECTION_LIMIT*4)
    if not keys:raise ValueError("Choose at least one source to export.")
    allowed=set(_selectable_keys())
    chosen=[]
    for key in keys:
        entry=_registry.lookup(key)
        if entry is None or not entry.registered:raise ValueError(f"AI Futures never reads {key}: {_registry.UNREGISTERED_REASON}")
        if entry.key not in allowed:raise ValueError(f"AI Futures never reads {entry.key}: {entry.reason}")
        if entry.parent and entry.parent not in keys:raise ValueError(f"{entry.key} is read with {entry.parent}, so select that source too.")
        if entry.opt_in and not include_review:raise ValueError(f"{entry.key} needs explicit selection and review. Turn on review sources to use it.")
        if entry.key not in chosen:chosen.append(entry.key)
    if len(chosen)>SOURCE_SELECTION_LIMIT:raise ValueError(f"Choose at most {SOURCE_SELECTION_LIMIT} sources.")
    return chosen
def normalize_profiles(value):
    chosen=_string_list(value,"profiles",len(_profiles.PROFILE_IDS))
    if not chosen:raise ValueError("Choose at least one export profile.")
    for profile_id in chosen:_profiles.get(profile_id)
    for profile_id in _profiles.expand(chosen):
        if _profiles.converter_class(profile_id) is None:raise ValueError(f"The {_profiles.get(profile_id).label} profile is not installed.")
    return chosen
def normalize_limits(value):
    value=value if isinstance(value,dict) else {}
    unknown=sorted(set(value)-set(DEFAULT_LIMITS))
    if unknown:raise ValueError("Unknown export limits: "+", ".join(unknown))
    return {name:_whole(value.get(name,default),name,*LIMIT_BOUNDS[name]) if value.get(name) not in (None,"") else default for name,default in DEFAULT_LIMITS.items()}
def normalize_output(value,required):
    value=value if isinstance(value,dict) else {}
    mode=str(value.get("mode") or _package.MODE_FOLDER)
    if mode not in _package.MODES:raise ValueError("Choose a folder, a ZIP file or an encrypted package.")
    folder=str(value.get("folder") or "").strip()
    if required:
        if not folder:raise ValueError("Choose the folder the dataset package is written to.")
        if not os.path.isabs(folder) or not os.path.isdir(folder):raise ValueError("The output folder does not exist. Choose it again.")
        folder=os.path.realpath(folder)
        data_dir=os.path.realpath(_common_db.data_dir())
        try:inside=os.path.commonpath([data_dir,folder])==data_dir
        except ValueError:inside=False
        if inside:raise ValueError("Choose an output folder outside the LOYA data folder.")
    return {"mode":mode,"folder":folder}
def normalize_config(config,require_output=True):
    config=config if isinstance(config,dict) else {}
    known=("dataset_key","dataset_name","dataset_version","base_version","profiles","sources","include_review","options","split","chunk","include_utilities","output","limits")
    unknown=sorted(set(config)-set(known))
    if unknown:raise ValueError("Unknown export settings: "+", ".join(unknown))
    include_review=_flag(config.get("include_review"))
    name=_text(config.get("dataset_name") or DEFAULT_DATASET_NAME,DATASET_NAME_LIMIT)
    version=str(config.get("dataset_version") or _layout.DEFAULT_DATASET_VERSION).strip()
    _layout.package_name(name,version)
    base=str(config.get("base_version") or "").strip() or None
    if base and not re.match(_layout.DATASET_VERSION_PATTERN,base):raise ValueError("A base version looks like 1.0.0.")
    split=config.get("split") if isinstance(config.get("split"),dict) else {}
    chunk=config.get("chunk") if isinstance(config.get("chunk"),dict) else {}
    settings={"dataset_key":_review.clean_dataset_key(config.get("dataset_key") or DEFAULT_DATASET_KEY),"dataset_name":name,"dataset_version":version,"base_version":base,"profiles":normalize_profiles(config.get("profiles")),"sources":normalize_sources(config.get("sources"),include_review),"include_review":include_review,"options":normalize_options(config.get("options")),"split_seed":_whole(split.get("seed",_layout.DEFAULT_SPLIT_SEED),"The split seed",0,2**31-1),"split_ratios":_splits.check_ratios(split.get("ratios") or _layout.DEFAULT_SPLIT_RATIOS),"chunk_tokens":_whole(chunk.get("tokens",_layout.DEFAULT_CHUNK_TOKENS),"The chunk size",1,1000000),"chunk_overlap":_whole(chunk.get("overlap",_layout.DEFAULT_CHUNK_OVERLAP),"The chunk overlap",0,1000000),"include_utilities":_flag(config.get("include_utilities")),"output":normalize_output(config.get("output"),require_output),"limits":normalize_limits(config.get("limits"))}
    if _profiles.RAG in _profiles.expand(settings["profiles"]):
        from Cores.Services.ai_futures.converters import rag as _rag
        _rag.chunk_settings(build_context(settings,bytearray(PSEUDONYM_KEY_BYTES)))
    return settings
def public_settings(settings):
    return {name:value for name,value in settings.items() if name not in ("output",)}|{"output":{"mode":settings["output"]["mode"],"folder_chosen":bool(settings["output"]["folder"])}}
def build_context(settings,pseudonym_key,cancel_event=None,progress=None,export_id=None):
    options=dict(settings["options"])
    for profile_id in PROFILE_OPTIONS:
        if profile_id in options:options[profile_id]=dict(options[profile_id])
    if settings["include_utilities"]:options["include_utilities"]=True
    if options.get("cve_scope")=="referenced":options["referenced_cve_ids"]=set(watchlist_cve_ids() if options.get("include_watchlist") else ())
    return _contracts.ExportContext(export_id=export_id or "export-"+secrets.token_hex(8),dataset_key=settings["dataset_key"],dataset_name=settings["dataset_name"],dataset_version=settings["dataset_version"],base_version=settings["base_version"],profile_ids=tuple(settings["profiles"]),source_keys=tuple(settings["sources"]),include_review=settings["include_review"],options=options,split_seed=settings["split_seed"],split_ratios=tuple(settings["split_ratios"]),chunk_tokens=settings["chunk_tokens"],chunk_overlap=settings["chunk_overlap"],pseudonym_key=pseudonym_key,cancel_event=cancel_event or threading.Event(),is_locked=_common_db.is_locked,progress=progress)
def watchlist_cve_ids():
    try:
        from Cores.Services import cve_service as _cve_service
        terms=_cve_service.get_settings().get("watchlist") or []
    except Exception:return []
    return sorted({str(term).strip().upper() for term in terms if CVE_ID_PATTERN.match(str(term).strip())})
def map_attributes(record):
    attributes=record.attributes or {}
    changed=None
    if record.record_type=="chain" and isinstance(attributes.get("steps"),list):
        steps=[]
        for step in attributes["steps"]:
            if isinstance(step,dict) and "src" in step and "command_src" not in step:step=dict(step,command_src=step["src"])
            steps.append(step)
        if steps!=attributes["steps"]:changed=dict(attributes,steps=steps)
    if record.record_type=="cve" and not attributes.get("products") and isinstance(attributes.get("affected"),list):
        products=[" ".join(part for part in (str(item.get("vendor") or ""),str(item.get("product") or "")) if part) for item in attributes["affected"] if isinstance(item,dict)]
        products=[item for item in dict.fromkeys(products) if item]
        if products:changed=dict(changed or attributes,products=products)
    if changed is None:return record
    return dataclasses.replace(record,attributes=changed).finalized()
def adapter_paths(source_keys):
    ordered=[]
    for key in source_keys:
        path=_registry.decision(key).adapter
        if path and path not in ordered:ordered.append(path)
    def is_cve(path):return any(key.startswith(CVE_SOURCE_PREFIXES) for key in source_keys if _registry.decision(key).adapter==path)
    return [path for path in ordered if not is_cve(path)]+[path for path in ordered if is_cve(path)]
def load_adapters(source_keys):
    out=[]
    for path in adapter_paths(source_keys):
        component=_profiles.load_component(path)
        if component is None:raise ValueError("A source adapter of this selection is not installed.")
        out.append(component())
    return out
def clean_code(value):
    code=CODE_CLEAN_PATTERN.sub("_",str(value or "").lower()).strip("_")[:63]
    if not code or not code[0].isalpha():code=("x_"+code)[:63]
    return code if len(code)>=2 else code+"_"
def strip_stage(reason):return clean_code(str(reason).split(".",1)[-1])
def skipped_counts(component):
    value=getattr(component,"skipped",None)
    out=collections.Counter()
    if isinstance(value,dict):
        for reason,count in value.items():
            if isinstance(count,int) and not isinstance(count,bool) and count>0:out[clean_code(reason)]+=count
    elif isinstance(value,list):
        for item in value:
            if isinstance(item,dict) and item.get("reason"):out[clean_code(item["reason"])]+=1
    return out
def plain_excerpt(record,limit=EXCERPT_CHARS):
    content=record.content or ""
    if record.content_format=="html" or _common.looks_like_html(content):content=_common.PlainView(content,True).text
    return _text(html.unescape(content) if record.content_format=="html" else content,limit)
def record_view(record,decision=None,reasons=()):
    out={"id":record.id,"record_type":record.record_type,"source_key":_registry.decision((record.source or {}).get("key")).key,"review_status":record.review_status,"decision":decision or _contracts.ACCEPT,"reasons":sorted({strip_stage(reason) for reason in reasons})}
    if (decision or _contracts.ACCEPT)==_contracts.ACCEPT:
        out["title"]=_text(record.title,TITLE_CHARS)
        out["excerpt"]=plain_excerpt(record)
    return out
def registry_source(record,key):
    source=record.source if isinstance(record.source,dict) else {}
    if source.get("key")==key:return record
    return dataclasses.replace(record,source=dict(source,key=key))
def schema_payload(path):
    schema=_profiles.load_component(path)
    if not isinstance(schema,dict):return None
    return dict({"$schema":SCHEMA_DIALECT},**schema)
class ExportRun:
    def __init__(self,settings,context,writer=None,store=None,restricted=None,previous_assignments=None,incremental=None):
        self.settings=settings
        self.incremental=incremental
        self.context=context
        self.writer=writer
        self.outer_progress=context.progress
        context.progress=self.on_progress
        self.restricted=_restricted.RestrictedSource(restricted)
        self.chain=_pipeline.ProcessorChain(restricted=self.restricted,store=store)
        self.limits=settings["limits"]
        self.selected=_profiles.expand(settings["profiles"])
        self.counts=collections.Counter()
        self.by_source={}
        self.reasons=collections.Counter()
        self.adapter_skipped=collections.Counter()
        self.adapters=[]
        self.converters={}
        self.held=[]
        self.held_bytes=0
        self.held_peak=0
        self.streamed_rows=0
        self.row_total=0
        self.licenses=set()
        self.taxonomy={name:collections.Counter() for name in ("record_types","categories","tags","platform","technology")}
        self.issues=[]
        self.issue_overflow=0
        self.duplicate_keys=set()
        self.metadata_buffer=collections.defaultdict(list)
        self.quarantine_buffer=[]
        self.splitter=_splits.GroupedSplitter(previous_assignments)
        self.split_assignments={}
        self.estimated_total=None
        self.stage=""
        self.truncated=False
        self.wiped=False
    def on_progress(self,stage,done,total=None):
        if stage=="read":return
        self.forward(stage,done,total)
    def forward(self,stage,done,total=None):
        self.stage=stage
        if callable(self.outer_progress):self.outer_progress(stage,int(done),None if total is None else int(total))
    def check(self):self.context.check_cancelled()
    def source_stats(self,key):
        if key not in self.by_source:self.by_source[key]=collections.Counter()
        return self.by_source[key]
    def estimate(self):
        total=0
        for adapter in self.adapters:
            try:count=adapter.count_records(self.context)
            except _contracts.ExportCancelled:raise
            except _contracts.ExportLocked:raise
            except Exception:count=None
            if count is None:return None
            total+=count
        return total
    def prepare(self):
        self.adapters=load_adapters(self.context.source_keys)
        for profile_id in self.selected:
            component=_profiles.converter_class(profile_id)
            if component is None:raise ValueError(f"The {_profiles.get(profile_id).label} profile is not installed.")
            self.converters[profile_id]=component()
        self.estimated_total=self.estimate()
    def add_issue(self,issue):
        if len(self.issues)>=ISSUE_LIMIT:
            self.issue_overflow+=1;return
        self.issues.append(issue)
    def read_records(self):
        for adapter in self.adapters:
            self.check()
            for record in adapter.iter_records(self.context):
                yield map_attributes(record)
            self.adapter_skipped.update(skipped_counts(adapter))
        for source in EXTRA_RECORD_SOURCES:
            for record in source(self.context) or ():yield record
    def process(self,record):
        result=self.chain.process(record,self.context)
        key=_registry.decision((result.record.source or {}).get("key")).key
        stats=self.source_stats(key)
        stats["read"]+=1
        self.counts["source"]+=1
        if self.counts["source"]>self.limits["max_records"]:raise ValueError(f"The selection holds more than {self.limits['max_records']} records. Narrow it or raise the record limit.")
        for reason in result.reasons:self.reasons[(result.decision,reason)]+=1
        if result.decision==_contracts.QUARANTINE:
            stats["quarantined"]+=1;self.counts["quarantined"]+=1
        elif result.decision==_contracts.REJECT:
            stats["rejected"]+=1;self.counts["rejected"]+=1
        elif result.record.review_status==_models.REVIEW_APPROVED:
            stats["approved"]+=1;self.counts["approved"]+=1
        else:
            stats["pending"]+=1;self.counts["pending"]+=1
        if self.counts["source"]%REPORT_EVERY==0:self.forward("review",self.counts["source"],self.estimated_total)
        return result,key
    def note_approved(self,record,key):
        source=record.source or {}
        for license_id in source.get("licenses") or ():
            if license_id in _registry.LICENSES:self.licenses.add(license_id)
        self.count_taxonomy("record_types",record.record_type)
        if record.category_path:self.count_taxonomy("categories","/".join(record.category_path[:3]))
        for name in ("tags","platform","technology"):
            for value in getattr(record,name) or ():self.count_taxonomy(name,value)
        change=self.incremental.observe(record) if self.incremental is not None else None
        self.metadata_row("provenance",{"record_id":record.id,"record_type":record.record_type,"source_key":key,"origin":source.get("origin"),"licenses":sorted(source.get("licenses") or []),"source_hash":source.get("source_hash"),"content_hash":record.content_hash,"review_status":record.review_status,"created_at":record.created_at,"updated_at":record.updated_at,"change":change})
        for item in record.relationships or ():
            self.metadata_row("relationships",{"source":record.id,"type":item.get("type"),"target":item.get("target"),"attributes":item.get("attributes") or {}})
        referenced=self.context.options.get("referenced_cve_ids")
        if isinstance(referenced,set):
            for item in record.relationships or ():
                if item.get("type")=="references_cve" and str(item.get("target") or "").startswith("cve:"):referenced.add(item["target"][4:].upper())
            for item in record.references or ():
                if item.get("kind")=="cve" and CVE_ID_PATTERN.match(str(item.get("value") or "")):referenced.add(str(item["value"]).upper())
    def count_taxonomy(self,name,value):
        counter=self.taxonomy[name]
        value=_text(value,200)
        if value and (value in counter or len(counter)<TAXONOMY_LIMIT):counter[value]+=1
    def metadata_row(self,name,payload):
        if self.writer is None:return
        buffer=self.metadata_buffer[name]
        buffer.append(_contracts.OutputRow(_profiles.COMPLETE,_layout.METADATA_FILES[name],"jsonl",{key:value for key,value in payload.items() if value not in (None,"",[],{})},(payload.get("record_id") or payload.get("source"),)))
        if len(buffer)>=WRITE_BATCH:self.flush_metadata(name)
    def flush_metadata(self,name=None):
        for key in [name] if name else list(self.metadata_buffer):
            rows=self.metadata_buffer.get(key)
            if rows:
                self.writer.write_rows(rows,self.context)
                self.metadata_buffer[key]=[]
    def quarantine(self,result,key):
        self.quarantine_buffer.append({"record_id":result.record.id,"record_type":result.record.record_type,"source_key":key,"stage":result.stage,"reasons":sorted({strip_stage(reason) for reason in result.reasons})})
        if len(self.quarantine_buffer)>=WRITE_BATCH:self.flush_quarantine()
    def flush_quarantine(self):
        if self.quarantine_buffer and self.writer is not None:
            self.writer.write_quarantine(self.quarantine_buffer,self.context)
        self.quarantine_buffer=[]
    def approved_records(self):
        for record in self.read_records():
            self.check()
            result,key=self.process(record)
            if result.decision==_contracts.QUARANTINE:self.quarantine(result,key)
            if result.decision!=_contracts.ACCEPT or result.record.review_status!=_models.REVIEW_APPROVED:continue
            if self.license_excluded(result.record,key):continue
            record=registry_source(result.record,key)
            self.note_approved(record,key)
            yield record
    def license_excluded(self,record,key):
        blocked=set(self.context.options.get("excluded_licenses") or ())
        if not blocked or not blocked&set((record.source or {}).get("licenses") or ()):return False
        stats=self.source_stats(key)
        stats["approved"]-=1;stats["rejected"]+=1
        self.counts["approved"]-=1;self.counts["rejected"]+=1
        self.reasons[(_contracts.REJECT,"license.excluded")]+=1
        return True
    def count_row(self):
        self.row_total+=1
        if self.row_total>self.limits["max_rows"]:raise ValueError(f"The export would hold more than {self.limits['max_rows']} rows. Narrow the selection or raise the row limit.")
    def row_bytes(self,row):
        if isinstance(row.payload,str):size=len(row.payload)
        elif isinstance(row.token_estimate,int) and not isinstance(row.token_estimate,bool) and row.token_estimate>0:size=row.token_estimate*_fingerprints.CHARACTERS_PER_TOKEN*2
        else:size=len(_models.canonical_json(row.payload))
        return (size+ROW_OVERHEAD_BYTES)*ROW_MEMORY_FACTOR
    def hold(self,row,group_key=None):
        self.count_row()
        if group_key:row.group_key=group_key
        self.held.append(row)
        self.held_bytes+=self.row_bytes(row)
        self.held_peak=max(self.held_peak,len(self.held))
        if self.held_bytes>self.limits["max_memory_mb"]*1024*1024:raise ValueError(f"The export needs more than {self.limits['max_memory_mb']} MB of memory. Narrow the selection or raise the memory limit.")
    def fan_out(self,records,streaming):
        held=[(profile_id,converter) for profile_id,converter in self.converters.items() if profile_id not in streaming]
        for record in records:
            group_key=_evaluation.scenario_key(record)
            for profile_id,converter in held:
                if not converter.accepts(record):continue
                for row in converter.convert(record,self.context) or ():self.hold(row,group_key)
            for profile_id in streaming:
                if self.converters[profile_id].accepts(record):
                    yield record
                    break
    def duplicate_seen(self,row):
        key=_fingerprints.exact_key(row.payload if isinstance(row.payload,str) else _fingerprints.row_text(row.payload))
        if key is None:return False
        marker=(row.profile_id,row.path,key[:32])
        if marker in self.duplicate_keys:return True
        self.duplicate_keys.add(marker)
        return False
    def write_streamed(self,rows):
        schema=_validate.SchemaCheck()
        batch=[]
        for row in rows:
            self.count_row()
            found=schema.row_issues(row)
            for issue in found:self.add_issue(issue)
            if any(issue.severity==_contracts.ISSUE_ERROR for issue in found):
                self.counts["invalid_rows"]+=1;continue
            if self.duplicate_seen(row):
                self.counts["duplicate"]+=1
                self.add_issue(_contracts.Issue("exact_duplicate",_contracts.ISSUE_WARNING,"This row repeats an earlier row of the same file (same normalized text).",tuple(row.record_ids),row.path))
            batch.append(row)
            if len(batch)>=WRITE_BATCH:
                self.writer.write_rows(batch,self.context);self.streamed_rows+=len(batch);batch=[]
                self.forward("write",self.streamed_rows)
        if batch:
            self.writer.write_rows(batch,self.context);self.streamed_rows+=len(batch)
    def convert(self):
        streaming=[profile_id for profile_id in STREAMED_PROFILES if profile_id in self.converters and callable(getattr(self.converters[profile_id],"stream",None))]
        records=self.fan_out(self.approved_records(),streaming)
        if streaming:
            driver=self.converters[streaming[0]]
            self.write_streamed(driver.stream(records,self.context))
        else:
            for _record in records:pass
        self.forward("review",self.counts["source"],self.counts["source"])
        self.flush_metadata();self.flush_quarantine()
        for profile_id,converter in self.converters.items():
            self.check()
            rows=list(converter.finish(self.context) or ())
            if profile_id in streaming:self.write_streamed(rows)
            else:
                for row in rows:self.hold(row)
        self.forward("convert",len(self.held),len(self.held))
    def quality(self):
        rows=self.held
        families={_fingerprints.family(row.profile_id) for row in rows}
        if "evaluation" in families and families&set(_leakage.GUARDED_FAMILIES):
            index_rows=[row for row in rows if row.path==_rag.INDEX_PATH]
            rows,dropped=_leakage.LeakageCheck().isolate_benchmark([row for row in rows if row.path!=_rag.INDEX_PATH])
            rows=rows+[rebuild_rag_index(row,rows) for row in index_rows]
            if dropped:
                self.counts["benchmark_isolated"]+=dropped
                self.add_issue(_contracts.Issue("benchmark_rows_removed",_contracts.ISSUE_INFO,f"{dropped} training or RAG rows shared a source record or text with the evaluation benchmark, so they were left out."))
        self.check()
        self.forward("split",0,len(rows))
        self.splitter.assign(rows,self.context)
        self.split_assignments=dict(self.splitter.assignments)
        self.check()
        self.forward("quality",0,len(rows))
        schema=_validate.SchemaCheck()
        kept=[]
        for row in rows:
            found=schema.row_issues(row)
            for issue in found:self.add_issue(issue)
            if any(issue.severity==_contracts.ISSUE_ERROR for issue in found):self.counts["invalid_rows"]+=1
            else:kept.append(row)
        self.check()
        near=len(kept)<=NEAR_DUPLICATE_ROW_LIMIT
        if not near:self.add_issue(_contracts.Issue("near_duplicates_not_checked",_contracts.ISSUE_INFO,f"More than {NEAR_DUPLICATE_ROW_LIMIT} rows, so only exact duplicates were looked for inside each file. Splits still keep near duplicates together."))
        for issue in _dedupe.DuplicateCheck(near=near).check(kept,self.context):
            if issue.code=="exact_duplicate":self.counts["duplicate"]+=1
            self.add_issue(issue)
        self.check()
        for issue in _conflicts.ConflictCheck().check(kept,self.context):self.add_issue(issue)
        self.check()
        for issue in _leakage.LeakageCheck().check(kept,self.context):self.add_issue(issue)
        self.held=kept
        self.forward("quality",len(kept),len(kept))
    def write(self):
        total=len(self.held)
        for start in range(0,total,WRITE_BATCH):
            self.writer.write_rows(self.held[start:start+WRITE_BATCH],self.context)
            self.forward("write",self.streamed_rows+min(total,start+WRITE_BATCH),self.streamed_rows+total)
        self.held=[]
        self.held_bytes=0
    def summary_issues(self):
        for (decision,reason),count in sorted(self.reasons.items()):
            if decision==_contracts.ACCEPT and not reason.startswith(("classify.","review.")):continue
            severity=_contracts.ISSUE_INFO if decision==_contracts.ACCEPT else _contracts.ISSUE_WARNING
            label={_contracts.ACCEPT:"kept",_contracts.QUARANTINE:"quarantined",_contracts.REJECT:"rejected"}[decision]
            self.add_issue(_contracts.Issue(clean_code(reason.replace(".","_")),severity,f"{count} records {label} at the {reason.split('.',1)[0]} step."))
        for reason,count in sorted(self.adapter_skipped.items()):self.add_issue(_contracts.Issue(clean_code("source_skipped_"+reason),_contracts.ISSUE_INFO,f"{count} source rows were skipped while reading ({reason})."))
        for profile_id,converter in self.converters.items():
            issues=getattr(converter,"issues",None)
            if callable(issues):
                for issue in issues():self.add_issue(issue)
            else:
                for reason,count in sorted(skipped_counts(converter).items()):self.add_issue(_contracts.Issue(clean_code(profile_id+"_skipped_"+reason),_contracts.ISSUE_INFO,f"{count} records were not used by the {_profiles.get(profile_id).label} profile ({reason})."))
        if self.counts["pending"]:self.add_issue(_contracts.Issue("records_not_approved",_contracts.ISSUE_INFO,f"{self.counts['pending']} records are not approved for this dataset yet, so they were left out."))
        if self.issue_overflow:self.issues.append(_contracts.Issue("issues_truncated",_contracts.ISSUE_WARNING,f"{self.issue_overflow} more issues were found and not listed."))
    def write_schemas(self):
        for profile_id,path,relative_path,applies_to in SCHEMA_FILES:
            if profile_id not in self.selected:continue
            schema=schema_payload(path)
            if schema is not None:self.writer.write_schema(relative_path,schema,applies_to)
    def write_deletions(self):
        if self.incremental is None:return 0
        batch=[];total=0
        for payload in self.incremental.deletions():
            batch.append(_contracts.OutputRow(_profiles.COMPLETE,_layout.METADATA_FILES["deletions"],"jsonl",payload,(payload["record_id"],)))
            if len(batch)>=WRITE_BATCH:
                self.writer.write_rows(batch,self.context);total+=len(batch);batch=[]
        if batch:
            self.writer.write_rows(batch,self.context);total+=len(batch)
        return total
    def write_taxonomy(self):
        payload={"record_types":dict(sorted(self.taxonomy["record_types"].items()))}
        for name in ("categories","tags","platform","technology"):payload[name]=dict(self.taxonomy[name].most_common(TAXONOMY_LIMIT))
        self.writer.write_rows([_contracts.OutputRow(_profiles.COMPLETE,_layout.METADATA_FILES["taxonomy"],"json",payload,())],self.context)
    def manifest_counts(self):
        skipped=self.counts["rejected"]+self.counts["pending"]
        return {"source":self.counts["source"],"approved":self.counts["approved"],"skipped":skipped,"quarantined":self.counts["quarantined"],"duplicate":self.counts["duplicate"]}
    def manifest_sources(self):
        out=[]
        for key in self.context.source_keys:
            entry=_registry.decision(key)
            stats=self.by_source.get(entry.key,collections.Counter())
            out.append({"key":entry.key,"classification":entry.classification,"origin":entry.origin,"licenses":list(entry.licenses),"records":stats["read"],"approved":stats["approved"],"quarantined":stats["quarantined"],"rejected":stats["rejected"],"pending":stats["pending"]})
        return out
    def execute(self):
        try:
            self.check()
            self.prepare()
            self.forward("read",0,self.estimated_total)
            self.write_schemas()
            self.convert()
            self.quality()
            self.write()
            self.summary_issues()
            self.writer.write_issues(self.issues,self.context)
            self.write_taxonomy()
            deletions=self.write_deletions()
            self.check()
            self.forward("finalize",0,1)
            result=self.writer.finalize({"counts":self.manifest_counts(),"sources":self.manifest_sources(),"licenses":sorted(self.licenses),"deletions":deletions},self.context)
            self.forward("finalize",1,1)
            return self.result(result)
        except BaseException:
            if self.writer is not None:self.writer.abort()
            raise
        finally:self.wipe()
    def result(self,result):
        out={name:result[name] for name in ("name","path","mode","encrypted","files","counts","manifest_sha256")}
        manifest=result.get("manifest") or {}
        out.update({"dataset_name":manifest.get("dataset_name"),"dataset_version":manifest.get("dataset_version"),"profiles":manifest.get("profiles"),"splits":(manifest.get("splits") or {}).get("total"),"token_estimates":(manifest.get("token_estimates") or {}).get("total"),"issues":len(self.issues),"streamed_rows":self.streamed_rows,"held_rows_peak":self.held_peak,"review":{"pending":self.counts["pending"],"rejected":self.counts["rejected"]}})
        if self.incremental is not None:out["changes"]=self.incremental.summary()
        out["validation"]=None if result.get("encrypted") else validation_summary(validate_package_path(result["path"]))
        return out
    def wipe(self):
        if self.wiped:return
        self.wiped=True
        key=self.context.pseudonym_key
        if isinstance(key,bytearray):key[:]=bytes(len(key))
        self.context.pseudonym_key=b""
        self.restricted.forget()
        for processor in self.chain.processors:
            forget=getattr(processor,"forget_snapshot",None)
            if callable(forget):forget()
        self.held=[];self.held_bytes=0
        self.metadata_buffer.clear();self.quarantine_buffer=[]
        self.duplicate_keys=set()
        self.context.options.pop("referenced_cve_ids",None)
    def inspect(self,sample_size,deadline,wanted_status=None,wanted_ids=None):
        self.adapters=load_adapters(self.context.source_keys)
        per_source=collections.Counter()
        samples=[];truncated=False
        for adapter in self.adapters:
            for record in adapter.iter_records(self.context):
                self.check()
                record=map_attributes(record)
                key=_registry.decision((record.source or {}).get("key")).key
                if wanted_ids is None and wanted_status is None and per_source[key]>=sample_size:
                    if time.monotonic()>deadline:
                        truncated=True;break
                    continue
                per_source[key]+=1
                result,_key=self.process(record)
                yield result,key
                if time.monotonic()>deadline:
                    truncated=True;break
            self.adapter_skipped.update(skipped_counts(adapter))
            if truncated:break
        for source in [] if truncated else EXTRA_RECORD_SOURCES:
            for record in source(self.context) or ():
                self.check()
                key=_registry.decision((record.source or {}).get("key")).key
                if wanted_ids is None and wanted_status is None and per_source[key]>=sample_size:continue
                per_source[key]+=1
                result,_key=self.process(record)
                yield result,key
                if time.monotonic()>deadline:
                    truncated=True;break
            if truncated:break
        self.truncated=truncated
def validate_config(config):
    errors=[];warnings=[]
    try:settings=normalize_config(config,require_output=False)
    except ValueError as error:return {"valid":False,"errors":[str(error)],"warnings":[],"needs_pin":False,"needs_password":False}
    selected=_profiles.expand(settings["profiles"])
    record_types=set()
    for key in settings["sources"]:record_types.update(_registry.decision(key).record_types)
    for profile_id in selected:
        if not record_types&set(_profiles.get(profile_id).record_types):warnings.append(f"No selected source feeds the {_profiles.get(profile_id).label} profile.")
    if "db:Notes" in settings["sources"] and "db:Commands" not in settings["sources"]:warnings.append("Command cards inside notes are exported only when Commands is selected too.")
    for profile_id,formats in (settings["options"].get("optional_formats") or {}).items():
        for file_format in formats:
            if not _profiles.optional_format_available(file_format):warnings.append(f"{file_format} output needs an optional package that is not installed, so it is skipped.")
    output=config.get("output") if isinstance(config,dict) else None
    if isinstance(output,dict) and output.get("folder"):
        try:normalize_output(output,True)
        except ValueError as error:errors.append(str(error))
    mode=settings["output"]["mode"]
    needs_pin=mode!=_package.MODE_ENCRYPTED and _common_db.encryption_configured()
    if needs_pin:warnings.append("Encryption at rest is on, so a readable package needs your LOYA password.")
    return {"valid":not errors,"errors":errors,"warnings":warnings,"needs_pin":needs_pin,"needs_password":mode==_package.MODE_ENCRYPTED,"settings":public_settings(settings),"package_name":_layout.package_name(settings["dataset_name"],settings["dataset_version"])+_package.extension(mode)}
def _inspection(config,sample_size=None):
    settings=normalize_config(config,require_output=False)
    if _common_db.is_locked():raise _contracts.ExportLocked("LOYA is locked. Unlock it to continue.")
    context=build_context(settings,session_pseudonym_key(settings["dataset_key"]))
    return settings,ExportRun(settings,context)
def preview(config,sample_size=None):
    sample_size=_whole(sample_size if sample_size not in (None,"") else PREVIEW_SAMPLE,"The preview size",1,PREVIEW_SAMPLE_LIMIT)
    settings,run=_inspection(config)
    try:
        deadline=time.monotonic()+PREVIEW_SECONDS
        decisions=collections.Counter();statuses=collections.Counter();reasons=collections.Counter()
        samples=[]
        for result,key in run.inspect(sample_size,deadline):
            decisions[result.decision]+=1
            statuses["quarantined" if result.decision==_contracts.QUARANTINE else "rejected" if result.decision==_contracts.REJECT else result.record.review_status]+=1
            for reason in result.reasons:reasons[strip_stage(reason)]+=1
            view=record_view(result.record,result.decision,result.reasons)
            view["profiles"]=[profile_id for profile_id in _profiles.profiles_for_record_type(result.record.record_type) if profile_id in run.selected]
            samples.append(view)
        estimates={}
        for adapter in run.adapters:
            try:count=adapter.count_records(run.context)
            except (_contracts.ExportCancelled,_contracts.ExportLocked):raise
            except Exception:count=None
            for key in adapter.source_keys:
                entry=_registry.decision(key)
                if entry.key in settings["sources"]:estimates[entry.key]=count
        return {"sampled":len(samples),"truncated":run.truncated,"decisions":dict(decisions),"statuses":dict(statuses),"reasons":dict(reasons.most_common(50)),"estimates":estimates,"records":samples,"profiles":list(run.selected)}
    finally:run.wipe()
def review_queue(config,limit=50,offset=0,status=_models.REVIEW_PENDING):
    limit=_whole(limit,"The page size",1,REVIEW_PAGE_LIMIT);offset=_whole(offset or 0,"The page start",0,10**9)
    if status not in (_models.REVIEW_PENDING,_models.REVIEW_APPROVED,"all"):raise ValueError("Show pending, approved or all records.")
    settings,run=_inspection(config)
    try:
        items=[];total=0
        for result,key in run.inspect(0,time.monotonic()+PREVIEW_SECONDS*4,wanted_status=status):
            if result.decision!=_contracts.ACCEPT:continue
            if status!="all" and result.record.review_status!=status:continue
            if offset<=total<offset+limit:
                view=record_view(result.record,result.decision,result.reasons)
                view["stale"]=any(reason.endswith("approval_stale") for reason in result.reasons)
                items.append(view)
            total+=1
        return {"items":items,"total":total,"offset":offset,"limit":limit,"truncated":run.truncated,"dataset_key":settings["dataset_key"]}
    finally:run.wipe()
def decide(config,record_ids,decision,store=None):
    if decision not in (_models.REVIEW_APPROVED,_models.REVIEW_REJECTED,_models.REVIEW_PENDING):raise ValueError("A review decision is approved, rejected or pending.")
    wanted=set(_string_list(record_ids,"record_ids",10000))
    if not wanted or not all(_models.is_record_id(item) for item in wanted):raise ValueError("Choose records by their AI Futures record ids.")
    store=store or _review.ApprovalStore()
    settings,run=_inspection(config)
    try:
        updated=0;found=set()
        for result,key in run.inspect(0,time.monotonic()+PREVIEW_SECONDS*8,wanted_ids=wanted):
            if result.record.id not in wanted or result.record.id in found:continue
            found.add(result.record.id)
            record=result.record
            if result.decision!=_contracts.ACCEPT:
                if result.stage!="review" or tuple(result.reasons)[-1:]!=("review."+_review.REVIEW_REJECTED,):continue
                record=dataclasses.replace(record,review_status=_models.REVIEW_PENDING)
            store.decide_record(settings["dataset_key"],record,decision)
            updated+=1
        return {"updated":updated,"missing":sorted(wanted-found),"refused":len(found)-updated,"truncated":run.truncated}
    finally:run.wipe()
def approve_source(config,source_key,store=None):
    entry=_registry.lookup(source_key)
    if entry is None or entry.classification!=_registry.ELIGIBLE:raise ValueError("Only eligible sources can be approved in one step. Approve review records one by one.")
    config=dict(config or {})
    chosen=_string_list(config.get("sources"),"sources",SOURCE_SELECTION_LIMIT*4)
    config["sources"]=[entry.key]+[child.key for child in _registry.children_of(entry.key) if child.key in chosen]
    store=store or _review.ApprovalStore()
    settings,run=_inspection(config)
    try:
        records=[result.record for result,key in run.inspect(0,time.monotonic()+PREVIEW_SECONDS*8,wanted_status="all") if result.decision==_contracts.ACCEPT and key==entry.key and (result.record.source or {}).get("origin")!=_models.ORIGIN_AI_DRAFT]
        if run.truncated:raise ValueError("This source is too large to approve in one step.")
        return {"approved":store.approve_source(settings["dataset_key"],entry.key,records),"source_key":entry.key}
    finally:run.wipe()
def review_counts(dataset_key=DEFAULT_DATASET_KEY,store=None):
    return (store or _review.ApprovalStore()).counts(_review.clean_dataset_key(dataset_key))
def forget_reviews(dataset_key,store=None):
    dataset_key=_review.clean_dataset_key(dataset_key)
    forget_session_keys(dataset_key)
    return {"forgotten":(store or _review.ApprovalStore()).forget(dataset_key)}
def prepare_export(settings,cancel_event=None,progress=None,pin=None,password=None,pseudonym_key=None,previous_assignments=None,restricted=None,store=None,staging_parent=None,incremental=None):
    if pseudonym_key is not None and (not isinstance(pseudonym_key,(bytes,bytearray)) or len(pseudonym_key)<_models.PSEUDONYM_KEY_MIN_BYTES):raise ValueError("A saved pseudonym key needs at least 16 bytes.")
    key=bytearray(pseudonym_key) if pseudonym_key is not None else session_pseudonym_key(settings["dataset_key"])
    context=build_context(settings,key,cancel_event,progress)
    writer=_package.PackageWriter(settings["output"]["folder"],settings["output"]["mode"],password=password,pin=pin,staging_parent=staging_parent)
    run=ExportRun(settings,context,writer,store,restricted,previous_assignments,incremental)
    try:writer.begin(context)
    except BaseException:
        writer.abort();run.wipe()
        raise
    return run
def export(config,pin=None,password=None,**keywords):
    settings=normalize_config(config)
    return prepare_export(settings,pin=pin,password=password,**keywords).execute()
def catalog():
    sources=[]
    for source in _registry.selectable_sources(True):
        sources.append({"key":source.key,"classification":source.classification,"opt_in":source.opt_in,"reason":source.reason,"record_types":list(source.record_types),"origin":source.origin,"licenses":list(source.licenses),"children":[child.key for child in _registry.children_of(source.key) if child.readable]})
    profiles=[]
    for profile in _profiles.PROFILES:
        profiles.append({"id":profile.id,"label":profile.label,"folder":profile.folder,"formats":list(profile.formats),"optional_formats":[{"format":item,"available":_profiles.optional_format_available(item)} for item in profile.optional_formats],"record_types":list(profile.record_types),"needs_expected_answers":profile.needs_expected_answers,"installed":profile.id==_profiles.COMPLETE or _profiles.converter_class(profile.id) is not None,"frameworks":[{"id":framework_id,"label":_frameworks.get(framework_id)["label"]} for framework_id in _frameworks.for_profile(profile.id)]})
    return {"contract_version":_contracts.CONTRACT_VERSION,"format":_layout.DATASET_FORMAT,"format_version":_layout.DATASET_FORMAT_VERSION,"sources":sources,"profiles":profiles,"output_modes":list(_package.MODES),"cve_scopes":list(CVE_SCOPES),"licenses":[{"id":license_id,"name":entry["name"]} for license_id,entry in _registry.LICENSES.items()],"defaults":{"dataset_key":DEFAULT_DATASET_KEY,"dataset_name":DEFAULT_DATASET_NAME,"dataset_version":_layout.DEFAULT_DATASET_VERSION,"split":{"seed":_layout.DEFAULT_SPLIT_SEED,"ratios":list(_layout.DEFAULT_SPLIT_RATIOS)},"chunk":{"tokens":_layout.DEFAULT_CHUNK_TOKENS,"overlap":_layout.DEFAULT_CHUNK_OVERLAP},"limits":dict(DEFAULT_LIMITS),"output":{"mode":_package.MODE_FOLDER}},"limit_bounds":{name:list(bounds) for name,bounds in LIMIT_BOUNDS.items()},"encryption_at_rest":_common_db.encryption_configured()}
def validator_module():
    with _validator_lock:
        if _validator_state["module"] is None:
            spec=importlib.util.spec_from_file_location("loya_ai_futures_validate_dataset",VALIDATOR_PATH)
            module=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _validator_state["module"]=module
        return _validator_state["module"]
def validate_package_path(path):return validator_module().validate_package(path).as_dict()
def validation_summary(report,limit=50):
    return {"valid":report["valid"],"exit_code":report["exit_code"],"checked_files":report["checked_files"],"checked_rows":report["checked_rows"],"problems":len(report["issues"]),"warnings":len(report["warnings"]),"issues":[{name:item.get(name) for name in ("category","code","path","line","message")} for item in (report["issues"]+report["warnings"])[:limit]]}
def validate_package(path):
    path=os.path.realpath(str(path or ""))
    if not path or not os.path.exists(path):raise ValueError("Choose a dataset folder or ZIP file to check.")
    return validation_summary(validate_package_path(path))
