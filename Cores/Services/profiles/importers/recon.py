import ast,csv,io,json,os,re
from Cores.Services.profiles import values as _values
from Cores.Services.parsers import common as _common
NAMES_MAX=10000
TECH_MAX=50
URLS_MAX=50
SANS_MAX=1000
CERTIFICATES_MAX=2000
EMAILS_MAX=2000
ACCOUNTS_MAX=2000
SECOND_LEVEL_LABELS=("co","com","net","org","gov","edu","ac","or","ne","go")
PERSONAL_MAIL_DOMAINS=("gmail.com","googlemail.com","yahoo.com","ymail.com","hotmail.com","outlook.com","live.com","msn.com","icloud.com","me.com","aol.com","proton.me","protonmail.com","tutanota.com","tuta.io","fastmail.com","hey.com","gmx.com","gmx.net","gmx.de","web.de","mail.com","mail.ru","yandex.ru","yandex.com","qq.com","163.com","126.com","zoho.com")
PLATFORMS={"linkedin.com":"LinkedIn","facebook.com":"Facebook","twitter.com":"X","x.com":"X","instagram.com":"Instagram","youtube.com":"YouTube","tiktok.com":"TikTok","github.com":"GitHub","gitlab.com":"GitLab","bitbucket.org":"Bitbucket"}
WILDCARD_REASON="A wildcard name, not a subdomain: it was not imported"
WILDCARD_ON_CERTIFICATE_REASON="A wildcard name: kept on the certificate, not added as a subdomain"
PERSONAL_REASON="A personal mailbox, not a work email: it was not imported"
ROLE_MAILBOXES=("info","contact","contacts","sales","support","admin","administrator","office","hello","hr","jobs","careers","recruiting","press","media","pr","marketing","billing","accounts","accounting","finance","invoices","security","abuse","noc","soc","webmaster","postmaster","hostmaster","privacy","legal","compliance","help","helpdesk","service","services","enquiries","inquiries","team","mail","noreply","no-reply","dmarc","it","orders","feedback","partners")
WORK_PLATFORMS=("LinkedIn","GitHub","GitLab","Bitbucket")
HELD_PERSONAL="personal"
HELD_LOW_CONFIDENCE="low_confidence"
HELD_ITEMS_MAX=2000
_AMASS_LINE_RX=re.compile(r"^(\S+)\s+\(FQDN\)\s+-->\s+(\w+)\s+-->\s+(\S+)\s+\((\w+)\)")
_EMAIL_RX=re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_DATE_RX=re.compile(r"(\d{4}-\d{2}-\d{2})")
_ANSI_RX=re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r")
_ASN_RX=re.compile(r"\s*(?:AS)?\s*(\d{1,10})\s*",re.I)
_HARVESTER_SECTION_RX=re.compile(r"^\[\*\]\s+(Emails|Hosts|IPs|ASNS|Interesting Urls|URLs|People|LinkedIn Users|LinkedIn Links|Twitter Users|Trello URLs|Vhosts)\s+found:\s*\d+\s*$",re.I)
_HARVESTER_TARGET_RX=re.compile(r"^\[\*\]\s+Target:\s*\S+",re.M)
_HARVESTER_KEYS={"emails":"emails","hosts":"hosts","ips":"ips","asns":"asns","people":"people","linkedin users":"linkedin_people","vhosts":"vhosts"}
_HARVESTER_WILDCARD_RX=re.compile(r"^\*\.[^\s*]+$")
_HARVESTER_XML_KEYS={"email":"emails","host":"hosts","vhost":"vhosts"}
HARVESTER_XML_ROOT="theHarvester"
PEOPLE_NAME_KEYS=("name","full_name","fullname")
PEOPLE_TITLE_KEYS=("title","job_title","position","headline")
_HOLEHE_LEGEND_RX=re.compile(r"\[\+\]\s*Email used,\s*\[-\]\s*Email not used")
_HOLEHE_CHECKED_RX=re.compile(r"^\d+ websites checked in [\d.]+ seconds",re.M)
_HOLEHE_LINE_RX=re.compile(r"^\[([+\-x!])\]\s+([a-z0-9][a-z0-9.-]{0,250}\.[a-z]{2,63})(?:\s+/\s+.*)?$",re.I)
_HOLEHE_BOX_RX=re.compile(r"^\*{5,}\s*\n\s*([^\s@]{1,64}@[^\s@]{1,253})\s*\n\*{5,}\s*$",re.M)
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
def is_role_email(email):return str(email or "").partition("@")[0].lower() in ROLE_MAILBOXES
def email_kind(email):
    if is_personal_email(email):return "personal"
    return "role" if is_role_email(email) else "work"
def clean_email(raw):
    match=_EMAIL_RX.search(_text(raw,320))
    if match is None:return ""
    value,error,_warning=_values.normalize("email",match.group(0))
    return "" if error else value.lower()
def strip_ansi(text):return _ANSI_RX.sub("",str(text or ""))
def asn(raw):
    match=_ASN_RX.fullmatch(_text(raw,40))
    if match is None or int(match.group(1))>4294967295 or int(match.group(1))==0:return ""
    return "AS%d"%int(match.group(1))
def held_item(reason,kind,label,batch=None,type_name="",detail=""):
    item={"reason":reason,"kind":kind,"label":_text(label,300) or kind,"type":type_name,"batch":batch if isinstance(batch,dict) else {}}
    if detail:item["detail"]=_text(detail,300)
    return item
def held_record(reason,section,record,label,type_name,detail=""):return held_item(reason,"record",label,{"records":{section:[record]}},type_name,detail)
def _domain_value(raw):
    value,error,_warning=_values.normalize("domain_list",_text(raw,260).lower().rstrip("."))
    return (value,"") if not error else ("",error)
def _extras(records=None,fields=None,warnings=None,held=None):return {"records":{section:items for section,items in (records or {}).items() if items},"fields":{path:items for path,items in (fields or {}).items() if items},"warnings":list(warnings or []),"held":list(held or [])[:HELD_ITEMS_MAX],"credentials":[]}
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
        if not parts:continue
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
def _work_employee(email,warnings,path,held=None):
    record={"match":{"work_emails":email},"fields":{"work_emails":[email]}}
    if is_personal_email(email):
        warnings.append({"path":path,"value":email,"reason":PERSONAL_REASON})
        if held is not None and len(held)<HELD_ITEMS_MAX:held.append(held_record(HELD_PERSONAL,"employees",record,email,"email"))
        return None
    return record
def _person(raw):
    if isinstance(raw,str) and raw.strip()[:1]=="{":
        text=raw.strip()[:2000]
        try:raw=json.loads(text)
        except (ValueError,RecursionError):
            try:raw=ast.literal_eval(text)
            except (ValueError,TypeError,SyntaxError,MemoryError,RecursionError):return {}
    if isinstance(raw,str):
        parts=[_text(part,300) for part in raw.split(" - ")]
        fields={"full_name":parts[0]} if parts[0] else {}
        if fields and len(parts)>1 and parts[1]:fields["job_title"]=parts[1]
        return fields
    if not isinstance(raw,dict):return {}
    fields={}
    name=next((_text(raw.get(key),300) for key in PEOPLE_NAME_KEYS if _text(raw.get(key))),"")
    title=next((_text(raw.get(key),300) for key in PEOPLE_TITLE_KEYS if _text(raw.get(key))),"")
    email=clean_email(raw.get("email"))
    if name:fields["full_name"]=name
    if title and name:fields["job_title"]=title
    if email:fields["work_emails"]=[email]
    return fields
def _hold_person(held,fields,detail):
    if not fields or len(held)>=HELD_ITEMS_MAX:return
    name=fields.get("full_name") or ""
    email=(fields.get("work_emails") or [""])[0]
    match={"full_name":name} if name else {"work_emails":email}
    reason=HELD_PERSONAL if email and is_personal_email(email) else HELD_LOW_CONFIDENCE
    held.append(held_record(reason,"employees",{"match":match,"fields":fields},name or email,"person",detail))
def _harvester(data,collector):
    warnings=[];employees=[];business=[];held=[];seen=set()
    for raw in _list(data.get("emails")):
        email=_text(raw,254).lower()
        if not email or email in seen or len(employees)+len(business)>=EMAILS_MAX:continue
        seen.add(email)
        if is_role_email(email) and not is_personal_email(email) and clean_email(email)==email:
            business.append(email);continue
        employee=_work_employee(email,warnings,"employees.work_emails",held)
        if employee:employees.append(employee)
    numbers=[];asns=[]
    for raw in _list(data.get("asns")):
        number=asn(raw)
        if number and number not in numbers and len(numbers)<NAMES_MAX:
            numbers.append(number);asns.append({"match":{"asn":number},"fields":{"asn":number}})
    for raw in _list(data.get("linkedin_people"))[:ACCOUNTS_MAX]:
        if not isinstance(raw,str) or "://" in raw:continue
        _hold_person(held,_person(raw),"LinkedIn user listed by theHarvester")
    for raw in _list(data.get("people"))[:ACCOUNTS_MAX]:_hold_person(held,_person(raw),"Person listed by theHarvester")
    hostnames=[]
    for raw in _list(data.get("hosts")):
        name,_separator,rest=_text(raw,1000).partition(":")
        name=name.strip().lower().rstrip(".")
        if not name:continue
        if name not in hostnames and len(hostnames)<NAMES_MAX:hostnames.append(name)
        for address in re.split(r"[\s,]+",rest):_add_address(collector,address,name)
    return _extras({"employees":employees,"asns":asns},{"network.hostnames":hostnames,"company.business_emails":business,"network.asn":numbers},warnings,held)
def theharvester(text,collector,options=None):
    data=next((item for item in _scan()._json_objects(text) if isinstance(item,dict)),None)
    if data is None:raise ValueError("This is not theHarvester JSON output.")
    return _harvester(data,collector)
def theharvester_text(text,collector,options=None):
    data={key:[] for key in _HARVESTER_KEYS.values()}
    current=None;found=False;section_items=0
    for raw in strip_ansi(text).splitlines():
        line=raw.strip()
        match=_HARVESTER_SECTION_RX.match(line)
        if match:
            current=_HARVESTER_KEYS.get(match.group(1).lower());found=True;section_items=0;continue
        if not line:
            if section_items:current=None
            continue
        if set(line)<=set("-=*"):continue
        if line.startswith("[") or (line.startswith("*") and not (current=="hosts" and _HARVESTER_WILDCARD_RX.match(line))):
            current=None;continue
        if current and len(data[current])<NAMES_MAX:
            data[current].append(line[:1000]);section_items+=1
    if not found:raise ValueError("This is not theHarvester output (no \"found:\" sections).")
    return _harvester(data,collector)
def _harvester_xml_host(element):
    if len(element)==0:return _text(element.text,1000)
    name=_text(element.findtext("hostname"),1000)
    address=_text(element.findtext("ip"),1000)
    return "%s:%s"%(name,address) if name and address else name
def theharvester_xml(text,collector,options=None):
    data={key:[] for key in _HARVESTER_XML_KEYS.values()}
    depth=0
    for event,element in _common.iterate(text,"theHarvester XML"):
        if event=="start":
            if depth==0 and element.tag!=HARVESTER_XML_ROOT:raise ValueError("This is not theHarvester XML output.")
            depth+=1;continue
        depth-=1
        if depth!=1:continue
        key=_HARVESTER_XML_KEYS.get(element.tag)
        value=(_harvester_xml_host(element) if element.tag=="host" else _text(element.text,1000)) if key else ""
        if value and len(data[key])<NAMES_MAX:data[key].append(value)
        element.clear()
    return _harvester(data,collector)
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
def _holehe_extras(entries):
    accounts=[];employees={};warnings=[];held=[]
    for email,site,domain in entries:
        if not site or len(accounts)+len(held)>=ACCOUNTS_MAX:continue
        domain=domain[4:] if domain.startswith("www.") else domain
        platform=PLATFORMS.get(domain) or PLATFORMS.get(apex(domain)) or "Other"
        account_name=("%s on %s"%(email,site))[:300]
        fields={"account_name":account_name,"platform":platform,"handle":email,"verification_status":"Unverified"}
        if platform=="Other":fields["other_platform"]=site[:300]
        if email not in employees:employees[email]=_work_employee(email,warnings,"social_accounts.employee")
        record={"match":{"account_name":account_name},"fields":fields}
        if is_personal_email(email):
            held.append(held_record(HELD_PERSONAL,"social_accounts",record,account_name,"account"));continue
        if employees[email]:fields["employee"]={"match":{"work_emails":email}}
        accounts.append(record)
    return _extras({"employees":[item for item in employees.values() if item],"social_accounts":accounts},None,warnings,held)
def holehe(text,collector,options=None):
    rows=_csv_rows(text)
    header=[cell.strip().lower() for cell in rows[0]] if rows else []
    if "name" not in header or "exists" not in header:raise ValueError("This is not holehe CSV output (no name and exists columns).")
    default_email=_option_email(options)
    entries=[]
    for row in rows[1:]:
        cells={header[position]:_text(cell,300) for position,cell in enumerate(row) if position<len(header)}
        if cells.get("exists","").lower() not in ("true","1","yes"):continue
        found=_EMAIL_RX.search(cells.get("email","")) or _EMAIL_RX.search(default_email)
        if found is None:raise ValueError("The holehe CSV does not name the email it checked. Enter that email and load it again.")
        entries.append((found.group(0).lower(),cells.get("name") or cells.get("domain"),cells.get("domain","").lower()))
    return _holehe_extras(entries)
def holehe_text(text,collector,options=None):
    text=strip_ansi(text).replace("\r\n","\n")
    box=_HOLEHE_BOX_RX.search(text)
    email=clean_email(box.group(1)) if box else ""
    email=email or _option_email(options)
    sites=[];known=bool(_HOLEHE_LEGEND_RX.search(text) or _HOLEHE_CHECKED_RX.search(text))
    for line in text.splitlines():
        match=_HOLEHE_LINE_RX.match(line.strip())
        if match is None:continue
        known=True
        domain=match.group(2).lower()
        if match.group(1)=="+" and domain not in sites and len(sites)<ACCOUNTS_MAX:sites.append(domain)
    if not known:raise ValueError("This is not holehe output.")
    if not email:raise ValueError("The holehe output does not name the email it checked. Enter that email and load it again.")
    return _holehe_extras([(email,(apex(domain) or domain).split(".")[0],domain) for domain in sites])
def detect_text(head):
    if _common.xml_root(head)[0]==HARVESTER_XML_ROOT:return "theharvester_xml"
    head=strip_ansi(head)
    if any(_HARVESTER_SECTION_RX.match(line.strip()) for line in head.splitlines()[:2000]) or ("theharvester" in head.lower() and _HARVESTER_TARGET_RX.search(head)):return "theharvester_text"
    if _HOLEHE_LEGEND_RX.search(head) or _HOLEHE_CHECKED_RX.search(head):return "holehe_text"
    if _HOLEHE_BOX_RX.search(head.replace("\r\n","\n")) and any(_HOLEHE_LINE_RX.match(line.strip()) for line in head.splitlines()[:2000]):return "holehe_text"
    return ""
PARSERS={"httpx":httpx,"subfinder":subdomains,"amass":subdomains,"assetfinder":subdomains,"dnsx":dnsx,"naabu":naabu,"theharvester":theharvester,"theharvester_text":theharvester_text,"theharvester_xml":theharvester_xml,"crtsh":crtsh,"holehe":holehe,"holehe_text":holehe_text}
def parse(fmt,text,collector,options=None):return PARSERS[fmt](text,collector,options)
