import base64,ipaddress,json,re
from datetime import datetime,timezone
VALUE_MAX=8192
SCAN_MAX=1024*1024
SCAN_ITEMS_MAX=500
TOKEN_MAX=4096
CONFIDENCE=("sure","likely","maybe")
CONFIDENCE_RANK={"sure":0,"likely":1,"maybe":2}
ENTITY_KINDS={"ipv4":"host","ipv6":"host","domain":"domain","email":"email","phone":"phone","handle":"username","asn":"asn","profile_url":"account"}
TYPE_LABELS={"host":"Host","domain":"Domain","email":"Email","phone":"Phone","username":"Username","asn":"ASN","account":"Account"}
IPV4_RANGES=(("255.255.255.255/32","limited broadcast","the limited broadcast address"),("0.0.0.0/8","this network","the this network range (RFC 1122)"),("10.0.0.0/8","private","a private range (RFC 1918)"),("100.64.0.0/10","CGNAT","the carrier grade NAT shared space (RFC 6598)"),("127.0.0.0/8","loopback","the loopback range (RFC 1122)"),("169.254.0.0/16","link local","the link local range (RFC 3927)"),("172.16.0.0/12","private","a private range (RFC 1918)"),("192.0.0.0/24","protocol assignments","the IETF protocol assignments range (RFC 6890)"),("192.0.2.0/24","documentation","the documentation range TEST-NET-1 (RFC 5737)"),("192.168.0.0/16","private","a private range (RFC 1918)"),("198.18.0.0/15","benchmarking","the benchmarking range (RFC 2544)"),("198.51.100.0/24","documentation","the documentation range TEST-NET-2 (RFC 5737)"),("203.0.113.0/24","documentation","the documentation range TEST-NET-3 (RFC 5737)"),("224.0.0.0/4","multicast","the multicast range (RFC 5771)"),("240.0.0.0/4","reserved","the range reserved for future use (RFC 1112)"))
IPV6_RANGES=(("::1/128","loopback","the loopback range"),("::/128","unspecified","the unspecified range"),("::ffff:0:0/96","IPv4 mapped","the IPv4 mapped range"),("64:ff9b::/96","NAT64","the NAT64 range (RFC 6052)"),("2001:db8::/32","documentation","the documentation range (RFC 3849)"),("fc00::/7","unique local","the unique local range (RFC 4193)"),("fe80::/10","link local","the link local range (RFC 4291)"),("ff00::/8","multicast","the multicast range (RFC 4291)"))
_IPV4_NETWORKS=tuple((ipaddress.ip_network(network),name,text) for network,name,text in IPV4_RANGES)
_IPV6_NETWORKS=tuple((ipaddress.ip_network(network),name,text) for network,name,text in IPV6_RANGES)
COMMON_TLDS=frozenset("com net org edu gov mil int info biz name pro io co ai app dev cloud online site tech store shop blog xyz top club live news agency email group world media network systems solutions services company digital global today life academy center consulting finance bank law software security tools works zone local lan internal corp home arpa onion test example invalid localhost".split())
FILE_TLDS=frozenset("txt lst list xml json csv tsv log nmap gnmap html htm pcap pcapng ovpn conf cfg ini yaml yml py sh ps1 psm1 bat cmd exe dll msi zip gz tgz bz2 xz 7z rar tar md pdf doc docx xls xlsx ppt pptx png jpg jpeg gif webp svg bmp ico js ts css php asp aspx jsp rb go rs c h cpp java class jar war db sql sqlite bak tmp old key pem crt cer der pfx p12 pub so bin dat iso img apk ipa deb rpm".split())
CALLING_CODES=frozenset("1 7 20 27 30 31 32 33 34 36 39 40 41 43 44 45 46 47 48 49 51 52 53 54 55 56 57 58 60 61 62 63 64 65 66 81 82 84 86 90 91 92 93 94 95 98 211 212 213 216 218 220 221 222 223 224 225 226 227 228 229 230 231 232 233 234 235 236 237 238 239 240 241 242 243 244 245 246 247 248 249 250 251 252 253 254 255 256 257 258 260 261 262 263 264 265 266 267 268 269 290 291 297 298 299 350 351 352 353 354 355 356 357 358 359 370 371 372 373 374 375 376 377 378 380 381 382 383 385 386 387 389 420 421 423 500 501 502 503 504 505 506 507 508 509 590 591 592 593 594 595 596 597 598 599 670 672 673 674 675 676 677 678 679 680 681 682 683 685 686 687 688 689 690 691 692 850 852 853 855 856 880 886 960 961 962 963 964 965 966 967 968 970 971 972 973 974 975 976 977 992 993 994 995 996 998".split())
PLATFORM_HOSTS={"linkedin.com":"LinkedIn","facebook.com":"Facebook","twitter.com":"X","x.com":"X","instagram.com":"Instagram","youtube.com":"YouTube","tiktok.com":"TikTok","github.com":"GitHub","gitlab.com":"GitLab","bitbucket.org":"Bitbucket"}
SECRET_PATTERNS=(("aws_key","AWS access key ID",re.compile(r"(?:AKIA|ASIA)[A-Z0-9]{16}\Z"),"key"),("github_token","GitHub token",re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})\Z"),"token"),("google_key","Google API key",re.compile(r"AIza[0-9A-Za-z_-]{35}\Z"),"key"),("slack_token","Slack token",re.compile(r"xox[abeoprs]-[A-Za-z0-9-]{10,250}\Z"),"token"),("stripe_key","Stripe secret key",re.compile(r"(?:sk|rk)_live_[0-9A-Za-z]{16,250}\Z"),"key"),("gitlab_token","GitLab token",re.compile(r"glpat-[0-9A-Za-z_-]{20,250}\Z"),"token"),("azure_sas","Azure storage key",re.compile(r"AccountKey=[A-Za-z0-9+/=]{40,200}\Z"),"key"))
PRIVATE_KEY_LABEL="Private key"
_LABEL_RX=re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\Z")
_EMAIL_LOCAL_RX=re.compile(r"[A-Za-z0-9._%+'-]{1,64}\Z")
_DOTTED_RX=re.compile(r"\d{1,3}(?:\.\d{1,3}){3}\Z")
_RANGE_RX=re.compile(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.)(\d{1,3})-(\d{1,3})\Z")
_HANDLE_RX=re.compile(r"@[A-Za-z0-9_](?:[A-Za-z0-9_.-]{0,28}[A-Za-z0-9_])?\Z")
_TAG_RX=re.compile(r"#[^\W\d]\w{0,49}\Z|#\w{0,48}[^\W\d]\w{0,48}\Z")
_ASN_RX=re.compile(r"AS(\d{1,10})\Z",re.I)
_CVE_RX=re.compile(r"CVE-(\d{4})-(\d{4,7})\Z",re.I)
_MAC_RX=re.compile(r"(?:[0-9A-Fa-f]{2}([:-]))(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}\Z|[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\Z")
_JWT_RX=re.compile(r"(eyJ[A-Za-z0-9_-]{5,2000})\.(eyJ[A-Za-z0-9_-]{5,4000})\.([A-Za-z0-9_-]{0,1000})\Z")
_PHONE_RX=re.compile(r"\+?\(?\d[\d ().-]{5,22}\d\Z")
_CARD_RX=re.compile(r"\d(?:[ -]?\d){11,18}\Z")
_URL_SCHEME_RX=re.compile(r"(https?|ftp)://",re.I)
_PRIVATE_KEY_RX=re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----")
_PRIVATE_KEY_END_RX=re.compile(r"-----END (?:RSA |EC |DSA |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----")
_TOKEN_RX=re.compile(r"[^\s<>\"'`,;()\[\]{}|]+")
_SCAN_PHONE_RX=re.compile(r"(?<![\w+])\+\d[\d ().-]{6,20}\d(?!\w)")
_HEX_RX=re.compile(r"[0-9a-fA-F]+\Z")
_TAGS_IN_TEXT_RX=re.compile(r"(?<![\w#&/])#([^\W\d]\w{0,49}|\w{0,48}[^\W\d]\w{0,48})")
def mask(value):
    text=str(value or "")
    return (text[:4] if len(text)>=12 else text[:1])+"***"
def _match(kind,confidence,label,normalized,reason,**extra):
    out={"type":ENTITY_KINDS.get(kind,kind),"kind":kind,"confidence":confidence,"label":label,"normalized":normalized,"reason":reason,"entity_type":ENTITY_KINDS.get(kind,""),"secret":False}
    out.update(extra)
    return out
def _range_of(address):
    for network,name,text in (_IPV4_NETWORKS if address.version==4 else _IPV6_NETWORKS):
        if address in network:return name,text
    return "public","a public range"
def _ip(value):
    if ":" not in value and not _DOTTED_RX.match(value):return None
    try:address=ipaddress.ip_address(value.strip("[]") if ":" in value else value)
    except ValueError:return None
    name,text=_range_of(address)
    kind="ipv4" if address.version==4 else "ipv6"
    label="IPv4 address" if address.version==4 else "IPv6 address"
    return _match(kind,"sure",label,address.compressed,"An "+label+" in "+text,range=name)
def _cidr(value):
    if "/" in value and "://" not in value:
        head,_slash,tail=value.partition("/")
        if not tail.isdigit() or len(tail)>3:return None
        try:network=ipaddress.ip_network(value,strict=False)
        except ValueError:return None
        name,text=_range_of(network.network_address)
        return _match("cidr","sure","Network range (CIDR)",str(network),"A CIDR range of "+str(network.num_addresses)+" addresses in "+text,range=name,addresses=network.num_addresses)
    found=_RANGE_RX.match(value)
    if found:
        try:
            first=ipaddress.IPv4Address(found.group(1)+found.group(2));last=ipaddress.IPv4Address(found.group(1)+found.group(3))
        except ValueError:return None
        if int(last)<int(first):return None
        name,text=_range_of(first)
        return _match("cidr","sure","Address range",str(first)+"-"+found.group(3),"A range of "+str(int(last)-int(first)+1)+" addresses in "+text,range=name,addresses=int(last)-int(first)+1)
    return None
def domain_name(value):
    name=str(value or "").strip().rstrip(".").lower()
    if name.startswith("*."):name=name[2:]
    if not name or len(name)>253 or "." not in name or ".." in name:return ""
    if not name.isascii():
        try:name=name.encode("idna").decode("ascii")
        except (UnicodeError,ValueError):return ""
    labels=name.split(".")
    if any(not _LABEL_RX.match(label) for label in labels):return ""
    top=labels[-1]
    if not (top.startswith("xn--") or (top.isalpha() and 2<=len(top)<=24)):return ""
    return name
def _domain_confidence(name):
    top=name.rsplit(".",1)[1]
    if top in FILE_TLDS:return "maybe","Looks like a domain, but ."+top+" is also a file extension"
    if top in COMMON_TLDS or top.startswith("xn--") or len(top)==2:return "sure","A valid domain name under ."+top
    return "likely","Shaped like a domain name"
def _domain(value):
    if "@" in value or "/" in value or ":" in value or _DOTTED_RX.match(value):return None
    name=domain_name(value)
    if not name:return None
    confidence,reason=_domain_confidence(name)
    shown=name
    if "xn--" in name:
        try:shown=name.encode("ascii").decode("idna")
        except (UnicodeError,ValueError):shown=name
    return _match("domain",confidence,"Subdomain" if name.count(".")>1 else "Domain",name,reason,display=shown,wildcard=value.strip().startswith("*."))
def _email(value):
    local,at,host=value.rpartition("@")
    if not at or not local or "@" in local or not _EMAIL_LOCAL_RX.match(local) or local.startswith(".") or local.endswith(".") or ".." in local:return None
    name=domain_name(host)
    if not name:return None
    confidence,_reason=_domain_confidence(name)
    return _match("email","sure" if confidence=="sure" else "likely","Email address",local.lower()+"@"+name,"An email address at "+name,domain=name)
def _url(value):
    if not _URL_SCHEME_RX.match(value) or len(value)>2083:return None
    scheme,_sep,rest=value.partition("://")
    authority=re.split(r"[/?#]",rest,maxsplit=1)[0]
    host=authority.rpartition("@")[2]
    if host.startswith("["):host=host[1:].partition("]")[0]
    elif host.count(":")==1:
        host,_colon,port=host.partition(":")
        if not port.isdigit() or int(port)>65535:return None
    address=_ip(host)
    name="" if address else domain_name(host)
    if not address and not name and host.lower()!="localhost":return None
    bare=name[4:] if name.startswith("www.") else name
    path=rest[len(authority):].split("?",1)[0].split("#",1)[0].strip("/")
    if bare in PLATFORM_HOSTS and path:return _match("profile_url","sure",PLATFORM_HOSTS[bare]+" profile link",value,"A link to a "+PLATFORM_HOSTS[bare]+" profile",platform=PLATFORM_HOSTS[bare],host=name)
    return _match("url","sure","URL",scheme.lower()+"://"+rest,"A web address on "+(address["normalized"] if address else name or "localhost"),host=address["normalized"] if address else name or "localhost")
def _phone(value):
    if not _PHONE_RX.match(value) or _DOTTED_RX.match(value) or re.match(r"\d{4}-\d{2}-\d{2}\Z",value):return None
    digits="".join(char for char in value if char.isdigit())
    if not 8<=len(digits)<=15:return None
    if value.startswith("+"):
        code=next((digits[:size] for size in (1,2,3) if digits[:size] in CALLING_CODES),"")
        if code:return _match("phone","sure","Phone number","+"+digits,"An international phone number with country code +"+code,country_code=code)
        return _match("phone","likely","Phone number","+"+digits,"Starts with + but the country code is not known")
    if value.isdigit():return _match("phone","maybe","Phone number",digits,"A run of "+str(len(digits))+" digits, it could be a phone number")
    return _match("phone","likely","Phone number",digits,"Shaped like a phone number, without a country code")
def _handle(value):
    if not _HANDLE_RX.match(value):return None
    return _match("handle","sure","Handle",value,"Starts with @, the usual mark of a handle",handle=value)
def _tag(value):
    if not _TAG_RX.match(value):return None
    return _match("tag","sure","Tag",value.lower(),"Starts with #, the usual mark of a tag")
def _asn(value):
    found=_ASN_RX.match(value)
    if not found:return None
    number=int(found.group(1))
    if not 0<number<=4294967295:return None
    kind="private use" if 64512<=number<=65534 or 4200000000<=number<=4294967294 else "documentation" if 64496<=number<=64511 or 65536<=number<=65551 else "public"
    return _match("asn","sure","AS number","AS"+str(number),"An autonomous system number ("+kind+")",range=kind)
def _cve(value):
    found=_CVE_RX.match(value)
    if not found:return None
    year=int(found.group(1))
    if not 1999<=year<=datetime.now(timezone.utc).year+1:return None
    return _match("cve","sure","CVE identifier","CVE-"+found.group(1)+"-"+found.group(2),"A CVE identifier from "+found.group(1))
def _mac(value):
    if not _MAC_RX.match(value):return None
    digits=re.sub(r"[^0-9A-Fa-f]","",value).lower()
    normalized=":".join(digits[position:position+2] for position in range(0,12,2))
    first=int(digits[:2],16)
    note="the broadcast address" if digits=="f"*12 else "a multicast address" if first&1 else "locally administered (often randomized)" if first&2 else "a vendor assigned address"
    return _match("mac","sure","MAC address",normalized,"A MAC address, "+note)
def _decode_segment(segment):
    try:return json.loads(base64.urlsafe_b64decode(segment+"="*(-len(segment)%4)).decode("utf-8"))
    except (ValueError,UnicodeDecodeError):return None
def _jwt(value):
    found=_JWT_RX.match(value)
    if not found:return None
    header=_decode_segment(found.group(1))
    if not isinstance(header,dict) or "alg" not in header:return None
    return _match("jwt","sure","JSON Web Token",mask(value),"A JSON Web Token signed with "+str(header.get("alg"))[:20]+": kept in Loot, never in the graph",secret=True,loot_kind="token",type="secret")
def _secret(value):
    if _PRIVATE_KEY_RX.search(value[:200]):return _match("private_key","sure",PRIVATE_KEY_LABEL,"-----BEGIN***","A private key: kept in Loot, never in the graph",secret=True,loot_kind="key",type="secret")
    for kind,label,rx,loot_kind in SECRET_PATTERNS:
        if rx.match(value):return _match(kind,"sure",label,mask(value),label+": kept in Loot, never in the graph",secret=True,loot_kind=loot_kind,type="secret")
    return None
def luhn(text):
    digits=[int(char) for char in str(text) if char.isdigit()]
    if len(digits)<12:return False
    total=0
    for position,digit in enumerate(reversed(digits)):
        if position%2==1:
            digit*=2
            if digit>9:digit-=9
        total+=digit
    return total%10==0
def _card(value):
    if not _CARD_RX.match(value):return None
    digits="".join(char for char in value if char.isdigit())
    if not 13<=len(digits)<=19 or not luhn(digits) or len(set(digits))<2:return None
    return _match("card","likely","Payment card number",digits[:4]+"***"+digits[-2:],"Passes the Luhn check of payment card numbers: never stored",secret=True,loot_kind="",type="secret")
def _hash(value):
    if len(value)>1024 or (not value.startswith("$") and not _HEX_RX.match(value) and ":" not in value):return None
    from Cores.Services import hash_identify as _hash_identify
    found=_hash_identify.identify(value)
    if not found:return None
    best=found[0]
    names=[item["name"] for item in found[:3]]
    prefixed=best["score"]>=_hash_identify.HIGH
    level="sure" if prefixed else "likely" if best["score"]>=_hash_identify.MEDIUM else "maybe"
    if not prefixed and len(set(value.lower()))<6:return None
    reason=("A "+best["name"]+" hash" if prefixed else "A hash of "+str(len(value))+" hex characters, most likely "+" or ".join(names))+" (hashcat mode "+str(best["hashcat_mode"])+")"
    out=_match("hash",level,"Hash ("+best["name"]+")",mask(value) if prefixed else value.lower(),reason,hash_type=best["name"],hashcat_mode=best["hashcat_mode"],candidates=[{"name":item["name"],"hashcat_mode":item["hashcat_mode"],"confidence":item["confidence"]} for item in found[:5]])
    if prefixed:out.update(secret=True,loot_kind="hash",type="secret")
    return out
DETECTORS=(_secret,_jwt,_ip,_cidr,_url,_email,_mac,_cve,_asn,_handle,_tag,_hash,_card,_phone,_domain)
def clean_value(value):
    if not isinstance(value,str):
        if value is None or isinstance(value,(dict,list,tuple,bool)):raise ValueError("Give a text value to detect.")
        value=str(value)
    value=value.replace("\x00","").strip()
    if len(value)>VALUE_MAX:raise ValueError(f"Detect takes at most {VALUE_MAX} characters.")
    return value
def matches_of(value):
    found=[]
    if not value or ("\n" in value and not _PRIVATE_KEY_RX.search(value[:200])):return found
    for detector in DETECTORS:
        item=detector(value)
        if item is not None:found.append(item)
    found.sort(key=lambda item:CONFIDENCE_RANK[item["confidence"]])
    return found
def detect(value):return {"matches":matches_of(clean_value(value))}
def best(value,entity_only=False):
    try:found=matches_of(clean_value(value))
    except ValueError:return None
    for item in found:
        if not entity_only or item["entity_type"]:return item
    return None
def _strip_token(token):
    token=token.rstrip(".,:!?")
    return token.strip("*") if token.startswith("**") else token
def scan(text,limit=SCAN_ITEMS_MAX):
    if not isinstance(text,str):raise ValueError("Give some text to scan.")
    if len(text)>SCAN_MAX:raise ValueError("Scan at most 1 MB of text.")
    items=[];seen=set()
    def add(item,start,end,raw):
        key=(item["kind"],item["normalized"] if not item["secret"] else raw)
        if key in seen or len(items)>=limit:return
        seen.add(key)
        items.append(dict(item,start=start,end=end))
    position=0
    while True:
        begin=_PRIVATE_KEY_RX.search(text,position)
        if not begin:break
        finish=_PRIVATE_KEY_END_RX.search(text,begin.end())
        end=finish.end() if finish else len(text)
        add(_match("private_key","sure",PRIVATE_KEY_LABEL,"-----BEGIN***","A private key: kept in Loot, never in the graph",secret=True,loot_kind="key",type="secret"),begin.start(),end,text[begin.start():end])
        position=end
    spans=[(item["start"],item["end"]) for item in items]
    for found in _TOKEN_RX.finditer(text):
        if len(items)>=limit:break
        if any(start<=found.start()<end for start,end in spans):continue
        token=_strip_token(found.group(0))
        if len(token)<3 or len(token)>TOKEN_MAX:continue
        if "=" in token and not token.startswith("AccountKey="):
            tail=token.rsplit("=",1)[1]
            if len(tail)>=8 and (_secret(tail) or _jwt(tail)):token=tail
        start=found.start()+found.group(0).find(token)
        for detector in DETECTORS:
            if detector in (_phone,_card):continue
            item=detector(token)
            if item is None:continue
            if item["confidence"]=="sure" or (item["kind"]=="hash"):add(item,start,start+len(token),token)
            break
    for found in _SCAN_PHONE_RX.finditer(text):
        item=_phone(found.group(0))
        if item is not None and item["confidence"]=="sure":add(item,found.start(),found.end(),found.group(0))
    items.sort(key=lambda item:item["start"])
    return {"items":items,"truncated":len(items)>=limit}
def secrets_in(text):
    found=[]
    for item in scan(text)["items"]:
        if item["secret"]:found.append({"kind":item["kind"],"label":item["label"],"loot_kind":item.get("loot_kind",""),"start":item["start"],"end":item["end"],"value":text[item["start"]:item["end"]]})
    whole=text.strip()
    if not found and whole and "\n" not in whole:
        for detector in (_card,):
            item=detector(whole)
            if item is not None:found.append({"kind":item["kind"],"label":item["label"],"loot_kind":"","start":0,"end":len(text),"value":text})
    return found
def redact(text,secrets,mark="[redacted]"):
    out=text
    for item in sorted(secrets,key=lambda item:item["start"],reverse=True):out=out[:item["start"]]+mark+out[item["end"]:]
    return out
def tags_of(text,limit=20):
    out=[]
    for found in _TAGS_IN_TEXT_RX.finditer(str(text or "")[:20000]):
        tag="#"+found.group(1).lower()
        if tag not in out:out.append(tag)
        if len(out)>=limit:break
    return out
