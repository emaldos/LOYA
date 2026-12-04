import gzip,hashlib,json,os,threading,time
from Cores import settings_lock as _settings_lock
from Cores.Update import health_check as _health_check
FILTER_PATH=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),"Assets","wordlists","rockyou-top1m.bloom")
FILTER_FORMAT="loya-bloom"
FILTER_VERSION=1
SYSTEM_LIST_PATHS=("/usr/share/wordlists/rockyou.txt","/usr/share/wordlists/rockyou.txt.gz")
FULL_LIST_SECONDS=5.0
SETTINGS_KEY="password_check"
SOURCE_BUILT_IN="built-in"
SOURCE_FULL_LIST="full list"
LEAK_WARNING="This password is in the rockyou list of leaked passwords. Attackers try it first; pick something stronger."
_filter_lock=threading.Lock()
_filter_state={"loaded":False,"filter":None}
class BloomFilter:
    def __init__(self,bit_count,hash_count,entry_count,bits):
        if bit_count<=0 or hash_count<=0 or len(bits)*8<bit_count:raise ValueError("The password filter header does not match its data.")
        self.bit_count=bit_count
        self.hash_count=hash_count
        self.entry_count=entry_count
        self.bits=bits
    def positions(self,data):
        digest=hashlib.sha256(data).digest()
        first=int.from_bytes(digest[0:8],"little")
        step=int.from_bytes(digest[8:16],"little")|1
        return [(first+index*step)%self.bit_count for index in range(self.hash_count)]
    def contains(self,data):
        return all(self.bits[position>>3]&(1<<(position&7)) for position in self.positions(data))
    def add(self,data):
        for position in self.positions(data):self.bits[position>>3]|=1<<(position&7)
def filter_header(bit_count,hash_count,entry_count):
    return {"format":FILTER_FORMAT,"version":FILTER_VERSION,"digest":"sha256","bits":bit_count,"hashes":hash_count,"entries":entry_count}
def write_filter(path,bloom):
    header=json.dumps(filter_header(bloom.bit_count,bloom.hash_count,bloom.entry_count),separators=(",",":")).encode("ascii")+b"\n"
    temporary=path+".tmp"
    with open(temporary,"wb") as handle:
        handle.write(header)
        handle.write(bytes(bloom.bits))
    os.replace(temporary,path)
def read_filter(path):
    with open(path,"rb") as handle:
        header=json.loads(handle.readline(4096).decode("ascii"))
        if header.get("format")!=FILTER_FORMAT or header.get("version")!=FILTER_VERSION or header.get("digest")!="sha256":raise ValueError("Unknown password filter format.")
        bits=bytearray(handle.read())
    return BloomFilter(int(header["bits"]),int(header["hashes"]),int(header.get("entries",0)),bits)
def built_in_filter():
    with _filter_lock:
        if not _filter_state["loaded"]:
            try:_filter_state["filter"]=read_filter(FILTER_PATH)
            except (OSError,ValueError,KeyError,TypeError):_filter_state["filter"]=None
            _filter_state["loaded"]=True
        return _filter_state["filter"]
def password_variants(password):
    variants=[password.encode("utf-8")]
    try:
        latin=password.encode("latin-1")
        if latin not in variants:variants.append(latin)
    except UnicodeEncodeError:pass
    return variants
def _settings_path():return _health_check.settings_path()
def configured_list_path():
    try:stored=_settings_lock.known_settings(_settings_path()).get(SETTINGS_KEY,{})
    except _settings_lock.SettingsUnreadable:return ""
    return str(stored.get("list_path") or "") if isinstance(stored,dict) else ""
def set_list_path(path):
    clean=str(path or "").strip()
    if clean and not os.path.isfile(clean):raise ValueError("That wordlist file was not found.")
    def mutate(settings):
        current=settings.get(SETTINGS_KEY) if isinstance(settings.get(SETTINGS_KEY),dict) else {}
        current["list_path"]=clean
        settings[SETTINGS_KEY]=current
    if not _settings_lock.update_json(_settings_path(),mutate):raise ValueError("The setting could not be saved.")
    return list_settings()
def full_list_path():
    configured=configured_list_path()
    if configured and os.path.isfile(configured):return configured
    for path in SYSTEM_LIST_PATHS:
        if os.path.isfile(path):return path
    return ""
def list_settings():
    return {"list_path":configured_list_path(),"full_list":full_list_path(),"built_in":built_in_filter() is not None}
def _open_list(path):
    return gzip.open(path,"rb") if path.lower().endswith(".gz") else open(path,"rb")
def _scan_list(path,targets,deadline,outcome):
    try:
        with _open_list(path) as handle:
            for count,line in enumerate(handle):
                if line.rstrip(b"\r\n") in targets:
                    outcome["found"]=True
                    break
                if count%4096==0 and time.monotonic()>deadline:
                    outcome["finished"]=False
                    return
        outcome["finished"]=True
    except (OSError,EOFError,ValueError):outcome["finished"]=False
def full_list_contains(path,password,seconds=FULL_LIST_SECONDS):
    outcome={"found":False,"finished":False}
    deadline=time.monotonic()+seconds
    worker=threading.Thread(target=_scan_list,args=(path,set(password_variants(password)),deadline,outcome),daemon=True,name="loya-leak-scan")
    worker.start()
    worker.join(seconds+1.0)
    return outcome["found"],outcome["finished"]
def check_password(password):
    text="" if password is None else str(password)
    if not text:return {"in_list":False,"source":SOURCE_BUILT_IN}
    bloom=built_in_filter()
    if bloom is not None and any(bloom.contains(variant) for variant in password_variants(text)):return {"in_list":True,"source":SOURCE_BUILT_IN}
    path=full_list_path()
    if path:
        found,finished=full_list_contains(path,text,FULL_LIST_SECONDS)
        if found or finished:return {"in_list":found,"source":SOURCE_FULL_LIST}
    return {"in_list":False,"source":SOURCE_BUILT_IN}
