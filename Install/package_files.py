import ctypes,hashlib,json,os,re,shutil,stat,sys
APP_NAME="LOYA NG"
MANIFEST_NAME=".loya-install.json"
PACKAGE_NAME=".loya-package.json"
EXCLUDED_TOP=frozenset(("Data","Logs","Backups",".venv",".venv_windows",".venv_linux","venv","env",".git",".github",".githooks",".claude",".vscode",".idea","tests","dist","build",".gitignore",".gitattributes",MANIFEST_NAME,PACKAGE_NAME,"RunLOYA.vbs","RunNote.vbs"))
EXCLUDED_PATHS=frozenset(("Cores/Update/OldVersions","Cores/Update/state.json","Docs/Internal Documents","UI/js/appearance-boot.js"))
EXCLUDED_NAMES=frozenset(("__pycache__",".pytest_cache",".mypy_cache",".ruff_cache",".DS_Store","Thumbs.db","desktop.ini","Desktop.ini"))
EXCLUDED_SUFFIXES=(".pyc",".pyo",".log",".tmp",".bak",".orig",".loyabak",".pem",".p12",".pfx")
USER_DATA=("Data","Backups","Logs")
GENERATED=(".venv_windows",".venv_linux","Cores/Update/OldVersions","Cores/Update/state.json","UI/js/appearance-boot.js")
def is_shipped(relative_path):
    parts=relative_path.split("/")
    if parts[0] in EXCLUDED_TOP:return False
    if any(part in EXCLUDED_NAMES for part in parts):return False
    if any(relative_path==excluded or relative_path.startswith(excluded+"/") for excluded in EXCLUDED_PATHS):return False
    if relative_path.lower().endswith(EXCLUDED_SUFFIXES):return False
    return not parts[-1].startswith(".env")
def shipped_files(root):
    found=[]
    for folder,directories,files in os.walk(root):
        relative_folder=os.path.relpath(folder,root).replace(os.sep,"/")
        relative_folder="" if relative_folder=="." else relative_folder+"/"
        directories[:]=[name for name in directories if not os.path.islink(os.path.join(folder,name)) and is_shipped(relative_folder+name)]
        for name in files:
            relative_path=relative_folder+name
            if os.path.islink(os.path.join(folder,name)) or not is_shipped(relative_path):continue
            found.append(relative_path)
    return sorted(found)
def read_version(root):
    try:
        with open(os.path.join(root,"Cores","Update","CurrentVersion.info"),"r",encoding="utf-8") as handle:return handle.read().strip()
    except OSError:return ""
def version_tuple(text):
    match=re.match(r"\s*(\d+)\.(\d+)\.(\d+)",str(text or ""))
    return tuple(int(part) for part in match.groups()) if match else (0,0,0)
def files_stamp(root,files):
    digest=hashlib.sha256()
    for relative_path in files:
        info=os.stat(os.path.join(root,*relative_path.split("/")))
        digest.update(("%s\0%d\0%d\n"%(relative_path,info.st_size,int(info.st_mtime))).encode("utf-8"))
    return digest.hexdigest()
def read_json(path):
    try:
        with open(path,"r",encoding="utf-8") as handle:value=json.load(handle)
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError):return {}
def write_json(path,value):
    temporary=path+".tmp"
    with open(temporary,"w",encoding="utf-8",newline="\n") as handle:json.dump(value,handle,indent=1)
    os.replace(temporary,path)
def inside(root,path):
    root=os.path.normcase(os.path.realpath(root))
    path=os.path.normcase(os.path.realpath(path))
    return path!=root and path.startswith(root+os.sep)
def make_writable(path):
    try:os.chmod(path,os.stat(path).st_mode|stat.S_IWUSR)
    except OSError:pass
def remove_file(root,relative_path):
    path=os.path.join(root,*relative_path.split("/"))
    if not inside(root,path) or not os.path.lexists(path):return False
    make_writable(path)
    os.remove(path)
    prune_empty_parents(root,os.path.dirname(path))
    return True
def prune_empty_parents(root,folder):
    while inside(root,folder):
        try:os.rmdir(folder)
        except OSError:return
        folder=os.path.dirname(folder)
def remove_tree(root,relative_path):
    path=os.path.join(root,*relative_path.split("/"))
    if not inside(root,path) or not os.path.lexists(path):return False
    if os.path.isdir(path) and not os.path.islink(path):remove_all(path)
    else:remove_file(root,relative_path)
    return True
def remove_all(path):
    keyword="onexc" if sys.version_info>=(3,12) else "onerror"
    shutil.rmtree(path,**{keyword:lambda function,target,error:(make_writable(target),function(target))})
def same_file(source,target):
    try:
        first,second=os.stat(source),os.stat(target)
        return first.st_size==second.st_size and first.st_mtime_ns==second.st_mtime_ns
    except OSError:return False
def sync_tree(source_root,target_root,files,extra=None):
    os.makedirs(target_root,exist_ok=True)
    manifest_path=os.path.join(target_root,MANIFEST_NAME)
    previous=read_json(manifest_path).get("files") or []
    wanted=set(files)
    removed=[relative_path for relative_path in previous if relative_path not in wanted and remove_file(target_root,relative_path)]
    copied=0
    for relative_path in files:
        source=os.path.join(source_root,*relative_path.split("/"))
        target=os.path.join(target_root,*relative_path.split("/"))
        if same_file(source,target):continue
        os.makedirs(os.path.dirname(target),exist_ok=True)
        if os.path.lexists(target):make_writable(target)
        shutil.copy2(source,target)
        make_writable(target)
        copied+=1
    manifest=dict(extra or {})
    manifest["files"]=list(files)
    write_json(manifest_path,manifest)
    return {"copied":copied,"removed":len(removed),"files":len(files)}
def remove_installed(target_root,keep_user_data=True):
    manifest_path=os.path.join(target_root,MANIFEST_NAME)
    manifest=read_json(manifest_path)
    if not manifest.get("files"):raise FileNotFoundError("No "+APP_NAME+" install manifest in "+target_root)
    if not keep_user_data:
        remove_all(target_root)
        return {"removed":"all"}
    removed=sum(1 for relative_path in manifest["files"] if remove_file(target_root,relative_path))
    for relative_path in GENERATED:remove_tree(target_root,relative_path)
    for folder,directories,files in os.walk(target_root,topdown=False):
        relative_folder=os.path.relpath(folder,target_root).replace(os.sep,"/")
        if relative_folder.split("/")[0] in USER_DATA:continue
        if os.path.basename(folder)=="__pycache__":shutil.rmtree(folder,ignore_errors=True)
        elif folder!=target_root:prune_empty_parents(target_root,folder)
    os.remove(manifest_path)
    prune_empty_parents(os.path.dirname(target_root),target_root)
    return {"removed":removed,"kept":[name for name in USER_DATA if os.path.isdir(os.path.join(target_root,name))]}
def process_alive(pid):
    if pid<=0:return False
    if os.name!="nt":
        try:os.kill(pid,0)
        except OSError:return False
        return True
    kernel=ctypes.windll.kernel32
    handle=kernel.OpenProcess(0x1000,False,pid)
    if not handle:return False
    try:
        code=ctypes.c_ulong()
        return bool(kernel.GetExitCodeProcess(handle,ctypes.byref(code))) and code.value==259
    finally:kernel.CloseHandle(handle)
def app_running(prefix):
    try:
        with open(os.path.join(prefix,"Data","loya.pid"),"r",encoding="utf-8") as handle:pid=int(handle.read().strip() or 0)
    except (OSError,ValueError):return False
    return process_alive(pid)
