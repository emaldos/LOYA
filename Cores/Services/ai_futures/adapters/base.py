import html,json,os,re
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import registry as _registry
BATCH_SIZE=200
PAGE_SIZE=1000
TITLE_LIMIT=1000
TAG_LIMIT=120
CATEGORY_LIMIT=200
CATEGORY_DEPTH=32
NATURAL_KEY_LIMIT=300
REFERENCE_LIMIT=2000
CVE_PATTERN=re.compile(r"\bCVE-\d{4}-\d{4,19}\b",re.I)
CWE_PATTERN=re.compile(r"\bCWE-(\d{1,6})\b",re.I)
OWASP_PATTERN=re.compile(r"\b((?:A|API|M|K|LLM)\d{1,2}:\d{4})\b")
ATTACK_PATTERN=re.compile(r"\bT\d{4}(?:\.\d{3})?\b")
URL_PATTERN=re.compile(r"^https?://[^\s\"'<>`]+$",re.I)
CVSS_V2_PATTERN=re.compile(r"^\(?AV:[LAN]/AC:[HML]/Au:[MSN]/")
TABLE_NAME_PATTERN=re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
def text(value):
    if value is None:return ""
    if isinstance(value,(bytes,bytearray)):return bytes(value).decode("utf-8","replace")
    if isinstance(value,(dict,list,tuple)):return ""
    return str(value)
def clip(value,limit):
    value=text(value).strip()
    return value if len(value)<=limit else value[:limit].rstrip()
def number(value,low=None,high=None):
    if value is None or isinstance(value,bool):return None
    try:result=float(str(value).replace(",","."))
    except (TypeError,ValueError):return None
    if result!=result or result in (float("inf"),float("-inf")):return None
    if (low is not None and result<low) or (high is not None and result>high):return None
    return result
def parse_json(value,default=None):
    if isinstance(value,(dict,list)):return value
    if isinstance(value,(bytes,bytearray)):value=bytes(value).decode("utf-8","replace")
    if not isinstance(value,str) or not value.strip():return default
    try:return json.loads(value)
    except ValueError:return default
def unique_strings(values,limit=TAG_LIMIT):
    out=[];seen=set()
    for value in values or ():
        item=" ".join(text(value).split())[:limit].strip()
        if not item or item.lower() in seen:continue
        seen.add(item.lower());out.append(item)
    return out
def split_tags(value):
    if isinstance(value,(list,tuple)):return unique_strings(value)
    return unique_strings(re.split(r"[,;\r\n]+",text(value)))
def category_path(*parts):
    out=[]
    for part in parts:
        for piece in text(part).split("/"):
            piece=" ".join(piece.split())[:CATEGORY_LIMIT]
            if piece:out.append(piece)
    return out[:CATEGORY_DEPTH]
def html_text(value):return html.escape(text(value),quote=False)
def natural(value):return clip(value,NATURAL_KEY_LIMIT) or "0"
def cvss_version(vector):
    vector=text(vector).strip()
    for version in ("4.0","3.1","3.0"):
        if vector.upper().startswith("CVSS:"+version+"/"):return version
    return "2.0" if CVSS_V2_PATTERN.match(vector) else None
def cvss_score_entry(version,vector,score=None,severity=None):
    version=text(version).strip() or cvss_version(vector)
    if version not in _models.CVSS_VERSIONS or not text(vector).strip():return None
    severity=text(severity).lower().strip()
    return _models.cvss_entry(version,clip(vector,300),number(score,0,10),severity if severity in _models.SEVERITIES+("none",) else None)
def entity(namespace,value):
    try:return _models.entity_id(namespace,value)
    except (ValueError,TypeError):return None
def cve_ids(value):return unique_strings([match.upper() for match in CVE_PATTERN.findall(text(value))])
def cwe_ids(value):return unique_strings(["CWE-"+match for match in CWE_PATTERN.findall(text(value))])
def owasp_ids(value):return unique_strings(OWASP_PATTERN.findall(text(value)))
def url_reference(value,title=None):
    value=clip(value,REFERENCE_LIMIT)
    if not value:return None
    return _models.reference("url",value,url=value if URL_PATTERN.match(value) else None,title=clip(title,500) or None)
class Relationships:
    def __init__(self):
        self.items=[];self.seen=set()
    def add(self,relationship_type,target,**attributes):
        if not target or not (_models.is_record_id(target) or _models.is_entity_id(target)):return
        item=_models.relationship(relationship_type,target,**{name:value for name,value in attributes.items() if value is not None})
        marker=_models.canonical_json(item)
        if marker in self.seen:return
        self.seen.add(marker);self.items.append(item)
class References:
    def __init__(self):
        self.items=[];self.seen=set()
    def add(self,item):
        if not item:return
        marker=(item["kind"],item["value"].lower())
        if marker in self.seen:return
        self.seen.add(marker);self.items.append(item)
    def add_kind(self,kind,value,url=None,title=None):
        value=clip(value,REFERENCE_LIMIT)
        if value:self.add(_models.reference(kind,value,url=url if url and URL_PATTERN.match(url) else None,title=clip(title,500) or None))
def data_path(*parts):return os.path.join(_common_db.data_dir(),*parts)
def table_exists(cursor,name):
    cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,))
    return cursor.fetchone() is not None
def top_level_fields(source):
    names=[]
    for field in source.allowed_fields+source.pseudonymized_fields+tuple(name for name,_allowed in source.row_filter):
        name=field.split(".",1)[0].replace("[]","")
        if name not in names:names.append(name)
    return names
def database_present():
    path=_common_db.db_path()
    return os.path.isfile(path) and os.path.getsize(path)>0
def read_table(context,key,order_by="rowid",skip=None):
    for row in _table_rows(context,key,order_by):
        if _registry.row_allowed(key,row):yield row
        elif skip is not None:skip("row_filtered")
def _table_rows(context,key,order_by):
    source=_registry.require_readable(key,context.include_review)
    table=source.name
    if source.kind!="db" or not TABLE_NAME_PATTERN.match(table) or not database_present():return
    with _common_db.connection(timeout=10) as connection:
        cursor=connection.cursor()
        if not table_exists(cursor,table):return
        present=set(_common_db.table_cols(cursor,table))
        columns=[name for name in top_level_fields(source) if name in present]
        if not columns:return
        order=order_by if order_by in present or order_by=="rowid" else "rowid"
        if order!="rowid":
            cursor.execute("SELECT "+",".join('"'+name+'"' for name in columns)+' FROM "'+table+'" ORDER BY '+order)
            rows=[]
            while True:
                context.check_cancelled()
                batch=cursor.fetchmany(BATCH_SIZE)
                if not batch:break
                rows.extend(dict(zip(columns,values)) for values in batch)
    if order!="rowid":
        yield from rows
        return
    selected="SELECT rowid,"+",".join('"'+name+'"' for name in columns)+' FROM "'+table+'" WHERE rowid>? ORDER BY rowid LIMIT '+str(PAGE_SIZE)
    last=-2**63
    while True:
        context.check_cancelled()
        with _common_db.connection(timeout=10) as connection:batch=connection.execute(selected,(last,)).fetchall()
        if not batch:return
        last=batch[-1][0]
        for values in batch:yield dict(zip(columns,values[1:]))
        if len(batch)<PAGE_SIZE:return
def count_table(context,key):
    source=_registry.require_readable(key,context.include_review)
    if source.kind!="db" or not TABLE_NAME_PATTERN.match(source.name) or not database_present():return 0
    with _common_db.connection(timeout=10) as connection:
        cursor=connection.cursor()
        if not table_exists(cursor,source.name):return 0
        cursor.execute('SELECT COUNT(*) FROM "'+source.name+'"')
        return int(cursor.fetchone()[0] or 0)
def doc_key(relative):return "doc:"+relative
def read_doc(context,key,relative):
    _registry.require_readable(key,context.include_review)
    return _doc_store.read_json(data_path(*relative.split("/")),None)
def doc_names(pattern):
    head,_star,tail=pattern.partition("*")
    if _doc_store.active():
        if not _doc_store.available():raise _common_db.DatabaseLocked(_common_db.ENCRYPTED_MESSAGE)
        names=[name for name in _doc_store.list_names(head) if name.endswith(tail) and len(name)>len(head)+len(tail)]
        return sorted(name for name in names if "/" not in name[len(head):len(name)-len(tail)])
    folder=data_path(*[part for part in head.split("/") if part])
    try:entries=sorted(os.listdir(folder))
    except OSError:return []
    out=[]
    for entry in entries:
        if tail.startswith("/"):
            relative=head+entry+tail
            if os.path.isfile(data_path(*relative.split("/"))):out.append(relative)
        elif entry.endswith(tail) and len(entry)>len(tail) and os.path.isfile(os.path.join(folder,entry)):out.append(head+entry)
    return out
def target_pseudonym(context,profile_id,target_id):
    if not text(target_id).strip():return None
    return context.target_entity(text(profile_id).strip(),text(target_id).strip())
def record_key(record_type,key,natural_key):return _models.stable_id(record_type,key,natural(natural_key))
class BaseAdapter(_contracts.SourceAdapter):
    def __init__(self):
        self.skipped={}
    def adapter_path(self):return type(self).__module__+":"+type(self).__name__
    def skip(self,reason):self.skipped[reason]=self.skipped.get(reason,0)+1
    def primary_keys(self,context):
        out=[]
        for key in self.concrete_keys(context):
            source=_registry.decision(key)
            if source.readable and source.record_types and not source.relationship_only and not source.parent and context.selected(key):out.append(key)
        return out
    def records_for(self,key,context):raise NotImplementedError
    def iter_records(self,context):
        self.check_access(context)
        done=0
        for key in self.primary_keys(context):
            for record in self.records_for(key,context):
                context.check_cancelled()
                if record is None:continue
                done+=1
                if done%BATCH_SIZE==0:context.report("read",done)
                yield record
        context.report("read",done)
    def count_records(self,context):
        self.check_access(context)
        total=0
        for key in self.primary_keys(context):
            if _registry.decision(key).kind!="db":return None
            total+=count_table(context,key)
        return total
    def emit(self,record_type,key,natural_key,fields,title,content,content_format="text",licenses=None,version=None,url=None,origin=None,**values):
        natural_key=natural(natural_key)
        try:
            record=_models.Record(id=_models.stable_id(record_type,key,natural_key),record_type=record_type,title=clip(title,TITLE_LIMIT) or "Untitled",content=text(content),content_format=content_format,source=_models.source_info(key,natural_key,fields,adapter=self.adapter_path(),version=version,url=url if url and URL_PATTERN.match(text(url)) else None,origin=origin,licenses=licenses),review_status=_models.REVIEW_PENDING,**values).finalized()
        except (ValueError,TypeError):
            self.skip("invalid_record");return None
        if _models.validate_record(record):
            self.skip("invalid_record");return None
        return record
