import ipaddress,re,shlex
from Cores.Services.osint import model as _model
LINE_MAX=500
EXTRACT_TEXT_MAX=1024*1024
EXTRACT_ITEMS_MAX=2000
TYPE_ALIASES={"person":"person","people":"person","employee":"person","email":"email","mail":"email","phone":"phone","tel":"phone","domain":"domain","subdomain":"domain","host":"host","ip":"host","account":"account","social":"account","username":"username","user":"username","handle":"username","asn":"asn","as":"asn","document":"document","doc":"document","breach":"breach","leak":"breach","org":"organization","organization":"organization","company":"organization"}
PLATFORM_HOSTS={"linkedin.com":"LinkedIn","facebook.com":"Facebook","twitter.com":"X","x.com":"X","instagram.com":"Instagram","youtube.com":"YouTube","tiktok.com":"TikTok","github.com":"GitHub","gitlab.com":"GitLab","bitbucket.org":"Bitbucket"}
PLATFORM_NAMES={name.lower():name for name in PLATFORM_HOSTS.values()}
PLACED=(("person","has_email","email"),("person","has_phone","phone"),("person","uses_username","username"),("person","has_account","account"),("person","works_for","organization"),("person","appears_in","breach"),("username","appears_in","breach"),("person","authored","document"))
_EMAIL_RX=re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}")
_URL_RX=re.compile(r"\bhttps?://[^\s<>\"']{3,2000}",re.I)
_IPV4_RX=re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_IPV6_RX=re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")
_DOMAIN_RX=re.compile(r"(?<![\w@.-])(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}(?![\w-])")
_ASN_RX=re.compile(r"\bAS\d{1,10}\b",re.I)
_PHONE_RX=re.compile(r"(?<![\w+])\+?\d[\d ().-]{6,18}\d(?!\w)")
_HANDLE_RX=re.compile(r"(?<![\w@])@[A-Za-z0-9_]{2,30}\b")
def _norm_type(word):
    found=TYPE_ALIASES.get(str(word or "").lower())
    if not found:raise ValueError("Start with a type: person, email, phone, domain, host, account, username, asn, document, breach or org.")
    return found
def parse(line):
    text=str(line if line is not None else "").replace("\x00","").strip()
    if not text:raise ValueError("Type something like: person \"Jane Example\" has_email email \"jane@example.com\".")
    if len(text)>LINE_MAX or "\n" in text:raise ValueError(f"Quick Add takes one line of at most {LINE_MAX} characters.")
    try:words=shlex.split(text,posix=True)
    except ValueError:raise ValueError("Close the quotes.") from None
    if len(words) not in (2,5):raise ValueError("Use: type \"value\", or type \"value\" relation type \"value\".")
    subject={"type":_norm_type(words[0]),"value":_model.text(words[1],300)}
    if not subject["value"]:raise ValueError("Give the first item a value.")
    if len(words)==2:return {"subject":subject,"relation":"","object":None}
    relation=_model.clean_relation(words[2].replace("-","_"))
    other={"type":_norm_type(words[3]),"value":_model.text(words[4],300)}
    if not other["value"]:raise ValueError("Give the second item a value.")
    return {"subject":subject,"relation":relation,"object":other}
def _account_fields(value):
    platform="";handle=value;url=""
    if "://" in value:
        url=value
        host=value.split("://",1)[1].split("/",1)[0].lower()
        host=host[4:] if host.startswith("www.") else host
        platform=PLATFORM_HOSTS.get(host,"")
        handle=[part for part in value.split("://",1)[1].split("?",1)[0].split("/")[1:] if part][-1:] or [host]
        handle=handle[0]
    elif ":" in value:
        name,_colon,handle=value.partition(":")
        platform=PLATFORM_NAMES.get(name.strip().lower(),name.strip())
    handle=handle.strip().lstrip("@")
    fields={"handle":handle,"verification_status":"Unverified"}
    if platform in PLATFORM_HOSTS.values():fields["platform"]=platform
    else:
        fields["platform"]="Other"
        if platform:fields["other_platform"]=platform
    fields["account_name"]=handle+(" on "+(platform or "unknown platform"))
    if url:fields["profile_url"]=url
    return fields
def _host_fields(value):
    try:
        address=ipaddress.ip_address(value)
        key="ipv6_addresses" if address.version==6 else "ipv4_addresses"
        return {key:str(address)},{"host_name":str(address),key:[str(address)]}
    except ValueError:return {"hostnames":value.lower()},{"host_name":value.lower(),"hostnames":[value.lower()]}
def _record(section,match,fields):return {section:[{"match":match,"fields":fields}]}
def entity_batch(item):
    kind=item["type"];value=item["value"]
    if kind=="person":return {"records":_record("employees",{"full_name":value},{"full_name":value})}
    if kind=="email":return {"fields":{"company.business_emails":[value]}}
    if kind=="phone":return {"fields":{"company.main_phone_numbers":[value]}}
    if kind=="domain":return {"records":_record("domains",{"domain_name":value.lower()},{"domain_name":value.lower()})}
    if kind=="host":
        match,fields=_host_fields(value)
        return {"records":_record("hosts",match,fields)}
    if kind=="account":
        fields=_account_fields(value)
        return {"records":_record("social_accounts",{"account_name":fields["account_name"]},fields)}
    if kind=="username":return {"records":_record("identity",{"account_name":value},{"account_name":value})}
    if kind=="asn":return {"records":_record("asns",{"asn":value.upper()},{"asn":value.upper()})}
    if kind=="document":return {"records":_record("documents",{"title":value},{"title":value})}
    if kind=="breach":return {"records":_record("breaches",{"breach_name":value},{"breach_name":value})}
    return {}
def _merge(into,part):
    for path,items in (part.get("fields") or {}).items():into.setdefault("fields",{}).setdefault(path,[]).extend(items)
    for section,items in (part.get("records") or {}).items():into.setdefault("records",{}).setdefault(section,[]).extend(items)
    return into
def _is_root(row,value):
    names={_model.text(row.get("name")).lower()}
    profile=(row.get("profile") or {}).get("fields") or {}
    for path in ("company.company_name","company.legal_name"):
        for entry in _model.entries(profile.get(path)):names.add(_model.stored_value(entry).lower())
    return value.lower() in names
def plan(row,parsed):
    subject=parsed["subject"];other=parsed["object"];relation=parsed["relation"]
    if subject["type"]=="organization" and not other:
        if _is_root(row,subject["value"]):raise ValueError("That is this profile already.")
        raise ValueError("Keep another organization as its own profile and link the two.")
    batch={}
    link=None
    combo=(subject["type"],relation,other["type"]) if other else None
    if other is None:_merge(batch,entity_batch(subject))
    elif combo in PLACED:
        person={"full_name":subject["value"]}
        if combo==("person","has_email","email"):_merge(batch,{"records":_record("employees",person,{"full_name":subject["value"],"work_emails":[other["value"]]})})
        elif combo==("person","has_phone","phone"):_merge(batch,{"records":_record("employees",person,{"full_name":subject["value"],"work_phones":[other["value"]]})})
        elif combo==("person","uses_username","username"):_merge(batch,{"records":_record("employees",person,{"full_name":subject["value"],"work_account_names":[other["value"]]})})
        elif combo==("person","has_account","account"):
            fields=_account_fields(other["value"])
            _merge(batch,entity_batch(subject))
            _merge(batch,{"records":_record("social_accounts",{"account_name":fields["account_name"]},dict(fields,employee={"match":dict(person)}))})
        elif combo==("person","works_for","organization"):
            if not _is_root(row,other["value"]):raise ValueError("A person here can only work for this profile's organization.")
            _merge(batch,entity_batch(subject))
        elif combo[0] in ("person","username") and combo[1]=="appears_in":
            _merge(batch,entity_batch(subject))
            ref_field,match=("affected_employees",{"full_name":subject["value"]}) if combo[0]=="person" else ("affected_accounts",{"account_name":subject["value"]})
            _merge(batch,{"records":_record("breaches",{"breach_name":other["value"]},{"breach_name":other["value"],ref_field:[{"match":match}]})})
        elif combo==("person","authored","document"):
            _merge(batch,entity_batch(subject))
            _merge(batch,{"records":_record("documents",{"title":other["value"]},{"title":other["value"],"authors":[subject["value"]]})})
    else:
        for item in (subject,other):
            if item["type"]=="organization":raise ValueError("Link another organization from its own profile.")
            _merge(batch,entity_batch(item))
        link={"from":subject,"to":other,"relation":relation}
    return batch,link
def find_ref(projection,item):
    kind=item["type"];value=item["value"].lower()
    if kind=="host":
        found=projection.names.get(("host",value))
        if found:return found
    if kind in ("domain","asn"):
        found=projection.names.get((kind,value.lstrip("*.")))
        if found:return found
    for ref,entity in projection.entities.items():
        if entity["type"]!=kind:continue
        if entity["label"].lower()==value or (kind=="account" and str(entity["fields"].get("handle") or "").lower().lstrip("@")==value.split(":")[-1].split("/")[-1].lstrip("@")):return ref
    return ""
def _personal_domains():
    from Cores.Services.profiles.importers import recon as _recon
    return set(_recon.PERSONAL_MAIL_DOMAINS)
def _add(items,seen,kind,value,line,personal=False):
    key=(kind,value.lower())
    if key in seen or len(items)>=EXTRACT_ITEMS_MAX:return
    seen.add(key)
    items.append({"type":kind,"value":value,"line":line,"personal":personal})
def _quote(value):return '"'+value.replace('"',"")+'"'
def extract(text):
    if not isinstance(text,str):raise ValueError("Paste some text.")
    if len(text)>EXTRACT_TEXT_MAX:raise ValueError("Paste at most 1 MB of text.")
    items=[];seen=set();personal=_personal_domains()
    taken=set()
    for match in _EMAIL_RX.finditer(text):
        email=match.group(0).strip(".").lower()
        taken.add(email.rpartition("@")[2])
        _add(items,seen,"email",email,"email "+_quote(email),email.rpartition("@")[2] in personal)
    for match in _URL_RX.finditer(text):
        url=match.group(0).rstrip(".,;:)]}'\"")
        host=url.split("://",1)[1].split("/",1)[0].split(":",1)[0].lower()
        bare=host[4:] if host.startswith("www.") else host
        if bare in PLATFORM_HOSTS and "/" in url.split("://",1)[1].strip("/"):
            _add(items,seen,"account",url,"account "+_quote(url))
        elif host:_add(items,seen,"domain",host,"domain "+_quote(host))
        taken.add(host)
    for match in _IPV4_RX.finditer(text):
        try:address=str(ipaddress.IPv4Address(match.group(0)))
        except ValueError:continue
        _add(items,seen,"host",address,"host "+_quote(address))
    for match in _IPV6_RX.finditer(text):
        try:address=ipaddress.IPv6Address(match.group(0)).compressed
        except ValueError:continue
        _add(items,seen,"host",address,"host "+_quote(address))
    for match in _DOMAIN_RX.finditer(_EMAIL_RX.sub(" ",_URL_RX.sub(" ",text))):
        name=match.group(0).lower().rstrip(".")
        if name in taken or name.replace(".","").isdigit():continue
        _add(items,seen,"domain",name,"domain "+_quote(name))
    for match in _ASN_RX.finditer(text):_add(items,seen,"asn",match.group(0).upper(),"asn "+match.group(0).upper())
    for match in _PHONE_RX.finditer(text):
        raw=match.group(0).strip()
        digits=sum(1 for char in raw if char.isdigit())
        if digits<8 or _IPV4_RX.fullmatch(raw) or re.fullmatch(r"\d{4}-\d{2}-\d{2}",raw):continue
        _add(items,seen,"phone",raw,"phone "+_quote(raw))
    for match in _HANDLE_RX.finditer(text):_add(items,seen,"username",match.group(0)[1:],"username "+_quote(match.group(0)[1:]))
    counts={}
    for item in items:counts[item["type"]]=counts.get(item["type"],0)+1
    return {"items":items,"counts":counts,"truncated":len(items)>=EXTRACT_ITEMS_MAX}
