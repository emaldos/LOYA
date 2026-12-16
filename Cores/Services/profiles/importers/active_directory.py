import base64,binascii,re
from Cores.Services.profiles.importers import bloodhound as _bloodhound
from Cores.Services.profiles.importers import kerberos as _kerberos
from Cores.Services.profiles.importers import metasploit as _metasploit
FORMATS=("bloodhound","metasploit","kerberos")
LABELS={"bloodhound":"BloodHound collection (SharpHound or bloodhound-python zip or JSON)","metasploit":"Metasploit db_export XML","kerberos":"Kerberos tickets and keytabs (.kirbi, .ccache, keytab, Rubeus base64)"}
BINARY_PREFIX="LOYA-BINARY-BASE64 "
BINARY_KINDS=("zip","kirbi","ccache","keytab")
BINARY_FORMATS={"zip":"bloodhound","kirbi":"kerberos","ccache":"kerberos","keytab":"kerberos"}
LOOT_MAX=20000
def binary_kind(raw):
    if not isinstance(raw,(bytes,bytearray)) or len(raw)<4:return ""
    if raw[:4] in (b"PK\x03\x04",b"PK\x05\x06"):return "zip"
    if raw[0]==5 and raw[1] in (3,4):return "ccache"
    if raw[0]==5 and raw[1] in (1,2):return "keytab"
    if raw[0]==0x76 and raw[1]&0x80 and 1<=raw[1]&0x7f<=4:
        count=raw[1]&0x7f
        if len(raw)>=2+count and 2+count+int.from_bytes(raw[2:2+count],"big")==len(raw):return "kirbi"
    if raw[0]==0x76 and raw[1]<0x80 and 2+raw[1]==len(raw):return "kirbi"
    return ""
def binary_text(raw,limit):
    kind=binary_kind(raw)
    if not kind:return None
    if len(raw)>limit:raise ValueError("The %s file is larger than %.1f MB."%("zip" if kind=="zip" else "Kerberos",limit/(1024*1024)))
    return BINARY_PREFIX+kind+"\n"+base64.b64encode(bytes(raw)).decode("ascii")
def unpack(text):
    text=str(text or "")
    if not text.startswith(BINARY_PREFIX):return None
    head,_newline,body=text.partition("\n")
    kind=head[len(BINARY_PREFIX):].strip()
    if kind not in BINARY_KINDS:raise ValueError("LOYA does not read this kind of binary file.")
    try:raw=base64.b64decode("".join(body.split()),validate=True)
    except (binascii.Error,ValueError):raise ValueError("The binary file could not be decoded.") from None
    if binary_kind(raw)!=kind:raise ValueError("The %s file is damaged."%kind)
    return kind,raw
_META_RX=re.compile(r"\"meta\"\s*:\s*\{[^{}]{0,400}\"type\"\s*:\s*\"(?:users|groups|computers|domains|gpos|ous|containers)\"",re.I)
def detect(head,text):
    if text.startswith(BINARY_PREFIX):
        kind=text[len(BINARY_PREFIX):len(BINARY_PREFIX)+12].split("\n",1)[0].strip()
        if kind in BINARY_FORMATS:return BINARY_FORMATS[kind]
        raise ValueError("LOYA does not read this kind of binary file.")
    stripped=head.lstrip("\ufeff \t\r\n")
    if stripped.startswith("<") and _metasploit.looks_like(stripped):return "metasploit"
    if stripped.startswith("{") and (("\"Properties\"" in stripped and ("\"ObjectIdentifier\"" in stripped or "\"Aces\"" in stripped)) or _META_RX.search(stripped) or _META_RX.search(text[-4000:])):return "bloodhound"
    if _kerberos.looks_like_text(head):return "kerberos"
    return ""
def parse(fmt,text,collector,options=None):
    if fmt=="bloodhound":return _bloodhound.parse(text,collector,options,unpack)
    if fmt=="kerberos":return _kerberos.parse(text,collector,options,unpack)
    if unpack(text) is not None:raise ValueError("This is a binary file, not a Metasploit XML export.")
    return _metasploit.parse(text,collector,options)
PARSERS={fmt:fmt for fmt in FORMATS}
def without_secrets(items):return [dict(item,secret="[removed]" if item.get("secret") else "") for item in items or [] if isinstance(item,dict)]
def store_loot(items,target_id,workspace_id,import_id="",source=""):
    items=[item for item in items or [] if isinstance(item,dict)][:LOOT_MAX]
    if not items or not target_id:return {"added":0,"duplicates":0,"ids":[]}
    from Cores.Services import loot_service as _loot
    result=_loot.add_bulk(items,target_id,source,workspace_id,import_id)
    return {"added":result.get("added",0),"duplicates":result.get("duplicates",0),"invalid":result.get("invalid",0),"ids":[loot_id for loot_id in result.get("ids") or [] if loot_id is not None]}
