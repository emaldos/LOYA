import json,math,re,threading,uuid
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores.Services.physical import kinds as _kinds
LOCKED_MESSAGE="LOYA NG is locked. Unlock it to continue."
TABLES=(
    "CREATE TABLE IF NOT EXISTS PhysicalMaps(uid TEXT PRIMARY KEY,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL DEFAULT '',project_uid TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,notes TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_physical_maps_scope ON PhysicalMaps(workspace_id,target_id)",
    "CREATE TABLE IF NOT EXISTS PhysicalFloors(uid TEXT PRIMARY KEY,map_uid TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,name TEXT NOT NULL,width_m REAL NOT NULL,depth_m REAL NOT NULL,height_m REAL NOT NULL DEFAULT 3,background_evidence TEXT NOT NULL DEFAULT '',outline_json TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS idx_physical_floors_map ON PhysicalFloors(map_uid,position)",
    "CREATE TABLE IF NOT EXISTS PhysicalItems(uid TEXT PRIMARY KEY,floor_uid TEXT NOT NULL,kind TEXT NOT NULL,x REAL NOT NULL DEFAULT 0,y REAL NOT NULL DEFAULT 0,w REAL NOT NULL DEFAULT 0,h REAL NOT NULL DEFAULT 0,u REAL NOT NULL DEFAULT 0,v REAL NOT NULL DEFAULT 0,rotation REAL NOT NULL DEFAULT 0,z REAL NOT NULL DEFAULT 0,data_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,source TEXT NOT NULL DEFAULT 'operator')",
    "CREATE INDEX IF NOT EXISTS idx_physical_items_floor ON PhysicalItems(floor_uid)",
    "CREATE TABLE IF NOT EXISTS PhysicalThumbs(workspace_id TEXT NOT NULL,ref TEXT NOT NULL,map_uid TEXT NOT NULL,item_uid TEXT NOT NULL,mime TEXT NOT NULL,data BLOB NOT NULL,evidence_uid TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,PRIMARY KEY(workspace_id,ref))",
)
TABLE_NAMES=("PhysicalMaps","PhysicalFloors","PhysicalItems","PhysicalThumbs")
MAP_COLUMNS=("uid","workspace_id","target_id","project_uid","name","notes","created_at","updated_at")
FLOOR_COLUMNS=("uid","map_uid","position","name","width_m","depth_m","height_m","background_evidence","outline_json")
ITEM_COLUMNS=("uid","floor_uid","kind","x","y","w","h","u","v","rotation","z","data_json","created_at","updated_at","source")
NUMBER_KEYS=("x","y","w","h","u","v","rotation","z")
SOURCES=("operator","ai","import","demo")
MAPS_MAX=500
FLOORS_MAX=100
ITEMS_MAX=2500
BATCH_MAX=500
SIZE_MIN=3.0
SIZE_MAX=200.0
HEIGHT_MIN=2.0
HEIGHT_MAX=20.0
HEIGHT_DEFAULT=3.0
NAME_MAX=120
FLOOR_NAME_MAX=60
NOTES_MAX=2000
MAP_NOTES_MAX=8000
FIELD_MAX=300
EVIDENCE_REFS_MAX=20
FINDING_REFS_MAX=50
PROPS_MAX=30
THICKNESS_MAX=5.0
LINE_MIN=0.01
BOX_MIN=0.05
FOV_MIN=10.0
FOV_MAX=360.0
FOV_DEFAULT=90.0
RANGE_MIN=0.5
RANGE_MAX=200.0
RANGE_DEFAULT=8.0
EDGE=0.0005
DATA_KEYS=("type","name","notes","color","fields","person_ref","host_ref","account_ref","evidence_refs","finding_refs","photo","fov","range","props","swing")
SWINGS=("start_right","start_left","end_right","end_left","sliding","none")
OUTLINE_MIN=3
OUTLINE_MAX=64
OUTLINE_AREA_MIN=1.0
REF_KEYS=("person_ref","host_ref","account_ref")
REF_TYPES={"person_ref":("person",),"host_ref":("host","target","organization"),"account_ref":("account","username","email")}
MAP_UID_RX=re.compile(r"^pm_[0-9a-f]{16}$")
FLOOR_UID_RX=re.compile(r"^pf_[0-9a-f]{16}$")
ITEM_UID_RX=re.compile(r"^pi_[0-9a-f]{16}$")
PHOTO_RX=re.compile(r"^phys:pi_[0-9a-f]{16}$")
COLOR_RX=re.compile(r"^#[0-9a-fA-F]{6}$")
PROP_KEY_RX=re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
EVIDENCE_UID_RX=re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
EMAIL_RX=re.compile(r"^[A-Za-z0-9._%+'-]{1,64}@((?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24})$")
GONE_MAP="That map is not in the active workspace."
GONE_FLOOR="That floor is not in the active workspace."
GONE_ITEM="That item is not in the active workspace."
_ready=set()
_schema_lock=threading.Lock()
def ensure(con):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _schema_lock:
        if key in _ready:return
        for statement in TABLES:con.execute(statement)
        if "outline_json" not in {row[1] for row in con.execute("PRAGMA table_info(PhysicalFloors)").fetchall()}:con.execute("ALTER TABLE PhysicalFloors ADD COLUMN outline_json TEXT NOT NULL DEFAULT ''")
        con.commit()
        _ready.add(key)
def forget():
    with _schema_lock:_ready.clear()
class _Connection:
    def __enter__(self):
        self.inner=_common_db.connection(_common_db.db_path(),timeout=5)
        con=self.inner.__enter__()
        try:
            _common_db.ensure_schema(con)
            ensure(con)
        except Exception:
            self.inner.__exit__(None,None,None)
            raise
        return con
    def __exit__(self,kind,value,trace):return self.inner.__exit__(kind,value,trace)
def connection():return _Connection()
def require_unlocked():
    try:locked=_common_db.is_locked() or _common_db.db_locked()
    except Exception:locked=True
    if locked:raise ValueError(LOCKED_MESSAGE)
def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def text(value,limit=FIELD_MAX):return " ".join(str(value if value is not None else "").replace("\x00","").split())[:limit]
def multiline(value,limit=NOTES_MAX):return str(value if value is not None else "").replace("\x00","").replace("\r\n","\n").replace("\r","\n").strip()[:limit]
def workspace():
    from Cores import target_profiles as _target_profiles
    return text(_target_profiles.active_profile_id(),120)
def new_uid(prefix):return prefix+"_"+uuid.uuid4().hex[:16]
def clean_uid(value,pattern,message):
    uid=str(value if value is not None else "").strip()
    if not pattern.match(uid):raise ValueError(message)
    return uid
def map_uid(value):return clean_uid(value,MAP_UID_RX,GONE_MAP)
def floor_uid(value):return clean_uid(value,FLOOR_UID_RX,GONE_FLOOR)
def item_uid(value):return clean_uid(value,ITEM_UID_RX,GONE_ITEM)
def number(value,label,low,high,default=None):
    if value is None or value=="":
        if default is None:raise ValueError(label+" needs a number.")
        return default
    if isinstance(value,bool) or not isinstance(value,(int,float,str)):raise ValueError(label+" needs a number.")
    try:found=float(value)
    except (TypeError,ValueError):raise ValueError(label+" needs a number.") from None
    if not math.isfinite(found):raise ValueError(label+" needs a number.")
    if found<low-EDGE or found>high+EDGE:raise ValueError(label+" must be between "+_plain(low)+" and "+_plain(high)+".")
    return round(min(high,max(low,found)),4)
def _plain(value):return str(int(value)) if float(value).is_integer() else str(value)
def clean_name(value,limit=NAME_MAX,message="Give it a name."):
    if value is not None and not isinstance(value,str):raise ValueError(message)
    name=text(value,limit+1)
    if not name:raise ValueError(message)
    if len(name)>limit:raise ValueError("Keep the name to "+str(limit)+" characters.")
    return name
def outline_of(floor):
    found=(floor or {}).get("outline")
    if isinstance(found,list):return found
    try:found=json.loads((floor or {}).get("outline_json") or "[]")
    except (TypeError,ValueError):found=[]
    return found if isinstance(found,list) else []
def _turn(first,second,third):
    value=(second[0]-first[0])*(third[1]-first[1])-(second[1]-first[1])*(third[0]-first[0])
    return 0 if abs(value)<1e-9 else (1 if value>0 else -1)
def _between(first,second,point):return min(first[0],second[0])-1e-9<=point[0]<=max(first[0],second[0])+1e-9 and min(first[1],second[1])-1e-9<=point[1]<=max(first[1],second[1])+1e-9
def _segments_touch(first,second,third,fourth):
    one=_turn(first,second,third);two=_turn(first,second,fourth);three=_turn(third,fourth,first);four=_turn(third,fourth,second)
    if one!=two and three!=four:return True
    return (one==0 and _between(first,second,third)) or (two==0 and _between(first,second,fourth)) or (three==0 and _between(third,fourth,first)) or (four==0 and _between(third,fourth,second))
def outline_crosses(points):
    count=len(points)
    for first in range(count):
        for second in range(first+1,count):
            if second==first+1 or (first==0 and second==count-1):continue
            if _segments_touch(points[first],points[(first+1)%count],points[second],points[(second+1)%count]):return True
    return False
def outline_area(points):return abs(sum(points[index][0]*points[(index+1)%len(points)][1]-points[(index+1)%len(points)][0]*points[index][1] for index in range(len(points))))/2
def clean_outline(value,width,depth):
    if value in (None,"",[]):return []
    if not isinstance(value,list):raise ValueError("The floor outline is a list of points.")
    if len(value)>OUTLINE_MAX+1:raise ValueError("Keep the floor outline to "+str(OUTLINE_MAX)+" points.")
    points=[]
    for entry in value:
        if isinstance(entry,dict) and set(entry)=={"x","y"}:pair=(entry["x"],entry["y"])
        elif isinstance(entry,(list,tuple)) and len(entry)==2:pair=tuple(entry)
        else:raise ValueError("Each point of the floor outline is an x and a y in meters.")
        if any(isinstance(part,bool) or not isinstance(part,(int,float)) or not math.isfinite(part) for part in pair):raise ValueError("Each point of the floor outline is an x and a y in meters.")
        if pair[0]<-EDGE or pair[0]>width+EDGE or pair[1]<-EDGE or pair[1]>depth+EDGE:raise ValueError("The floor outline must stay inside the width and depth of the floor.")
        point=[round(min(width,max(0.0,float(pair[0]))),2),round(min(depth,max(0.0,float(pair[1]))),2)]
        if points and points[-1]==point:continue
        points.append(point)
    if len(points)>1 and points[0]==points[-1]:points.pop()
    if len(points)<OUTLINE_MIN:raise ValueError("The floor outline needs at least "+str(OUTLINE_MIN)+" different points.")
    if len(points)>OUTLINE_MAX:raise ValueError("Keep the floor outline to "+str(OUTLINE_MAX)+" points.")
    if len(points)>3 and outline_crosses(points):raise ValueError("The floor outline must not cross itself.")
    if outline_area(points)<OUTLINE_AREA_MIN:raise ValueError("The floor outline is too small.")
    return points
def clean_floor(raw,existing=None):
    if not isinstance(raw,dict):raise ValueError("Send the floor as an object.")
    base=existing or {}
    name=clean_name(raw.get("name",base.get("name")),FLOOR_NAME_MAX,"Give the floor a name.")
    width=number(raw.get("width_m",base.get("width_m")),"The floor width",SIZE_MIN,SIZE_MAX)
    depth=number(raw.get("depth_m",base.get("depth_m")),"The floor depth",SIZE_MIN,SIZE_MAX)
    height=number(raw.get("height_m",base.get("height_m")),"The floor height",HEIGHT_MIN,HEIGHT_MAX,HEIGHT_DEFAULT)
    outline=clean_outline(raw["outline"] if "outline" in raw else outline_of(base),width,depth)
    return {"name":name,"width_m":width,"depth_m":depth,"height_m":height,"outline":outline}
def clean_ref(value,label):
    if value in (None,"",{}):return None
    if not isinstance(value,dict) or set(value)-{"target_id","ref"}:raise ValueError(label+" needs a target id and an entity reference.")
    from Cores.Services.osint import model as _osint_model
    return {"target_id":_osint_model.clean_target_id(value.get("target_id")),"ref":_osint_model.clean_ref(value.get("ref"))}
def clean_color(value):
    if value in (None,""):return ""
    if not isinstance(value,str):raise ValueError("That color is not valid.")
    color=value.strip()
    if color in _kinds.COLORS:return color
    if COLOR_RX.match(color):return color.lower()
    raise ValueError("That color is not valid.")
def clean_props(value):
    if value in (None,"",{}):return {}
    if not isinstance(value,dict):raise ValueError("props is an object.")
    if len(value)>PROPS_MAX:raise ValueError("Keep props to "+str(PROPS_MAX)+" keys.")
    out={}
    for key,item in value.items():
        if not isinstance(key,str) or not PROP_KEY_RX.match(key):raise ValueError("A props key is a short plain word.")
        if isinstance(item,bool):out[key]=item
        elif isinstance(item,(int,float)):
            if not math.isfinite(item):raise ValueError("A props number is not valid.")
            out[key]=item
        elif isinstance(item,str):out[key]=multiline(item,FIELD_MAX)
        else:raise ValueError("A props value is text, a number or true or false.")
    return out
def clean_fields(kind,type_name,value):
    if value in (None,"",{}):return {}
    if not isinstance(value,dict):raise ValueError("fields is an object.")
    allowed=_kinds.field_keys(kind)
    out={}
    for key,item in value.items():
        if key not in allowed:raise ValueError("A "+_kinds.label(kind).lower()+" has no field "+text(key,40)+".")
        if item is None:continue
        if isinstance(item,bool):item="Yes" if item else "No"
        if isinstance(item,(int,float)):item=_plain(item) if math.isfinite(item) else ""
        if not isinstance(item,str):raise ValueError("The field "+key+" needs text.")
        found=multiline(item,FIELD_MAX)
        if found:out[key]=found
    return out
def clean_data(kind,raw):
    if raw is None:raw={}
    if not isinstance(raw,dict):raise ValueError("data is an object.")
    unknown=[key for key in raw if key not in DATA_KEYS]
    if unknown:raise ValueError("Unknown data key "+text(unknown[0],40)+".")
    out={}
    type_name=text(raw.get("type"),40) if isinstance(raw.get("type"),(str,type(None))) else None
    if type_name is None:raise ValueError("That type is not valid.")
    choices=_kinds.types(kind)
    if choices:
        type_name=type_name or choices[0]
        if type_name not in choices:raise ValueError("Choose a "+_kinds.label(kind).lower()+" type from the list.")
        out["type"]=type_name
    elif type_name:raise ValueError("A "+_kinds.label(kind).lower()+" has no types.")
    for key,limit,clean in (("name",NAME_MAX,text),("notes",NOTES_MAX,multiline)):
        value=raw.get(key)
        if value is None:continue
        if not isinstance(value,str):raise ValueError("The "+key+" needs text.")
        if len(value)>limit:raise ValueError("Keep the "+key+" to "+str(limit)+" characters.")
        found=clean(value,limit)
        if found:out[key]=found
    color=clean_color(raw.get("color"))
    if color:out["color"]=color
    fields=clean_fields(kind,out.get("type",""),raw.get("fields"))
    if fields:out["fields"]=fields
    for key,label in (("person_ref","A person link"),("host_ref","A host link"),("account_ref","An account link")):
        found=clean_ref(raw.get(key),label)
        if found:out[key]=found
    evidence=raw.get("evidence_refs")
    if evidence not in (None,"",[]):
        if not isinstance(evidence,list) or len(evidence)>EVIDENCE_REFS_MAX or any(not isinstance(item,str) or not EVIDENCE_UID_RX.match(item) for item in evidence):raise ValueError("evidence_refs is a list of up to "+str(EVIDENCE_REFS_MAX)+" evidence ids.")
        out["evidence_refs"]=list(dict.fromkeys(evidence))
    findings=raw.get("finding_refs")
    if findings not in (None,"",[]):
        if not isinstance(findings,list) or len(findings)>FINDING_REFS_MAX or any(isinstance(item,bool) or not isinstance(item,int) or item<1 or item>10**12 for item in findings):raise ValueError("finding_refs is a list of up to "+str(FINDING_REFS_MAX)+" finding ids.")
        out["finding_refs"]=list(dict.fromkeys(findings))
    photo=raw.get("photo")
    if photo not in (None,""):
        if not isinstance(photo,str) or not PHOTO_RX.match(photo):raise ValueError("That photo reference is not valid.")
        out["photo"]=photo
    if kind=="camera":
        out["fov"]=number(raw.get("fov"),"The camera angle",FOV_MIN,FOV_MAX,FOV_DEFAULT)
        out["range"]=number(raw.get("range"),"The camera range",RANGE_MIN,RANGE_MAX,RANGE_DEFAULT)
    elif raw.get("fov") not in (None,"") or raw.get("range") not in (None,""):raise ValueError("Only a camera has a view angle and a range.")
    props=clean_props(raw.get("props"))
    if props:out["props"]=props
    swing=raw.get("swing")
    if swing not in (None,""):
        if kind!="door":raise ValueError("Only a door has an opening direction.")
        if not isinstance(swing,str) or swing not in SWINGS:raise ValueError("Choose the door opening direction from the list.")
        out["swing"]=swing
    return out
def clean_source(value,default="operator"):
    if value in (None,""):return default
    if value not in SOURCES:raise ValueError("The source is operator, ai, import or demo.")
    return value
def clean_item(raw,floor,existing=None):
    if not isinstance(raw,dict):raise ValueError("Send the item as an object.")
    base=existing or {}
    kind=raw.get("kind",base.get("kind"))
    if not isinstance(kind,str) or kind not in _kinds.KIND_NAMES:raise ValueError("Choose an item kind from the list.")
    if existing and kind!=existing["kind"]:raise ValueError("The kind of an item cannot change.")
    shape=_kinds.shape(kind)
    width=float(floor["width_m"]);depth=float(floor["depth_m"]);height=float(floor["height_m"])
    label=_kinds.label(kind)
    out={"kind":kind}
    out["x"]=number(raw.get("x",base.get("x")),"The x position",0.0,width)
    out["y"]=number(raw.get("y",base.get("y")),"The y position",0.0,depth)
    if shape=="box":
        default=_kinds.BY_KIND[kind]["default"]
        out["w"]=number(raw.get("w",base.get("w")),"The width",BOX_MIN,SIZE_MAX,default["w"])
        out["h"]=number(raw.get("h",base.get("h")),"The depth",BOX_MIN,SIZE_MAX,default["h"])
        if out["x"]+out["w"]>width+EDGE or out["y"]+out["h"]>depth+EDGE:raise ValueError("The "+label.lower()+" does not fit on this floor.")
        out["u"]=0.0;out["v"]=0.0
    elif shape=="line":
        out["u"]=number(raw.get("u",base.get("u")),"The end x position",0.0,width)
        out["v"]=number(raw.get("v",base.get("v")),"The end y position",0.0,depth)
        if math.hypot(out["u"]-out["x"],out["v"]-out["y"])<LINE_MIN:raise ValueError("The "+label.lower()+" needs two different ends.")
        out["w"]=number(raw.get("w",base.get("w")),"The thickness",0.0,THICKNESS_MAX,0.0)
        out["h"]=0.0
    else:
        out["w"]=number(raw.get("w",base.get("w")),"The width",0.0,SIZE_MAX,0.0)
        out["h"]=number(raw.get("h",base.get("h")),"The depth",0.0,SIZE_MAX,0.0)
        out["u"]=0.0;out["v"]=0.0
    out["rotation"]=round(number(raw.get("rotation",base.get("rotation")),"The rotation",-3600.0,3600.0,0.0)%360.0,4)
    out["z"]=number(raw.get("z",base.get("z")),"The height above the floor",0.0,height,0.0)
    out["data"]=clean_data(kind,raw["data"] if "data" in raw else base.get("data"))
    out["source"]=clean_source(raw.get("source"),base.get("source") or "operator")
    return out
def within(item,floor):
    width=float(floor["width_m"])+EDGE;depth=float(floor["depth_m"])+EDGE
    shape=_kinds.shape(item["kind"])
    if item["x"]>width or item["y"]>depth:return False
    if shape=="box":return item["x"]+item["w"]<=width and item["y"]+item["h"]<=depth
    if shape=="line":return item["u"]<=width and item["v"]<=depth
    return True
def personal_signature(item):
    data=item.get("data") or {}
    fields=data.get("fields") or {}
    parts=[]
    kind=item.get("kind");type_name=data.get("type","")
    for spec in _kinds.fields_for(kind,type_name):
        if spec["personal"] and fields.get(spec["key"]):parts.append(spec["key"]+"="+fields[spec["key"]])
    if _kinds.is_person(kind,type_name) and data.get("name"):parts.append("name="+data["name"])
    for key in ("person_ref","account_ref"):
        if data.get(key):parts.append(key+"="+data[key]["target_id"]+"/"+data[key]["ref"])
    return "|".join(sorted(parts))
def loads(raw):
    try:found=json.loads(raw or "{}")
    except (TypeError,ValueError):found={}
    return found if isinstance(found,dict) else {}
def dumps(value):return json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True)
def limits():return {"floors":FLOORS_MAX,"items_per_floor":ITEMS_MAX,"batch":BATCH_MAX,"size_min":SIZE_MIN,"size_max":SIZE_MAX,"height_min":HEIGHT_MIN,"height_max":HEIGHT_MAX,"height_default":HEIGHT_DEFAULT,"name":NAME_MAX,"floor_name":FLOOR_NAME_MAX,"notes":NOTES_MAX,"field":FIELD_MAX,"fov_default":FOV_DEFAULT,"range_default":RANGE_DEFAULT,"outline_points":OUTLINE_MAX,"swings":list(SWINGS)}
