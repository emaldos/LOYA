import csv,io,ipaddress,json,os,re
from datetime import datetime
from urllib.parse import urlsplit
from Cores.Services.profiles import values as _values
from Cores.Services.profiles.importers import recon as _recon
from Cores.Services.parsers import common as _common
RECORDS_MAX=10000
VALUES_MAX=5000
LIST_MAX=1000
HELD_MAX=_recon.HELD_ITEMS_MAX
CREDENTIALS_MAX=2000
SECRET_MAX=4096
ITEMS_MAX=20000
IDS_MAX=20
LINES_MAX=200000
RANGES_MAX=64
SUMMARY_MAX=4000
TOOL_CONFIDENCE={"theharvester":"medium","holehe":"medium","amass":"high","subfinder":"high","dnsx":"high","crtsh":"high","sherlock":"low","maigret":"low","spiderfoot":"medium","recon_ng":"medium","exiftool":"high","metagoofil":"high","whois":"high","dnsrecon":"high","asnmap":"high","h8mail":"medium","gowitness":"high","aquatone":"high","eyewitness":"high"}
HELD_WARNINGS={"personal":"Held for review: personal-looking results are never stored without a decision","low_confidence":"Held for review: low confidence results","out_of_scope":"Held for review: results outside the scope","conflict":"Held for review: results that would overwrite a value"}
BREACH_VERIFICATION="Observed"
DOCUMENT_EXTENSIONS=("pdf","doc","docx","xls","xlsx","ppt","pptx","odt","ods","odp","rtf","pps","ppsx","vsd","vsdx")
IMAGE_TYPES=("jpeg","jpg","png","gif","tiff","tif","heic","heif","webp","bmp","dng","cr2","nef","arw")
PRIVACY_RX=re.compile(r"redacted|privacy|withheld|not disclosed|data protected|proxy|gdpr|masked|statutory masking|private",re.I)
SPIDERFOOT_NAMES={"internet name":"INTERNET_NAME","domain name":"DOMAIN_NAME","ip address":"IP_ADDRESS","ipv6 address":"IPV6_ADDRESS","email address":"EMAILADDR","email address - generic":"EMAILADDR_GENERIC","hacked email address":"EMAILADDR_COMPROMISED","human name":"HUMAN_NAME","phone number":"PHONE_NUMBER","social media presence":"SOCIAL_MEDIA","account on external site":"ACCOUNT_EXTERNAL_OWNED","bgp as ownership":"BGP_AS_OWNER","netblock ownership":"NETBLOCK_OWNER","netblock ipv6 ownership":"NETBLOCKV6_OWNER","ipv6 netblock ownership":"NETBLOCKV6_OWNER","compromised password":"PASSWORD_COMPROMISED","compromised password hash":"HASH_COMPROMISED","ssl certificate - issued to":"SSL_CERTIFICATE_ISSUED","ssl certificate - issued by":"SSL_CERTIFICATE_ISSUER","physical coordinates":"PHYSICAL_COORDINATES","physical address":"PHYSICAL_ADDRESS","username":"USERNAME","software used":"SOFTWARE_USED","software used (web)":"SOFTWARE_USED","web technology":"WEBSERVER_TECHNOLOGY","domain registrar":"DOMAIN_REGISTRAR","dns spf record":"DNS_SPF","co-hosted site":"CO_HOSTED_SITE","affiliate - internet name":"AFFILIATE_INTERNET_NAME","affiliate - domain name":"AFFILIATE_DOMAIN_NAME"}
SPIDERFOOT_SKIPPED=("CO_HOSTED_SITE","AFFILIATE_INTERNET_NAME","AFFILIATE_DOMAIN_NAME","AFFILIATE_IPADDR","AFFILIATE_EMAILADDR","CO_HOSTED_SITE_DOMAIN")
RECON_NG_TABLES=("domains","companies","netblocks","locations","vulnerabilities","ports","hosts","contacts","credentials","leaks","pushpins","profiles","repositories")
RECON_NG_ONLY=("domains","companies","netblocks","locations","vulnerabilities","ports","contacts","credentials","leaks","pushpins","profiles","repositories")
DNS_TYPES=("A","AAAA","NS","MX","SOA","TXT","SPF","CNAME","SRV","PTR","CAA")
H8MAIL_CLASSES=(("PASS","Passwords"),("HASH","Password hashes"),("USER","Usernames"),("IP","IP addresses"),("PHONE","Phone numbers"),("NAME","Names"))
H8MAIL_PERSONAL=("IP","PHONE","ADDRESS","NAME","DOB","BIRTH","CITY","ZIP","LOCATION")
REGISTRIES={"arin":"ARIN","ripe":"RIPE NCC","apnic":"APNIC","lacnic":"LACNIC","afrinic":"AFRINIC"}
WHOIS_DOMAIN_KEYS=("domain name","domain")
WHOIS_REGISTRAR_KEYS=("registrar","sponsoring registrar","registrar name")
WHOIS_CREATED_KEYS=("creation date","created","created on","registered on","registration time","domain registration date","created date")
WHOIS_EXPIRY_KEYS=("registry expiry date","registrar registration expiration date","expiration date","expiry date","expires","expires on","paid-till","domain expiration date","expire date")
WHOIS_NS_KEYS=("name server","nserver","name servers","nameserver","nameservers")
WHOIS_ORG_KEYS=("registrant organization","registrant organisation","registrant org")
WHOIS_RANGE_KEYS=("cidr","inetnum","inet6num","route","route6","netrange")
WHOIS_ORIGIN_KEYS=("originas","origin")
WHOIS_HOLDER_KEYS=("orgname","org-name","organization","descr","netname")
_TEXT_HEAD=20000
_LEADING=chr(0xfeff)+" \t\r\n"
_URL_RX=re.compile(r"https?://[^\s\"'<>]{1,2000}",re.I)
_SFURL_RX=re.compile(r"<SFURL>(.*?)</SFURL>",re.I|re.S)
_SHERLOCK_HEADER_RX=re.compile(r"^\[\*\]\s+Checking username\s+(\S{1,100})\s+on",re.M)
_SHERLOCK_LINE_RX=re.compile(r"^\[\+\]\s+([^:\n]{1,100}):\s+(https?://\S{1,2000})\s*$")
_SHERLOCK_TOTAL_RX=re.compile(r"^Total Websites Username Detected On\s*:\s*\d+",re.M)
_METAGOOFIL_RX=re.compile(r"^\[\*\]\s+(?:Searching for \d+ \.\w+ files|Results: \d+ \.\w+ files found)|^\[\+\]\s+List of (?:users|software|paths and servers|e-mails) found",re.M)
_METAGOOFIL_OLD_RX=re.compile(r"^\[\+\]\s+List of (users|software|paths and servers|e-mails) found",re.I)
_WHOIS_DOMAIN_RX=re.compile(r"^[ \t]*Domain(?: Name)?[ \t]*:[ \t]*\S*",re.M|re.I)
_WHOIS_KEYS_RX=re.compile(r"^[ \t]*(?:Registrar|Registry Domain ID|Creation Date|Registry Expiry Date|Name Server|Nserver|Registered on|Expiry date|Domain Status|Created|Status)[ \t]*:",re.M|re.I)
_WHOIS_IP_RX=re.compile(r"^(NetRange|CIDR|inetnum|inet6num|OriginAS|origin|route6?|NetName|netname)[ \t]*:",re.M|re.I)
_WHOIS_LINE_RX=re.compile(r"^[ \t]*([A-Za-z][A-Za-z0-9 /._-]{0,60}?)[ \t]*:[ \t]*(.*?)[ \t]*$")
_WHOIS_DATE_RX=re.compile(r"(\d{4})[-./](\d{2})[-./](\d{2})")
_WHOIS_DMY_RX=re.compile(r"(\d{1,2})[- ]([A-Za-z]{3})[- ](\d{4})")
_BREACH_RX=re.compile(r"^(\S+@\S+?)\s*\[(.{1,300})\]\s*$",re.S)
_LEAK_RX=re.compile(r"^([^:\s]{1,512}):(.*?)(?:\s+\[([^\]]{0,300})\])?\s*$",re.S)
_WINDOWS_PATH_RX=re.compile(r"(?:[A-Za-z]:\\|\\\\[A-Za-z0-9._$-]{1,100}\\)[^\"<>|*?\r\n\t]{1,250}")
_UNIX_PATH_RX=re.compile(r"(?:/home/|/Users/|/mnt/|/srv/|/var/www/)[^\"<>|*?\s]{1,250}")
_DATE_IN_RX=re.compile(r"(\d{4})[:-](\d{2})[:-](\d{2})")
_HEX_RX=re.compile(r"^[0-9a-fA-F$./:*]{16,}$")
_COLUMN_SPLIT_RX=re.compile(r"[\s,]+")
def _scan():
    from Cores.Services import scan_import
    return scan_import
def _text(value,limit=300):return _recon._text(value,limit)
def _list(value):return value if isinstance(value,list) else []
def _dict(value):return value if isinstance(value,dict) else {}
def _options(options):return options if isinstance(options,dict) else {}
def _json_items(text):
    try:return _scan()._json_objects(text)[:ITEMS_MAX]
    except (ValueError,RecursionError):return []
def _csv_rows(text):
    try:rows=list(csv.reader(io.StringIO(text)))
    except csv.Error as error:raise ValueError("The CSV file could not be read (%s)."%str(error)[:200]) from None
    return [row for row in rows if any(cell.strip() for cell in row)][:ITEMS_MAX]
def _csv_header(line):
    try:row=next(csv.reader([line]),[])
    except csv.Error:return set()
    return {cell.strip().strip("\"").lower() for cell in row}
def _lines(text):return _recon.strip_ansi(text).replace("\r\n","\n").split("\n")[:LINES_MAX]
def _date(raw):
    text=str(raw or "")[:100]
    match=_WHOIS_DATE_RX.search(text) or _DATE_IN_RX.search(text)
    if match:
        value="%s-%s-%s"%match.groups()
    else:
        match=_WHOIS_DMY_RX.search(text)
        if match is None:return ""
        try:value=datetime.strptime("%s-%s-%s"%(match.group(1).zfill(2),match.group(2).title(),match.group(3)),"%d-%b-%Y").strftime("%Y-%m-%d")
        except ValueError:return ""
    value,error,_warning=_values.normalize("date",value)
    return "" if error else value
def _domain(raw):
    text=_text(raw,260).lower().rstrip(".")
    if not text or "@" in text or _scan()._ip_or_empty(text):return ""
    value,error=_recon._domain_value(text)
    return "" if error or value.startswith("*.") else value
def _hostname(raw):
    text=_text(raw,260).lower().rstrip(".")
    return _scan()._clean_hostname(text)
def _url(raw):
    text=_text(raw,2048)
    value,error,_warning=_values.normalize("url",text)
    if error or not value.lower().startswith(("http://","https://")):return ""
    return value
def _cidr(raw):
    try:network=ipaddress.ip_network(_text(raw,100),strict=False)
    except ValueError:return ""
    if network.prefixlen==network.max_prefixlen:return ""
    return network.compressed.lower()
def _phone(raw):
    value,error,_warning=_values.normalize("phone_list",_text(raw,60)) if _text(raw,60) else (None,"empty","")
    return "" if error else value
def _site_platform(url,site=""):
    host=(urlsplit(url).hostname or "").lower() if url else ""
    host=host[4:] if host.startswith("www.") else host
    platform=_recon.PLATFORMS.get(host) or _recon.PLATFORMS.get(_recon.apex(host))
    if platform:return platform
    lowered=_text(site,100).lower()
    return next((name for name in set(_recon.PLATFORMS.values()) if name.lower()==lowered),"Other")
def _merge(target,fields):
    for name,value in fields.items():
        if isinstance(value,list):
            existing=target.setdefault(name,[])
            if not isinstance(existing,list):continue
            for item in value:
                if item in (None,"") or item in existing or len(existing)>=LIST_MAX:continue
                existing.append(item)
        elif value in (None,"",{}):continue
        elif name not in target:target[name]=value
def _ranges_from(text):
    text=_text(text,200)
    if " - " in text:
        low,_separator,high=text.partition(" - ")
        try:networks=list(ipaddress.summarize_address_range(ipaddress.ip_address(low.strip()),ipaddress.ip_address(high.strip())))
        except (ValueError,TypeError):return []
        return [network.compressed for network in networks[:RANGES_MAX] if network.prefixlen<network.max_prefixlen]
    return [value for value in (_cidr(part) for part in _COLUMN_SPLIT_RX.split(text) if part) if value][:RANGES_MAX]
class Collected:
    def __init__(self):
        self.records={}
        self.record_index={}
        self.record_total=0
        self.fields={}
        self.field_seen={}
        self.held=[]
        self.held_seen=set()
        self.credentials=[]
        self.credential_seen=set()
        self.warnings=[]
        self.warned=set()
        self.names=_recon.Names()
    def record(self,section,match,fields,confidence=""):
        key=(section,)+tuple(sorted((name,str(value).lower()) for name,value in match.items()))
        item=self.record_index.get(key)
        if item is None:
            if self.record_total>=RECORDS_MAX:return None
            item={"match":dict(match),"fields":{}}
            if confidence:item["confidence"]=confidence
            self.records.setdefault(section,[]).append(item)
            self.record_index[key]=item;self.record_total+=1
        _merge(item["fields"],fields)
        return item
    def value(self,path,raw):
        if raw in (None,""):return
        seen=self.field_seen.setdefault(path,set())
        key=str(raw).lower()
        if key in seen or len(seen)>=VALUES_MAX:return
        seen.add(key);self.fields.setdefault(path,[]).append(raw)
    def hold(self,reason,kind,label,batch=None,type_name="",detail=""):
        if len(self.held)>=HELD_MAX:return
        item=_recon.held_item(reason,kind,label,batch,type_name,detail)
        key=json.dumps([item["reason"],item["type"],item["label"],item["batch"]],sort_keys=True,default=str)
        if key in self.held_seen:return
        self.held_seen.add(key);self.held.append(item)
    def held_record(self,reason,section,record,label,type_name,detail=""):self.hold(reason,"record",label,{"records":{section:[record]}},type_name,detail)
    def credential(self,kind,username,secret,note="",breach="",held_reason="",hash_type=""):
        secret=str(secret if secret is not None else "").strip()
        username=_text(username,512)
        if not secret or len(secret)>SECRET_MAX or len(self.credentials)>=CREDENTIALS_MAX:return
        key=(kind,username.lower(),secret)
        if key in self.credential_seen:return
        self.credential_seen.add(key)
        item={"kind":kind,"username":username,"secret":secret,"note":_text(note,300)}
        if hash_type:item["hash_type"]=_text(hash_type,120)
        if breach:item["breach"]=_text(breach,300)
        if held_reason:item["held_reason"]=held_reason
        self.credentials.append(item)
    def warn(self,path,value,reason):
        key=(path,reason,value)
        if key in self.warned or len(self.warnings)>=500:return
        self.warned.add(key);self.warnings.append({"path":path,"value":_text(value,300),"reason":reason})
    def email(self,raw,extra=None,confidence=""):
        email=_recon.clean_email(raw)
        if not email:return "",""
        kind=_recon.email_kind(email)
        record={"match":{"work_emails":email},"fields":dict({"work_emails":[email]},**(extra or {}))}
        if kind=="personal":self.held_record(_recon.HELD_PERSONAL,"employees",record,email,"email")
        elif kind=="role":self.value("company.business_emails",email)
        else:self.record("employees",record["match"],record["fields"],confidence)
        return email,kind
    def account(self,site,url,handle,company=False):
        handle=_text(handle,300);site=_text(site,100)
        url=_url(url)
        if not handle and url:handle=_text(urlsplit(url).path.rstrip("/").rpartition("/")[2],300)
        if not site and url:site=(urlsplit(url).hostname or "").lower()
        if not handle or not site:return
        platform=_site_platform(url,site)
        account_name=("%s on %s"%(handle,site))[:300]
        fields={"account_name":account_name,"platform":platform,"handle":handle,"verification_status":"Unverified"}
        if url:fields["profile_url"]=url
        if platform=="Other":fields["other_platform"]=site
        if company:fields["account_type"]="Company"
        if company or platform in _recon.WORK_PLATFORMS:self.record("social_accounts",{"account_name":account_name},fields)
        else:self.held_record(_recon.HELD_PERSONAL,"social_accounts",{"match":{"account_name":account_name},"fields":fields},account_name,"account","Not a work platform")
    def person(self,name,reason=_recon.HELD_LOW_CONFIDENCE,detail=""):
        name=_text(name,300)
        if not name:return
        if " " not in name:
            self.held_record(reason,"identity",{"match":{"account_name":name},"fields":{"account_name":name}},name,"username",detail);return
        self.held_record(reason,"employees",{"match":{"full_name":name},"fields":{"full_name":name}},name,"person",detail)
    def breach(self,email,name,source,classes,breach_date=""):
        name=_text(name,300);email=_recon.clean_email(email)
        if not name:return ""
        fields={"breach_name":name,"data_classes":list(dict.fromkeys(["Email addresses"]+list(classes))),"source_reference":_text(source,300),"verification":BREACH_VERIFICATION}
        if breach_date:fields["breach_date"]=breach_date
        kind=_recon.email_kind(email) if email else ""
        if kind=="personal":
            self.held_record(_recon.HELD_PERSONAL,"breaches",{"match":{"breach_name":name},"fields":fields},name,"breach","Account on a personal mailbox: "+email);return name
        if kind=="work":
            self.record("employees",{"work_emails":email},{"work_emails":[email]})
            fields["affected_employees"]=[{"match":{"work_emails":email}}]
        elif kind=="role":self.value("company.business_emails",email)
        self.record("breaches",{"breach_name":name},fields)
        return name
    def asn(self,number,holder="",country="",registry="",ranges=(),note=""):
        number=_recon.asn(number)
        if not number:return ""
        fields={"asn":number}
        if holder:fields["holder"]=_text(holder,300)
        if country:fields["country"]=_text(country,60)
        if registry:fields["registry"]=registry
        if ranges:fields["ranges"]=list(ranges)
        if note:fields["source_note"]=_text(note,300)
        self.record("asns",{"asn":number},fields)
        self.value("network.asn",number)
        return number
    def network_range(self,cidr):
        cidr=_cidr(cidr)
        if cidr:self.value("network.ipv6_ranges" if ":" in cidr else "network.ipv4_ranges",cidr)
        return cidr
    def extras(self):
        names=self.names.extras()
        for item in names["records"].get("domains",[]):self.record("domains",item["match"],item["fields"])
        for name in names["fields"].get("network.subdomains",[]):self.value("network.subdomains",name)
        warnings=list(self.warnings)+list(names["warnings"])
        counts={}
        for item in self.held:counts[item["reason"]]=counts.get(item["reason"],0)+1
        for reason,count in counts.items():warnings.append({"path":"held","value":"%d item%s"%(count,"" if count==1 else "s"),"reason":HELD_WARNINGS.get(reason,"Held for review")})
        return {"records":{section:items for section,items in self.records.items() if items},"fields":{path:items for path,items in self.fields.items() if items},"warnings":warnings,"held":list(self.held),"credentials":list(self.credentials)}
def _option_username(options):
    options=_options(options)
    for key in ("username","label","file_name"):
        name=os.path.splitext(os.path.basename(str(options.get(key) or "")))[0]
        if key!="username" and re.match(r"(?i)(?:sherlock|maigret)(?:[-_.]|$)",name):continue
        if re.fullmatch(r"[A-Za-z0-9._-]{1,100}",name):return name
    return ""
def sherlock(text,collector,options=None):
    collected=Collected()
    lines=_lines(text)
    first=next((line for line in lines if line.strip()),"")
    if {"username","url_user","exists"}<=_csv_header(first):
        rows=_csv_rows("\n".join(lines))
        header=[cell.strip().lower() for cell in rows[0]]
        for row in rows[1:]:
            cells={header[position]:cell for position,cell in enumerate(row) if position<len(header)}
            if _text(cells.get("exists"),40).lower() not in ("claimed","found","true"):continue
            collected.account(cells.get("name"),cells.get("url_user"),cells.get("username"))
        return collected.extras()
    header=_SHERLOCK_HEADER_RX.search("\n".join(lines[:200]))
    username=header.group(1) if header else _option_username(options)
    known=bool(header or _SHERLOCK_TOTAL_RX.search("\n".join(lines[-200:])))
    for line in lines:
        line=line.strip()
        match=_SHERLOCK_LINE_RX.match(line)
        if match:
            known=True;collected.account(match.group(1),match.group(2),username);continue
        if known and _URL_RX.fullmatch(line):collected.account("",line,username)
    if not known:raise ValueError("This is not sherlock output.")
    return collected.extras()
def _maigret_entries(items):
    entries=[]
    for item in items:
        if not isinstance(item,dict):continue
        if "url_user" in item:
            entries.append((item.get("sitename") or item.get("site_name") or _dict(item.get("status")).get("site_name") or "",item));continue
        for site,value in list(item.items())[:ITEMS_MAX]:
            if isinstance(value,dict) and "url_user" in value:entries.append((site,value))
    return entries
def maigret(text,collector,options=None):
    entries=_maigret_entries(_json_items(text))
    if not entries:raise ValueError("This is not a maigret JSON report.")
    collected=Collected()
    for site,entry in entries:
        status=entry.get("status")
        state=_dict(status).get("status") if isinstance(status,dict) else status
        if state not in (None,"") and _text(state,40).lower() not in ("claimed","found"):continue
        username=entry.get("username") or _dict(status).get("username")
        url=entry.get("url_user") or _dict(status).get("url")
        collected.account(site,url,username)
        ids=_dict(_dict(status).get("ids"))
        data={_text(key,60):_text(value,200) for key,value in list(ids.items())[:IDS_MAX] if isinstance(value,(str,int,float)) and not isinstance(value,bool) and _text(value,200)}
        if data:collected.hold(_recon.HELD_PERSONAL,"profile_data","%s profile fields: %s"%(_text(site,100),", ".join(data)),{},"account","; ".join("%s=%s"%(key,value) for key,value in data.items()))
    return collected.extras()
def _spiderfoot_type(raw):
    text=_text(raw,100)
    return SPIDERFOOT_NAMES.get(text.lower()) or text.upper().replace(" ","_")
def _spiderfoot_events(text):
    head=text.lstrip()[:1]
    events=[]
    if head in ("[","{"):
        for item in _json_items(text):
            if not isinstance(item,dict):continue
            kind=item.get("type",item.get("event_type"))
            if kind is None or "data" not in item:continue
            if str(item.get("false_positive","")).lower() in ("1","true"):continue
            events.append((_spiderfoot_type(kind),str(item.get("data") if item.get("data") is not None else "")[:20000],str(item.get("source",item.get("source_data")) or "")[:20000]))
        return events
    rows=_csv_rows(text)
    if not rows:return events
    header=[cell.strip().lower() for cell in rows[0]]
    if "type" not in header or "data" not in header:return events
    for row in rows[1:]:
        cells={header[position]:cell for position,cell in enumerate(row) if position<len(header)}
        if cells.get("f/p","").strip() in ("1","true"):continue
        events.append((_spiderfoot_type(cells.get("type")),cells.get("data","")[:20000],cells.get("source","")[:20000]))
    return events
def _sf_url(data):
    match=_SFURL_RX.search(data)
    if match:return _url(match.group(1))
    match=_URL_RX.search(data)
    return _url(match.group(0)) if match else ""
def _sf_site(data):
    label=_SFURL_RX.sub("",data).strip()
    return _text(re.split(r"\s*[(:\n]",label,maxsplit=1)[0],100)
def spiderfoot(text,collector,options=None):
    events=_spiderfoot_events(text)
    if not events:raise ValueError("This is not a SpiderFoot export (JSON or CSV with type and data).")
    collected=Collected()
    certificates={};asn_of={};skipped=0
    for kind,data,source in events:
        if kind in ("INTERNET_NAME","DOMAIN_NAME"):
            if kind=="DOMAIN_NAME":collected.names.root(data)
            collected.names.add(data)
        elif kind in ("IP_ADDRESS","IPV6_ADDRESS"):
            _recon._add_address(collector,data,_hostname(source))
        elif kind=="EMAILADDR":collected.email(data)
        elif kind=="EMAILADDR_GENERIC":
            email=_recon.clean_email(data)
            if email and _recon.is_personal_email(email):collected.email(email)
            elif email:collected.value("company.business_emails",email)
        elif kind=="EMAILADDR_COMPROMISED":
            match=_BREACH_RX.match(data.strip())
            if match:collected.breach(match.group(1),match.group(2),"SpiderFoot",())
        elif kind in ("PASSWORD_COMPROMISED","HASH_COMPROMISED"):
            match=_LEAK_RX.match(data.strip())
            if match is None:continue
            username,secret,breach=match.group(1),match.group(2),match.group(3) or ""
            personal=_recon.HELD_PERSONAL if _recon.is_personal_email(username) else ""
            collected.credential("hash" if kind=="HASH_COMPROMISED" else "password",username,secret,"SpiderFoot"+(": "+breach if breach else ""),breach,personal)
            if breach:collected.breach(username,breach,"SpiderFoot",("Password hashes" if kind=="HASH_COMPROMISED" else "Passwords",))
        elif kind=="HUMAN_NAME":collected.person(data)
        elif kind=="PHONE_NUMBER":
            phone=_phone(data)
            if phone:collected.value("company.main_phone_numbers",phone)
        elif kind=="SOCIAL_MEDIA":collected.account(_sf_site(data),_sf_url(data),"",True)
        elif kind=="ACCOUNT_EXTERNAL_OWNED":collected.account(_sf_site(data),_sf_url(data),"")
        elif kind=="BGP_AS_OWNER":
            number=collected.asn(data,note="SpiderFoot")
            if number:asn_of[_text(data,40)]=number
        elif kind in ("NETBLOCK_OWNER","NETBLOCKV6_OWNER"):
            cidr=collected.network_range(data)
            owner=asn_of.get(_text(source,40)) or _recon.asn(source)
            if cidr and owner:collected.asn(owner,ranges=[cidr])
        elif kind in ("SSL_CERTIFICATE_ISSUED","SSL_CERTIFICATE_ISSUER"):
            group=certificates.setdefault(source[:2000],{})
            if len(certificates)>_recon.CERTIFICATES_MAX:continue
            group["issuer" if kind=="SSL_CERTIFICATE_ISSUER" else "common_name"]=_text(data,300)
        elif kind=="PHYSICAL_COORDINATES":collected.hold(_recon.HELD_PERSONAL,"gps","Coordinates: "+_text(data,100),{},"","Location data found by SpiderFoot")
        elif kind=="PHYSICAL_ADDRESS":collected.hold(_recon.HELD_PERSONAL,"address",_text(data,300),{"fields":{"company.registered_address":[_text(data,300)]}},"","Physical address found by SpiderFoot")
        elif kind=="USERNAME":collected.person(data)
        elif kind in ("SOFTWARE_USED","WEBSERVER_TECHNOLOGY"):
            technology=_text(_SFURL_RX.sub("",data),200)
            if technology:collected.value("company.technologies_in_use",technology)
        elif kind=="DOMAIN_REGISTRAR":
            domain=_domain(source)
            if domain and _text(data,300):collected.record("domains",{"domain_name":domain},{"domain_name":domain,"registrar":_text(data,300)})
        elif kind=="DNS_SPF":
            domain=_domain(source)
            if domain and data.strip().lower().startswith("v=spf1"):collected.record("domains",{"domain_name":domain},{"domain_name":domain,"spf_record":_text(_common.redact(data),300)})
        elif kind in SPIDERFOOT_SKIPPED:skipped+=1
    for group in certificates.values():
        common=_text(group.get("common_name"),300).lower()
        if not common:continue
        fields={"common_name":common}
        if group.get("issuer"):fields["issuer"]=group["issuer"]
        collected.record("certificates",{"common_name":common},fields)
    if skipped:collected.warn("spiderfoot","%d events"%skipped,"Co-hosted and affiliate results belong to other organizations: they were not imported")
    return collected.extras()
def _is_recon_ng(item):
    if not isinstance(item,dict):return False
    tables=[key for key in RECON_NG_TABLES if isinstance(item.get(key),list)]
    return len(tables)>=2 and any(key in RECON_NG_ONLY for key in tables)
def recon_ng(text,collector,options=None):
    data=next((item for item in _json_items(text) if _is_recon_ng(item)),None)
    if data is None:raise ValueError("This is not a recon-ng JSON report.")
    collected=Collected();scan=_scan()
    for row in _list(data.get("domains"))[:ITEMS_MAX]:
        domain=_domain(_dict(row).get("domain"))
        if domain:collected.names.root(domain);collected.names.add(domain)
    for row in _list(data.get("companies"))[:ITEMS_MAX]:
        name=_text(_dict(row).get("company"),300)
        if name:collected.value("company.trading_names",name)
    for row in _list(data.get("netblocks"))[:ITEMS_MAX]:collected.network_range(_dict(row).get("netblock"))
    for row in _list(data.get("hosts"))[:ITEMS_MAX]:
        row=_dict(row)
        name=_hostname(row.get("host"))
        if name:collected.names.add(name)
        address=scan._ip_or_empty(row.get("ip_address"))
        if address:collector.host(address,name)
    for row in _list(data.get("ports"))[:ITEMS_MAX]:
        row=_dict(row)
        address=scan._ip_or_empty(row.get("ip_address"))
        name=_hostname(row.get("host"))
        host=collector.host(address or name,name)
        collector.add_port(host,scan._port(row.get("port"),_text(row.get("protocol"),10).lower() or "tcp","open"))
    for row in _list(data.get("contacts"))[:ITEMS_MAX]:
        row=_dict(row)
        name=" ".join(_text(row.get(key),100) for key in ("first_name","middle_name","last_name") if _text(row.get(key),100))[:300]
        extra={}
        if name:extra["full_name"]=name
        if _text(row.get("title"),300):extra["job_title"]=_text(row.get("title"),300)
        phone=_phone(row.get("phone"))
        email,kind=collected.email(row.get("email"),dict(extra,work_phones=[phone]) if phone else extra)
        if not email and name:collected.record("employees",{"full_name":name},extra)
    for row in _list(data.get("profiles"))[:ITEMS_MAX]:
        row=_dict(row)
        collected.account(row.get("resource"),row.get("url"),row.get("username"))
    for row in _list(data.get("repositories"))[:ITEMS_MAX]:
        row=_dict(row)
        url=_url(row.get("url"))
        name="/".join(part for part in (_text(row.get("owner"),150),_text(row.get("name"),150)) if part)
        if not name:continue
        platform=_text(row.get("resource"),40)
        fields={"repository_name":name,"visibility":"Public","platform":next((option for option in ("GitHub","GitLab","Bitbucket") if option.lower()==platform.lower()),"Other")}
        if url:fields["repository_url"]=url
        collected.record("repositories",{"repository_name":name},fields)
    for row in _list(data.get("credentials"))[:ITEMS_MAX]:
        row=_dict(row)
        username=_text(row.get("username"),512)
        personal=_recon.HELD_PERSONAL if _recon.is_personal_email(username) else ""
        leak=_text(row.get("leak"),300)
        note="recon-ng"+(": "+leak if leak else "")
        collected.credential("password",username,row.get("password"),note,leak,personal)
        collected.credential("hash",username,row.get("hash"),note,leak,personal,_text(row.get("type"),120))
    for row in _list(data.get("locations"))[:ITEMS_MAX]:
        row=_dict(row)
        if row.get("latitude") not in (None,"") or row.get("longitude") not in (None,""):collected.hold(_recon.HELD_PERSONAL,"gps","Coordinates: %s, %s"%(_text(row.get("latitude"),40),_text(row.get("longitude"),40)),{},"","Location from the recon-ng locations table")
        if _text(row.get("street_address"),300):collected.hold(_recon.HELD_PERSONAL,"address",_text(row.get("street_address"),300),{"fields":{"company.registered_address":[_text(row.get("street_address"),300)]}},"","Address from the recon-ng locations table")
    return collected.extras()
def _exif_values(value):
    if isinstance(value,list):return [_text(item,300) for item in value[:50] if isinstance(item,(str,int,float)) and _text(item,300)]
    if isinstance(value,(str,int,float)) and not isinstance(value,bool):
        text=_text(value,300)
        return [text] if text else []
    return []
def _exif_paths(value):
    found=[]
    for text in (str(item) for item in (value if isinstance(value,list) else [value])[:50] if isinstance(item,str)):
        text=text[:4000]
        for match in _WINDOWS_PATH_RX.findall(text)+_UNIX_PATH_RX.findall(text):
            path=match.strip().rstrip(".,;")
            if path and path not in found:found.append(path[:300])
    return found
def _exif_number(value):
    try:number=float(value)
    except (TypeError,ValueError):return None
    return number if number==number and abs(number)<=180 else None
def _exif_document(collected,item):
    tags={}
    for key,value in list(item.items())[:5000]:
        group,_separator,name=str(key).rpartition(":")
        tags.setdefault(name.lower(),[]).append((group.lower(),value))
    def first(*names):
        for name in names:
            for _group,value in tags.get(name,[]):
                values=_exif_values(value)
                if values:return values[0]
        return ""
    source=str(item.get("SourceFile") or "")
    file_name=first("filename") or _text(re.split(r"[\\/]",source)[-1],300)
    if not file_name:return
    file_type=first("filetype").lower()
    mime=first("mimetype").lower()
    is_image=mime.startswith("image/") or file_type in IMAGE_TYPES
    authors=[];software=[];paths=[]
    for name in ("author","creator","artist","lastmodifiedby","xpauthor","by-line","writer-editor","captionwriter"):
        for group,value in tags.get(name,[]):
            target=software if name=="creator" and (group=="pdf" or (not group and file_type=="pdf")) else authors
            for text in _exif_values(value):
                if text not in target:target.append(text)
    for name in ("producer","creatortool","software","application","appversion","generator","hostcomputer"):
        for _group,value in tags.get(name,[]):
            for text in _exif_values(value):
                if text not in software:software.append(text)
    for key,value in item.items():
        group=str(key).rpartition(":")[0].lower()
        if key=="SourceFile" or group in ("file","system","exiftool","composite"):continue
        for path in _exif_paths(value):
            if path not in paths and len(paths)<LIST_MAX:paths.append(path)
    summary=[]
    for label,names in (("File type",("filetype",)),("Title",("title","xptitle")),("Subject",("subject",)),("Company",("company",)),("Pages",("pagecount","pages")),("Camera make",("make",)),("Camera model",("model",)),("Template",("template",))):
        value=first(*names)
        if value and not (label=="Title" and value==file_name):summary.append("%s: %s"%(label,value))
    for label,names in (("Created",("createdate","datetimeoriginal","creationdate")),("Modified",("modifydate","filemodifydate"))):
        value=_date(first(*names))
        if value:summary.append("%s: %s"%(label,value))
    fields={"title":file_name,"document_type":"Image" if is_image else "Other"}
    if authors:fields["authors"]=authors[:LIST_MAX]
    if software:fields["software"]=software[:LIST_MAX]
    if paths:fields["internal_paths"]=paths
    if summary:fields["metadata_summary"]=_common.redact("\n".join(summary))[:SUMMARY_MAX]
    collected.record("documents",{"title":file_name},fields)
    for name in software:collected.value("company.technologies_in_use",name[:200])
    for name in authors:collected.person(name,detail="Author of "+file_name)
    owner=first("ownername","cameraownername")
    if owner:collected.person(owner,_recon.HELD_PERSONAL,"Camera owner of "+file_name)
    latitude=next((_exif_number(value) for _group,value in tags.get("gpslatitude",[]) if _exif_number(value) is not None),None)
    longitude=next((_exif_number(value) for _group,value in tags.get("gpslongitude",[]) if _exif_number(value) is not None),None)
    position=first("gpsposition")
    if latitude is not None or longitude is not None or position:
        shown=position or ", ".join(str(value) for value in (latitude,longitude) if value is not None)
        collected.hold(_recon.HELD_PERSONAL,"gps",file_name+": GPS position",{"records":{"documents":[{"match":{"title":file_name},"fields":{"title":file_name,"extra":[{"label":"GPS position","value":_text(shown,100)}]}}]}},"image" if is_image else "document","Location data from the metadata")
def exiftool(text,collector,options=None):
    items=[item for item in _json_items(text) if isinstance(item,dict) and "SourceFile" in item]
    if not items:raise ValueError("This is not exiftool JSON output (run exiftool with -j).")
    collected=Collected()
    for item in items:_exif_document(collected,item)
    return collected.extras()
def _document_url(raw):
    url=_url(raw.rstrip(".,;)\"'"))
    if not url:return ""
    path=urlsplit(url).path.lower()
    return url if path.rpartition(".")[2] in DOCUMENT_EXTENSIONS else ""
def metagoofil(text,collector,options=None):
    lines=_lines(text)
    joined="\n".join(lines[:2000])
    known=bool(_METAGOOFIL_RX.search(joined) or re.search(r"\bmetagoofil\b",joined[:_TEXT_HEAD],re.I))
    collected=Collected();section="";urls=0
    for line in lines:
        line=line.strip()
        old=_METAGOOFIL_OLD_RX.match(line)
        if old:
            section=old.group(1).lower();known=True;continue
        if not line or set(line)<=set("-="):continue
        if line.startswith("["):section=""
        for match in _URL_RX.findall(line):
            url=_document_url(match)
            if not url:continue
            file_name=_text(urlsplit(url).path.rpartition("/")[2],300) or url[:300]
            collected.record("documents",{"public_url":url},{"title":file_name,"public_url":url,"document_type":"Other"});urls+=1
        if section=="users" and not line.startswith("["):collected.person(line)
        elif section=="software" and not line.startswith("["):collected.value("company.technologies_in_use",_text(line,200))
        elif section=="e-mails" and not line.startswith("["):collected.email(line)
    if not known and not urls:raise ValueError("This is not metagoofil output.")
    return collected.extras()
def _whois_pairs(text):
    pairs=[];pending=""
    for line in _lines(text):
        stripped=line.strip()
        if not stripped or stripped.startswith(("%","#",">>>")):
            pending="";continue
        match=_WHOIS_LINE_RX.match(line)
        if match:
            key=match.group(1).strip().lower();value=match.group(2)
            if value:pairs.append((key,value[:1000]))
            pending="" if value else key
        elif pending:pairs.append((pending,stripped[:1000]))
    return pairs
def _whois_first(pairs,keys):return next((value for wanted in keys for key,value in pairs if key==wanted and value.strip()),"")
def whois(text,collector,options=None):
    pairs=_whois_pairs(text)
    collected=Collected();found=False
    domain=_domain(_whois_first(pairs,WHOIS_DOMAIN_KEYS).split()[0] if _whois_first(pairs,WHOIS_DOMAIN_KEYS) else "")
    if domain:
        found=True
        fields={"domain_name":domain}
        registrar=_text(_whois_first(pairs,WHOIS_REGISTRAR_KEYS),300)
        if registrar:fields["registrar"]=registrar
        created=_date(_whois_first(pairs,WHOIS_CREATED_KEYS))
        if created:fields["registration_date"]=created
        expiry=_date(_whois_first(pairs,WHOIS_EXPIRY_KEYS))
        if expiry:fields["expiry_date"]=expiry
        servers=[]
        for key,value in pairs:
            if key not in WHOIS_NS_KEYS:continue
            for part in value.split()[:1]:
                name=_hostname(part)
                if name and name not in servers:servers.append(name)
        if servers:fields["name_servers"]=servers[:LIST_MAX]
        dnssec=_whois_first(pairs,("dnssec",)).lower()
        if dnssec:fields["dnssec_status"]="Enabled" if dnssec.startswith(("signed","yes")) else "Disabled" if dnssec.startswith(("unsigned","no","inactive")) else "Unknown"
        collected.names.root(domain);collected.names.add(domain)
        collected.record("domains",{"domain_name":domain},fields)
        organization=_text(_whois_first(pairs,WHOIS_ORG_KEYS),300)
        if organization and not PRIVACY_RX.search(organization):collected.value("company.legal_name",organization)
        if any(key.startswith(("registrant","admin","tech","billing")) and key not in WHOIS_ORG_KEYS and not key.endswith(("country","state/province","id")) for key,_value in pairs):collected.warn("domains",domain,"Registrant and contact person details were left out (personal data)")
    ranges=[]
    for key,value in pairs:
        if key in WHOIS_RANGE_KEYS:
            for cidr in _ranges_from(value):
                if cidr not in ranges and len(ranges)<RANGES_MAX:ranges.append(cidr)
    origin=_whois_first(pairs,WHOIS_ORIGIN_KEYS)
    if ranges or origin:
        found=True
        for cidr in ranges:collected.network_range(cidr)
        source=_whois_first(pairs,("source",)).lower()
        registry=next((label for key,label in REGISTRIES.items() if key in source),"") or next((label for key,label in REGISTRIES.items() if re.search(r"\b%s\b"%key,text[:_TEXT_HEAD],re.I)),"")
        for number in _COLUMN_SPLIT_RX.split(origin)[:RANGES_MAX] if origin else []:
            collected.asn(number,_whois_first(pairs,WHOIS_HOLDER_KEYS),_whois_first(pairs,("country",)),registry,ranges,"whois")
    if not found:raise ValueError("This is not whois output (no domain name or network range).")
    return collected.extras()
def _inside(host,domain):return bool(host) and (host==domain or host.endswith("."+domain)) and not any(label.startswith("_") for label in host.split("."))
def dnsrecon(text,collector,options=None):
    items=[item for item in _json_items(text) if isinstance(item,dict)]
    if not any(str(item.get("type") or "").upper() in DNS_TYPES or item.get("type")=="ScanInfo" for item in items):raise ValueError("This is not dnsrecon JSON output.")
    collected=Collected();scan=_scan()
    for item in items:
        kind=str(item.get("type") or "").upper()
        if kind not in DNS_TYPES:continue
        kind="TXT" if kind=="SPF" else kind
        name=_hostname(item.get("name"))
        domain=_domain(item.get("domain")) or _recon.apex(name)
        if not domain:continue
        collected.names.root(domain)
        if _inside(name,domain):collected.names.add(name)
        address=scan._ip_or_empty(item.get("address"))
        target=_hostname(item.get("target") or item.get("exchange") or item.get("mname"))
        fields={"domain_name":domain}
        if kind in ("A","AAAA"):
            line="%s %s %s"%(kind,name or domain,address)
            if address and _inside(name,domain):_recon._add_address(collector,address,name)
        elif kind in ("NS","SOA"):
            line="%s %s %s"%(kind,domain,target)
            if target:fields["name_servers"]=[target]
        elif kind=="MX":line="MX %s %s"%(domain,target)
        elif kind in ("CNAME","SRV"):line="%s %s %s%s"%(kind,name,target,":"+_text(item.get("port"),6) if item.get("port") else "")
        elif kind=="PTR":line="PTR %s %s"%(address,name)
        else:
            record=_text(_common.redact(str(item.get("strings") or item.get("text") or item.get("data") or "")),450)
            line="%s %s %s"%(kind,name or domain,record)
            if record.lower().startswith("v=spf1") and (not name or name==domain):fields["spf_record"]=record[:300]
            if record.lower().startswith("v=dmarc1") and name=="_dmarc."+domain:fields["dmarc_policy"]=record[:300]
        if target and _inside(target,domain):
            collected.names.add(target)
            if address and kind not in ("A","AAAA","PTR"):_recon._add_address(collector,address,target)
        fields["dns_records"]=[_text(line,500)]
        collected.record("domains",{"domain_name":domain},fields)
    return collected.extras()
def asnmap(text,collector,options=None):
    items=[item for item in _json_items(text) if isinstance(item,dict) and "as_number" in item]
    if not items:raise ValueError("This is not asnmap JSON output.")
    collected=Collected()
    for item in items:
        ranges=[]
        for raw in _list(item.get("as_range"))[:RANGES_MAX]:
            cidr=collected.network_range(raw)
            if cidr and cidr not in ranges:ranges.append(cidr)
        source=_text(item.get("input"),200)
        collected.asn(item.get("as_number"),item.get("as_name"),item.get("as_country"),"",ranges,"asnmap"+(": "+source if source else ""))
    return collected.extras()
def _h8mail_targets(text):
    if text.lstrip()[:1] in ("{","["):
        targets=[]
        for item in _json_items(text):
            for entry in _list(_dict(item).get("targets")):
                entry=_dict(entry)
                rows=[(str(pair[0]),str(pair[1])) for pair in _list(entry.get("data")) if isinstance(pair,list) and len(pair)==2]
                if entry.get("target"):targets.append((str(entry.get("target")),rows))
        return targets
    rows=_csv_rows(text)
    if not rows or [cell.strip().lower() for cell in rows[0]][:3]!=["target","type","data"]:return []
    grouped={}
    for row in rows[1:]:
        if len(row)<3:continue
        grouped.setdefault(row[0],[]).append((row[1],row[2]))
    return list(grouped.items())
def h8mail(text,collector,options=None):
    targets=_h8mail_targets(text)
    if not targets:raise ValueError("This is not h8mail output (CSV with target, type and data, or JSON with targets).")
    collected=Collected();dropped=0
    for target,rows in targets:
        email=_recon.clean_email(target)
        if not email:continue
        personal=_recon.HELD_PERSONAL if _recon.is_personal_email(email) else ""
        breaches={};classes={}
        for kind,data in rows[:ITEMS_MAX]:
            kind=_text(kind,60).upper();data=str(data if data is not None else "").strip()[:SECRET_MAX]
            if not kind or not data:continue
            provider=kind.split("_",1)[0]
            if kind in ("HIBP","BREACH") or kind.endswith(("_SOURCE","_BREACH")):
                name=_text(data,300)
                breaches.setdefault(provider,[])
                if name and name not in breaches[provider]:breaches[provider].append(name)
                continue
            if kind.endswith(("RELATED","_PUB")):
                if "@" in data:collected.email(data)
                continue
            if "PASS" in kind or "HASH" in kind or kind=="LOCALSEARCH":
                secret=data
                if kind=="LOCALSEARCH":
                    head,separator,secret=data.partition(":")
                    if not separator or head.strip().lower()!=email:continue
                names=breaches.get(provider) or []
                breach=names[-1] if names else ""
                collected.credential("hash" if "HASH" in kind else "password",email,secret,"h8mail ("+provider.lower()+")"+(": "+breach if breach else ""),breach,personal)
            matched=next((label for token,label in H8MAIL_CLASSES if token in kind),"")
            if matched:classes.setdefault(provider,set()).add(matched)
            if any(token in kind for token in H8MAIL_PERSONAL):dropped+=1
        for provider,names in breaches.items():
            for name in names:collected.breach(email,name,"h8mail ("+provider.lower()+")",sorted(classes.get(provider,())))
    if dropped:collected.warn("breaches","%d values"%dropped,"Personal details from breach data (IP, phone, address, names) were not imported")
    return collected.extras()
def _maigret_like(items):return bool(_maigret_entries(items[:50]))
def _detect_json(items):
    dicts=[item for item in items[:200] if isinstance(item,dict)]
    if not dicts:return ""
    first=dicts[0]
    if "SourceFile" in first:return "exiftool"
    if "as_number" in first and ("as_range" in first or "as_name" in first):return "asnmap"
    if isinstance(first.get("targets"),list) and any(isinstance(entry,dict) and "target" in entry and "data" in entry for entry in first["targets"][:20]):return "h8mail"
    if any(item.get("type")=="ScanInfo" and "arguments" in item for item in dicts[:5]):return "dnsrecon"
    if str(first.get("type") or "").upper() in DNS_TYPES and "domain" in first and any(key in first for key in ("address","target","exchange","strings","mname","name")):return "dnsrecon"
    if ("type" in first or "event_type" in first) and "data" in first and any(key in first for key in ("module","source_data","generated")):return "spiderfoot"
    if _is_recon_ng(first):return "recon_ng"
    if _maigret_like(dicts):return "maigret"
    return ""
def _all_sherlock(lines):
    useful=[line for line in lines if line.strip()]
    return bool(useful) and all(_SHERLOCK_LINE_RX.match(line.strip()) or line.strip().startswith(("[*]","[-]","[!]")) for line in useful) and any(_SHERLOCK_LINE_RX.match(line.strip()) for line in useful)
def _all_documents(lines):
    useful=[line.strip() for line in lines if line.strip()]
    return bool(useful) and all(_URL_RX.fullmatch(line) and _document_url(line) for line in useful)
def detect(head,text):
    head=_recon.strip_ansi(head)
    stripped=head.lstrip(_LEADING)
    if not stripped:return ""
    if stripped[:1] in ("[","{"):
        items=_json_items(text)
        if items:return _detect_json(items)
    lines=stripped.split("\n")[:2000]
    columns=_csv_header(lines[0])
    if {"username","url_user","exists"}<=columns:return "sherlock"
    if [cell.strip().strip("\"").lower() for cell in lines[0].split(",")][:3]==["target","type","data"]:return "h8mail"
    if {"type","data"}<=columns and ("module" in columns or "f/p" in columns):return "spiderfoot"
    if _SHERLOCK_HEADER_RX.search(stripped) or _SHERLOCK_TOTAL_RX.search(stripped) or _all_sherlock(lines):return "sherlock"
    if _METAGOOFIL_RX.search(stripped) or (re.search(r"\bmetagoofil\b",stripped[:4000],re.I) and _URL_RX.search(stripped)) or _all_documents(lines):return "metagoofil"
    if _WHOIS_DOMAIN_RX.search(stripped) and _WHOIS_KEYS_RX.search(stripped):return "whois"
    if len({match.lower() for match in _WHOIS_IP_RX.findall(stripped)})>=2:return "whois"
    return ""
PARSERS={"sherlock":sherlock,"maigret":maigret,"spiderfoot":spiderfoot,"recon_ng":recon_ng,"exiftool":exiftool,"metagoofil":metagoofil,"whois":whois,"dnsrecon":dnsrecon,"asnmap":asnmap,"h8mail":h8mail}
def parse(fmt,text,collector,options=None):return PARSERS[fmt](text,collector,options)
