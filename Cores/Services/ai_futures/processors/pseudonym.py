import collections,ipaddress,json,re
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures.processors import common as _common
IPV4="ipv4"
IPV6="ipv6"
EMAIL="email"
HOST="host"
MAC="mac"
KINDS=(IPV4,IPV6,EMAIL,HOST,MAC)
PSEUDONYM_HEX=12
IPV4_RX=re.compile(r"(?<![\w.:-])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\w-]|\.\d)")
IPV6_RX=re.compile(r"(?<![\w:.-])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:-]|\.\d)")
MAC_RX=re.compile(r"(?<![\w:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![\w:-])")
EMAIL_RX=re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]{1,64}@((?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24})(?![\w-])")
INTERNAL_SUFFIXES=("local","localdomain","lan","corp","internal","intranet","home","htb","thm","private","priv")
INTERNAL_HOST_RX=re.compile(r"(?<![\w.@-])((?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+)("+"|".join(INTERNAL_SUFFIXES)+r")(?![\w-])",re.I)
UNC_RX=re.compile(r"(?<![\w\\])\\\\([A-Za-z][A-Za-z0-9-]{0,62})(?=\\)")
PSEUDONYM_RX=re.compile(r"^(?:host|ipv4|ipv6|mac|user)-[0-9a-f]{12}$")
GENERIC_DOMAINS=("example.com","example.net","example.org","example","test","invalid","localhost")
GENERIC_IPV4=frozenset(("10.0.0.0","172.16.0.0","192.168.0.0","100.64.0.0","8.8.8.8","8.8.4.4","1.1.1.1","1.0.0.1","9.9.9.9","208.67.222.222"))
DOCUMENTATION_NETWORKS=tuple(ipaddress.ip_network(network) for network in ("192.0.2.0/24","198.51.100.0/24","203.0.113.0/24","2001:db8::/32"))
GENERIC_UNC=frozenset(("localhost",))
def generic_domain(domain):
    domain=domain.lower().rstrip(".")
    return any(domain==item or domain.endswith("."+item) for item in GENERIC_DOMAINS)
def netmask(address):
    bits=format(int(address),"032b")
    return "01" not in bits and bits.startswith("1")
def generic_address(address):
    if address.is_loopback or address.is_unspecified or address.is_multicast or address.is_reserved:return True
    if any(address in network for network in DOCUMENTATION_NETWORKS if network.version==address.version):return True
    if address.version==4:return str(address) in GENERIC_IPV4 or netmask(address) or address.is_link_local
    return False
class Pseudonyms:
    def __init__(self,pseudonym_key):
        _models.pseudonym("check","key",pseudonym_key)
        self._key=pseudonym_key
        self.counts=collections.Counter()
    def __repr__(self):return "Pseudonyms()"
    def token(self,kind,value):
        self.counts[kind]+=1
        return _models.pseudonym(kind,value,self._key,PSEUDONYM_HEX)
    def ipv4(self,match):
        text=match.group(0)
        if generic_address(ipaddress.IPv4Address(text)):return text
        return "ipv4-"+self.token(IPV4,text)
    def ipv6(self,match):
        text=match.group(0)
        try:address=ipaddress.IPv6Address(text)
        except ValueError:return text
        if generic_address(address):return text
        return "ipv6-"+self.token(IPV6,address.compressed)
    def mac(self,match):
        text=match.group(0)
        if text.replace("-",":").lower() in ("00:00:00:00:00:00","ff:ff:ff:ff:ff:ff"):return text
        return "mac-"+self.token(MAC,text.replace("-",":").lower())
    def email(self,match):
        if generic_domain(match.group(1)):return match.group(0)
        return "user-"+self.token(EMAIL,match.group(0).lower())+"@example.invalid"
    def host(self,match):
        if PSEUDONYM_RX.match(match.group(1).rstrip(".")):return match.group(0)
        return "host-"+self.token(HOST,match.group(0).lower())+"."+match.group(2).lower()
    def unc(self,match):
        name=match.group(1)
        if name.lower() in GENERIC_UNC or PSEUDONYM_RX.match(name):return match.group(0)
        return "\\\\host-"+self.token(HOST,name.lower())
    def text(self,text):
        if not text:return text
        text=EMAIL_RX.sub(self.email,text)
        text=UNC_RX.sub(self.unc,text)
        text=INTERNAL_HOST_RX.sub(self.host,text)
        text=MAC_RX.sub(self.mac,text)
        text=IPV6_RX.sub(self.ipv6,text)
        return IPV4_RX.sub(self.ipv4,text)
    def markup(self,text):return _common.map_html(text,text_function=self.text,attribute_function=lambda tag,name,value:self.text(value))
    def value(self,value,key=None):
        if not isinstance(value,str):return value
        return self.markup(value) if _common.looks_like_html(value) else self.text(value)
    def content(self,content,content_format):
        if not isinstance(content,str):return content
        if content_format=="html":return self.markup(content)
        if content_format=="json":
            try:data=json.loads(content)
            except ValueError:data=None
            if isinstance(data,(dict,list)):
                cleaned=_common.walk(data,self.value)
                return content if cleaned==data else json.dumps(cleaned,ensure_ascii=False)
        return self.value(content)
def require_key(context):
    key=getattr(context,"pseudonym_key",b"")
    if not isinstance(key,(bytes,bytearray)) or len(key)<_models.PSEUDONYM_KEY_MIN_BYTES:raise ValueError("AI Futures needs an export pseudonym key of at least 16 random bytes.")
    return bytes(key)
class Pseudonymizer(_contracts.Sanitizer):
    name="pseudonymize"
    def sanitize_text(self,text,context):
        pseudonyms=Pseudonyms(require_key(context))
        cleaned=pseudonyms.value(str(text or ""))
        return _contracts.SanitizedText(cleaned,_common.removed_pairs(pseudonyms.counts))
    def process(self,record,context):
        record=_common.as_record(record)
        pseudonyms=Pseudonyms(require_key(context))
        changed=_common.map_record(record,pseudonyms.value,pseudonyms.content)
        return _common.outcome(changed,_contracts.ACCEPT,{"pseudonymized_"+kind for kind,count in pseudonyms.counts.items() if count})
