import io
from Cores.Services.physical import model as _model
from Cores.Services.physical import store as _store
MAP_NAME="Demo: Northwind HQ"
MAP_NOTES="Fictional demo building made by LOYA NG so you can see how a physical map looks. Every name, address and device here is invented. Remove it with Remove demo map."
SOURCE="demo"
AVATAR_SIZE=192
AVATAR_TONES=((59,130,246),(168,85,247),(45,212,191),(251,191,36),(248,113,113),(74,222,128),(96,165,250),(192,132,252),(148,163,184))
PEOPLE=(
    ("Avery Stone","Front desk coordinator","avery.stone@northwind.example","+1 555 0100","Reception","Front office","NW-1001",0,5.5,9.2),
    ("Jordan Reyes","Security officer","jordan.reyes@northwind.example","+1 555 0101","Guard post","Facilities","NW-1002",0,2.4,11.5),
    ("Morgan Lee","Facilities manager","morgan.lee@northwind.example","","Desk G-04","Facilities","",0,19.0,10.6),
    ("Riley Chen","IT administrator","riley.chen@northwind.example","+1 555 0110","Desk 1-02","IT","NW-1010",1,4.0,3.2),
    ("Sam Okafor","Network engineer","sam.okafor@northwind.example","+1 555 0111","Desk 1-03","IT","",1,6.4,3.2),
    ("Taylor Brooks","Finance lead","taylor.brooks@northwind.example","","Desk 1-11","Finance","NW-1020",1,15.0,3.2),
    ("Casey Novak","HR partner","","+1 555 0121","Desk 1-12","People","",1,17.4,3.2),
    ("Quinn Harper","Chief executive","quinn.harper@northwind.example","+1 555 0130","Corner office","Leadership","NW-1001A",1,20.5,11.4),
    ("Devon Marsh","Contractor","","","","","",1,10.5,8.0),
)
def avatar(name,index):
    from PIL import Image,ImageDraw
    tone=AVATAR_TONES[index%len(AVATAR_TONES)]
    size=AVATAR_SIZE
    image=Image.new("RGB",(size,size),tuple(int(part*0.28) for part in tone))
    draw=ImageDraw.Draw(image)
    for ring in range(6):
        inset=ring*7
        draw.ellipse((inset,inset,size-inset,size-inset),outline=tuple(int(part*(0.34+ring*0.03)) for part in tone))
    draw.ellipse((size*0.08,size*0.66,size*0.92,size*1.5),fill=tone)
    draw.ellipse((size*0.31,size*0.2,size*0.69,size*0.58),fill=tuple(min(255,int(part*1.15)+20) for part in tone))
    seed=sum(ord(char) for char in name)
    draw.arc((size*0.31,size*0.2,size*0.69,size*0.58),200+seed%40,340-seed%30,fill=tuple(int(part*0.5) for part in tone),width=6)
    buffer=io.BytesIO()
    image.save(buffer,format="PNG",optimize=True)
    return buffer.getvalue()
def _box(kind,x,y,w,h,name="",type_name="",fields=None,rotation=0,color="",notes=""):
    data={}
    if type_name:data["type"]=type_name
    if name:data["name"]=name
    if fields:data["fields"]=fields
    if color:data["color"]=color
    if notes:data["notes"]=notes
    return {"kind":kind,"x":x,"y":y,"w":w,"h":h,"rotation":rotation,"data":data}
def _line(kind,x,y,u,v,w=0.0,name=""):return {"kind":kind,"x":x,"y":y,"u":u,"v":v,"w":w,"data":{"name":name} if name else {}}
def _point(kind,x,y,name="",data=None,rotation=0,z=0.0):
    found=dict(data or {})
    if name:found["name"]=name
    return {"kind":kind,"x":x,"y":y,"rotation":rotation,"z":z,"data":found}
def _shell(width,depth):return [_line("wall",0.1,0.1,width-0.1,0.1,0.25),_line("wall",width-0.1,0.1,width-0.1,depth-0.1,0.25),_line("wall",width-0.1,depth-0.1,0.1,depth-0.1,0.25),_line("wall",0.1,depth-0.1,0.1,0.1,0.25)]
def _door(x,y,u,v,name="",swing=""):
    found=_line("door",x,y,u,v,name=name)
    if swing:found["data"]["swing"]=swing
    return found
def _camera(x,y,rotation,name,type_name="dome",fov=90,reach=9,fields=None):return _point("camera",x,y,name,{"type":type_name,"fov":fov,"range":reach,"fields":fields or {}},rotation,2.6)
def _ground():
    items=_shell(24,14)
    items+=[_box("zone",0.3,7.3,10.2,6.4,"Public lobby","public"),_box("zone",10.8,0.3,12.9,6.6,"Staff area","staff"),_box("zone",0.3,0.3,10.2,6.6,"Loading and stores","restricted")]
    items+=[_box("room",0.5,7.5,9.8,6.0,"Lobby",fields={"purpose":"Reception and waiting","access":"Public"}),_box("room",11.0,0.5,6.0,6.2,"Meeting room Aurora",fields={"purpose":"Client meetings","access":"Staff with visitors"}),_box("room",17.4,0.5,6.1,6.2,"Break room",fields={"purpose":"Rest area"}),_box("room",0.5,0.5,9.8,6.2,"Stores",fields={"purpose":"Deliveries","access":"Badge"}),_box("room",11.0,7.5,12.5,6.0,"Facilities office",fields={"access":"Staff"})]
    items+=[_line("wall",10.5,0.1,10.5,13.9,0.15),_line("wall",0.1,7.0,23.9,7.0,0.15),_line("wall",17.2,0.1,17.2,7.0,0.15),_line("door",10.5,9.6,10.5,10.6,name="Lobby to offices"),_line("door",4.5,7.0,5.5,7.0,name="Stores"),_line("door",13.5,7.0,14.5,7.0),_line("door",19.5,7.0,20.5,7.0),_line("window",12.0,0.1,15.5,0.1),_line("window",18.5,0.1,22.0,0.1),_line("measure",0.5,13.4,10.3,13.4)]
    items+=[_box("entry",4.2,13.6,1.8,0.3,"Main entrance","double_door",{"access_control":"Open in office hours","hours":"08:00 to 18:00","guarded":"Yes"}),_box("entry",0.2,2.6,0.3,1.0,"Loading door","secure_door",{"lock_type":"Electric strike"}),_box("entry",23.5,9.8,0.3,1.0,"Fire exit east","emergency_exit",{"access_control":"Push bar, alarmed"}),_box("entry",8.2,7.6,1.0,0.6,"Lobby turnstile","turnstile",{"access_control":"Badge"}),_box("entry",21.6,7.4,1.2,3.0,"Stairs to floor 1","stairs",{"leads_to":"First floor"}),_box("entry",19.6,7.4,1.6,1.6,"Elevator","elevator")]
    items+=[_box("furniture",4.2,8.6,2.6,0.9,"Reception desk","desk"),_box("furniture",1.0,11.8,2.0,0.9,"Lobby sofa","sofa"),_box("furniture",8.6,12.6,0.5,0.5,"","plant"),_box("furniture",12.6,2.6,2.8,1.4,"Aurora table","meeting_table"),_box("furniture",18.0,1.0,2.0,0.9,"Rest area","sofa"),_box("furniture",20.8,1.0,2.4,0.7,"Kitchen","kitchen"),_box("furniture",18.2,10.2,1.4,0.7,"Desk G-04","desk"),_box("furniture",1.0,1.0,1.0,0.5,"Key cabinet","cabinet")]
    items+=[_box("device",6.9,8.7,0.6,0.5,"FRONTDESK-01","computer",{"hostname":"frontdesk-01.northwind.example","ip":"10.0.10.21","os":"Windows 11","owner":"Avery Stone"}),_box("device",7.8,7.4,0.2,0.2,"Lobby badge reader","badge_reader",{"model":"Example Reader R2"}),_box("device",9.6,9.2,0.3,0.3,"AP lobby","access_point",{"hostname":"ap-lobby","ip":"10.0.20.11","mac":"02:00:5e:10:00:11","model":"Example AP 6"}),_box("device",14.0,0.6,0.7,0.6,"Printer Aurora","printer",{"hostname":"prn-aurora","ip":"10.0.30.15","open_ports":"80/tcp http, 631/tcp ipp, 9100/tcp jetdirect"}),_box("device",2.2,0.8,0.3,0.2,"Loading door controller","door_controller"),_box("device",13.0,3.0,0.3,0.3,"Aurora room phone","phone",{"ip":"10.0.40.31"}),_box("device",22.6,12.6,0.3,0.3,"Smart thermostat","iot",{"ip":"10.0.50.7","model":"Example Thermo"})]
    items+=[_camera(0.6,13.4,315,"CAM lobby door","dome",100,9,{"model":"Example Dome 4K","recording":"Yes, 30 days","network":"10.0.60.11"}),_camera(9.9,7.4,135,"CAM lobby desk","fixed",70,8,{"recording":"Yes"}),_camera(0.6,0.6,45,"CAM loading","ptz",60,12),_camera(23.4,13.4,225,"CAM east exit","fixed",80,7,{"model":"Example Bullet"})]
    items+=[_point("label",5.2,13.0,"Visitors sign in here"),_point("note",12.0,12.8,"Tailgating seen",{"notes":"Staff hold the lobby door for visitors at lunch time.","color":"amber"})]
    return {"name":"Ground floor","width_m":24.0,"depth_m":14.0,"height_m":3.2},items
def _first():
    items=_shell(24,14)
    items+=[_box("zone",0.3,0.3,23.4,6.4,"Open office","staff"),_box("zone",0.3,7.2,8.4,6.5,"Server room zone","secure"),_box("zone",17.8,7.2,5.9,6.5,"Executive","restricted")]
    items+=[_box("room",0.5,0.5,23.0,6.0,"Open office",fields={"purpose":"IT, finance and people teams","occupants":"18"}),_box("room",0.5,7.4,8.0,6.1,"Server room",fields={"purpose":"Core network and servers","access":"IT only"}),_box("room",9.0,7.4,8.4,6.1,"Meeting room Borealis"),_box("room",18.0,7.4,5.5,6.1,"Corner office",fields={"access":"Leadership"})]
    items+=[_line("wall",0.1,7.0,23.9,7.0,0.15),_line("wall",8.8,7.0,8.8,13.9,0.15),_line("wall",17.7,7.0,17.7,13.9,0.15),_line("door",4.0,7.0,5.0,7.0,name="Server room"),_line("door",12.5,7.0,13.5,7.0),_line("door",20.0,7.0,21.0,7.0),_line("window",2.0,0.1,10.0,0.1),_line("window",13.0,0.1,22.0,0.1),_line("window",23.9,8.5,23.9,12.5),_line("measure",0.5,6.7,8.5,6.7)]
    items+=[_box("entry",4.0,6.6,1.0,0.3,"Server room door","secure_door",{"access_control":"Badge and PIN","lock_type":"Mag lock"}),_box("entry",21.6,0.6,1.2,3.0,"Stairs to ground","stairs",{"leads_to":"Ground floor"}),_box("entry",19.6,0.6,1.6,1.6,"Elevator","elevator"),_box("entry",0.2,3.0,0.3,1.0,"Fire exit west","emergency_exit")]
    for position,(x,label) in enumerate(((3.3,"Desk 1-02"),(5.7,"Desk 1-03"),(8.1,"Desk 1-04"),(14.3,"Desk 1-11"),(16.7,"Desk 1-12"))):items.append(_box("furniture",x,2.0,1.4,0.7,label,"desk"))
    items+=[_box("furniture",11.2,9.2,3.6,1.6,"Borealis table","meeting_table"),_box("furniture",19.6,11.0,1.8,0.9,"Executive desk","desk"),_box("furniture",18.4,8.0,2.0,0.9,"","sofa"),_box("furniture",10.6,4.6,0.5,0.5,"","plant"),_box("furniture",12.0,0.6,1.0,0.5,"Stationery","cabinet")]
    items+=[_box("device",1.0,8.2,0.8,1.2,"Rack A","rack",{"model":"42U rack"}),_box("device",2.2,8.2,0.6,1.0,"SRV-FILES-01","server",{"hostname":"srv-files-01.northwind.example","ip":"10.0.5.10","mac":"02:00:5e:05:00:10","os":"Windows Server 2022","owner":"Riley Chen","model":"Example R650","last_seen":"2026-12-10","open_ports":"445/tcp smb, 3389/tcp rdp, 5985/tcp winrm"}),_box("device",3.2,8.2,0.6,1.0,"SRV-DC-01","server",{"hostname":"srv-dc-01.northwind.example","ip":"10.0.5.5","os":"Windows Server 2019","open_ports":"53/tcp dns, 88/tcp kerberos, 389/tcp ldap, 445/tcp smb"}),_box("device",4.4,8.3,0.4,0.3,"Core router","router",{"hostname":"rtr-core","ip":"10.0.0.1","model":"Example Edge 4000"}),_box("device",5.2,8.3,0.5,0.3,"Core switch","switch",{"hostname":"sw-core-01","ip":"10.0.0.2","mac":"02:00:5e:00:00:02"}),_box("device",6.1,8.3,0.5,0.3,"Access switch floor 1","switch",{"ip":"10.0.0.12"}),_box("device",7.0,8.3,0.5,0.3,"Edge firewall","firewall",{"hostname":"fw-edge","ip":"10.0.0.254","model":"Example Guard 200","os":"GuardOS 7.2"}),_box("device",7.4,12.4,0.5,0.4,"Video recorder","nvr",{"ip":"10.0.60.2"}),_box("device",3.9,6.3,0.2,0.2,"Server room reader","badge_reader",{"model":"Example Reader R2 PIN"}),_box("device",11.8,3.4,0.3,0.3,"AP open office","access_point",{"hostname":"ap-floor1","ip":"10.0.20.12"}),_box("device",12.2,5.6,0.7,0.6,"Printer floor 1","printer",{"hostname":"prn-floor1","ip":"10.0.30.16","model":"Example Laser 500"}),_box("device",3.6,2.1,0.4,0.3,"NB-RCHEN","laptop",{"hostname":"nb-rchen","ip":"10.0.10.52","os":"Windows 11","owner":"Riley Chen"}),_box("device",20.2,11.2,0.4,0.3,"NB-QHARPER","laptop",{"hostname":"nb-qharper","owner":"Quinn Harper"})]
    items+=[_camera(0.6,7.5,45,"CAM server room","dome",110,8,{"model":"Example Dome 4K","recording":"Yes, 90 days","network":"10.0.60.21"}),_camera(23.4,0.6,135,"CAM open office","fixed",85,14,{"recording":"Unknown"}),_camera(9.2,13.4,315,"CAM Borealis","doorbell",120,5)]
    items+=[_point("label",11.5,1.2,"Clean desk policy not followed"),_point("note",4.5,7.6,"Door propped open",{"notes":"Seen wedged open during the afternoon walk through.","color":"red"})]
    return {"name":"First floor","width_m":24.0,"depth_m":14.0,"height_m":3.0},items
def _roof():
    items=[_line("wall",0.1,0.1,15.9,0.1,0.25),_line("wall",15.9,0.1,15.9,5.9,0.25),_line("wall",15.9,5.9,7.9,5.9,0.25),_line("wall",7.9,5.9,7.9,11.9,0.25),_line("wall",7.9,11.9,0.1,11.9,0.25),_line("wall",0.1,11.9,0.1,0.1,0.25)]
    items+=[_box("zone",0.3,0.3,7.4,5.4,"Plant room zone","restricted"),_box("zone",8.2,0.3,7.5,5.4,"Comms zone","secure"),_box("zone",0.3,6.2,7.4,5.5,"Roof terrace","staff")]
    items+=[_box("room",0.5,0.5,7.0,5.0,"Plant room",fields={"purpose":"Air handling and lift motor","access":"Facilities"}),_box("room",8.4,0.5,7.2,5.0,"Comms room",fields={"purpose":"Antennas and uplink","access":"IT only"})]
    items+=[_line("wall",7.9,0.1,7.9,5.9,0.15),_line("wall",0.1,5.9,7.9,5.9,0.15),_door(7.9,2.5,7.9,3.5,"Comms room","end_left"),_door(3.5,5.9,4.5,5.9,"Plant room","start_left"),_door(1.2,5.9,2.4,5.9,"Service hatch","sliding"),_line("window",10.0,0.1,14.0,0.1)]
    items+=[_box("entry",5.8,8.6,1.2,3.0,"Stairs to floor 1","stairs",{"leads_to":"First floor"}),_box("device",9.0,1.0,0.8,1.2,"Rack R","rack",{"model":"24U rack"}),_box("device",10.2,1.0,0.4,0.3,"Uplink router","router",{"hostname":"rtr-roof","ip":"10.0.0.2"}),_box("device",14.6,4.8,0.3,0.3,"AP roof","access_point",{"hostname":"ap-roof","ip":"10.0.20.31"}),_box("furniture",1.0,8.5,2.0,0.9,"Bench","sofa"),_box("furniture",0.6,6.4,0.5,0.5,"","plant")]
    items+=[_camera(0.6,11.4,315,"CAM terrace","fixed",90,8),_camera(15.4,0.6,135,"CAM comms","dome",100,6)]
    items+=[_point("label",3.4,10.4,"Smoking area"),_point("note",8.8,5.0,"Comms room left unlocked",{"notes":"Found unlocked on two visits.","color":"red"})]
    return {"name":"Roof level","width_m":16.0,"depth_m":12.0,"height_m":2.8,"outline":[[0,0],[16,0],[16,6],[8,6],[8,12],[0,12]]},items
def _people(position):
    out=[]
    for index,(name,role,email,phone,desk,department,badge,floor,x,y) in enumerate(PEOPLE):
        if floor!=position:continue
        fields={key:value for key,value in (("role",role),("email",email),("phone",phone),("desk",desk),("department",department),("badge",badge)) if value}
        out.append((index,name,_point("pin",x,y,name,{"type":"person","fields":fields,"color":("blue","violet","teal","amber","green")[index%5]})))
    return out
def _findings(target_id):
    if not target_id:return []
    try:
        with _model.connection() as con:return [int(row[0]) for row in con.execute("SELECT DISTINCT f.id FROM ReportFindings f JOIN ReportTargets t ON t.report_id=f.report_id WHERE t.target_id=? ORDER BY f.id LIMIT 2",(target_id,)).fetchall()]
    except Exception:return []
def existing():
    _model.require_unlocked()
    with _model.connection() as con:return [row[0] for row in con.execute("SELECT DISTINCT m.uid FROM PhysicalMaps m JOIN PhysicalFloors f ON f.map_uid=m.uid JOIN PhysicalItems i ON i.floor_uid=f.uid WHERE m.workspace_id=? AND i.source=? AND m.name LIKE 'Demo:%'",(_model.workspace(),SOURCE)).fetchall()]
class _OpenGate:
    def check(self,clean,before=None):return None
def create(target_id="",with_photos=True):
    _model.require_unlocked()
    if existing():raise ValueError("The demo map is already here. Remove it first to make a new one.")
    target_id,_project=_store._clean_scope(target_id,"")
    findings=_findings(target_id)
    stamp=_model.now();count=0;photos=[]
    with _model.connection() as con:
        uid=_model.new_uid("pm")
        con.execute("INSERT INTO PhysicalMaps(uid,workspace_id,target_id,project_uid,name,notes,created_at,updated_at) VALUES(?,?,?,'',?,?,?,?)",(uid,_model.workspace(),target_id,MAP_NAME,MAP_NOTES,stamp,stamp))
        gate=_OpenGate()
        for position,(floor_spec,items) in enumerate((_ground(),_first(),_roof())):
            clean=_model.clean_floor(floor_spec)
            floor=dict(clean,uid=_store._insert_floor(con,uid,clean,position))
            for item in items:
                if findings and item["kind"]=="device" and item["data"].get("type") in ("server","firewall") and "finding_refs" not in item["data"]:
                    item["data"]["finding_refs"]=[findings.pop(0)]
                _store._add(con,floor,gate,item,stamp,SOURCE)
                count+=1
            for index,name,item in _people(position):
                photos.append((_store._add(con,floor,gate,item,stamp,SOURCE),name,index))
                count+=1
        if with_photos:
            from Cores import db_driver as _db_driver
            for item_uid,name,index in photos[:-2]:
                ref="phys:"+item_uid
                con.execute("INSERT INTO PhysicalThumbs(workspace_id,ref,map_uid,item_uid,mime,data,evidence_uid,created_at) VALUES(?,?,?,?,?,?,'',?)",(_model.workspace(),ref,uid,item_uid,"image/png",_db_driver.Binary(avatar(name,index)),stamp))
                row=con.execute("SELECT data_json FROM PhysicalItems WHERE uid=?",(item_uid,)).fetchone()
                data=_model.loads(row[0]);data["photo"]=ref
                con.execute("UPDATE PhysicalItems SET data_json=? WHERE uid=?",(_model.dumps(data),item_uid))
    _store.audit("physical_demo_create",map=uid,target=target_id,items=count)
    found=_store.get_map(uid)
    return {"ok":True,"map":found["map"],"floors":found["floors"],"items":count}
def remove():
    found=existing()
    removed=0
    for uid in found:
        _store.map_delete(uid)
        removed+=1
    if removed:_store.audit("physical_demo_remove",maps=removed)
    return {"ok":True,"removed":removed}
