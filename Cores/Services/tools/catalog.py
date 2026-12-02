import copy,json,os,threading
from Cores.Services.tools import model as _model
BUILTIN_FILE=os.path.join(os.path.dirname(os.path.abspath(__file__)),"builtin_tools.json")
CATALOG_VERSION=1
_CACHE={}
_LOCK=threading.Lock()
def _load():
    with open(BUILTIN_FILE,"r",encoding="utf-8") as handle:data=json.load(handle)
    if data.get("catalog_version")!=CATALOG_VERSION:raise ValueError("builtin_tools.json has catalog_version %r, expected %d."%(data.get("catalog_version"),CATALOG_VERSION))
    tools=[];seen=set()
    for entry in data.get("tools") or []:
        record,errors=_model.normalize_record(dict(entry,source="builtin"))
        if errors:raise ValueError("builtin_tools.json: %s: %s"%(entry.get("id"),errors))
        if record["id"] in seen:raise ValueError("builtin_tools.json: duplicate id %s"%record["id"])
        seen.add(record["id"])
        record["created_at"]="";record["updated_at"]="";record["revision"]=1
        tools.append(record)
    problems=_model.check_unique(tools)
    if problems:raise ValueError("builtin_tools.json: %s"%problems)
    return tools
def builtin_tools():
    with _LOCK:
        if "tools" not in _CACHE:_CACHE["tools"]=_load()
        return copy.deepcopy(_CACHE["tools"])
def builtin_ids():return {record["id"] for record in builtin_tools()}
def builtin_by_id():return {record["id"]:record for record in builtin_tools()}
