import base64,hashlib,io,json,os,re,zipfile,zlib
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from Cores.Services import evidence_manifest as _signing
FORMAT="loya-plugin"
FORMAT_VERSION=1
EXTENSION="loyaplugin"
MANIFEST_NAME="manifest.json"
SIGNATURE_NAME="manifest.sig"
SIGNATURE_DOMAIN=b"LOYA-NG plugin manifest v1\n"
DATA_KINDS=("finding_pack","checklist","report_theme","chain_pack")
CODE_KINDS=("parser","chain_node")
KINDS=DATA_KINDS+CODE_KINDS
KIND_FILES={"finding_pack":"findings.json","checklist":"checklists.json","report_theme":"themes.json","chain_pack":"chains.json","parser":"parser.py","chain_node":"node.py"}
KIND_LABELS={"finding_pack":"Finding pack","checklist":"Checklists","report_theme":"Report themes","chain_pack":"Chain pack","parser":"Parser (code)","chain_node":"Chain node (code)"}
KIND_PERMISSIONS={"finding_pack":"findings_library","checklist":"checklists","report_theme":"report_themes","chain_pack":"chains","parser":"run_code","chain_node":"run_code"}
PERMISSIONS={"findings_library":"Adds finding templates to your Findings Library.","checklists":"Adds checklist templates to Projects.","report_themes":"Adds report themes to the report designer.","chains":"Imports chains into the Chains page. Each chain needs your review before it can run.","run_code":"Runs Python code from the plugin in a separate process.","network":"Opens network connections.","read_files":"Reads files on this computer.","write_files":"Writes files on this computer.","run_programs":"Starts other programs."}
CODE_PERMISSIONS=("run_code","network","read_files","write_files","run_programs")
TESTS_NAME="tests.json"
EXTRA_NAMES=(TESTS_NAME,"README.md","LICENSE.txt")
CONTENT_NAMES=tuple(KIND_FILES.values())+EXTRA_NAMES
ALLOWED_NAMES=(MANIFEST_NAME,SIGNATURE_NAME)+CONTENT_NAMES
PACKAGE_MAX_BYTES=8*1024*1024
FILE_MAX_BYTES=4*1024*1024
TOTAL_MAX_BYTES=16*1024*1024
MANIFEST_MAX_BYTES=64*1024
SIGNATURE_MAX_BYTES=1024
RATIO_MAX=200
NAME_MAX=80
AUTHOR_MAX=80
DESCRIPTION_MAX=600
ID_RE=re.compile(r"^[a-z0-9](?:[a-z0-9._-]{1,62}[a-z0-9])$")
VERSION_RE=re.compile(r"^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$")
SHA256_RE=re.compile(r"^[0-9a-f]{64}$")
_CONTROL_RE=re.compile(r"[\x00-\x1f\x7f]")
class PluginError(ValueError):pass
def text(value):return str(value if value is not None else "").replace("\x00","").strip()
def clean(value,limit):return _CONTROL_RE.sub(" ",text(value))[:limit].strip()
def sha256(data):return hashlib.sha256(bytes(data)).hexdigest()
def version_tuple(value):
    match=VERSION_RE.match(text(value))
    return tuple(int(part) for part in match.groups()) if match else None
def signed_bytes(manifest_bytes):return SIGNATURE_DOMAIN+bytes(manifest_bytes)
def canonical_bytes(manifest):return _signing.canonical_bytes(manifest)
def fingerprint_of(public_raw):return _signing.fingerprint_of(public_raw)
def fingerprint_text(fingerprint):return _signing.fingerprint_text(fingerprint)
def read_zip(raw):
    if not isinstance(raw,(bytes,bytearray)):raise PluginError("This is not a LOYA plugin.")
    if len(raw)>PACKAGE_MAX_BYTES:raise PluginError("This plugin is too large (the limit is 8 MB).")
    try:archive=zipfile.ZipFile(io.BytesIO(bytes(raw)))
    except (zipfile.BadZipFile,ValueError):raise PluginError("This file is not a LOYA plugin (it is not a zip file).") from None
    with archive:
        members=archive.infolist()
        if len(members)>len(ALLOWED_NAMES):raise PluginError("This plugin holds too many files.")
        files={};total=0
        for member in members:
            if member.filename not in ALLOWED_NAMES:raise PluginError("This plugin holds a file a plugin may not hold: "+clean(member.filename,80))
            if member.filename in files:raise PluginError("This plugin holds the same file twice.")
            if member.flag_bits&0x1:raise PluginError("This plugin is encrypted.")
            if member.file_size>FILE_MAX_BYTES or member.compress_size and member.file_size/member.compress_size>RATIO_MAX:raise PluginError("This plugin looks like a zip bomb.")
            try:
                with archive.open(member) as handle:data=handle.read(FILE_MAX_BYTES+1)
            except (zipfile.BadZipFile,NotImplementedError,RuntimeError,EOFError,OSError,zlib.error):raise PluginError("This plugin is damaged and cannot be read.") from None
            if len(data)>FILE_MAX_BYTES or len(data)!=member.file_size:raise PluginError("This plugin looks like a zip bomb.")
            total+=len(data)
            if total>TOTAL_MAX_BYTES:raise PluginError("This plugin looks like a zip bomb.")
            files[member.filename]=data
    return files
def read_folder(path):
    if os.path.islink(path) or not os.path.isdir(path):raise PluginError("Pick a plugin folder.")
    files={};total=0
    for name in ALLOWED_NAMES:
        full=os.path.join(path,name)
        if os.path.islink(full):raise PluginError("The plugin folder holds a link instead of a file: "+name)
        if not os.path.lexists(full):continue
        if not os.path.isfile(full):raise PluginError("The plugin folder holds a folder where a file belongs: "+name)
        if os.path.getsize(full)>FILE_MAX_BYTES:raise PluginError(name+" is too large (the limit is 4 MB).")
        with open(full,"rb") as handle:data=handle.read(FILE_MAX_BYTES+1)
        if len(data)>FILE_MAX_BYTES:raise PluginError(name+" is too large (the limit is 4 MB).")
        total+=len(data)
        if total>TOTAL_MAX_BYTES:raise PluginError("This plugin is too large.")
        files[name]=data
    return files
def read_package(path):
    path=text(path)
    if not path:raise PluginError("Pick a plugin file or folder.")
    if os.path.isdir(path):return read_folder(path)
    if not os.path.isfile(path):raise PluginError("Pick a plugin file or folder.")
    if os.path.getsize(path)>PACKAGE_MAX_BYTES:raise PluginError("This plugin is too large (the limit is 8 MB).")
    with open(path,"rb") as handle:return read_zip(handle.read(PACKAGE_MAX_BYTES+1))
def _list(value):return value if isinstance(value,list) else None
def _files(manifest,kinds):
    files=_list(manifest.get("files"))
    if files is None or len(files)>len(CONTENT_NAMES):raise PluginError("The manifest file list is not valid. The plugin was refused.")
    listed={}
    for item in files:
        if not isinstance(item,dict) or item.get("path") not in CONTENT_NAMES or item.get("path") in listed:raise PluginError("The manifest lists a file a plugin may not hold. The plugin was refused.")
        size=item.get("size");digest=text(item.get("sha256")).lower()
        if isinstance(size,bool) or not isinstance(size,int) or size<0 or size>FILE_MAX_BYTES or not SHA256_RE.match(digest):raise PluginError("The manifest entry for %s needs its size and SHA-256. The plugin was refused."%item["path"])
        listed[item["path"]]={"path":item["path"],"size":size,"sha256":digest}
    for kind in kinds:
        if KIND_FILES[kind] not in listed:raise PluginError("The plugin declares the %s kind but has no %s."%(KIND_LABELS[kind],KIND_FILES[kind]))
    for kind,file_name in KIND_FILES.items():
        if file_name in listed and kind not in kinds:raise PluginError("The plugin holds %s but does not declare the %s kind."%(file_name,KIND_LABELS[kind]))
    return listed
def _signing_block(manifest):
    signing=manifest.get("signing") if isinstance(manifest.get("signing"),dict) else {}
    if text(signing.get("algorithm"))!="Ed25519":raise PluginError("The plugin is not signed with Ed25519. The plugin was refused.")
    return {"algorithm":"Ed25519","public_key":text(signing.get("public_key")),"key_fingerprint":text(signing.get("key_fingerprint")).lower()}
def parse_manifest(manifest_bytes):
    if len(manifest_bytes)>MANIFEST_MAX_BYTES:raise PluginError("The plugin manifest is too large.")
    try:manifest=json.loads(bytes(manifest_bytes).decode("utf-8"))
    except (UnicodeDecodeError,ValueError):raise PluginError("The plugin manifest is not readable.") from None
    if not isinstance(manifest,dict) or manifest.get("format")!=FORMAT:raise PluginError("This is not a LOYA plugin.")
    format_version=manifest.get("format_version")
    if isinstance(format_version,bool) or not isinstance(format_version,int) or format_version<1:raise PluginError("This plugin has no valid format version.")
    if format_version>FORMAT_VERSION:raise PluginError("This plugin was made for a newer LOYA NG.")
    plugin_id=text(manifest.get("id"))
    if not ID_RE.match(plugin_id) or ".." in plugin_id:raise PluginError("The plugin id must be 3 to 64 lower case letters, digits, dots, dashes or underscores, starting and ending with a letter or digit.")
    name=clean(manifest.get("name"),NAME_MAX)
    if not name:raise PluginError("The plugin has no name.")
    plugin_version=text(manifest.get("version"))
    if version_tuple(plugin_version) is None:raise PluginError("The plugin version must look like 1.2.3.")
    minimum=text(manifest.get("min_loya_version"))
    if minimum and version_tuple(minimum) is None:raise PluginError("min_loya_version must look like 3.1.0.")
    kinds=_list(manifest.get("kinds"))
    if not kinds or any(not isinstance(kind,str) or kind not in KINDS for kind in kinds) or len(set(kinds))!=len(kinds):raise PluginError("The plugin kinds are not valid. Known kinds: "+", ".join(KINDS)+".")
    permissions=_list(manifest.get("permissions"))
    if permissions is None or any(not isinstance(item,str) or item not in PERMISSIONS for item in permissions) or len(set(permissions))!=len(permissions):raise PluginError("The plugin asks for a permission LOYA NG does not know. The plugin was refused.")
    needed={KIND_PERMISSIONS[kind] for kind in kinds}
    missing=needed-set(permissions)
    if missing:raise PluginError("The plugin does not declare the permissions its kinds need: "+", ".join(sorted(missing))+".")
    extra=set(permissions)-needed
    if extra and not any(kind in CODE_KINDS for kind in kinds):raise PluginError("A data plugin may not ask for "+", ".join(sorted(extra))+". The plugin was refused.")
    return {"id":plugin_id,"name":name,"version":plugin_version,"author":clean(manifest.get("author"),AUTHOR_MAX),"description":clean(manifest.get("description"),DESCRIPTION_MAX),"min_loya_version":minimum,"kinds":list(kinds),"permissions":list(permissions),"files":_files(manifest,kinds),"signing":_signing_block(manifest)}
def _signature(files):
    raw=files[SIGNATURE_NAME]
    if len(raw)>SIGNATURE_MAX_BYTES:raise ValueError("too long")
    signature=base64.b64decode("".join(raw.decode("ascii").split()),validate=True)
    if len(signature)!=64:raise ValueError("wrong length")
    return signature
def verify(files,trusted_fingerprints=()):
    if not isinstance(files,dict) or MANIFEST_NAME not in files:raise PluginError("This plugin has no manifest.")
    if SIGNATURE_NAME not in files:raise PluginError("This plugin is not signed. LOYA NG installs signed plugins only.")
    manifest_bytes=files[MANIFEST_NAME]
    manifest=parse_manifest(manifest_bytes)
    signing=manifest["signing"]
    try:
        public_raw=base64.b64decode(signing["public_key"],validate=True)
        public_key=Ed25519PublicKey.from_public_bytes(public_raw)
        signature=_signature(files)
    except Exception:raise PluginError("The plugin signature is not readable. The plugin was refused.") from None
    fingerprint=fingerprint_of(public_raw)
    if fingerprint!=signing["key_fingerprint"]:raise PluginError("The key fingerprint in the manifest does not match its public key. The plugin was refused.")
    try:public_key.verify(signature,signed_bytes(manifest_bytes))
    except (InvalidSignature,ValueError):raise PluginError("The signature does not match the manifest: the plugin was changed after it was signed. The plugin was refused.") from None
    for name in files:
        if name not in (MANIFEST_NAME,SIGNATURE_NAME) and name not in manifest["files"]:raise PluginError("%s is not listed in the signed manifest. The plugin was refused."%name)
    for name,item in manifest["files"].items():
        data=files.get(name)
        if data is None:raise PluginError("%s is listed in the signed manifest but missing. The plugin was refused."%name)
        if len(data)!=item["size"] or sha256(data)!=item["sha256"]:raise PluginError("%s does not match its SHA-256 in the signed manifest. The plugin was refused."%name)
    public_text=base64.b64encode(public_raw).decode("ascii")
    return {"manifest":manifest,"files":dict(files),"key":{"public_key":public_text,"fingerprint":fingerprint,"fingerprint_text":fingerprint_text(fingerprint),"trusted":fingerprint in set(trusted_fingerprints)},"digest":sha256(signed_bytes(manifest_bytes)+bytes(files[SIGNATURE_NAME]))}
def load_json(files,name):
    try:return json.loads(bytes(files[name]).decode("utf-8"))
    except (KeyError,UnicodeDecodeError,ValueError):raise PluginError("%s in this plugin is not readable JSON."%name) from None
def build_zip(files):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
        for name in ALLOWED_NAMES:
            if name in files:archive.writestr(name,bytes(files[name]))
    return buffer.getvalue()
