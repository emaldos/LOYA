import base64,inspect,io,os,re,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _physical_fixture import GPS_TAG,ROOT,PhysicalCase,picture
from Cores import common_db
from Cores.Bridge import api as bridge
from Cores.Services import evidence_service
from Cores.Services.osint import policy
from Cores.Services.physical import cards,export_html,export_pdf,model,photos,store,transfer
from PIL import Image
class ModelTests(PhysicalCase):
    def test_tables_are_made_on_first_use_and_not_lazy_steps(self):
        with open(os.path.join(ROOT,"Cores","common_db.py"),encoding="utf-8") as handle:self.assertNotIn("Physical",handle.read())
        self.make()
        with common_db.connection() as con:names={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for name in model.TABLE_NAMES:self.assertIn(name,names)
    def test_contract_shapes(self):
        found,floor=self.make(notes="Main site")
        self.assertRegex(found["uid"],r"^pm_[0-9a-f]{16}$")
        listed=self.api.maps({"target_id":self.target_id})["maps"]
        self.assertEqual([found["uid"]],[entry["uid"] for entry in listed])
        for key in ("uid","name","target_id","project_uid","floors","items","updated_at"):self.assertIn(key,listed[0])
        self.assertEqual([],self.api.maps({"target_id":"other"})["maps"])
        opened=self.api.map({"uid":found["uid"]})
        for key in ("uid","name","position","width_m","depth_m","height_m"):self.assertIn(key,opened["floors"][0])
        item=self.add(floor,"device",w=0.6,h=0.5,data={"type":"router","name":"Edge"})
        self.assertRegex(item["uid"],r"^pi_[0-9a-f]{16}$")
        for key in ("uid","kind","x","y","w","h","u","v","rotation","z","data","source"):self.assertIn(key,item)
        self.assertEqual("operator",item["source"])
        self.assertEqual([item["uid"]],[entry["uid"] for entry in self.api.items({"floor_uid":floor["uid"]})["items"]])
        self.assertEqual(1,self.api.maps()["maps"][0]["items"])
    def test_kinds_catalog(self):
        found=self.api.kinds()
        names=[entry["kind"] for entry in found["kinds"]]
        self.assertEqual(sorted(("room","wall","door","window","label","measure","zone","pin","device","camera","furniture","entry","note")),sorted(names))
        device=next(entry for entry in found["kinds"] if entry["kind"]=="device")
        self.assertEqual(14,len(device["types"]))
        for entry in found["kinds"]:
            for key in ("label","icon","category","shape","default","fields","types"):self.assertIn(key,entry)
            self.assertTrue(entry["icon"].startswith("phys-"))
        self.assertEqual(100,found["limits"]["floors"]);self.assertEqual(2500,found["limits"]["items_per_floor"])
    def test_update_delete_and_floor_order(self):
        found,floor=self.make()
        second=self.api.floor_save({"map_uid":found["uid"],"name":"First","width_m":10,"depth_m":10,"height_m":3})["floor"]
        self.assertEqual(1,second["position"])
        order=self.api.floors_reorder({"map_uid":found["uid"],"order":[second["uid"],floor["uid"]]})["floors"]
        self.assertEqual(["First","Ground"],[entry["name"] for entry in order])
        item=self.add(floor,"pin",data={"type":"point","name":"Server door"})
        moved=self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":item["uid"],"x":5.5}})["item"]
        self.assertEqual((5.5,2.0,"Server door"),(moved["x"],moved["y"],moved["data"]["name"]))
        flat=self.api.item_save({"floor_uid":floor["uid"],"kind":"label","x":1,"y":1,"data":{"name":"Hello"}})["item"]
        self.assertEqual("label",flat["kind"])
        self.assertTrue(self.api.item_delete({"uid":item["uid"]})["ok"])
        self.assertEqual({"ok":True,"items":1},self.api.floor_delete({"uid":floor["uid"]}))
        gone=self.api.map_delete({"uid":found["uid"]})
        self.assertEqual((True,1,0),(gone["ok"],gone["floors"],gone["items"]))
        self.assertEqual([],self.api.maps()["maps"])
    def test_other_workspace_maps_are_hidden(self):
        found,_floor=self.make()
        with mock.patch.object(model,"workspace",lambda:"another"):
            self.assertEqual([],store.maps()["maps"])
            with self.assertRaises(ValueError):store.get_map(found["uid"])
class ValidationTests(PhysicalCase):
    def refused(self,floor,kind,text="",**item):
        with self.assertRaises(ValueError) as caught:self.add(floor,kind,**item)
        if text:self.assertIn(text,str(caught.exception))
    def test_floor_sizes(self):
        found,floor=self.make()
        for width,depth,height in ((2.9,10,3),(201,10,3),(10,2,3),(10,10,1),(10,10,21),("wide",10,3),(float("nan"),10,3),(True,10,3)):
            with self.assertRaises(ValueError):self.api.floor_save({"map_uid":found["uid"],"name":"F","width_m":width,"depth_m":depth,"height_m":height})
        with self.assertRaises(ValueError):self.api.floor_save({"map_uid":found["uid"],"name":"","width_m":10,"depth_m":10})
        self.add(floor,"room",x=10,y=5,w=8,h=6)
        with self.assertRaises(ValueError) as caught:self.api.floor_save({"uid":floor["uid"],"width_m":12})
        self.assertIn("outside",str(caught.exception))
        self.assertEqual(25.0,self.api.floor_save({"uid":floor["uid"],"width_m":25})["floor"]["width_m"])
    def test_items_are_checked(self):
        _found,floor=self.make()
        self.refused(floor,"spaceship","kind")
        self.refused(floor,"room","fit",x=18,y=2,w=5,h=2)
        self.refused(floor,"room","",x=-1,y=2,w=2,h=2)
        self.refused(floor,"wall","two different ends",x=1,y=1,u=1,v=1)
        self.refused(floor,"wall","",x=1,y=1,u=30,v=1)
        self.refused(floor,"pin","",x="left",y=1)
        self.refused(floor,"pin","",x=1,y=1,z=9)
        self.refused(floor,"camera","angle",data={"fov":5})
        self.refused(floor,"device","type",data={"type":"toaster"})
        self.refused(floor,"device","Unknown data key",data={"script":"x"})
        self.refused(floor,"device","no field",data={"fields":{"salary":"1"}})
        self.refused(floor,"device","color",data={"color":"javascript:1"})
        self.refused(floor,"device","",data={"name":"n"*121})
        self.refused(floor,"device","props",data={"props":{"a b":"x"}})
        self.refused(floor,"device","",data={"evidence_refs":["../x"]})
        self.refused(floor,"device","",data={"finding_refs":["1"]})
        self.refused(floor,"room","view angle",w=2,h=2,data={"fov":90})
        self.refused(floor,"pin","source",source="root")
        camera=self.add(floor,"camera",rotation=450,data={"type":"ptz"})
        self.assertEqual((90.0,90.0,8.0),(camera["rotation"],camera["data"]["fov"],camera["data"]["range"]))
        self.assertEqual({"open":True,"style":"glass"},self.add(floor,"device",w=1,h=1,data={"props":{"open":True,"style":"glass"}})["data"]["props"])
        self.assertEqual("operator",self.add(floor,"label",source="demo")["source"])
    def test_kind_cannot_change_and_photo_cannot_be_forged(self):
        _found,floor=self.make()
        item=self.add(floor,"device",w=1,h=1)
        with self.assertRaises(ValueError):self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":item["uid"],"kind":"camera"}})
        saved=self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":item["uid"],"data":{"photo":"phys:"+item["uid"]}}})["item"]
        self.assertNotIn("photo",saved["data"])
    def test_batch_is_all_or_nothing_and_limits_hold(self):
        _found,floor=self.make()
        first=self.add(floor,"label",data={"name":"keep"})
        with self.assertRaises(ValueError):self.api.items_batch({"floor_uid":floor["uid"],"ops":[{"op":"add","item":{"kind":"label","x":1,"y":1}},{"op":"delete","item":{"uid":first["uid"]}},{"op":"add","item":{"kind":"room","x":19,"y":1,"w":5,"h":5}}]})
        self.assertEqual([first["uid"]],[item["uid"] for item in self.api.items({"floor_uid":floor["uid"]})["items"]])
        done=self.api.items_batch({"floor_uid":floor["uid"],"ops":[{"op":"add","item":{"kind":"label","x":1,"y":1}},{"op":"update","item":{"uid":first["uid"],"x":3}},{"op":"delete","item":{"uid":first["uid"]}}]})
        self.assertEqual((True,1,[first["uid"]],1),(done["ok"],len(done["items"]),done["deleted"],done["count"]))
        back=self.api.items_batch({"floor_uid":floor["uid"],"ops":[{"op":"add","item":dict(first)}]})
        self.assertEqual(first["uid"],back["items"][0]["uid"])
        with self.assertRaises(ValueError):self.api.items_batch({"floor_uid":floor["uid"],"ops":[{"op":"add","item":dict(first)}]})
        with self.assertRaises(ValueError):self.api.items_batch({"floor_uid":floor["uid"],"ops":[{"op":"explode"}]})
        with self.assertRaises(ValueError):self.api.items_batch({"floor_uid":floor["uid"],"ops":[{"op":"delete","item":{"uid":"pi_0000000000000000"}}]*(model.BATCH_MAX+1)})
        with mock.patch.object(model,"ITEMS_MAX",3):
            with self.assertRaises(ValueError) as caught:self.api.items_batch({"floor_uid":floor["uid"],"ops":[{"op":"add","item":{"kind":"label","x":1,"y":1}}]*2})
            self.assertIn("at most 3",str(caught.exception))
        self.assertEqual(2,len(self.api.items({"floor_uid":floor["uid"]})["items"]))
    def test_floor_count_limit(self):
        found,_floor=self.make()
        with mock.patch.object(model,"FLOORS_MAX",2):
            self.api.floor_save({"map_uid":found["uid"],"name":"Two","width_m":10,"depth_m":10})
            with self.assertRaises(ValueError):self.api.floor_save({"map_uid":found["uid"],"name":"Three","width_m":10,"depth_m":10})
    def test_scope_must_exist(self):
        with self.assertRaises(ValueError):self.api.map_save({"name":"X","target_id":"nope"})
        with self.assertRaises(ValueError):self.api.map_save({"name":"X","project_uid":"pj_0000000000000000"})
        with self.assertRaises(ValueError):self.api.map_save({"name":""})
        self.assertEqual(self.project["uid"],self.api.map_save({"name":"X","project_uid":self.project["uid"]})["map"]["project_uid"])
class CardTests(PhysicalCase):
    def test_device_card_merges_the_target_host_and_lists_missing(self):
        _found,floor=self.make()
        ref=self.host()
        row=self.store().get_target(self.target_id)
        host_id=ref.rsplit(":",1)[-1]
        from Cores.Services.profiles import model as profile_model
        profile=profile_model.ensure_profile(row)
        profile["ports"]=[{"id":"p1","host_id":host_id,"port":22,"protocol":"tcp","service":"ssh","status":"open"},{"id":"p2","host_id":host_id,"port":8443,"protocol":"tcp","status":"closed"},{"id":"p3","host_id":"","port":80,"protocol":"tcp","status":"open"}]
        item=self.add(floor,"device",w=0.6,h=0.5,data={"type":"server","fields":{"os":"Debian 12"},"host_ref":{"target_id":self.target_id,"ref":ref}})
        with mock.patch.object(cards.Context,"row",lambda context,target_id:row):card=self.api.item_card({"uid":item["uid"]})
        values={field["key"]:(field["value"],field["origin"]) for field in card["fields"]}
        self.assertEqual(("10.0.0.5","target"),values["ip"])
        self.assertEqual(("Debian 12","map"),values["os"])
        self.assertEqual(("22/tcp ssh","target"),values["open_ports"])
        self.assertEqual("10.0.0.5",card["title"])
        for label in ("MAC address","Owner","Model"):self.assertIn(label,card["missing"])
        self.assertNotIn("IP address",card["missing"])
        self.assertEqual([("host",ref,True)],[(link["kind"],link["ref"],link["found"]) for link in card["links"]])
        for key in ("title","subtitle","photo","fields","missing","links","findings"):self.assertIn(key,card)
    def test_person_card_merges_osint_and_own_values_win(self):
        _found,floor=self.make()
        ref=self.person()
        item=self.add(floor,"pin",data={"type":"person","fields":{"role":"Receptionist","desk":"G-01"},"person_ref":{"target_id":self.target_id,"ref":ref}})
        card=self.api.item_card({"uid":item["uid"]})
        values={field["key"]:(field["value"],field["origin"]) for field in card["fields"]}
        self.assertEqual(("Jane Example","osint"),values["name"])
        self.assertEqual(("Receptionist","map"),values["role"])
        self.assertEqual("Jane Example",card["title"]);self.assertTrue(card["personal"])
        self.assertEqual(sorted(["Work email","Work phone","Photo"]),sorted(card["missing"]))
        self.assertEqual("person",card["links"][0]["kind"])
    def test_camera_card_fills_direction_and_coverage(self):
        _found,floor=self.make()
        card=self.api.item_card({"uid":self.add(floor,"camera",rotation=90,data={"fov":70,"range":12})["uid"]})
        values={field["key"]:field["value"] for field in card["fields"]}
        self.assertEqual(("90 degrees S","70 degrees over 12 m"),(values["direction"],values["coverage"]))
        self.assertEqual(["Model","Recording","Network"],card["missing"])
    def test_finding_links(self):
        from Cores.Services import reports_service
        report=reports_service.create_report({"title":"Physical review"})
        finding=reports_service.add_finding(report["id"],{"title":"Server room door propped open","severity":"high"})
        _found,floor=self.make()
        item=self.add(floor,"entry",w=1,h=0.3,data={"type":"secure_door","finding_refs":[finding["id"],999999]})
        card=self.api.item_card({"uid":item["uid"]})
        self.assertEqual([("Server room door propped open","high")],[(entry["title"],entry["severity"]) for entry in card["findings"]])
        self.assertEqual(["Access control"],card["missing"])
class GateTests(PhysicalCase):
    authorized=False
    def allow(self):
        from _osint_fixture import future
        policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW-1",future(30))
    def test_personal_data_needs_the_osint_authorization(self):
        _found,floor=self.make()
        with self.assertRaises(ValueError) as caught:self.add(floor,"pin",data={"type":"person","name":"Jane Example"})
        self.assertEqual(policy.AUTH_MESSAGES["not_authorized"],str(caught.exception))
        with self.assertRaises(ValueError):self.add(floor,"device",w=1,h=1,data={"fields":{"owner":"Jane Example"}})
        self.add(floor,"device",w=1,h=1,data={"type":"router","fields":{"ip":"10.0.0.1"}})
        self.add(floor,"pin",data={"type":"point","name":"Loading dock"})
        self.add(floor,"pin",data={"type":"person"})
        self.allow()
        saved=self.add(floor,"pin",data={"type":"person","name":"Jane Example"})
        with mock.patch.object(policy,"require_write",side_effect=ValueError("expired")):
            self.assertEqual(4.0,self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":saved["uid"],"x":4}})["item"]["x"])
            with self.assertRaises(ValueError):self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":saved["uid"],"data":{"type":"person","name":"Someone Else"}}})
    def test_links_must_point_at_real_entities_and_private_mail_is_refused(self):
        self.allow()
        _found,floor=self.make()
        person=self.person();host=self.host()
        for data in ({"person_ref":{"target_id":self.target_id,"ref":"rec:employees:r_000000000000"}},{"person_ref":{"target_id":self.target_id,"ref":host}},{"host_ref":{"target_id":"missing","ref":host}},{"person_ref":{"target_id":self.target_id,"ref":person,"extra":1}},{"person_ref":"rec"}):
            with self.assertRaises(ValueError):self.add(floor,"pin",data=dict(data,type="person"))
        with self.assertRaises(ValueError) as caught:self.add(floor,"pin",data={"type":"person","fields":{"email":"jane@gmail.com"}})
        self.assertEqual(store.PRIVATE_MAIL,str(caught.exception))
        self.assertEqual("jane@example.com",self.add(floor,"pin",data={"type":"person","fields":{"email":"jane@example.com"}})["data"]["fields"]["email"])
    def test_a_map_without_a_target_takes_typed_people(self):
        _found,floor=self.make(target=False)
        self.assertEqual("Sam Field",self.add(floor,"pin",data={"type":"person","name":"Sam Field"})["data"]["name"])
class EraseTests(PhysicalCase):
    def test_personal_data_of_a_target_can_be_erased_from_its_maps(self):
        _found,floor=self.make()
        _other,free=self.make(name="No target",target=False)
        ref=self.person()
        pin=self.add(floor,"pin",data={"type":"person","name":"Jane Example","notes":"sits here","fields":{"email":"jane@example.com","role":"Receptionist"},"person_ref":{"target_id":self.target_id,"ref":ref}})
        photos.attach(pin["uid"],picture())
        device=self.add(floor,"device",w=1,h=1,data={"name":"Edge","fields":{"owner":"Jane Example","ip":"10.0.0.1"},"host_ref":{"target_id":self.target_id,"ref":self.host()}})
        linked=self.add(free,"pin",data={"type":"person","name":"Kept Name","person_ref":{"target_id":self.target_id,"ref":ref}})
        out=store.erase_personal(self.target_id)
        self.assertEqual((True,3,1),(out["ok"],out["items"],out["photos"]))
        items={item["uid"]:item for item in self.api.items({"floor_uid":floor["uid"]})["items"]}
        self.assertEqual({"type":"person","fields":{"role":"Receptionist"},"evidence_refs":items[pin["uid"]]["data"]["evidence_refs"]},items[pin["uid"]]["data"])
        self.assertEqual({"ip":"10.0.0.1"},items[device["uid"]]["data"]["fields"]);self.assertIn("host_ref",items[device["uid"]]["data"])
        kept=self.api.items({"floor_uid":free["uid"]})["items"][0]
        self.assertEqual(linked["uid"],kept["uid"]);self.assertNotIn("person_ref",kept["data"]);self.assertEqual("Kept Name",kept["data"]["name"])
        self.assertIn("physical_personal_erase",self.event_names())
        self.assertEqual({"ok":True,"items":0,"photos":0},store.erase_personal(self.target_id))
class LockAndAuditTests(PhysicalCase):
    def test_every_call_refuses_while_locked(self):
        found,floor=self.make()
        item=self.add(floor,"label",data={"name":"x"})
        common_db.set_locked(True)
        calls=(lambda:self.api.maps(),lambda:self.api.map({"uid":found["uid"]}),lambda:self.api.map_save({"name":"N"}),lambda:self.api.map_delete({"uid":found["uid"]}),lambda:self.api.floor_save({"map_uid":found["uid"],"name":"F","width_m":5,"depth_m":5}),lambda:self.api.floor_delete({"uid":floor["uid"]}),lambda:self.api.floors_reorder({"map_uid":found["uid"],"order":[floor["uid"]]}),lambda:self.api.items({"floor_uid":floor["uid"]}),lambda:self.api.item_save({"floor_uid":floor["uid"],"item":{"kind":"label","x":1,"y":1}}),lambda:self.api.item_delete({"uid":item["uid"]}),lambda:self.api.items_batch({"floor_uid":floor["uid"],"ops":[]}),lambda:self.api.item_card({"uid":item["uid"]}),lambda:photos.attach(item["uid"],picture()),lambda:self.api.photo_remove({"item_uid":item["uid"]}),lambda:self.api.thumbnail({"ref":"phys:"+item["uid"]}),lambda:self.api.floor_background_get({"floor_uid":floor["uid"]}),lambda:photos.background_set(floor["uid"],picture()),lambda:export_html.export_html(found["uid"],self.path("a.html")),lambda:export_pdf.export_pdf(found["uid"],self.path("a.pdf")),lambda:transfer.export_json(found["uid"],self.path("a.json")),lambda:transfer.import_json(b"{}"),lambda:self.api.import_json({"staged_id":"x"}),lambda:self.api.demo_create(),lambda:self.api.demo_remove(),lambda:self.api.demo_state())
        for position,call in enumerate(calls):
            with self.assertRaises(ValueError,msg=str(position)) as caught:call()
            self.assertEqual(model.LOCKED_MESSAGE,str(caught.exception),position)
        common_db.set_locked(False)
        self.assertEqual(1,len(self.api.items({"floor_uid":floor["uid"]})["items"]))
        for name in ("a.html","a.pdf","a.json"):self.assertFalse(os.path.exists(self.path(name)))
    def test_bridge_guard_covers_the_namespace(self):
        with open(os.path.join(ROOT,"Cores","Bridge","api.py"),encoding="utf-8") as handle:source=handle.read()
        self.assertIn("from Cores.Bridge.physical_api import PhysicalAPI",source)
        self.assertIn("        self.physical=PhysicalAPI()",source)
        self.assertIn("        self.physical.bind(window)",source)
        self.assertNotIn("physical",{str(key).lower() for key in bridge._LOCK_OPEN})
    def test_audit_events(self):
        found,floor=self.make()
        item=self.add(floor,"device",w=1,h=1)
        photos.attach(item["uid"],picture())
        export_html.export_html(found["uid"],self.path("a.html"))
        transfer.export_json(found["uid"],self.path("a.json"),unmask=True)
        with open(self.path("a.json"),"rb") as handle:transfer.import_json(handle.read())
        self.api.map_delete({"uid":found["uid"]})
        names=self.event_names()
        for name in ("physical_map_create","physical_photo_attach","physical_export","physical_import","physical_map_delete"):self.assertIn(name,names)
        exports=[detail for name,detail in self.events if name=="physical_export"]
        self.assertIn("format=html",exports[0]);self.assertIn("personal=masked",exports[0])
        self.assertIn("format=json",exports[1]);self.assertIn("personal=full",exports[1])
        self.assertIn(found["uid"],[detail for name,detail in self.events if name=="physical_map_delete"][0])
class PhotoTests(PhysicalCase):
    def test_photo_goes_to_encrypted_evidence_with_a_thumbnail_and_no_gps(self):
        _found,floor=self.make()
        item=self.add(floor,"device",w=1,h=1,data={"type":"printer"})
        staged=bridge._stage_upload("printer.jpg",base64.b64encode(picture(gps=True)).decode("ascii"))
        made=self.api.photo_attach({"item_uid":item["uid"],"staged_id":staged})
        self.assertEqual((True,"phys:"+item["uid"],{"found":True,"kept":False}),(made["ok"],made["photo"],made["gps"]))
        self.assertTrue(made["thumbnail"].startswith("data:image/jpeg;base64,"))
        thumb=Image.open(io.BytesIO(base64.b64decode(made["thumbnail"].split(",",1)[1])))
        self.assertLessEqual(max(thumb.size),256)
        self.assertEqual("image",evidence_service.get(made["evidence_uid"])["kind"])
        stored=Image.open(io.BytesIO(base64.b64decode(evidence_service.asset_data_url(made["evidence_uid"]).split(",",1)[1])))
        self.assertNotIn(GPS_TAG,stored.getexif())
        saved=self.api.items({"floor_uid":floor["uid"]})["items"][0]
        self.assertEqual((made["photo"],[made["evidence_uid"]]),(saved["data"]["photo"],saved["data"]["evidence_refs"]))
        self.assertEqual(made["thumbnail"],self.api.thumbnail({"ref":made["photo"]})["data_uri"])
        self.assertEqual(made["thumbnail"],self.api.item_card({"uid":item["uid"]})["photo"])
        kept=self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":item["uid"],"data":{"type":"printer","name":"Print"}}})["item"]
        self.assertEqual(made["photo"],kept["data"]["photo"])
        self.assertTrue(self.api.photo_remove({"item_uid":item["uid"]})["ok"])
        self.assertEqual("",self.api.thumbnail({"ref":made["photo"]})["data_uri"])
        self.assertNotIn("photo",self.api.items({"floor_uid":floor["uid"]})["items"][0]["data"])
    def test_bad_images_are_refused(self):
        _found,floor=self.make()
        item=self.add(floor,"device",w=1,h=1)
        for raw in (b"",b"<svg xmlns='http://www.w3.org/2000/svg'/>",b"MZ"+b"\x00"*64):
            with self.assertRaises(ValueError):photos.attach(item["uid"],raw)
        with self.assertRaises(ValueError):self.api.photo_attach({"item_uid":item["uid"],"staged_id":os.path.join(ROOT,"README.md")})
    def test_person_photo_follows_the_authorization(self):
        _found,floor=self.make()
        item=self.add(floor,"pin",data={"type":"person","name":"Jane Example"})
        with mock.patch.object(policy,"require_write",side_effect=ValueError("no authorization")):
            with self.assertRaises(ValueError):photos.attach(item["uid"],picture())
        self.assertTrue(photos.attach(item["uid"],picture())["ok"])
    def test_floor_background(self):
        _found,floor=self.make()
        staged=bridge._stage_upload("plan.jpg",base64.b64encode(picture()).decode("ascii"))
        self.assertTrue(self.api.floor_background({"floor_uid":floor["uid"],"staged_id":staged})["data_uri"].startswith("data:image/jpeg;base64,"))
        self.assertTrue(self.api.floor_background_get({"floor_uid":floor["uid"]})["data_uri"])
        self.assertEqual("",self.api.floor_background({"floor_uid":floor["uid"],"clear":True})["data_uri"])
        self.assertEqual("",self.api.floor_background_get({"floor_uid":floor["uid"]})["data_uri"])
class BridgeShapeTests(unittest.TestCase):
    def test_every_method_the_page_calls_takes_the_one_payload_it_sends(self):
        from Cores.Bridge.physical_api import PhysicalAPI
        names=set()
        for name in os.listdir(os.path.join(ROOT,"UI","js","pages")):
            if name.startswith("physical") and name.endswith(".js"):
                with open(os.path.join(ROOT,"UI","js","pages",name),encoding="utf-8") as handle:names.update(re.findall(r'call\("([a-z_]+)"',handle.read()))
        names.discard("export_");names.update({"export_html","export_pdf","export_json"})
        self.assertIn("kinds",names)
        for name in sorted(names):
            with self.subTest(name=name):inspect.signature(getattr(PhysicalAPI,name)).bind(PhysicalAPI(),{})
class ShapeTests(PhysicalCase):
    L_SHAPE=[[0,0],[20,0],[20,6],[10,6],[10,12],[0,12]]
    def shaped(self,found,outline,**extra):return self.api.floor_save(dict({"map_uid":found["uid"],"name":"Shaped","width_m":20,"depth_m":12,"height_m":3,"outline":outline},**extra))["floor"]
    def test_a_floor_without_an_outline_stays_a_rectangle(self):
        found,floor=self.make()
        self.assertEqual([],floor["outline"])
        self.assertEqual([],self.api.map({"uid":found["uid"]})["floors"][0]["outline"])
        self.assertNotIn("outline_json",floor)
    def test_outline_is_stored_and_read_back(self):
        found,_floor=self.make()
        made=self.shaped(found,self.L_SHAPE)
        self.assertEqual(self.L_SHAPE,made["outline"])
        self.assertEqual(self.L_SHAPE,self.api.map({"uid":found["uid"]})["floors"][1]["outline"])
        as_objects=self.shaped(found,[{"x":0,"y":0},{"x":8,"y":0},{"x":4,"y":8}])
        self.assertEqual([[0,0],[8,0],[4,8]],as_objects["outline"])
        closed=self.shaped(found,[[0,0],[8,0],[8,8],[0,8],[0,0]])
        self.assertEqual(4,len(closed["outline"]))
        with common_db.connection() as con:raw=con.execute("SELECT outline_json FROM PhysicalFloors WHERE uid=?",(made["uid"],)).fetchone()[0]
        self.assertEqual(self.L_SHAPE,[[int(x),int(y)] for x,y in __import__("json").loads(raw)])
    def test_outline_survives_other_edits_and_can_be_cleared(self):
        found,_floor=self.make()
        made=self.shaped(found,self.L_SHAPE)
        renamed=self.api.floor_save({"uid":made["uid"],"name":"Renamed"})["floor"]
        self.assertEqual(("Renamed",self.L_SHAPE),(renamed["name"],renamed["outline"]))
        moved=self.api.floor_save({"uid":made["uid"],"outline":[[0,0],[20,0],[20,12]]})["floor"]
        self.assertEqual(3,len(moved["outline"]))
        with self.assertRaises(ValueError) as caught:self.api.floor_save({"uid":made["uid"],"width_m":10})
        self.assertIn("outline",str(caught.exception))
        cleared=self.api.floor_save({"uid":made["uid"],"outline":[]})["floor"]
        self.assertEqual([],cleared["outline"])
        self.assertEqual(10.0,self.api.floor_save({"uid":made["uid"],"width_m":10})["floor"]["width_m"])
        self.assertEqual([],self.api.floor_save({"uid":self.shaped(found,self.L_SHAPE)["uid"],"outline":None})["floor"]["outline"])
    def test_bad_outlines_are_refused(self):
        found,_floor=self.make()
        many=[[round(10+9*__import__("math").cos(step*6.283185/70),2),round(6+5*__import__("math").sin(step*6.283185/70),2)] for step in range(70)]
        cases=(("two points",[[0,0],[5,5]],"at least 3"),("too many",many,"64"),("outside",[[0,0],[21,0],[21,5]],"inside"),("negative",[[-1,0],[5,0],[5,5]],"inside"),("text",[["a",0],[5,0],[5,5]],"x and a y"),("true",[[True,0],[5,0],[5,5]],"x and a y"),("nan",[[float("nan"),0],[5,0],[5,5]],"x and a y"),("triple",[[0,0,0],[5,0,0],[5,5,0]],"x and a y"),("keys",[{"x":0,"y":0,"z":1},{"x":5,"y":0},{"x":5,"y":5}],"x and a y"),("not a list","0,0 5,0 5,5","list of points"),("an object",{"points":[]},"list of points"),("bow tie",[[0,0],[10,10],[10,0],[0,10]],"cross"),("flat",[[0,0],[5,0],[10,0]],"too small"),("tiny",[[0,0],[1,0],[0,1]],"too small"),("same",[[1,1],[1,1],[1,1],[1,1]],"at least 3"))
        for name,outline,text in cases:
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as caught:self.shaped(found,outline)
                self.assertIn(text,str(caught.exception))
        self.assertEqual(1,len(self.api.map({"uid":found["uid"]})["floors"]))
        self.assertEqual(64,model.OUTLINE_MAX);self.assertEqual(64,self.api.kinds()["limits"]["outline_points"])
    def test_old_databases_get_the_outline_column(self):
        self.make()
        with common_db.connection() as con:
            con.execute("ALTER TABLE PhysicalFloors RENAME TO PhysicalFloorsNew")
            con.execute("CREATE TABLE PhysicalFloors(uid TEXT PRIMARY KEY,map_uid TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,name TEXT NOT NULL,width_m REAL NOT NULL,depth_m REAL NOT NULL,height_m REAL NOT NULL DEFAULT 3,background_evidence TEXT NOT NULL DEFAULT '')")
            con.execute("INSERT INTO PhysicalFloors SELECT uid,map_uid,position,name,width_m,depth_m,height_m,background_evidence FROM PhysicalFloorsNew")
            con.execute("DROP TABLE PhysicalFloorsNew")
        model.forget()
        found=self.api.maps()["maps"][0]
        floor=self.api.map({"uid":found["uid"]})["floors"][0]
        self.assertEqual(("Ground",[]),(floor["name"],floor["outline"]))
        self.assertEqual([[0,0],[20,0],[10,12]],self.api.floor_save({"uid":floor["uid"],"outline":[[0,0],[20,0],[10,12]]})["floor"]["outline"])
    def test_items_keep_using_the_bounding_box(self):
        found,_floor=self.make()
        made=self.shaped(found,self.L_SHAPE)
        self.assertEqual(15.0,self.add(made,"label",x=15,y=9,data={"name":"Outside the L"})["x"])
        with self.assertRaises(ValueError):self.add(made,"label",x=21,y=9)
    def test_door_swing_is_validated(self):
        _found,floor=self.make()
        self.assertNotIn("swing",self.add(floor,"door",u=3,v=2)["data"])
        for name in model.SWINGS:
            with self.subTest(name=name):self.assertEqual(name,self.add(floor,"door",u=3,v=2,data={"swing":name})["data"]["swing"])
        self.assertEqual(("start_right","start_left","end_right","end_left","sliding","none"),model.SWINGS)
        self.assertEqual(list(model.SWINGS),self.api.kinds()["limits"]["swings"])
        for bad in ("up","START_LEFT",3,True,["start_left"],{"hinge":"start"}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):self.add(floor,"door",u=3,v=2,data={"swing":bad})
        for kind,extra in (("wall",{"u":3,"v":2}),("window",{"u":3,"v":2}),("entry",{"w":1,"h":0.3,"data":{"type":"door"}})):
            item=dict(extra);item["data"]=dict(item.get("data") or {},swing="start_left")
            with self.subTest(kind=kind):
                with self.assertRaises(ValueError) as caught:self.add(floor,kind,**item)
                self.assertIn("Only a door",str(caught.exception))
        door=self.add(floor,"door",u=3,v=2,data={"swing":"end_left","name":"Side door"})
        moved=self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":door["uid"],"x":2.5}})["item"]
        self.assertEqual(("end_left","Side door"),(moved["data"]["swing"],moved["data"]["name"]))
        plain=self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":door["uid"],"data":{"name":"Side door"}}})["item"]
        self.assertNotIn("swing",plain["data"])
if __name__=="__main__":unittest.main()
