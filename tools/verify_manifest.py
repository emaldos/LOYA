import argparse,base64,hashlib,json,os,sys
MANIFEST_NAME="manifest.json"
SIGNATURE_NAME="manifest.sig"
PUBLIC_KEY_NAME="public_key.pem"
CONTROL_NAMES=(MANIFEST_NAME,SIGNATURE_NAME,PUBLIC_KEY_NAME,"VERIFY.txt","verify_manifest.py","manifest.sig.bin")
FORMAT="loya-evidence-manifest"
MANIFEST_MAX_BYTES=64*1024*1024
SMALL_MAX_BYTES=64*1024
CHUNK=1024*1024
UNVERIFIED_EXIT=3
MISSING_CRYPTOGRAPHY="The cryptography package is missing. Install it with: python -m pip install cryptography"
class VerifyError(Exception):pass
def printable(value):return "".join(character if character.isprintable() else "?" for character in str(value))
def read_limited(path,limit):
    with open(path,"rb") as handle:data=handle.read(limit+1)
    if len(data)>limit:raise VerifyError(os.path.basename(path)+" is larger than expected.")
    return data
def file_sha256(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(CHUNK),b""):digest.update(chunk)
    return digest.hexdigest()
def load_public_key(path):
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:raise VerifyError(MISSING_CRYPTOGRAPHY)
    try:key=serialization.load_pem_public_key(read_limited(path,SMALL_MAX_BYTES))
    except (OSError,ValueError) as error:raise VerifyError("The public key could not be read: "+printable(error))
    if not isinstance(key,Ed25519PublicKey):raise VerifyError("The public key is not an Ed25519 key.")
    return key,hashlib.sha256(key.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)).hexdigest()
def normal_fingerprint(value):return "".join(character for character in str(value or "").lower() if character in "0123456789abcdef")
def check_signature(folder,public_key_path=None,expected_fingerprint=None):
    key,fingerprint=load_public_key(public_key_path or os.path.join(folder,PUBLIC_KEY_NAME))
    try:
        from cryptography.exceptions import InvalidSignature
    except ImportError:raise VerifyError(MISSING_CRYPTOGRAPHY)
    try:
        manifest_bytes=read_limited(os.path.join(folder,MANIFEST_NAME),MANIFEST_MAX_BYTES)
        signature_text=read_limited(os.path.join(folder,SIGNATURE_NAME),SMALL_MAX_BYTES)
    except OSError as error:raise VerifyError("The manifest or its signature could not be read: "+printable(error))
    try:signature=base64.b64decode(signature_text.strip(),validate=True)
    except ValueError:raise VerifyError("The signature file is not base64 text.")
    try:key.verify(signature,manifest_bytes)
    except InvalidSignature:raise VerifyError("SIGNATURE INVALID: "+MANIFEST_NAME+" was changed after signing, or it was signed with another key.")
    try:manifest=json.loads(manifest_bytes.decode("utf-8"))
    except ValueError:raise VerifyError("The manifest is signed but is not readable JSON.")
    if not isinstance(manifest,dict) or manifest.get("format")!=FORMAT:raise VerifyError("The signed file is not a LOYA NG evidence manifest.")
    signing=manifest.get("signing") if isinstance(manifest.get("signing"),dict) else {}
    if normal_fingerprint(signing.get("key_fingerprint"))!=fingerprint:raise VerifyError("The manifest names another key than the one that verified it.")
    if expected_fingerprint is not None and normal_fingerprint(expected_fingerprint)!=fingerprint:raise VerifyError("KEY MISMATCH: the public key has fingerprint "+fingerprint+", not the one you expected.")
    return manifest,fingerprint
def safe_path(folder,name):
    text=str(name or "")
    if not text or "\\" in text or ":" in text or text.startswith("/") or any(not character.isprintable() for character in text):return None
    parts=text.split("/")
    if any(part in ("",".","..") for part in parts):return None
    base=os.path.realpath(folder)
    walked=base
    for part in parts:
        walked=os.path.join(walked,part)
        if os.path.islink(walked):return None
    if os.path.commonpath([base,os.path.realpath(walked)])!=base:return None
    return walked
def listed_files(manifest):
    listed=[]
    for entry in manifest.get("files") if isinstance(manifest.get("files"),list) else []:
        if isinstance(entry,dict):listed.append((str(entry.get("name") or ""),str(entry.get("sha256") or "").lower()))
    for entry in manifest.get("evidence") if isinstance(manifest.get("evidence"),list) else []:
        if isinstance(entry,dict) and entry.get("file"):listed.append((str(entry.get("file")),str(entry.get("sha256") or "").lower()))
    return listed
def check_files(manifest,folder):
    results=[];seen=set()
    for name,sha256 in listed_files(manifest):
        path=safe_path(folder,name)
        if path is None:state="UNSAFE"
        elif not os.path.isfile(path):state="MISSING"
        else:
            seen.add(os.path.normcase(path))
            try:state="OK" if file_sha256(path)==sha256 else "CHANGED"
            except OSError:state="MISSING"
        results.append((state,name))
    base=os.path.realpath(folder)
    for root,folders,names in os.walk(base,followlinks=False):
        for name in sorted(names):
            path=os.path.join(root,name)
            relative=os.path.relpath(path,base).replace(os.sep,"/")
            if root==base and name in CONTROL_NAMES:continue
            if os.path.normcase(path) not in seen:results.append(("EXTRA",relative))
    return results
def unlisted_evidence(manifest):return sum(1 for entry in manifest.get("evidence") if isinstance(entry,dict) and not entry.get("file")) if isinstance(manifest.get("evidence"),list) else 0
def verify(folder,public_key_path=None,expected_fingerprint=None):
    manifest,fingerprint=check_signature(folder,public_key_path,expected_fingerprint)
    return manifest,fingerprint,check_files(manifest,folder)
def main(arguments=None):
    parser=argparse.ArgumentParser(description="Check a LOYA NG evidence manifest: the Ed25519 signature and the SHA-256 of every listed file. Files are only read, never opened by another program or run. Exit codes: 0 nothing was changed and the key is checked, 1 a problem was found, 2 not a folder, 3 the files match but the key is not checked (UNVERIFIED KEY).")
    parser.add_argument("folder",nargs="?",default=".",help="the folder with manifest.json, manifest.sig and the delivered files")
    parser.add_argument("--public-key",help="a public_key.pem you got from the tester over another channel (default: the one in the folder)")
    parser.add_argument("--fingerprint",help="the key fingerprint the tester gave you; the check fails when the key differs")
    options=parser.parse_args(arguments)
    if not os.path.isdir(options.folder):
        print("Error: "+printable(options.folder)+" is not a folder.",file=sys.stderr)
        return 2
    try:manifest,fingerprint,results=verify(options.folder,options.public_key,options.fingerprint)
    except VerifyError as error:
        print("FAILED: "+str(error),file=sys.stderr)
        return 1
    tool=manifest.get("tool") if isinstance(manifest.get("tool"),dict) else {}
    outside_key=bool(options.public_key) and os.path.realpath(options.public_key)!=os.path.realpath(os.path.join(options.folder,PUBLIC_KEY_NAME))
    trusted=bool(options.fingerprint) or outside_key
    print("Signature OK")
    print("")
    print("KEY FINGERPRINT: "+fingerprint)
    print("                 "+" ".join(fingerprint[index:index+8] for index in range(0,len(fingerprint),8)))
    if options.fingerprint:print("The key matches the fingerprint you gave.")
    elif outside_key:print("The signature was checked with the public key you gave.")
    else:print("UNVERIFIED KEY: the key came in the same folder as the files. Anyone who changed the files could have swapped the key and signed again. Compare the fingerprint above with the one the tester gave you over another channel, then run again with --fingerprint.")
    print("")
    print("Created at: "+printable(manifest.get("created_at"))+" by "+printable(tool.get("name"))+" "+printable(tool.get("version")))
    for state,name in results:print(state.ljust(8)+printable(name))
    counts={state:sum(1 for found,_name in results if found==state) for state in ("OK","CHANGED","MISSING","EXTRA","UNSAFE")}
    print("Files: "+", ".join(str(counts[state])+" "+state for state in counts))
    listed_only=unlisted_evidence(manifest)
    if listed_only:print("Evidence items listed by hash only (not delivered as files): "+str(listed_only))
    problems=counts["CHANGED"]+counts["MISSING"]+counts["EXTRA"]+counts["UNSAFE"]
    if problems:
        print("RESULT: "+str(problems)+" problem(s) found")
        return 1
    if not trusted:
        print("RESULT: UNVERIFIED KEY: the files match the manifest, but the key is not checked. Run again with --fingerprint.")
        return UNVERIFIED_EXIT
    print("RESULT: nothing was changed")
    return 0
if __name__=="__main__":
    sys.exit(main())
