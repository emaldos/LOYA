import html,html.parser,ipaddress,json,re
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
PLACEHOLDER_PATTERN=re.compile(r"(?<!\$)\{([^{}\r\n\"'$`,;=|<>()*\\]{1,64})\}")
NUMERIC_PATTERN=re.compile(r"^[\d\s.]+$")
IPV4_PATTERN=re.compile(r"(?<![\w.{])((?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3})(?![\w.])")
EMAIL_PATTERN=re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b")
DOCUMENTATION_NETWORKS=tuple(ipaddress.ip_network(network) for network in ("192.0.2.0/24","198.51.100.0/24","203.0.113.0/24"))
EXAMPLE_DOMAINS=("example.com","example.org","example.net","example.invalid","example")
UNSAFE_TAGS=("script","style","iframe","object","embed","noscript","template","svg","math","form","button","select","textarea")
BLOCK_TAGS=("p","div","section","article","header","footer","blockquote","figure","figcaption","details","summary")
HEADING_TAGS=("h1","h2","h3","h4","h5","h6")
SCHEMA_PREFIX="loya."
def schema_name(profile_id):return SCHEMA_PREFIX+profile_id+".v1"
def primary_file(profile_id,position):return _profiles.get(profile_id).primary_files[position]
def file_pattern_path(profile_id,position,stem):return primary_file(profile_id,position).replace("*",stem)
def record_stem(record):return record.record_type.replace("_","-")+"-"+record.id.split(":",1)[1]
def placeholders(text):
    found=[]
    for match in PLACEHOLDER_PATTERN.finditer(html.unescape(str(text or ""))):
        name=match.group(1).strip()
        if not name or NUMERIC_PATTERN.match(name):continue
        token="{"+name+"}"
        if token not in found:found.append(token)
    return found
def _real_address(text):
    try:address=ipaddress.ip_address(text)
    except ValueError:return False
    if address.is_loopback or address.is_unspecified:return False
    return not any(address in network for network in DOCUMENTATION_NETWORKS)
def real_values(text):
    text=str(text or "")
    kinds=[]
    if any(_real_address(match.group(1)) for match in IPV4_PATTERN.finditer(text)):kinds.append("ipv4")
    if any(not any(match.group(1).lower()==domain or match.group(1).lower().endswith("."+domain) for domain in EXAMPLE_DOMAINS) for match in EMAIL_PATTERN.finditer(text)):kinds.append("email")
    return kinds
def attribute(record,*names,default=None):
    attributes=record.attributes or {}
    for name in names:
        value=attributes.get(name)
        if value not in (None,"",[],{}):return value
    return default
def parse_json(value):
    if isinstance(value,(dict,list)):return value
    if isinstance(value,(bytes,bytearray)):value=value.decode("utf-8","replace")
    if isinstance(value,str) and value.strip()[:1] in ("{","["):
        try:return json.loads(value)
        except ValueError:return None
    return None
def text_list(value):
    if value in (None,""):return []
    if isinstance(value,str):value=[part for part in re.split(r"[\n,]",value)]
    if not isinstance(value,(list,tuple)):value=[value]
    out=[]
    for item in value:
        text=_models.normalize_text(item).strip() if isinstance(item,(str,int,float)) and not isinstance(item,bool) else ""
        if text and text not in out:out.append(text)
    return out
class _MarkdownParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines=[];self.current=[];self.skip=0;self.preformatted=0;self.lists=[];self.row=None;self.header_done=False;self.cell=None;self.link=None
    def flush(self):
        text="".join(self.current)
        if not self.preformatted:text=re.sub(r"[ \t]+"," ",text).strip()
        if text:self.lines.append(text)
        self.current=[]
    def handle_starttag(self,tag,attrs):
        if tag in UNSAFE_TAGS:self.skip+=1;return
        if self.skip:return
        if tag in HEADING_TAGS:self.flush();self.current.append("#"*int(tag[1])+" ")
        elif tag in BLOCK_TAGS:self.flush()
        elif tag=="br":self.current.append("\n" if self.preformatted else " ")
        elif tag in ("ul","ol"):self.flush();self.lists.append([tag,0])
        elif tag=="li":
            self.flush()
            if self.lists:
                self.lists[-1][1]+=1
                marker=str(self.lists[-1][1])+". " if self.lists[-1][0]=="ol" else "- "
            else:marker="- "
            self.current.append("  "*max(0,len(self.lists)-1)+marker)
        elif tag=="pre":self.flush();self.preformatted+=1;self.lines.append("```")
        elif tag=="code" and not self.preformatted:self.current.append("`")
        elif tag in ("strong","b"):self.current.append("**")
        elif tag in ("em","i"):self.current.append("_")
        elif tag=="tr":self.flush();self.row=[]
        elif tag in ("td","th"):self.cell=[]
        elif tag=="hr":self.flush();self.lines.append("---")
    def handle_endtag(self,tag):
        if tag in UNSAFE_TAGS:self.skip=max(0,self.skip-1);return
        if self.skip:return
        if tag in HEADING_TAGS or tag in BLOCK_TAGS or tag=="li":self.flush()
        elif tag in ("ul","ol"):
            self.flush()
            if self.lists:self.lists.pop()
        elif tag=="pre":self.flush();self.preformatted=max(0,self.preformatted-1);self.lines.append("```")
        elif tag=="code" and not self.preformatted:self.current.append("`")
        elif tag in ("strong","b"):self.current.append("**")
        elif tag in ("em","i"):self.current.append("_")
        elif tag in ("td","th") and self.row is not None and self.cell is not None:self.row.append(re.sub(r"\s+"," ","".join(self.cell)).strip().replace("|","/"));self.cell=None
        elif tag=="tr" and self.row is not None:
            self.lines.append("| "+" | ".join(self.row)+" |")
            if not self.header_done:self.lines.append("|"+"|".join(" --- " for _ in self.row)+"|");self.header_done=True
            self.row=None
        elif tag=="table":self.header_done=False
    def handle_data(self,data):
        if self.skip:return
        if self.cell is not None:self.cell.append(data)
        else:self.current.append(data)
    def result(self):
        self.flush()
        return "\n".join(self.lines).strip()
def html_to_markdown(text):
    parser=_MarkdownParser()
    parser.feed(str(text or ""));parser.close()
    return parser.result()
def to_markdown(text,content_format="text"):
    if text in (None,"",[],{}):return ""
    if isinstance(text,(list,tuple)):text="\n".join(str(item) for item in text if isinstance(item,(str,int,float)) and not isinstance(item,bool))
    elif not isinstance(text,str):text=str(text) if isinstance(text,(int,float)) and not isinstance(text,bool) else ""
    if content_format=="html":return html_to_markdown(text)
    return _models.normalize_text(text).strip()
def plain_text(text,content_format="text"):
    markdown=to_markdown(text,content_format)
    lines=[]
    for line in markdown.split("\n"):
        line=re.sub(r"^#{1,6}\s+","",line.strip())
        if line=="```" or line=="---" or re.match(r"^\|[\s|:-]+\|$",line):continue
        line=re.sub(r"(\*\*|__|`)","",line)
        if line:lines.append(line)
    return "\n".join(lines)
HTML_PATTERN=re.compile(r"<(?:[a-zA-Z][a-zA-Z0-9]*)(?:\s[^>]*)?/?>")
def detected_format(value,content_format=None):
    if content_format and content_format!="text":return content_format
    return "html" if isinstance(value,str) and HTML_PATTERN.search(value) else "text"
def prose(value,content_format=None):return plain_text(value,detected_format(value,content_format))
def prose_markdown(value,content_format=None):return to_markdown(value,detected_format(value,content_format))
def first_paragraph(text,content_format="text",limit=600):
    for block in re.split(r"\n\s*\n|\n(?=#)",to_markdown(text,content_format)):
        cleaned=plain_text(block,"markdown")
        if cleaned:return cleaned[:limit]
    return ""
def related(record,relationship_type):return sorted({item["target"] for item in record.relationships or [] if item.get("type")==relationship_type})
def relationships_of(record,relationship_type):return sorted((item for item in record.relationships or [] if item.get("type")==relationship_type),key=_models.canonical_json)
def _entity_values(record,namespace,relationship_type,reference_kind,attribute_names):
    found=[]
    def add(value):
        try:entity=_models.entity_id(namespace,str(value).split(":",1)[1] if str(value).startswith(namespace+":") else value)
        except ValueError:return
        if entity not in found:found.append(entity)
    if record.entity_id and record.entity_id.startswith(namespace+":"):add(record.entity_id)
    for target in related(record,relationship_type):add(target)
    for item in record.references or []:
        if item.get("kind")==reference_kind:add(item.get("value"))
    for value in text_list(attribute(record,*attribute_names)):add(value)
    return sorted(found)
def entities(record):
    return {"cve":_entity_values(record,"cve","references_cve","cve",("cves","cve_ids","cve")),"cwe":_entity_values(record,"cwe","has_cwe","cwe",("cwe","cwes")),"owasp":_entity_values(record,"owasp","has_owasp","owasp",("owasp",)),"attack":_entity_values(record,"attack","maps_to_attack","attack",("attack","attack_ids","techniques"))}
def strip_namespace(values):return [value.split(":",1)[1] for value in values]
def urls(record):
    found=set()
    for item in record.references or []:
        if item.get("url"):found.add(item["url"])
        elif item.get("kind")=="url" and item.get("value"):found.add(item["value"])
    return sorted(found)
def provenance(record):
    source=record.source or {}
    out={"record_id":record.id,"record_type":record.record_type,"source_key":source.get("key"),"origin":source.get("origin"),"licenses":sorted(source.get("licenses") or []),"source_hash":source.get("source_hash"),"content_hash":record.content_hash}
    if source.get("version"):out["source_version"]=source["version"]
    if source.get("url"):out["source_url"]=source["url"]
    return out
def token_estimate(text):
    text=str(text or "")
    return (len(text)+3)//4 if text else 0
def compact(mapping):return {key:value for key,value in mapping.items() if value not in (None,"",[],{})}
def output_row(profile_id,path,file_format,payload,record_ids,group_key="",token_text=None):
    ids=tuple(sorted(set(record_ids)))
    return _contracts.OutputRow(profile_id=profile_id,path=path,file_format=file_format,payload=payload,record_ids=ids,group_key=group_key or (ids[0] if ids else ""),token_estimate=token_estimate(token_text if token_text is not None else _models.canonical_json(payload) if not isinstance(payload,str) else payload))
def option(context,name,default=None):
    options=getattr(context,"options",None) or {}
    value=options.get(name)
    return default if value is None else value
def optional_format_requested(context,profile_id,file_format):
    requested=option(context,"optional_formats",())
    if isinstance(requested,dict):requested=requested.get(profile_id,())
    if isinstance(requested,str):requested=(requested,)
    return file_format in tuple(requested or ()) and file_format in _profiles.get(profile_id).optional_formats and _profiles.optional_format_available(file_format)
