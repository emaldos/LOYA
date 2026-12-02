import subprocess
from Cores.hidden_process import hidden_process_flags
from Cores.Services.tools import launch as _launch
from Cores.Services.tools import model as _model
DETECT_SCRIPT=r"""for b do p=$(command -v -- "$b" 2>/dev/null) && printf 'BIN\t%s\t%s\n' "$b" "$p"; done
for f in /usr/share/applications/kali-*.desktop; do [ -f "$f" ] || continue; n=${f##*/kali-}; n=${n%.desktop}; p=$(command -v -- "$n" 2>/dev/null); printf 'DESK\t%s\t%s\n' "$n" "$p"; grep -E '^(Name|Terminal|Categories)=' "$f" | head -n 3 | sed 's/^/KEY\t/'; done"""
KALI_MENU_CATEGORIES={"01-info-gathering":"recon","03-webapp-analysis":"web","05-password-attacks":"passwords","06-wireless-attacks":"wireless","08-exploitation-tools":"exploitation","09-sniffing-spoofing":"sniffing","11-forensics":"forensics","12-reporting-tools":"reporting"}
KALI_MENU_GROUPS={"recon":("reconnaissance","discovery","network-information","network-information-dns","network-service-discovery","network-share-discovery","remote-system-discovery","system-network-configuration-discovery","account-discovery","host-information","identify","smtp","snmp","ssl-tls"),"web":("web-scanning","web-vulnerability-scanning"),"passwords":("credential-access","brute-force","password-cracking","password-profiling-wordlists","os-credential-dumping","hash-identification","pass-the-hash"),"wireless":("wifi","wifi-credential-access","bluetooth"),"exploitation":("initial-access","execution","privilege-escalation","lateral-movement","persistence","command-and-control","defense-evasion","exfiltration","impact"),"sniffing":("network-sniffing",),"forensics":("forensics","forensic-carving-tools","sleuth-kit-suite","pdf-forensics-tools","respond","recover"),"reporting":("reporting-tools",)}
KALI_MENU_CURRENT={"kali-"+name:category for category,names in KALI_MENU_GROUPS.items() for name in names}
DETECT_TIMEOUT=60
OUTPUT_MAX=512*1024
MENU_MAX=500
TIMEOUT_REASON="Kali Linux did not answer within 60 seconds. Try again; the first start of WSL can be slow."
def valid_binaries(binaries):
    names=[]
    for name in binaries or []:
        if isinstance(name,str) and _model.BINARY_NAME_RX.match(name) and name not in names:names.append(name)
    return names
def detect_argv(binaries,platform):
    names=valid_binaries(binaries)
    if platform=="windows":return ["wsl.exe","-d",_launch.DISTRO,"--exec","sh","-c",DETECT_SCRIPT,"sh",*names]
    return ["sh","-c",DETECT_SCRIPT,"sh",*names]
def _category(categories):
    for value in categories:
        if value in KALI_MENU_CATEGORIES:return KALI_MENU_CATEGORIES[value]
        if value in KALI_MENU_CURRENT:return KALI_MENU_CURRENT[value]
    return "other"
def _clean(text,limit):return _model.CONTROL_RX.sub("",str(text or "")).strip()[:limit]
def parse_output(text):
    binaries={};menu=[];current=None
    for line in str(text or "").replace("\r","").split("\n"):
        parts=line.split("\t")
        if parts[0]=="BIN" and len(parts)>=3:
            name=parts[1]
            if _model.BINARY_NAME_RX.match(name) and parts[2].startswith("/"):binaries[name]=_clean(parts[2],_model.PATH_MAX)
            current=None
        elif parts[0]=="DESK" and len(parts)>=2:
            current=None
            name=parts[1]
            found_path=_clean(parts[2] if len(parts)>2 else "",_model.PATH_MAX)
            if not _model.BINARY_NAME_RX.match(name) or not found_path.startswith("/") or len(menu)>=MENU_MAX or any(item["binary"]==name for item in menu):continue
            current={"name":name,"binary":name,"path":found_path,"terminal":False,"categories":[],"kind":"gui","category":"other"}
            menu.append(current)
        elif parts[0]=="KEY" and len(parts)>=2 and current is not None:
            key,_separator,value="\t".join(parts[1:]).partition("=")
            if key=="Name" and value.strip():current["name"]=_clean(value,_model.NAME_MAX) or current["name"]
            elif key=="Terminal":current["terminal"]=value.strip().lower()=="true"
            elif key=="Categories":current["categories"]=[_clean(item,80) for item in value.split(";") if item.strip()][:20]
    for item in menu:
        item["kind"]="cli" if item["terminal"] else "gui"
        item["category"]=_category(item["categories"])
    return {"binaries":binaries,"menu":menu}
def _unavailable(platform,reason):return {"platform":platform,"available":False,"reason":reason,"checked_at":"","installed":[],"missing":[],"menu":[]}
def run_detect():
    from Cores.Services.tools import store as _store
    environment_state=_launch.environment()
    platform=environment_state["platform"]
    if not environment_state["kali"]["available"]:return _unavailable(platform,environment_state["kali"]["reason"])
    binaries=valid_binaries(_store.detect_binaries())
    argv=detect_argv(binaries,platform)
    try:result=subprocess.run(argv,stdin=subprocess.DEVNULL,capture_output=True,timeout=DETECT_TIMEOUT,creationflags=hidden_process_flags(),env=_launch._child_env())
    except subprocess.TimeoutExpired:return _unavailable(platform,TIMEOUT_REASON)
    except OSError as error:return _unavailable(platform,"The check could not start: %s"%(error.strerror or error))
    parsed=parse_output(_launch._decode((result.stdout or b"")[:OUTPUT_MAX]))
    if not parsed["binaries"] and not parsed["menu"] and result.returncode not in (0,1):
        detail=_clean(_launch._decode((result.stderr or b"")[:2000]),300)
        return _unavailable(platform,"Kali Linux could not run the check (exit %s). %s"%(result.returncode,detail))
    if platform=="windows":_launch.probe_gui(refresh=True)
    return _store.record_detection({"platform":platform,"checked_at":_model.now(),"checked":binaries,"binaries":parsed["binaries"],"menu":parsed["menu"]})
