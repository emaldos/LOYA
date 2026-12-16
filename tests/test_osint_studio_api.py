import base64,io,unittest
from unittest import mock
from _osint_fixture import OsintCase
from Cores import common_db
from Cores.Bridge import api as bridge
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services import evidence_service,loot_service,security_service
from Cores.Services.osint import erase,model,policy
from PIL import Image
AWS_KEY="AKIA"+"IOSFODNN7EXAMPLE"
GPS_TAG=0x8825
def photo(gps=True,size=(800,600)):
    image=Image.new("RGB",size,(200,30,30))
    exif=Image.Exif()
    exif[271]="Canon";exif[305]="GIMP 2.10";exif[315]="Jane Example"
    if gps:exif[GPS_TAG]={1:"N",2:(25.0,12.0,30.0),3:"E",4:(55.0,16.0,0.0)}
    buffer=io.BytesIO()
    image.save(buffer,format="JPEG",exif=exif.tobytes())
    return buffer.getvalue()
def decoded(data_uri):return Image.open(io.BytesIO(base64.b64decode(data_uri.split(",",1)[1])))
class StudioCase(OsintCase):
    def setUp(self):
        super().setUp()
        self.api=OsintAPI()
        self.events=[]
        real=security_service.log_osint_event
        def record(event,success=True,**fields):
            self.events.append((event,dict(fields)))
            return real(event,success,**fields)
        self.audit=mock.patch.object(security_service,"log_osint_event",record)
        self.audit.start()
    def tearDown(self):
        self.audit.stop()
        super().tearDown()
    def node(self,type_name,value,**extra):return self.api.node_create(dict({"target_id":self.target_id,"type":type_name,"value":value},**extra))
    def entities(self):return self.api.view(self.target_id)["entities"]
    def stage(self,raw,name="photo.jpg"):return bridge._stage_upload(name,base64.b64encode(raw).decode("ascii"))
class NodeCreateTests(StudioCase):
    def test_text_node_is_to_sort_and_carries_the_view_fields(self):
        made=self.node("text","Check the #vpn portal later",position={"x":12,"y":-30})
        entity=made["entity"]
        self.assertEqual((made["ok"],made["held"],entity["type"],entity["to_sort"],entity["completeness"],entity["missing"],entity["tags"]),(True,False,"text",True,0,["Type"],["#vpn"]))
        self.assertTrue(model.REF_RX.match(entity["ref"]))
        self.assertEqual(self.api.layout_get(self.target_id)["pins"][entity["ref"]],[12.0,-30.0])
        shown=[item for item in self.entities() if item["ref"]==entity["ref"]][0]
        for key in ("completeness","missing","thumbnail","handle","tags","to_sort"):self.assertIn(key,shown)
        self.assertEqual(self.api.view(self.target_id)["review"]["to_sort"],1)
        self.assertIn(entity["ref"],[node["id"] for node in self.api.target_graph(self.target_id)["nodes"]])
        self.assertIn(("osint_review",{"action":"add","profile":self.target_id,"kept":1,"skipped":0}),self.events)
    def test_both_call_shapes_work(self):
        first=self.api.node_create(self.target_id,"domain","example.com")
        second=self.api.node_create({"target_id":self.target_id,"type":"host","value":"10.0.0.5"})
        self.assertEqual((first["entity"]["type"],second["entity"]["type"]),("domain","host"))
        with self.assertRaises(ValueError):self.api.node_create({"target_id":self.target_id,"type":"text","value":"x","nope":1})
    def test_typed_node_goes_through_the_policy_and_can_be_held(self):
        self.node("domain","example.com")
        made=self.node("email","someone@gmail.com")
        self.assertEqual((made["entity"],made["held"],made["held_reasons"]),(None,True,{"personal":1}))
        self.assertEqual(self.api.held_list(self.target_id)["counts"]["total"],1)
        self.assertNotIn("email",[item["type"] for item in self.entities()])
    def test_fields_and_link_in_one_call(self):
        person=self.node("person","Jane Example",fields={"job_title":"CTO"})["entity"]
        self.assertEqual(person["fields"]["job_title"],"CTO")
        self.assertIn("Work emails",person["missing"])
        account=self.node("account","https://github.com/jane",link={"to_ref":person["ref"],"relation":"has_account"})
        self.assertEqual((account["entity"]["handle"],account["link"]["from"],account["link"]["to"],account["link"]["relation"]),("@jane",person["ref"],account["entity"]["ref"],"has_account"))
        email=self.node("email","jane@example.com",link={"to_ref":person["ref"],"relation":"has_email"})
        self.assertTrue(email["entity"]["ref"].startswith("val:employees.work_emails:"))
        self.assertEqual((email["link"]["origin"],email["link"]["relation"]),("structural","has_email"))
        note=self.node("text","met at the conference",link={"to_ref":person["ref"],"relation":"mentions"})
        self.assertEqual((note["link"]["from"],note["link"]["to"]),(note["entity"]["ref"],person["ref"]))
        forward=self.node("host","10.0.0.9",link={"to_ref":person["ref"],"relation":"registered_to","reversed":False})
        self.assertEqual((forward["link"]["from"],forward["link"]["to"]),(person["ref"],forward["entity"]["ref"]))
        backward=self.node("host","10.0.0.10",link={"to_ref":person["ref"],"relation":"registered_to","reversed":True})
        self.assertEqual((backward["link"]["from"],backward["link"]["to"]),(backward["entity"]["ref"],person["ref"]))
    def test_bad_input_is_refused(self):
        for payload in ({"type":"organization","value":"Other Corp"},{"type":"host","value":""},{"type":"email","value":"not an email"},{"type":"person","value":"A","fields":{"nope":"x"}},{"type":"person","value":"A","fields":{"password":"x"}},{"type":"text","value":"x","link":{"to_ref":"rec:employees:r_000000000000","relation":"mentions"}},{"type":"text","value":"x","link":{"to_ref":"tgt:"+self.target_id,"relation":"nope"}},{"type":"text","value":"x"*2001}):
            with self.assertRaises(ValueError,msg=str(payload)[:60]):self.api.node_create(dict(payload,target_id=self.target_id))
        self.assertEqual([item["type"] for item in self.entities()],["organization"])
    def test_a_secret_goes_to_loot_and_never_into_the_graph(self):
        made=self.node("text",AWS_KEY)
        self.assertEqual((made["entity"],made["secret"]["count"],len(made["secret"]["loot_ids"])),(None,1,1))
        mixed=self.node("text","key "+AWS_KEY+" found in the repo")
        self.assertEqual(mixed["entity"]["fields"]["text"],"key [redacted] found in the repo")
        typed=self.node("username",AWS_KEY)
        self.assertIsNone(typed["entity"])
        self.assertNotIn(AWS_KEY,repr(self.api.view(self.target_id)))
        self.assertNotIn(AWS_KEY,repr(self.api.target_graph(self.target_id)))
        stored=loot_service.list_loot(self.workspace_id,self.target_id,reveal=True)
        self.assertEqual([item["secret"] for item in stored],[AWS_KEY])
        with self.assertRaises(ValueError):self.node("text","x"*2000+" "+AWS_KEY[:-1]+"Z")
        with self.assertRaises(ValueError):self.node("host","h"*300+" "+AWS_KEY[:-1]+"Y")
        self.assertEqual(len(loot_service.list_loot(self.workspace_id,self.target_id)),1)
        token="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        bearer=self.node("text","Authorization: Bearer "+token)
        self.assertEqual((bearer["entity"]["fields"]["text"],bearer["secret"]["labels"]),("Authorization: Bearer [redacted]",["JSON Web Token"]))
        self.assertEqual(sorted(item["kind"] for item in loot_service.list_loot(self.workspace_id,self.target_id)),["key","token"])
    def test_delete_removes_a_text_node_and_its_links(self):
        note=self.node("text","loose note",link={"to_ref":"tgt:"+self.target_id,"relation":"related_to"})
        self.assertEqual(len(self.api.entity(self.target_id,note["entity"]["ref"])["links"]),1)
        self.assertEqual(self.api.delete(self.target_id,[note["entity"]["ref"]])["deleted"],1)
        self.assertNotIn("text",[item["type"] for item in self.entities()])
        with model.connection() as con:self.assertEqual(con.execute("SELECT COUNT(*) FROM OsintLinks").fetchone()[0],0)
class AiSideTests(StudioCase):
    def test_ai_read_tools_never_see_notes_or_the_studio_fields(self):
        from Cores.Bridge import mcp_osint_tools
        from Cores.Services.osint import graph,merged,view
        person=self.node("person","Jane Example")["entity"]["ref"]
        self.node("account","https://github.com/janesecret",link={"to_ref":person,"relation":"has_account"})
        note=self.node("text","Jane Private lives at 12 Example Road #private")["entity"]["ref"]
        row=self.row()
        plain=view.view(self.workspace_id,row)
        self.assertNotIn("text",[entity["type"] for entity in plain["entities"]])
        for entity in plain["entities"]:
            for key in ("handle","tags","completeness","missing","thumbnail","to_sort"):self.assertNotIn(key,entity)
        with self.assertRaises(ValueError):view.entity(self.workspace_id,row,note)
        for nodes in (graph.graph(self.workspace_id,row)["nodes"],merged.target_graph(self.workspace_id,row)["nodes"]):
            self.assertNotIn(note,[node["id"] for node in nodes])
            for node in nodes:self.assertNotIn("handle",node)
        with mock.patch.object(mcp_osint_tools._osint_ai,"audit_read",lambda *args,**kwargs:None):
            shown=repr(mcp_osint_tools.entities_result(self.target_id))+repr(mcp_osint_tools.graph_result(self.target_id))
        self.assertNotIn("Example Road",shown)
        self.assertNotIn("@janesecret",shown)
        self.assertIn(note,[entity["ref"] for entity in self.entities()])
class GateTests(StudioCase):
    authorized=False
    def test_writes_need_an_authorization(self):
        for call in (lambda:self.node("text","note"),lambda:self.node("host","10.0.0.5"),lambda:self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(photo()),"name":"photo.jpg"})):
            with self.assertRaises(ValueError) as caught:call()
            self.assertEqual(str(caught.exception),policy.AUTH_MESSAGES["not_authorized"])
        self.assertEqual([item["type"] for item in self.entities()],["organization"])
        self.assertEqual(evidence_service.list_evidence(),[])
    def test_writes_are_refused_while_locked(self):
        with mock.patch.object(common_db,"is_locked",lambda:True):
            with self.assertRaises(ValueError) as caught:self.node("text","note")
        self.assertEqual(str(caught.exception),model.LOCKED_MESSAGE)
    def test_unknown_target_is_refused(self):
        for call in (lambda:self.api.suggestions({"target_id":"nope"}),lambda:self.api.summary({"target_id":"nope"}),lambda:self.api.node_create({"target_id":"nope","type":"text","value":"x"})):
            with self.assertRaises(ValueError):call()
class RelationTests(StudioCase):
    def test_relations_for_orders_by_fit(self):
        found=self.api.relations_for({"from_type":"person","to_type":"account"})
        self.assertEqual((found["suggested"],found["relations"][0]["key"],found["relations"][0]["fit"]),("has_account","has_account",True))
        self.assertEqual({item["key"] for item in found["relations"]},set(model.RELATIONS))
        for item in found["relations"]:self.assertEqual(set(item),{"key","label","fit","reverse","symmetric"})
        back=self.api.relations_for("account","person")
        self.assertEqual((back["suggested"],back["relations"][0]["reverse"]),("has_account",True))
        self.assertEqual(self.api.relations_for("host","host")["suggested"],"same_as")
        self.assertEqual(self.api.relations_for("domain","host")["suggested"],"resolves_to")
        self.assertEqual(self.api.relations_for("text","person")["suggested"],"mentions")
        with self.assertRaises(ValueError):self.api.relations_for("person","nope")
    def test_linked_types(self):
        self.assertEqual([item["key"] for item in self.api.linked_types({"type":"person"})["types"]],["account","email","phone","image","username","text"])
        domain=self.api.linked_types("domain")["types"]
        self.assertEqual([(item["key"],item["label"]) for item in domain][:3],[("host","Host"),("email","Email"),("domain","Subdomain")])
        self.assertEqual([item["key"] for item in self.api.linked_types("organization")["types"]][:3],["person","domain","account"])
        for name in model.NODE_TYPES:
            for item in self.api.linked_types(name)["types"]:self.assertIn(item["key"],model.CREATE_TYPES)
    def test_detect_call(self):
        match=self.api.detect({"value":"192.168.1.40"})["matches"][0]
        self.assertEqual((match["type"],match["confidence"],match["normalized"]),("host","sure","192.168.1.40"))
        self.assertEqual(self.api.detect("nothing here")["matches"],[])
    def test_meta_names_the_new_types(self):
        meta=self.api.meta()
        self.assertEqual((meta["studio"],"text" in meta["node_types"],"text" in meta["entity_types"],meta["settings"]["apply_sure_suggestions"]),(True,True,False,False))
class ImageTests(StudioCase):
    def test_image_becomes_an_entity_with_a_thumbnail_and_no_gps(self):
        made=self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(photo()),"name":"photo.jpg"})
        entity=made["entity"]
        self.assertEqual((made["ok"],made["held"],entity["type"],entity["label"],entity["thumbnail"],made["gps"]),(True,False,"image","photo.jpg",True,{"found":True,"kept":False,"held":1}))
        thumb=decoded(made["thumbnail"])
        self.assertLessEqual(max(thumb.size),256)
        self.assertEqual(dict(thumb.getexif()),{})
        self.assertEqual(self.api.thumbnail({"ref":entity["ref"]})["data_uri"],made["thumbnail"])
        stored=decoded(evidence_service.asset_data_url(made["evidence_uid"]))
        self.assertEqual(dict(stored.getexif().get_ifd(GPS_TAG)),{})
        self.assertEqual(stored.getexif().get(271),"Canon")
        self.assertNotIn("25.2083",repr(self.api.entity(self.target_id,entity["ref"])))
        held=self.api.held_list(self.target_id)["items"]
        self.assertEqual([(item["kind"],item["reason"]) for item in held],[("gps","personal")])
        self.assertEqual(entity["fields"]["evidence_uid"],made["evidence_uid"])
    def test_keep_gps_keeps_the_position(self):
        with mock.patch.object(model,"settings",lambda:dict(model.SETTINGS_DEFAULTS,keep_gps=True)):
            made=self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(photo()),"name":"site.jpg"})
        self.assertEqual(made["gps"],{"found":True,"kept":True,"held":0})
        self.assertIn("25.208333, 55.266667",repr(self.api.entity(self.target_id,made["entity"]["ref"])["entity"]["fields"]))
        self.assertNotEqual(dict(decoded(evidence_service.asset_data_url(made["evidence_uid"])).getexif().get_ifd(GPS_TAG)),{})
        self.assertEqual(dict(decoded(made["thumbnail"]).getexif()),{})
    def test_attach_to_an_entity_links_it_and_gives_it_the_thumbnail(self):
        person=self.node("person","Jane Example")["entity"]["ref"]
        made=self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(photo(False)),"name":"jane.jpg","ref":person})
        self.assertEqual((made["attached_to"],made["link"]["from"],made["link"]["to"],made["link"]["relation"],made["held"]),(person,person,made["entity"]["ref"],"appears_in",False))
        bitmap=io.BytesIO();Image.new("RGB",(40,30),(1,2,3)).save(bitmap,format="BMP")
        self.assertEqual(self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(bitmap.getvalue(),"shot.bmp"),"name":"shot.bmp"})["entity"]["type"],"image")
        self.assertTrue(self.api.thumbnail({"ref":person,"target_id":self.target_id})["data_uri"].startswith("data:image/jpeg;base64,"))
        self.assertTrue([item for item in self.entities() if item["ref"]==person][0]["thumbnail"])
        again=self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(photo(False)),"name":"jane.jpg"})
        self.assertEqual(again["entity"]["label"],"jane.jpg (2)")
    def test_thumbnail_of_nothing_is_empty(self):
        self.assertEqual(self.api.thumbnail({"ref":"rec:documents:r_000000000000"}),{"data_uri":""})
        with self.assertRaises(ValueError):self.api.thumbnail({"ref":"../x"})
    def test_only_staged_images_are_taken(self):
        with self.assertRaises(ValueError):self.api.image_attach({"target_id":self.target_id,"staged_id":__file__,"name":"x.jpg"})
        with self.assertRaises(ValueError):self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(b"not an image","x.jpg"),"name":"x.jpg"})
        self.assertEqual(evidence_service.list_evidence(),[])
class SuggestionTests(StudioCase):
    def items(self):return self.api.suggestions({"target_id":self.target_id})["items"]
    def test_sure_text_node_gets_a_retype_suggestion(self):
        made=self.node("text","192.168.1.40")
        item=made["suggestions"][0]
        self.assertEqual(set(item)>= {"id","ref","kind","text","confidence","proposed"},True)
        self.assertEqual((item["kind"],item["confidence"],item["ref"],item["proposed"]["type"],item["text"]),("retype","sure",made["entity"]["ref"],"host","192.168.1.40 looks like an IPv4 address in a private range (RFC 1918). Make it a Host?"))
        self.assertEqual(self.items(),[item])
        self.assertEqual(self.api.view(self.target_id)["review"]["suggestions"],1)
    def test_a_handle_becomes_a_username_without_the_at_sign(self):
        made=self.node("text","@j_doe")
        self.assertEqual((made["entity"]["handle"],made["suggestions"][0]["text"]),("@j_doe","@j_doe looks like a handle. Make it a Username?"))
        done=self.api.suggestion_decide(made["suggestions"][0]["id"],"accept")
        self.assertEqual((done["entity"]["type"],done["entity"]["label"],done["entity"]["handle"]),("username","j_doe","@j_doe"))
    def test_unsure_text_gets_no_suggestion(self):
        for value in ("call the help desk","0501234567","report.pdf"):self.node("text",value)
        self.assertEqual(self.items(),[])
    def test_accept_retype_moves_links_and_position_and_is_audited(self):
        made=self.node("text","192.168.1.40",position={"x":5,"y":6},link={"to_ref":"tgt:"+self.target_id,"relation":"related_to"})
        self.events.clear()
        done=self.api.suggestion_decide({"id":made["suggestions"][0]["id"],"action":"accept"})
        host=done["entity"]
        self.assertEqual((done["status"],done["held"],host["type"],host["label"],host["to_sort"]),("accepted",False,"host","192.168.1.40",False))
        self.assertEqual([item["type"] for item in self.entities()],["organization","host"])
        links=self.api.entity(self.target_id,host["ref"])["links"]
        self.assertEqual([(link["relation"],link["origin"]) for link in links],[("related_to","stored")])
        self.assertEqual(self.api.layout_get(self.target_id)["pins"],{host["ref"]:[5.0,6.0]})
        self.assertIn("osint_import",[event for event,_fields in self.events])
        self.assertIn(("osint_review",{"action":"accept","profile":self.target_id,"kept":1,"skipped":0}),self.events)
        self.assertEqual(self.items(),[])
        with self.assertRaises(ValueError):self.api.suggestion_decide({"id":made["suggestions"][0]["id"],"action":"accept"})
    def test_accept_goes_through_the_policy_and_can_be_held(self):
        self.node("domain","example.com")
        made=self.node("text","someone@gmail.com")
        self.assertIn("s***@gmail.com",made["suggestions"][0]["masked_text"])
        done=self.api.suggestion_decide(made["suggestions"][0]["id"],"accept")
        self.assertEqual((done["held"],done["entity"]),(True,None))
        self.assertEqual(self.api.held_list(self.target_id)["counts"]["by_reason"],{"personal":1})
        self.assertNotIn("email",[item["type"] for item in self.entities()])
    def test_accept_needs_an_authorization(self):
        made=self.node("text","10.1.1.1")
        policy.authorize(self.workspace_id,self.target_id,"","","")
        with self.assertRaises(ValueError) as caught:self.api.suggestion_decide({"id":made["suggestions"][0]["id"],"action":"accept"})
        self.assertEqual(str(caught.exception),policy.AUTH_MESSAGES["not_authorized"])
        self.assertEqual(len(self.items()),1)
    def test_dismiss_is_remembered(self):
        made=self.node("text","192.168.1.40")
        done=self.api.suggestion_decide({"id":made["suggestions"][0]["id"],"action":"dismiss"})
        self.assertEqual(done["status"],"dismissed")
        self.assertEqual(self.items(),[])
        self.assertEqual(self.items(),[])
        self.assertEqual([item["type"] for item in self.entities()],["organization","text"])
        self.assertIn(("osint_review",{"action":"skip","profile":self.target_id,"kept":0,"skipped":1}),self.events)
    def test_text_matching_an_entity_offers_a_merge(self):
        host=self.node("host","10.0.0.5",fields={"hostnames":["web01.example.com"]})["entity"]
        made=self.node("text","web01.example.com",link={"to_ref":"tgt:"+self.target_id,"relation":"related_to"})
        item=made["suggestions"][0]
        self.assertEqual((item["kind"],item["proposed"]["into_ref"],item["text"]),("merge",host["ref"],"This matches host 10.0.0.5. Merge the note into it?"))
        done=self.api.suggestion_decide(item["id"],"accept")
        self.assertEqual(done["entity"]["ref"],host["ref"])
        self.assertNotIn("text",[entity["type"] for entity in self.entities()])
        self.assertEqual(len([link for link in self.api.entity(self.target_id,host["ref"])["links"] if link["origin"]=="stored"]),1)
    def test_text_mentioning_an_entity_offers_a_link(self):
        host=self.node("host","10.0.0.5")["entity"]
        made=self.node("text","the admin panel on 10.0.0.5 looks old")
        item=made["suggestions"][0]
        self.assertEqual((item["kind"],item["proposed"],item["text"]),("link",{"to_ref":host["ref"],"relation":"mentions","type":"host"},"This note mentions host 10.0.0.5. Link them?"))
        done=self.api.suggestion_decide(item["id"],"accept")
        self.assertEqual((done["link"]["from"],done["link"]["to"],done["link"]["relation"]),(made["entity"]["ref"],host["ref"],"mentions"))
        self.assertEqual(self.items(),[])
    def test_unchecked_item_of_the_wrong_type_offers_a_retype(self):
        from Cores.Services.profiles import ingest
        self.node("domain","example.com")
        ingest.commit(self.store(),self.target_id,{"source":"theharvester","format":"theharvester","label":"harvest","records":{"identity":[{"match":{"account_name":"jane@example.com"},"fields":{"account_name":"jane@example.com"}}]}})
        found=[item for item in self.entities() if item["type"]=="username"]
        self.assertEqual([(item["label"],item["review"]) for item in found],[("jane@example.com",True)])
        self.assertEqual(self.api.view(self.target_id)["review"]["suggestions"],1)
        item=self.items()[0]
        self.assertEqual((item["kind"],item["ref"],item["proposed"]["type"],item["proposed"]["from_type"]),("retype",found[0]["ref"],"email","username"))
        self.assertIn("is filed as a username but looks like an email address at example.com. Make it an Email?",item["text"])
        self.assertNotIn("jane@example.com",item["masked_text"])
        done=self.api.suggestion_decide(item["id"],"accept")
        self.assertEqual((done["entity"]["type"],done["entity"]["label"]),("email","jane@example.com"))
        self.assertEqual(sorted(entity["type"] for entity in self.entities()),["domain","email","organization"])
    def test_apply_sure_suggestions_setting(self):
        self.assertEqual(self.api.settings_get()["settings"]["apply_sure_suggestions"],False)
        saved=self.api.settings_save({"apply_sure_suggestions":True})
        self.assertEqual((saved["settings"]["apply_sure_suggestions"],saved["settings"]["held_days"]),(True,14))
        with self.assertRaises(ValueError):self.api.settings_save({"apply_sure_suggestions":"yes"})
        made=self.node("text","192.168.1.40")
        self.assertEqual((made["entity"]["type"],made["entity"]["to_sort"],len(made["applied"])),("host",False,1))
        self.assertEqual([item["type"] for item in self.entities()],["organization","host"])
        plain=self.node("text","just a thought")
        self.assertEqual((plain["entity"]["type"],plain["applied"]),("text",[]))
        self.api.settings_save({"apply_sure_suggestions":False,"held_days":20})
        self.assertEqual((self.api.settings_get()["settings"]["apply_sure_suggestions"],self.api.settings_get()["settings"]["held_days"]),(False,20))
class SummaryTests(StudioCase):
    def test_summary_counts_and_completeness(self):
        self.node("person","Jane Example",fields={"job_title":"CTO"})
        self.node("host","10.0.0.5")
        self.node("text","192.168.1.40")
        self.node("text","loose thought")
        found=self.api.summary({"target_id":self.target_id})
        self.assertEqual((found["total"],found["counts"],found["to_sort"],found["suggestions"],found["held"],found["unchecked"]),(4,{"person":1,"host":1,"text":2},2,1,0,0))
        self.assertEqual(found["completeness"]["by_type"],{"person":38,"host":43})
        self.assertEqual(found["completeness"]["overall"],40)
        self.assertEqual([(item["type"],item["completeness"]) for item in found["least_complete"]],[("person",38),("host",43)])
        self.assertIn({"type":"host","label":"Operating system","count":1},found["missing_top"])
        self.assertEqual((found["writable"],found["settings"]),(True,{"apply_sure_suggestions":False}))
    def test_completeness_grows_with_the_key_fields(self):
        bare=self.node("domain","example.com")["entity"]
        self.assertEqual((bare["completeness"],bare["missing"][:2],bare["missing"][-1]),(25,["Registrar","Expiry date"],"Confidence"))
        from Cores.Services.profiles import ingest
        ingest.commit(self.store(),self.target_id,{"source":"manual","records":{"domains":[{"match":{"domain_name":"example.com"},"fields":{"registrar":"Example Registrar","expiry_date":"2027-01-01","registration_date":"2020-01-01","name_servers":["ns1.example.com"],"mail_providers":["Example Mail"]}}]}})
        full=[item for item in self.entities() if item["type"]=="domain"][0]
        self.assertEqual((full["completeness"],full["missing"]),(88,["Confidence"]))
        self.api.set_confidence(self.target_id,[full["ref"]],"high")
        full=[item for item in self.entities() if item["type"]=="domain"][0]
        self.assertEqual((full["completeness"],full["missing"]),(100,[]))
    def test_missing_names_the_owner_of_loose_contact_data(self):
        person=self.node("person","Jane Example")["entity"]["ref"]
        owned=self.node("email","jane@example.com",link={"to_ref":person,"relation":"has_email"})["entity"]
        loose=self.node("username","jdoe")["entity"]
        self.assertNotIn("Owner",owned["missing"])
        self.assertIn("Owner",loose["missing"])
        self.api.link_add(self.target_id,person,loose["ref"],"uses_username")
        again=[item for item in self.entities() if item["ref"]==loose["ref"]][0]
        self.assertNotIn("Owner",again["missing"])
        self.assertGreater(again["completeness"],loose["completeness"])
    def test_erase_removes_the_studio_rows(self):
        self.node("text","192.168.1.40")
        self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(photo(False)),"name":"a.jpg"})
        erase.erase(self.store(),self.target_id,"Example Corp")
        with model.connection() as con:
            for table in model.STUDIO_TABLES:self.assertEqual(con.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0,table)
    def test_studio_rows_travel_with_a_deleted_target(self):
        from Cores.Services.osint import target_rows
        note=self.node("text","loose note",link={"to_ref":"tgt:"+self.target_id,"relation":"related_to"})["entity"]["ref"]
        image=self.api.image_attach({"target_id":self.target_id,"staged_id":self.stage(photo(False)),"name":"a.jpg"})
        taken=target_rows.take(self.workspace_id,self.target_id)
        import json
        json.dumps(taken)
        with model.connection() as con:
            for table in model.STUDIO_TABLES:self.assertEqual(con.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0,table)
        self.assertGreaterEqual(target_rows.put_back(self.workspace_id,self.target_id,taken),3)
        self.assertEqual(self.api.thumbnail({"ref":image["entity"]["ref"]})["data_uri"],image["thumbnail"])
        self.assertEqual([link["relation"] for link in self.api.entity(self.target_id,note)["links"]],["related_to"])
if __name__=="__main__":unittest.main()
