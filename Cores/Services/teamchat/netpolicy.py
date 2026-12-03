import ipaddress,time
from collections import OrderedDict,deque
from Cores.Services.teamchat import limits
_LOOPBACK_FOR_TESTS=False
CONFIRM_TEXT="BIND VPN"
ALLOWED_RANGES=tuple(ipaddress.ip_network(network) for network in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16","169.254.0.0/16","fc00::/7","fe80::/10"))
CGNAT_RANGE=ipaddress.ip_network("100.64.0.0/10")
VPN_NAME_PREFIXES=("tun","tap","wg","ppp","tailscale","zt","utun","ipsec","nordlynx","proton")
VPN_DESCRIPTION_WORDS=("tap","tun","wireguard","openvpn","wintun","tailscale","zerotier","vpn","fortinet","anyconnect","globalprotect","pangp","juniper","checkpoint","sophos","nordlynx","mullvad","protonvpn","expressvpn","hamachi","radmin")
VPN_INTERFACE_TYPES=(23,53,131)
class NetPolicyError(ValueError):pass
class BindRefused(NetPolicyError):pass
def parse(address):
    text=str(address or "").strip()
    if text.startswith("[") and "]" in text:text=text[1:text.index("]")]
    scope=""
    if "%" in text:text,scope=text.split("%",1)
    try:ip=ipaddress.ip_address(text)
    except ValueError:raise NetPolicyError("Not an IP address.") from None
    if ip.version==6 and ip.ipv4_mapped is not None:ip,scope=ip.ipv4_mapped,""
    return ip,scope
def bound_interface(bound):
    if bound is None:return None,""
    if isinstance(bound,(ipaddress.IPv4Interface,ipaddress.IPv6Interface)):return bound,""
    if isinstance(bound,dict):
        ip,scope=parse(bound.get("address"))
        prefix=int(bound.get("prefix") if bound.get("prefix") not in (None,"") else ip.max_prefixlen)
        return ipaddress.ip_interface(f"{ip}/{prefix}"),str(bound.get("scope") or scope or "")
    text=str(bound).strip()
    prefix=""
    if "/" in text:text,prefix=text.rsplit("/",1)
    ip,scope=parse(text)
    return ipaddress.ip_interface(f"{ip}/{prefix or ip.max_prefixlen}"),scope
def is_loopback(ip):return ip.is_loopback
def in_allowed_range(ip,allow_cgnat=False):
    if any(ip.version==network.version and ip in network for network in ALLOWED_RANGES):return True
    return bool(allow_cgnat) and ip.version==4 and ip in CGNAT_RANGE
def is_cgnat(ip):return ip.version==4 and ip in CGNAT_RANGE
def classify(address,bound=None,same_subnet=True,allow_cgnat=False):
    try:ip,scope=parse(address)
    except NetPolicyError:return "invalid"
    if ip.is_multicast or ip.is_unspecified:return "special"
    if ip.version==4 and ip==ipaddress.IPv4Address("255.255.255.255"):return "special"
    if is_loopback(ip):
        if not _LOOPBACK_FOR_TESTS:return "loopback"
    elif not in_allowed_range(ip,allow_cgnat):return "cgnat" if is_cgnat(ip) else "public"
    interface,bound_scope=bound_interface(bound)
    if interface is None:return ""
    if interface.ip.version!=ip.version:return "family"
    if ip.version==6 and ip.is_link_local and scope and bound_scope and scope!=bound_scope:return "scope"
    if same_subnet and ip not in interface.network:return "subnet"
    return ""
def allowed(address,bound=None,same_subnet=True,allow_cgnat=False):return classify(address,bound,same_subnet,allow_cgnat)==""
def vpn_like(interface):
    if interface is None:return False
    if isinstance(interface,dict):
        name=str(interface.get("name") or "").lower()
        description=str(interface.get("description") or "").lower()
        interface_type=interface.get("if_type")
    else:name,description,interface_type=str(interface).lower(),"",None
    if interface_type in VPN_INTERFACE_TYPES:return True
    if any(name.startswith(prefix) for prefix in VPN_NAME_PREFIXES):return True
    words=description+" "+name
    return any(word in words.replace("-"," ").replace("_"," ").split() or (len(word)>3 and word in words) for word in VPN_DESCRIPTION_WORDS)
def bind_check(address,prefix=None,interface=None,confirm=""):
    try:ip,scope=parse(address)
    except NetPolicyError:raise BindRefused("Pick an address from the list.") from None
    if ip.is_unspecified:raise BindRefused("Team chat never listens on all interfaces. Pick one address.")
    if ip.is_multicast:raise BindRefused("A multicast address cannot be bound.")
    if is_loopback(ip) and not _LOOPBACK_FOR_TESTS:raise BindRefused("Loopback is not a team network. Pick a LAN address.")
    cgnat=is_cgnat(ip)
    if not is_loopback(ip) and not cgnat and not in_allowed_range(ip):raise BindRefused("Only private and link local addresses can be bound.")
    vpn=vpn_like(interface)
    override="vpn" if vpn else ("cgnat" if cgnat else "")
    if override and str(confirm or "").strip()!=CONFIRM_TEXT:raise BindRefused(f"This looks like a VPN, tunnel or carrier grade NAT network and may be hostile (CTF and lab VPNs are). Type {CONFIRM_TEXT} to bind it anyway.")
    if prefix is None:prefix=ip.max_prefixlen
    prefix=int(prefix)
    if prefix<0 or prefix>ip.max_prefixlen:raise BindRefused("Invalid prefix length.")
    return {"address":str(ip),"prefix":prefix,"scope":scope or (str(interface.get("scope") or "") if isinstance(interface,dict) else ""),"override":override,"allow_cgnat":cgnat}
def refusal_reason(address):
    try:ip,_scope=parse(address)
    except NetPolicyError:return "not an IP address"
    if ip.is_unspecified or ip.is_multicast:return "not a single address"
    if is_loopback(ip):return "loopback"
    return "public address"
def bind_class(address,interface=None):
    try:checked=bind_check(address,None,interface,CONFIRM_TEXT)
    except NetPolicyError:return {"bind":"refused","bind_reason":refusal_reason(address)}
    if checked["override"]=="vpn":return {"bind":"confirm","bind_reason":"VPN or tunnel"}
    if checked["override"]=="cgnat":return {"bind":"confirm","bind_reason":"carrier grade NAT"}
    return {"bind":"ok","bind_reason":""}
def check_port(port):
    try:value=int(port)
    except (TypeError,ValueError):raise NetPolicyError("The port must be a number.") from None
    if value<limits.PORT_MIN or value>limits.PORT_MAX:raise NetPolicyError(f"Use a port from {limits.PORT_MIN} to {limits.PORT_MAX}.")
    return value
def address_key(address):
    try:return str(parse(address)[0])
    except NetPolicyError:return str(address or "")
class TokenBucket:
    def __init__(self,rate,burst,clock=time.monotonic):
        self.rate=float(rate)
        self.burst=float(burst)
        self.clock=clock
        self.tokens=float(burst)
        self.stamp=clock()
    def _refill(self):
        now=self.clock()
        self.tokens=min(self.burst,self.tokens+max(0.0,now-self.stamp)*self.rate)
        self.stamp=now
    def take(self,count=1):
        self._refill()
        if self.tokens>=count:
            self.tokens-=count
            return 0.0
        return (count-self.tokens)/self.rate
    def try_take(self,count=1):return self.take(count)==0.0
class StrikeCounter:
    def __init__(self,limit,window_seconds=60,clock=time.monotonic):
        self.limit=int(limit)
        self.window=float(window_seconds)
        self.clock=clock
        self.hits=deque()
    def _prune(self,now):
        while self.hits and now-self.hits[0]>=self.window:self.hits.popleft()
    def hit(self):
        now=self.clock()
        self._prune(now)
        self.hits.append(now)
        return len(self.hits)>=self.limit
    def count(self):
        self._prune(self.clock())
        return len(self.hits)
class Limiter:
    def __init__(self,clock=time.monotonic,unauthenticated_max=limits.UNAUTHENTICATED_MAX,sessions_max=limits.SESSIONS_MAX):
        self.clock=clock
        self.unauthenticated_max=unauthenticated_max
        self.sessions_max=sessions_max
        self.unauthenticated=0
        self.sessions=0
        self.records=OrderedDict()
    def _record(self,address):
        key=address_key(address)
        record=self.records.get(key)
        if record is None:
            record={"connections":deque(),"failures":deque(),"banned_until":0.0}
            self.records[key]=record
            while len(self.records)>limits.LIMITER_ADDRESSES_MAX:self.records.popitem(last=False)
        else:self.records.move_to_end(key)
        return record
    def _prune(self,record,now):
        for name in ("connections","failures"):
            queue=record[name]
            while queue and now-queue[0]>=60:queue.popleft()
    def banned(self,address):
        record=self.records.get(address_key(address))
        return bool(record) and record["banned_until"]>self.clock()
    def ban(self,address):
        record=self._record(address)
        record["banned_until"]=self.clock()+limits.BAN_SECONDS
        record["connections"].clear()
        record["failures"].clear()
    def admit(self,address):
        now=self.clock()
        record=self._record(address)
        if record["banned_until"]>now:return "banned"
        self._prune(record,now)
        if len(record["connections"])>=limits.CONNECTIONS_PER_MINUTE:
            self.ban(address)
            return "rate"
        if self.unauthenticated>=self.unauthenticated_max:return "busy"
        record["connections"].append(now)
        self.unauthenticated+=1
        return ""
    def forgive(self,address):return self.records.pop(address_key(address),None) is not None
    def release(self,address=None):self.unauthenticated=max(0,self.unauthenticated-1)
    def failed(self,address):
        now=self.clock()
        record=self._record(address)
        self._prune(record,now)
        record["failures"].append(now)
        if len(record["failures"])>=limits.FAILED_HANDSHAKES_PER_MINUTE:
            self.ban(address)
            return True
        return False
    def can_open_session(self):return self.sessions<self.sessions_max
    def session_opened(self):
        if self.sessions>=self.sessions_max:return False
        self.sessions+=1
        return True
    def session_closed(self):self.sessions=max(0,self.sessions-1)
    def reset(self):
        self.unauthenticated=0
        self.sessions=0
        self.records.clear()
