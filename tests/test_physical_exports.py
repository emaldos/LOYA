import base64,io,json,os,re,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _physical_fixture import ROOT,SVG_NAMESPACE,PhysicalCase,data_uri,picture
from Cores import common_db
from Cores.Bridge import api as bridge
from Cores.Bridge import mcp_osint_tools,mcp_physical_tools
from Cores.Services import ai_service,evidence_service,osint_ai
from Cores.Services.osint import policy
from Cores.Services.physical import export_html,export_pdf,model,photos,store,transfer
from PIL import Image
DATA_BLOCK=re.compile(r'<script type="application/json" id="physical-map-data">(.*?)</script>',re.S)
class TransferTests(PhysicalCase):
    def document(self,**options):
        found,_floor=self.build()
        path=self.path("map.json")
        out=transfer.export_json(found["uid"],path,**options)
        with open(path,encoding="utf-8") as handle:return out,json.load(handle),found
    def test_export_masks_by_default(self):
        out,found,_map=self.document()
        text=json.dumps(found)
        self.assertEqual((True,True,0),(out["ok"],out["masked"],out["photos"]))
        for secret in ("Jane Example","jane.example@example.com","+1 555 0100"):self.assertNotIn(secret,text)
        self.assertIn("J. E.",text);self.assertIn("10.0.0.1",text);self.assertNotIn("photo_data",text)
        self.assertEqual(("loya-physical-map",1,True),(found["format"],found["version"],found["masked"]))
    def test_photos_of_people_need_unmask(self):
        _out,found,_map=self.document(include_photos=True)
        items=found["floors"][0]["items"]
        self.assertEqual({"pin":False,"device":True},{item["kind"]:"photo_data" in item for item in items if item["kind"] in ("pin","device")})
    def test_full_round_trip(self):
        out,_found,original=self.document(unmask=True,include_photos=True)
        self.assertEqual((False,2),(out["masked"],out["photos"]))
        with open(self.path("map.json"),"rb") as handle:made=transfer.import_json(handle.read(),self.target_id)
        self.assertEqual((True,4,1),(made["ok"],made["items"],made["dropped_refs"]))
        self.assertNotEqual(original["uid"],made["map"]["uid"])
        items=self.api.items({"floor_uid":made["floors"][0]["uid"]})["items"]
        self.assertEqual({"import"},{item["source"] for item in items})
        pin=next(item for item in items if item["kind"]=="pin")
        self.assertEqual("Jane Example",pin["data"]["name"])
        self.assertEqual("phys:"+pin["uid"],pin["data"]["photo"])
        self.assertTrue(self.api.thumbnail({"ref":pin["data"]["photo"]})["data_uri"])
        device=next(item for item in items if item["kind"]=="device")
        self.assertIn("host_ref",device["data"]);self.assertNotIn("finding_refs",device["data"])
    def test_outline_and_door_swing_round_trip(self):
        shape=[[0,0],[20,0],[20,6],[10,6],[10,12],[0,12]]
        found,floor=self.make()
        self.api.floor_save({"uid":floor["uid"],"outline":shape})
        self.add(floor,"wall",x=0,y=6,u=10,v=6,w=0.2)
        self.add(floor,"door",x=4,y=6,u=5,v=6,data={"swing":"end_left"})
        plain=self.api.floor_save({"map_uid":found["uid"],"name":"Plain","width_m":10,"depth_m":10})["floor"]
        transfer.export_json(found["uid"],self.path("shape.json"),unmask=True)
        with open(self.path("shape.json"),"rb") as handle:raw=handle.read()
        saved=json.loads(raw)
        self.assertEqual(shape,saved["floors"][0]["outline"]);self.assertNotIn("outline",saved["floors"][1])
        self.assertEqual("end_left",next(item for item in saved["floors"][0]["items"] if item["kind"]=="door")["data"]["swing"])
        made=transfer.import_json(raw)
        self.assertEqual([shape,[]],[entry["outline"] for entry in made["floors"]])
        door=next(item for item in self.api.items({"floor_uid":made["floors"][0]["uid"]})["items"] if item["kind"]=="door")
        self.assertEqual("end_left",door["data"]["swing"])
        self.assertEqual([],plain["outline"])
        for bad,text in (([[0,0],[30,0],[30,5]],"inside"),("L","not valid"),([[0,0],[10,10],[10,0],[0,10]],"cross"),({"x":1},"not valid")):
            broken=json.loads(raw);broken["floors"][0]["outline"]=bad
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError) as caught:transfer.parse(json.dumps(broken).encode("utf-8"))
                self.assertIn(text,str(caught.exception))
        broken=json.loads(raw);next(item for item in broken["floors"][0]["items"] if item["kind"]=="door")["data"]["swing"]="sideways"
        with self.assertRaises(ValueError):transfer.parse(json.dumps(broken).encode("utf-8"))
        self.assertEqual(2,len(self.api.maps()["maps"]))
    def test_exports_draw_the_outline(self):
        shape=[[0,0],[20,0],[20,6],[10,6],[10,12],[0,12]]
        found,floor=self.make()
        self.api.floor_save({"uid":floor["uid"],"outline":shape})
        self.add(floor,"camera",x=8,y=8,rotation=45)
        shot=transfer.snapshot(found["uid"])
        self.assertEqual(shape,shot["floors"][0]["outline"])
        from Cores.Services.physical import render
        drawn=render.floor_svg(shot["floors"][0],shot["floors"][0]["items"])
        self.assertIn('<clipPath id="floorClip"><polygon points="0,0 20,0 20,6 10,6 10,12 0,12"/></clipPath>',drawn)
        self.assertIn('<polygon points="0,0 20,0 20,6 10,6 10,12 0,12" fill="#f7f9fc"',drawn)
        self.assertIn('<g clip-path="url(#floorClip)"><line',drawn)
        self.assertEqual([(0.0,0.0),(20.0,0.0),(20.0,12.0),(0.0,12.0)],render.outline({"width_m":20,"depth_m":12}))
        self.assertIn('points="0,0 20,0 20,12 0,12"',render.floor_svg({"name":"Box","width_m":20,"depth_m":12},[]))
        export_html.export_html(found["uid"],self.path("shape.html"))
        with open(self.path("shape.html"),encoding="utf-8") as handle:page=handle.read()
        self.assertIn('"outline":[[0.0,0.0],[20.0,0.0],[20.0,6.0],[10.0,6.0],[10.0,12.0],[0.0,12.0]]',page.replace(" ",""))
        self.assertIn("floorOutline(floor)",page)
        with mock.patch.dict(os.environ,{"LOYA_REPORT_PDF_ENGINE":"fallback"}):self.assertEqual(2,export_pdf.export_pdf(found["uid"],self.path("shape.pdf"))["pages"])
    def test_import_through_the_bridge_and_without_the_authorization(self):
        self.document(unmask=True)
        with open(self.path("map.json"),"rb") as handle:raw=handle.read()
        staged=bridge._stage_upload("map.json",base64.b64encode(raw).decode("ascii"))
        self.assertEqual(4,self.api.import_json({"staged_id":staged})["items"])
        before=len(self.api.maps()["maps"])
        with mock.patch.object(policy,"require_write",side_effect=ValueError("no authorization")):
            with self.assertRaises(ValueError):self.api.import_json({"staged_id":staged,"target_id":self.target_id})
        self.assertEqual(before,len(self.api.maps()["maps"]))
    def good(self):return {"format":"loya-physical-map","version":1,"map":{"name":"M","notes":""},"floors":[{"name":"F","width_m":10,"depth_m":10,"height_m":3,"items":[{"kind":"label","x":1,"y":1,"data":{"name":"L"}}]}]}
    def refused(self,change,text=""):
        found=self.good()
        change(found)
        before=len(store.maps()["maps"])
        with self.assertRaises(ValueError) as caught:transfer.import_json(json.dumps(found).encode("utf-8"))
        if text:self.assertIn(text,str(caught.exception))
        self.assertEqual(before,len(store.maps()["maps"]))
    def test_import_is_strict(self):
        self.assertEqual(1,transfer.import_json(json.dumps(self.good()).encode("utf-8"))["items"])
        floor=lambda found:found["floors"][0]
        item=lambda found:found["floors"][0]["items"][0]
        self.refused(lambda found:found.update(format="other"))
        self.refused(lambda found:found.update(version=2),"newer")
        self.refused(lambda found:found.update(version=True))
        self.refused(lambda found:found.update(extra=1),"unknown key")
        self.refused(lambda found:found.update(floors=[]),"no floors")
        self.refused(lambda found:found.update(floors=[floor(found)]*101),"more than 100 floors")
        self.refused(lambda found:floor(found).update(items=[item(found)]*2501),"more than 2500 items")
        self.refused(lambda found:floor(found).update(width_m=2))
        self.refused(lambda found:floor(found).update(depth_m=201))
        self.refused(lambda found:floor(found).update(width_m="10"),"number")
        self.refused(lambda found:floor(found).update(script="x"),"unknown key")
        self.refused(lambda found:found["map"].update(name="n"*121))
        self.refused(lambda found:found["map"].update(name=7))
        self.refused(lambda found:item(found).update(x="1"),"number")
        self.refused(lambda found:item(found).update(x=11))
        self.refused(lambda found:item(found).update(kind="exploit"))
        self.refused(lambda found:item(found).update(onclick="x"),"unknown key")
        self.refused(lambda found:item(found).update(data={"html":"<script>"}))
        self.refused(lambda found:item(found).update(data=[]))
        self.refused(lambda found:item(found).update(source="root"))
        self.refused(lambda found:item(found).update(photo_data="https://example.com/a.png"),"embedded")
        self.refused(lambda found:item(found).update(photo_data="data:image/svg+xml;base64,PHN2Zz4="),"embedded")
        self.refused(lambda found:item(found).update(photo_data="data:text/html;base64,PGI+"),"embedded")
        self.refused(lambda found:item(found).update(photo_data=data_uri(b"not an image at all")))
        self.refused(lambda found:floor(found).update(background="file:///etc/passwd"),"embedded")
        for raw in (b"",b"[]",b"not json",b"\xff\xfe\x00"):
            with self.assertRaises(ValueError):transfer.import_json(raw)
        with mock.patch.object(transfer,"FILE_MAX_BYTES",10):
            with self.assertRaises(ValueError):transfer.import_json(json.dumps(self.good()).encode("utf-8"))
        with mock.patch.object(transfer,"IMAGE_MAX_BYTES",100):self.refused(lambda found:item(found).update(photo_data=data_uri(picture())))
        ok=self.good();ok["floors"][0]["items"][0]["photo_data"]=data_uri(picture());ok["floors"][0]["background"]=data_uri(picture())
        made=transfer.import_json(json.dumps(ok).encode("utf-8"))
        self.assertTrue(made["floors"][0]["background"])
class ExportTests(PhysicalCase):
    def html(self,**options):
        found,_floor=self.build()
        out=export_html.export_html(found["uid"],self.path("map.html"),**options)
        with open(self.path("map.html"),encoding="utf-8") as handle:return out,handle.read()
    def test_html_has_no_network_references(self):
        _out,page=self.html(include_photos=True,unmask=True)
        text=page.replace(SVG_NAMESPACE,"")
        self.assertIsNone(re.search(r"https?://|ftp://|wss?://",text,re.I))
        self.assertIsNone(re.search(r"@import|<link\b|<iframe|<object|<embed|\bfetch\(|XMLHttpRequest|WebSocket|sendBeacon|EventSource",text))
        for found in re.findall(r"url\(([^)]{0,30})",text):self.assertTrue(found.startswith("data:font/ttf;base64,") or found.startswith("#"),found)
        for found in re.findall(r"<(?:script|img)[^>]*\bsrc=[\"']?([^\"' >]{0,20})",text):self.fail(found)
        self.assertIn("default-src 'none'",page)
        self.assertEqual(2,page.count("<script"))
        self.assertNotIn("{{",page.split("physical-map-data")[0])
    def test_html_masks_personal_data_by_default(self):
        out,page=self.html()
        self.assertEqual((True,True,0),(out["ok"],out["masked"],out["photos"]))
        for secret in ("Jane Example","jane.example@example.com","+1 555 0100"):self.assertNotIn(secret,page)
        self.assertIn("J. E.",page);self.assertIn("10.0.0.1",page);self.assertIn("Receptionist",page)
        data=json.loads(DATA_BLOCK.search(page).group(1))
        self.assertTrue(data["map"]["masked"])
        self.assertEqual("Ask J. E. at the desk",data["map"]["notes"])
        pin=next(item for item in data["floors"][0]["items"] if item["kind"]=="pin")
        self.assertEqual(("J. E.","","J. E. sits here"),(pin["card"]["title"],pin["card"]["photo"],pin["card"]["notes"]))
        device=next(item for item in data["floors"][0]["items"] if item["kind"]=="device")
        self.assertEqual("J. E.",next(field["value"] for field in device["card"]["fields"] if field["key"]=="owner"))
    def test_html_unmasked_with_photos(self):
        out,page=self.html(include_photos=True,unmask=True,theme="light")
        self.assertEqual((False,2),(out["masked"],out["photos"]))
        self.assertIn("Jane Example",page);self.assertIn('data-theme="light"',page)
        data=json.loads(DATA_BLOCK.search(page).group(1))
        self.assertTrue(next(item for item in data["floors"][0]["items"] if item["kind"]=="pin")["card"]["photo"].startswith("data:image/jpeg;base64,"))
    def test_html_data_cannot_break_out_of_the_script_block(self):
        found,floor=self.make(target=False,name="</script><script>alert(1)</script>")
        self.add(floor,"note",data={"name":"<img src=x onerror=alert(1)>","notes":"</script><!--"})
        export_html.export_html(found["uid"],self.path("x.html"))
        with open(self.path("x.html"),encoding="utf-8") as handle:page=handle.read()
        self.assertEqual(2,page.count("<script"));self.assertEqual(2,page.count("</script>"))
        self.assertNotIn("<img src=x",page)
    def test_viewer_assets_are_local_and_clean(self):
        folder=export_html.asset_dir()
        for name in ("viewer.html","viewer.css","viewer.js","print.css"):
            with open(os.path.join(folder,name),encoding="utf-8",newline="") as handle:text=handle.read()
            self.assertIsNone(re.search(r"https?://",text.replace(SVG_NAMESPACE,"")),name)
            self.assertNotIn("\r",text);self.assertNotIn("\n\n",text)
            self.assertIsNone(re.search("["+chr(0x2013)+chr(0x2014)+"]",text),name)
    def test_pdf_builds_with_the_fallback_engine(self):
        found,_floor=self.build()
        self.api.floor_save({"map_uid":found["uid"],"name":"Second طابق","width_m":30,"depth_m":8})
        drawn=[]
        real=export_pdf._Writer.text
        def record(writer,value):
            drawn.append(str(value))
            return real(writer,value)
        with mock.patch.dict(os.environ,{"LOYA_REPORT_PDF_ENGINE":"fallback"}),mock.patch.object(export_pdf._Writer,"text",record):out=export_pdf.export_pdf(found["uid"],self.path("map.pdf"),engine="auto")
        self.assertEqual((True,"fallback",True,3),(out["ok"],out["engine"],out["masked"],out["pages"]))
        with open(self.path("map.pdf"),"rb") as handle:raw=handle.read()
        self.assertTrue(raw.startswith(b"%PDF-"));self.assertGreater(len(raw),3000)
        self.assertGreaterEqual(len(re.findall(rb"/Type\s*/Page(?![s\w])",raw)),3)
        text="\n".join(drawn)
        for word in ("HQ","Ground","Pins (1)","Devices (1)","Cameras (1)","10.0.0.1","MAC address","J. E.","Personal data is masked"):self.assertIn(word,text)
        self.assertNotIn("Jane Example",text);self.assertNotIn("jane.example@example.com",text)
        with mock.patch.dict(os.environ,{"LOYA_REPORT_PDF_ENGINE":"fallback"}):
            with self.assertRaises(ValueError):export_pdf.export_pdf(found["uid"],self.path("native.pdf"),engine="native")
    def test_print_html_is_script_free_and_masked(self):
        found,_floor=self.build()
        page=export_pdf.print_html(transfer.snapshot(found["uid"]))
        self.assertNotIn("<script",page);self.assertNotIn("Jane Example",page)
        self.assertIsNone(re.search(r"https?://",page.replace(SVG_NAMESPACE,"")))
        self.assertEqual(2,page.count('<section class="page">'));self.assertIn("<svg",page);self.assertIn("Pins (1)",page)
    def test_pdf_needs_a_floor(self):
        found=self.api.map_save({"name":"Empty"})["map"]
        with self.assertRaises(ValueError):export_pdf.export_pdf(found["uid"],self.path("e.pdf"))
class Server:
    def __init__(self):self.tools={}
    def tool(self,description=""):
        def wrap(function):
            self.tools[function.__name__]=(function,description)
            return function
        return wrap
class McpTests(PhysicalCase):
    def setUp(self):
        super().setUp()
        self.checks=[]
        self.server=Server()
        self.real=False
        def check(name,arguments=None,**extra):
            self.checks.append((name,dict(arguments or {}),extra))
            return ai_service.authorize(name,arguments,**extra) if self.real else "allow"
        mcp_physical_tools.register(self.server,check)
    def call(self,tool,**arguments):return self.server.tools[tool][0](**arguments)
    def test_permissions_and_defaults(self):
        mcp_physical_tools.register_permissions()
        self.assertEqual(["physical_maps_list","physical_map_get","physical_map_create","physical_items_add","physical_item_update"],mcp_physical_tools.all_tool_names())
        self.assertEqual(sorted(mcp_physical_tools.all_tool_names()),sorted(self.server.tools))
        for key,action,tools in (("physical_read","Read",["physical_maps_list","physical_map_get"]),("physical_add","Add",["physical_map_create","physical_items_add"]),("physical_edit","Edit",["physical_item_update"])):
            self.assertEqual(tools,ai_service.PERMISSION_TOOL_MAP[key])
            self.assertEqual(("Physical maps",action),ai_service.PERMISSION_LABELS[key])
            self.assertEqual("deny" if key=="physical_read" else "ask",ai_service._DEFAULT_LEVELS[key])
            self.assertEqual("deny",ai_service.get_permission_levels()[key])
            self.assertEqual(key=="physical_read",key in ai_service._SENSITIVE_PERMISSION_KEYS)
            self.assertNotIn(key,ai_service._SHELL_PERMISSION_KEYS);self.assertNotIn(key,ai_service._DELETE_PERMISSION_KEYS)
            for name in tools:self.assertEqual(key,ai_service.permission_key(name))
        with open(os.path.join(ROOT,"Cores","Bridge","mcp_server.py"),encoding="utf-8") as handle:source=handle.read()
        self.assertIn("    from Cores.Bridge import mcp_physical_tools as _physical_tools\n    _physical_tools.register(server,_check)",source)
    def test_every_tool_goes_through_the_gate(self):
        found,floor=self.make()
        item=self.add(floor,"label",data={"name":"x"})
        self.call("physical_maps_list")
        self.call("physical_map_get",map_uid=found["uid"])
        self.call("physical_map_create",name="AI map",floors=[{"name":"G","width_m":10,"depth_m":10}])
        self.call("physical_items_add",floor_uid=floor["uid"],items=[{"kind":"label","x":1,"y":1}])
        self.call("physical_item_update",item_uid=item["uid"],patch={"x":3})
        self.assertEqual(mcp_physical_tools.all_tool_names(),[name for name,_arguments,_extra in self.checks])
    def test_denied_tools_change_nothing(self):
        found,floor=self.make()
        item=self.add(floor,"label",data={"name":"x"})
        self.real=True
        ai_service.set_permission_levels({"physical_read":"deny","physical_add":"deny","physical_edit":"deny"})
        try:
            for name,arguments in (("physical_maps_list",{}),("physical_map_get",{"map_uid":found["uid"]}),("physical_map_create",{"name":"AI"}),("physical_items_add",{"floor_uid":floor["uid"],"items":[{"kind":"label","x":1,"y":1}]}),("physical_item_update",{"item_uid":item["uid"],"patch":{"x":3}})):
                with self.assertRaises(ai_service.AIPermissionError):self.call(name,**arguments)
        finally:ai_service.set_permission_levels({"physical_read":"ask","physical_add":"ask","physical_edit":"ask"})
        self.assertEqual(1,len(self.api.maps()["maps"]))
        self.assertEqual(2.0,self.api.items({"floor_uid":floor["uid"]})["items"][0]["x"])
    def test_ask_is_the_default_and_a_refusal_stops_the_write(self):
        _found,floor=self.make()
        self.real=True
        asked=[]
        def decline(name,summary):
            asked.append(name)
            return "denied"
        with mock.patch.object(ai_service,"request_approval",decline),mock.patch.object(ai_service,"auto_approves",lambda key:False):
            with self.assertRaises(ai_service.AIPermissionError):self.call("physical_maps_list")
            self.assertEqual([],asked)
            ai_service.set_permission_levels({"physical_read":"ask","physical_add":"ask"})
            with self.assertRaises(ai_service.AIPermissionError):self.call("physical_items_add",floor_uid=floor["uid"],items=[{"kind":"label","x":1,"y":1}])
            with self.assertRaises(ai_service.AIPermissionError):self.call("physical_maps_list")
        self.assertEqual(["physical_items_add","physical_maps_list"],asked)
        self.assertEqual([],self.api.items({"floor_uid":floor["uid"]})["items"])
    def test_locked_refuses_before_the_gate(self):
        common_db.set_locked(True)
        with self.assertRaises(ValueError):self.call("physical_maps_list")
        self.assertEqual([],self.checks)
    def test_ai_items_are_marked_and_an_operator_accepts_them(self):
        _found,floor=self.make()
        added=self.call("physical_items_add",floor_uid=floor["uid"],items=[{"kind":"device","x":1,"y":1,"w":0.5,"h":0.5,"source":"operator","uid":"pi_00000000000000aa","data":{"type":"switch","fields":{"ip":"10.0.0.2"}}},{"kind":"wall","x":0,"y":0,"u":5,"v":0}])
        self.assertEqual(["ai","ai"],[item["source"] for item in added["added"]])
        self.assertNotEqual("pi_00000000000000aa",added["added"][0]["uid"])
        uid=added["added"][0]["uid"]
        changed=self.call("physical_item_update",item_uid=uid,patch={"x":4,"data":{"name":"Core switch","fields":{"mac":"02:00:00:00:00:01","ip":""}}})
        self.assertEqual("ai",changed["item"]["source"])
        saved=next(item for item in self.api.items({"floor_uid":floor["uid"]})["items"] if item["uid"]==uid)
        self.assertEqual((4.0,"switch","Core switch",{"mac":"02:00:00:00:00:01"}),(saved["x"],saved["data"]["type"],saved["data"]["name"],saved["data"]["fields"]))
        accepted=self.api.item_save({"floor_uid":floor["uid"],"item":{"uid":uid,"source":"operator"}})["item"]
        self.assertEqual("operator",accepted["source"])
        self.assertEqual("operator",self.call("physical_item_update",item_uid=uid,patch={"y":2})["item"]["source"])
        for patch in ({},{"kind":"camera"},{"data":{"photo":"phys:"+uid}},{"source":"operator"}):
            with self.assertRaises(ValueError):self.call("physical_item_update",item_uid=uid,patch=patch)
        with self.assertRaises(ValueError):self.call("physical_items_add",floor_uid=floor["uid"],items=[{"kind":"label","x":1,"y":1}]*201)
        made=self.call("physical_map_create",name="Built by AI",target_id=self.target_id,floors=[{"name":"G","width_m":10,"depth_m":10},{"name":"1","width_m":10,"depth_m":10,"outline":[[0,0],[10,0],[10,5],[5,5],[5,10],[0,10]]}])
        self.assertEqual(2,len(made["floors"]))
        self.assertEqual([[],[[0,0],[10,0],[10,5],[5,5],[5,10],[0,10]]],[floor["outline"] for floor in made["floors"]])
        self.assertEqual(made["floors"][1]["outline"],self.call("physical_map_get",map_uid=made["map"]["uid"])["floors"][1]["outline"])
        with self.assertRaises(ValueError):self.call("physical_map_create",name="Bad shape",floors=[{"name":"G","width_m":10,"depth_m":10,"outline":[[0,0],[10,10],[10,0],[0,10]]}])
        before=len(self.api.maps()["maps"])
        with self.assertRaises(ValueError):self.call("physical_map_create",name="Bad",floors=[{"name":"G","width_m":10,"depth_m":10},{"name":"1","width_m":1,"depth_m":10}])
        self.assertEqual(before,len(self.api.maps()["maps"]))
    def test_personal_values_are_masked_for_ai(self):
        found,floor=self.make()
        ref=self.person()
        self.add(floor,"pin",data={"type":"person","name":"Jane Example","notes":"Jane Example has the keys","fields":{"email":"jane.example@example.com","phone":"+1 555 0100"}})
        self.add(floor,"pin",x=4,data={"type":"person","person_ref":{"target_id":self.target_id,"ref":ref}})
        linked=self.add(floor,"device",x=6,w=0.5,h=0.5,data={"fields":{"owner":"Jane Example","ip":"10.0.0.9"}})
        photos.attach(linked["uid"],picture())
        out=self.call("physical_map_get",map_uid=found["uid"])
        text=json.dumps(out)
        for secret in ("Jane Example","jane.example@example.com","+1 555 0100","data:image"):self.assertNotIn(secret,text)
        self.assertIn("10.0.0.9",text)
        self.assertEqual("never",out["personal"]["mode"])
        self.assertEqual(3,out["total"]);self.assertIn("Photo",out["items"][0]["missing"])
        self.assertIn("physical_ai_read",self.event_names())
        mcp_osint_tools.register_permissions()
        ai_service.set_permission_levels({"osint_read":"allow"})
        try:
            with mock.patch.object(osint_ai,"setting_mode",lambda:"local_only"):
                self.assertNotIn("Jane Example",json.dumps(self.call("physical_map_get",map_uid=found["uid"])))
                token=osint_ai.use_provider("ollama",{"host":"127.0.0.1","model":"llama3"})
                try:shown=self.call("physical_map_get",map_uid=found["uid"])
                finally:osint_ai.reset_provider(token)
            self.assertIn("Jane Example",json.dumps(shown));self.assertNotIn("data:image",json.dumps(shown))
        finally:ai_service.set_permission_levels({"osint_read":"deny"})
    def test_ai_writes_follow_the_osint_gate(self):
        _found,floor=self.make()
        with mock.patch.object(policy,"require_write",side_effect=ValueError(policy.AUTH_MESSAGES["expired"])):
            with self.assertRaises(ValueError) as caught:self.call("physical_items_add",floor_uid=floor["uid"],items=[{"kind":"pin","x":1,"y":1,"data":{"type":"person","name":"Jane Example"}}])
        self.assertEqual(policy.AUTH_MESSAGES["expired"],str(caught.exception))
        self.assertEqual([],self.api.items({"floor_uid":floor["uid"]})["items"])
class DemoTests(PhysicalCase):
    authorized=False
    def items_of(self,made):return [item for floor in made["floors"] for item in self.api.items({"floor_uid":floor["uid"]})["items"]]
    def test_demo_is_fictional_marked_and_removable(self):
        self.assertEqual({"maps":[]},self.api.demo_state())
        self.assertEqual([],self.api.maps()["maps"])
        made=self.api.demo_create()
        self.assertEqual((True,"Demo: Northwind HQ",3),(made["ok"],made["map"]["name"],len(made["floors"])))
        self.assertEqual([[],[],[[0,0],[16,0],[16,6],[8,6],[8,12],[0,12]]],[floor["outline"] for floor in made["floors"]])
        self.assertEqual({"end_left","start_left","sliding"},{item["data"]["swing"] for item in self.items_of(made) if item["data"].get("swing")})
        self.assertEqual([made["map"]["uid"]],self.api.demo_state()["maps"])
        items=self.items_of(made)
        self.assertEqual(made["items"],len(items));self.assertEqual({"demo"},{item["source"] for item in items})
        count=lambda kind,type_name="":len([item for item in items if item["kind"]==kind and (not type_name or item["data"].get("type")==type_name)])
        self.assertGreaterEqual(count("pin","person"),6);self.assertLessEqual(count("pin","person"),10)
        for kind in ("room","wall","door","zone","camera","entry","window"):self.assertGreater(count(kind),0,kind)
        for type_name in ("router","switch","printer","server","access_point","badge_reader"):self.assertGreater(count("device",type_name),0,type_name)
        for type_name in ("desk","sofa"):self.assertGreater(count("furniture",type_name),0,type_name)
        text=json.dumps(items)
        for address in re.findall(r"[\w.+-]+@([\w.-]+)",text):self.assertTrue(address.endswith(".example"),address)
        for address in re.findall(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b",text):self.assertTrue(address.startswith("10.0."),address)
        for phone in re.findall(r"\+[\d ]{6,}",text):self.assertTrue(phone.startswith("+1 555 01"),phone)
        found_cards=[self.api.item_card({"uid":item["uid"]}) for item in items if item["kind"] in ("pin","device","camera")]
        self.assertTrue(any(card["missing"] for card in found_cards));self.assertTrue(any(not card["missing"] for card in found_cards))
        with_photo=[item for item in items if item["data"].get("photo")]
        self.assertGreaterEqual(len(with_photo),6)
        self.assertLess(len(with_photo),count("pin","person"))
        shown=self.api.thumbnail({"ref":with_photo[0]["data"]["photo"]})["data_uri"]
        self.assertTrue(shown.startswith("data:image/png;base64,"))
        self.assertEqual((192,192),Image.open(io.BytesIO(base64.b64decode(shown.split(",",1)[1]))).size)
        self.assertEqual([],evidence_service.list_evidence({"kind":"image"}))
        with self.assertRaises(ValueError):self.api.demo_create()
        out=export_html.export_html(made["map"]["uid"],self.path("demo.html"),include_photos=True,unmask=True)
        self.assertEqual(len(with_photo),out["photos"])
        with mock.patch.dict(os.environ,{"LOYA_REPORT_PDF_ENGINE":"fallback"}):self.assertEqual(4,export_pdf.export_pdf(made["map"]["uid"],self.path("demo.pdf"))["pages"])
        mine,_floor=self.make(name="Demo: my own",target=False)
        self.assertEqual({"ok":True,"removed":1},self.api.demo_remove())
        self.assertEqual([mine["uid"]],[entry["uid"] for entry in self.api.maps()["maps"]])
        self.assertEqual({"ok":True,"removed":0},self.api.demo_remove())
        with common_db.connection() as con:self.assertEqual(0,con.execute("SELECT COUNT(*) FROM PhysicalThumbs").fetchone()[0])
        names=self.event_names()
        self.assertEqual(1,names.count("physical_demo_create"));self.assertEqual(1,names.count("physical_demo_remove"))
    def test_demo_is_never_made_on_its_own(self):
        self.make(target=False)
        self.api.maps();self.api.kinds();self.api.demo_state()
        self.assertEqual(["HQ"],[entry["name"] for entry in self.api.maps()["maps"]])
        sources=""
        for name in ("store.py","model.py","cards.py","photos.py","transfer.py","export_html.py","export_pdf.py","kinds.py","render.py"):
            with open(os.path.join(ROOT,"Cores","Services","physical",name),encoding="utf-8") as handle:sources+=handle.read()
        self.assertNotIn("demo.create",sources);self.assertNotIn("_demo",sources)
    def test_demo_links_findings_of_the_target(self):
        from Cores.Services import reports_service
        report=reports_service.create_report({"title":"Demo report"})
        finding=reports_service.add_finding(report["id"],{"title":"Default credentials on the file server","severity":"critical"})
        with common_db.connection() as con:con.execute("INSERT INTO ReportTargets(report_id,uid,target_id,profile_id,name,position) VALUES(?,?,?,?,?,0)",(report["id"],"rt_demo",self.target_id,self.workspace_id,"Example Corp"))
        made=self.api.demo_create({"target_id":self.target_id})
        self.assertEqual(self.target_id,made["map"]["target_id"])
        linked=[item for item in self.items_of(made) if item["data"].get("finding_refs")]
        self.assertEqual([[finding["id"]]],[item["data"]["finding_refs"] for item in linked])
        self.assertEqual("Default credentials on the file server",self.api.item_card({"uid":linked[0]["uid"]})["findings"][0]["title"])
class StyleTests(unittest.TestCase):
    def test_sources_follow_the_house_style(self):
        folder=os.path.join(ROOT,"Cores","Services","physical")
        paths=[os.path.join(folder,name) for name in os.listdir(folder) if name.endswith(".py")]+[os.path.join(ROOT,"Cores","Bridge","physical_api.py"),os.path.join(ROOT,"Cores","Bridge","mcp_physical_tools.py"),os.path.abspath(__file__),os.path.join(ROOT,"tests","test_physical_map.py"),os.path.join(ROOT,"tests","_physical_fixture.py")]
        for path in paths:
            with open(path,"rb") as handle:raw=handle.read()
            self.assertNotIn(b"\r",raw,path);self.assertNotIn(b"\n\n",raw,path)
            text=raw.decode("utf-8")
            self.assertIsNone(re.search("["+chr(0x2013)+chr(0x2014)+"]",text),path)
            self.assertIsNone(re.search(r"^\s*#",text,re.M),path)
if __name__=="__main__":unittest.main()
