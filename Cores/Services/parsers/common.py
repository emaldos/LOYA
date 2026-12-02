import functools,io,json,re
import xml.etree.ElementTree as ElementTree
from urllib.parse import urlsplit
from defusedxml import DefusedXmlException
from defusedxml import ElementTree as SafeElementTree
from Cores.Services.parsers import nessus as _nessus
TEXT_MAX=4000
LINE_MAX=200
CVES_MAX=50
APPLICATIONS_MAX=2000
APPLICATION_URLS_MAX=1000
APPLICATION_EXTRA_MAX=200
CERTIFICATES_MAX=2000
NAMES_MAX=1000
HEAD_MAX=20000
SEVERITY_ORDER=("info","low","medium","high","critical")
DEFAULT_PORTS={"http":80,"https":443}
_CVE_RX=re.compile(r"\bCVE-\d{4}-\d{4,7}\b",re.I)
_ROOT_RX=re.compile(r"<([A-Za-z_][\w.:-]{0,100})([^>]{0,2000})")
_DOCTYPE_RX=re.compile(r"<!DOCTYPE\s[^\[>]*(?:\[(.*?)\]\s*)?>",re.S)
_PROLOG_RX=re.compile(r"\s*(?:<\?[^>]*\?>\s*|<!--.*?-->\s*)*",re.S)
_PRIVATE_KEY_RX=re.compile(r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]{0,40}PRIVATE KEY-----|\Z)",re.S)
_AUTH_HEADER_RX=re.compile(r"\b(Authorization|Proxy-Authorization|Cookie|Set-Cookie)\s*:\s*[^\r\n]*",re.I)
_SECRET_PAIR_RX=re.compile(r"\b(password|passwd|pwd|pass|secret|token|api[_-]?key|access[_-]?key|session(?:id)?)(\s*[=:]\s*)(\"[^\"]{0,500}\"|'[^']{0,500}'|[^\s&,;<]{1,500})",re.I)
_HOSTNAME_RX=re.compile(r"(?:\*\.)?[a-z0-9_](?:[a-z0-9_.-]{0,251}[a-z0-9_])?")
def scan():
    from Cores.Services import scan_import
    return scan_import
def redact(text):
    text=_PRIVATE_KEY_RX.sub("[private key removed]",text)
    text=_AUTH_HEADER_RX.sub(lambda match:match.group(1)+": [removed]",text)
    return _SECRET_PAIR_RX.sub(lambda match:match.group(1)+match.group(2)+"[removed]",text)
def clean_text(value,limit=TEXT_MAX):return _nessus.clean_text(redact(str(value if value is not None else "")[:limit*4]),limit)
def clean_line(value,limit=LINE_MAX):return " ".join(clean_text(value,limit*2).split())[:limit]
def plain(value,limit=300):return " ".join(str(value if value is not None else "").replace("\x00"," ").split())[:limit]
def join_text(*parts):return "\n\n".join(part for part in parts if part)
def cves_in(*texts):
    found=[]
    for text in texts:
        for match in _CVE_RX.findall(str(text or "")):
            value=match.upper()
            if value not in found:found.append(value)
            if len(found)>=CVES_MAX:return found
    return found
def severity_from_score(score):
    try:value=float(str(score if score is not None else "").strip())
    except ValueError:return ""
    if value!=value or value<0:return ""
    if value>=9:return "critical"
    if value>=7:return "high"
    if value>=4:return "medium"
    if value>0:return "low"
    return "info"
def finding(name,severity,tool,description="",solution="",cves=(),reference="",matched="",template=""):
    return {"name":clean_line(name) or "Finding","severity":severity if severity in SEVERITY_ORDER else "info","template":plain(template,120),"matched":plain(matched,500),"tool":tool,"description":clean_text(description),"solution":clean_text(solution),"cves":list(cves)[:CVES_MAX],"reference":plain(reference,300)}
def is_json(head):return str(head or "").lstrip("﻿ \t\r\n")[:1] in ("{","[")
def xml_root(head):
    text=str(head or "")[:HEAD_MAX].lstrip("﻿ \t\r\n")
    for _ in range(50):
        if text.startswith("<?"):
            end=text.find("?>");skip=2
        elif text.startswith("<!--"):
            end=text.find("-->");skip=3
        elif text.startswith("<!DOCTYPE"):
            match=_DOCTYPE_RX.match(text)
            end=match.end()-1 if match else -1;skip=1
        else:break
        if end<0:return "",""
        text=text[end+skip:].lstrip()
    match=_ROOT_RX.match(text)
    return (match.group(1),match.group(2)) if match else ("","")
def strip_doctype(text):
    head=text[:HEAD_MAX]
    match=_DOCTYPE_RX.search(head)
    if match is None or not _PROLOG_RX.fullmatch(head[:match.start()]):return text
    subset=match.group(1) or ""
    if re.search(r"<!ENTITY|%",subset,re.I):return text
    return text[:match.start()]+text[match.end():]
def iterate(text,label):
    data=io.BytesIO(strip_doctype(text).encode("utf-8","replace"))
    try:
        for event,element in SafeElementTree.iterparse(data,events=("start","end"),forbid_dtd=True,forbid_entities=True,forbid_external=True):yield event,element
    except DefusedXmlException:raise ValueError("The XML declares a DTD or an entity, so it was refused.") from None
    except (ElementTree.ParseError,LookupError,ValueError) as error:raise ValueError("The %s could not be read (%s). Was the file cut short?"%(label,str(error)[:200])) from None
def load_json(text,label):
    try:return json.loads(text.lstrip("﻿"))
    except (ValueError,RecursionError):pass
    items=[]
    for line in text.splitlines():
        line=line.strip().rstrip(",")
        if not line.startswith("{"):continue
        try:items.append(json.loads(line))
        except (ValueError,RecursionError):continue
    if not items:raise ValueError("The %s is not valid JSON. Was the file cut short?"%label)
    return items
def as_list(value):
    if isinstance(value,list):return value
    return [value] if isinstance(value,dict) else []
def as_text(value,limit=TEXT_MAX):
    if isinstance(value,(dict,list)):return ""
    return str(value if value is not None else "")[:limit*4]
def extras(records=None,fields=None,warnings=None):return {"records":{section:items for section,items in (records or {}).items() if items},"fields":{path:items for path,items in (fields or {}).items() if items},"warnings":list(warnings or [])}
@functools.lru_cache(maxsize=4096)
def _origin_parts(origin):
    parts=scan()._url_parts(origin)
    if parts:
        default=":%d"%DEFAULT_PORTS[parts["scheme"]]
        if parts["port"]==DEFAULT_PORTS[parts["scheme"]] and parts["base"].endswith(default):parts["base"]=parts["base"][:-len(default)]
    return parts
def url_parts(url):
    try:pieces=urlsplit(str(url or "").strip())
    except ValueError:return None
    found=_origin_parts("%s://%s"%(pieces.scheme.lower(),pieces.netloc))
    return dict(found) if found else None
def url_host(collector,url,cache=None):
    parts=url_parts(url)
    if not parts:return None,None
    if cache is not None and parts["base"] in cache:return cache[parts["base"]],parts
    hostname="" if scan()._ip_or_empty(parts["host"]) else parts["host"]
    host=collector.host(parts["host"],hostname)
    if host is not None:
        collector.add_url(host,parts["base"])
        collector.add_port(host,scan()._port(parts["port"],"tcp","open",parts["scheme"]))
    if cache is not None:cache[parts["base"]]=host
    return (host,parts) if host is not None else (None,None)
def full_url(parts,raw):
    text=plain(raw,2048).split("#",1)[0]
    if not text:return parts["base"]
    if text.startswith(("http://","https://")):
        found=url_parts(text)
        if not found or found["base"]!=parts["base"]:return ""
        try:pieces=urlsplit(text)
        except ValueError:return ""
        return parts["base"]+(pieces.path or "")+(("?"+pieces.query) if pieces.query else "")
    return parts["base"]+("" if text.startswith("/") else "/")+text
def hostname_ok(name):return bool(name) and bool(_HOSTNAME_RX.fullmatch(name)) and not scan()._ip_or_empty(name)
class Applications:
    def __init__(self,application_type="Website"):
        self.records={}
        self.hosts={}
        self.seen={}
        self.cache={}
        self.application_type=application_type
    def add(self,host,parts,url="",status=None,title=""):
        if host is None or parts is None:return
        base=parts["base"]
        record=self.records.get(base)
        if record is None:
            if len(self.records)>=APPLICATIONS_MAX:return
            name="%s (%s)"%(clean_line(title),base) if title else base
            record=self.records[base]={"match":{"urls":base},"fields":{"application_name":name[:300],"application_type":self.application_type,"urls":[base],"extra":[]}}
            self.hosts[base]=host
            self.seen[base]={base}
        fields=record["fields"];seen=self.seen[base]
        if url and url not in seen and len(fields["urls"])<APPLICATION_URLS_MAX:
            seen.add(url);fields["urls"].append(url)
        if url and status is not None and str(status).isdigit():
            value="%s %s"%(status,url)
            if ("extra",value) not in seen and len(fields["extra"])<APPLICATION_EXTRA_MAX:
                seen.add(("extra",value));fields["extra"].append({"label":"HTTP status","value":value})
    def items(self):
        out=[]
        for base,record in self.records.items():
            fields=record["fields"]
            if not fields["extra"]:fields.pop("extra")
            fields["hosting_host"]={"match":scan()._host_match(self.hosts[base])}
            out.append(record)
        return out
class Certificates:
    def __init__(self):self.records={}
    def add(self,host,common_name,names=(),issuer="",serial="",valid_from="",valid_until="",sha256="",status=""):
        common_name=plain(common_name,300).lower() if hostname_ok(plain(common_name,300).lower()) else plain(common_name,300)
        sha256=re.sub(r"[\s:]","",plain(sha256,200)).lower()
        if not re.fullmatch(r"[0-9a-f]{64}",sha256):sha256=""
        if not common_name and not sha256:return
        key=sha256 or common_name.lower()
        record=self.records.get(key)
        if record is None:
            if len(self.records)>=CERTIFICATES_MAX:return
            match={"sha256_fingerprint":sha256} if sha256 else {}
            match["common_name"]=common_name or sha256
            record=self.records[key]={"match":match,"fields":{"common_name":common_name or sha256},"host":host}
        fields=record["fields"]
        sans=[name for name in (plain(name,253).lower().rstrip(".") for name in names) if hostname_ok(name)]
        if sans:
            current=fields.setdefault("subject_alt_names",[])
            for name in sans:
                if name not in current and len(current)<NAMES_MAX:current.append(name)
        for field,value in (("issuer",plain(issuer,300)),("serial_number",plain(serial,300)),("valid_from",valid_from),("valid_until",valid_until),("sha256_fingerprint",sha256)):
            if value and not fields.get(field):fields[field]=value
        if status and fields.get("configuration_status") in (None,"Good","Unknown"):fields["configuration_status"]=status
    def items(self):
        out=[]
        for record in self.records.values():
            fields=dict(record["fields"])
            if record["host"] is not None:fields["linked_host"]={"match":scan()._host_match(record["host"])}
            out.append({"match":record["match"],"fields":fields})
        return out
