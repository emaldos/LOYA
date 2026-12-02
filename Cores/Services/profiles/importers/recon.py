import csv,io,os,re
from Cores.Services.profiles import values as _values
NAMES_MAX=10000
TECH_MAX=50
URLS_MAX=50
SANS_MAX=1000
CERTIFICATES_MAX=2000
EMAILS_MAX=2000
ACCOUNTS_MAX=2000
SECOND_LEVEL_LABELS=("co","com","net","org","gov","edu","ac","or","ne","go")
PERSONAL_MAIL_DOMAINS=("gmail.com","googlemail.com","yahoo.com","hotmail.com","outlook.com","live.com","msn.com","icloud.com","me.com","aol.com","proton.me","protonmail.com","gmx.com","gmx.net","gmx.de","mail.ru","yandex.ru","yandex.com","qq.com","163.com","126.com","zoho.com")
PLATFORMS={"linkedin.com":"LinkedIn","facebook.com":"Facebook","twitter.com":"X","x.com":"X","instagram.com":"Instagram","youtube.com":"YouTube","tiktok.com":"TikTok","github.com":"GitHub","gitlab.com":"GitLab","bitbucket.org":"Bitbucket"}
WILDCARD_REASON="A wildcard name, not a subdomain: it was not imported"
WILDCARD_ON_CERTIFICATE_REASON="A wildcard name: kept on the certificate, not added as a subdomain"
PERSONAL_REASON="A personal mailbox, not a work email: it was not imported"
_AMASS_LINE_RX=re.compile(r"^(\S+)\s+\(FQDN\)\s+-->\s+(\w+)\s+-->\s+(\S+)\s+\((\w+)\)")
_EMAIL_RX=re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_DATE_RX=re.compile(r"(\d{4}-\d{2}-\d{2})")
def _scan():
    from Cores.Services import scan_import
    return scan_import
def _text(value,limit=300):return " ".join(str(value if value is not None else "").split())[:limit]
def _list(value):return value if isinstance(value,list) else []
def _date(value):
    match=_DATE_RX.search(str(value or ""))
    return match.group(1) if match else ""
def apex(name):
    labels=[label for label in str(name or "").lstrip("*.").split(".") if label]
    if len(labels)<2:return ""
    if len(labels)>=3 and len(labels[-1])==2 and labels[-2] in SECOND_LEVEL_LABELS:return ".".join(labels[-3:])
    return ".".join(labels[-2:])
def is_personal_email(email):return str(email or "").rpartition("@")[2].lower() in PERSONAL_MAIL_DOMAINS
def _domain_value(raw):
    value,error,_warning=_values.normalize("domain_list",_text(raw,260).lower().rstrip("."))
    return (value,"") if not error else ("",error)
def _extras(records=None,fields=None,warnings=None):return {"records":{section:items for section,items in (records or {}).items() if items},"fields":{path:items for path,items in (fields or {}).items() if items},"warnings":list(warnings or [])}
class Names:
    def __init__(self,path="network.subdomains"):
        self.path=path
        self.names=[]
        self.seen=set()
        self.roots=[]
        self.warnings=[]
        self.warned=set()
    def _warn(self,value,reason):
        if value in self.warned:return
        self.warned.add(value)
        self.warnings.append({"path":self.path,"value":value,"reason":reason})
    def add(self,raw,wildcard_reason=WILDCARD_REASON):
        text=_text(raw,260).lower().rstrip(".")
        if not text:return ""
        value,error=_domain_value(text)
        if _scan()._ip_or_empty(text):error="An IP address, not a name"
        if error:
            self._warn(text,error);return ""
        if value.startswith("*."):
            self._warn(value,wildcard_reason);return ""
        if value not in self.seen and len(self.names)<NAMES_MAX:
            self.seen.add(value);self.names.append(value)
        return value
    def root(self,raw):
        value,error=_domain_value(raw) if _text(raw) else ("","empty")
        if not error and not value.startswith("*.") and value not in self.roots:self.roots.append(value)
    def root_of(self,name):return next((root for root in self.roots if name==root or name.endswith("."+root)),"") or apex(name)
    def extras(self):
        groups={}
        for name in self.names:
            root=self.root_of(name)
            if not root:continue
            subdomains=groups.setdefault(root,[])
            if name!=root:subdomains.append(name)
        records=[]
        for root,subdomains in groups.items():
            fields={"domain_name":root}
            if subdomains:fields["subdomains"]=subdomains
            records.append({"match":{"domain_name":root},"fields":fields})
        return _extras({"domains":records},{"network.subdomains":[name for subdomains in groups.values() for name in subdomains]},self.warnings)
def _add_address(collector,address,name):
    ip=_scan()._ip_or_empty(address)
    if ip:collector.host(ip,name)
def subdomains(text,collector,options=None):
    names=Names()
    if text.lstrip()[:1] in ("{","["):
        for item in _scan()._json_objects(text):
            if not isinstance(item,dict):continue
            name=names.add(item.get("host") or item.get("name"))
            names.root(item.get("input") or item.get("domain"))
            for address in _list(item.get("addresses")):
                if name:_add_address(collector,address.get("ip") if isinstance(address,dict) else address,name)
            for address in _list(item.get("ip"))+_list(item.get("a"))+_list(item.get("aaaa")):
                if name:_add_address(collector,address,name)
        return names.extras()
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith("#"):continue
        match=_AMASS_LINE_RX.match(line)
        if match:
            name=names.add(match.group(1))
            if name and match.group(4)=="IPAddress":_add_address(collector,match.group(3),name)
            elif match.group(4)=="FQDN" and match.group(2)=="cname_record" and apex(match.group(3))==apex(name):names.add(match.group(3))
            continue
        if "-->" in line:continue
        parts=[part for part in re.split(r"[\s,]+",line) if part]
        name=names.add(parts[0])
        for address in parts[1:]:
            if name:_add_address(collector,address,name)
    return names.extras()
def httpx(text,collector,options=None):
    scan=_scan()
    applications={}
    for item in scan._json_objects(text):
        if not isinstance(item,dict) or item.get("failed") is True:continue
        url=_text(item.get("url"),2048)
        parts=scan._url_parts(url)
        if not parts:continue
        addresses=[item.get("host_ip"),item.get("ip"),item.get("host")]+_list(item.get("a"))+_list(item.get("aaaa"))
        ip=next((scan._ip_or_empty(address) for address in addresses if scan._ip_or_empty(address)),"")
        hostname="" if scan._ip_or_empty(parts["host"]) else parts["host"]
        host=collector.host(ip or parts["host"],hostname)
        if host is None:continue
        webserver=_text(item.get("webserver"),120)
        collector.add_url(host,parts["base"])
        collector.add_port(host,scan._port(parts["port"],"tcp","open",parts["scheme"],"",webserver))
        record=applications.get(parts["base"])
        if record is None:
            title=_text(item.get("title"),200)
            name="%s (%s)"%(title,parts["base"]) if title else parts["base"]
            record=applications[parts["base"]]={"match":{"urls":parts["base"]},"fields":{"application_name":name[:300],"application_type":"Website","urls":[parts["base"]],"hosting_host":{"match":scan._host_match(host)},"technology_stack":[],"extra":[]}}
        fields=record["fields"]
        full=url.split("#",1)[0]
        if full!=parts["base"] and full not in fields["urls"] and len(fields["urls"])<URLS_MAX:fields["urls"].append(full)
        for technology in [_text(entry,100) for entry in _list(item.get("tech")) if isinstance(entry,str)]+[webserver]:
            if technology and technology not in fields["technology_stack"] and len(fields["technology_stack"])<TECH_MAX:fields["technology_stack"].append(technology)
        status=item.get("status_code",item.get("status-code"))
        if str(status).isdigit():
            extra={"label":"HTTP status","value":"%s %s"%(status,full)}
            if extra not in fields["extra"] and len(fields["extra"])<URLS_MAX:fields["extra"].append(extra)
    for record in applications.values():
        for key in ("technology_stack","extra"):
            if not record["fields"][key]:record["fields"].pop(key)
    return _extras({"applications":list(applications.values())})
def dnsx(text,collector,options=None):
    for item in _scan()._json_objects(text):
        if not isinstance(item,dict):continue
        name=_text(item.get("host"),255)
        for address in _list(item.get("a"))+_list(item.get("aaaa")):_add_address(collector,address,name)
    return _extras()
def naabu(text,collector,options=None):
    scan=_scan()
    for item in scan._json_objects(text):
        if not isinstance(item,dict):continue
        port=item.get("port");protocol=item.get("protocol") or "tcp"
        if isinstance(port,dict):
            raw_protocol=port.get("Protocol",port.get("protocol"))
            protocol=raw_protocol if isinstance(raw_protocol,str) else {0:"tcp",1:"udp"}.get(raw_protocol,"tcp")
            port=port.get("Port",port.get("port"))
        ip=scan._ip_or_empty(item.get("ip"))
        name=_text(item.get("host"),255)
        host=collector.host(ip or name,"" if scan._ip_or_empty(name) else name)
        collector.add_port(host,scan._port(port,protocol,"open"))
    return _extras()
def _work_employee(email,warnings,path):
    if is_personal_email(email):
        warnings.append({"path":path,"value":email,"reason":PERSONAL_REASON});return None
    return {"match":{"work_emails":email},"fields":{"work_emails":[email]}}
def theharvester(text,collector,options=None):
    scan=_scan()
    data=next((item for item in scan._json_objects(text) if isinstance(item,dict)),None)
    if data is None:raise ValueError("This is not theHarvester JSON output.")
    warnings=[];employees=[];seen=set()
    for raw in _list(data.get("emails")):
        email=_text(raw,254).lower()
        if not email or email in seen or len(employees)>=EMAILS_MAX:continue
        seen.add(email)
        employee=_work_employee(email,warnings,"employees.work_emails")
        if employee:employees.append(employee)
    hostnames=[]
    for raw in _list(data.get("hosts")):
        name,_separator,rest=_text(raw,1000).partition(":")
        name=name.strip().lower().rstrip(".")
        if not name:continue
        if name not in hostnames and len(hostnames)<NAMES_MAX:hostnames.append(name)
        for address in re.split(r"[\s,]+",rest):_add_address(collector,address,name)
    return _extras({"employees":employees},{"network.hostnames":hostnames},warnings)
def crtsh(text,collector,options=None):
    items=[item for item in _scan()._json_objects(text) if isinstance(item,dict) and "name_value" in item]
    if not items:raise ValueError("This is not crt.sh JSON output (no name_value).")
    names=Names()
    groups={}
    for item in items:
        sans=[]
        for part in str(item.get("name_value") or "").split("\n"):
            value,error=_domain_value(part)
            if error or value in sans:continue
            sans.append(value)
            names.add(value,WILDCARD_ON_CERTIFICATE_REASON)
        common=_text(item.get("common_name"),300).lower() or (sans[0] if sans else "")
        if not common:continue
        group=groups.get(common)
        if group is None:
            if len(groups)>=CERTIFICATES_MAX:continue
            group=groups[common]={"names":[],"valid_until":""}
        for value in sans:
            if value not in group["names"] and len(group["names"])<SANS_MAX:group["names"].append(value)
        valid_until=_date(item.get("not_after"))
        if not group["valid_until"] or valid_until>group["valid_until"]:
            group.update(issuer=_text(item.get("issuer_name"),300),serial=_text(item.get("serial_number"),300),valid_from=_date(item.get("not_before")),valid_until=valid_until)
    records=[]
    for common,group in groups.items():
        fields={"common_name":common}
        for key,field in (("names","subject_alt_names"),("issuer","issuer"),("serial","serial_number"),("valid_from","valid_from"),("valid_until","valid_until")):
            if group.get(key):fields[field]=group[key]
        domain=apex(common) if "." in common and "@" not in common else ""
        if domain:
            names.root(domain);names.add(domain)
            fields["linked_domain"]={"match":{"domain_name":domain}}
        records.append({"match":{"common_name":common},"fields":fields})
    out=names.extras()
    out["records"]["certificates"]=records
    return out
def _option_email(options):
    options=options if isinstance(options,dict) else {}
    for key in ("email","label","file_name"):
        text=re.sub(r"_results(?:\.csv)?$","",re.sub(r"^.*?holehe_\d+_","",os.path.basename(str(options.get(key) or ""))))
        match=_EMAIL_RX.search(text)
        if match:
            value,error,_warning=_values.normalize("email",match.group(0))
            if not error:return value.lower()
    return ""
def _csv_rows(text):
    try:return [row for row in csv.reader(io.StringIO(text)) if any(cell.strip() for cell in row)]
    except csv.Error as error:raise ValueError("The CSV file could not be read (%s)."%error) from None
def holehe(text,collector,options=None):
    rows=_csv_rows(text)
    header=[cell.strip().lower() for cell in rows[0]] if rows else []
    if "name" not in header or "exists" not in header:raise ValueError("This is not holehe CSV output (no name and exists columns).")
    default_email=_option_email(options)
    accounts=[];employees={};warnings=[]
    for row in rows[1:]:
        cells={header[position]:_text(cell,300) for position,cell in enumerate(row) if position<len(header)}
        if cells.get("exists","").lower() not in ("true","1","yes"):continue
        found=_EMAIL_RX.search(cells.get("email","")) or _EMAIL_RX.search(default_email)
        if found is None:raise ValueError("The holehe CSV does not name the email it checked. Enter that email and load it again.")
        email=found.group(0).lower()
        site=cells.get("name") or cells.get("domain")
        if not site or len(accounts)>=ACCOUNTS_MAX:continue
        domain=cells.get("domain","").lower()
        domain=domain[4:] if domain.startswith("www.") else domain
        platform=PLATFORMS.get(domain) or PLATFORMS.get(apex(domain)) or "Other"
        account_name=("%s on %s"%(email,site))[:300]
        fields={"account_name":account_name,"platform":platform,"handle":email,"verification_status":"Unverified"}
        if platform=="Other":fields["other_platform"]=site[:300]
        if email not in employees:employees[email]=_work_employee(email,warnings,"social_accounts.employee")
        if employees[email]:fields["employee"]={"match":{"work_emails":email}}
        accounts.append({"match":{"account_name":account_name},"fields":fields})
    return _extras({"employees":[item for item in employees.values() if item],"social_accounts":accounts},None,warnings)
PARSERS={"httpx":httpx,"subfinder":subdomains,"amass":subdomains,"assetfinder":subdomains,"dnsx":dnsx,"naabu":naabu,"theharvester":theharvester,"crtsh":crtsh,"holehe":holehe}
def parse(fmt,text,collector,options=None):return PARSERS[fmt](text,collector,options)
