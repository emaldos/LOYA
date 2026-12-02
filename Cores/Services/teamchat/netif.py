import ctypes,ipaddress,json,os,shutil,socket,subprocess
from Cores.Services.teamchat import netpolicy
WINDOWS_AF_INET=2
WINDOWS_AF_INET6=23
GAA_FLAG_SKIP_ANYCAST=0x2
GAA_FLAG_SKIP_MULTICAST=0x4
GAA_FLAG_SKIP_DNS_SERVER=0x8
ERROR_BUFFER_OVERFLOW=111
IF_TYPE_LOOPBACK=24
IF_OPER_STATUS_UP=1
PROFILE_NAMES={0:"Public",1:"Private",2:"DomainAuthenticated","Public":"Public","Private":"Private","DomainAuthenticated":"DomainAuthenticated"}
def _entry(name,description,address,prefix,family,scope="",if_type=None,assumed=False):
    ip=ipaddress.ip_address(address)
    entry={"name":str(name or ""),"description":str(description or ""),"address":str(ip),"prefix":int(prefix),"family":"ipv4" if ip.version==4 else "ipv6","scope":str(scope or ""),"vpn":False,"profile":"","if_type":if_type,"assumed_prefix":bool(assumed)}
    entry["vpn"]=netpolicy.vpn_like(entry)
    entry["cgnat"]=netpolicy.is_cgnat(ip)
    entry["allowed"]=netpolicy.in_allowed_range(ip) or entry["cgnat"]
    return entry
def _usable(address):
    try:ip=ipaddress.ip_address(str(address).split("%",1)[0])
    except ValueError:return False
    return not (ip.is_loopback or ip.is_multicast or ip.is_unspecified)
if os.name=="nt":
    from ctypes import wintypes
    class SOCKET_ADDRESS(ctypes.Structure):_fields_=[("lpSockaddr",ctypes.c_void_p),("iSockaddrLength",ctypes.c_int)]
    class IP_ADAPTER_UNICAST_ADDRESS(ctypes.Structure):pass
    IP_ADAPTER_UNICAST_ADDRESS._fields_=[("Length",wintypes.ULONG),("Flags",wintypes.DWORD),("Next",ctypes.POINTER(IP_ADAPTER_UNICAST_ADDRESS)),("Address",SOCKET_ADDRESS),("PrefixOrigin",ctypes.c_int),("SuffixOrigin",ctypes.c_int),("DadState",ctypes.c_int),("ValidLifetime",wintypes.ULONG),("PreferredLifetime",wintypes.ULONG),("LeaseLifetime",wintypes.ULONG),("OnLinkPrefixLength",ctypes.c_ubyte)]
    class IP_ADAPTER_ADDRESSES(ctypes.Structure):pass
    IP_ADAPTER_ADDRESSES._fields_=[("Length",wintypes.ULONG),("IfIndex",wintypes.DWORD),("Next",ctypes.POINTER(IP_ADAPTER_ADDRESSES)),("AdapterName",ctypes.c_char_p),("FirstUnicastAddress",ctypes.POINTER(IP_ADAPTER_UNICAST_ADDRESS)),("FirstAnycastAddress",ctypes.c_void_p),("FirstMulticastAddress",ctypes.c_void_p),("FirstDnsServerAddress",ctypes.c_void_p),("DnsSuffix",ctypes.c_wchar_p),("Description",ctypes.c_wchar_p),("FriendlyName",ctypes.c_wchar_p),("PhysicalAddress",ctypes.c_ubyte*8),("PhysicalAddressLength",wintypes.ULONG),("Flags",wintypes.ULONG),("Mtu",wintypes.ULONG),("IfType",wintypes.DWORD),("OperStatus",ctypes.c_int),("Ipv6IfIndex",wintypes.DWORD)]
def parse_sockaddr(raw):
    family=int.from_bytes(raw[0:2],"little")
    if family==WINDOWS_AF_INET and len(raw)>=8:return str(ipaddress.IPv4Address(raw[4:8])),""
    if family==WINDOWS_AF_INET6 and len(raw)>=28:return str(ipaddress.IPv6Address(raw[8:24])),str(int.from_bytes(raw[24:28],"little"))
    return None,""
def windows_interfaces():
    flags=GAA_FLAG_SKIP_ANYCAST|GAA_FLAG_SKIP_MULTICAST|GAA_FLAG_SKIP_DNS_SERVER
    size=wintypes.ULONG(16384)
    function=ctypes.windll.iphlpapi.GetAdaptersAddresses
    for _ in range(4):
        buffer=ctypes.create_string_buffer(size.value)
        result=function(0,flags,None,buffer,ctypes.byref(size))
        if result!=ERROR_BUFFER_OVERFLOW:break
    if result!=0:return []
    entries=[]
    adapter=ctypes.cast(buffer,ctypes.POINTER(IP_ADAPTER_ADDRESSES))
    while adapter:
        item=adapter.contents
        if item.IfType!=IF_TYPE_LOOPBACK and item.OperStatus==IF_OPER_STATUS_UP:
            unicast=item.FirstUnicastAddress
            while unicast:
                address=unicast.contents
                raw=ctypes.string_at(address.Address.lpSockaddr,address.Address.iSockaddrLength) if address.Address.lpSockaddr else b""
                text,scope=parse_sockaddr(raw) if raw else (None,"")
                if text and _usable(text):
                    is_v6=":" in text
                    entries.append(_entry(item.FriendlyName,item.Description,text,address.OnLinkPrefixLength,"ipv6" if is_v6 else "ipv4",scope if is_v6 and ipaddress.ip_address(text).is_link_local else "",int(item.IfType)))
                unicast=address.Next
        adapter=item.Next
    return entries
def parse_ip_json(text):
    try:data=json.loads(text)
    except ValueError:return []
    entries=[]
    for link in data if isinstance(data,list) else []:
        name=str(link.get("ifname") or "")
        flags=link.get("flags") or []
        if "LOOPBACK" in flags or link.get("link_type")=="loopback" or "UP" not in flags:continue
        description=str(link.get("link_type") or "")
        for info in link.get("addr_info") or []:
            address=info.get("local")
            if not address or not _usable(address):continue
            family=info.get("family")
            if family not in ("inet","inet6"):continue
            scope=name if family=="inet6" and ipaddress.ip_address(address).is_link_local else ""
            entries.append(_entry(name,description,address,int(info.get("prefixlen") or 0),family,scope,link.get("link_type")))
    return entries
def linux_interfaces():
    tool=shutil.which("ip")
    if tool:
        try:
            completed=subprocess.run([tool,"-j","address","show"],capture_output=True,text=True,timeout=5)
            if completed.returncode==0:
                entries=parse_ip_json(completed.stdout)
                if entries:return entries
        except (OSError,subprocess.SubprocessError):pass
    return fallback_interfaces()
def fallback_interfaces():
    entries=[]
    seen=set()
    try:infos=socket.getaddrinfo(socket.gethostname(),None)
    except OSError:infos=[]
    for family,_,_,_,sockaddr in infos:
        address=str(sockaddr[0]).split("%",1)[0]
        if address in seen or not _usable(address):continue
        seen.add(address)
        entries.append(_entry("","",address,24 if family==socket.AF_INET else 64,"ipv4" if family==socket.AF_INET else "ipv6",assumed=True))
    return entries
def windows_profiles(timeout=5):
    tool=shutil.which("powershell") or shutil.which("powershell.exe")
    if not tool:return {}
    command="Get-NetConnectionProfile | Select-Object InterfaceAlias,NetworkCategory | ConvertTo-Json -Compress"
    try:completed=subprocess.run([tool,"-NoProfile","-NonInteractive","-Command",command],capture_output=True,text=True,timeout=timeout,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except (OSError,subprocess.SubprocessError):return {}
    return parse_profiles(completed.stdout)
def parse_profiles(text):
    try:data=json.loads(text or "null")
    except ValueError:return {}
    if isinstance(data,dict):data=[data]
    profiles={}
    for item in data if isinstance(data,list) else []:
        if isinstance(item,dict) and item.get("InterfaceAlias"):profiles[str(item["InterfaceAlias"])]=PROFILE_NAMES.get(item.get("NetworkCategory"),"")
    return profiles
def interfaces(include_profile=True):
    entries=windows_interfaces() if os.name=="nt" else linux_interfaces()
    if include_profile and os.name=="nt" and entries:
        profiles=windows_profiles()
        for entry in entries:entry["profile"]=profiles.get(entry["name"],"")
    entries.sort(key=lambda entry:(not entry["allowed"],entry["family"],entry["name"],entry["address"]))
    return entries
def find(address,entries=None):
    try:wanted=str(netpolicy.parse(address)[0])
    except netpolicy.NetPolicyError:return None
    for entry in entries if entries is not None else interfaces(False):
        if entry["address"]==wanted:return entry
    return None
