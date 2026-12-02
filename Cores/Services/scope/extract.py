import ipaddress,re
from urllib.parse import urlsplit
HOSTS_MAX=200
TEXT_MAX=20000
SECRET_MARK="LOYASECRET"
SKIP_VALUE_FLAGS=frozenset(("-oX","-oA","-oN","-oG","-oS","-oJ","-oH","-o","--output","--output-file","--outfile","-of","--out","--log","--logfile","-w","--wordlist","--wordlists","-W","-P","-U","-C","-L","-l","-p","-iL","--input","--input-file","--list","--passwords","--usernames","--password","--pass","--user-list","--pass-list","--hash","--hashes","--cookie","--data","-H","--header","--user-agent","-A"))
FILE_EXTENSIONS=frozenset(("txt","lst","list","xml","json","csv","tsv","log","nmap","gnmap","html","htm","pcap","pcapng","ovpn","conf","cfg","ini","yaml","yml","py","sh","ps1","psm1","bat","cmd","exe","dll","msi","zip","gz","tgz","bz2","xz","7z","rar","tar","kirbi","ccache","hash","hashes","pot","potfile","key","pem","crt","cer","der","pfx","p12","jks","md","rst","js","ts","rb","pl","php","asp","aspx","jsp","war","jar","class","c","cpp","h","go","rs","java","sqlite","db","bak","old","tmp","out","dat","bin","img","iso","vmdk","ova","doc","docx","xls","xlsx","ppt","pptx","pdf","png","jpg","jpeg","gif","svg","ico","bmp","rdp","ps","so","ko","lnk","sys","toml","lock","env"))
_TOKEN_SPLIT=re.compile(r"[\s;|&<>()`]+")
_HOSTNAME=re.compile(r"^(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z][a-z0-9-]{0,22}[a-z0-9]$")
_LAST_OCTET_RANGE=re.compile(r"^(\d{1,3}\.\d{1,3}\.\d{1,3}\.)(\d{1,3})-(\d{1,3})$")
_DRIVE=re.compile(r"^[a-zA-Z]:[\\/]")
_SCHEME=re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]{1,15}://")
_PORT=re.compile(r"^\d{1,5}$")
def _ignored_address(address):return address.is_loopback or address.is_unspecified or address.is_link_local or address.is_multicast
def ip_item(text):
    try:address=ipaddress.ip_address(text)
    except ValueError:return None
    if _ignored_address(address):return {"ignored":True}
    value=int(address)
    return {"kind":"ip","host":address.compressed.lower(),"network":(address.version,value,value)}
def cidr_item(text):
    if "/" not in text:return None
    try:network=ipaddress.ip_network(text,strict=False)
    except ValueError:return None
    if network.prefixlen==network.max_prefixlen:return ip_item(str(network.network_address))
    if _ignored_address(network.network_address) and _ignored_address(network.broadcast_address):return {"ignored":True}
    return {"kind":"cidr","host":network.compressed.lower(),"network":(network.version,int(network.network_address),int(network.broadcast_address))}
def range_item(text):
    match=_LAST_OCTET_RANGE.match(text)
    if match:first,last=match.group(1)+match.group(2),match.group(1)+match.group(3)
    elif text.count("-")==1:first,last=text.split("-")
    else:return None
    try:start,end=ipaddress.ip_address(first),ipaddress.ip_address(last)
    except ValueError:return None
    if start.version!=end.version or int(end)<int(start):return None
    if _ignored_address(start) and _ignored_address(end):return {"ignored":True}
    return {"kind":"range","host":start.compressed+"-"+end.compressed,"network":(start.version,int(start),int(end))}
def network_item(text):
    text=str(text or "").strip()
    return cidr_item(text) or range_item(text) or ip_item(text)
def hostname_of(text):
    name=str(text or "").strip().lower().rstrip(".")
    if not name or name=="localhost" or name.endswith(".localhost") or not _HOSTNAME.match(name):return None
    if name.rsplit(".",1)[-1] in FILE_EXTENSIONS:return None
    return name
def _host_item(text,port=None):
    host=str(text or "").strip()
    if host.startswith("[") and "]" in host:host=host[1:host.index("]")]
    found=network_item(host)
    if found:
        if port is not None and found.get("kind"):found["port"]=port
        return found
    name=hostname_of(host)
    if not name:return None
    item={"kind":"hostname","host":name,"hostname":name}
    if port is not None:item["port"]=port
    return item
def _url_item(text):
    try:parts=urlsplit(text)
    except ValueError:return None
    host=(parts.hostname or "").lower()
    if not host:return None
    try:port=parts.port
    except ValueError:port=None
    found=_host_item(host,port)
    if not found or found.get("ignored"):return found
    if found["kind"] not in ("ip","hostname"):return None
    scheme=parts.scheme.lower()
    origin=scheme+"://"+(("["+host+"]") if ":" in host else host)+(":"+str(port) if port else "")
    path=parts.path or "/"
    found.update({"kind":"url","url":{"scheme":scheme,"host":host,"port":port or {"http":80,"https":443}.get(scheme),"path":path},"host":origin})
    return found
def _strip(token):
    token=token.strip().strip("'\"")
    if token.startswith("[") and "]" in token:return token.rstrip(".,;:)'\"")
    while token and token[-1] in ".,;:)]}'\"":token=token[:-1]
    while token and token[0] in "([{'\"":token=token[1:]
    return token
def _looks_like_path(token):
    if token.startswith(("./","../","~",".\\","..\\")) or _DRIVE.match(token):return True
    if token.startswith("/") and not token.startswith("//"):return True
    if token.startswith("\\") and not token.startswith("\\\\"):return True
    first_dot=token.find(".")
    for separator in ("/","\\"):
        at=token.find(separator)
        if at!=-1 and (first_dot==-1 or at<first_dot):return True
    return False
def parse_token(token):
    token=_strip(token)
    if _SCHEME.match(token):
        scheme,_sep,rest=token.partition("://")
        authority,slash,path=rest.partition("/")
        path=re.split(r"[?#]",path,maxsplit=1)[0]
        if any(mark in path for mark in ("$","{","}","%","*",SECRET_MARK)):path=""
        token=scheme+"://"+re.split(r"[?#]",authority.rsplit("@",1)[-1],maxsplit=1)[0]+slash+path
    if not token or len(token)>2048 or any(mark in token for mark in ("$","{","}","%","*",SECRET_MARK)):return None
    if _SCHEME.match(token):return _url_item(token)
    if token.startswith(("//","\\\\")):
        rest=token.lstrip("/\\")
        return _host_item(re.split(r"[\\/]",rest,maxsplit=1)[0]) if rest else None
    if "@" in token:token=token.rsplit("@",1)[1]
    if not token:return None
    found=cidr_item(token)
    if found:return found
    if _looks_like_path(token):return None
    if "/" in token:
        head=token.split("/",1)[0]
        found=_host_item(head) if hostname_of(head) or ip_item(head) else None
        return found
    found=range_item(token) or ip_item(token)
    if found:return found
    if token.startswith("["):
        close=token.find("]")
        if close>0:
            rest=token[close+1:]
            port=int(rest[1:]) if rest.startswith(":") and _PORT.match(rest[1:]) else None
            return _host_item(token[1:close],port)
    if token.count(":")==1:
        host,port=token.split(":")
        if _PORT.match(port):return _host_item(host,int(port))
        return None
    return _host_item(token)
def mask_secrets(text,secrets):
    text=str(text or "")[:TEXT_MAX]
    for secret in sorted({str(value) for value in secrets or () if str(value or "").strip()},key=len,reverse=True):text=text.replace(secret,SECRET_MARK)
    return text
def tokens_of(text):
    words=[word for word in _TOKEN_SPLIT.split(text) if word]
    out=[];skip=False
    for word in words:
        if skip:
            skip=False
            continue
        if word.startswith("-") and len(word)>1 and not re.match(r"^-\d",word):
            flag,equals,value=word.partition("=")
            if equals:
                if flag not in SKIP_VALUE_FLAGS:out.extend(part for part in value.split(",") if part)
                continue
            if flag in SKIP_VALUE_FLAGS:skip=True
            continue
        out.extend(part for part in (word.split(",") if not _SCHEME.match(word) else [word]) if part)
    return out
def extract(commands,secrets=(),limit=HOSTS_MAX):
    found=[];seen=set();capped=False
    for command in commands if isinstance(commands,(list,tuple)) else [commands]:
        for token in tokens_of(mask_secrets(command,secrets)):
            item=parse_token(token)
            if not item or item.get("ignored"):continue
            key=(item["kind"],item["host"],(item.get("url") or {}).get("path"))
            if key in seen:continue
            if len(found)>=limit:
                capped=True
                break
            seen.add(key);found.append(item)
        if capped:break
    return {"items":found,"capped":capped}
