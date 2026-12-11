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
IDENTITY_KINDS=("email","username")
EMAIL_MAX=254
USERNAME_MAX=64
_EMAIL_LOCAL=re.compile(r"^[a-z0-9_+'-](?:[a-z0-9._+'-]{0,62}[a-z0-9_+'-])?$")
_USERNAME=re.compile(r"^\w(?:[\w.-]{0,62}\w)?$")
_SEGMENT_SPLIT=re.compile(r"[;|&\n`()]+")
_NUMBER=re.compile(r"^\d+$")
WRAPPERS=frozenset(("sudo","env","wsl","python","python3","py","proxychains","proxychains4","torsocks","timeout","nice","nohup","bash","sh","zsh","cmd","powershell","pwsh","--","-c","/c"))
WRAPPER_VALUE_FLAGS=frozenset(("-d","--distribution","-u","--user","--cd","-n"))
IDENTITY_TOOLS={
    "sherlock":{"positional":"username","inputs":{},"values":frozenset(("--timeout","--site","--proxy","-p","--folderoutput","-fo","--output","-o","--json","-j")),"lists":frozenset()},
    "maigret":{"positional":"username","inputs":{},"values":frozenset(("--timeout","--retries","-n","--max-connections","--top-sites","--site","--tags","--proxy","--tor-proxy","--i2p-proxy","--db","-fo","--folderoutput","--cookies-jar-file","--id-type","-J","--json","--parse")),"lists":frozenset()},
    "holehe":{"positional":"email","inputs":{},"values":frozenset(("-T","--timeout")),"lists":frozenset()},
    "h8mail":{"positional":"","inputs":{"-t":"email","--targets":"email"},"values":frozenset(("-c","--config","-o","--output","-bc","--breachcomp","-lb","--local-breach","-gz","--gzip","-u","--url","-q","--custom-query","-ch","--chase")),"lists":frozenset(("-k","--apikey"))},
    "socialscan":{"positional":"auto","inputs":{},"values":frozenset(("--json","--proxy-list","--input","-i")),"lists":frozenset(("--platforms","-p"))},
    "whatsmyname":{"positional":"","inputs":{"-u":"username","--usernames":"username"},"values":frozenset(("-o","--output","-c","--category","-s","--sites")),"lists":frozenset()},
    "blackbird":{"positional":"","inputs":{"-u":"username","--username":"username","-e":"email","--email":"email"},"values":frozenset(("--timeout","--proxy","-f","--file")),"lists":frozenset()},
    "ghunt":{"positional":"email","inputs":{},"values":frozenset(("--json",)),"lists":frozenset()},
}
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
def email_of(text):
    text=str(text or "").strip().strip("<>").lower()
    if not text or len(text)>EMAIL_MAX or text.count("@")!=1:return None
    local,domain=text.split("@")
    if not _EMAIL_LOCAL.match(local):return None
    domain=hostname_of(domain)
    return local+"@"+domain if domain else None
def email_rule(text):
    text=str(text or "").strip().lower()
    if text.startswith("*@"):
        domain=hostname_of(text[2:])
        return "*@"+domain if domain else None
    if "*" in text:return None
    return email_of(text)
def username_of(text):
    text=str(text or "").strip()
    if text.startswith("@"):text=text[1:]
    text=text.lower()
    if not text or len(text)>USERNAME_MAX or not _USERNAME.match(text):return None
    return text
def identity_item(text,kind):
    if kind=="email":
        found=email_of(text)
        return {"kind":"email","host":found,"email":found,"email_domain":found.split("@",1)[1]} if found else None
    if kind=="username":
        found=username_of(text)
        return {"kind":"username","host":found,"username":found} if found else None
    return None
def _program_name(word):
    name=_strip(word).replace("\\","/").rsplit("/",1)[-1].lower()
    for suffix in (".exe",".py"):
        if name.endswith(suffix):name=name[:-len(suffix)]
    return name
def _input_kinds(inputs):
    if isinstance(inputs,dict):inputs=inputs.get("kinds")
    if isinstance(inputs,str):inputs=[inputs]
    kinds=[str(kind).strip().lower() for kind in inputs or [] if str(kind).strip().lower() in IDENTITY_KINDS] if isinstance(inputs,(list,tuple)) else []
    if not kinds:return ""
    return kinds[0] if len(kinds)==1 else "auto"
def _generic_program(words,program):
    skip=False
    for index,word in enumerate(words):
        name=_program_name(word)
        if program:
            if name==program:return index
            continue
        if skip:
            skip=False
            continue
        if name in WRAPPERS or "=" in word or _NUMBER.match(name):continue
        if word.startswith("-"):
            skip=word in WRAPPER_VALUE_FLAGS
            continue
        return index
    return None
def _identity_program(words,inputs):
    for index,word in enumerate(words):
        spec=IDENTITY_TOOLS.get(_program_name(word))
        if spec:return index,spec
    kind=_input_kinds(inputs)
    if not kind:return None,None
    program=_program_name(inputs.get("program")) if isinstance(inputs,dict) and inputs.get("program") else ""
    index=_generic_program(words,program)
    if index is None:return None,None
    return index,{"positional":kind,"inputs":{},"values":SKIP_VALUE_FLAGS,"lists":frozenset()}
def _identity_args(args,spec):
    mode=None
    for position,word in enumerate(args):
        if word.startswith("-") and len(word)>1 and not re.match(r"^-\d",word):
            flag,equals,value=word.partition("=")
            mode=None
            if flag in spec["inputs"]:
                if equals:yield position,value,spec["inputs"][flag]
                else:mode=("input",spec["inputs"][flag])
            elif not equals and flag in spec["lists"]:mode=("skip_many",None)
            elif not equals and flag in spec["values"]:mode=("skip_one",None)
            continue
        if mode and mode[0]=="skip_one":
            mode=None
            continue
        if mode and mode[0]=="skip_many":continue
        if mode and mode[0]=="input":yield position,word,mode[1]
        elif spec["positional"]:yield position,word,spec["positional"]
def _identity_of(word,kind):
    if any(mark in word for mark in ("$","{","}","%","*",SECRET_MARK)):return None
    token=_strip(word)
    if not token or len(token)>EMAIL_MAX:return None
    if kind in ("email","auto") and "@" in token:return identity_item(token,"email")
    if kind=="email" or "@" in token or _SCHEME.match(token) or _looks_like_path(token) or network_item(token):return None
    return identity_item(token,"username")
def identity_items(text,inputs=None):
    items=[];kept=[]
    for segment in _SEGMENT_SPLIT.split(str(text or "")):
        words=segment.split()
        index,spec=_identity_program(words,inputs)
        if spec is None:
            kept.append(segment)
            continue
        used=set()
        for position,word,kind in _identity_args(words[index+1:],spec):
            item=_identity_of(word,kind)
            if item:
                items.append(item);used.add(index+1+position)
        kept.append(" ".join(word for position,word in enumerate(words) if position not in used))
    return items," ; ".join(kept)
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
def _command_items(text,inputs):
    identities,rest=identity_items(text,inputs)
    yield from identities
    for token in tokens_of(rest):yield parse_token(token)
def extract(commands,secrets=(),limit=HOSTS_MAX,inputs=None):
    found=[];seen=set();capped=False
    for command in commands if isinstance(commands,(list,tuple)) else [commands]:
        for item in _command_items(mask_secrets(command,secrets),inputs):
            if not item or item.get("ignored"):continue
            key=(item["kind"],item["host"],(item.get("url") or {}).get("path"))
            if key in seen:continue
            if len(found)>=limit:
                capped=True
                break
            seen.add(key);found.append(item)
        if capped:break
    return {"items":found,"capped":capped}
