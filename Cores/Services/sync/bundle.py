import json,re,struct,zlib
from datetime import datetime,timezone
from Cores.Services.sync import crypto as _crypto
MAGIC=b"LOYASYN1"
ROSTER_MAGIC=b"LOYAROS1"
FORMAT="loya-sync-bundle"
ROSTER_FORMAT="loya-sync-roster"
VERSION=1
BUNDLE_MAX=50*1024*1024
PLAIN_MAX=200*1024*1024
HEADER_MAX=4096
RECORDS_MAX=20000
ROSTER_MAX=1024*1024
DEVICES_MAX=64
LABEL_MAX=80
SEEN_MAX=8
OPS=("upsert","delete")
SPACE_PATTERN=re.compile(r"^sp_[0-9a-f]{20}$")
DEVICE_PATTERN=re.compile(r"^dv_[0-9a-f]{20}$")
KIND_PATTERN=re.compile(r"^[a-z_]{1,40}$")
HASH_PATTERN=re.compile(r"^(?:[0-9a-f]{64})?$")
_LENGTH=struct.Struct(">I")
class BundleError(ValueError):pass
class BundleTooLarge(BundleError):pass
def now():return datetime.now(timezone.utc).isoformat()
def header_fields(space_uid,epoch,device_id,sequence,created_at=""):return {"format":FORMAT,"version":VERSION,"space":str(space_uid),"epoch":int(epoch),"device":str(device_id),"seq":int(sequence),"created_at":created_at or now()}
def _signed_part(header_bytes,sealed):return MAGIC+_LENGTH.pack(len(header_bytes))+header_bytes+sealed
def build(header,records,space_key,device_private):
    if len(records)>RECORDS_MAX:raise BundleTooLarge(f"A bundle holds up to {RECORDS_MAX} changes.")
    header_bytes=_crypto.canonical(header)
    if len(header_bytes)>HEADER_MAX:raise BundleError("The bundle header is too large.")
    plain=_crypto.canonical({"records":records})
    if len(plain)>PLAIN_MAX:raise BundleTooLarge("The changes are too large for one bundle.")
    sealed=_crypto.seal(space_key,_crypto.INFO_BUNDLE,zlib.compress(plain,6),header_bytes)
    signature=_crypto.sign(device_private,_signed_part(header_bytes,sealed))
    blob=MAGIC+_LENGTH.pack(len(header_bytes))+header_bytes+signature+sealed
    if len(blob)>BUNDLE_MAX:raise BundleTooLarge("The bundle would pass 50 MB.")
    return blob
def _split(blob):
    blob=bytes(blob)
    if len(blob)>BUNDLE_MAX:raise BundleTooLarge("The bundle is larger than 50 MB.")
    if len(blob)<len(MAGIC)+_LENGTH.size or blob[:len(MAGIC)]!=MAGIC:raise BundleError("This is not a LOYA sync bundle.")
    start=len(MAGIC)+_LENGTH.size
    (size,)=_LENGTH.unpack(blob[len(MAGIC):start])
    if not 0<size<=HEADER_MAX or len(blob)<start+size+_crypto.SIGNATURE_LENGTH+_crypto.NONCE_LENGTH+_crypto.TAG_LENGTH:raise BundleError("The bundle is cut short.")
    header=blob[start:start+size]
    signature=blob[start+size:start+size+_crypto.SIGNATURE_LENGTH]
    sealed=blob[start+size+_crypto.SIGNATURE_LENGTH:]
    return header,signature,sealed
def _inflate(body):
    inflater=zlib.decompressobj()
    try:plain=inflater.decompress(body,PLAIN_MAX+1)
    except zlib.error:raise BundleError("The bundle body is damaged.") from None
    if len(plain)>PLAIN_MAX or inflater.unconsumed_tail:raise BundleTooLarge("The bundle unpacks to more than the limit.")
    return plain
def _hash(value):
    text=str(value or "")
    if not HASH_PATTERN.match(text):raise BundleError("A change in the bundle has an invalid hash.")
    return text
def validate_records(items):
    if not isinstance(items,list):raise BundleError("The bundle has no change list.")
    if len(items)>RECORDS_MAX:raise BundleTooLarge(f"A bundle holds up to {RECORDS_MAX} changes.")
    out=[]
    for item in items:
        if not isinstance(item,dict):raise BundleError("A change in the bundle is not an object.")
        kind=str(item.get("kind") or "");uid=str(item.get("uid") or "");op=str(item.get("op") or "")
        if not KIND_PATTERN.match(kind) or not uid or len(uid)>200 or op not in OPS:raise BundleError("A change in the bundle is malformed.")
        data=item.get("data")
        if op=="upsert" and not isinstance(data,dict):raise BundleError("A change in the bundle has no data.")
        seen=item.get("seen") if isinstance(item.get("seen"),list) else []
        out.append({"kind":kind,"uid":uid,"op":op,"hash":_hash(item.get("hash")),"base_hash":_hash(item.get("base_hash")),"seen":[_hash(value) for value in seen[:SEEN_MAX] if value],"data":data if op=="upsert" else None})
    return out
def open_bundle(blob,expected,keys,public_key):
    header,signature,sealed=_split(blob)
    _crypto.verify(public_key,_signed_part(header,sealed),signature)
    body=None;used=None
    for epoch,key in sorted((keys or {}).items(),reverse=True):
        try:body=_crypto.open_sealed(key,_crypto.INFO_BUNDLE,sealed,header)
        except _crypto.Tampered:continue
        used=int(epoch);break
    if body is None:raise _crypto.Tampered("The bundle cannot be opened with the team key.")
    try:fields=json.loads(header.decode("utf-8"))
    except ValueError:raise BundleError("The bundle header is damaged.") from None
    if not isinstance(fields,dict) or fields.get("format")!=FORMAT:raise BundleError("This is not a LOYA sync bundle.")
    if not isinstance(fields.get("version"),int) or fields["version"]>VERSION:raise BundleError("The bundle was made by a newer version of LOYA NG.")
    for name in ("space","device","seq"):
        if fields.get(name)!=expected.get(name):raise BundleError(f"The bundle {name} does not match its place in the sync folder.")
    if fields.get("epoch")!=used:raise BundleError("The bundle epoch does not match its key.")
    plain=_inflate(body)
    try:data=json.loads(plain.decode("utf-8"))
    except (ValueError,UnicodeDecodeError):raise BundleError("The bundle body is not valid JSON.") from None
    if not isinstance(data,dict):raise BundleError("The bundle body is not an object.")
    return fields,validate_records(data.get("records"))
def _roster_aad(space_uid,epoch):return ("%s|%s|%d"%(ROSTER_FORMAT,space_uid,int(epoch))).encode("utf-8")
def seal_roster(roster,space_key):
    data=_crypto.canonical(roster)
    if len(data)>ROSTER_MAX:raise BundleTooLarge("The device list is too large.")
    return ROSTER_MAGIC+_crypto.seal(space_key,_crypto.INFO_ROSTER,data,_roster_aad(roster["space"],roster["epoch"]))
def open_roster(blob,space_uid,epoch,space_key):
    blob=bytes(blob)
    if len(blob)>ROSTER_MAX+64 or blob[:len(ROSTER_MAGIC)]!=ROSTER_MAGIC:raise BundleError("This is not a LOYA sync device list.")
    plain=_crypto.open_sealed(space_key,_crypto.INFO_ROSTER,blob[len(ROSTER_MAGIC):],_roster_aad(space_uid,epoch))
    try:data=json.loads(plain.decode("utf-8"))
    except (ValueError,UnicodeDecodeError):raise BundleError("The device list is damaged.") from None
    if not isinstance(data,dict) or data.get("format")!=ROSTER_FORMAT or data.get("space")!=space_uid or data.get("epoch")!=int(epoch):raise BundleError("The device list belongs to another space.")
    return clean_roster(data)
def _device(item):
    if not isinstance(item,dict):return None
    device=str(item.get("device") or "")
    if not DEVICE_PATTERN.match(device):return None
    try:_crypto.unb64(item.get("public_key"),_crypto.PUBLIC_KEY_LENGTH)
    except _crypto.SyncCryptoError:return None
    return {"device":device,"label":" ".join(str(item.get("label") or "").split())[:LABEL_MAX],"public_key":str(item.get("public_key")),"added_at":str(item.get("added_at") or "")[:40],"updated_at":str(item.get("updated_at") or "")[:40],"revoked":bool(item.get("revoked")),"revoked_at":str(item.get("revoked_at") or "")[:40]}
def clean_roster(data):
    devices=[]
    for item in data.get("devices") or []:
        device=_device(item)
        if device and not any(other["device"]==device["device"] for other in devices):devices.append(device)
    project_uid=str(data.get("project_uid") or "")[:40]
    return {"format":ROSTER_FORMAT,"space":str(data.get("space") or ""),"epoch":int(data.get("epoch") or 1),"project_uid":project_uid,"devices":devices[:DEVICES_MAX],"updated_at":str(data.get("updated_at") or "")[:40]}
def new_roster(space_uid,epoch,project_uid,devices=None):return {"format":ROSTER_FORMAT,"space":space_uid,"epoch":int(epoch),"project_uid":project_uid,"devices":list(devices or []),"updated_at":now()}
def merge_rosters(rosters):
    merged=None
    for roster in rosters:
        if merged is None:
            merged=clean_roster(dict(roster));continue
        if not merged["project_uid"]:merged["project_uid"]=roster["project_uid"]
        for device in roster["devices"]:
            found=next((item for item in merged["devices"] if item["device"]==device["device"]),None)
            if found is None:
                if len(merged["devices"])<DEVICES_MAX:merged["devices"].append(dict(device))
                continue
            if found["public_key"]!=device["public_key"]:
                found["revoked"]=True;found["revoked_at"]=found["revoked_at"] or now();continue
            if device["updated_at"]>found["updated_at"]:found["label"]=device["label"];found["updated_at"]=device["updated_at"]
            if device["revoked"] and not found["revoked"]:found["revoked"]=True;found["revoked_at"]=device["revoked_at"] or now()
        if roster["updated_at"]>merged["updated_at"]:merged["updated_at"]=roster["updated_at"]
    return merged
