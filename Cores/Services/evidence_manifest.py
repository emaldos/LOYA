import base64,hashlib,json,os,re,threading,uuid
from datetime import datetime,timezone
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from Cores import common_db
from Cores import settings_lock as _settings_lock
FORMAT="loya-evidence-manifest"
FORMAT_VERSION=1
TOOL_NAME="LOYA NG"
MANIFEST_NAME="manifest.json"
SIGNATURE_NAME="manifest.sig"
PUBLIC_KEY_NAME="public_key.pem"
VERIFY_NAME="VERIFY.txt"
VERIFIER_NAME="verify_manifest.py"
EVIDENCE_FOLDER="evidence"
CONTROL_NAMES=(MANIFEST_NAME,SIGNATURE_NAME,PUBLIC_KEY_NAME,VERIFY_NAME,VERIFIER_NAME,"manifest.sig.bin")
SETTINGS_KEY="evidence_manifest"
KEYRING_SERVICE="LOYA NG - evidence manifest signing"
STORES=("keyring","encrypted","session")
STORE_LABELS={"keyring":"OS keyring","encrypted":"Encrypted LOYA database","session":"This session only"}
SESSION_WARNING="No OS keyring or encrypted store is available, so the signing key is kept only until LOYA NG closes. The next start makes a new key; the public key of this one stays listed so its manifests still verify."
LOST_WARNING="The private signing key {fingerprint} is no longer on this computer: the LOYA NG data folder moved, or the OS keyring or the encrypted store changed. New manifests cannot be signed with it and no new key is made by itself. Move the data folder back, or make a new key with Rotate key in Settings, Security, Evidence manifest signing key, and give your clients the new fingerprint. Manifests you already delivered still verify."
WITHHELD_TAGS=("secret","secrets","withheld","sensitive","confidential")
FILES_MAX=500
NAME_MAX=200
HISTORY_MAX=200
CHUNK=1024*1024
IMAGE_EXTENSIONS={"image/png":"png","image/jpeg":"jpg","image/gif":"gif","image/webp":"webp"}
TABLE_SQL="CREATE TABLE IF NOT EXISTS EvidenceManifests(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_ref TEXT NOT NULL,title TEXT NOT NULL,fingerprint TEXT NOT NULL,manifest TEXT NOT NULL,signature TEXT NOT NULL,folder TEXT NOT NULL DEFAULT '')"
_MARKER_RE=re.compile(r'data-evidence="([A-Za-z0-9_-]{1,64})"')
_UID_RE=re.compile(r"[A-Za-z0-9_-]{1,64}")
_CONTROL_RE=re.compile(r"[\x00-\x1f\x7f]")
_UNSAFE_NAME_RE=re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_RICH_FIELDS=("description","impact","steps","remediation")
_key_lock=threading.RLock()
_session_keys={}
class ManifestError(ValueError):pass
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _clean(value,limit=NAME_MAX):return _CONTROL_RE.sub(" ",_text(value))[:limit].strip()
def _now():return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service
        security_service.log_audit_event(event,detail,success)
    except Exception:pass
def _agents():
    from Cores.Services import ext_agents_service
    return ext_agents_service
def app_version():
    try:
        from Cores.Update import update_service
        identity=update_service.get_app_identity() or {}
        return _text(identity.get("display_version") or identity.get("version"))
    except Exception:return ""
def canonical_bytes(manifest):return json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def fingerprint_of(public_raw):return hashlib.sha256(bytes(public_raw)).hexdigest()
def fingerprint_text(fingerprint):
    value=_text(fingerprint)
    return " ".join(value[index:index+8] for index in range(0,len(value),8))
def _public_raw(public_key):return public_key.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
def _public_pem(public_raw):return Ed25519PublicKey.from_public_bytes(bytes(public_raw)).public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
def _clean_key(entry):
    if not isinstance(entry,dict):return None
    public=_text(entry.get("public_key"))
    try:raw=base64.b64decode(public,validate=True)
    except Exception:return None
    if len(raw)!=32:return None
    fingerprint=fingerprint_of(raw)
    store=_text(entry.get("store"))
    return {"id":fingerprint[:16],"public_key":public,"fingerprint":fingerprint,"created_at":_text(entry.get("created_at"))[:40],"retired_at":_text(entry.get("retired_at"))[:40],"store":store if store in STORES else ""}
def _clean_registry(stored):
    stored=stored if isinstance(stored,dict) else {}
    keys=[]
    for entry in stored.get("keys") if isinstance(stored.get("keys"),list) else []:
        clean=_clean_key(entry)
        if clean and not any(known["id"]==clean["id"] for known in keys):keys.append(clean)
    active=_text(stored.get("active"))
    if not any(key["id"]==active and not key["retired_at"] for key in keys):active=""
    return {"active":active,"keys":keys}
def _registry():
    data=_settings_lock.read_json(_settings_path(),{})
    return _clean_registry(data.get(SETTINGS_KEY) if isinstance(data,dict) else None)
def _change_registry(change):
    def mutate(data):
        registry=_clean_registry(data.get(SETTINGS_KEY))
        change(registry)
        data[SETTINGS_KEY]=registry
    try:saved=_settings_lock.update_json(_settings_path(),mutate)
    except Exception:saved=False
    if not saved:raise ManifestError("The signing key list could not be saved.")
def _keyring():
    try:return _agents()._keyring()
    except Exception:return None
def _secrets():
    try:return _agents()._secrets()
    except Exception:return None
def _keyring_user(key_id):return _agents()._kr_user("manifest-signing:"+key_id)
def _secret_name(key_id):return SETTINGS_KEY+":"+key_id
def _store_private(key_id,private_text):
    keyring=_keyring()
    if keyring is not None:
        try:
            keyring.set_password(KEYRING_SERVICE,_keyring_user(key_id),private_text)
            if keyring.get_password(KEYRING_SERVICE,_keyring_user(key_id))==private_text:return "keyring"
        except Exception:pass
    secrets=_secrets()
    try:
        if secrets is not None and secrets.put(_secret_name(key_id),private_text,"set"):return "encrypted"
    except Exception:pass
    _session_keys[key_id]=private_text
    return "session"
def _forget_private(key_id):
    try:
        keyring=_keyring()
        if keyring is not None:keyring.delete_password(KEYRING_SERVICE,_keyring_user(key_id))
    except Exception:pass
    try:
        secrets=_secrets()
        if secrets is not None:secrets.delete(_secret_name(key_id))
    except Exception:pass
    _session_keys.pop(key_id,None)
def _read_private(entry):
    private_text=""
    try:
        if entry["store"]=="keyring":
            keyring=_keyring()
            private_text=_text(keyring.get_password(KEYRING_SERVICE,_keyring_user(entry["id"]))) if keyring is not None else ""
        elif entry["store"]=="encrypted":
            secrets=_secrets()
            private_text=_text(secrets.get(_secret_name(entry["id"]))) if secrets is not None else ""
        elif entry["store"]=="session":private_text=_session_keys.get(entry["id"],"")
        if not private_text:return None
        private_key=Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_text,validate=True))
    except Exception:return None
    if fingerprint_of(_public_raw(private_key.public_key()))!=entry["fingerprint"]:return None
    return private_key
def _generate():
    private_key=Ed25519PrivateKey.generate()
    public_raw=_public_raw(private_key.public_key())
    fingerprint=fingerprint_of(public_raw)
    key_id=fingerprint[:16]
    private_text=base64.b64encode(private_key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())).decode("ascii")
    store=_store_private(key_id,private_text)
    entry={"id":key_id,"public_key":base64.b64encode(public_raw).decode("ascii"),"fingerprint":fingerprint,"created_at":_now(),"retired_at":"","store":store}
    def change(registry):
        registry["keys"].append(dict(entry))
        registry["active"]=key_id
    try:_change_registry(change)
    except ManifestError:
        _forget_private(key_id)
        raise
    _audit("evidence_manifest_key_created","fingerprint="+fingerprint_text(fingerprint)+" store="+store)
    return entry,private_key
def _retire(key_id):
    stamp=_now()
    def change(registry):
        for key in registry["keys"]:
            if key["id"]==key_id and not key["retired_at"]:key["retired_at"]=stamp
        if registry["active"]==key_id:registry["active"]=""
    _change_registry(change)
    _forget_private(key_id)
def _active_entry(registry):return next((key for key in registry["keys"] if key["id"]==registry["active"]),None)
def lost_text(entry):return LOST_WARNING.replace("{fingerprint}",fingerprint_text(entry["fingerprint"]))
def _is_lost(entry):return entry is not None and entry["store"]!="session" and _read_private(entry) is None
def _signing_key():
    with _key_lock:
        entry=_active_entry(_registry())
        if entry is not None:
            private_key=_read_private(entry)
            if private_key is not None:return entry,private_key
            _audit("evidence_manifest_key_lost","fingerprint="+fingerprint_text(entry["fingerprint"])+" store="+entry["store"],False)
            if entry["store"]!="session":raise ManifestError(lost_text(entry))
            _retire(entry["id"])
        return _generate()
def _key_view(entry,lost=False):
    return {"id":entry["id"],"fingerprint":entry["fingerprint"],"fingerprint_text":fingerprint_text(entry["fingerprint"]),"created_at":entry["created_at"],"retired_at":entry["retired_at"],"store":entry["store"],"store_label":STORE_LABELS.get(entry["store"],""),"lost":bool(lost)}
def key_status():
    registry=_registry()
    active=_active_entry(registry)
    lost=_is_lost(active)
    retired=[_key_view(key) for key in registry["keys"] if active is None or key["id"]!=active["id"]]
    retired.sort(key=lambda key:key["retired_at"] or key["created_at"],reverse=True)
    warnings=[lost_text(active)] if lost else [SESSION_WARNING] if active is not None and active["store"]=="session" else []
    return {"active":_key_view(active,lost) if active is not None else None,"retired":retired,"algorithm":"Ed25519","warnings":warnings}
def ensure_key():
    _signing_key()
    return key_status()
def rotate_key():
    with _key_lock:
        previous=_active_entry(_registry())
        if previous is not None:_retire(previous["id"])
        entry,_private_key=_generate()
    _audit("evidence_manifest_key_rotated","old="+(fingerprint_text(previous["fingerprint"]) if previous is not None else "none")+" new="+fingerprint_text(entry["fingerprint"]))
    return key_status()
def _entry_for(key_id=None):
    registry=_registry()
    wanted=_text(key_id) or registry["active"]
    entry=next((key for key in registry["keys"] if wanted and wanted in (key["id"],key["fingerprint"])),None)
    if entry is None:raise ManifestError("There is no signing key yet. It is made with the first manifest.")
    return entry
def public_key_pem(key_id=None):return _public_pem(base64.b64decode(_entry_for(key_id)["public_key"]))
def export_public_key(path,key_id=None):
    entry=_entry_for(key_id)
    with open(path,"w",encoding="ascii",newline="\n") as handle:handle.write(public_key_pem(entry["id"]))
    _audit("evidence_manifest_public_key_exported","fingerprint="+fingerprint_text(entry["fingerprint"]))
    return path
def _evidence_module():
    from Cores.Services import evidence_service
    return evidence_service
def _reports_module():
    from Cores.Services import reports_service
    return reports_service
def _project_store():
    from Cores.Services.projects import store
    return store
def _safe_name(value):
    text=_clean(value)
    if not text:return ""
    try:masked,_found=_evidence_module().redact(text)
    except Exception:return ""
    return _clean(masked)
def _withheld(data):
    meta=data.get("meta") if isinstance(data.get("meta"),dict) else {}
    if meta.get("secret") is True or meta.get("withheld") is True:return True
    tags=meta.get("tags") if isinstance(meta.get("tags"),list) else []
    return any(_text(tag).casefold() in WITHHELD_TAGS for tag in tags)
def _evidence_row(cursor,uid):
    evidence=_evidence_module()
    if not _UID_RE.fullmatch(_text(uid)):return None
    row=cursor.execute("SELECT "+evidence._COLS+" FROM ReportEvidence WHERE uid=?",(_text(uid),)).fetchone()
    return evidence._row(row) if row else None
def _evidence_bytes(cursor,data):
    if data["kind"]=="image":return _evidence_module()._asset_bytes(cursor,_text(data["meta"].get("asset_uid")))
    return str(data.get("content") or "").encode("utf-8")
def _entry_title(data):
    if data["kind"]=="image":return data["meta"].get("file_name") or data.get("title")
    title=_text(data.get("title"));command=_text(data.get("command"))
    if command and (title==command or command.startswith(title) or title.startswith(command)):return "Command output"
    return title
def _evidence_entry(cursor,data):
    evidence=_evidence_module()
    integrity=evidence._integrity(cursor,data)
    raw=_evidence_bytes(cursor,data)
    sealed=_text(integrity.get("sha256")).lower()
    current=_text(integrity.get("current")).lower() or (hashlib.sha256(raw).hexdigest() if raw is not None else "")
    state=integrity.get("state")
    if state=="missing":state="unsealed" if raw is not None else "missing"
    name=_safe_name(_entry_title(data)) or (data["kind"].capitalize()+" evidence")
    return {"uid":data["uid"],"name":name,"kind":data["kind"],"size":len(raw) if raw is not None else 0,"sha256":sealed or current,"sha256_of":_text(integrity.get("sha256_of")),"sealed_at":_text(integrity.get("hashed_at")),"captured_at":_text(data.get("created_at")),"integrity":state,"file":""}
def _asset_entry(cursor,asset_uid):
    row=cursor.execute("SELECT name,mime,sha256,created_at,length(data) FROM ReportAssets WHERE uid=?",(asset_uid,)).fetchone()
    if not row or not row[2]:return None
    return {"uid":asset_uid,"name":_safe_name(os.path.basename(_text(row[0]).replace("\\","/"))) or "Image attachment","kind":"attachment","size":int(row[4] or 0),"sha256":_text(row[2]).lower(),"sha256_of":"image","sealed_at":_text(row[3]),"captured_at":_text(row[3]),"integrity":"ok","file":""}
def _report_references(report):
    evidence_uids=[];asset_uids=[]
    def add(target,value):
        value=_text(value)
        if value and _UID_RE.fullmatch(value) and value not in target:target.append(value)
    for finding in report.get("findings") or []:
        if not isinstance(finding,dict):continue
        for key in ("evidence","retest_evidence"):
            for linked in finding.get(key) or []:
                if not isinstance(linked,dict):continue
                if _text(linked.get("evidence_uid")):add(evidence_uids,linked.get("evidence_uid"))
                else:add(asset_uids,linked.get("asset_uid"))
        for key in _RICH_FIELDS:
            for uid in _MARKER_RE.findall(str(finding.get(key) or "")):add(evidence_uids,uid)
    for section in report.get("sections") or []:
        if isinstance(section,dict):
            for uid in _MARKER_RE.findall(str(section.get("content") or "")):add(evidence_uids,uid)
    return evidence_uids,asset_uids
def _report_view(report):return {"uid":_text(report.get("uid")),"title":_clean(report.get("title")) or "Untitled report"}
def _scope(project_uid,report_id):
    evidence_uids=[];asset_uids=[];reports=[];project=None
    def merge(report):
        found_evidence,found_assets=_report_references(report)
        evidence_uids.extend(uid for uid in found_evidence if uid not in evidence_uids)
        asset_uids.extend(uid for uid in found_assets if uid not in asset_uids)
        reports.append(_report_view(report))
    if report_id not in (None,"",0):
        report=_reports_module().get_report(report_id)
        merge(report)
        try:summary=_reports_module().report_project_summary(report.get("uid"))
        except Exception:summary=None
        if isinstance(summary,dict) and _text(summary.get("uid")):project={"uid":_text(summary.get("uid")),"name":_clean(summary.get("name"))}
        return {"kind":"report","project":project,"reports":reports},evidence_uids,asset_uids,""
    uid=_text(project_uid)
    if not uid:raise ManifestError("Choose a project or a report for the manifest.")
    store=_project_store()
    found=store.by_uid(uid)
    if not isinstance(found,dict):raise ManifestError("Project not found.")
    project={"uid":_text(found.get("uid")),"name":_clean(found.get("name"))}
    try:links=store.links(found["id"]) or []
    except Exception:links=[]
    for link in links:
        if not isinstance(link,dict) or link.get("state")=="missing":continue
        if link.get("kind")=="report":
            try:merge(_reports_module().get_report(_text(link.get("ref"))))
            except ValueError:continue
        elif link.get("kind")=="evidence" and _UID_RE.fullmatch(_text(link.get("ref"))) and _text(link.get("ref")) not in evidence_uids:evidence_uids.append(_text(link.get("ref")))
    return {"kind":"project","project":project,"reports":reports},evidence_uids,asset_uids,project["uid"]
def _file_entry(name,size,sha256,role="report"):return {"name":name,"size":int(size),"sha256":sha256,"hashed_at":_now(),"role":role}
def build(project_uid=None,report_id=None,file_entries=None):
    scope,evidence_uids,asset_uids,stamped_project=_scope(project_uid,report_id)
    evidence=_evidence_module()
    entries=[];withheld=0;recording=0;missing=0
    connection=evidence._con()
    try:
        cursor=connection.cursor()
        if stamped_project:
            for row in cursor.execute("SELECT uid FROM ReportEvidence WHERE project_uid=? ORDER BY created_at,id",(stamped_project,)).fetchall():
                if row[0] not in evidence_uids:evidence_uids.append(row[0])
        for uid in evidence_uids:
            data=_evidence_row(cursor,uid)
            if data is None:
                missing+=1;continue
            if data["kind"]=="recording" and data["meta"].get("state")=="recording":
                recording+=1;continue
            if _withheld(data):
                withheld+=1;continue
            entries.append(_evidence_entry(cursor,data))
        listed={entry["uid"] for entry in entries}
        for asset_uid in asset_uids:
            entry=_asset_entry(cursor,asset_uid)
            if entry is None:missing+=1
            elif entry["uid"] not in listed:entries.append(entry)
    finally:
        connection.close()
    entries.sort(key=lambda entry:(entry["captured_at"],entry["uid"]))
    files=sorted((dict(entry) for entry in file_entries or []),key=lambda entry:entry["name"])
    counts={"evidence":len(entries),"files":len(files),"withheld":withheld,"recording_in_progress":recording,"not_found":missing,"changed":sum(1 for entry in entries if entry["integrity"]=="changed")}
    return {"format":FORMAT,"format_version":FORMAT_VERSION,"tool":{"name":TOOL_NAME,"version":app_version()},"created_at":_now(),"scope":scope,"hash_algorithm":"sha256","evidence":entries,"files":files,"counts":counts,"signing":{"algorithm":"Ed25519","key_fingerprint":"","signature_file":SIGNATURE_NAME,"signature_encoding":"base64","signed_bytes":"the exact bytes of "+MANIFEST_NAME}}
def preview(project_uid=None,report_id=None):
    manifest=build(project_uid,report_id)
    active=key_status()["active"]
    manifest["signing"]["key_fingerprint"]=active["fingerprint"] if active is not None else ""
    return manifest
def _hash_file(path):
    digest=hashlib.sha256();size=0
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(CHUNK),b""):
            digest.update(chunk);size+=len(chunk)
    return digest.hexdigest(),size
def _file_name(path):
    name=_UNSAFE_NAME_RE.sub("_",os.path.basename(str(path))).strip(" .")[:NAME_MAX]
    if not name:raise ManifestError("A chosen file has no usable name.")
    if name.casefold() in (control.casefold() for control in CONTROL_NAMES) or name.casefold()==EVIDENCE_FOLDER:raise ManifestError(name+" is a name the manifest package uses itself. Rename the file and choose it again.")
    return name
def _source_files(extra_files):
    paths=[]
    for path in extra_files or []:
        text=str(path or "")
        if not text:continue
        if os.path.islink(text) or not os.path.isfile(text):raise ManifestError("A chosen file is no longer there or is not a regular file: "+os.path.basename(text))
        real=os.path.realpath(text)
        if real not in paths:paths.append(real)
    if len(paths)>FILES_MAX:raise ManifestError("At most "+str(FILES_MAX)+" files fit in one manifest.")
    names={}
    for path in paths:
        name=_file_name(path)
        if name.casefold() in names:raise ManifestError("Two chosen files share the name "+name+". Rename one of them.")
        names[name.casefold()]=(name,path)
    return list(names.values())
def _hash_files(extra_files):
    entries=[]
    for name,path in _source_files(extra_files):
        sha256,size=_hash_file(path)
        entries.append(_file_entry(name,size,sha256))
    return entries
def _connection():
    connection=common_db.connect(common_db.db_path(),timeout=10)
    connection.execute(TABLE_SQL)
    return connection
def _record(manifest,manifest_bytes,signature):
    uid=uuid.uuid4().hex
    scope=manifest["scope"]
    project=scope.get("project") or {}
    reports=scope.get("reports") or []
    reference=project.get("uid","") if scope["kind"]=="project" else (reports[0]["uid"] if reports else "")
    title=project.get("name","") if scope["kind"]=="project" else (reports[0]["title"] if reports else "")
    try:
        connection=_connection()
        try:
            connection.execute("INSERT INTO EvidenceManifests(uid,created_at,scope_kind,scope_ref,title,fingerprint,manifest,signature,folder) VALUES(?,?,?,?,?,?,?,?,'')",(uid,manifest["created_at"],scope["kind"],reference,title,manifest["signing"]["key_fingerprint"],manifest_bytes.decode("ascii"),signature))
            connection.execute("DELETE FROM EvidenceManifests WHERE id NOT IN (SELECT id FROM EvidenceManifests ORDER BY id DESC LIMIT ?)",(HISTORY_MAX,))
            connection.commit()
        finally:
            connection.close()
    except Exception:return ""
    return uid
def _set_folder(uid,folder):
    if not uid:return
    try:
        connection=_connection()
        try:
            connection.execute("UPDATE EvidenceManifests SET folder=? WHERE uid=?",(folder,uid))
            connection.commit()
        finally:
            connection.close()
    except Exception:pass
def verify_text(manifest):
    fingerprint=manifest["signing"]["key_fingerprint"]
    lines=["LOYA NG evidence manifest","=========================","","This folder holds a signed list of evidence items and delivered files.","If the signature is valid and every file hash matches, nothing was changed after the manifest was signed.","","Files","-----",MANIFEST_NAME+"    The list: one entry per evidence item and per delivered file, each with a SHA-256 hash. These exact bytes are signed, so do not reformat or re-save the file.",SIGNATURE_NAME+"     Ed25519 signature of "+MANIFEST_NAME+": 64 bytes, base64 text on one line.",PUBLIC_KEY_NAME+"   The tester's public key (PEM, SubjectPublicKeyInfo).",VERIFY_NAME+"       This file. Its SHA-256 is in the signed list (role control), so a changed copy shows as CHANGED.",VERIFIER_NAME+" The checking script. Its SHA-256 is in the signed list too, but a changed script could still print OK: check its hash yourself (Step 3) or use your own copy.","","Step 1: trust the key","---------------------","Key fingerprint (SHA-256 of the 32 byte public key):","  "+fingerprint,"  "+fingerprint_text(fingerprint),"Ask the tester for the fingerprint over another channel (phone, signed email, contract) and compare it.","A signature only proves something when the public key really belongs to the tester. The key travels in this folder, so anyone who changed the files could also swap the key and sign again.",VERIFIER_NAME+" says UNVERIFIED KEY (exit code 3) until you give it the fingerprint you got from the tester with --fingerprint, or their public key with --public-key.","Compute the fingerprint of "+PUBLIC_KEY_NAME+" yourself (Linux or macOS):","  openssl pkey -pubin -in "+PUBLIC_KEY_NAME+" -outform DER | tail -c 32 | sha256sum","","Step 2: check the signature","---------------------------","With OpenSSL 3:","  openssl base64 -d -in "+SIGNATURE_NAME+" -out manifest.sig.bin","  openssl pkeyutl -verify -pubin -inkey "+PUBLIC_KEY_NAME+" -rawin -in "+MANIFEST_NAME+" -sigfile manifest.sig.bin","It prints: Signature Verified Successfully","With Python 3 and the cryptography package:","  python -c \"import base64;from cryptography.hazmat.primitives.serialization import load_pem_public_key as load;load(open('"+PUBLIC_KEY_NAME+"','rb').read()).verify(base64.b64decode(open('"+SIGNATURE_NAME+"','rb').read()),open('"+MANIFEST_NAME+"','rb').read());print('Signature OK')\"","It prints Signature OK, or stops with InvalidSignature.","","Step 3: check the files","-----------------------","Every entry under \"files\", and every entry under \"evidence\" that has a \"file\" value, names a file in this folder.","Compute its SHA-256 and compare it with the \"sha256\" value of the entry:","  sha256sum FILE                      (Linux)","  shasum -a 256 FILE                  (macOS)","  certutil -hashfile FILE SHA256      (Windows)","Evidence entries with an empty \"file\" value were not delivered as files. Their hash is the seal LOYA NG made when the evidence was captured, and it matches the hash printed next to that evidence in the report.","","All steps at once","-----------------","  python "+VERIFIER_NAME+" . --fingerprint FINGERPRINT_FROM_THE_TESTER","Type the fingerprint the tester gave you over another channel, not the one printed in this file: this file travels with the package.","The script needs Python 3 and the cryptography package. It reads file bytes only and prints OK, CHANGED, MISSING or EXTRA for each file.","Get "+VERIFIER_NAME+" from the tester or from the LOYA NG tools folder if it is not in this folder.","","Counts","------","Evidence items listed: "+str(manifest["counts"]["evidence"]),"Delivered files listed: "+str(manifest["counts"]["files"]),"Evidence items withheld because they are marked secret: "+str(manifest["counts"]["withheld"]),"Created at (UTC): "+manifest["created_at"],"Tool: "+manifest["tool"]["name"]+" "+manifest["tool"]["version"],""]
    return "\n".join(lines)
def _sign(manifest,record=True,key=None):
    entry,private_key=key if key is not None else _signing_key()
    manifest["signing"]["key_fingerprint"]=entry["fingerprint"]
    manifest_bytes=canonical_bytes(manifest)
    signature=base64.b64encode(private_key.sign(manifest_bytes)).decode("ascii")
    private_key=None
    uid=_record(manifest,manifest_bytes,signature) if record else ""
    counts=manifest["counts"]
    _audit("evidence_manifest_signed","scope="+manifest["scope"]["kind"]+" evidence="+str(counts["evidence"])+" files="+str(counts["files"])+" withheld="+str(counts["withheld"])+" changed="+str(counts["changed"])+" fingerprint="+fingerprint_text(entry["fingerprint"]))
    return {"uid":uid,"manifest":manifest,"manifest_bytes":manifest_bytes,"signature":signature,"public_key_pem":_public_pem(base64.b64decode(entry["public_key"])),"fingerprint":entry["fingerprint"],"key_store":entry["store"],"verify_text":verify_text(manifest),"counts":dict(counts),"warnings":[SESSION_WARNING] if entry["store"]=="session" else []}
def build_and_sign(project_uid=None,report_id=None,extra_files=None):
    return _sign(build(project_uid,report_id,_hash_files(extra_files)))
def check_signature(manifest_bytes,signature_text,public_keys=None):
    result={"valid":False,"fingerprint":"","known_key":False,"reason":""}
    try:
        manifest=json.loads(bytes(manifest_bytes).decode("utf-8"))
        fingerprint=_text(manifest["signing"]["key_fingerprint"]).lower()
        signature=base64.b64decode(_text(signature_text),validate=True)
    except Exception:
        result["reason"]="The manifest or the signature is not readable.";return result
    result["fingerprint"]=fingerprint
    if public_keys is None:public_keys=[base64.b64decode(key["public_key"]) for key in _registry()["keys"]]
    public_raw=next((bytes(raw) for raw in public_keys if fingerprint_of(raw)==fingerprint),None)
    if public_raw is None:
        result["reason"]="The manifest was signed with a key this install does not list.";return result
    result["known_key"]=True
    try:
        Ed25519PublicKey.from_public_bytes(public_raw).verify(signature,bytes(manifest_bytes))
        result["valid"]=True
    except (InvalidSignature,ValueError):result["reason"]="The signature does not match the manifest."
    return result
def inside(folder,name):
    text=str(name or "")
    if not text or "\\" in text or ":" in text or _CONTROL_RE.search(text) or text.startswith("/"):return None
    parts=text.split("/")
    if any(part in ("",".","..") for part in parts):return None
    base=os.path.realpath(folder)
    path=os.path.join(base,*parts)
    walked=base
    for part in parts:
        walked=os.path.join(walked,part)
        if os.path.islink(walked):return None
    if os.path.commonpath([base,os.path.realpath(path)])!=base:return None
    return path
def _delivered(manifest):
    listed=[(entry["name"],entry["sha256"]) for entry in manifest.get("files") or [] if isinstance(entry,dict)]
    listed+=[(entry["file"],entry["sha256"]) for entry in manifest.get("evidence") or [] if isinstance(entry,dict) and entry.get("file")]
    return listed
def check_folder(manifest,folder):
    results=[]
    for name,sha256 in _delivered(manifest):
        path=inside(folder,name)
        if path is None:state="unsafe"
        elif not os.path.isfile(path):state="missing"
        else:
            try:state="ok" if _hash_file(path)[0]==_text(sha256).lower() else "changed"
            except OSError:state="missing"
        results.append({"name":name,"state":state})
    return results
def _tally(results):
    tally={}
    for result in results:tally[result["state"]]=tally.get(result["state"],0)+1
    return tally
def history(limit=50):
    try:limit=max(1,min(HISTORY_MAX,int(limit)))
    except Exception:limit=50
    connection=_connection()
    try:rows=connection.execute("SELECT uid,created_at,scope_kind,scope_ref,title,fingerprint,manifest,folder FROM EvidenceManifests ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
    finally:
        connection.close()
    listed=[]
    for row in rows:
        try:counts=json.loads(row[6]).get("counts") or {}
        except Exception:counts={}
        listed.append({"uid":row[0],"created_at":row[1],"scope_kind":row[2],"scope_ref":row[3],"title":row[4],"fingerprint":row[5],"counts":counts,"exported":bool(row[7])})
    return listed
def stored(uid):
    connection=_connection()
    try:row=connection.execute("SELECT uid,created_at,manifest,signature,folder FROM EvidenceManifests WHERE uid=?",(_text(uid),)).fetchone()
    finally:
        connection.close()
    if not row:raise ManifestError("That manifest is not in the list of this install.")
    return {"uid":row[0],"created_at":row[1],"manifest_bytes":row[2].encode("ascii"),"signature":row[3],"folder":row[4] or ""}
def verify_stored(uid):
    record=stored(uid)
    signature=check_signature(record["manifest_bytes"],record["signature"])
    manifest=json.loads(record["manifest_bytes"].decode("ascii"))
    evidence=_evidence_module()
    items=[]
    connection=evidence._con()
    try:
        cursor=connection.cursor()
        for entry in manifest.get("evidence") or []:
            if entry.get("kind")=="attachment":
                row=cursor.execute("SELECT data FROM ReportAssets WHERE uid=?",(_text(entry.get("uid")),)).fetchone()
                current=hashlib.sha256(bytes(row[0])).hexdigest() if row and row[0] is not None else ""
            else:
                data=_evidence_row(cursor,entry.get("uid"))
                current=evidence._current_digest(cursor,data) if data is not None else ""
            items.append({"uid":_text(entry.get("uid")),"name":_text(entry.get("name")),"state":"missing" if not current else "ok" if current==entry.get("sha256") else "changed"})
    finally:
        connection.close()
    folder=record["folder"]
    files_checked=bool(folder) and os.path.isdir(folder)
    files=check_folder(manifest,folder) if files_checked else []
    evidence_tally=_tally(items);file_tally=_tally(files)
    intact=signature["valid"] and not any(state!="ok" for state in evidence_tally) and not any(state!="ok" for state in file_tally)
    _audit("evidence_manifest_verified","signature="+("valid" if signature["valid"] else "invalid")+" evidence_ok="+str(evidence_tally.get("ok",0))+" evidence_changed="+str(evidence_tally.get("changed",0))+" evidence_missing="+str(evidence_tally.get("missing",0))+" files_ok="+str(file_tally.get("ok",0))+" files_changed="+str(file_tally.get("changed",0))+" files_missing="+str(file_tally.get("missing",0))+" fingerprint="+fingerprint_text(signature["fingerprint"]),intact)
    return {"uid":record["uid"],"created_at":record["created_at"],"intact":intact,"signature":signature,"evidence":items,"evidence_counts":evidence_tally,"files_checked":files_checked,"files":files,"file_counts":file_tally,"scope":manifest.get("scope"),"note":"" if files_checked else "The exported folder is not available, so only the signature and the evidence in LOYA NG were checked."}
def _slug(value):return re.sub(r"[^A-Za-z0-9]+","-",_text(value))[:40].strip("-")
def _new_folder(parent,manifest):
    scope=manifest["scope"]
    label=_slug((scope.get("project") or {}).get("name") if scope["kind"]=="project" else (scope.get("reports") or [{}])[0].get("title"))
    base="Evidence-Manifest-"+(label+"-" if label else "")+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    for attempt in range(50):
        path=os.path.join(parent,base if not attempt else base+"-"+str(attempt+1))
        try:
            os.mkdir(path)
            return path
        except FileExistsError:continue
    raise ManifestError("A new folder for the manifest could not be made there.")
def _write_new(path,data,written):
    with open(path,"xb") as handle:
        written.append(path)
        handle.write(data)
def _copy_new(source,path,written):
    digest=hashlib.sha256();size=0
    with open(source,"rb") as reader,open(path,"xb") as writer:
        written.append(path)
        for chunk in iter(lambda:reader.read(CHUNK),b""):
            digest.update(chunk);size+=len(chunk)
            writer.write(chunk)
    return digest.hexdigest(),size
def _evidence_file_name(index,entry,mime):
    extension=IMAGE_EXTENSIONS.get(mime,"bin") if entry["kind"] in ("image","attachment") else "txt"
    label=_slug(os.path.splitext(entry["name"])[0]) or entry["kind"]
    return EVIDENCE_FOLDER+"/"+str(index).rjust(4,"0")+"-"+label+"."+extension
def _write_evidence_files(manifest,target,written):
    evidence=_evidence_module()
    os.mkdir(os.path.join(target,EVIDENCE_FOLDER))
    connection=evidence._con()
    try:
        cursor=connection.cursor()
        for index,entry in enumerate(manifest["evidence"],1):
            if entry["kind"]=="attachment":
                row=cursor.execute("SELECT data,mime FROM ReportAssets WHERE uid=?",(entry["uid"],)).fetchone()
                raw=bytes(row[0]) if row and row[0] is not None else None
                mime=_text(row[1]) if row else ""
            else:
                data=_evidence_row(cursor,entry["uid"])
                raw=_evidence_bytes(cursor,data) if data is not None else None
                mime=_text(data["meta"].get("mime")) if data is not None else ""
            if raw is None:continue
            if entry["integrity"]!="changed" and hashlib.sha256(raw).hexdigest()!=entry["sha256"]:raise ManifestError("An evidence item changed while the manifest was being written. Export it again.")
            name=_evidence_file_name(index,entry,mime)
            _write_new(os.path.join(target,*name.split("/")),raw,written)
            entry["file"]=name
    finally:
        connection.close()
def _verifier_source():
    path=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),"tools",VERIFIER_NAME)
    return path if os.path.isfile(path) else ""
def _remove_written(written,folders):
    for path in reversed(written):
        try:os.remove(path)
        except OSError:pass
    for folder in folders:
        try:os.rmdir(folder)
        except OSError:pass
def export_to_folder(folder,project_uid=None,report_id=None,extra_files=None,include_evidence_files=False,subfolder=True):
    parent=os.path.realpath(str(folder or ""))
    if not folder or not os.path.isdir(parent):raise ManifestError("Choose an existing folder for the manifest.")
    sources=_source_files(extra_files)
    manifest=build(project_uid,report_id)
    key=_signing_key()
    target=_new_folder(parent,manifest) if subfolder else parent
    written=[]
    try:
        file_entries=[]
        for name,source in sources:
            sha256,size=_copy_new(source,os.path.join(target,name),written)
            file_entries.append(_file_entry(name,size,sha256))
        manifest["files"]=sorted(file_entries,key=lambda entry:entry["name"])
        manifest["counts"]["files"]=len(file_entries)
        if include_evidence_files and manifest["evidence"]:_write_evidence_files(manifest,target,written)
        manifest["created_at"]=_now()
        manifest["signing"]["key_fingerprint"]=key[0]["fingerprint"]
        verify_bytes=verify_text(manifest).encode("utf-8")
        _write_new(os.path.join(target,VERIFY_NAME),verify_bytes,written)
        controls=[_file_entry(VERIFY_NAME,len(verify_bytes),hashlib.sha256(verify_bytes).hexdigest(),"control")]
        verifier=_verifier_source()
        if verifier:
            with open(verifier,"rb") as handle:verifier_bytes=handle.read()
            _write_new(os.path.join(target,VERIFIER_NAME),verifier_bytes,written)
            controls.append(_file_entry(VERIFIER_NAME,len(verifier_bytes),hashlib.sha256(verifier_bytes).hexdigest(),"control"))
        manifest["files"]=sorted(manifest["files"]+controls,key=lambda entry:entry["name"])
        signed=_sign(manifest,key=key)
        key=None
        _write_new(os.path.join(target,MANIFEST_NAME),signed["manifest_bytes"],written)
        _write_new(os.path.join(target,SIGNATURE_NAME),(signed["signature"]+"\n").encode("ascii"),written)
        _write_new(os.path.join(target,PUBLIC_KEY_NAME),signed["public_key_pem"].encode("ascii"),written)
    except FileExistsError as error:
        _remove_written(written,[os.path.join(target,EVIDENCE_FOLDER)]+([target] if subfolder else []))
        raise ManifestError("A file with the name "+os.path.basename(str(error.filename or ""))+" is already in that folder. Nothing was overwritten.")
    except Exception:
        _remove_written(written,[os.path.join(target,EVIDENCE_FOLDER)]+([target] if subfolder else []))
        raise
    _set_folder(signed["uid"],target)
    counts=signed["counts"]
    _audit("evidence_manifest_exported","scope="+manifest["scope"]["kind"]+" evidence="+str(counts["evidence"])+" files="+str(counts["files"])+" evidence_files="+str(sum(1 for entry in manifest["evidence"] if entry["file"]))+" withheld="+str(counts["withheld"])+" fingerprint="+fingerprint_text(signed["fingerprint"]))
    return {"uid":signed["uid"],"folder":target,"fingerprint":signed["fingerprint"],"fingerprint_text":fingerprint_text(signed["fingerprint"]),"key_store":signed["key_store"],"counts":counts,"evidence_files":sum(1 for entry in manifest["evidence"] if entry["file"]),"files":[MANIFEST_NAME,SIGNATURE_NAME,PUBLIC_KEY_NAME,VERIFY_NAME]+([VERIFIER_NAME] if verifier else []),"warnings":signed["warnings"]}
