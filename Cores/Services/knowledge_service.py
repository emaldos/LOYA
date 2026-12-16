import json,os,re,secrets,threading,time
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores import settings_lock as _settings_lock
PACKS_FOLDER=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),"Assets","knowledge")
PACK_NAME_RX=re.compile(r"^[a-z][a-z0-9_]{0,39}$")
FIELD_NAME_RX=re.compile(r"^[a-z][a-z0-9_]{0,39}$")
PACK_FILE_MAX_BYTES=16*1024*1024
QUERY_MAX=200
QUERY_WORDS_MAX=12
FILTERS_MAX=8
FILTER_VALUES_MAX=50
FILTER_VALUE_MAX=200
OFFSET_MAX=1000000
PAGE_DEFAULT=100
PAGE_MAX=500
SEARCH_DEFAULT=20
SEARCH_MAX=100
SNIPPET_MAX=160
TITLE_FIELDS={"resources":"name","os_paths":"path","os_triage":"task","os_hardening":"item","os_artifact_map":"artifact","cheatsheets":"command","three_shell":"task","event_ids":"id","filters":"filter","cloud":"command","cloud_misconfig":"title","cloud_logs":"log","tools_index":"name","ai_security":"title","playbooks":"title","glossary":"term","ports":"service"}
SNIPPET_FIELDS=("description","purpose","why","contents","notes","meaning","shows","text","definition","summary","records","fix","category","os","item")
FALLBACK_TITLE_FIELDS=("title","name","term","task","command","id")
HAYSTACK_SKIPPED=("page","reviewed")
_cache={}
_lock=threading.Lock()
def _folder():return PACKS_FOLDER
def _flatten(value,parts):
    if isinstance(value,str):parts.append(value)
    elif isinstance(value,bool) or value is None:return
    elif isinstance(value,(int,float)):parts.append(str(value))
    elif isinstance(value,dict):
        for inner in value.values():_flatten(inner,parts)
    elif isinstance(value,list):
        for inner in value:_flatten(inner,parts)
def _haystack(item):
    parts=[]
    _flatten({key:value for key,value in item.items() if key not in HAYSTACK_SKIPPED},parts)
    return " ".join(parts).lower()
def _read_pack(path):
    if os.path.getsize(path)>PACK_FILE_MAX_BYTES:raise ValueError("pack too large")
    with open(path,encoding="utf-8") as handle:data=json.load(handle)
    if not isinstance(data,dict) or not isinstance(data.get("items"),list) or not isinstance(data.get("pack"),str):raise ValueError("not a knowledge pack")
    items=[item for item in data["items"] if isinstance(item,dict)]
    source=data.get("source") if isinstance(data.get("source"),dict) else {}
    header={"pack":data["pack"],"title":str(data.get("title") or data["pack"]),"version":data.get("version"),"source":{"name":str(source.get("name") or ""),"version":str(source.get("version") or ""),"page":str(source.get("page") or "")},"reviewed":str(data.get("reviewed") or "")}
    return {"header":header,"items":items,"haystacks":[_haystack(item) for item in items]}
def _pack_names():
    try:names=os.listdir(_folder())
    except OSError:return []
    return sorted(name[:-5] for name in names if name.endswith(".json") and PACK_NAME_RX.match(name[:-5]))
def _load(name):
    path=os.path.join(_folder(),name+".json")
    try:stat=os.stat(path)
    except OSError:return None
    stamp=(stat.st_mtime_ns,stat.st_size)
    with _lock:
        cached=_cache.get(name)
        if cached and cached[0]==stamp:return cached[1]
    try:loaded=_read_pack(path)
    except (OSError,ValueError,UnicodeDecodeError):loaded=None
    with _lock:_cache[name]=(stamp,loaded)
    return loaded
def clear_cache():
    with _lock:_cache.clear()
def _pack_name(value):
    name=str(value or "").strip().lower()
    if not PACK_NAME_RX.match(name):raise ValueError("Unknown knowledge pack.")
    return name
def _int_in(value,default,low,high):
    if value is None or value=="":return default
    if isinstance(value,bool):raise ValueError("Offset and limit must be whole numbers.")
    try:number=int(value)
    except (TypeError,ValueError):raise ValueError("Offset and limit must be whole numbers.")
    return max(low,min(high,number))
def _words(query):
    if query is None:return []
    if not isinstance(query,(str,int,float)) or isinstance(query,bool):raise ValueError("The search text must be text.")
    text=str(query).strip().lower()
    if len(text)>QUERY_MAX:raise ValueError(f"Use at most {QUERY_MAX} characters to search.")
    words=text.split()
    if len(words)>QUERY_WORDS_MAX:raise ValueError(f"Use at most {QUERY_WORDS_MAX} words to search.")
    return words
def _filter_value(value):
    if isinstance(value,bool):return "true" if value else "false"
    if isinstance(value,(int,float)):return str(value).lower()
    if isinstance(value,str):
        if len(value)>FILTER_VALUE_MAX:raise ValueError("A filter value is too long.")
        return value.strip().lower()
    raise ValueError("Filter values must be text, numbers or true and false.")
def _filters(filters):
    if filters in (None,"",{}):return []
    if not isinstance(filters,dict):raise ValueError("Filters must be an object of field names and values.")
    if len(filters)>FILTERS_MAX:raise ValueError(f"Use at most {FILTERS_MAX} filters.")
    found=[]
    for field,value in filters.items():
        if not isinstance(field,str) or not FIELD_NAME_RX.match(field):raise ValueError("A filter names an unknown field.")
        values=value if isinstance(value,list) else [value]
        if len(values)>FILTER_VALUES_MAX:raise ValueError(f"Use at most {FILTER_VALUES_MAX} values per filter.")
        cleaned={_filter_value(entry) for entry in values if entry is not None and entry!=""}
        if cleaned:found.append((field,cleaned))
    return found
def _field_values(item,field):
    value=item.get(field)
    if isinstance(value,list):return {_filter_value(entry) for entry in value if isinstance(entry,(str,int,float,bool))}
    if isinstance(value,(str,int,float,bool)):return {_filter_value(value)}
    return set()
def _matches(item,haystack,words,filters):
    if any(word not in haystack for word in words):return False
    return all(_field_values(item,field)&values for field,values in filters)
def _with_source(item,header):
    found=dict(item)
    found.setdefault("page",header["source"]["page"])
    found.setdefault("reviewed",header["reviewed"])
    return found
def packs():
    found=[]
    for name in _pack_names():
        loaded=_load(name)
        if loaded:found.append(dict(loaded["header"],count=len(loaded["items"])))
    return found
def pack(pack_name,query="",filters=None,offset=0,limit=None):
    name=_pack_name(pack_name)
    words=_words(query)
    wanted=_filters(filters)
    start=_int_in(offset,0,0,OFFSET_MAX)
    size=_int_in(limit,PAGE_DEFAULT,1,PAGE_MAX)
    loaded=_load(name)
    if not loaded:raise ValueError("Unknown knowledge pack.")
    matched=[item for item,haystack in zip(loaded["items"],loaded["haystacks"]) if _matches(item,haystack,words,wanted)]
    return {"pack":name,"title":loaded["header"]["title"],"reviewed":loaded["header"]["reviewed"],"items":[_with_source(item,loaded["header"]) for item in matched[start:start+size]],"total":len(matched),"offset":start,"limit":size}
def _title(name,item):
    field=TITLE_FIELDS.get(name)
    value=item.get(field) if field else None
    if value in (None,""):value=next((item.get(key) for key in FALLBACK_TITLE_FIELDS if item.get(key) not in (None,"")),"")
    if name=="ports" and item.get("port") is not None:value=f"{item['port']} {value}".strip()
    return str(value)
def _snippet(item):
    for field in SNIPPET_FIELDS:
        value=item.get(field)
        if isinstance(value,str) and value.strip():return value if len(value)<=SNIPPET_MAX else value[:SNIPPET_MAX-3].rstrip()+"..."
    return ""
def _score(title,haystack,words,query):
    lower=title.lower()
    score=0
    if lower==query:score+=100
    elif lower.startswith(query):score+=50
    elif query in lower:score+=25
    score+=sum(8 for word in words if word in lower)
    score+=sum(1 for word in words if f" {word}" in f" {haystack}")
    return score
def search(query,limit=None):
    words=_words(query)
    size=_int_in(limit,SEARCH_DEFAULT,1,SEARCH_MAX)
    if not words:return {"query":"","items":[],"total":0}
    phrase=" ".join(words)
    found=[]
    for order,name in enumerate(_pack_names()):
        loaded=_load(name)
        if not loaded:continue
        for index,(item,haystack) in enumerate(zip(loaded["items"],loaded["haystacks"])):
            if any(word not in haystack for word in words):continue
            title=_title(name,item)
            found.append((-_score(title,haystack,words,phrase),order,index,name,title,item,loaded["header"]))
    found.sort(key=lambda entry:entry[:3])
    return {"query":phrase,"items":[{"pack":name,"pack_title":header["title"],"title":title,"snippet":_snippet(item),"item":_with_source(item,header)} for _score_value,_order,_index,name,title,item,header in found[:size]],"total":len(found)}
OS_RULES=((("windows server","server 20","windows 20"),"Windows Server"),(("windows","win10","win11","microsoft"),"Windows 11"),(("kali",),"Kali Linux"),(("android",),"Android"),(("ios","iphone","ipad","ipados"),"iOS"),(("macos","mac os","os x","osx","darwin","apple"),"macOS"),(("ubuntu","debian","linux","centos","rhel","red hat","fedora","rocky","alma","suse","arch","alpine","unix","freebsd"),"Ubuntu Server"))
OS_TEXT_MAX=200
NETWORK_OS_RX=re.compile(r"cisco|ios[ -]?x[er]|nx-os|junos")
USER_FILE_NAME="knowledge_user.json"
USER_SCHEMA=1
FAVOURITES_MAX=2000
SITES_MAX=500
ITEM_ID_RX=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}$")
SITE_URL_RX=re.compile(r"^https?://[A-Za-z0-9.-]+(?::\d{1,5})?(?:[/?#][^\s<>\"']*)?$")
SITE_NAME_MAX=120
SITE_URL_MAX=2000
SITE_CATEGORY_MAX=60
SITE_DESCRIPTION_MAX=500
SITE_TAGS_MAX=10
SITE_TAG_MAX=40
def os_match(text):
    if text is None:text=""
    if not isinstance(text,str):raise ValueError("The operating system must be text.")
    lower=text.strip().lower()[:OS_TEXT_MAX]
    found=[]
    for words,name in OS_RULES:
        if any(re.search(r"(?<![a-z])"+re.escape(word),lower) for word in words) and name not in found:found.append(name)
    if "Windows Server" in found and "Windows 11" in found:found.remove("Windows 11")
    if "iOS" in found and NETWORK_OS_RX.search(lower):found.remove("iOS")
    return {"os":found[0] if found else "","candidates":found}
def _user_path():
    return os.path.join(_common_db.data_dir(),USER_FILE_NAME)
def _user_store_ready(path):
    if _common_db.encryption_configured() and not _doc_store.is_doc_path(path):raise ValueError("Favourites and your own sites cannot be saved yet while encryption at rest is on.")
def _clean_user(data):
    data=data if isinstance(data,dict) else {}
    favourites={}
    for name,ids in (data.get("favourites") or {}).items() if isinstance(data.get("favourites"),dict) else []:
        if isinstance(name,str) and PACK_NAME_RX.match(name) and isinstance(ids,list):favourites[name]=[entry for entry in ids if isinstance(entry,str) and ITEM_ID_RX.match(entry)][:FAVOURITES_MAX]
    sites=[]
    for site in data.get("sites") if isinstance(data.get("sites"),list) else []:
        if not isinstance(site,dict) or not isinstance(site.get("id"),str) or not site["id"].startswith("own-") or not ITEM_ID_RX.match(site["id"]):continue
        try:clean=clean_site(site)
        except ValueError:continue
        sites.append(dict(clean,id=site["id"],created_at=str(site.get("created_at") or "")[:40],updated_at=str(site.get("updated_at") or "")[:40]))
    sites=sites[:SITES_MAX]
    return {"schema":USER_SCHEMA,"favourites":{name:ids for name,ids in favourites.items() if ids},"sites":sites}
def user_state():
    found=_clean_user(_settings_lock.read_json(_user_path(),{}))
    return {"favourites":found["favourites"],"sites":found["sites"]}
def _update_user(mutate):
    path=_user_path()
    _user_store_ready(path)
    def change(data):
        clean=_clean_user(data)
        mutate(clean)
        data.clear()
        data.update(clean)
    if _settings_lock.update_json(path,change) is False:raise ValueError("Favourites could not be saved. Unlock LOYA NG and try again.")
    return user_state()
def set_favourite(pack_name,item_id,on=True):
    name=_pack_name(pack_name)
    if name not in _pack_names():raise ValueError("Unknown knowledge pack.")
    identifier=str(item_id if item_id is not None else "").strip()
    if not ITEM_ID_RX.match(identifier):raise ValueError("Unknown knowledge item.")
    def change(data):
        ids=[entry for entry in data["favourites"].get(name,[]) if entry!=identifier]
        if on:
            if len(ids)>=FAVOURITES_MAX:raise ValueError(f"Keep at most {FAVOURITES_MAX} favourites per pack.")
            ids.append(identifier)
        if ids:data["favourites"][name]=ids
        else:data["favourites"].pop(name,None)
    return _update_user(change)
def _site_text(value,limit,label,required=False):
    if value is None:value=""
    if not isinstance(value,str):raise ValueError(f"The {label} must be text.")
    text=re.sub(r"\s+"," ",value).strip()
    if required and not text:raise ValueError(f"Give the site a {label}.")
    if len(text)>limit:raise ValueError(f"Use at most {limit} characters for the {label}.")
    return text
def clean_site(site):
    if not isinstance(site,dict):raise ValueError("A site needs a name and an address.")
    url=_site_text(site.get("url"),SITE_URL_MAX,"address",True)
    if not SITE_URL_RX.match(url):raise ValueError("The address must start with https:// or http:// and name a host.")
    tags=site.get("tags") or []
    if isinstance(tags,str):tags=[part for part in tags.split(",")]
    if not isinstance(tags,list) or len(tags)>SITE_TAGS_MAX:raise ValueError(f"Use at most {SITE_TAGS_MAX} tags.")
    cleaned_tags=[]
    for tag in tags:
        text=_site_text(tag,SITE_TAG_MAX,"tag")
        if text and text not in cleaned_tags:cleaned_tags.append(text)
    return {"name":_site_text(site.get("name"),SITE_NAME_MAX,"name",True),"url":url,"category":_site_text(site.get("category"),SITE_CATEGORY_MAX,"category"),"tags":cleaned_tags,"description":_site_text(site.get("description"),SITE_DESCRIPTION_MAX,"description")}
def save_site(site):
    clean=clean_site(site)
    identifier=str(site.get("id") or "").strip()
    if identifier and not (identifier.startswith("own-") and ITEM_ID_RX.match(identifier)):raise ValueError("Unknown site.")
    stamp=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
    def change(data):
        if identifier:
            current=next((entry for entry in data["sites"] if entry.get("id")==identifier),None)
            if current is None:raise ValueError("Unknown site.")
            current.update(clean,updated_at=stamp)
            return
        if len(data["sites"])>=SITES_MAX:raise ValueError(f"Keep at most {SITES_MAX} sites of your own.")
        data["sites"].append(dict(clean,id="own-"+secrets.token_hex(6),created_at=stamp,updated_at=stamp))
    return _update_user(change)
def delete_site(site_id):
    identifier=str(site_id or "").strip()
    if not identifier.startswith("own-") or not ITEM_ID_RX.match(identifier):raise ValueError("Unknown site.")
    def change(data):
        before=len(data["sites"])
        data["sites"]=[entry for entry in data["sites"] if entry.get("id")!=identifier]
        if len(data["sites"])==before:raise ValueError("Unknown site.")
        data["favourites"]["resources"]=[entry for entry in data["favourites"].get("resources",[]) if entry!=identifier]
        if not data["favourites"]["resources"]:data["favourites"].pop("resources",None)
    return _update_user(change)
