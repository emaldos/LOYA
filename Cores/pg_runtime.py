import atexit,glob,hashlib,json,os,re,secrets,shutil,signal,socket,subprocess,sys,tarfile,tempfile,threading,time
from functools import lru_cache
from Cores import hidden_process
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECTION="postgres_server"
SUPERUSER="loya"
DATABASE="loya"
MARKER_NAME="loya-binaries.json"
PASSWORD_FILE_NAME="auth"
SQLITE_ONCE_NAME="sqlite_once"
RUN_FOLDER_NAME="run"
LOG_NAME="postgresql.log"
LOG_LIMIT=4*1024*1024
START_SECONDS=30
STOP_SECONDS=15
TOOL_SECONDS=300
PORT_ATTEMPTS=3
SOCKET_PATH_LIMIT=107
MINIMUM_MAJOR=13
PROGRAMS=("initdb","pg_ctl","postgres")
BINARIES_VARIABLE="LOYA_PG_BIN"
STILL_ACTIVE=259
PROCESS_QUERY_LIMITED_INFORMATION=0x1000
PROCESS_COMMAND_LINE_INFORMATION=60
ACCESS_DENIED=5
DLL_NOT_FOUND_CODES=(0xC0000135,-1073741515)
DEFAULT_LINUX_SEARCH=("/usr/lib/postgresql/*/bin","/usr/pgsql-*/bin","/usr/local/pgsql/bin")
SKIPPED_MEMBERS=(re.compile(r"^bin/wx[^/]*\.dll$",re.I),re.compile(r"^bin/testplug\.dll$",re.I),re.compile(r"^share/doc(/|$)",re.I),re.compile(r"^lib/[^/]*\.lib$",re.I))
SERVER_SETTINGS=(("max_connections","20"),("shared_buffers","32MB"),("password_encryption","scram-sha-256"),("ssl","off"),("fsync","on"),("log_line_prefix","%m [%p] "))
BIND_FAILURE=re.compile(r"could not bind|could not create any TCP/IP sockets|could not create listen socket|address already in use",re.I)
POSTGRES_COMMAND=re.compile(r"(^|[\\/\"\s])postgres(\.exe)?(\"|\s|$)",re.I)
VERSION_PATTERN=re.compile(r"\(PostgreSQL\)\s+(\d+)(?:\.(\d+))?")
POSTMASTER_STATES={"none":"no server running","owned":"server running (pid {pid})","stale":"stale postmaster.pid (pid {pid} is gone)","unknown":"postmaster.pid names pid {pid}, which cannot be inspected"}
FALLBACK_SUFFIX="LOYA NG uses its SQLite database for this session."
MESSAGES={
    "root":"PostgreSQL refuses to run as root.",
    "elevated":"PostgreSQL refuses to run from an elevated (Run as administrator) process.",
    "driver":"The PostgreSQL driver (psycopg) is not installed. Run RunNote.py and allow the PostgreSQL driver install.",
    "sqlite_once":"Started once on SQLite, as chosen in the recovery console. The next start uses PostgreSQL again.",
}
_STATE={"runtime":None,"fallback":"","reason":"","exit_hook":False}
_LOCK=threading.RLock()
class RuntimeUnavailable(RuntimeError):
    def __init__(self,reason,message):
        super().__init__(message)
        self.reason=reason
        self.message=message
def is_windows():
    return os.name=="nt"
def requirements_path():
    return os.path.join(ROOT,"Requirements.json")
def server_pins(path=None):
    try:
        with open(path or requirements_path(),"r",encoding="utf-8") as handle:document=json.load(handle)
    except (OSError,ValueError):
        return {}
    section=document.get(SECTION) if isinstance(document,dict) else None
    return section if isinstance(section,dict) else {}
def platform_pin(path=None,platform_name=None):
    pin=server_pins(path).get(platform_name or ("windows" if is_windows() else "linux"))
    return pin if isinstance(pin,dict) else {}
def runtime_root():
    return os.path.join(ROOT,"Runtime","pg")
def assets_root():
    return os.path.join(ROOT,"Assets","pg")
def default_data_folder():
    from Cores import common_db
    return common_db.data_dir()
def default_logs_folder():
    from Cores.Update import health_check
    return health_check.logs_dir()
def settings_document():
    try:
        from Cores.Update import health_check
        with open(health_check.settings_path(),"r",encoding="utf-8") as handle:document=json.load(handle)
    except Exception:
        return {}
    return document if isinstance(document,dict) else {}
def storage_settings(document=None):
    section=(settings_document() if document is None else document).get("storage")
    return section if isinstance(section,dict) else {}
def embedded_selected(storage):
    section=storage.get("pg") if isinstance(storage,dict) else None
    section=section if isinstance(section,dict) else {}
    mode=str(section.get("mode") or "embedded").strip().lower()
    return mode=="embedded" and not str(section.get("host") or "").strip()
def postgres_engine_configured(document=None):
    document=settings_document() if document is None else document
    if str(storage_settings(document).get("engine") or "").strip().lower() not in ("postgres","postgresql","pg"):return False
    security=document.get("security") if isinstance(document.get("security"),dict) else {}
    try:encrypted=bool(security.get("enc_enabled")) and int(security.get("enc_version") or 0)>=2
    except (TypeError,ValueError):encrypted=False
    return not encrypted
def postgres_configured(document=None):
    document=settings_document() if document is None else document
    return postgres_engine_configured(document) and embedded_selected(storage_settings(document))
def wanted():
    from Cores import common_db,db_dialect
    return common_db.storage_engine()==db_dialect.POSTGRES and embedded_selected(storage_settings())
def sha256_file(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for block in iter(lambda:handle.read(1<<20),b""):digest.update(block)
    return digest.hexdigest()
def program_path(folder,name):
    path=os.path.join(folder,name+(".exe" if is_windows() else ""))
    return path if os.path.isfile(path) else ""
def has_programs(folder):
    return bool(folder) and all(program_path(folder,name) for name in PROGRAMS)
def bin_folder(path):
    if not path:return ""
    for candidate in (os.path.join(path,"bin"),path):
        if has_programs(candidate):return os.path.abspath(candidate)
    return ""
def skipped_member(name):
    return any(pattern.search(name) for pattern in SKIPPED_MEMBERS)
def safe_member_name(name):
    clean=str(name or "").replace("\\","/")
    parts=[part for part in clean.split("/") if part not in ("",".")]
    if not parts or clean.startswith("/") or re.match(r"^[A-Za-z]:",clean) or ".." in parts:raise RuntimeUnavailable("archive","The PostgreSQL archive holds an unsafe path: "+str(name))
    return "/".join(parts)
def extract_archive(archive_path,destination):
    with tarfile.open(archive_path,mode="r:xz") as archive:
        for member in archive:
            name=safe_member_name(member.name)
            if skipped_member(name):continue
            target=os.path.join(destination,*name.split("/"))
            if member.isdir():
                os.makedirs(target,exist_ok=True)
                continue
            if not member.isfile():raise RuntimeUnavailable("archive","The PostgreSQL archive holds a link or a special file: "+name)
            os.makedirs(os.path.dirname(target),exist_ok=True)
            source=archive.extractfile(member)
            with source,open(target,"wb") as handle:shutil.copyfileobj(source,handle,1<<20)
            if not is_windows():os.chmod(target,0o755 if member.mode&0o111 else 0o644)
def vc_runtime_candidates():
    folders=[getattr(sys,"base_prefix",""),sys.prefix,os.path.dirname(sys.executable)]
    return [os.path.join(folder,"vcruntime140.dll") for folder in folders if folder]
def bundle_vc_runtime(folder):
    if not is_windows():return "not needed"
    if os.path.isfile(os.path.join(os.environ.get("SystemRoot") or r"C:\Windows","System32","vcruntime140.dll")):return "system"
    for candidate in vc_runtime_candidates():
        if os.path.isfile(candidate):
            shutil.copy2(candidate,os.path.join(folder,"vcruntime140.dll"))
            return "copied from "+os.path.dirname(candidate)
    return "missing"
def read_marker(folder):
    try:
        with open(os.path.join(folder,MARKER_NAME),"r",encoding="utf-8") as handle:marker=json.load(handle)
    except (OSError,ValueError):
        return {}
    return marker if isinstance(marker,dict) else {}
def unpacked_folder_name(pin):
    return "%s-%s"%(pin.get("version") or "unknown",str(pin.get("archive_sha256") or "")[:8])
def unpack_binaries(archive_path,expected_sha256,destination_root,folder_name,version=""):
    final=os.path.join(destination_root,folder_name)
    if read_marker(final).get("archive_sha256")==expected_sha256 and has_programs(os.path.join(final,"bin")):return final
    if not os.path.isfile(archive_path):raise RuntimeUnavailable("binaries","The PostgreSQL server files are missing ("+archive_path+"). A developer checkout gets them with: python tools/fetch_postgres.py")
    actual=sha256_file(archive_path)
    if actual!=expected_sha256:raise RuntimeUnavailable("binaries","The PostgreSQL archive "+os.path.basename(archive_path)+" does not match its pinned SHA-256 (got "+actual[:16]+"), so it was not unpacked.")
    os.makedirs(destination_root,exist_ok=True)
    work=tempfile.mkdtemp(prefix=".unpack-",dir=destination_root)
    try:
        extract_archive(archive_path,work)
        folder=os.path.join(work,"bin")
        if not has_programs(folder):raise RuntimeUnavailable("binaries","The PostgreSQL archive has no initdb, pg_ctl and postgres programs.")
        marker={"archive":os.path.basename(archive_path),"archive_sha256":expected_sha256,"version":version,"unpacked_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"vc_runtime":bundle_vc_runtime(folder),"programs":{name:sha256_file(program_path(folder,name)) for name in PROGRAMS}}
        with open(os.path.join(work,MARKER_NAME),"w",encoding="utf-8",newline="\n") as handle:json.dump(marker,handle,indent=1)
        if os.path.isdir(final):shutil.rmtree(final,ignore_errors=True)
        os.replace(work,final)
    except BaseException:
        shutil.rmtree(work,ignore_errors=True)
        raise
    return final
def windows_binaries(pin=None,archive_folder=None,destination_root=None):
    pin=platform_pin(platform_name="windows") if pin is None else pin
    if not pin.get("archive") or not pin.get("archive_sha256"):raise RuntimeUnavailable("binaries","Requirements.json has no pinned PostgreSQL archive for Windows.")
    archive=os.path.join(archive_folder or assets_root(),pin["archive"])
    return os.path.join(unpack_binaries(archive,pin["archive_sha256"],destination_root or runtime_root(),unpacked_folder_name(pin),pin.get("version","")),"bin")
def path_major(folder):
    match=re.search(r"(\d+)(?:\.\d+)?/bin/?$",str(folder).replace("\\","/"))
    return int(match.group(1)) if match else 0
def distribution_binaries(patterns=None):
    patterns=patterns or platform_pin(platform_name="linux").get("search") or DEFAULT_LINUX_SEARCH
    for pattern in patterns:
        folders=sorted((folder for folder in glob.glob(pattern) if has_programs(folder)),key=path_major,reverse=True)
        if folders:return os.path.abspath(folders[0])
    return ""
def distribution_missing_message():
    package=platform_pin(platform_name="linux").get("package") or "postgresql"
    return "The PostgreSQL server programs (initdb, pg_ctl, postgres) were not found. Install them with: sudo apt install "+package+". LOYA NG runs its own server in Data/pg and does not use the system service."
def resolve_binaries(override=None):
    configured=override or os.environ.get(BINARIES_VARIABLE,"").strip()
    if configured:
        folder=bin_folder(configured)
        if not folder:raise RuntimeUnavailable("binaries","No initdb, pg_ctl and postgres programs in "+configured+".")
        return folder
    if is_windows():return windows_binaries()
    folder=distribution_binaries()
    if not folder:raise RuntimeUnavailable("binaries",distribution_missing_message())
    return folder
def find_installed_binaries():
    configured=os.environ.get(BINARIES_VARIABLE,"").strip()
    if configured:return bin_folder(configured)
    if not is_windows():return distribution_binaries()
    pin=platform_pin(platform_name="windows")
    folder=os.path.join(runtime_root(),unpacked_folder_name(pin),"bin")
    return folder if has_programs(folder) else ""
def run_program(arguments,input_text=None,timeout=TOOL_SECONDS,environment=None):
    return subprocess.run(arguments,input=input_text,capture_output=True,text=True,encoding="utf-8",errors="replace",stdin=None if input_text is not None else subprocess.DEVNULL,timeout=timeout,env=environment,creationflags=hidden_process.hidden_process_flags())
def launch_program(arguments,log_handle):
    return subprocess.Popen(arguments,stdin=subprocess.DEVNULL,stdout=log_handle,stderr=subprocess.STDOUT,creationflags=hidden_process.hidden_process_flags(new_group=True),start_new_session=not is_windows())
@lru_cache(maxsize=16)
def server_version(folder):
    result=run_program([program_path(folder,"postgres"),"-V"],timeout=60)
    match=VERSION_PATTERN.search(result.stdout or "")
    if result.returncode!=0 or not match:
        if result.returncode in DLL_NOT_FOUND_CODES:raise RuntimeUnavailable("binaries",vc_runtime_message())
        raise RuntimeUnavailable("binaries","The PostgreSQL server in "+folder+" does not report its version: "+(result.stderr or result.stdout or "").strip()[-300:])
    major=int(match.group(1))
    return major,match.group(1)+("."+match.group(2) if match.group(2) else "")
def vc_runtime_message():
    return "The PostgreSQL server needs the Microsoft Visual C++ Redistributable (x64), which this machine does not have. Install it from Microsoft and start LOYA NG again."
def windows_elevated():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
def account_problem():
    if is_windows():return "elevated" if windows_elevated() else ""
    effective_user=getattr(os,"geteuid",None)
    return "root" if effective_user is not None and effective_user()==0 else ""
@lru_cache(maxsize=1)
def windows_kernel():
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    kernel.GetExitCodeProcess.argtypes=(wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD))
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    return kernel
def process_alive(pid):
    if not pid or pid<=0:return False
    if is_windows():
        import ctypes
        from ctypes import wintypes
        kernel=windows_kernel()
        handle=kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,False,int(pid))
        if not handle:return ctypes.get_last_error()==ACCESS_DENIED
        try:
            code=wintypes.DWORD()
            return bool(kernel.GetExitCodeProcess(handle,ctypes.byref(code))) and code.value==STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(int(pid),0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True
def windows_command_line(pid):
    import ctypes
    from ctypes import wintypes
    kernel=windows_kernel()
    query=ctypes.WinDLL("ntdll").NtQueryInformationProcess
    query.restype=ctypes.c_long
    query.argtypes=(wintypes.HANDLE,ctypes.c_ulong,ctypes.c_void_p,ctypes.c_ulong,ctypes.POINTER(ctypes.c_ulong))
    handle=kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,False,int(pid))
    if not handle:return ""
    try:
        needed=ctypes.c_ulong(0)
        query(handle,PROCESS_COMMAND_LINE_INFORMATION,None,0,ctypes.byref(needed))
        if not needed.value:return ""
        buffer=ctypes.create_string_buffer(needed.value)
        if query(handle,PROCESS_COMMAND_LINE_INFORMATION,buffer,needed.value,ctypes.byref(needed))!=0:return ""
        length=ctypes.c_ushort.from_buffer(buffer,0).value
        address=ctypes.c_void_p.from_buffer(buffer,ctypes.sizeof(ctypes.c_void_p)).value
        return ctypes.wstring_at(address,length//2) if address else ""
    finally:
        kernel.CloseHandle(handle)
def process_command_line(pid):
    try:
        if is_windows():return windows_command_line(pid)
        with open("/proc/%d/cmdline"%int(pid),"rb") as handle:return handle.read().replace(b"\0",b" ").decode("utf-8","replace").strip()
    except Exception:
        return ""
def terminate_process(pid):
    try:
        os.kill(int(pid),signal.SIGTERM if is_windows() else signal.SIGKILL)
        return True
    except OSError:
        return False
def read_postmaster_pid(cluster):
    try:
        with open(os.path.join(cluster,"postmaster.pid"),"r",encoding="utf-8",errors="replace") as handle:lines=handle.read().splitlines()
    except OSError:
        return None
    def line(index):return lines[index].strip() if len(lines)>index else ""
    return {"pid":int(line(0)) if line(0).isdigit() else 0,"data":line(1),"port":int(line(3)) if line(3).isdigit() else 0,"socket":line(4),"listen":line(5),"status":line(7)}
def command_names_cluster(command,cluster):
    text=os.path.normcase(command.replace('"'," "))
    return any(os.path.normcase(spelling) in text for spelling in {os.path.abspath(cluster),os.path.realpath(cluster)})
def is_postgres_command(command):
    return bool(POSTGRES_COMMAND.search(command or ""))
def postmaster_state(cluster):
    info=read_postmaster_pid(cluster)
    if info is None:return "none",None
    if not process_alive(info["pid"]):return "stale",info
    command=process_command_line(info["pid"])
    if not command:return "unknown",info
    if is_postgres_command(command) and command_names_cluster(command,cluster):return "owned",info
    return "stale",info
def free_port():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1",0))
        return probe.getsockname()[1]
def quote_conninfo(value):
    text=str(value)
    if re.fullmatch(r"[A-Za-z0-9_./:-]+",text):return text
    return "'"+text.replace("\\","\\\\").replace("'","\\'")+"'"
def write_private_file(path,text):
    folder=os.path.dirname(path)
    temporary=os.path.join(folder,".%s.%s.tmp"%(os.path.basename(path),secrets.token_hex(4)))
    descriptor=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|getattr(os,"O_BINARY",0),0o600)
    try:
        with os.fdopen(descriptor,"w",encoding="utf-8",newline="\n") as handle:handle.write(text)
        if not is_windows():os.chmod(temporary,0o600)
        os.replace(temporary,path)
    except BaseException:
        try:os.remove(temporary)
        except OSError:pass
        raise
def new_password():
    return secrets.token_urlsafe(32)
def harden_folder(folder,log=None):
    if not is_windows():
        try:os.chmod(folder,0o700)
        except OSError:pass
        return
    try:
        from Cores.Services import security_service
        security_service._harden_windows_acls([folder],log=log)
    except Exception as error:
        if log:log("[sec] Windows ACL hardening of "+folder+" skipped ("+type(error).__name__+")")
class PgRuntime:
    def __init__(self,data_folder=None,binaries=None,logs_folder=None,start_seconds=START_SECONDS,log=None):
        self.data_folder=os.path.abspath(data_folder or default_data_folder())
        self.root=os.path.join(self.data_folder,"pg")
        self.binaries=binaries
        self.logs_folder=logs_folder
        self.start_seconds=start_seconds
        self.log=log or (lambda message:None)
        self.bin=""
        self.major=0
        self.version=""
        self.cluster=""
        self.process=None
        self.port=0
        self.host=""
        self.password=""
        self.lock=threading.RLock()
    @property
    def password_path(self):
        return os.path.join(self.root,PASSWORD_FILE_NAME)
    @property
    def run_folder(self):
        return os.path.join(self.root,RUN_FOLDER_NAME)
    def log_path(self):
        folder=self.logs_folder or default_logs_folder()
        os.makedirs(folder,exist_ok=True)
        return os.path.join(folder,LOG_NAME)
    def log_tail(self,limit=1500):
        try:
            with open(self.log_path(),"rb") as handle:
                handle.seek(0,os.SEEK_END)
                handle.seek(max(0,handle.tell()-limit*4))
                return handle.read().decode("utf-8","replace")[-limit:].strip()
        except OSError:
            return ""
    def ensure_folders(self):
        created=not os.path.isdir(self.root)
        os.makedirs(self.root,mode=0o700,exist_ok=True)
        os.makedirs(self.run_folder,mode=0o700,exist_ok=True)
        harden_folder(self.root,lambda message:self.log(message))
        if not is_windows():harden_folder(self.run_folder)
        return created
    def prepare(self):
        problem=account_problem()
        if problem:raise RuntimeUnavailable(problem,MESSAGES[problem])
        self.bin=resolve_binaries(self.binaries)
        self.major,self.version=server_version(self.bin)
        if self.major<MINIMUM_MAJOR:raise RuntimeUnavailable("binaries","PostgreSQL %s is too old: LOYA NG needs %d or newer."%(self.version,MINIMUM_MAJOR))
        self.cluster=os.path.join(self.root,"cluster-%d"%self.major)
        self.ensure_folders()
        return self
    def initialized(self):
        return bool(self.cluster) and os.path.isfile(os.path.join(self.cluster,"PG_VERSION"))
    def write_access_rules(self):
        lines=["local all %s scram-sha-256"%SUPERUSER,"host all %s 127.0.0.1/32 scram-sha-256"%SUPERUSER]
        with open(os.path.join(self.cluster,"pg_hba.conf"),"w",encoding="utf-8",newline="\n") as handle:handle.write("\n".join(lines)+"\n")
    def single_user(self,statement,database="postgres",secret=""):
        result=run_program([program_path(self.bin,"postgres"),"--single","-D",self.cluster,"-c","ssl=off",database],input_text=statement+"\n",timeout=TOOL_SECONDS)
        output=(result.stdout or "")+(result.stderr or "")
        if secret:output=output.replace(secret,"***")
        if result.returncode!=0 or re.search(r"\bERROR:",output):raise RuntimeUnavailable("initdb","A PostgreSQL maintenance step failed: "+output.strip()[-400:])
    def initialize(self):
        if self.initialized():return False
        if os.path.isdir(self.cluster):shutil.rmtree(self.cluster)
        password=new_password()
        password_file=os.path.join(self.root,".initdb-%s"%secrets.token_hex(6))
        write_private_file(password_file,password)
        try:
            result=run_program([program_path(self.bin,"initdb"),"-D",self.cluster,"-U",SUPERUSER,"-E","UTF8","--locale=C","--auth=scram-sha-256","--pwfile",password_file],timeout=TOOL_SECONDS)
        finally:
            try:os.remove(password_file)
            except OSError:pass
        if result.returncode!=0 or not self.initialized():
            shutil.rmtree(self.cluster,ignore_errors=True)
            if result.returncode in DLL_NOT_FOUND_CODES:raise RuntimeUnavailable("binaries",vc_runtime_message())
            raise RuntimeUnavailable("initdb","initdb could not create the PostgreSQL cluster: "+((result.stderr or "")+(result.stdout or "")).strip()[-400:])
        try:
            self.write_access_rules()
            self.single_user("CREATE DATABASE %s TEMPLATE template0 ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C'"%DATABASE)
            write_private_file(self.password_path,password)
        except BaseException:
            shutil.rmtree(self.cluster,ignore_errors=True)
            raise
        self.log("[pg] created the cluster "+self.cluster)
        return True
    def read_password(self):
        try:
            with open(self.password_path,"r",encoding="utf-8") as handle:password=handle.read().strip()
        except OSError:
            password=""
        if not password:raise RuntimeUnavailable("password_missing","The PostgreSQL password file (Data/pg/auth) is missing. Use Reset the database password in the recovery console (python RunNote.py --recovery).")
        return password
    def stop_cluster_server(self,mode="fast"):
        result=run_program([program_path(self.bin,"pg_ctl"),"stop","-D",self.cluster,"-m",mode,"-w","-t",str(STOP_SECONDS)],timeout=STOP_SECONDS+30)
        return result.returncode==0
    def stop_left_server(self):
        state,info=postmaster_state(self.cluster)
        if state=="none":return "none"
        if state=="stale":
            self.remove_pid_file()
            self.log("[pg] removed a stale postmaster.pid (pid %s)"%info["pid"])
            return "stale"
        if state=="unknown":return "unknown"
        pid=info["pid"]
        for mode in ("fast","immediate"):
            try:self.stop_cluster_server(mode)
            except (OSError,subprocess.SubprocessError):pass
            if self.wait_gone(pid,STOP_SECONDS):break
        if process_alive(pid) and command_names_cluster(process_command_line(pid),self.cluster):
            terminate_process(pid)
            self.wait_gone(pid,STOP_SECONDS)
        if not process_alive(pid):self.remove_pid_file()
        self.log("[pg] stopped the server left by an earlier session (pid %d)"%pid)
        return "stopped"
    def remove_pid_file(self):
        try:os.remove(os.path.join(self.cluster,"postmaster.pid"))
        except OSError:pass
    def wait_gone(self,pid,seconds):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if not process_alive(pid):return True
            time.sleep(0.1)
        return not process_alive(pid)
    def endpoint(self):
        if not is_windows():
            if len(os.path.join(self.run_folder,".s.PGSQL.65535.lock"))<SOCKET_PATH_LIMIT:return self.run_folder
        return ""
    def server_arguments(self,port,socket_folder):
        arguments=[program_path(self.bin,"postgres"),"-D",self.cluster,"-c","port=%d"%port,"-c","listen_addresses="+("" if socket_folder else "127.0.0.1"),"-c","unix_socket_directories="+socket_folder]
        if socket_folder:arguments+=["-c","unix_socket_permissions=0700"]
        for name,value in SERVER_SETTINGS:arguments+=["-c","%s=%s"%(name,value)]
        return arguments
    def rotate_log(self):
        path=self.log_path()
        try:
            if os.path.getsize(path)>LOG_LIMIT:os.replace(path,path+".1")
        except OSError:
            pass
        return path
    def launch(self,port):
        socket_folder=self.endpoint()
        path=self.rotate_log()
        with open(path,"ab") as log_handle:
            log_handle.write(("\n=== %s start on %s ===\n"%(time.strftime("%Y-%m-%d %H:%M:%S"),("socket "+socket_folder) if socket_folder else "127.0.0.1:%d"%port)).encode("utf-8"))
            log_handle.flush()
            self.process=launch_program(self.server_arguments(port,socket_folder),log_handle)
        self.port=port
        self.host=socket_folder or "127.0.0.1"
        return self.process
    def wait_ready(self):
        deadline=time.monotonic()+self.start_seconds
        while time.monotonic()<deadline:
            if self.process.poll() is not None:return False
            info=read_postmaster_pid(self.cluster)
            if info and info["pid"]==self.process.pid and info["status"]=="ready":return True
            time.sleep(0.1)
        return False
    def start(self,port_chooser=None):
        with self.lock:
            if self.is_running():return self
            self.prepare()
            self.initialize()
            self.password=self.read_password()
            self.stop_left_server()
            chooser=port_chooser or free_port
            failure=""
            for attempt in range(PORT_ATTEMPTS):
                self.launch(chooser())
                if self.wait_ready():
                    failure=""
                    break
                code=self.process.poll()
                tail=self.log_tail()
                self.kill_process()
                if code in DLL_NOT_FOUND_CODES:raise RuntimeUnavailable("binaries",vc_runtime_message())
                failure=tail[-400:] or "the server did not become ready in %d seconds"%self.start_seconds
                if not BIND_FAILURE.search(tail.rsplit("=== ",1)[-1]):break
            if failure:raise RuntimeUnavailable("start_failed","The PostgreSQL server did not start: "+failure)
            self.verify_login()
            self.log("[pg] PostgreSQL %s ready on %s (pid %d)"%(self.version,self.endpoint_text(),self.process.pid))
            return self
    def endpoint_text(self):
        return ("socket "+self.host) if self.host and self.host!="127.0.0.1" else "127.0.0.1:%d"%self.port
    def verify_login(self):
        from Cores import db_dialect
        if not db_dialect.psycopg_available():return False
        psycopg=db_dialect.psycopg_module()
        try:
            psycopg.connect(self.conninfo(),connect_timeout=10).close()
        except psycopg.Error as error:
            text=str(error)
            self.stop()
            if getattr(error,"sqlstate",None)=="28P01" or "password authentication failed" in text:raise RuntimeUnavailable("wrong_password","PostgreSQL refused the password in Data/pg/auth. Use Reset the database password in the recovery console (python RunNote.py --recovery).")
            raise RuntimeUnavailable("start_failed","The PostgreSQL server started but refused the connection: "+text.replace(self.password,"***")[-300:])
        return True
    def conninfo(self,database=DATABASE):
        if not self.password or not self.port:return ""
        parts=(("host",self.host or "127.0.0.1"),("port",self.port),("dbname",database),("user",SUPERUSER),("password",self.password),("connect_timeout",10))
        return " ".join("%s=%s"%(key,quote_conninfo(value)) for key,value in parts)
    def is_running(self):
        return self.process is not None and self.process.poll() is None
    def kill_process(self):
        if self.process is None:return
        if self.process.poll() is None:
            self.process.kill()
            try:self.process.wait(timeout=STOP_SECONDS)
            except subprocess.TimeoutExpired:pass
        self.process=None
    def stop(self):
        with self.lock:
            try:
                from Cores import db_dialect
                db_dialect.close_pool()
            except Exception:
                pass
            if self.process is None:return False
            if self.process.poll() is None and self.bin and self.cluster:
                for mode in ("fast","immediate"):
                    try:self.stop_cluster_server(mode)
                    except (OSError,subprocess.SubprocessError):pass
                    try:
                        self.process.wait(timeout=STOP_SECONDS)
                        break
                    except subprocess.TimeoutExpired:
                        continue
            self.kill_process()
            self.log("[pg] PostgreSQL stopped")
            return True
    def restart(self):
        with self.lock:
            self.stop()
            return self.start()
    def reset_password(self):
        with self.lock:
            self.stop()
            self.prepare()
            if not self.initialized():raise RuntimeUnavailable("initdb","There is no PostgreSQL cluster in Data/pg yet: it is created at the next start.")
            if self.stop_left_server()=="unknown":raise RuntimeUnavailable("start_failed","Data/pg/postmaster.pid names a running process LOYA NG cannot inspect. Close it, then try again.")
            password=new_password()
            self.single_user("ALTER ROLE %s PASSWORD '%s'"%(SUPERUSER,password),secret=password)
            write_private_file(self.password_path,password)
            self.log("[pg] the database password was reset")
            return True
    def status(self):
        return {"running":self.is_running(),"pid":self.process.pid if self.is_running() else 0,"endpoint":self.endpoint_text() if self.is_running() else "","version":self.version,"cluster":self.cluster,"binaries":self.bin}
def consume_sqlite_once(data_folder=None):
    path=os.path.join(data_folder or default_data_folder(),"pg",SQLITE_ONCE_NAME)
    if not os.path.isfile(path):return False
    try:os.remove(path)
    except OSError:pass
    return True
def fall_back(reason,message,log):
    from Cores import common_db,db_dialect
    common_db.set_engine_override(db_dialect.SQLITE)
    text=(message.rstrip(".")+". "+FALLBACK_SUFFIX) if reason!="sqlite_once" else message
    moved=migration_fallback_note()
    if moved:text=text+" "+moved
    with _LOCK:
        _STATE["fallback"]=text
        _STATE["reason"]=reason
    log("[!]","PostgreSQL not started: "+text)
    return {"engine":db_dialect.SQLITE,"started":False,"reason":reason,"fallback":text}
def start_for_app(log=None,runtime=None):
    from Cores import common_db,db_dialect
    log=log or (lambda tag,message:None)
    with _LOCK:
        current=_STATE["runtime"]
        if current is not None and current.is_running():return {"engine":db_dialect.POSTGRES,"started":True,"reason":"","fallback":""}
        if not wanted():return {"engine":common_db.storage_engine(),"started":False,"reason":"","fallback":""}
        if consume_sqlite_once():return fall_back("sqlite_once",MESSAGES["sqlite_once"],log)
        if not db_dialect.psycopg_available():return fall_back("driver",MESSAGES["driver"],log)
        current=runtime or PgRuntime(log=lambda message:log("[*]",message))
        try:
            current.start()
        except RuntimeUnavailable as error:
            return fall_back(error.reason,error.message,log)
        except Exception as error:
            try:current.stop()
            except Exception:pass
            return fall_back("start_failed","The PostgreSQL server did not start ("+type(error).__name__+": "+str(error)[:200]+")",log)
        register_runtime(current)
        log("[+]","PostgreSQL %s started on %s"%(current.version,current.endpoint_text()))
        return {"engine":db_dialect.POSTGRES,"started":True,"reason":"","fallback":""}
def migration_fallback_note():
    try:
        from Cores import pg_migration
        return pg_migration.fallback_note()
    except Exception:
        return ""
def register_runtime(current):
    from Cores import common_db
    _STATE.update(runtime=current,fallback="",reason="")
    common_db.set_postgres_dsn_provider(current.conninfo)
    if not _STATE["exit_hook"]:
        atexit.register(stop_for_app)
        _STATE["exit_hook"]=True
def ensure_server(log=None,runtime=None):
    from Cores import db_dialect
    log=log or (lambda tag,message:None)
    with _LOCK:
        current=_STATE["runtime"]
        if current is not None and current.is_running():return current
        if not db_dialect.psycopg_available():raise RuntimeUnavailable("driver",MESSAGES["driver"])
        current=runtime or PgRuntime(log=lambda message:log("[*]",message))
        try:
            current.start()
        except RuntimeUnavailable:
            raise
        except Exception as error:
            try:current.stop()
            except Exception:pass
            raise RuntimeUnavailable("start_failed","The PostgreSQL server did not start ("+type(error).__name__+": "+str(error)[:200]+")") from error
        register_runtime(current)
        log("[+]","PostgreSQL %s started on %s for the move"%(current.version,current.endpoint_text()))
        return current
def stop_for_app(log=None):
    with _LOCK:
        current=_STATE["runtime"]
        if current is None:return False
        from Cores import common_db
        common_db.set_postgres_dsn_provider(None)
        _STATE["runtime"]=None
        current.stop()
        if log:log("[*]","PostgreSQL stopped")
        return True
def restart_for_app(log=None):
    with _LOCK:
        current=_STATE["runtime"]
        if current is None:return start_for_app(log)
        from Cores import common_db,db_dialect
        common_db.set_postgres_dsn_provider(None)
        db_dialect.close_pool()
        current.restart()
        common_db.set_postgres_dsn_provider(current.conninfo)
        return {"engine":db_dialect.POSTGRES,"started":True,"reason":"","fallback":""}
def active():
    current=_STATE["runtime"]
    return current is not None and current.is_running()
def current_runtime():
    return _STATE["runtime"]
def fallback_message():
    return _STATE["fallback"]
def fallback_reason():
    return _STATE["reason"]
def reset_state():
    with _LOCK:
        _STATE.update(runtime=None,fallback="",reason="")
def binaries_problem():
    if os.environ.get(BINARIES_VARIABLE,"").strip():return "" if bin_folder(os.environ[BINARIES_VARIABLE].strip()) else "No initdb, pg_ctl and postgres programs in "+os.environ[BINARIES_VARIABLE].strip()+"."
    if not is_windows():return "" if distribution_binaries() else distribution_missing_message()
    pin=platform_pin(platform_name="windows")
    if find_installed_binaries():return ""
    archive=os.path.join(assets_root(),pin.get("archive") or "postgres-windows-x86_64.txz")
    if not os.path.isfile(archive):return "The PostgreSQL server files are missing (Assets/pg/"+os.path.basename(archive)+")."
    return ""
def file_health(data_folder=None):
    warnings=[]
    problem=account_problem()
    if problem:warnings.append(MESSAGES[problem]+" LOYA NG falls back to SQLite while it runs this way.")
    missing=binaries_problem()
    if missing:warnings.append(missing+" LOYA NG falls back to SQLite until they are there.")
    root=os.path.join(data_folder or default_data_folder(),"pg")
    clusters=sorted(glob.glob(os.path.join(root,"cluster-*")))
    if not clusters:
        warnings.append("PostgreSQL is selected; its cluster in Data/pg is created at the first start.")
        return warnings
    for cluster in clusters:
        if not os.path.isfile(os.path.join(cluster,"PG_VERSION")):warnings.append("The PostgreSQL cluster "+os.path.basename(cluster)+" is incomplete; it is created again at the next start.")
        state,info=postmaster_state(cluster)
        if state=="owned":warnings.append("A PostgreSQL server from an earlier session still runs (pid %d); it is stopped at startup."%info["pid"])
        elif state=="stale":warnings.append("PostgreSQL left a stale postmaster.pid after a crash; it is cleaned up at startup.")
        elif state=="unknown":warnings.append("Data/pg/"+os.path.basename(cluster)+"/postmaster.pid names a running process LOYA NG cannot inspect (pid %d)."%info["pid"])
    if not os.path.isfile(os.path.join(root,PASSWORD_FILE_NAME)):warnings.append("The PostgreSQL password file (Data/pg/auth) is missing. Use Reset the database password in the recovery console.")
    installed=find_installed_binaries()
    marker=read_marker(os.path.dirname(installed)) if installed and is_windows() else {}
    for name,expected in (marker.get("programs") or {}).items():
        path=program_path(installed,name)
        if not path or sha256_file(path)!=expected:warnings.append("The unpacked PostgreSQL program "+name+" changed since it was unpacked; delete Runtime/pg to unpack it again.")
    return warnings
def health_into(report):
    if not postgres_configured():
        return False
    if fallback_message():
        report.warnings.append(fallback_message())
        return False
    if active():
        check_server_database(report)
        return True
    report.warnings.extend(file_health())
    return True
def check_server_database(report):
    from Cores import common_db,recycle_bin
    try:
        with common_db.connection(timeout=5) as connection:common_db.ensure_schema(connection)
    except Exception as error:
        report.errors.append("Database validation failed on PostgreSQL ("+str(error)+").")
        return False
    try:
        purged=int(recycle_bin.purge_expired(common_db.db_path()))
    except Exception:
        purged=0
    if purged:report.repairs.append("Purged %d expired Recycle Bin item(s)"%purged)
    return True
def recovery_available():
    return postgres_configured()
def stop_left_server(data_folder=None,log=None):
    try:
        runtime=PgRuntime(data_folder=data_folder,log=log).prepare()
    except RuntimeUnavailable as error:
        return False,error.message
    state=runtime.stop_left_server()
    if state=="stopped":return True,"The database server from the earlier session was stopped."
    if state=="stale":return True,"No database server was running; its stale lock file was removed."
    if state=="unknown":return False,"Data/pg/postmaster.pid names a process LOYA NG cannot inspect. Close it in the task manager, then try again."
    return True,"No database server is running."
def request_sqlite_once(data_folder=None):
    root=os.path.join(data_folder or default_data_folder(),"pg")
    try:
        os.makedirs(root,mode=0o700,exist_ok=True)
        with open(os.path.join(root,SQLITE_ONCE_NAME),"w",encoding="utf-8") as handle:handle.write(time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())+"\n")
    except OSError as error:
        return False,"Could not ask for a SQLite start: "+str(error)
    return True,"The next start uses SQLite once. PostgreSQL and its data stay untouched; the start after that uses PostgreSQL again."
def reset_password_console(data_folder=None,log=None):
    try:
        PgRuntime(data_folder=data_folder,log=log).reset_password()
    except RuntimeUnavailable as error:
        return False,error.message
    except (OSError,subprocess.SubprocessError) as error:
        return False,"Password reset failed: "+str(error)
    return True,"A new database password was set and saved in Data/pg/auth."
def diagnostics_lines(data_folder=None):
    if not postgres_configured():return []
    lines=["Storage engine: PostgreSQL (embedded server)"]
    current=current_runtime()
    root=os.path.join(data_folder or default_data_folder(),"pg")
    lines.append("PostgreSQL data: "+root)
    lines.append("PostgreSQL binaries: "+(find_installed_binaries() or binaries_problem() or "not unpacked yet"))
    if current is not None and current.is_running():lines.append("PostgreSQL server: running, %s, pid %d"%(current.endpoint_text(),current.process.pid))
    for cluster in sorted(glob.glob(os.path.join(root,"cluster-*"))):
        state,info=postmaster_state(cluster)
        lines.append("PostgreSQL %s: %s"%(os.path.basename(cluster),POSTMASTER_STATES[state].replace("{pid}",str((info or {}).get("pid",0)))))
    if fallback_message():lines.append("PostgreSQL fallback: "+fallback_message())
    return lines
def driver_plan(document=None):
    document=settings_document() if document is None else document
    storage=storage_settings(document)
    section=storage.get("pg") if isinstance(storage.get("pg"),dict) else {}
    if not postgres_engine_configured(document) and section.get("driver_consent") is not True:return {"wanted":False,"consent":False,"packages":[]}
    try:
        from Cores import db_dialect
        packages=db_dialect.postgres_requirements()
    except Exception:
        packages=[]
    return {"wanted":True,"consent":section.get("driver_consent") is True,"packages":packages}
