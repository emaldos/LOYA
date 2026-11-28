import os,sys
if __name__=="__main__":sys.path[:]=[entry for entry in sys.path if entry and os.path.abspath(entry)!=os.path.dirname(os.path.abspath(__file__))]
import argparse,hashlib,json,re,stat,unicodedata,zipfile
DATASET_FORMAT="loya-ai-dataset"
DATASET_FORMAT_VERSION=1
DATASET_VERSION_PATTERN=r"^\d+\.\d+\.\d+$"
README_FILE="README.md"
MANIFEST_FILE="manifest.json"
CHECKSUMS_FILE="checksums.sha256"
SCHEMAS_DIR="schemas"
METADATA_DIR="metadata"
EVALUATION_DIR="evaluation"
VALIDATION_DIR="validation"
UTILITIES_DIR="utilities"
PACKAGE_FOLDERS=("schemas","metadata","knowledge","tools","vulnerabilities","methodology","evidence","reporting","training","evaluation","validation","utilities")
ROOT_FILES=(README_FILE,MANIFEST_FILE,CHECKSUMS_FILE)
NON_DATA_FOLDERS=(SCHEMAS_DIR,METADATA_DIR,VALIDATION_DIR,UTILITIES_DIR)
RECORD_SCHEMA_PATH=SCHEMAS_DIR+"/record.schema.json"
FILE_EXTENSIONS={"jsonl":".jsonl","json":".json","md":".md","txt":".txt","yaml":".yaml","parquet":".parquet"}
SPLITS=("train","validation","test")
TRAINING_SPLITS=("train","validation")
EVALUATION_SPLIT="evaluation"
TOKEN_ESTIMATE_LABEL="estimated"
PACKAGE_ZIP_EXTENSION=".zip"
PACKAGE_ENCRYPTED_EXTENSION=".loyaai"
COUNT_KEYS=("source","approved","exported","skipped","quarantined","duplicate")
MANIFEST_FIELDS=("format","format_version","dataset_name","dataset_version","base_version","created_at","app_version","profiles","sources","counts","splits","split_seed","files","token_estimates","schema_versions","licenses","encrypted","deletions")
REQUIRED_MANIFEST_FIELDS=("format","format_version","dataset_name","dataset_version","created_at","profiles","files")
SAFE_SEGMENT_PATTERN=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"
COMPLETE_PROFILE="complete"
PROFILE_FOLDERS={"rag":"knowledge","sft":"training/sft","cpt":"training/cpt","dpo":"training/dpo","tool":"tools","evidence":"evidence","methodology":"methodology","vulnerability":"vulnerabilities","reporting":"reporting","evaluation":"evaluation","complete":""}
PROFILE_IDS=tuple(PROFILE_FOLDERS)
RECORD_SCHEMA_VERSION="1.0"
RECORD_TYPES=("note","note_revision","note_template","command","command_revision","quick_space_item","finding","finding_template","report","report_section","report_template","report_revision","evidence","evidence_asset","attachment_derivative","cve","attack_technique","target_element","target_observation","chain","ai_chat","generated_example")
RECORD_REQUIRED_FIELDS=("schema_version","id","record_type","title","content","content_format","source","review_status","content_hash")
RECORD_MARKER_FIELDS=("schema_version","record_type","review_status")
HASH_FIELDS=("record_type","entity_id","title","content","content_format","category_path","tags","platform","technology","references","relationships","observations","interpretation","severity","confidence","assessment","scores","attributes")
UNORDERED_HASH_FIELDS=("references","relationships")
RECORD_ID_PATTERN=r"^[a-z_]+:[0-9a-f]{24}$"
TIMESTAMP_PATTERN=r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d{1,9})?)?(Z|[+-]\d{2}:\d{2})?)?$"
SCHEMA_KEYWORDS=("$schema","$id","$defs","$ref","title","description","type","enum","const","required","properties","additionalProperties","items","minItems","maxItems","uniqueItems","minLength","maxLength","pattern","minimum","maximum","anyOf")
SFT_ROLES=("system","user","assistant","tool")
DPO_FIELDS=("prompt","chosen","rejected")
RECORD_ID_FIELDS=("id","record_id","record_ids","source_record_ids")
DATA_EXTENSIONS=(".jsonl",".json",".parquet",".txt")
TEXT_EXTENSIONS=(".md",".txt",".yaml",".yml")
PARQUET_MAGIC=b"PAR1"
EXIT_OK=0
EXIT_ERROR=1
EXIT_USAGE=2
EXIT_UNREADABLE=3
EXIT_UNSAFE_PATH=4
EXIT_MANIFEST=5
EXIT_INTEGRITY=6
EXIT_CONTENT=7
EXIT_SPLIT_LEAK=8
EXIT_MISSING_DEPENDENCY=9
EXIT_OUTPUT=10
CATEGORY_EXIT_CODES={"unreadable":EXIT_UNREADABLE,"unsafe_path":EXIT_UNSAFE_PATH,"manifest":EXIT_MANIFEST,"integrity":EXIT_INTEGRITY,"content":EXIT_CONTENT,"split":EXIT_SPLIT_LEAK}
CHECKSUM_LINE=re.compile(r"^([0-9a-fA-F]{64}) [ *](.+)$")
SPLIT_FILE_PATTERN=re.compile(r"^(train|validation|test)(?:[._-][^/]*)?$")
HASH_CHUNK_BYTES=1048576
MEMBER_READ_MAX_BYTES=64*1024*1024
LINE_MAX_BYTES=16*1024*1024
ZIP_RATIO_MAX=200
ZIP_RATIO_MIN_BYTES=1048576
MAX_ROW_MESSAGES=5
DEFAULT_MAX_ISSUES=50
UNSAFE_REASONS={"link":"Links are not allowed in a dataset package.","encrypted":"Password protected ZIP entries are not allowed.","duplicate":"The ZIP holds this name more than once.","special":"Only regular files are allowed in a dataset package.","ratio":"This ZIP entry unpacks to far more than its stored size (a possible zip bomb)."}
LINE_MESSAGES={"not_utf8":"This line is not UTF-8 text.","bad_json":"This line is not valid JSON.","not_an_object":"Each JSONL line must be a JSON object.","line_too_long":"This line is longer than 16 MB."}
EXIT_CODE_HELP="""exit codes:
  0   the package is valid (warnings may still be printed)
  2   wrong command line
  3   the package cannot be read (missing, not a folder or ZIP, encrypted, damaged)
  4   an unsafe path (absolute, .., drive letter, backslash, link, outside the package layout)
  5   manifest.json is missing or malformed
  6   integrity: checksum mismatch, missing file, or a file not in checksums.sha256
  7   content: a line is not valid JSON or a row breaks the record or profile schema
  8   split leak: one record id in two splits, or evaluation records in training
When several problems are found the lowest code wins. Nothing in the dataset is ever executed."""
class PackageError(Exception):
    def __init__(self,message,exit_code=EXIT_UNREADABLE):
        super().__init__(message)
        self.exit_code=exit_code
def is_junction(path):return bool(getattr(os.path,"isjunction",lambda candidate:False)(path))
def safe_text(value,limit=80):
    text="".join(character if character.isprintable() else "?" for character in str(value))
    return text if len(text)<=limit else text[:limit]+"..."
def is_integer(value):return isinstance(value,int) and not isinstance(value,bool)
def is_safe_relative_path(path):
    text=str(path or "")
    if not text or text.startswith("/") or "\\" in text or ":" in text:return False
    parts=text.split("/")
    if not all(re.match(SAFE_SEGMENT_PATTERN,part) and part not in (".","..") for part in parts):return False
    return (len(parts)==1 and parts[0] in ROOT_FILES) or parts[0] in PACKAGE_FOLDERS
class Package:
    def __init__(self,path):
        self.source=str(path)
        self.path=os.path.abspath(self.source)
        self.archive=None
        self.entries={}
        self.problems=[]
        self.prefix=""
        if not os.path.exists(self.path):raise PackageError("Nothing found at "+self.source+".")
        if self.path.lower().endswith(PACKAGE_ENCRYPTED_EXTENSION):raise PackageError("This is an encrypted LOYA package. Decrypt it in LOYA first, then check the readable copy.")
        if os.path.isdir(self.path):self.kind="folder";self._scan_folder()
        elif zipfile.is_zipfile(self.path):self.kind="zip";self._scan_zip()
        else:raise PackageError("A dataset is a folder or a ZIP file written by LOYA.")
        self._strip_wrapper()
    def _relative(self,full):return os.path.relpath(full,self.path).replace(os.sep,"/")
    def _scan_folder(self):
        for current,folders,files in os.walk(self.path,followlinks=False):
            for folder in list(folders):
                full=os.path.join(current,folder)
                if os.path.islink(full) or is_junction(full):self.problems.append((self._relative(full),"link"));folders.remove(folder)
            for name in files:
                full=os.path.join(current,name)
                relative=self._relative(full)
                if os.path.islink(full):self.problems.append((relative,"link"));continue
                if not stat.S_ISREG(os.lstat(full).st_mode):self.problems.append((relative,"special"));continue
                self.entries[relative]=full
    def _scan_zip(self):
        try:self.archive=zipfile.ZipFile(self.path)
        except (zipfile.BadZipFile,OSError,ValueError) as error:raise PackageError("The ZIP file cannot be opened: "+safe_text(error,200)+".")
        for info in self.archive.infolist():
            name=info.filename
            if info.is_dir():continue
            if stat.S_ISLNK(info.external_attr>>16):self.problems.append((name,"link"));continue
            if info.flag_bits&1:self.problems.append((name,"encrypted"));continue
            if name in self.entries:self.problems.append((name,"duplicate"));continue
            if info.file_size>ZIP_RATIO_MIN_BYTES and info.file_size>ZIP_RATIO_MAX*max(info.compress_size,1):self.problems.append((name,"ratio"));continue
            self.entries[name]=info
    def _strip_wrapper(self):
        names=list(self.entries)
        if MANIFEST_FILE in self.entries or not names or any("/" not in name for name in names):return
        tops={name.split("/",1)[0] for name in names}
        if len(tops)!=1:return
        prefix=tops.pop()+"/"
        if prefix+MANIFEST_FILE not in self.entries:return
        self.prefix=prefix
        self.entries={name[len(prefix):]:value for name,value in self.entries.items()}
        self.problems=[(name[len(prefix):] if name.startswith(prefix) else name,reason) for name,reason in self.problems]
    def names(self):return sorted(self.entries)
    def open(self,name):
        entry=self.entries[name]
        return self.archive.open(entry) if self.archive else open(entry,"rb")
    def size(self,name):
        entry=self.entries[name]
        return entry.file_size if self.archive else os.path.getsize(entry)
    def read_bytes(self,name):
        with self.open(name) as handle:data=handle.read(MEMBER_READ_MAX_BYTES+1)
        if len(data)>MEMBER_READ_MAX_BYTES:raise ValueError("This file is larger than 64 MB.")
        return data
    def sha256(self,name):
        digest=hashlib.sha256()
        with self.open(name) as handle:
            for block in iter(lambda:handle.read(HASH_CHUNK_BYTES),b""):digest.update(block)
        return digest.hexdigest()
    def iter_lines(self,name):
        with self.open(name) as handle:yield from bounded_lines(handle)
    def close(self):
        if self.archive is not None:self.archive.close();self.archive=None
    def __enter__(self):return self
    def __exit__(self,*exception):self.close()
def bounded_lines(handle):
    number=0
    while True:
        raw=handle.readline(LINE_MAX_BYTES+1)
        if not raw:return
        number+=1
        if len(raw)<=LINE_MAX_BYTES or raw.endswith(b"\n"):
            yield number,raw
            continue
        while raw and not raw.endswith(b"\n"):raw=handle.readline(HASH_CHUNK_BYTES)
        yield number,None
def reject_constant(name):raise ValueError("NaN and Infinity are not JSON")
def parse_json(text):return json.loads(text,parse_constant=reject_constant)
def load_json_member(package,name):return parse_json(package.read_bytes(name).decode("utf-8"))
def parse_jsonl_lines(numbered_lines):
    for number,raw in numbered_lines:
        if raw is None:yield number,None,"line_too_long";continue
        try:text=raw.decode("utf-8").rstrip("\r\n")
        except UnicodeDecodeError:yield number,None,"not_utf8";continue
        if not text.strip():yield number,None,"blank_line";continue
        try:value=parse_json(text)
        except (ValueError,RecursionError):yield number,None,"bad_json";continue
        yield number,value,None if isinstance(value,dict) else "not_an_object"
def iter_jsonl(package,name):return parse_jsonl_lines(package.iter_lines(name))
def load_manifest(package):
    if MANIFEST_FILE not in package.entries:return None,"manifest_missing"
    try:return load_json_member(package,MANIFEST_FILE),None
    except (ValueError,UnicodeDecodeError,RecursionError):return None,"manifest_malformed"
def manifest_file_entries(manifest):
    files=manifest.get("files") if isinstance(manifest,dict) else None
    if isinstance(files,dict):items=[dict(value,path=key) if isinstance(value,dict) else {"path":key} for key,value in files.items()]
    elif isinstance(files,list):items=[item for item in files if isinstance(item,dict)]
    else:items=[]
    entries={}
    for item in items:
        if isinstance(item.get("path"),str) and item["path"] not in entries:entries[item["path"]]=item
    return entries
def row_field(row,name):
    if not isinstance(row,dict):return None
    if name in row:return row[name]
    metadata=row.get("metadata")
    return metadata.get(name) if isinstance(metadata,dict) else None
def row_record_ids(row):
    found=[]
    holders=[row]+([row["metadata"]] if isinstance(row.get("metadata"),dict) else [])
    for holder in holders:
        for field in RECORD_ID_FIELDS:
            value=holder.get(field)
            for item in (value if isinstance(value,list) else [value]):
                if isinstance(item,str) and item and item not in found:found.append(item)
    return found
def profile_for_path(name,entry=None):
    declared=(entry or {}).get("profile_id") or (entry or {}).get("profile")
    if declared in PROFILE_FOLDERS and declared!=COMPLETE_PROFILE:return declared
    best=None
    for profile_id,folder in PROFILE_FOLDERS.items():
        if folder and name.startswith(folder+"/") and (best is None or len(folder)>len(PROFILE_FOLDERS[best])):best=profile_id
    return best
def split_for_path(name):
    parts=name.split("/")
    if len(parts)<2 or parts[0] in NON_DATA_FOLDERS:return None
    if os.path.splitext(parts[-1])[1].lower() in DATA_EXTENSIONS:
        match=SPLIT_FILE_PATTERN.match(parts[-1])
        if match:return match.group(1)
    for part in parts[1:-1]:
        if part in SPLITS:return part
    return EVALUATION_SPLIT if parts[0]==EVALUATION_DIR else None
def normalize_text(value):
    text=unicodedata.normalize("NFC",str(value))
    return text.replace("\r\n","\n").replace("\r","\n")
def canonical(value):
    if isinstance(value,dict):return {str(key):canonical(item) for key,item in value.items()}
    if isinstance(value,(list,tuple)):return [canonical(item) for item in value]
    if isinstance(value,str):return normalize_text(value)
    if isinstance(value,bool) or value is None or isinstance(value,int):return value
    if isinstance(value,float):
        if value!=value or value in (float("inf"),float("-inf")):raise ValueError("Records cannot hold NaN or infinite numbers.")
        return value
    raise ValueError("Records hold only JSON values.")
def canonical_json(value):return json.dumps(canonical(value),sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
def content_hash(record):
    data={name:value for name,value in record.items() if not (name not in RECORD_REQUIRED_FIELDS and value in (None,[],{},""))}
    view={}
    for name in HASH_FIELDS:
        if name not in data:continue
        value=canonical(data[name])
        if name in UNORDERED_HASH_FIELDS:value=sorted(value,key=canonical_json)
        view[name]=value
    return "sha256:"+hashlib.sha256(canonical_json(view).encode("utf-8")).hexdigest()
def looks_like_record(row):return isinstance(row,dict) and all(name in row for name in RECORD_MARKER_FIELDS)
def schema_type_matches(value,expected):
    if expected=="null":return value is None
    if expected=="boolean":return isinstance(value,bool)
    if expected=="integer":return is_integer(value)
    if expected=="number":return isinstance(value,(int,float)) and not isinstance(value,bool) and value==value and value not in (float("inf"),float("-inf"))
    if expected=="string":return isinstance(value,str)
    if expected=="array":return isinstance(value,list)
    if expected=="object":return isinstance(value,dict)
    return False
def resolve_reference(reference,root):
    if not str(reference).startswith("#/"):raise ValueError("Only local schema references are supported.")
    node=root
    for part in reference[2:].split("/"):node=node[part]
    return node
def schema_errors(instance,schema,root=None,path="$"):
    root=schema if root is None else root
    errors=[]
    if "$ref" in schema:return schema_errors(instance,resolve_reference(schema["$ref"],root),root,path)
    expected=schema.get("type")
    if expected is not None:
        options=expected if isinstance(expected,list) else [expected]
        if not any(schema_type_matches(instance,option) for option in options):return [f"{path}: expected {' or '.join(str(option) for option in options)}"]
    if "const" in schema and instance!=schema["const"]:errors.append(f"{path}: not the required constant value")
    if "enum" in schema and instance not in schema["enum"]:errors.append(f"{path}: not one of the allowed values")
    if "anyOf" in schema and not any(not schema_errors(instance,option,root,path) for option in schema["anyOf"]):errors.append(f"{path}: matches none of the allowed shapes")
    if isinstance(instance,str):
        if "minLength" in schema and len(instance)<schema["minLength"]:errors.append(f"{path}: shorter than {schema['minLength']}")
        if "maxLength" in schema and len(instance)>schema["maxLength"]:errors.append(f"{path}: longer than {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"],instance):errors.append(f"{path}: does not match the required pattern")
    if isinstance(instance,(int,float)) and not isinstance(instance,bool):
        if "minimum" in schema and instance<schema["minimum"]:errors.append(f"{path}: below {schema['minimum']}")
        if "maximum" in schema and instance>schema["maximum"]:errors.append(f"{path}: above {schema['maximum']}")
    if isinstance(instance,list):
        if "minItems" in schema and len(instance)<schema["minItems"]:errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance)>schema["maxItems"]:errors.append(f"{path}: more than {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            seen=[json.dumps(item,sort_keys=True) for item in instance]
            if len(set(seen))!=len(seen):errors.append(f"{path}: items are not unique")
        if isinstance(schema.get("items"),dict):
            for position,item in enumerate(instance):errors.extend(schema_errors(item,schema["items"],root,f"{path}[{position}]"))
    if isinstance(instance,dict):
        for name in schema.get("required",()):
            if name not in instance:errors.append(f"{path}: missing {name}")
        properties=schema.get("properties",{})
        extra=schema.get("additionalProperties",True)
        for name,value in instance.items():
            label=f"{path}.{safe_text(name,40)}"
            if name in properties:errors.extend(schema_errors(value,properties[name],root,label))
            elif extra is False:errors.append(f"{path}: unexpected field {safe_text(name,40)}")
            elif isinstance(extra,dict):errors.extend(schema_errors(value,extra,root,label))
    return errors
def unsupported_keywords(schema):
    found=set()
    def walk(node):
        if isinstance(node,dict):
            for name,value in node.items():
                if name not in SCHEMA_KEYWORDS:found.add(name)
                if name in ("properties","$defs") and isinstance(value,dict):
                    for child in value.values():walk(child)
                elif name in ("items","additionalProperties") and isinstance(value,dict):walk(value)
                elif name=="anyOf" and isinstance(value,list):
                    for child in value:walk(child)
    walk(schema)
    return sorted(str(name) for name in found)
def record_problems(row,schema):
    errors=[f"$: missing {name}" for name in RECORD_REQUIRED_FIELDS if name not in row] if schema is None else safe_schema_errors(row,schema)
    warnings=[]
    if errors:return errors,warnings
    if not str(row["id"]).startswith(str(row["record_type"])+":"):errors.append("$.id: the id prefix must be the record type")
    try:
        if row["content_hash"]!=content_hash(row):warnings.append("$.content_hash: does not match the record content")
    except ValueError:errors.append("$: holds values that are not plain JSON")
    return errors,warnings
def safe_schema_errors(instance,schema):
    try:return schema_errors(instance,schema)
    except (ValueError,KeyError,TypeError,IndexError,RecursionError,re.error):return ["$: the schema cannot be applied"]
def profile_shape_errors(profile_id,row,name,split):
    if split not in SPLITS or not name.endswith(".jsonl") or name.count("/")!=PROFILE_FOLDERS.get(profile_id,"").count("/")+1:return []
    if profile_id=="sft":
        messages=row.get("messages")
        if not isinstance(messages,list) or not messages:return ["$.messages: a conversation needs a list of messages"]
        return [f"$.messages[{position}]: needs a known role and a content" for position,message in enumerate(messages) if not isinstance(message,dict) or message.get("role") not in SFT_ROLES or not isinstance(message.get("content"),(str,list))]
    if profile_id=="dpo":return [f"$: missing {field}" for field in DPO_FIELDS if field not in row]
    if profile_id=="cpt":return [] if isinstance(row.get("text"),str) else ["$.text: a pretraining row needs a text field"]
    return []
class Report:
    def __init__(self,source):
        self.source=str(source)
        self.issues=[]
        self.warnings=[]
        self.checked_files=0
        self.checked_rows=0
    def add(self,category,code,message,path="",line=None):self.issues.append({"category":category,"code":code,"path":safe_text(path,300),"line":line,"message":message})
    def warn(self,code,message,path="",line=None):self.warnings.append({"category":"warning","code":code,"path":safe_text(path,300),"line":line,"message":message})
    @property
    def exit_code(self):return min((CATEGORY_EXIT_CODES[issue["category"]] for issue in self.issues),default=EXIT_OK)
    def codes(self):return sorted({issue["code"] for issue in self.issues})
    def as_dict(self):return {"source":self.source,"valid":not self.issues,"exit_code":self.exit_code,"checked_files":self.checked_files,"checked_rows":self.checked_rows,"issues":self.issues,"warnings":self.warnings}
class SchemaStore:
    def __init__(self,package,report):
        self.package=package
        self.report=report
        self.cache={}
        self.record_warned=False
    def load(self,name):
        if name in self.cache:return self.cache[name]
        schema=None
        if is_safe_relative_path(name) and name in self.package.entries:
            try:
                schema=load_json_member(self.package,name)
                if not isinstance(schema,dict):raise ValueError("not an object")
                unsupported=unsupported_keywords(schema)
                if unsupported:self.report.warn("schema_keywords_ignored","This schema uses keywords the checker ignores: "+", ".join(safe_text(item,40) for item in unsupported)+".",name)
            except (ValueError,UnicodeDecodeError,RecursionError):self.report.add("content","schema_unusable","This schema is not a JSON object.",name);schema=None
        self.cache[name]=schema
        return schema
    def record_schema(self):
        if RECORD_SCHEMA_PATH not in self.package.entries and not self.record_warned:
            self.record_warned=True
            self.report.warn("record_schema_missing","The package has no "+RECORD_SCHEMA_PATH+", so records were checked for their required fields only.",RECORD_SCHEMA_PATH)
        return self.load(RECORD_SCHEMA_PATH)
    def profile_schema(self,profile_id,entry,name):
        declared=entry.get("schema")
        if isinstance(declared,str):
            if declared not in self.package.entries or not is_safe_relative_path(declared):
                if declared not in self.cache:self.report.add("content","schema_missing","The manifest names a schema that is not in the package.",name)
                self.cache[declared]=None
                return None
            return self.load(declared)
        return self.load(SCHEMAS_DIR+"/"+profile_id+".schema.json")
def check_manifest(report,manifest,error):
    if error=="manifest_missing":report.add("manifest",error,"The package has no manifest.json.",MANIFEST_FILE);return
    if error:report.add("manifest",error,"manifest.json is not valid JSON.",MANIFEST_FILE);return
    if not isinstance(manifest,dict):report.add("manifest","manifest_not_object","manifest.json is not a JSON object.",MANIFEST_FILE);return
    def fail(code,message):report.add("manifest",code,message,MANIFEST_FILE)
    for field in REQUIRED_MANIFEST_FIELDS:
        if field not in manifest:fail("manifest_field_missing","manifest.json has no "+field+" field.")
    for field in MANIFEST_FIELDS:
        if field not in manifest and field not in REQUIRED_MANIFEST_FIELDS:report.warn("manifest_field_missing","manifest.json has no "+field+" field.",MANIFEST_FILE)
    for field in sorted(str(name) for name in set(manifest)-set(MANIFEST_FIELDS)):report.warn("manifest_field_unknown","manifest.json has an unknown field "+safe_text(field,40)+".",MANIFEST_FILE)
    if "format" in manifest and manifest["format"]!=DATASET_FORMAT:fail("manifest_format","This is not a "+DATASET_FORMAT+" manifest.")
    version=manifest.get("format_version")
    if "format_version" in manifest and (not is_integer(version) or version<1):fail("manifest_format_version","format_version must be a whole number.")
    elif is_integer(version) and version>DATASET_FORMAT_VERSION:fail("manifest_format_newer",f"This package uses format version {version}; these utilities read version {DATASET_FORMAT_VERSION}.")
    if "dataset_name" in manifest and not (isinstance(manifest["dataset_name"],str) and manifest["dataset_name"].strip()):fail("manifest_dataset_name","dataset_name must be a non empty text.")
    for field in ("dataset_version","base_version"):
        value=manifest.get(field)
        if field in manifest and not (value is None and field=="base_version") and not (isinstance(value,str) and re.match(DATASET_VERSION_PATTERN,value)):fail("manifest_"+field,field+" must look like 1.0.0.")
    if "created_at" in manifest and not (isinstance(manifest["created_at"],str) and re.match(TIMESTAMP_PATTERN,manifest["created_at"])):fail("manifest_created_at","created_at must be an ISO 8601 time.")
    profiles=manifest.get("profiles")
    if "profiles" in manifest:
        if not isinstance(profiles,list):fail("manifest_profiles","profiles must be a list.")
        else:
            for item in profiles:
                profile_id=item.get("id") if isinstance(item,dict) else item
                if profile_id not in PROFILE_IDS:fail("manifest_profile_unknown","profiles holds an unknown profile "+safe_text(profile_id,40)+".")
    if "counts" in manifest and not isinstance(manifest["counts"],dict):fail("manifest_counts","counts must be an object.")
    if "encrypted" in manifest and not isinstance(manifest["encrypted"],bool):report.warn("manifest_encrypted","encrypted should be true or false.",MANIFEST_FILE)
    files=manifest.get("files")
    if "files" in manifest:
        if not isinstance(files,(list,dict)):fail("manifest_files","files must be a list of file entries.");return
        if isinstance(files,list):
            seen=set()
            for position,item in enumerate(files):
                path=item.get("path") if isinstance(item,dict) else None
                if not isinstance(path,str):fail("manifest_file_entry",f"files[{position}] has no path.");continue
                if path in seen:fail("manifest_file_duplicate","files lists "+safe_text(path)+" twice.")
                seen.add(path)
def file_hashes(package,report,names):
    hashes={}
    for name in names:
        try:hashes[name]=package.sha256(name)
        except (zipfile.BadZipFile,OSError,EOFError,ValueError):report.add("integrity","corrupt_entry","This file cannot be read.",name)
    return hashes
def check_checksums(package,report,safe,hashes):
    if CHECKSUMS_FILE not in package.entries:report.add("integrity","checksums_missing","The package has no checksums.sha256.",CHECKSUMS_FILE);return
    listed={}
    for number,raw in package.iter_lines(CHECKSUMS_FILE):
        if raw is None:report.add("integrity","checksums_malformed",LINE_MESSAGES["line_too_long"],CHECKSUMS_FILE,number);continue
        try:text=raw.decode("utf-8").rstrip("\r\n")
        except UnicodeDecodeError:report.add("integrity","checksums_malformed","This line is not UTF-8 text.",CHECKSUMS_FILE,number);continue
        if not text.strip():continue
        match=CHECKSUM_LINE.match(text)
        if not match:report.add("integrity","checksums_malformed","This line is not <sha256> followed by two spaces and a path.",CHECKSUMS_FILE,number);continue
        digest,name=match.group(1).lower(),match.group(2)
        if not is_safe_relative_path(name):report.add("unsafe_path","unsafe_checksum_path","checksums.sha256 names an unsafe path.",name,number);continue
        if name in listed:report.add("integrity","checksums_duplicate","checksums.sha256 lists this file twice.",name,number);continue
        listed[name]=digest
        if name==CHECKSUMS_FILE:report.warn("checksums_lists_itself","checksums.sha256 cannot hold its own checksum.",name,number);continue
        if name not in package.entries:report.add("integrity","missing_file","Listed in checksums.sha256 but missing from the package.",name)
        elif name in hashes and hashes[name]!=digest:report.add("integrity","checksum_mismatch","The SHA-256 of this file does not match checksums.sha256.",name)
    for name in safe:
        if name!=CHECKSUMS_FILE and name not in listed:report.add("integrity","extra_file","This file is not listed in checksums.sha256.",name)
def check_manifest_files(package,report,entries,safe,hashes):
    present=set(safe)
    for name,entry in entries.items():
        if not is_safe_relative_path(name):report.add("unsafe_path","unsafe_manifest_path","manifest.json names an unsafe path.",name);continue
        if name in (MANIFEST_FILE,CHECKSUMS_FILE):continue
        if name not in present:report.add("integrity","missing_file","Listed in manifest.json but missing from the package.",name);continue
        expected=entry.get("sha256")
        if isinstance(expected,str) and name in hashes:
            digest=expected.lower()[7:] if expected.lower().startswith("sha256:") else expected.lower()
            if digest!=hashes[name]:report.add("integrity","checksum_mismatch","The SHA-256 of this file does not match manifest.json.",name)
        size=entry.get("size_bytes")
        if is_integer(size) and size!=package.size(name):report.add("integrity","size_mismatch","The size of this file does not match manifest.json.",name)
    for name in safe:
        if name not in ROOT_FILES and name not in entries:report.warn("not_in_manifest","This file is not listed in manifest.json.",name)
def check_jsonl(package,report,name,entry,profile_id,split,schemas,splits):
    profile_schema=schemas.profile_schema(profile_id,entry,name) if profile_id else None
    rows=0
    for number,row,error in iter_jsonl(package,name):
        if error=="blank_line":report.warn("blank_line","Blank line in a JSONL file.",name,number);continue
        rows+=1
        if error:report.add("content",error,LINE_MESSAGES[error],name,number);continue
        if profile_id:check_row(report,name,number,row,profile_id,split,profile_schema,schemas,splits)
    report.checked_rows+=rows
    expected=entry.get("rows")
    if is_integer(expected) and expected!=rows:report.add("content","row_count_mismatch",f"manifest.json says {expected} rows, the file has {rows}.",name)
def check_row(report,name,number,row,profile_id,split,profile_schema,schemas,splits):
    if looks_like_record(row):
        errors,warnings=record_problems(row,schemas.record_schema())
        for message in errors[:MAX_ROW_MESSAGES]:report.add("content","record_schema",message,name,number)
        for message in warnings:report.warn("content_hash_mismatch",message,name,number)
    for message in profile_shape_errors(profile_id,row,name,split)[:MAX_ROW_MESSAGES]:report.add("content","profile_shape",message,name,number)
    if profile_schema is not None:
        for message in safe_schema_errors(row,profile_schema)[:MAX_ROW_MESSAGES]:report.add("content","profile_schema",message,name,number)
    if split is None:return
    declared=row.get("split")
    if declared is not None and declared!=split and split!=EVALUATION_SPLIT:report.add("split","split_field_mismatch","The split field of this row disagrees with its file.",name,number)
    for record_id in row_record_ids(row):splits.setdefault(record_id,{}).setdefault(split,(name,number))
def check_json(package,report,name):
    try:value=load_json_member(package,name)
    except UnicodeDecodeError:report.add("content","not_utf8","This file is not UTF-8 text.",name);return
    except (ValueError,RecursionError):report.add("content","bad_json","This file is not valid JSON.",name);return
    if name.startswith(SCHEMAS_DIR+"/") and not isinstance(value,dict):report.add("content","schema_unusable","This schema is not a JSON object.",name)
def check_text(package,report,name):
    for number,raw in package.iter_lines(name):
        if raw is None:report.add("content","line_too_long",LINE_MESSAGES["line_too_long"],name,number);return
        try:raw.decode("utf-8")
        except UnicodeDecodeError:report.add("content","not_utf8","This line is not UTF-8 text.",name,number);return
def check_parquet(package,report,name):
    size=package.size(name)
    with package.open(name) as handle:
        head=handle.read(4)
        if size>=12:handle.seek(size-4);tail=handle.read(4)
        else:tail=b""
    if head!=PARQUET_MAGIC or tail!=PARQUET_MAGIC:report.add("content","bad_parquet","This file is not a Parquet file.",name)
def check_contents(package,report,safe,entries):
    schemas=SchemaStore(package,report)
    splits={}
    for name in safe:
        if name in (MANIFEST_FILE,CHECKSUMS_FILE):continue
        extension=os.path.splitext(name)[1].lower()
        entry=entries.get(name) or {}
        profile_id=profile_for_path(name,entry)
        report.checked_files+=1
        try:
            if extension==".jsonl":check_jsonl(package,report,name,entry,profile_id,split_for_path(name),schemas,splits)
            elif extension==".json":check_json(package,report,name)
            elif extension in TEXT_EXTENSIONS:check_text(package,report,name)
            elif extension==".parquet":check_parquet(package,report,name)
            elif name.split("/",1)[0]!=UTILITIES_DIR:report.warn("unknown_format","The utilities do not know this file format.",name)
        except (zipfile.BadZipFile,OSError,EOFError):report.add("integrity","corrupt_entry","This file cannot be read.",name)
    check_split_leaks(report,splits)
def check_split_leaks(report,splits):
    for record_id,found in splits.items():
        names=set(found)
        if len(names&set(SPLITS))<2 and not (EVALUATION_SPLIT in names and names&set(TRAINING_SPLITS)):continue
        path,line=sorted(found.values())[0]
        report.add("split","split_leak","Record "+safe_text(record_id)+" is in more than one split: "+", ".join(sorted(names))+".",path,line)
def check_package(package,report):
    for name,reason in package.problems:report.add("unsafe_path","unsafe_entry",UNSAFE_REASONS[reason],name)
    names=package.names()
    for name in names:
        if not is_safe_relative_path(name):report.add("unsafe_path","unsafe_path","This path is not a safe dataset package path.",name)
    safe=[name for name in names if is_safe_relative_path(name)]
    if README_FILE not in package.entries:report.warn("readme_missing","The package has no README.md.",README_FILE)
    manifest,error=load_manifest(package)
    check_manifest(report,manifest,error)
    entries=manifest_file_entries(manifest)
    hashes=file_hashes(package,report,safe)
    check_checksums(package,report,safe,hashes)
    check_manifest_files(package,report,entries,safe,hashes)
    check_contents(package,report,safe,entries)
def validate_package(path):
    report=Report(path)
    try:package=Package(path)
    except PackageError as error:report.add("unreadable","package_unreadable",str(error));return report
    with package:
        try:check_package(package,report)
        except (zipfile.BadZipFile,OSError,EOFError):report.add("unreadable","read_failed","The package could not be read to the end.")
    return report
def format_issue(issue):
    where=issue["path"]+(":"+str(issue["line"]) if issue["line"] else "")
    return "  ["+issue["category"]+"] "+issue["code"]+(" "+where if where else "")+": "+issue["message"]
def format_report(report,max_issues=DEFAULT_MAX_ISSUES,quiet=False):
    state="VALID" if not report.issues else "INVALID"
    lines=[f"{state} {report.source}: {report.checked_files} files, {report.checked_rows} rows, {len(report.issues)} problems, {len(report.warnings)} warnings, exit code {report.exit_code}"]
    if quiet:return "\n".join(lines)
    limit=len(report.issues)+len(report.warnings) if max_issues<=0 else max_issues
    shown=(report.issues+report.warnings)[:limit]
    lines.extend(format_issue(issue) for issue in shown)
    hidden=len(report.issues)+len(report.warnings)-len(shown)
    if hidden>0:lines.append(f"  ... {hidden} more, use --max-issues 0 to see all")
    return "\n".join(lines)
def prepare_output():
    if hasattr(sys.stdout,"reconfigure"):
        try:sys.stdout.reconfigure(errors="backslashreplace")
        except (ValueError,OSError):pass
def build_parser():
    parser=argparse.ArgumentParser(prog="validate_dataset.py",description="Check a LOYA AI Futures dataset package (folder or ZIP) without LOYA: manifest, checksums, safe paths, JSON lines, record and profile schemas and split leaks. Python standard library only.",epilog=EXIT_CODE_HELP,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package",help="dataset folder or .zip file")
    parser.add_argument("--json",action="store_true",help="print the full report as JSON")
    parser.add_argument("--max-issues",type=int,default=DEFAULT_MAX_ISSUES,help="problems and warnings to print (default 50, 0 for all)")
    parser.add_argument("--quiet",action="store_true",help="print only the result line")
    return parser
def main(argv=None):
    arguments=build_parser().parse_args(argv)
    prepare_output()
    report=validate_package(arguments.package)
    print(json.dumps(report.as_dict(),indent=2,ensure_ascii=False) if arguments.json else format_report(report,arguments.max_issues,arguments.quiet))
    return report.exit_code
if __name__=="__main__":sys.exit(main())
