import copy
from Cores.Services import dashboard_service as _dash
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
STATE_KEY="dashboard_defaults"
NAME_MAX=60
KEEP_NAME="My dashboard"
FIRST_DEFAULT="overview"
def shipped():return _dash.SHIPPED_LAYOUTS
def _shipped_by_id():return {layout["id"]:layout for layout in shipped()}
def _copy(cards):return copy.deepcopy(cards)
def _dashboard(d):return d.get("dashboard") if isinstance(d.get("dashboard"),dict) else {}
def _working(d):
    cards=_dashboard(d).get("cards")
    return _dash._clean_loaded(cards) if isinstance(cards,list) and cards else []
def _user(d):
    layouts=d.get("dashboard_layouts")
    return layouts if isinstance(layouts,dict) else {}
def _texts(raw):return [str(item) for item in raw if isinstance(item,str)] if isinstance(raw,list) else []
def _state(d):
    raw=d.get(STATE_KEY)
    if not isinstance(raw,dict):
        fresh=not _working(d) and not _user(d)
        return {"deleted":[],"edited":{},"seen":sorted(_shipped_by_id()) if fresh else []}
    edited={}
    for layout_id,entry in (raw.get("edited") if isinstance(raw.get("edited"),dict) else {}).items():
        if not isinstance(entry,dict):continue
        try:base=max(1,int(entry.get("base_version") or 1))
        except (TypeError,ValueError):base=1
        edited[str(layout_id)]={"name":clean_name(entry.get("name"),False),"cards":_dash._clean_loaded(entry.get("cards")),"base_version":base}
    return {"deleted":_texts(raw.get("deleted")),"edited":edited,"seen":_texts(raw.get("seen"))}
def _save_state(d,state):
    d[STATE_KEY]={"deleted":sorted(set(state["deleted"])),"edited":state["edited"],"seen":sorted(set(state["seen"]))}
def clean_name(raw,required=True):
    name=" ".join(str(raw or "").split())[:NAME_MAX]
    if required and not name:raise ValueError("Layout name is required.")
    return name
def _effective(d,state=None):
    state=state or _state(d)
    out=[]
    for layout in shipped():
        if layout["id"] in state["deleted"]:continue
        edit=state["edited"].get(layout["id"])
        out.append({"key":"default:"+layout["id"],"id":layout["id"],"source":"default","name":(edit["name"] if edit else "") or layout["name"],"description":layout["description"],"cards":_copy(edit["cards"] if edit else layout["cards"]),"edited":bool(edit),"version":layout["version"],"update":bool(edit and edit["base_version"]<layout["version"]),"new":layout["id"] not in state["seen"]})
    stored=_user(d)
    for name in sorted(stored,key=lambda text:str(text).lower()):
        out.append({"key":"user:"+str(name),"id":str(name),"source":"user","name":str(name),"description":"","cards":_dash._clean_loaded(stored[name]),"edited":False,"version":0,"update":False,"new":False})
    return out
def _find(d,key,state=None):
    return next((layout for layout in _effective(d,state) if layout["key"]==key),None)
def active_key(d):
    board=_dashboard(d)
    stored=board.get("active")
    if isinstance(stored,str):return stored if stored and _find(d,stored) else ""
    cards=_working(d)
    state=_state(d)
    if not cards:return "default:"+FIRST_DEFAULT if FIRST_DEFAULT in _shipped_by_id() and FIRST_DEFAULT not in state["deleted"] else ""
    return next((layout["key"] for layout in _effective(d,state) if layout["source"]=="default" and layout["cards"]==cards),"")
def working(d):
    board=_dashboard(d)
    cards=board.get("cards")
    if isinstance(cards,list) and (cards or isinstance(board.get("active"),str)):return _dash._clean_loaded(cards)
    return [dict(card) for card in _dash.DEFAULT_LAYOUT]
def _set_working(d,cards,active,scratch=False):
    d["dashboard"]={"cards":_copy(cards),"active":active}
    if scratch:d["dashboard"]["scratch"]=True
def store_working(d,cards):
    key=active_key(d)
    state=_state(d)
    source,_,ref=key.partition(":")
    known=_shipped_by_id()
    if source=="default" and ref in known:
        edit=state["edited"].get(ref)
        name=edit["name"] if edit else ""
        if cards==known[ref]["cards"] and not name:state["edited"].pop(ref,None)
        else:state["edited"][ref]={"name":name,"cards":_copy(cards),"base_version":edit["base_version"] if edit else known[ref]["version"]}
    elif source=="user" and ref in _user(d):
        layouts=dict(_user(d))
        layouts[ref]=_copy(cards)
        d["dashboard_layouts"]=layouts
    _save_state(d,state)
    _set_working(d,cards,key)
def new_hint(d=None):
    d=_dash._read_settings() if d is None else d
    state=_state(d)
    return [{"id":layout["id"],"name":layout["name"]} for layout in shipped() if layout["id"] not in state["seen"] and layout["id"] not in state["deleted"]]
def _view(layout):
    return {"key":layout["key"],"id":layout["id"],"source":layout["source"],"name":layout["name"],"description":layout["description"],"edited":layout["edited"],"version":layout["version"],"update":layout["update"],"new":layout["new"],"count":len(layout["cards"]),"cards":[{"widget":card["widget"],"size":card["size"]} for card in layout["cards"]]}
def listing(d=None):
    d=_dash._read_settings() if d is None else d
    state=_state(d)
    known=_shipped_by_id()
    active=active_key(d)
    return {"active":active,"custom":bool(not active and _working(d)),"layouts":[_view(layout) for layout in _effective(d,state)],"deleted":[{"id":layout_id,"name":known[layout_id]["name"],"description":known[layout_id]["description"],"count":len(known[layout_id]["cards"])} for layout_id in state["deleted"] if layout_id in known],"edited":sum(1 for layout_id in state["edited"] if layout_id in known and layout_id not in state["deleted"]),"new":new_hint(d)}
def _result(d,kept=""):
    return {"cards":working(d),"active":active_key(d),"kept":kept,"listing":listing(d)}
def _keep_custom(d):
    board=_dashboard(d)
    if active_key(d) or board.get("scratch") is True:return ""
    cards=_working(d)
    if not cards or any(layout["cards"]==cards for layout in _effective(d)):return ""
    layouts=dict(_user(d))
    name=KEEP_NAME;number=2
    while name in layouts:
        name=f"{KEEP_NAME} {number}";number+=1
    layouts[name]=_copy(cards)
    d["dashboard_layouts"]=layouts
    return name
def _mutate(change):
    with _settings_lock:
        d=_dash._load_settings()
        kept=change(d) or ""
        _dash._write_settings(d)
    return _result(d,kept)
def apply(key):
    def change(d):
        layout=_find(d,str(key or ""))
        if layout is None:raise ValueError("Layout not found.")
        kept=_keep_custom(d)
        _save_state(d,_state(d))
        _set_working(d,layout["cards"],layout["key"])
        return kept
    return _mutate(change)
def save_as(name):
    name=clean_name(name)
    def change(d):
        layouts=dict(_user(d))
        layouts[name]=_working(d) or [dict(card) for card in working(d)]
        d["dashboard_layouts"]=layouts
        _save_state(d,_state(d))
        _set_working(d,layouts[name],"user:"+name)
    return _mutate(change)
def rename(key,name):
    name=clean_name(name)
    def change(d):
        state=_state(d)
        layout=_find(d,str(key or ""),state)
        if layout is None:raise ValueError("Layout not found.")
        active=active_key(d)
        if layout["source"]=="default":
            known=_shipped_by_id()[layout["id"]]
            edit=state["edited"].get(layout["id"]) or {"name":"","cards":_copy(known["cards"]),"base_version":known["version"]}
            edit["name"]="" if name==known["name"] else name
            if not edit["name"] and edit["cards"]==known["cards"]:state["edited"].pop(layout["id"],None)
            else:state["edited"][layout["id"]]=edit
            _save_state(d,state)
            return ""
        layouts=dict(_user(d))
        if name!=layout["id"] and name.lower() in {str(other).lower() for other in layouts if other!=layout["id"]}:raise ValueError("A layout with that name already exists.")
        layouts={(name if other==layout["id"] else other):cards for other,cards in layouts.items()}
        d["dashboard_layouts"]=layouts
        _save_state(d,state)
        if active==layout["key"]:_set_working(d,working(d),"user:"+name)
        return ""
    return _mutate(change)
def delete(key):
    def change(d):
        state=_state(d)
        layout=_find(d,str(key or ""),state)
        if layout is None:raise ValueError("Layout not found.")
        active=active_key(d)
        current=working(d)
        if layout["source"]=="default":
            state["deleted"].append(layout["id"])
            state["edited"].pop(layout["id"],None)
        else:
            layouts=dict(_user(d))
            layouts.pop(layout["id"],None)
            d["dashboard_layouts"]=layouts
        _save_state(d,state)
        if active==layout["key"]:_set_working(d,current,"",True)
        return ""
    return _mutate(change)
def reset(key):
    def change(d):
        state=_state(d)
        source,_,ref=str(key or "").partition(":")
        known=_shipped_by_id()
        if source!="default" or ref not in known:raise ValueError("Only a layout that ships with LOYA NG can be reset.")
        active=active_key(d)
        state["edited"].pop(ref,None)
        state["deleted"]=[layout_id for layout_id in state["deleted"] if layout_id!=ref]
        _save_state(d,state)
        if active=="default:"+ref:_set_working(d,known[ref]["cards"],active)
        return ""
    return _mutate(change)
def reset_all():
    def change(d):
        state=_state(d)
        active=active_key(d)
        state["edited"]={};state["deleted"]=[]
        _save_state(d,state)
        source,_,ref=active.partition(":")
        known=_shipped_by_id()
        if source=="default" and ref in known:_set_working(d,known[ref]["cards"],active)
        return ""
    return _mutate(change)
def restore(layout_id):
    def change(d):
        state=_state(d)
        if str(layout_id or "") not in _shipped_by_id():raise ValueError("Layout not found.")
        state["deleted"]=[other for other in state["deleted"] if other!=str(layout_id)]
        _save_state(d,state)
        return ""
    return _mutate(change)
def dismiss_new():
    def change(d):
        state=_state(d)
        state["seen"]=sorted(set(state["seen"])|set(_shipped_by_id()))
        _save_state(d,state)
        return ""
    return _mutate(change)["listing"]
