import datetime,ipaddress,re
FIELD_TYPES=("text","textarea","number","date","url","email","select","multi_select","list","ipv4_list","ipv6_list","ip_list","cidr_list","hostname_list","domain_list","url_list","email_list","phone_list","mac_list","record_ref","record_ref_list")
ELEMENT_VALUE_TYPES=("ipv4","ipv6","ip","cidr","hostname","domain","url","email","port","interface","path","text","secret")
LIST_ITEM_TYPES={"list":"list_item","ipv4_list":"ipv4","ipv6_list":"ipv6","ip_list":"ip","cidr_list":"cidr","hostname_list":"hostname","domain_list":"domain","url_list":"url","email_list":"email","phone_list":"phone","mac_list":"mac","multi_select":"select","record_ref_list":"record_ref"}
LIST_TYPES=tuple(LIST_ITEM_TYPES)
SCALAR_TYPES=tuple(name for name in FIELD_TYPES if name not in LIST_ITEM_TYPES)
TYPED_LIST_MAX=10000
PLAIN_LIST_MAX=2000
URL_SCHEMES=("http","https","ftp","ftps","ws","wss","ssh","smb","ldap","ldaps","rdp")
DNS_RECORD_TYPES=("A","AAAA","CNAME","MX","NS","TXT","SRV","CAA","PTR","SOA")
TEXT_MAX=300
TEXTAREA_MAX=20000
LIST_ITEM_MAX=500
NUMBER_MAX=1000000000
_URL_RX=re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://([^/?#\s]*)(.*)$",re.S)
_LABEL_RX=re.compile(r"^[a-z0-9_-]{1,63}$")
_PHONE_RX=re.compile(r"^[0-9+().x -]+$")
_MAC_SEPARATED_RX=re.compile(r"^[0-9a-f]{2}([:-])[0-9a-f]{2}(\1[0-9a-f]{2}){4}$")
_MAC_DOTTED_RX=re.compile(r"^[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}$")
_RECORD_ID_RX=re.compile(r"^r_[0-9a-f]{12}$")
_INTERFACE_RX=re.compile(r"^[A-Za-z0-9_.:-]{1,32}$")
_DATE_RX=re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FORMAT_RULES={"asn":(re.compile(r"^AS\d{1,10}$",re.I),"Use AS followed by digits, like AS13335"),"sha256":(re.compile(r"^(?:[0-9a-fA-F]{2}:?){31}[0-9a-fA-F]{2}$"),"Use 64 hex characters, colons allowed"),"hex":(re.compile(r"^[0-9a-fA-F]+$"),"Use hex characters only"),"report_link":(re.compile(r"^report:[^/\s]+/finding:\S+$"),"Use report:<report id>/finding:<finding id>"),"evidence_link":(re.compile(r"^evidence:\S+$"),"Use evidence:<evidence id>")}
def _text(raw):
    if raw is None:return ""
    if isinstance(raw,bool):return "true" if raw else "false"
    return str(raw)
def _limit(field,key,default):
    try:return int((field or {}).get(key,default))
    except (TypeError,ValueError):return default
def _single_line(raw,maximum):
    text=_text(raw).strip()
    if not text:return None,"Enter a value",""
    if "\n" in text or "\r" in text:return None,"Use one line per value",""
    if len(text)>maximum:return None,f"Use at most {maximum} characters",""
    return text,"",""
def _plain_text(raw,field):
    text=" ".join(_text(raw).replace("\r\n","\n").replace("\r","\n").split("\n")).strip()
    maximum=_limit(field,"max",TEXT_MAX)
    if not text:return None,"Enter a value",""
    if len(text)>maximum:return None,f"Use at most {maximum} characters",""
    return text,"",""
def _textarea(raw,field):
    text=_text(raw).replace("\r\n","\n").replace("\r","\n").rstrip()
    maximum=_limit(field,"max",TEXTAREA_MAX)
    if not text.strip():return None,"Enter a value",""
    if len(text)>maximum:return None,f"Use at most {maximum} characters",""
    return text,"",""
def _number(raw,field):
    if isinstance(raw,bool):return None,"Enter a whole number",""
    if isinstance(raw,float):
        if not raw.is_integer():return None,"Enter a whole number",""
        value=int(raw)
    elif isinstance(raw,int):value=raw
    else:
        text=_text(raw).strip()
        if not re.fullmatch(r"-?\d+",text):return None,"Enter a whole number",""
        value=int(text)
    low=_limit(field,"min",0);high=_limit(field,"max",NUMBER_MAX)
    if value<low or value>high:return None,f"Use a number from {low} to {high}",""
    return value,"",""
def _date(raw):
    text=_text(raw).strip()
    if not _DATE_RX.match(text):return None,"Use the date format YYYY-MM-DD",""
    try:datetime.date.fromisoformat(text)
    except ValueError:return None,"This date does not exist",""
    return text,"",""
def _ipv4(raw):
    text=_text(raw).strip()
    try:return str(ipaddress.IPv4Address(text)),"",""
    except (ipaddress.AddressValueError,ValueError):return None,"Not a valid IPv4 address",""
def _ipv6(raw):
    text=_text(raw).strip()
    if "%" in text:return None,"Zone ids are not allowed in IPv6 addresses",""
    try:return ipaddress.IPv6Address(text).compressed.lower(),"",""
    except (ipaddress.AddressValueError,ValueError):return None,"Not a valid IPv6 address",""
def _ip(raw):
    value,error,warning=_ipv4(raw)
    if not error:return value,error,warning
    value,error,warning=_ipv6(raw)
    if not error:return value,error,warning
    return None,"Not a valid IP address",""
def _cidr(raw,field=None):
    text=_text(raw).strip()
    if not text:return None,"Enter a value",""
    if "/" not in text:return None,"This is a single address: use the address field",""
    if "%" in text:return None,"Zone ids are not allowed",""
    try:network=ipaddress.ip_network(text,strict=False)
    except ValueError:return None,"Not a valid network in CIDR form",""
    version=_limit(field,"ip_version",0)
    if version in (4,6) and network.version!=version:return None,f"Use an IPv{version} network",""
    warning=""
    try:ipaddress.ip_network(text,strict=True)
    except ValueError:warning="Host bits were cleared"
    return network.compressed.lower(),"",warning
def _hostname(raw,need_dot=False,allow_wildcard=False):
    text=_text(raw).strip().lower()
    if text.endswith("."):text=text[:-1]
    if not text:return None,"Enter a value",""
    wildcard=""
    if allow_wildcard and text.startswith("*."):wildcard,text="*.",text[2:]
    if not text.isascii():
        try:text=text.encode("idna").decode("ascii").lower()
        except UnicodeError:return None,"Not a valid name",""
    if len(wildcard+text)>253:return None,"Use at most 253 characters",""
    labels=text.split(".")
    if not all(_LABEL_RX.match(label) for label in labels):return None,"Use letters, digits, - and _ between the dots" if not need_dot else "Not a valid domain",""
    if need_dot and len(labels)<2:return None,"A domain needs at least one dot",""
    return wildcard+text,"",""
def _domain(raw):return _hostname(raw,True,True)
def _url(raw):
    text=_text(raw).strip()
    if not text:return None,"Enter a value",""
    if len(text)>2048:return None,"Use at most 2048 characters",""
    if re.search(r"\s",text):return None,"A URL has no spaces",""
    match=_URL_RX.match(text)
    if not match:return None,"Use the form scheme://host",""
    scheme,netloc,rest=match.group(1).lower(),match.group(2),match.group(3)
    if scheme not in URL_SCHEMES:return None,"Use one of these schemes: "+", ".join(URL_SCHEMES),""
    userinfo,_at,hostport=netloc.rpartition("@")
    host=hostport
    if host.startswith("["):host=host[1:host.find("]")] if "]" in host else ""
    elif ":" in host:host=host.split(":",1)[0]
    if not host:return None,"The URL needs a host",""
    return scheme+"://"+(userinfo+"@" if _at else "")+hostport.lower()+rest,"",""
def _email(raw):
    text=_text(raw).strip()
    if not text:return None,"Enter a value",""
    if len(text)>254:return None,"Use at most 254 characters",""
    local,at,domain=text.rpartition("@")
    if not at or not local or re.search(r"[\s@]",local):return None,"Use the form name@domain",""
    domain_value,error,_warning=_hostname(domain,True)
    if error:return None,"The part after @ is not a valid domain",""
    return local+"@"+domain_value,"",""
def _phone(raw):
    text=" ".join(_text(raw).split())
    if not text:return None,"Enter a value",""
    if not _PHONE_RX.match(text):return None,"Use digits, spaces and + ( ) - . x only",""
    if len(text)<3 or len(text)>40:return None,"Use 3 to 40 characters",""
    if sum(char.isdigit() for char in text)<3:return None,"A phone number needs at least 3 digits",""
    return text,"",""
def _mac(raw):
    text=_text(raw).strip().lower()
    if _MAC_SEPARATED_RX.match(text):digits=re.sub(r"[:-]","",text)
    elif _MAC_DOTTED_RX.match(text):digits=text.replace(".","")
    else:return None,"Not a valid MAC address",""
    return ":".join(digits[index:index+2] for index in range(0,12,2)),"",""
def _select(raw,field):
    text=_text(raw).strip()
    options=[str(option) for option in ((field or {}).get("options") or [])]
    if not text:return None,"Choose a value",""
    if text in options:return text,"",""
    for option in options:
        if option.lower()==text.lower():return option,"",""
    return None,"Choose one of the listed options",""
def _record_ref(raw):
    text=_text(raw).strip()
    if not _RECORD_ID_RX.match(text):return None,"Not a record id",""
    return text,"",""
def _apply_format(value,field):
    name=(field or {}).get("format")
    if not name or value is None:return value,"",""
    if name=="domain":return _domain(value)
    if name=="dns_record":
        parts=str(value).split(None,1)
        if len(parts)<2 or parts[0].upper() not in DNS_RECORD_TYPES:return None,"Use TYPE value, TYPE one of "+", ".join(DNS_RECORD_TYPES),""
        return parts[0].upper()+" "+parts[1].strip(),"",""
    rule=_FORMAT_RULES.get(name)
    if not rule:return value,"",""
    pattern,message=rule
    if not pattern.match(str(value)):return None,message,""
    if name=="asn":return str(value).upper(),"",""
    if name in ("sha256","hex"):return str(value).lower(),"",""
    return value,"",""
def _list_item(raw,field):
    return _single_line(raw,_limit(field,"max",LIST_ITEM_MAX))
_ITEM_RULES={"list_item":_list_item,"ipv4":lambda raw,field:_ipv4(raw),"ipv6":lambda raw,field:_ipv6(raw),"ip":lambda raw,field:_ip(raw),"cidr":_cidr,"hostname":lambda raw,field:_hostname(raw),"domain":lambda raw,field:_domain(raw),"url":lambda raw,field:_url(raw),"email":lambda raw,field:_email(raw),"phone":lambda raw,field:_phone(raw),"mac":lambda raw,field:_mac(raw),"select":_select,"record_ref":lambda raw,field:_record_ref(raw)}
_SCALAR_RULES={"text":_plain_text,"textarea":_textarea,"number":_number,"date":lambda raw,field:_date(raw),"url":lambda raw,field:_url(raw),"email":lambda raw,field:_email(raw),"select":_select,"record_ref":lambda raw,field:_record_ref(raw)}
def is_list_type(field_type):return field_type in LIST_ITEM_TYPES
def list_max(field_type,field=None):
    default=PLAIN_LIST_MAX if field_type in ("list","multi_select","record_ref_list") else TYPED_LIST_MAX
    return _limit(field,"max_items",default)
def normalize(field_type,raw,field=None):
    if field_type in LIST_ITEM_TYPES:rule=_ITEM_RULES[LIST_ITEM_TYPES[field_type]]
    elif field_type in _SCALAR_RULES:rule=_SCALAR_RULES[field_type]
    else:return None,"Unknown field type",""
    value,error,warning=rule(raw,field)
    if error:return None,error,""
    if field_type in ("text","list"):
        value,format_error,format_warning=_apply_format(value,field)
        if format_error:return None,format_error,""
        warning=warning or format_warning
    return value,"",warning
def _port(raw):
    text=_text(raw).strip()
    match=re.fullmatch(r"(\d{1,5})(?:-(\d{1,5}))?",text)
    if not match:return None,"Use a port number from 1 to 65535"
    low=int(match.group(1));high=int(match.group(2) or low)
    if not 1<=low<=65535 or not 1<=high<=65535 or high<low:return None,"Use a port number from 1 to 65535"
    return (str(low) if match.group(2) is None else f"{low}-{high}"),""
def normalize_element(value_type,raw):
    if value_type=="secret":
        text=_text(raw).strip("\r\n")
        if not text.strip():return None,"Enter a value"
        if len(text)>65536:return None,"Use at most 65536 characters"
        return text,""
    if value_type=="port":return _port(raw)
    if value_type=="interface":
        text=_text(raw).strip()
        return (text,"") if _INTERFACE_RX.match(text) else (None,"Use letters, digits and _ . : - only, up to 32 characters")
    if value_type=="path":
        value,error,_warning=_single_line(raw,1000)
        return value,error
    if value_type=="text":
        value,error,_warning=_single_line(raw,2000)
        return value,error
    rules={"ipv4":_ipv4,"ipv6":_ipv6,"ip":_ip,"cidr":_cidr,"hostname":_hostname,"domain":_domain,"url":_url,"email":_email}
    rule=rules.get(value_type)
    if rule is None:return None,"Unknown value type"
    value,error,_warning=rule(raw)
    return value,error
_DEDUPE_KIND={"list":"fold","ipv4_list":"ip","ipv6_list":"ip","ip_list":"ip","cidr_list":"cidr","hostname_list":"lower","domain_list":"lower","url_list":"url","email_list":"lower","phone_list":"digits","mac_list":"mac","multi_select":"exact","record_ref_list":"exact","record_ref":"exact","select":"exact","text":"fold","textarea":"exact","number":"exact","date":"exact","url":"url","email":"lower","ipv4":"ip","ipv6":"ip","ip":"ip","cidr":"cidr","hostname":"lower","domain":"lower","port":"port","interface":"exact","path":"exact","secret":"exact"}
def dedupe_key(field_type,value):
    text=_text(value).strip()
    kind=_DEDUPE_KIND.get(field_type,"fold")
    if kind=="fold":return text.casefold()
    if kind=="lower":return text.lower().rstrip(".")
    if kind=="digits":return "".join(char for char in text if char.isdigit())
    if kind=="ip":
        try:return ipaddress.ip_address(text).compressed.lower()
        except ValueError:return text.casefold()
    if kind=="cidr":
        try:return ipaddress.ip_network(text,strict=False).compressed.lower()
        except ValueError:return text.casefold()
    if kind=="mac":
        value,error,_warning=_mac(text)
        return value if not error else text.casefold()
    if kind=="url":
        value,error,_warning=_url(text)
        return value if not error else text.casefold()
    if kind=="port":
        try:return str(int(text))
        except ValueError:return text
    return text
def split_bulk(field_type,text):
    raw=_text(text).replace("\r\n","\n").replace("\r","\n")
    if field_type in ("list","text","textarea","path","secret"):parts=raw.split("\n")
    elif field_type in ("multi_select","phone_list"):parts=re.split(r"[\n,;]+",raw)
    else:parts=re.split(r"[\s,;]+",raw)
    return [part.strip() for part in parts if part.strip()]
def _normalize_any(field_type,raw,field=None):
    if field_type in FIELD_TYPES:return normalize(field_type,raw,field)
    if field_type in ELEMENT_VALUE_TYPES:
        value,error=normalize_element(field_type,raw)
        return value,error,""
    return None,"Unknown field type",""
def _existing_value(item):return item.get("value") if isinstance(item,dict) else item
def parse_bulk(field_type,text,existing=(),field=None):
    seen={dedupe_key(field_type,_existing_value(item)) for item in existing or ()}
    items=split_bulk(field_type,text)
    out={"valid":[],"invalid":[],"duplicates":[],"warnings":[],"total":len(items)}
    for item in items:
        value,error,warning=_normalize_any(field_type,item,field)
        if error:
            out["invalid"].append({"value":item,"error":error});continue
        key=dedupe_key(field_type,value)
        if key in seen:
            out["duplicates"].append(value);continue
        seen.add(key)
        out["valid"].append(value)
        if warning:out["warnings"].append({"value":value,"warning":warning})
    return out
