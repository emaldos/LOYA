import base64,hashlib,io,os,re
from Cores.Services.teamchat import messages as _messages
from Cores.Services.teamchat import store as _store
NAME_MAX=200
MIME_MAX=40
PREVIEW_MAX_BYTES=20*1024*1024
PREVIEW_EDGE=1600
PREVIEW_TYPES=("image/png","image/jpeg","image/gif","image/webp")
DATA_URL_PREFIX="data:image/png;base64,"
SHA_RX=re.compile(r"^[0-9a-f]{64}$")
EXECUTABLE_EXTENSIONS=("exe","dll","msi","ps1","bat","cmd","vbs","js","sh","elf","com","scr","jar","psm1","lnk","hta","wsf","so","dylib","app","apk","bin","run")
EXTENSIONS={"image/png":("png",),"image/jpeg":("jpg","jpeg"),"image/gif":("gif",),"image/webp":("webp",),"application/pdf":("pdf",),"application/zip":("zip","docx","xlsx","pptx","jar","apk","odt"),"application/gzip":("gz","tgz"),"text/plain":(),"application/x-msdownload":("exe","dll","sys","scr","com"),"application/x-elf":("elf","so","bin","run")}
TYPE_LABELS={"image/png":"PNG","image/jpeg":"JPEG","image/gif":"GIF","image/webp":"WebP","application/pdf":"PDF","application/zip":"ZIP","application/gzip":"gzip","text/plain":"Text","application/x-msdownload":"Executable","application/x-elf":"Executable","application/octet-stream":"Binary"}
STATES_IN=("offered","refused","receiving","done","failed","cancelled","declined")
STATES_OUT=("offered","sending","done","cancelled","failed")
class FileError(ValueError):pass
def clean_name(value):
    name=os.path.basename(str(value if value is not None else "").replace("\\","/")).replace("\x00","")
    name="".join(char for char in name if char.isprintable() and char not in '<>:"|?*').strip(" .")
    return name[:NAME_MAX] or "file"
def extension(name):
    _stem,dot,ext=str(name).rpartition(".")
    return ext.lower() if dot else ""
def sniff(head):
    head=bytes(head or b"")
    if head.startswith(b"\x89PNG\r\n\x1a\n"):return "image/png"
    if head.startswith(b"\xff\xd8\xff"):return "image/jpeg"
    if head.startswith((b"GIF87a",b"GIF89a")):return "image/gif"
    if head[:4]==b"RIFF" and head[8:12]==b"WEBP":return "image/webp"
    if head.startswith(b"%PDF-"):return "application/pdf"
    if head.startswith((b"PK\x03\x04",b"PK\x05\x06",b"PK\x07\x08")):return "application/zip"
    if head.startswith(b"\x1f\x8b"):return "application/gzip"
    if head.startswith(b"MZ"):return "application/x-msdownload"
    if head.startswith(b"\x7fELF"):return "application/x-elf"
    sample=head[:4096]
    for cut in range(4 if len(head)>4096 else 1):
        try:
            text=sample[:len(sample)-cut].decode("utf-8")
            return "application/octet-stream" if "\x00" in text else "text/plain"
        except UnicodeDecodeError:continue
    return "application/octet-stream"
def executable(name,mime):return mime in ("application/x-msdownload","application/x-elf") or extension(name) in EXECUTABLE_EXTENSIONS
def type_warning(name,mime):
    ext=extension(name)
    if executable(name,mime):return "Executable: LOYA never opens or runs it."
    if mime=="text/plain" or mime=="application/octet-stream":
        known=[item for values in EXTENSIONS.values() for item in values]
        return f"The name ends in .{ext} but the content does not look like that type." if ext in known and ext not in ("bin","run") else ""
    if ext and ext not in EXTENSIONS.get(mime,()):return f"The name ends in .{ext} but the content looks like {TYPE_LABELS.get(mime,'another type')}."
    return ""
def max_bytes(settings):
    try:megabytes=int(settings.get("file_max_mb") or _messages.limit("FILE_DEFAULT_MB"))
    except (TypeError,ValueError):megabytes=_messages.limit("FILE_DEFAULT_MB")
    return max(1,min(megabytes,_messages.limit("FILE_MAX_MB")))*1024*1024
def read_outgoing(path,settings):
    try:size=os.path.getsize(path)
    except OSError:raise FileError("The file could not be read.") from None
    if size<=0:raise FileError("The file is empty.")
    cap=max_bytes(settings)
    if size>cap:raise FileError(f"The file is larger than {cap//(1024*1024)} MB.")
    chunk_size=_messages.limit("CHUNK_BYTES")
    digest=hashlib.sha256();parts=[];total=0
    try:
        with open(path,"rb") as handle:
            while True:
                data=handle.read(chunk_size)
                if not data:break
                total+=len(data)
                if total>cap:raise FileError(f"The file is larger than {cap//(1024*1024)} MB.")
                digest.update(data);parts.append(data)
    except OSError:raise FileError("The file could not be read.") from None
    return {"name":clean_name(path),"size":total,"sha256":digest.hexdigest(),"mime":sniff(parts[0] if parts else b""),"chunk_size":chunk_size,"chunks":parts}
def offer_body(uid,room_uid,info,sent_at):return {"uid":uid,"room":room_uid,"name":info["name"],"size":info["size"],"sha256":info["sha256"],"mime":info["mime"],"sent_at":sent_at}
def check_offer(data):
    uid=_messages.uid_field(data,"uid")
    room=_messages.text_field(data,"room",64)
    name=clean_name(_messages.text_field(data,"name",NAME_MAX*2))
    size=_messages.int_field(data,"size",1,_messages.limit("FILE_MAX_MB")*1024*1024)
    sha256=_messages.text_field(data,"sha256",64)
    if not SHA_RX.match(sha256):raise _messages.Malformed("sha256")
    mime=_messages.text_field(data,"mime",MIME_MAX,False)
    sent_at=_messages.text_field(data,"sent_at",40,False) or _store.now()
    return {"uid":uid,"room":room,"name":name,"size":size,"sha256":sha256,"mime":mime if mime in TYPE_LABELS else "application/octet-stream","sent_at":sent_at}
def chunks_total(size,chunk_size):return max(1,(int(size)+int(chunk_size)-1)//int(chunk_size))
def check_request(data):return {"uid":_messages.uid_field(data,"uid"),"from":_messages.int_field(data,"from",0,1<<31)}
def verify_complete(cur,record):
    digest=hashlib.sha256();total=0
    for data in _store.chunks(cur,record["uid"]):
        digest.update(data);total+=len(data)
    return total==int(record["size"]) and digest.hexdigest()==record["sha256"]
def assembled(cur,uid):return b"".join(_store.chunks(cur,uid))
def preview_data_url(data,mime):
    if mime not in PREVIEW_TYPES or len(data)>PREVIEW_MAX_BYTES:return ""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as probe:probe.verify()
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in ("PNG","JPEG","GIF","WEBP"):return ""
            image.seek(0)
            frame=image.convert("RGBA")
        frame.thumbnail((PREVIEW_EDGE,PREVIEW_EDGE))
        out=io.BytesIO()
        frame.save(out,format="PNG")
    except Exception:return ""
    return DATA_URL_PREFIX+base64.b64encode(out.getvalue()).decode("ascii")
def prune_storage(cur):
    cap=_messages.limit("FILE_STORE_BYTES")
    removed=[]
    if _store.stored_file_bytes(cur)<=cap:return removed
    for record in _store.files_by_state(cur,"in","done")+_store.files_by_state(cur,"out","done"):
        _store.delete_chunks(cur,record["uid"])
        _store.update_file(cur,record["uid"],state="pruned")
        removed.append(record["uid"])
        if _store.stored_file_bytes(cur)<=cap:break
    return removed
def view(record):
    item=dict(record)
    item["type_label"]=TYPE_LABELS.get(record["mime"],"Binary")
    item["executable"]=executable(record["name"],record["mime"])
    item["warning"]=type_warning(record["name"],record["mime"])
    item["sniffed"]=item["type_label"]
    item["extension_mismatch"]=bool(item["warning"]) and not item["executable"]
    item["previewable"]=record["mime"] in PREVIEW_TYPES and int(record["size"])<=PREVIEW_MAX_BYTES and record["state"]=="done"
    return item
