import hashlib,os
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
READ_CHUNK=1024*1024
def resolve(staging_root,relative_path):
    if not _layout.is_safe_relative_path(relative_path):raise ValueError("The dataset path is not a safe package path, so it was not written.")
    root=os.path.realpath(staging_root)
    full=os.path.join(root,*str(relative_path).split("/"))
    parent=os.path.dirname(full)
    os.makedirs(parent,exist_ok=True)
    if os.path.commonpath([root,os.path.realpath(parent)])!=root:raise ValueError("The dataset path leaves the package folder, so it was not written.")
    return full
def file_sha256(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(READ_CHUNK),b""):digest.update(chunk)
    return digest.hexdigest()
def json_value(payload):
    try:return _models.canonical(payload)
    except (TypeError,ValueError):raise ValueError("A dataset row holds values JSON cannot store, so it was not written.")
def text_value(payload):
    if not isinstance(payload,str):raise ValueError("A Markdown or text row must be text.")
    try:payload.encode("utf-8")
    except UnicodeEncodeError:raise ValueError("A text row is not valid UTF-8, so it was not written.")
    return _models.normalize_text(payload)
class FileHandle:
    def __init__(self,staging_root,relative_path,file_format,open_stream=True):
        self.relative_path=relative_path
        self.file_format=file_format
        self.full_path=resolve(staging_root,relative_path)
        self.hasher=hashlib.sha256()
        self.size=0
        self.rows=0
        self.state={}
        self.closed=False
        self.stream=open(self.full_path,"xb") if open_stream else None
    def emit(self,data):
        if self.stream is None:self.resume()
        self.stream.write(data)
        self.hasher.update(data)
        self.size+=len(data)
    def suspend(self):
        if self.stream is not None:
            self.stream.close()
            self.stream=None
    def resume(self):
        if self.closed:raise ValueError("This dataset file is already closed.")
        if self.stream is None:self.stream=open(self.full_path,"ab")
    def finish(self):
        if self.stream is not None:
            self.stream.flush()
            os.fsync(self.stream.fileno())
            self.stream.close()
            self.stream=None
        self.closed=True
    def discard(self):
        try:
            if self.stream is not None:self.stream.close()
        except OSError:pass
        inner=self.state.get("writer")
        if inner is not None and hasattr(inner,"close"):
            try:inner.close()
            except Exception:pass
        self.state.clear()
        self.stream=None
        self.closed=True
    def entry(self,sha256=None,size=None):return _contracts.FileEntry(self.relative_path,self.file_format,sha256 or self.hasher.hexdigest(),self.size if size is None else size,self.rows)
class StreamWriter(_contracts.Writer):
    file_format=""
    suspendable=True
    def open(self,staging_root,relative_path):
        if not str(relative_path).endswith(_layout.file_extension(self.file_format)):raise ValueError("The file name does not end with the extension of its format.")
        return FileHandle(staging_root,relative_path,self.file_format)
    def encode(self,handle,payload):raise NotImplementedError
    def tail(self,handle):return b""
    def write(self,handle,payload):
        data=self.encode(handle,payload)
        if data:handle.emit(data)
        handle.rows+=1
    def close(self,handle):
        data=self.tail(handle)
        if data:handle.emit(data)
        handle.finish()
        return handle.entry()
