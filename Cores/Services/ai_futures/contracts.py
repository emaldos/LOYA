import dataclasses,re,threading
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures import registry as _registry
CONTRACT_VERSION="1.0"
PACKAGE="Cores.Services.ai_futures"
STAGES=("read","classify","sanitize","review","convert","quality","split","write","finalize")
ACCEPT="accept"
QUARANTINE="quarantine"
REJECT="reject"
DECISIONS=(ACCEPT,QUARANTINE,REJECT)
ISSUE_ERROR="error"
ISSUE_WARNING="warning"
ISSUE_INFO="info"
ISSUE_SEVERITIES=(ISSUE_ERROR,ISSUE_WARNING,ISSUE_INFO)
REASON_CODE_PATTERN=r"^[a-z][a-z0-9_]{1,63}$"
PROCESSORS=(("classify",PACKAGE+".processors.classify:SourceClassifier"),("secrets",PACKAGE+".processors.secrets:SecretFilter"),("sanitize",PACKAGE+".processors.sanitize:ContentSanitizer"),("pseudonymize",PACKAGE+".processors.pseudonym:Pseudonymizer"),("provenance",PACKAGE+".processors.provenance:ProvenanceCheck"),("review",PACKAGE+".review:ReviewGate"))
APPROVAL_STORE=PACKAGE+".review:ApprovalStore"
QUALITY_CHECKS=(("schema",PACKAGE+".quality.validate:SchemaCheck"),("duplicates",PACKAGE+".quality.dedupe:DuplicateCheck"),("conflicts",PACKAGE+".quality.conflicts:ConflictCheck"),("leakage",PACKAGE+".quality.leakage:LeakageCheck"))
SPLITTER=PACKAGE+".quality.splits:GroupedSplitter"
WRITERS={"jsonl":PACKAGE+".writers.jsonl:JsonlWriter","json":PACKAGE+".writers.json_files:JsonWriter","md":PACKAGE+".writers.text_files:MarkdownWriter","txt":PACKAGE+".writers.text_files:TextWriter","yaml":PACKAGE+".writers.yaml_files:YamlWriter","parquet":PACKAGE+".writers.parquet:ParquetWriter"}
PACKAGE_WRITER=PACKAGE+".writers.package:PackageWriter"
DRAFTER=PACKAGE+".generation:Drafter"
class ExportCancelled(Exception):
    pass
class ExportLocked(ValueError):
    pass
@dataclasses.dataclass
class ExportContext:
    export_id:str
    dataset_key:str="adhoc"
    dataset_name:str="LOYA dataset"
    dataset_version:str=_layout.DEFAULT_DATASET_VERSION
    base_version:str=None
    profile_ids:tuple=()
    source_keys:tuple=()
    include_review:bool=False
    options:dict=dataclasses.field(default_factory=dict)
    split_seed:int=_layout.DEFAULT_SPLIT_SEED
    split_ratios:tuple=_layout.DEFAULT_SPLIT_RATIOS
    chunk_tokens:int=_layout.DEFAULT_CHUNK_TOKENS
    chunk_overlap:int=_layout.DEFAULT_CHUNK_OVERLAP
    pseudonym_key:bytes=dataclasses.field(default=b"",repr=False,compare=False)
    cancel_event:threading.Event=dataclasses.field(default_factory=threading.Event,repr=False,compare=False)
    is_locked:object=dataclasses.field(default=None,repr=False,compare=False)
    progress:object=dataclasses.field(default=None,repr=False,compare=False)
    def cancel(self):self.cancel_event.set()
    def is_cancelled(self):return self.cancel_event.is_set()
    def check_cancelled(self):
        if self.cancel_event.is_set():raise ExportCancelled("The export was cancelled.")
        if callable(self.is_locked) and self.is_locked():raise ExportLocked("LOYA was locked, so the export stopped.")
    def report(self,stage,done,total=None):
        if stage not in STAGES:raise ValueError(f"Unknown export stage {stage!r}.")
        if callable(self.progress):self.progress(stage,int(done),None if total is None else int(total))
    def target_entity(self,profile_id,target_id):return _models.target_entity(profile_id,target_id,self.pseudonym_key)
    def selected(self,source_key):
        if not _registry.is_readable(source_key,self.include_review):return False
        entry=_registry.decision(source_key)
        return source_key in self.source_keys or entry.key in self.source_keys or bool(entry.parent and entry.parent in self.source_keys)
@dataclasses.dataclass(frozen=True)
class ProcessResult:
    record:object
    decision:str=ACCEPT
    reasons:tuple=()
    def __post_init__(self):
        if self.decision not in DECISIONS:raise ValueError(f"Unknown processor decision {self.decision!r}.")
        for reason in self.reasons:
            if not re.match(REASON_CODE_PATTERN,str(reason)):raise ValueError("Reasons are short codes, never captured values.")
@dataclasses.dataclass(frozen=True)
class SanitizedText:
    text:str
    removed:tuple=()
@dataclasses.dataclass
class OutputRow:
    profile_id:str
    path:str
    file_format:str
    payload:object
    record_ids:tuple=()
    group_key:str=""
    split:str=None
    token_estimate:int=None
    def resolved_path(self):
        if _layout.SPLIT_PLACEHOLDER not in self.path:return self.path
        if self.split not in _layout.SPLITS:raise ValueError("This row needs a split before it can be written.")
        return self.path.replace(_layout.SPLIT_PLACEHOLDER,self.split)
@dataclasses.dataclass(frozen=True)
class Issue:
    code:str
    severity:str
    message:str
    record_ids:tuple=()
    path:str=""
    def __post_init__(self):
        if self.severity not in ISSUE_SEVERITIES:raise ValueError(f"Unknown issue severity {self.severity!r}.")
        if not re.match(REASON_CODE_PATTERN,self.code):raise ValueError("Issue codes are short snake case codes.")
@dataclasses.dataclass(frozen=True)
class FileEntry:
    path:str
    file_format:str
    sha256:str
    size_bytes:int
    rows:int
    profile_id:str=""
class SourceAdapter:
    source_keys=()
    record_types=()
    def concrete_keys(self,context):return tuple(key for key in self.source_keys if "*" not in key)
    def check_access(self,context):
        for key in self.concrete_keys(context):_registry.require_readable(key,context.include_review)
    def project(self,source_key,row):return _registry.project(source_key,row)
    def pseudonym_inputs(self,source_key,row):return _registry.pseudonym_inputs(source_key,row)
    def row_allowed(self,source_key,row):return _registry.row_allowed(source_key,row)
    def count_records(self,context):return None
    def iter_records(self,context):raise NotImplementedError
class Processor:
    name=""
    def process(self,record,context):raise NotImplementedError
class Sanitizer(Processor):
    def sanitize_text(self,text,context):raise NotImplementedError
class ApprovalStore:
    def status(self,dataset_key,record_id,source_hash):raise NotImplementedError
    def decide(self,dataset_key,record_id,source_hash,content_hash,decision):raise NotImplementedError
    def approve_source(self,dataset_key,source_key,records):raise NotImplementedError
    def forget(self,dataset_key):raise NotImplementedError
class Converter:
    profile_id=""
    def profile(self):return _profiles.get(self.profile_id)
    def accepts(self,record):return record.review_status==_models.REVIEW_APPROVED and record.record_type in self.profile().record_types
    def convert(self,record,context):raise NotImplementedError
    def finish(self,context):return ()
class QualityCheck:
    name=""
    def check(self,rows,context):raise NotImplementedError
class Splitter:
    def assign(self,rows,context):raise NotImplementedError
class Writer:
    file_format=""
    def open(self,staging_root,relative_path):raise NotImplementedError
    def write(self,handle,payload):raise NotImplementedError
    def close(self,handle):raise NotImplementedError
class PackageWriter:
    def begin(self,context):raise NotImplementedError
    def write_rows(self,rows,context):raise NotImplementedError
    def finalize(self,manifest,context):raise NotImplementedError
    def abort(self):raise NotImplementedError
class Drafter:
    def draft(self,records,context):raise NotImplementedError
def processor_classes():return tuple((name,_profiles.load_component(path)) for name,path in PROCESSORS)
def writer_class(file_format):
    if file_format not in WRITERS:raise ValueError(f"Unknown dataset file format {file_format!r}.")
    return _profiles.load_component(WRITERS[file_format])
def adapter_class(source_key):return _profiles.load_component(_registry.decision(source_key).adapter)
