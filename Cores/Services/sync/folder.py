import glob,json,os,re
from Cores import common_db as _common_db
from Cores import crypto_store as _crypto_store
from Cores.Services.sync import bundle as _bundle
ROOT_NAME="loya-sync"
SPACE_FILE="space.json"
ROSTER_FILE="roster.loyasync"
BUNDLES_DIR="bundles"
EXTENSION=".loyasync"
SPACE_FORMAT="loya-sync-space"
SPACE_VERSION=1
SPACE_FILE_MAX=64*1024
ROSTER_FILES_MAX=20
SEQUENCE_PATTERN=re.compile(r"^(\d{10})\.loyasync$")
class FolderError(ValueError):pass
def _inside(child,parent):
    child=os.path.normcase(os.path.realpath(child));parent=os.path.normcase(os.path.realpath(parent))
    return child==parent or child.startswith(parent.rstrip(os.sep)+os.sep)
def validate_base(path):
    text=str(path or "").strip()
    if not text:raise FolderError("Choose the sync folder.")
    if not os.path.isabs(text):raise FolderError("Give the full path of the sync folder.")
    full=os.path.realpath(text)
    if not os.path.isdir(full):raise FolderError("The sync folder does not exist or cannot be reached.")
    if _inside(full,_common_db.data_dir()) or _inside(_common_db.data_dir(),full):raise FolderError("Pick a folder outside the LOYA NG data folder.")
    return full
def base_of(path):
    full=validate_base(path)
    if os.path.basename(full)==ROOT_NAME:return os.path.dirname(full)
    parent=os.path.dirname(full)
    if os.path.basename(parent)==ROOT_NAME and _bundle.SPACE_PATTERN.match(os.path.basename(full)):return os.path.dirname(parent)
    return full
def discover(path):
    base=base_of(path)
    root=os.path.join(base,ROOT_NAME)
    if not os.path.isdir(root):return base,[]
    found=[name for name in sorted(os.listdir(root)) if _bundle.SPACE_PATTERN.match(name) and os.path.isfile(os.path.join(root,name,SPACE_FILE))]
    picked=os.path.basename(os.path.realpath(str(path).strip()))
    if picked in found:found=[picked]
    return base,found
class Folder:
    def __init__(self,base,space_uid):
        if not _bundle.SPACE_PATTERN.match(str(space_uid or "")):raise FolderError("Invalid sync space id.")
        self.base=str(base)
        self.space_uid=space_uid
        self.space_dir=os.path.join(self.base,ROOT_NAME,space_uid)
    def reachable(self):return os.path.isdir(self.base)
    def ensure(self):
        if not self.reachable():raise FolderError("The sync folder cannot be reached. Connect the share or drive and try again.")
        os.makedirs(os.path.join(self.space_dir,BUNDLES_DIR),exist_ok=True)
    def relative_space_dir(self):return os.path.join(ROOT_NAME,self.space_uid)
    def _write(self,path,data):
        with _crypto_store.atomic_write(path) as handle:handle.write(data)
    def _read(self,path,limit):
        try:size=os.path.getsize(path)
        except OSError:raise FolderError("A sync file cannot be read.") from None
        if size>limit:raise _bundle.BundleTooLarge("A sync file is larger than the limit.")
        with open(path,"rb") as handle:return handle.read(limit+1)
    def read_space(self):
        path=os.path.join(self.space_dir,SPACE_FILE)
        if not os.path.isfile(path):raise FolderError("This folder holds no LOYA sync space.")
        try:data=json.loads(self._read(path,SPACE_FILE_MAX).decode("utf-8"))
        except (ValueError,UnicodeDecodeError):raise FolderError("The space file of the sync folder is damaged.") from None
        if not isinstance(data,dict) or data.get("format")!=SPACE_FORMAT or data.get("space")!=self.space_uid:raise FolderError("The space file of the sync folder is not valid.")
        if not isinstance(data.get("version"),int) or data["version"]>SPACE_VERSION:raise FolderError("The sync space was made by a newer version of LOYA NG.")
        if not isinstance(data.get("epoch"),int) or data["epoch"]<1 or not isinstance(data.get("kdf"),dict):raise FolderError("The space file of the sync folder is not valid.")
        return data
    def write_space(self,epoch,kdf,check):
        self.ensure()
        document={"format":SPACE_FORMAT,"version":SPACE_VERSION,"space":self.space_uid,"epoch":int(epoch),"kdf":kdf,"check":check}
        self._write(os.path.join(self.space_dir,SPACE_FILE),(json.dumps(document,indent=2,sort_keys=True)+"\n").encode("utf-8"))
    def roster_files(self):
        if not os.path.isdir(self.space_dir):return []
        main=os.path.join(self.space_dir,ROSTER_FILE)
        others=sorted(path for path in glob.glob(os.path.join(glob.escape(self.space_dir),"roster*"+EXTENSION)) if os.path.normcase(path)!=os.path.normcase(main))
        return ([main] if os.path.isfile(main) else [])+others[:ROSTER_FILES_MAX]
    def read_roster_file(self,path):return self._read(path,_bundle.ROSTER_MAX+64)
    def write_roster(self,blob):
        self.ensure()
        self._write(os.path.join(self.space_dir,ROSTER_FILE),blob)
    def _device_dir(self,device_id):
        if not _bundle.DEVICE_PATTERN.match(str(device_id or "")):raise FolderError("Invalid device id.")
        return os.path.join(self.space_dir,BUNDLES_DIR,device_id)
    def bundle_path(self,device_id,sequence):return os.path.join(self._device_dir(device_id),"%010d%s"%(int(sequence),EXTENSION))
    def write_bundle(self,device_id,sequence,blob):
        self.ensure()
        path=self.bundle_path(device_id,sequence)
        if os.path.exists(path):raise FolderError(f"Bundle {sequence} of this device is already in the sync folder.")
        os.makedirs(os.path.dirname(path),exist_ok=True)
        self._write(path,blob)
        return path
    def read_bundle(self,device_id,sequence):return self._read(self.bundle_path(device_id,sequence),_bundle.BUNDLE_MAX)
    def devices(self):
        root=os.path.join(self.space_dir,BUNDLES_DIR)
        if not os.path.isdir(root):return []
        return [name for name in sorted(os.listdir(root)) if _bundle.DEVICE_PATTERN.match(name) and os.path.isdir(os.path.join(root,name))]
    def sequences(self,device_id):
        folder=self._device_dir(device_id)
        if not os.path.isdir(folder):return []
        out=[]
        for name in os.listdir(folder):
            match=SEQUENCE_PATTERN.match(name)
            if match and int(match.group(1))>0:out.append(int(match.group(1)))
        return sorted(out)
