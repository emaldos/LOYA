import copy,json,os,threading
CATALOG_FILE=os.path.join(os.path.dirname(os.path.abspath(__file__)),"profile_catalog.json")
DEFAULT_KIND="host"
_LOCK=threading.Lock()
_CACHE={}
def _resolve(data):
    option_sets=data.get("option_sets") or {}
    sections={}
    fields={}
    for section in data.get("sections") or []:
        sections[section["id"]]=section
        for field in section.get("fields") or []:
            options=field.get("options")
            if isinstance(options,str) and options.startswith("@"):
                field["option_set"]=options[1:]
                field["options"]=list(option_sets.get(options[1:],[]))
            field["section"]=section["id"]
            field["path"]=section["id"]+"."+field["id"]
            field["repeatable"]=bool(section.get("repeatable"))
            fields[field["path"]]=field
    return {"data":data,"sections":sections,"fields":fields}
def _state():
    with _LOCK:
        if "state" not in _CACHE:
            with open(CATALOG_FILE,"r",encoding="utf-8") as handle:_CACHE["state"]=_resolve(json.load(handle))
        return _CACHE["state"]
def load_catalog():return _state()["data"]
def section(section_id):return _state()["sections"].get(str(section_id or ""))
def field(path):
    text=str(path or "").strip()
    if "?" in text:text=text.split("?",1)[0]
    return _state()["fields"].get(text)
def fields():return list(_state()["fields"].values())
def kinds():return [dict(kind) for kind in load_catalog().get("kinds") or []]
def kind_ids():return [kind["id"] for kind in load_catalog().get("kinds") or []]
def default_kind():
    ids=kind_ids()
    return DEFAULT_KIND if DEFAULT_KIND in ids else (ids[0] if ids else DEFAULT_KIND)
def normalize_kind(kind):
    text=str(kind or "").strip().lower()
    return text if text in kind_ids() else default_kind()
def sections_for_kind(kind):
    for item in load_catalog().get("kinds") or []:
        if item["id"]==str(kind or "").strip().lower():return list(item.get("sections") or [])
    return [item["id"] for item in load_catalog().get("sections") or []]
def section_ids():return [item["id"] for item in load_catalog().get("sections") or []]
def public_catalog(config=None):
    if config is None:
        from Cores.Services.profiles import element_config
        config=element_config.load()
    readers={}
    for definition in (config.get("elements") or {}).values():
        if definition.get("hidden"):continue
        for feed in definition.get("feeds") or []:
            base=str(feed).split("?",1)[0]
            readers.setdefault(base,[])
            if definition["name"] not in readers[base]:readers[base].append(definition["name"])
    out=copy.deepcopy(load_catalog())
    for item in out.get("sections") or []:
        item["elements"]=list(readers.get(item["id"],[])) if item.get("type")=="port_set" else []
        for entry in item.get("fields") or []:
            entry["elements"]=list(readers.get(item["id"]+"."+entry["id"],[]))
    out["default_kind"]=default_kind()
    return out
