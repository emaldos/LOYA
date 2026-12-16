import codecs,json,re,ipaddress,uuid,threading,time,os
from datetime import datetime,timezone
from urllib.parse import urlsplit
from Cores.Services import flow_nodes as _flow_nodes
from Cores.Services import ai_element_rules as _element_rules
from Cores.Services.profiles.importers import nmap_xml as _nmap_xml
from Cores.Services.profiles.importers import recon as _recon
from Cores.Services.profiles.importers import osint as _osint
from Cores.Services.profiles.importers import screenshots as _screenshots
from Cores.Services.profiles.importers import active_directory as _active_directory
from Cores.Services.profiles.importers import wide as _wide
from Cores.Services import parsers as _parsers
SCAN_MAX=_flow_nodes.SCAN_MAX
HOSTS_MAX=_flow_nodes.ITEMS_MAX
PORTS_MAX=50000
FINDINGS_MAX=20000
HOST_FINDINGS_MAX=500
HOST_NAMES_MAX=50
PLAN_TTL_SECONDS=1800
PLANS_MAX=8
BINARY_MAX=SCAN_MAX*3//4-4096
FORMATS=("nmap","nmap_xml","nmap_grep","masscan_list","masscan_json","masscan_xml","nuclei","ffuf","httpx","subfinder","amass","assetfinder","dnsx","naabu","theharvester","crtsh","holehe","nessus","openvas","burp","zap","nikto","testssl","sslscan","gobuster","feroxbuster","theharvester_text","theharvester_xml","holehe_text","sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail","gowitness","aquatone","eyewitness","bloodhound","metasploit","kerberos","prowler","scoutsuite","mobsf","airodump","kismet","har")
FORMAT_LABELS={"nmap":"nmap (normal)","nmap_xml":"nmap XML","nmap_grep":"nmap grepable","masscan_list":"masscan list","masscan_json":"masscan JSON","masscan_xml":"masscan XML","nuclei":"nuclei JSONL","ffuf":"ffuf JSON","httpx":"httpx JSONL","subfinder":"subfinder (list or JSONL)","amass":"amass (list, JSON or graph)","assetfinder":"assetfinder list","dnsx":"dnsx JSONL","naabu":"naabu JSONL","theharvester":"theHarvester JSON","crtsh":"crt.sh JSON","holehe":"holehe CSV","nessus":"Nessus (.nessus v2)","openvas":"OpenVAS or Greenbone XML report","burp":"Burp Suite issues XML","zap":"OWASP ZAP report (XML or JSON)","nikto":"nikto (XML or JSON)","testssl":"testssl.sh JSON","sslscan":"sslscan XML","gobuster":"gobuster (dir or dns text)","feroxbuster":"feroxbuster (text or JSON)","theharvester_text":"theHarvester (terminal output)","theharvester_xml":"theHarvester XML","holehe_text":"holehe (terminal output)","sherlock":"sherlock (CSV or terminal output)","maigret":"maigret JSON report","spiderfoot":"SpiderFoot export (JSON or CSV)","recon_ng":"recon-ng JSON report","exiftool":"exiftool JSON (-j)","metagoofil":"metagoofil output","whois":"whois (domain or network)","dnsrecon":"dnsrecon JSON","asnmap":"asnmap JSONL","h8mail":"h8mail (CSV or JSON)","gowitness":"gowitness (JSONL or SQLite)","aquatone":"aquatone session JSON","eyewitness":"EyeWitness HTML report",**_active_directory.LABELS,**_wide.LABELS}
ELEMENT_MEANINGS=("IPv4","IPv6","Host","Ports","Domain","URL")
FAMILIES={"nmap":"nmap","nmap_xml":"nmap","nmap_grep":"nmap","masscan_list":"masscan","masscan_json":"masscan","masscan_xml":"masscan","nuclei":"nuclei","ffuf":"ffuf","httpx":"httpx","subfinder":"subfinder","amass":"amass","assetfinder":"assetfinder","dnsx":"dnsx","naabu":"naabu","theharvester":"theharvester","crtsh":"crtsh","holehe":"holehe","nessus":"nessus","openvas":"openvas","burp":"burp","zap":"zap","nikto":"nikto","testssl":"testssl","sslscan":"sslscan","gobuster":"gobuster","feroxbuster":"feroxbuster","theharvester_text":"theharvester","theharvester_xml":"theharvester","holehe_text":"holehe","sherlock":"sherlock","maigret":"maigret","spiderfoot":"spiderfoot","recon_ng":"recon_ng","exiftool":"exiftool","metagoofil":"metagoofil","whois":"whois","dnsrecon":"dnsrecon","asnmap":"asnmap","h8mail":"h8mail","gowitness":"gowitness","aquatone":"aquatone","eyewitness":"eyewitness","bloodhound":"bloodhound","metasploit":"metasploit","kerberos":"kerberos","prowler":"prowler","scoutsuite":"scoutsuite","mobsf":"mobsf","airodump":"airodump","kismet":"kismet","har":"har"}
RESCAN_FAMILIES=("nmap","masscan")
OSINT_FAMILIES=("theharvester","holehe","amass","subfinder","dnsx","crtsh","sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail")
OSINT_INFRA_FAMILIES=("amass","subfinder","dnsx","crtsh")
SCREENSHOT_FAMILIES=_screenshots.FORMATS
FALLBACK_SOURCE="osint"
HOST_STATUS={"up":"Up","down":"Down"}
SEVERITY_LABELS={"info":"Informational","low":"Low","medium":"Medium","high":"High","critical":"Critical"}
_plans={}
_plans_lock=threading.Lock()
_MASSCAN_LIST_RE=re.compile(r"^(open|closed)\s+(tcp|udp|sctp)\s+(\d{1,5})\s+(\S+)",re.I)
_MASSCAN_BANNER_RE=re.compile(r"^banner\s+(tcp|udp)\s+(\d{1,5})\s+(\S+)\s+\d+\s+(\S+)\s*(.*)$",re.I)
_MASSCAN_STDOUT_RE=re.compile(r"^Discovered\s+open\s+port\s+(\d{1,5})/(tcp|udp|sctp)\s+on\s+(\S+)",re.I)
_SEVERITIES=("info","low","medium","high","critical","unknown")
_HOSTNAME_RE=re.compile(r"[a-z0-9_](?:[a-z0-9_.-]{0,251}[a-z0-9_])?")
_NMAP_GREP_RE=re.compile(r"^Host:[ \t]+\S+[ \t]+\([^)\n]*\)[ \t]*(?:Status|Ports):",re.M)
_AMASS_GRAPH_RE=re.compile(r"^\S+ \(FQDN\) --> \w+ --> ",re.M)
_NAME_TOKEN_RE=re.compile(r"(?:\*\.)?(?:[a-z0-9_-]{1,63}\.)+[a-z0-9-]*[a-z][a-z0-9-]*\.?",re.I)
_DNS_KEYS=("a","aaaa","cname","resolver","mx","ns","txt","ptr","soa")
_HARVESTER_KEYS=("emails","hosts","ips","interesting_urls","asns","vhosts","linkedin_people","twitter_people","trello_urls","shodan")
_HTTPX_KEYS=("status_code","status-code","webserver","tech","content_length","content-length","title","input")
def _now():return datetime.now(timezone.utc).isoformat()
def _text(value,limit=300):return " ".join(str(value if value is not None else "").split())[:limit]
def _ip_or_empty(value):
    text=str(value or "").strip().strip("[]")
    try:return str(ipaddress.ip_address(text))
    except ValueError:return ""
def _check_size(text):
    if len(text)>SCAN_MAX:raise ValueError("The scan output is larger than %d MB."%(SCAN_MAX//(1024*1024)))
def _json_objects(text):
    stripped=text.strip()
    try:
        value=json.loads(stripped)
        return value if isinstance(value,list) else [value]
    except (ValueError,RecursionError):pass
    fixed=re.sub(r",\s*\]\s*$","]",stripped)
    if fixed!=stripped:
        try:
            value=json.loads(fixed)
            return value if isinstance(value,list) else [value]
        except (ValueError,RecursionError):pass
    out=[]
    for line in stripped.splitlines():
        line=line.strip().strip(",").strip()
        if not line.startswith("{"):continue
        try:value=json.loads(line)
        except (ValueError,RecursionError):continue
        out.append(value)
        if len(out)>=FINDINGS_MAX:break
    return out
def _looks_nuclei(item):
    return isinstance(item,dict) and any(key in item for key in ("template-id","templateID","template_id","matched-at","matched"))
def _json_format(first):
    if isinstance(first.get("results"),list) and ("commandline" in first or "config" in first):return "ffuf"
    if _looks_nuclei(first):return "nuclei"
    if "ip" in first and isinstance(first.get("ports"),list):return "masscan_json"
    if "name_value" in first and ("issuer_name" in first or "not_after" in first or "common_name" in first):return "crtsh"
    if "url" not in first and any(isinstance(first.get(key),list) for key in _HARVESTER_KEYS) and not any(key in first for key in ("host","name","port")):return "theharvester"
    if "url" in first and any(key in first for key in _HTTPX_KEYS):return "httpx"
    if "port" in first and ("ip" in first or "host" in first) and not isinstance(first.get("port"),list):return "naabu"
    if "host" in first and any(key in first for key in _DNS_KEYS):return "dnsx"
    if "host" in first and ("source" in first or "input" in first):return "subfinder"
    if "name" in first and ("domain" in first or "addresses" in first or "sources" in first or "tag" in first):return "amass"
    return ""
def _looks_name_list(head):
    lines=[line.strip() for line in head.splitlines()[:200] if line.strip() and not line.strip().startswith("#")]
    for line in lines:
        parts=[part for part in re.split(r"[\s,]+",line) if part]
        if not parts or len(line)>600 or not _NAME_TOKEN_RE.fullmatch(parts[0]) or not all(_ip_or_empty(part) for part in parts[1:]):return False
    return bool(lines)
def detect(text):
    text=str(text or "")
    _check_size(text)
    head=text.lstrip()[:20000]
    if not head:raise ValueError("The scan output is empty.")
    found=_active_directory.detect(head,text) or _wide.detect(head,text)
    if found:return found
    found=_parsers.detect(head)
    if found:return found
    found=_recon.detect_text(head) or _screenshots.detect(head,text) or _osint.detect(head,text)
    if found:return found
    if head.startswith("<?xml") or "<nmaprun" in head:return "masscan_xml" if re.search(r"<nmaprun[^>]*scanner=\"masscan\"",head) else "nmap_xml"
    if head[0] in "[{":
        items=_json_objects(text)
        first=next((item for item in items if isinstance(item,dict)),None)
        found=_json_format(first) if isinstance(first,dict) else ""
        if found:return found
        raise ValueError("This JSON is not output of a tool LOYA reads (masscan, nuclei, ffuf, httpx, subfinder, amass, dnsx, naabu, theHarvester, crt.sh, ZAP, nikto, testssl.sh, feroxbuster, maigret, SpiderFoot, recon-ng, exiftool, dnsrecon, asnmap, h8mail, gowitness, aquatone).")
    first_line=head.splitlines()[0].strip().lower()
    columns={cell.strip() for cell in first_line.split(",")}
    if {"name","domain","exists"}<=columns:return "holehe"
    for line in head.splitlines()[:200]:
        line=line.strip()
        if _MASSCAN_LIST_RE.match(line) or _MASSCAN_STDOUT_RE.match(line):return "masscan_list"
    if _NMAP_GREP_RE.search(text):return "nmap_grep"
    if re.search(r"Nmap scan report for|^PORT\s+STATE\s+SERVICE",text,re.M|re.I):return "nmap"
    if _AMASS_GRAPH_RE.search(head):return "amass"
    if _looks_name_list(head):return "subfinder"
    raise ValueError("LOYA could not tell which tool wrote this output. Pick the format by hand.")
def _port(port,proto,state,service="",version="",product=""):
    row=_flow_nodes._scan_port(port,proto,state,service,version)
    if row is not None:row["product"]=" ".join(str(product or "").split())[:120]
    return row
def _host(ip="",hostname=""):return {"ip":ip,"hostname":hostname,"hostnames":[hostname] if hostname else [],"state":"up","ports":[],"findings":[],"urls":[]}
def _clean_hostname(hostname):
    hostname=_text(hostname,255).lower().rstrip(".") if hostname else ""
    if not hostname or _ip_or_empty(hostname) or not _HOSTNAME_RE.fullmatch(hostname):return ""
    return hostname
class _Collector:
    def __init__(self):
        self.hosts={}
        self.port_total=0
        self.finding_total=0
        self.port_rows={}
    def host(self,ip="",hostname=""):
        ip=_ip_or_empty(ip)
        hostname=_text(hostname,255).lower().rstrip(".") if hostname else ""
        if hostname and _ip_or_empty(hostname):
            ip=ip or _ip_or_empty(hostname);hostname=""
        if hostname and not _HOSTNAME_RE.fullmatch(hostname):hostname=""
        key=ip or hostname
        if not key:return None
        found=self.hosts.get(key)
        if found is None and ip and hostname and hostname in self.hosts:
            found=self.hosts.pop(hostname);found["ip"]=ip;self.hosts[ip]=found
        if found is None:
            if len(self.hosts)>=HOSTS_MAX:return None
            found=self.hosts[key]=_host(ip,hostname)
        if hostname and not found["hostname"]:found["hostname"]=hostname
        self.add_name(found,hostname)
        return found
    def add_name(self,host,hostname):
        hostname=_clean_hostname(hostname)
        if host is None or not hostname:return
        if not host["hostname"]:host["hostname"]=hostname
        if hostname not in host["hostnames"] and len(host["hostnames"])<HOST_NAMES_MAX:host["hostnames"].append(hostname)
    def add_port(self,host,row):
        if host is None or row is None or self.port_total>=PORTS_MAX:return
        rows=self.port_rows.setdefault(id(host),{})
        existing=rows.get((row["port"],row["proto"]))
        if existing is not None:
            if row["state"]=="open":existing["state"]="open"
            for key in ("service","product","version"):
                if row.get(key) and not existing.get(key):existing[key]=row[key]
            return
        rows[(row["port"],row["proto"])]=row
        host["ports"].append(row);self.port_total+=1
    def add_finding(self,host,finding):
        if host is None or self.finding_total>=FINDINGS_MAX or len(host["findings"])>=HOST_FINDINGS_MAX:return
        host["findings"].append(finding);self.finding_total+=1
    def add_url(self,host,url):
        if host is None or not url:return
        if url not in host["urls"] and len(host["urls"])<50:host["urls"].append(url)
    def result(self,fmt):
        hosts=list(self.hosts.values())
        for host in hosts:host["ports"].sort(key=lambda row:(row["port"],row["proto"]))
        return {"format":fmt,"hosts":hosts,"host_count":len(hosts),"port_count":self.port_total,"finding_count":self.finding_total}
def _from_nmap(text,fmt):
    parsed=_flow_nodes.parse_scan(text,fmt)
    collector=_Collector()
    for raw in parsed["hosts"]:
        host=collector.host(raw.get("ip"),raw.get("hostname"))
        if host is None:continue
        if str(raw.get("state") or "up")!="up" and not host["ports"]:host["state"]=str(raw.get("state"))[:24]
        for row in raw.get("ports") or []:collector.add_port(host,dict(row,product=""))
    return collector.result(fmt)
def _from_nmap_xml(text,fmt):
    parsed=_nmap_xml.parse(text)
    collector=_Collector()
    for raw in parsed["hosts"]:
        names=[name for name in raw["hostnames"] if _clean_hostname(name)]
        host=collector.host(raw["ip"],names[0] if names else "")
        if host is None:continue
        for name in names[1:]:collector.add_name(host,name)
        smb=raw["smb"]
        for name in (smb.get("fqdn"),smb.get("netbios_name")):collector.add_name(host,name)
        if raw["state"]!="up" and not host["ports"]:host["state"]=raw["state"]
        for row in raw["ports"]:collector.add_port(host,_port(row["port"],row["proto"],row["state"],row["service"],row["version"],row["product"]))
        host["details"]={"mac":raw["mac"],"mac_vendor":raw["mac_vendor"],"os":raw["os"],"os_version":raw["os_version"],"cpes":raw["cpes"],"certificates":raw["certificates"],"smb":smb}
    extras=_parsers.nmap_scripts(text,collector)
    result=collector.result(fmt)
    result.update(records=extras["records"],fields=extras["fields"],warnings=extras["warnings"])
    result["scanned"]=parsed["scanned"]
    return result
def _with_extras(collector,fmt,extras):
    result=collector.result(fmt)
    result.update(records=extras["records"],fields=extras["fields"],warnings=extras["warnings"])
    result["record_count"]=sum(len(items) for items in extras["records"].values())
    for key in ("held","credentials","screenshots","loot","evidence"):
        if extras.get(key):result[key]=list(extras[key])
    return result
def _from_recon(text,fmt,options,module=_recon):
    collector=_Collector()
    return _with_extras(collector,fmt,module.parse(fmt,text,collector,options))
def parse_folder(folder,fmt="auto",options=None):
    collector=_Collector()
    found,extras=_screenshots.parse_folder(folder,collector,fmt if fmt in SCREENSHOT_FAMILIES else "auto",options)
    return _with_extras(collector,found,extras)
def is_osint(fmt):return FAMILIES.get(str(fmt or "")) in OSINT_FAMILIES
def without_secrets(parsed):
    out=dict(parsed or {})
    if out.get("credentials"):out["credentials"]=[dict(item,secret="[removed]") for item in out["credentials"] if isinstance(item,dict)]
    if out.get("loot"):out["loot"]=_active_directory.without_secrets(out["loot"])
    if out.get("evidence"):out["evidence"]=_wide.without_secrets(out["evidence"])
    return out
def _from_parser(text,fmt,options):
    collector=_Collector()
    extras=_parsers.run(fmt,text,collector,options)
    result=collector.result(fmt)
    result.update(records=extras["records"],fields=extras["fields"],warnings=extras["warnings"])
    return result
def _from_masscan_list(text):
    collector=_Collector()
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith("#"):continue
        match=_MASSCAN_LIST_RE.match(line)
        if match:
            collector.add_port(collector.host(match.group(4)),_port(match.group(3),match.group(2),match.group(1)))
            continue
        match=_MASSCAN_STDOUT_RE.match(line)
        if match:
            collector.add_port(collector.host(match.group(3)),_port(match.group(1),match.group(2),"open"))
            continue
        match=_MASSCAN_BANNER_RE.match(line)
        if match:collector.add_port(collector.host(match.group(3)),_port(match.group(2),match.group(1),"open",match.group(4),match.group(5)))
    return collector.result("masscan_list")
def _from_masscan_json(text):
    collector=_Collector()
    for item in _json_objects(text):
        if not isinstance(item,dict):continue
        host=collector.host(item.get("ip"))
        for row in item.get("ports") or []:
            if not isinstance(row,dict):continue
            service=row.get("service")
            name=service.get("name","") if isinstance(service,dict) else ""
            banner=service.get("banner","") if isinstance(service,dict) else ""
            collector.add_port(host,_port(row.get("port"),row.get("proto"),row.get("status") or ("open" if name else ""),name,banner))
    return collector.result("masscan_json")
def _url_parts(url):
    try:parts=urlsplit(str(url or "").strip())
    except ValueError:return None
    if parts.scheme not in ("http","https") or not parts.hostname:return None
    host=parts.hostname.lower().rstrip(".")
    address=_ip_or_empty(host)
    if not address and not _HOSTNAME_RE.fullmatch(host):return None
    try:port=parts.port
    except ValueError:port=None
    shown=("[%s]"%address if ":" in address else address) if address else host
    return {"scheme":parts.scheme,"host":address or host,"port":port or (443 if parts.scheme=="https" else 80),"base":"%s://%s%s"%(parts.scheme,shown,":%d"%port if port else "")}
def _from_nuclei(text):
    collector=_Collector()
    for item in _json_objects(text):
        if not _looks_nuclei(item):continue
        info=item.get("info") if isinstance(item.get("info"),dict) else {}
        matched=str(item.get("matched-at") or item.get("matched") or item.get("url") or item.get("host") or "")
        parts=_url_parts(matched) or _url_parts(item.get("url")) or _url_parts(item.get("host"))
        ip=_ip_or_empty(item.get("ip"))
        hostname=parts["host"] if parts else str(item.get("host") or "").split(":")[0]
        host=collector.host(ip or hostname,hostname)
        if host is None:continue
        if parts:
            collector.add_url(host,parts["base"])
            collector.add_port(host,_port(parts["port"],"tcp","open",parts["scheme"]))
        elif str(item.get("port") or "").isdigit():collector.add_port(host,_port(item.get("port"),"tcp","open"))
        severity=str(info.get("severity") or "unknown").lower()
        collector.add_finding(host,{"name":_text(info.get("name") or item.get("template-id") or item.get("templateID") or "Finding",200),"severity":severity if severity in _SEVERITIES else "unknown","template":_text(item.get("template-id") or item.get("templateID") or item.get("template_id"),120),"matched":_text(matched,500),"tool":"nuclei"})
    return collector.result("nuclei")
def _from_ffuf(text):
    collector=_Collector()
    items=_json_objects(text)
    data=next((item for item in items if isinstance(item,dict) and isinstance(item.get("results"),list)),None)
    if data is None:raise ValueError("This is not ffuf JSON output (no results list).")
    config=data.get("config") if isinstance(data.get("config"),dict) else {}
    for row in data["results"]:
        if not isinstance(row,dict):continue
        parts=_url_parts(row.get("url")) or _url_parts(config.get("url"))
        if not parts:continue
        host=collector.host(parts["host"],parts["host"])
        if host is None:continue
        collector.add_url(host,parts["base"])
        collector.add_port(host,_port(parts["port"],"tcp","open",parts["scheme"]))
        path=urlsplit(str(row.get("url") or "")).path or "/"
        collector.add_finding(host,{"name":_text("%s (%s)"%(path,row.get("status","")),200),"severity":"info","template":"","matched":_text(row.get("url"),500),"tool":"ffuf","status":row.get("status"),"length":row.get("length")})
    return collector.result("ffuf")
def parse(text,fmt="auto",options=None):
    text=str(text or "").replace("\r\n","\n")
    _check_size(text)
    if not text.strip() and isinstance(options,dict) and options.get("folder"):return parse_folder(options["folder"],fmt,options)
    if fmt not in FORMATS:fmt=detect(text)
    if fmt in ("nmap_xml","masscan_xml"):return _from_nmap_xml(text,fmt)
    if fmt in ("nmap","nmap_grep"):return _from_nmap(text,fmt)
    if fmt in _recon.PARSERS:return _from_recon(text,fmt,options)
    if fmt in _osint.PARSERS:return _from_recon(text,fmt,options,_osint)
    if fmt in _screenshots.PARSERS:return _from_recon(text,fmt,options,_screenshots)
    if fmt in _active_directory.PARSERS:return _from_recon(text,fmt,options,_active_directory)
    if fmt in _wide.PARSERS:return _from_recon(text,fmt,options,_wide)
    if fmt in _parsers.MODULES:return _from_parser(text,fmt,options)
    return {"masscan_list":_from_masscan_list,"masscan_json":_from_masscan_json,"nuclei":_from_nuclei,"ffuf":_from_ffuf}[fmt](text)
def _norm_options(options):
    options=options if isinstance(options,dict) else {}
    mode="skip" if str(options.get("mode") or "").lower()=="skip" else "merge"
    wanted=options.get("elements")
    elements=[name for name in ELEMENT_MEANINGS if wanted is None or name in [str(w) for w in wanted or []]]
    scope=[]
    for part in re.split(r"[\s,;]+",str(options.get("scope") or "")):
        if not part:continue
        try:scope.append(ipaddress.ip_network(part,strict=False))
        except ValueError:raise ValueError("The scope entry '%s' is not an IP address or CIDR range."%part[:60]) from None
    return {"mode":mode,"elements":elements,"scope":scope,"scope_text":", ".join(str(net) for net in scope)}
def _domain_of(hostname):
    if not hostname or _ip_or_empty(hostname):return ""
    labels=[label for label in hostname.split(".") if label]
    if len(labels)>=3:return ".".join(labels[1:])
    if len(labels)==2:return hostname
    return ""
def _split_values(value):return [part for part in re.split(r"[\s,;]+",str(value or "").strip().lower()) if part]
def _match_target(targets,host):
    ip=host["ip"];hostname=host["hostname"]
    for wanted in (ip,hostname):
        if not wanted:continue
        for target in targets:
            if str(target.get("name") or "").strip().lower()==wanted:return target
            if any(wanted in _split_values(value) for value in (target.get("values") or {}).values()):return target
    return None
def _scan_values(host):
    open_ports=sorted({row["port"] for row in host["ports"] if row["state"]=="open"})
    ip=host["ip"]
    return {"IPv4":ip if ip and ":" not in ip else "","IPv6":ip if ":" in ip else "","Host":host["hostname"],"Ports":",".join(str(port) for port in open_ports),"Domain":_domain_of(host["hostname"]),"URL":host["urls"][0] if host["urls"] else ""}
def _merge_ports(before,after):
    numbers=set()
    for part in _split_values(before)+_split_values(after):
        if part.isdigit():numbers.add(int(part))
        else:return after if not before else before+","+after
    return ",".join(str(number) for number in sorted(numbers))
def services_of(host):
    out=[]
    for row in host["ports"]:
        if row["state"]!="open":continue
        out.append({"port":row["port"],"proto":row["proto"] or "tcp","service":row["service"],"version":" ".join(part for part in (row.get("product",""),row["version"]) if part)})
    return out
def service_line(service):
    text="%s/%s"%(service.get("port"),service.get("proto") or "tcp")
    for key in ("service","version"):
        if service.get(key):text+=" "+str(service[key])
    return text
def plan(parsed,store,options=None):
    opts=_norm_options(options)
    keys=store.ordered_keys()
    element_for={meaning:_element_rules.match_element(meaning,keys) for meaning in ELEMENT_MEANINGS}
    targets=list(store.targets)
    rows=[];used_names={str(t.get("name") or "").strip().lower() for t in targets}
    for host in parsed.get("hosts") or []:
        key=host["ip"] or host["hostname"]
        row={"key":key,"ip":host["ip"],"hostname":host["hostname"],"state":host.get("state","up"),"services":services_of(host),"findings":host.get("findings") or [],"open_ports":sum(1 for p in host["ports"] if p["state"]=="open"),"action":"create","reason":"","target_id":"","target_name":"","changes":[]}
        if opts["scope"]:
            address=ipaddress.ip_address(host["ip"]) if host["ip"] else None
            if address is None:row.update(action="skip",reason="No IP address to check against the scope")
            elif not any(address.version==net.version and address in net for net in opts["scope"]):row.update(action="skip",reason="Outside the scope")
        if row["action"]=="create" and row["state"]!="up" and not row["open_ports"]:row.update(action="skip",reason="Host is "+row["state"])
        match=_match_target(targets,host)
        if match is not None:
            row["target_id"]=match.get("id");row["target_name"]=match.get("name")
            if row["action"]=="create":
                if opts["mode"]=="skip":row.update(action="skip",reason="Already a target")
                else:row["action"]="update"
        else:
            name=host["hostname"] or host["ip"]
            if name.lower() in used_names:name="%s (%s)"%(name,host["ip"] or len(rows)+1)
            used_names.add(name.lower())
            row["target_name"]=name
        before=(match.get("values") or {}) if match is not None else {}
        before_ci={str(k).lower():v for k,v in before.items()}
        values=_scan_values(host)
        for meaning in opts["elements"]:
            value=values.get(meaning) or ""
            if not value:continue
            element=element_for[meaning]["element"].strip("{}")
            old=str(before_ci.get(element.lower(),"") or "")
            new=_merge_ports(old,value) if meaning=="Ports" and old else value
            if new==old:continue
            row["changes"].append({"meaning":meaning,"element":element,"exists":bool(element_for[meaning]["exists"]),"before":old,"after":new})
        rows.append(row)
    summary={"create":sum(1 for r in rows if r["action"]=="create"),"update":sum(1 for r in rows if r["action"]=="update"),"skip":sum(1 for r in rows if r["action"]=="skip")}
    new_elements=sorted({c["element"] for r in rows if r["action"]!="skip" for c in r["changes"] if not c["exists"]},key=str.lower)
    return {"format":parsed.get("format"),"format_label":FORMAT_LABELS.get(parsed.get("format"),parsed.get("format")),"rows":rows,"summary":summary,"new_elements":new_elements,"options":{"mode":opts["mode"],"elements":opts["elements"],"scope":opts["scope_text"]},"host_count":parsed.get("host_count",len(rows)),"port_count":parsed.get("port_count",0),"finding_count":parsed.get("finding_count",0)}
def _remember(parsed):
    now=time.time()
    with _plans_lock:
        for plan_id in [pid for pid,item in _plans.items() if now-item["at"]>PLAN_TTL_SECONDS]:_plans.pop(plan_id,None)
        while len(_plans)>=PLANS_MAX:_plans.pop(min(_plans,key=lambda pid:_plans[pid]["at"]),None)
        plan_id=uuid.uuid4().hex
        _plans[plan_id]={"at":now,"parsed":parsed}
    return plan_id
def _recall(plan_id):
    with _plans_lock:
        item=_plans.get(str(plan_id or ""))
        if item is None or time.time()-item["at"]>PLAN_TTL_SECONDS:raise ValueError("This scan preview has expired. Load the scan again.")
        item["at"]=time.time()
        return item["parsed"]
def plan_screenshots(plan_id):return [dict(item) for item in _recall(plan_id).get("screenshots") or []]
def forget(plan_id):
    with _plans_lock:return _plans.pop(str(plan_id or ""),None) is not None
def decode_text(raw):
    if raw.startswith(codecs.BOM_UTF8):return raw[len(codecs.BOM_UTF8):].decode("utf-8","replace")
    if raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE):return raw.decode("utf-16","replace")
    return raw.decode("utf-8","replace")
def read_file(path):
    if os.path.getsize(path)>SCAN_MAX:raise ValueError("The scan file is larger than %d MB."%(SCAN_MAX//(1024*1024)))
    with open(path,"rb") as handle:return decode_import(handle.read())
def decode_import(raw):
    found=_active_directory.binary_text(raw,BINARY_MAX)
    return found if found is not None else decode_text(raw)
def preview(text,fmt,store,options=None,plan_id=""):
    if plan_id and not str(text or "").strip():parsed=_recall(plan_id)
    else:
        parsed=parse(text,fmt,options)
        plan_id=_remember(parsed)
    if isinstance(options,dict) and str(options.get("destination") or "")=="profile":return _profile_preview(parsed,store,options,plan_id)
    result=plan(parsed,store,options)
    result["plan_id"]=plan_id
    return result
def source_of(fmt):
    from Cores.Services.profiles import model as _model
    tool=FAMILIES.get(str(fmt or ""))
    if tool is None:return "api"
    return tool if tool in _model.SOURCES else FALLBACK_SOURCE
def _host_match(host):
    ip=host["ip"];match={}
    if ip:match["ipv6_addresses" if ":" in ip else "ipv4_addresses"]=ip
    if host["hostname"]:match["hostnames"]=host["hostname"]
    return match
def _host_ports(host,address):return [{"port":row["port"],"protocol":row["proto"] or "tcp","status":row["state"] or "unknown","service":row["service"],"product":row.get("product",""),"version":row["version"],"host_address":address} for row in host["ports"]]
def _in_scope(host,opts):
    if not opts["scope"]:return True
    if not host["ip"]:return False
    address=ipaddress.ip_address(host["ip"])
    return any(address.version==net.version and address in net for net in opts["scope"])
def _ffuf_application(applications,host,finding,match):
    for base in host["urls"] or []:
        record=applications.setdefault(base,{"match":{"urls":base},"fields":{"application_name":base,"urls":[base],"hosting_host":{"match":match}}})
        if finding.get("matched") and finding["matched"] not in record["fields"]["urls"]:record["fields"]["urls"].append(finding["matched"])
def _nuclei_finding(findings,finding,match):
    name=_text(finding.get("name") or "Finding",200)
    record=findings.setdefault(name.lower(),{"match":{"title":name},"fields":{"title":name,"status":"New","verification":"Observed","affected_hosts":[]}})
    severity=SEVERITY_LABELS.get(finding.get("severity"))
    if severity and "severity" not in record["fields"]:record["fields"]["severity"]=severity
    record["fields"]["affected_hosts"].append({"match":match})
    if "business_impact" not in record["fields"]:
        description=_finding_description(finding)
        if description:record["fields"]["business_impact"]=description
    if finding.get("solution") and "corrective_action" not in record["fields"]:record["fields"]["corrective_action"]=str(finding["solution"])[:4000]
def _finding_description(finding):
    parts=[str(finding.get("description") or "").strip()]
    cves=[str(cve) for cve in finding.get("cves") or []]
    if cves:parts.append("CVE ids: "+", ".join(cves))
    if finding.get("reference"):parts.append("Source: "+str(finding["reference"]))
    return "\n\n".join(part for part in parts if part)[:4000]
def _host_fields(host):
    ip=host["ip"]
    fields={"host_status":HOST_STATUS.get(host.get("state","up"),"Unknown")}
    if host["hostname"]:fields["host_name"]=host["hostname"]
    if ip:fields["ipv6_addresses" if ":" in ip else "ipv4_addresses"]=[ip]
    names=host.get("hostnames") or ([host["hostname"]] if host["hostname"] else [])
    if names:fields["hostnames"]=list(names)
    details=host.get("details") or {}
    smb=details.get("smb") or {}
    if details.get("mac"):fields["mac_addresses"]=[details["mac"]]
    if details.get("mac_vendor"):fields["manufacturer"]=details["mac_vendor"]
    if smb.get("os") or details.get("os"):fields["operating_system"]=smb.get("os") or details["os"]
    if details.get("os_version") and not smb.get("os"):fields["os_version"]=details["os_version"]
    if details.get("cpes"):fields["installed_software"]=list(details["cpes"])
    return fields
def _certificate_record(found,match):
    fields={"common_name":found["common_name"],"linked_host":{"match":match}}
    for key,field in (("names","subject_alt_names"),("issuer","issuer"),("valid_from","valid_from"),("valid_until","valid_until"),("sha256","sha256_fingerprint"),("configuration_status","configuration_status")):
        if found.get(key):fields[field]=found[key]
    record_match={"sha256_fingerprint":found["sha256"]} if found.get("sha256") else {}
    record_match["common_name"]=found["common_name"]
    return {"match":record_match,"fields":fields}
def _add_records(batch,section,items):
    if items:batch["records"].setdefault(section,[]).extend(items)
def _add_extras(batch,parsed):
    for section,items in (parsed.get("records") or {}).items():_add_records(batch,section,list(items))
    for path,items in (parsed.get("fields") or {}).items():batch["fields"].setdefault(path,[]).extend(items)
    batch["warnings"].extend(parsed.get("warnings") or [])
def profile_batch(parsed,options=None,label=""):
    opts=_norm_options(options)
    fmt=parsed.get("format")
    batch={"source":source_of(fmt),"format":fmt,"label":label or FORMAT_LABELS.get(fmt,fmt),"fields":{},"records":{},"ports":[],"warnings":[]}
    hosts=[];findings={};applications={};certificates=[];domains={};scanned_hosts=[]
    for host in parsed.get("hosts") or []:
        if not _in_scope(host,opts):continue
        if host.get("state","up")!="up" and not any(row["state"]=="open" for row in host["ports"]):continue
        match=_host_match(host)
        if not match:continue
        ip=host["ip"]
        hosts.append({"match":match,"fields":_host_fields(host)})
        scanned_hosts.append(match)
        batch["ports"].extend(dict(port,host_match=match) for port in _host_ports(host,ip or host["hostname"]))
        details=host.get("details") or {}
        certificates.extend(_certificate_record(found,match) for found in details.get("certificates") or [])
        domain=((details.get("smb") or {}).get("domain") or "").lower()
        if domain:domains.setdefault(domain,{"match":{"domain_name":domain},"fields":{"domain_name":domain}})
        for finding in host.get("findings") or []:
            if finding.get("tool")=="ffuf":_ffuf_application(applications,host,finding,match)
            else:_nuclei_finding(findings,finding,match)
    for section,items in (("hosts",hosts),("domains",list(domains.values())),("certificates",certificates),("findings",list(findings.values())),("applications",list(applications.values()))):_add_records(batch,section,items)
    _add_extras(batch,parsed)
    _wide.add_api_inventory(batch,FAMILIES.get(fmt))
    if FAMILIES.get(fmt) in RESCAN_FAMILIES and scanned_hosts:batch["rescan"]={"hosts":scanned_hosts,"scanned":parsed.get("scanned") or {}}
    for key in ("held","credentials"):
        if parsed.get(key):batch[key]=list(parsed[key])
    if is_osint(fmt):
        batch["confidence"]=_osint.TOOL_CONFIDENCE.get(FAMILIES[fmt],"unrated")
        batch["unchecked"]=True
        if FAMILIES[fmt] not in OSINT_INFRA_FAMILIES:batch["osint"]=True
        raw=(options or {}).get("raw_output") if isinstance(options,dict) else None
        if isinstance(raw,str) and raw.strip():batch["raw_output"]=raw[:SCAN_MAX]
    return batch
def _profile_preview(parsed,store,options,plan_id):
    from Cores.Services.profiles import ingest as _ingest
    target_id=str(options.get("target_id") or "").strip()
    if not target_id:raise ValueError("Choose the profile the scan goes into.")
    result=_ingest.preview(target_id,profile_batch(parsed,options),"operator",store,plan_id)
    result.update({"destination":"profile","format":parsed.get("format"),"format_label":FORMAT_LABELS.get(parsed.get("format"),parsed.get("format")),"host_count":parsed.get("host_count",0),"port_count":parsed.get("port_count",0),"finding_count":parsed.get("finding_count",0),"record_count":parsed.get("record_count",0),"held_count":len(parsed.get("held") or []),"credential_count":len(parsed.get("credentials") or []),"screenshot_count":len(parsed.get("screenshots") or [])})
    if parsed.get("loot"):result["loot_count"]=len(parsed["loot"])
    if parsed.get("evidence"):result["evidence_count"]=len(parsed["evidence"])
    return result
def _profile_apply(plan_id,choices,store):
    from Cores.Services.profiles import ingest as _ingest
    try:remembered=_recall(plan_id)
    except ValueError:remembered={}
    loot=remembered.get("loot") or [];evidence=remembered.get("evidence") or []
    summary=_ingest.apply(plan_id,choices,store)
    if loot:
        try:summary["loot"]=_active_directory.store_loot(loot,summary.get("target_id"),store.profile_id,summary.get("import_id",""),source_of(summary.get("format")))
        except ValueError as error:summary["loot"]={"added":0,"duplicates":0,"ids":[],"error":str(error)[:300]}
    if evidence:summary["evidence"]=_wide.store_evidence(evidence,str(choices.get("project_uid") or ""))
    forget(plan_id)
    return summary
def _ports_element(config):
    lower=config["builtin_names"].get("ports","")
    return config["elements"][lower]["name"] if lower in config["elements"] else ""
def _value_entries(row):
    from Cores.Services.profiles import import_log as _import_log
    profile=(row or {}).get("profile")
    if not isinstance(profile,dict):return
    for stored in (profile.get("fields") or {}).values():yield from _import_log._entries(stored)
    for records in (profile.get("records") or {}).values():
        for record in records or []:
            if not isinstance(record,dict):continue
            for stored in (record.get("fields") or {}).values():yield from _import_log._entries(stored)
    for stored in (profile.get("element_values") or {}).values():yield from _import_log._entries(stored)
def _value_ids(row):return {entry.get("id") for entry in _value_entries(row)}
def _ports_change(ports,source,fmt,keep_pinned,known_ids=None):
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import model as _model
    from Cores.Services.profiles import resolve as _resolve
    from Cores.Services.profiles import catalog as _catalog
    from Cores.Services.profiles import ingest as _ingest
    def change(work):
        written=[entry for entry in _value_entries(work) if entry.get("id") not in known_ids and not entry.get("import_id") and entry.get("source")==_model._source(source)] if known_ids is not None else []
        if not ports and not written:return None
        import_id=_model.add_import(work,source,fmt,FORMAT_LABELS.get(fmt,fmt),"operator")
        for entry in written:entry["import_id"]=import_id
        index=_ingest._RecordIndex(_model.ensure_profile(work))
        hosts=_catalog.section("hosts")
        linked=[]
        for port in ports:
            address=str(port.get("host_address") or "")
            record=index.find(hosts,{"ipv6_addresses" if ":" in address else "ipv4_addresses":address,"hostnames":address}) if address else None
            linked.append(dict(port,host_id=record["id"]) if record else port)
        result=_model.merge_ports(work,linked,source,import_id)
        _model.set_import_counts(work,import_id,{"values":len(written),"records":0,"ports":len(result["added"])+len(result["updated"]),"skipped":len(result["invalid"])})
        config=_element_config.load()
        name=_ports_element(config)
        pin=_model.ensure_profile(work)["defaults"].get(name.lower()) if name and keep_pinned else None
        if pin:
            state=_resolve.candidates(work,[name],config).get(name.lower()) or {}
            own=[candidate["id"] for candidate in state.get("candidates") or [] if candidate["origin"] not in ("choice","loot")]
            _model.set_default(work,name,own,pin.get("by") or "legacy_api")
        return result
    return change
def apply(plan_id,choices,store):
    choices=choices if isinstance(choices,dict) else {}
    if str(choices.get("destination") or "")=="profile":return _profile_apply(plan_id,choices,store)
    parsed=_recall(plan_id)
    result=plan(parsed,store,choices)
    include=choices.get("include")
    include=None if include is None else {str(key) for key in include}
    rows=[row for row in result["rows"] if row["action"]!="skip" and (include is None or row["key"] in include)]
    hosts={host["ip"] or host["hostname"]:host for host in parsed.get("hosts") or []}
    source=source_of(result["format"])
    added=[]
    for element in sorted({change["element"] for row in rows for change in row["changes"] if not change["exists"]},key=str.lower):
        if any(str(k).lower()==element.lower() for k in store.ordered_keys()):continue
        ok,message=store.add_key(element,0,True)
        if not ok:raise ValueError("Could not add the element {%s}: %s"%(element,message))
        added.append(element)
    created=0;updated=0;names=[];live_name="";live_key=str(choices.get("live") or "")
    for row in rows:
        target=next((t for t in store.targets if t.get("id")==row["target_id"]),None) if row["target_id"] else None
        values={change["element"]:change["after"] for change in row["changes"] if change["meaning"]!="Ports"}
        host=hosts.get(row["key"])
        ports=_host_ports(host,row["ip"] or row["hostname"]) if host and host["ports"] else []
        ports_change=_ports_change(ports,source,result["format"],any(change["meaning"]=="Ports" for change in row["changes"]),_value_ids(target)) if ports or values else None
        if target is not None:
            ok,message=store.upsert_target(target["id"],target["name"],target.get("status") or "not_used",values,None,None,source,ports_change)
            if not ok:raise ValueError("Could not update %s: %s"%(target["name"],message))
            updated+=1
        else:
            ok,message=store.upsert_target(None,row["target_name"],"not_used",values,None,"host",source,ports_change)
            if not ok:raise ValueError("Could not create %s: %s"%(row["target_name"],message))
            created+=1
            target=next((t for t in store.targets if str(t.get("name") or "").lower()==row["target_name"].lower()),None)
        if target is None:continue
        names.append(target["name"])
        if live_key and row["key"]==live_key and target.get("status")!="live":
            store.set_live_target(target["id"]);live_name=target["name"]
    return {"created":created,"updated":updated,"skipped":len(result["rows"])-len(rows),"elements_added":added,"targets":names,"live":live_name,"format":result["format"]}
