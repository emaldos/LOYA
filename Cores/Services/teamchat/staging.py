import atexit,base64,binascii,io,os,secrets,shutil,stat,tempfile,threading,time
from Cores.Services.teamchat import files as _files
PNG_MAGIC=b"\x89PNG\r\n\x1a\n"
TOKEN_SECONDS=900
ENTRIES_MAX=32
STAGED_BYTES_MAX=1024*1024*1024
PART_MAX=4*1024*1024
COPY_STEP=1024*1024
FOLDER_TEXT="Folders are not sent. Drop the files inside it."
GONE_TEXT="This file is no longer ready. Drop it again."
UNREADABLE_TEXT="The file could not be read."
class StagingError(ValueError):pass
def megabytes(cap):return max(1,int(cap)//(1024*1024))
def too_big(cap):return StagingError(f"Larger than the {megabytes(cap)} MB file limit.")
def encoded_limit(size):return 4*((int(size)+2)//3)
def decode(b64,cap):
    if not isinstance(b64,str):raise StagingError(UNREADABLE_TEXT)
    if len(b64)>encoded_limit(cap):raise too_big(cap)
    try:data=base64.b64decode(b64,validate=True)
    except (binascii.Error,ValueError):raise StagingError(UNREADABLE_TEXT) from None
    if len(data)>cap:raise too_big(cap)
    return data
def check_png(data):
    if not isinstance(data,(bytes,bytearray)) or not bytes(data).startswith(PNG_MAGIC):raise StagingError("Only PNG images can be pasted.")
    try:
        from PIL import Image
        with Image.open(io.BytesIO(bytes(data))) as probe:
            if probe.format!="PNG":raise ValueError("format")
            probe.verify()
    except Exception:raise StagingError("The pasted image is not a valid PNG.") from None
def paste_name(moment=None):return time.strftime("Screenshot %Y-%m-%d %H-%M-%S.png",time.localtime(moment))
class Staging:
    def __init__(self,root=None):
        self.lock=threading.Lock()
        self.base=root
        self.entries={}
    def folder(self):
        if self.base and os.path.isdir(self.base):return self.base
        self.base=tempfile.mkdtemp(prefix="loya_chat_")
        atexit.register(shutil.rmtree,self.base,True)
        return self.base
    def drop_locked(self,token):
        entry=self.entries.pop(token,None)
        if entry:shutil.rmtree(os.path.dirname(entry["path"]),True)
        return entry
    def expire_locked(self):
        moment=time.monotonic()
        for token in [token for token,entry in self.entries.items() if moment-entry["at"]>TOKEN_SECONDS]:self.drop_locked(token)
    def new_locked(self,room_uid,name,declared):
        self.expire_locked()
        if len(self.entries)>=ENTRIES_MAX or sum(entry["declared"] for entry in self.entries.values())+int(declared)>STAGED_BYTES_MAX:raise StagingError("Too many files are waiting. Send or cancel them first.")
        token=secrets.token_urlsafe(24)
        holder=os.path.join(self.folder(),secrets.token_hex(12))
        os.mkdir(holder,0o700)
        path=os.path.join(holder,_files.clean_name(name))
        with open(path,"xb"):pass
        entry={"token":token,"room":room_uid,"name":os.path.basename(path),"path":path,"declared":int(declared),"written":0,"size":0,"mime":"","state":"writing","at":time.monotonic()}
        self.entries[token]=entry
        return entry
    def finish_locked(self,entry):
        with open(entry["path"],"rb") as handle:head=handle.read(4096)
        entry["mime"]=_files.sniff(head)
        entry["size"]=entry["written"]
        entry["state"]="ready"
        entry["at"]=time.monotonic()
        return dict(entry)
    def view(self,entry):
        mime=entry["mime"];name=entry["name"];preview=""
        if mime in _files.PREVIEW_TYPES and entry["size"]<=_files.PREVIEW_MAX_BYTES:
            try:
                with open(entry["path"],"rb") as handle:preview=_files.preview_data_url(handle.read(),mime)
            except OSError:preview=""
        return {"token":entry["token"],"name":name,"size":entry["size"],"mime":mime,"type_label":_files.TYPE_LABELS.get(mime,"Binary"),"executable":_files.executable(name,mime),"warning":_files.type_warning(name,mime),"preview":preview}
    def open(self,room_uid,name,size,cap):
        try:declared=int(size)
        except (TypeError,ValueError):raise StagingError(UNREADABLE_TEXT) from None
        if declared<=0:raise StagingError("The file is empty.")
        if declared>cap:raise too_big(cap)
        with self.lock:
            entry=self.new_locked(room_uid,name,declared)
            return {"token":entry["token"],"name":entry["name"]}
    def write(self,token,b64):
        with self.lock:
            entry=self.entries.get(token) if isinstance(token,str) else None
            if not entry or entry["state"]!="writing":raise StagingError(GONE_TEXT)
            try:data=decode(b64,min(PART_MAX,entry["declared"]-entry["written"]))
            except StagingError:
                self.drop_locked(token)
                raise StagingError("The file changed while it was read. Drop it again.") from None
            if not data:return {"written":entry["written"]}
            with open(entry["path"],"ab") as handle:handle.write(data)
            entry["written"]+=len(data)
            entry["at"]=time.monotonic()
            return {"written":entry["written"]}
    def close(self,token):
        with self.lock:
            entry=self.entries.get(token) if isinstance(token,str) else None
            if not entry or entry["state"]!="writing":raise StagingError(GONE_TEXT)
            if entry["written"]!=entry["declared"]:
                self.drop_locked(token)
                raise StagingError("The file was not read completely. Drop it again.")
            ready=self.finish_locked(entry)
        return self.view(ready)
    def stage_bytes(self,room_uid,name,data,cap):
        if not data:raise StagingError("The file is empty.")
        if len(data)>cap:raise too_big(cap)
        with self.lock:
            entry=self.new_locked(room_uid,name,len(data))
            with open(entry["path"],"wb") as handle:handle.write(data)
            entry["written"]=len(data)
            ready=self.finish_locked(entry)
        return self.view(ready)
    def stage_path(self,room_uid,path,cap):
        path=os.fsdecode(path) if isinstance(path,(bytes,os.PathLike)) else str(path or "")
        if os.path.isdir(path):raise StagingError(FOLDER_TEXT)
        try:info=os.stat(path)
        except OSError:raise StagingError(UNREADABLE_TEXT) from None
        if not stat.S_ISREG(info.st_mode):raise StagingError("Only regular files can be sent.")
        if info.st_size<=0:raise StagingError("The file is empty.")
        if info.st_size>cap:raise too_big(cap)
        with self.lock:entry=self.new_locked(room_uid,os.path.basename(path),info.st_size)
        total=0
        try:
            with open(path,"rb") as source,open(entry["path"],"wb") as target:
                while True:
                    data=source.read(COPY_STEP)
                    if not data:break
                    total+=len(data)
                    if total>cap:raise too_big(cap)
                    target.write(data)
        except (OSError,StagingError) as error:
            with self.lock:self.drop_locked(entry["token"])
            raise error if isinstance(error,StagingError) else StagingError(UNREADABLE_TEXT) from None
        with self.lock:
            if entry["token"] not in self.entries:raise StagingError(GONE_TEXT)
            if total<=0:
                self.drop_locked(entry["token"])
                raise StagingError("The file is empty.")
            entry["written"]=total
            ready=self.finish_locked(entry)
        return self.view(ready)
    def take(self,token,room_uid):
        with self.lock:
            self.expire_locked()
            entry=self.entries.get(token) if isinstance(token,str) else None
            if not entry or entry["state"]!="ready":raise StagingError(GONE_TEXT)
            self.entries.pop(token,None)
        if entry["room"]!=room_uid:
            self.release(entry)
            raise StagingError(GONE_TEXT)
        real=os.path.realpath(entry["path"]);root=os.path.realpath(self.folder())
        if os.path.commonpath([real,root])!=root or real==root or not os.path.isfile(real):
            self.release(entry)
            raise StagingError(GONE_TEXT)
        return entry
    def release(self,entry):shutil.rmtree(os.path.dirname(entry["path"]),True)
    def discard(self,tokens):
        removed=0
        with self.lock:
            for token in tokens if isinstance(tokens,list) else [tokens]:
                if isinstance(token,str) and self.drop_locked(token):removed+=1
        return removed
    def clear(self):
        with self.lock:
            for token in list(self.entries):self.drop_locked(token)
    def pending(self):
        with self.lock:return len(self.entries)
