import base64,json,os
from Cores.Services.physical import kinds as _kinds
from Cores.Services.physical import model as _model
from Cores.Services.physical import render as _render
from Cores.Services.physical import store as _store
from Cores.Services.physical import transfer as _transfer
THEMES=("dark","light","royal")
FONT_FILES=(("LoyaSans-Regular.ttf","400"),("LoyaSans-Bold.ttf","700"))
def _root():return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
def asset_dir():return os.path.join(_root(),"Assets","export","physical")
def read_asset(name):
    with open(os.path.join(asset_dir(),name),"r",encoding="utf-8") as handle:return handle.read()
def fonts_css():
    out=[]
    for name,weight in FONT_FILES:
        path=os.path.join(_root(),"Assets","fonts",name)
        try:
            with open(path,"rb") as handle:raw=handle.read()
        except OSError:continue
        out.append('@font-face{font-family:"Loya Sans";font-weight:'+weight+';font-style:normal;src:url(data:font/ttf;base64,'+base64.b64encode(raw).decode("ascii")+') format("truetype")}')
    return "\n".join(out)+("\n" if out else "")
def script_json(value):return json.dumps(value,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026").replace("\u2028","\\u2028").replace("\u2029","\\u2029")
def viewer_item(entry):
    item=entry["item"];data=item.get("data") or {}
    card=dict(entry["card"] or {})
    card["photo"]=entry["photo"] or ""
    out={"uid":item["uid"],"kind":item["kind"],"type":data.get("type",""),"shape":_kinds.shape(item["kind"]),"label":_kinds.label(item["kind"],data.get("type","")),"name":data.get("name",""),"color":data.get("color",""),"tone":_render.tone(item),"source":item.get("source","operator"),"card":card}
    for key in _model.NUMBER_KEYS:out[key]=item[key]
    if item["kind"]=="camera":
        out["fov"]=data.get("fov",_model.FOV_DEFAULT);out["range"]=data.get("range",_model.RANGE_DEFAULT)
    return out
def viewer_data(shot,theme):
    floors=[]
    for floor in shot["floors"]:floors.append({"name":floor["name"],"width_m":floor["width_m"],"depth_m":floor["depth_m"],"height_m":floor["height_m"],"outline":floor["outline"],"background":floor["background"],"items":[viewer_item(entry) for entry in floor["items"]]})
    return {"map":{"name":shot["map"]["name"],"notes":shot["map"]["notes"],"target":shot["map"]["target"],"project":shot["map"]["project"],"exported_at":shot["exported_at"],"masked":shot["masked"],"theme":theme},"floors":floors}
def build(shot,theme="dark",fonts=True):
    theme=theme if theme in THEMES else "dark"
    page=read_asset("viewer.html")
    parts={"{{theme}}":theme,"{{title}}":_render.escape(shot["map"]["name"]+" (physical map)"),"{{fonts}}":fonts_css() if fonts else "","{{css}}":read_asset("viewer.css").replace("</","<\\/"),"{{data}}":script_json(viewer_data(shot,theme)),"{{script}}":read_asset("viewer.js").replace("</","<\\/")}
    out=[];rest=page
    while rest:
        positions=[(rest.find(key),key) for key in parts if rest.find(key)>=0]
        if not positions:
            out.append(rest);break
        at,key=min(positions)
        out.append(rest[:at]);out.append(parts[key])
        rest=rest[at+len(key):]
    return "".join(out)
def export_html(uid,path,include_photos=False,unmask=False,theme="dark",fonts=True):
    _model.require_unlocked()
    shot=_transfer.snapshot(uid,bool(unmask),bool(include_photos),True)
    _transfer._write(path,build(shot,theme,fonts).encode("utf-8"))
    _store.audit("physical_export",map=shot["map"]["uid"],format="html",personal="full" if not shot["masked"] else "masked",photos=shot["photos"],items=shot["items"])
    return {"ok":True,"path":path,"masked":shot["masked"],"photos":shot["photos"]}
