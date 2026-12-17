CATEGORIES=(("structure","Structure"),("annotation","Annotations"),("people","People and points"),("devices","Devices"),("cameras","Cameras"),("furniture","Furniture"),("entries","Entries and exits"))
COLORS=("accent","blue","green","amber","red","violet","teal","grey")
SHAPES=("box","line","point")
def _field(key,label,value_kind="text",personal=False,expected=False):return {"key":key,"label":label,"value_kind":value_kind,"personal":bool(personal),"expected":bool(expected)}
def _type(name,label,width,depth,fields=None):return {"type":name,"label":label,"icon":"phys-"+name.replace("_","-"),"default":{"w":width,"h":depth},"fields":list(fields) if fields else None}
PERSON_FIELDS=("name","role","email","phone","desk","department","badge","schedule")
POINT_FIELDS=("description","access")
PHOTO_LABEL="Photo"
KINDS=(
    {"kind":"room","label":"Room","icon":"phys-room","category":"structure","shape":"box","default":{"w":5.0,"h":4.0},"fields":(_field("purpose","Purpose"),_field("access","Access level"),_field("occupants","Occupants")),"types":()},
    {"kind":"wall","label":"Wall","icon":"phys-wall","category":"structure","shape":"line","default":{"w":0.2,"h":0.0},"fields":(_field("material","Material"),),"types":()},
    {"kind":"door","label":"Door","icon":"phys-door","category":"structure","shape":"line","default":{"w":0.9,"h":0.0},"fields":(_field("lock_type","Lock type"),_field("access_control","Access control")),"types":()},
    {"kind":"window","label":"Window","icon":"phys-window","category":"structure","shape":"line","default":{"w":1.2,"h":0.0},"fields":(_field("opens","Can be opened"),_field("glass","Glass type")),"types":()},
    {"kind":"zone","label":"Zone","icon":"phys-zone","category":"structure","shape":"box","default":{"w":6.0,"h":5.0},"fields":(_field("level","Security level"),_field("rule","Rule")),"types":(_type("public","Public",6.0,5.0),_type("staff","Staff only",6.0,5.0),_type("restricted","Restricted",6.0,5.0),_type("secure","Secure",6.0,5.0))},
    {"kind":"label","label":"Label","icon":"phys-label","category":"annotation","shape":"point","default":{"w":0.0,"h":0.0},"fields":(),"types":()},
    {"kind":"measure","label":"Measure","icon":"phys-measure","category":"annotation","shape":"line","default":{"w":0.0,"h":0.0},"fields":(),"types":()},
    {"kind":"note","label":"Note","icon":"phys-note","category":"annotation","shape":"point","default":{"w":0.0,"h":0.0},"fields":(),"types":()},
    {"kind":"pin","label":"Pin","icon":"phys-pin","category":"people","shape":"point","default":{"w":0.0,"h":0.0},"fields":(_field("name","Name","name",True,True),_field("role","Role",expected=True),_field("email","Work email","email",True,True),_field("phone","Work phone","phone",True,True),_field("desk","Desk",expected=True),_field("department","Department"),_field("badge","Badge number","value",True),_field("schedule","Usual hours"),_field("description","Description",expected=True),_field("access","Access")),"types":(_type("person","Person",0.0,0.0,PERSON_FIELDS),_type("point","Point of interest",0.0,0.0,POINT_FIELDS))},
    {"kind":"device","label":"Device","icon":"phys-device","category":"devices","shape":"box","default":{"w":0.6,"h":0.5},"fields":(_field("hostname","Hostname",expected=True),_field("ip","IP address","ip",expected=True),_field("mac","MAC address","mac",expected=True),_field("os","Operating system",expected=True),_field("owner","Owner","name",True,True),_field("model","Model",expected=True),_field("last_seen","Last seen","date",expected=True),_field("open_ports","Open ports",expected=True),_field("serial","Serial number"),_field("vlan","Network segment")),"types":(_type("computer","Computer",0.6,0.5),_type("laptop","Laptop",0.4,0.3),_type("server","Server",0.6,1.0),_type("rack","Rack",0.8,1.2),_type("router","Router",0.4,0.3),_type("switch","Switch",0.5,0.3),_type("firewall","Firewall",0.5,0.3),_type("access_point","Access point",0.3,0.3),_type("printer","Printer",0.7,0.6),_type("phone","Phone",0.3,0.3),_type("iot","IoT device",0.3,0.3),_type("badge_reader","Badge reader",0.2,0.2),_type("door_controller","Door controller",0.3,0.2),_type("nvr","Video recorder",0.5,0.4))},
    {"kind":"camera","label":"Camera","icon":"phys-camera","category":"cameras","shape":"point","default":{"w":0.0,"h":0.0},"fields":(_field("model","Model",expected=True),_field("direction","Direction",expected=True),_field("coverage","Coverage",expected=True),_field("recording","Recording",expected=True),_field("network","Network",expected=True),_field("vendor","Vendor"),_field("mount_height","Mount height"),_field("blind_spots","Blind spots")),"types":(_type("fixed","Fixed camera",0.0,0.0),_type("dome","Dome camera",0.0,0.0),_type("ptz","PTZ camera",0.0,0.0),_type("doorbell","Door camera",0.0,0.0))},
    {"kind":"furniture","label":"Furniture","icon":"phys-furniture","category":"furniture","shape":"box","default":{"w":1.4,"h":0.7},"fields":(_field("owner","Used by","name",True),_field("label","Label")),"types":(_type("desk","Desk",1.4,0.7),_type("meeting_table","Meeting table",2.4,1.2),_type("sofa","Rest area",2.0,0.9),_type("chair","Chair",0.5,0.5),_type("cabinet","Cabinet",1.0,0.5),_type("plant","Plant",0.5,0.5),_type("kitchen","Kitchen",2.0,0.7))},
    {"kind":"entry","label":"Entry","icon":"phys-entry","category":"entries","shape":"box","default":{"w":1.0,"h":0.3},"fields":(_field("access_control","Access control",expected=True),_field("lock_type","Lock type"),_field("guarded","Guarded"),_field("hours","Open hours"),_field("leads_to","Leads to")),"types":(_type("door","Door",1.0,0.3),_type("double_door","Double door",1.8,0.3),_type("secure_door","Secure door",1.0,0.3),_type("emergency_exit","Emergency exit",1.0,0.3),_type("turnstile","Turnstile",1.0,0.6),_type("gate","Gate",3.0,0.3),_type("stairs","Stairs",1.2,3.0),_type("elevator","Elevator",1.6,1.6))},
)
BY_KIND={entry["kind"]:entry for entry in KINDS}
KIND_NAMES=tuple(BY_KIND)
PERSONAL_KINDS={"name":"name","email":"email","phone":"phone","value":"value"}
TABLE_KINDS=("pin","device","camera")
def kind(name):return BY_KIND.get(str(name or ""))
def shape(name):return (BY_KIND.get(name) or {}).get("shape","box")
def types(name):return tuple(entry["type"] for entry in (BY_KIND.get(name) or {}).get("types",()))
def type_of(name,type_name):
    for entry in (BY_KIND.get(name) or {}).get("types",()):
        if entry["type"]==type_name:return entry
    return None
def default_type(name):
    found=types(name)
    return found[0] if found else ""
def field_keys(name):return tuple(entry["key"] for entry in (BY_KIND.get(name) or {}).get("fields",()))
def fields_for(name,type_name=""):
    spec=BY_KIND.get(name)
    if not spec:return ()
    chosen=type_of(name,type_name or default_type(name))
    keys=chosen["fields"] if chosen and chosen["fields"] else None
    return tuple(entry for entry in spec["fields"] if keys is None or entry["key"] in keys)
def field(name,key):
    for entry in (BY_KIND.get(name) or {}).get("fields",()):
        if entry["key"]==key:return entry
    return None
def label(name,type_name=""):
    chosen=type_of(name,type_name)
    if chosen:return chosen["label"]
    return (BY_KIND.get(name) or {}).get("label",str(name or "").capitalize())
def icon(name,type_name=""):
    chosen=type_of(name,type_name)
    if chosen:return chosen["icon"]
    return (BY_KIND.get(name) or {}).get("icon","phys-item")
def is_person(name,type_name):return name=="pin" and (type_name or default_type("pin"))=="person"
def catalog():
    out=[]
    for spec in KINDS:
        entry={"kind":spec["kind"],"label":spec["label"],"icon":spec["icon"],"category":spec["category"],"shape":spec["shape"],"default":dict(spec["default"]),"fields":[dict(item) for item in spec["fields"]],"types":[]}
        for chosen in spec["types"]:entry["types"].append({"type":chosen["type"],"label":chosen["label"],"icon":chosen["icon"],"default":dict(chosen["default"]),"fields":list(chosen["fields"]) if chosen["fields"] else [item["key"] for item in spec["fields"]]})
        out.append(entry)
    return out
