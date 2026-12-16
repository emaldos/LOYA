import json,unittest
from _osint_fixture import OsintCase,future,values_of
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services import security_service
from Cores.Services.osint import model
from Cores.Services.profiles import ingest
VIEW_KEYS={"target","notice_acknowledged","authorization","scope","counts","total","entities","links","review","writable","truncated","settings"}
ENTITY_KEYS={"ref","import_id","type","label","section","path","fields","key","loot","sources","confidence","first_seen","last_seen","review","completeness","missing","thumbnail","handle","tags","to_sort"}
class ApiTests(OsintCase):
    def setUp(self):
        super().setUp()
        self.api=OsintAPI()
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"online.domains":["example.com"]}})
    def harvest(self):
        return ingest.commit(self.store(),self.target_id,{"source":"theharvester","format":"theharvester","label":"theHarvester example.com","fields":{"company.business_emails":["info@example.com","someone@gmail.com"]},"records":{"employees":[{"match":{"work_emails":"jane@example.com"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"],"job_title":"IT Manager"}}]}})
    def ref(self,type_name,label):
        return next(entity["ref"] for entity in self.api.view(self.target_id)["entities"] if entity["type"]==type_name and entity["label"]==label)
    def test_view_shape(self):
        self.harvest()
        found=self.api.view(self.target_id)
        self.assertEqual(VIEW_KEYS,set(found))
        self.assertEqual(ENTITY_KEYS,set(found["entities"][0]))
        self.assertEqual({"id","name","kind","revision"},set(found["target"]))
        self.assertEqual(("authorized",True),(found["authorization"]["state"],found["writable"]))
        self.assertEqual(1,found["review"]["held"])
        self.assertGreaterEqual(found["review"]["unchecked"],2)
        self.assertEqual(1,found["counts"]["person"])
        self.assertEqual({"id","from","to","relation","origin","confidence"},set(found["links"][0])-{"rule"})
        people=self.api.view(self.target_id,{"types":["person"]})
        self.assertEqual(["person"],[entity["type"] for entity in people["entities"]])
        self.assertEqual(1,len(self.api.view(self.target_id,{"query":"it manager"})["entities"]))
        self.assertEqual([],self.api.view(self.target_id,{"sources":["sherlock"]})["entities"])
        for bad in ({"types":["planet"]},{"colour":"red"},{"review":"yes"},{"limit":"many"},{"seen_after":"soon"}):
            with self.assertRaises(ValueError):self.api.view(self.target_id,bad)
        for bad in ("","../x",None,"a b"):
            with self.assertRaises(ValueError):self.api.view(bad)
    def test_entity_and_timeline(self):
        self.harvest()
        person=self.ref("person","Jane Example")
        detail=self.api.entity(self.target_id,person)
        self.assertEqual({"entity","links","history","imports","loot"},set(detail))
        self.assertIn("works_for",{link["relation"] for link in detail["links"]})
        self.assertEqual(["theharvester"],[item["source"] for item in detail["imports"]])
        self.assertTrue(detail["history"])
        with self.assertRaises(ValueError):self.api.entity(self.target_id,"rec:employees:r_000000000000")
        timeline=self.api.timeline(self.target_id)
        kinds={item["kind"] for item in timeline["items"]}
        self.assertEqual({"import","change"},kinds)
        only=self.api.timeline(self.target_id,"","",["person"])
        self.assertTrue(only["items"]);self.assertTrue(all(item["type"]=="person" if item["kind"]=="change" else "person" in item["types"] for item in only["items"]))
        with self.assertRaises(ValueError):self.api.timeline(self.target_id,"","",["planet"])
    def test_links_confidence_and_merge(self):
        self.harvest()
        ingest.commit(self.store(),self.target_id,{"source":"manual","records":{"employees":[{"match":{"full_name":"J. Example"},"fields":{"full_name":"J. Example","work_phones":["+1 555 0100"],"job_title":"Manager"}}]}})
        keep=self.ref("person","Jane Example");drop=self.ref("person","J. Example")
        link=self.api.link_add(self.target_id,drop,self.ref("domain","example.com"),"related_to","high","seen on site")
        self.assertEqual(("stored","high"),(link["origin"],link["confidence"]))
        with self.assertRaises(ValueError):self.api.link_add(self.target_id,keep,"rec:employees:r_000000000000","related_to")
        with self.assertRaises(ValueError):self.api.link_add(self.target_id,keep,drop,"knows")
        with self.assertRaises(ValueError):self.api.link_add(self.target_id,keep,drop,"same_as","sure")
        changed=self.api.set_confidence(self.target_id,[keep,"rec:employees:r_000000000000"],"confirmed")
        self.assertEqual({"changed":1,"missing":1},changed)
        result=self.api.merge(self.target_id,keep,drop)
        self.assertEqual((keep,drop),(result["kept"],result["dropped"]))
        employees=self.records("employees")
        self.assertEqual(1,len(employees))
        self.assertEqual(["+1 555 0100"],values_of(employees[0]["fields"]["work_phones"]))
        self.assertEqual("IT Manager",employees[0]["fields"]["job_title"]["value"])
        self.assertEqual("confirmed",employees[0]["confidence"])
        moved=[item for item in self.api.view(self.target_id)["links"] if item["origin"]=="stored"]
        self.assertEqual(keep,moved[0]["from"] if moved[0]["from"].startswith("rec:employees") else moved[0]["to"])
        self.assertTrue(self.api.link_remove(self.target_id,moved[0]["id"])["removed"])
        with self.assertRaises(ValueError):self.api.merge(self.target_id,keep,self.ref("domain","example.com"))
        with self.assertRaises(ValueError):self.api.link_remove(self.target_id,"x")
    def test_review_keep_and_skip(self):
        self.harvest()
        listed=self.api.held_list(self.target_id)
        self.assertEqual(1,listed["counts"]["total"])
        item=listed["items"][0]
        with self.assertRaises(ValueError):self.api.review_decide(self.target_id,[item["id"]],"keep")
        with self.assertRaises(ValueError):self.api.review_decide(self.target_id,[item["id"]],"keep","because")
        with self.assertRaises(ValueError):self.api.review_decide(self.target_id,[item["id"]],"burn")
        done=self.api.review_decide(self.target_id,[item["id"]],"keep","client_confirmed")
        self.assertEqual(1,done["kept"])
        self.assertIn("someone@gmail.com",values_of(self.profile()["fields"]["company.business_emails"]))
        stored=next(entry for entry in self.profile()["fields"]["company.business_emails"] if entry["value"]=="someone@gmail.com")
        self.assertNotIn("unchecked",stored)
        unchecked=[entity["ref"] for entity in self.api.view(self.target_id,{"review":True})["entities"]]
        self.assertTrue(unchecked)
        person=self.ref("person","Jane Example")
        self.assertEqual(1,self.api.review_decide(self.target_id,[person],"keep")["kept"])
        email=self.ref("email","info@example.com")
        self.assertEqual(1,self.api.review_decide(self.target_id,[email],"skip")["skipped"])
        self.assertNotIn("info@example.com",values_of(self.profile()["fields"]["company.business_emails"]))
        events=[event for event in security_service.list_audit_events(200) if str(event.get("event","")).startswith("osint_")]
        self.assertTrue(events)
        text=json.dumps(events)
        for secret in ("gmail","jane","Example","info@"):self.assertNotIn(secret,text)
    def test_quick_add_and_extract(self):
        preview=self.api.quick_add(self.target_id,'person "Jane Example" has_email email "jane@example.com"',True)
        self.assertFalse(preview["saved"])
        self.assertEqual([],self.records("employees"))
        saved=self.api.quick_add(self.target_id,'person "Jane Example" has_email email "jane@example.com"')
        self.assertTrue(saved["saved"])
        employee=self.records("employees")[0]
        self.assertEqual(["jane@example.com"],values_of(employee["fields"]["work_emails"]))
        self.assertNotIn("unchecked",employee)
        linked=self.api.quick_add(self.target_id,'domain "example.com" resolves_to host "192.0.2.10"')
        self.assertEqual("resolves_to",linked["link"]["relation"])
        held_mail=self.api.quick_add(self.target_id,'email "x@gmail.com"')
        self.assertEqual(1,held_mail["osint"]["held"])
        for bad in ("","planet x",'person "unclosed','person "A" knows person "B"',"x"*600):
            with self.assertRaises(ValueError):self.api.quick_add(self.target_id,bad)
        found=self.api.extract("Mail jane@example.com and bob@gmail.com about vpn.example.com 192.0.2.7")
        self.assertEqual({"email":2,"domain":1,"host":1},found["counts"])
        self.assertTrue(next(item for item in found["items"] if item["value"]=="bob@gmail.com")["personal"])
        with self.assertRaises(ValueError):self.api.extract(None)
    def test_export_csv_is_masked_by_default(self):
        self.harvest()
        masked=self.api.export_csv(self.target_id)
        self.assertEqual("masked",masked["mode"])
        self.assertNotIn("jane@example.com",masked["text"]);self.assertNotIn("Jane Example",masked["text"])
        self.assertIn("j***@example.com",masked["text"]);self.assertIn("J. E.",masked["text"])
        full=self.api.export_csv(self.target_id,"full")
        self.assertIn("jane@example.com",full["text"])
        self.assertTrue(full["filename"].endswith("_full.csv"))
        with self.assertRaises(ValueError):self.api.export_csv(self.target_id,"raw")
    def test_authorize_erase_meta_overview(self):
        state=self.api.authorize(self.target_id,self.project["uid"],"SOW-2",future(20))
        self.assertEqual("SOW-2",state["reference"])
        self.assertEqual("authorized",self.api.authorization(self.target_id)["state"])
        self.harvest()
        with self.assertRaises(ValueError):self.api.erase(self.target_id,"wrong")
        result=self.api.erase(self.target_id,"Example Corp")
        self.assertGreaterEqual(result["counts"]["records"],1)
        self.assertEqual(0,self.api.view(self.target_id)["counts"].get("person",0))
        meta=self.api.meta()
        self.assertEqual(len(model.RELATIONS),len(meta["relations"]))
        overview=self.api.overview()
        self.assertEqual([self.target_id],[item["target_id"] for item in overview["items"]])
class EncryptionOffTests(OsintCase):
    encrypted=False
    authorized=False
    def test_encryption_off_needs_only_an_authorization(self):
        api=OsintAPI()
        found=api.view(self.target_id)
        self.assertEqual((False,"not_authorized"),(found["writable"],found["authorization"]["state"]))
        self.assertNotIn("encryption",found)
        for call in (lambda:api.quick_add(self.target_id,'domain "example.com"'),lambda:api.link_add(self.target_id,"tgt:"+self.target_id,"loot:1","related_to")):
            with self.assertRaises(ValueError) as error:call()
            self.assertIn("No authorization recorded",str(error.exception))
        self.assertTrue(api.quick_add(self.target_id,'domain "example.com"',True)["parsed"])
        from Cores.Services.osint import policy
        policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW-2026-014",future(30))
        self.assertTrue(api.view(self.target_id)["writable"])
        self.assertTrue(api.quick_add(self.target_id,'domain "example.com"')["saved"])
        self.assertIn("example.com",[entity["label"] for entity in api.view(self.target_id)["entities"]])
        self.assertNotIn("encryption",api.overview())
        self.assertNotIn("encryption",api.settings_get())
if __name__=="__main__":unittest.main()
