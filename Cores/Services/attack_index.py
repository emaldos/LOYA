import json,os,re,threading
INDEX_PATH=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),"Assets","attack","attack-enterprise.json")
TECHNIQUE_ID_RX=re.compile(r"^T\d{4}(?:\.\d{3})?$",re.ASCII)
MAX_PER_FINDING=30
_cache={"path":None,"mtime":None,"data":None}
_lock=threading.Lock()
def _empty():return {"available":False,"attack_version":"","notice":"","techniques":[],"by_id":{}}
def _clean(value,limit):return re.sub(r"[\x00-\x1f\x7f]+"," ",str(value if value is not None else "")).strip()[:limit]
def technique_url(technique_id):return "https://attack.mitre.org/techniques/"+technique_id.replace(".","/")
def load():
    path=INDEX_PATH
    with _lock:
        try:mtime=os.path.getmtime(path)
        except OSError:
            _cache.update({"path":path,"mtime":None,"data":_empty()})
            return _cache["data"]
        if _cache["path"]==path and _cache["mtime"]==mtime and _cache["data"] is not None:return _cache["data"]
        data=_empty()
        try:
            if os.path.getsize(path)<=8*1024*1024:
                with open(path,encoding="utf-8") as handle:raw=json.load(handle)
                rows=[]
                for t in raw.get("techniques") or [] if isinstance(raw,dict) else []:
                    if not isinstance(t,dict) or not TECHNIQUE_ID_RX.match(str(t.get("id") or "")):continue
                    url=str(t.get("url") or "")
                    rows.append({"id":t["id"],"name":_clean(t.get("name"),200),"tactics":[_clean(x,80) for x in t.get("tactics") or [] if isinstance(x,str)][:14],"url":url if url.startswith("https://attack.mitre.org/") else technique_url(t["id"])})
                data={"available":bool(rows),"attack_version":_clean(raw.get("attack_version"),20),"notice":_clean(raw.get("notice"),400),"techniques":rows,"by_id":{t["id"]:t for t in rows}}
        except (OSError,ValueError,TypeError,AttributeError):data=_empty()
        _cache.update({"path":path,"mtime":mtime,"data":data})
        return data
def status():
    data=load()
    return {"available":data["available"],"attack_version":data["attack_version"],"count":len(data["techniques"]),"notice":data["notice"]}
def _public(t,by_id):
    parent=by_id.get(t["id"].split(".")[0]) if "." in t["id"] else None
    return {"id":t["id"],"name":t["name"],"parent":parent["name"] if parent else "","tactics":list(t["tactics"]),"url":t["url"]}
def get(technique_id):
    data=load()
    t=data["by_id"].get(str(technique_id or "").strip().upper())
    return _public(t,data["by_id"]) if t else None
def search(query="",limit=30):
    data=load()
    try:limit=max(1,min(100,int(limit)))
    except (TypeError,ValueError):limit=30
    q=re.sub(r"\s+"," ",str(query or "")).strip().lower()[:100]
    if not data["available"]:return {"available":False,"attack_version":"","results":[]}
    scored=[]
    for t in data["techniques"]:
        tid=t["id"].lower();name=t["name"].lower()
        parent=data["by_id"].get(t["id"].split(".")[0]) if "." in t["id"] else None
        full=((parent["name"].lower()+": ") if parent else "")+name
        if not q:rank=0
        elif tid==q:rank=0
        elif tid.startswith(q):rank=1
        elif name.startswith(q) or full.startswith(q):rank=2
        elif q in full:rank=3
        elif any(q in x.lower() for x in t["tactics"]):rank=4
        else:continue
        scored.append((rank,int(t["id"][1:5]),t["id"],t))
    scored.sort(key=lambda x:x[:3])
    return {"available":True,"attack_version":data["attack_version"],"results":[_public(x[3],data["by_id"]) for x in scored[:limit]]}
def normalize(value,strict=True):
    if isinstance(value,str):value=[x for x in re.split(r"[,;\s]+",value) if x]
    data=load()
    out=[];seen=set()
    for item in value if isinstance(value,(list,tuple)) else []:
        if isinstance(item,str):item={"id":item}
        if not isinstance(item,dict):continue
        technique_id=_clean(item.get("id"),12).upper()
        if not TECHNIQUE_ID_RX.match(technique_id):
            if not strict:continue
            raise ValueError(f"\"{technique_id[:12] or 'empty'}\" is not an ATT&CK technique ID. Use the form T1110 or T1110.003.")
        if technique_id in seen:continue
        seen.add(technique_id)
        known=data["by_id"].get(technique_id)
        if known:out.append({"id":technique_id,"name":known["name"],"tactics":list(known["tactics"]),"url":known["url"]})
        else:out.append({"id":technique_id,"name":_clean(item.get("name"),200),"tactics":[_clean(x,80) for x in item.get("tactics") or [] if isinstance(x,str)][:14],"url":technique_url(technique_id)})
        if len(out)>MAX_PER_FINDING:
            if not strict:return out[:MAX_PER_FINDING]
            raise ValueError(f"A finding can carry at most {MAX_PER_FINDING} ATT&CK techniques.")
    return out
def label(entry):
    if not isinstance(entry,dict):return ""
    name=_clean(entry.get("name"),200)
    data=load()
    technique_id=str(entry.get("id") or "")
    parent=data["by_id"].get(technique_id.split(".")[0]) if "." in technique_id else None
    if parent and name and not name.startswith(parent["name"]):name=parent["name"]+": "+name
    return technique_id+(" "+name if name else "")
