import re
DATASET_FORMAT="loya-ai-dataset"
DATASET_FORMAT_VERSION=1
DEFAULT_DATASET_VERSION="1.0.0"
DATASET_VERSION_PATTERN=r"^\d+\.\d+\.\d+$"
README_FILE="README.md"
MANIFEST_FILE="manifest.json"
CHECKSUMS_FILE="checksums.sha256"
SCHEMAS_DIR="schemas"
METADATA_DIR="metadata"
KNOWLEDGE_DIR="knowledge"
TOOLS_DIR="tools"
VULNERABILITIES_DIR="vulnerabilities"
METHODOLOGY_DIR="methodology"
EVIDENCE_DIR="evidence"
REPORTING_DIR="reporting"
TRAINING_DIR="training"
EVALUATION_DIR="evaluation"
VALIDATION_DIR="validation"
UTILITIES_DIR="utilities"
PACKAGE_FOLDERS=(SCHEMAS_DIR,METADATA_DIR,KNOWLEDGE_DIR,TOOLS_DIR,VULNERABILITIES_DIR,METHODOLOGY_DIR,EVIDENCE_DIR,REPORTING_DIR,TRAINING_DIR,EVALUATION_DIR,VALIDATION_DIR,UTILITIES_DIR)
ROOT_FILES=(README_FILE,MANIFEST_FILE,CHECKSUMS_FILE)
OPTIONAL_FOLDERS=(UTILITIES_DIR,)
METADATA_FILES={"taxonomy":METADATA_DIR+"/taxonomy.json","sources":METADATA_DIR+"/sources.json","provenance":METADATA_DIR+"/provenance.jsonl","relationships":METADATA_DIR+"/relationships.jsonl","licenses":METADATA_DIR+"/licenses.json","deletions":METADATA_DIR+"/deletions.jsonl"}
VALIDATION_FILES={"report":VALIDATION_DIR+"/validation_report.json","issues":VALIDATION_DIR+"/issues.jsonl","statistics":VALIDATION_DIR+"/statistics.json","quarantine":VALIDATION_DIR+"/quarantine.jsonl"}
RECORD_SCHEMA_PATH=SCHEMAS_DIR+"/record.schema.json"
FILE_FORMATS=("jsonl","json","md","txt","yaml","parquet")
FILE_EXTENSIONS={"jsonl":".jsonl","json":".json","md":".md","txt":".txt","yaml":".yaml","parquet":".parquet"}
OPTIONAL_FORMAT_MODULES={"parquet":"pyarrow","yaml":"yaml"}
SPLITS=("train","validation","test")
DEFAULT_SPLIT_RATIOS=(0.8,0.1,0.1)
DEFAULT_SPLIT_SEED=42
DEFAULT_CHUNK_TOKENS=800
DEFAULT_CHUNK_OVERLAP=100
TOKEN_ESTIMATE_LABEL="estimated"
PACKAGE_ZIP_EXTENSION=".zip"
PACKAGE_ENCRYPTED_EXTENSION=".loyaai"
COUNT_KEYS=("source","approved","exported","skipped","quarantined","duplicate")
SPLIT_PLACEHOLDER="{split}"
MANIFEST_FIELDS=("format","format_version","dataset_name","dataset_version","base_version","created_at","app_version","profiles","sources","counts","splits","split_seed","files","token_estimates","schema_versions","licenses","encrypted","deletions")
_SAFE_SEGMENT=re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
def is_safe_relative_path(path):
    text=str(path or "")
    if not text or text.startswith("/") or "\\" in text or ":" in text:return False
    parts=text.split("/")
    if not all(_SAFE_SEGMENT.match(part) and part not in (".","..") for part in parts):return False
    return (len(parts)==1 and parts[0] in ROOT_FILES) or parts[0] in PACKAGE_FOLDERS
def top_folder(path):return str(path).split("/",1)[0]
def file_extension(file_format):
    if file_format not in FILE_EXTENSIONS:raise ValueError(f"Unknown dataset file format {file_format!r}.")
    return FILE_EXTENSIONS[file_format]
def package_name(dataset_name,dataset_version):
    if not re.match(DATASET_VERSION_PATTERN,str(dataset_version or "")):raise ValueError("A dataset version looks like 1.0.0.")
    slug=re.sub(r"[^a-z0-9]+","-",str(dataset_name or "dataset").lower()).strip("-")[:60] or "dataset"
    return f"{slug}-v{dataset_version}"
