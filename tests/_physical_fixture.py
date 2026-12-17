import base64,io,os
from unittest import mock
from _osint_fixture import OsintCase
from Cores import common_db
from Cores.Bridge.osint_api import OsintAPI
from Cores.Bridge.physical_api import PhysicalAPI
from Cores.Services import security_service
from Cores.Services.physical import model
from PIL import Image
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GPS_TAG=0x8825
SVG_NAMESPACE="http://www.w3.org/2000/svg"
def picture(gps=False,size=(640,480)):
    image=Image.new("RGB",size,(30,90,200))
    exif=Image.Exif()
    exif[271]="Canon"
    if gps:exif[GPS_TAG]={1:"N",2:(25.0,12.0,30.0),3:"E",4:(55.0,16.0,0.0)}
    buffer=io.BytesIO()
    image.save(buffer,format="JPEG",exif=exif.tobytes())
    return buffer.getvalue()
def data_uri(raw,mime="image/jpeg"):return "data:"+mime+";base64,"+base64.b64encode(raw).decode("ascii")
class PhysicalCase(OsintCase):
    def setUp(self):
        super().setUp()
        model.forget()
        self.api=PhysicalAPI()
        self.osint=OsintAPI()
        self.events=[]
        real=security_service.log_audit_event
        def record(event,detail="",success=True):
            self.events.append((event,str(detail)))
            return real(event,detail,success)
        self.audit=mock.patch.object(security_service,"log_audit_event",record)
        self.audit.start()
    def tearDown(self):
        self.audit.stop()
        common_db.set_locked(False)
        model.forget()
        super().tearDown()
    def make(self,name="HQ",target=True,**extra):
        request=dict({"name":name,"floor":{"name":"Ground","width_m":20,"depth_m":12,"height_m":3}},**extra)
        if target:request["target_id"]=self.target_id
        made=self.api.map_save(request)
        return made["map"],made["floors"][0]
    def add(self,floor,kind,**item):return self.api.item_save({"floor_uid":floor["uid"],"item":dict({"kind":kind,"x":2,"y":2},**item)})["item"]
    def person(self,name="Jane Example"):return self.osint.node_create({"target_id":self.target_id,"type":"person","value":name})["entity"]["ref"]
    def host(self,value="10.0.0.5"):return self.osint.node_create({"target_id":self.target_id,"type":"host","value":value})["entity"]["ref"]
    def event_names(self):return [name for name,_detail in self.events]
    def path(self,name):return os.path.join(self.dir,name)
    def build(self):
        from Cores.Services.physical import photos
        found,floor=self.make(notes="Ask Jane Example at the desk")
        pin=self.add(floor,"pin",data={"type":"person","name":"Jane Example","notes":"Jane Example sits here","fields":{"email":"jane.example@example.com","phone":"+1 555 0100","role":"Receptionist"}})
        photos.attach(pin["uid"],picture())
        device=self.add(floor,"device",x=5,y=5,w=0.6,h=0.5,data={"type":"router","name":"Edge","fields":{"ip":"10.0.0.1","owner":"Jane Example"},"host_ref":{"target_id":self.target_id,"ref":self.host()},"finding_refs":[7]})
        photos.attach(device["uid"],picture())
        self.add(floor,"wall",x=0,y=0,u=10,v=0,w=0.2)
        self.add(floor,"camera",x=8,y=8,rotation=45)
        return found,floor
