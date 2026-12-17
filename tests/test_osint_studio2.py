import os,re,unittest
from unittest import mock
from _osint_fixture import OsintCase
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services import report_pdf_native,security_service,targets_service
from Cores.Services.osint import actions,demo,graph_export,layers,links,merged,model,policy
class Studio2Case(OsintCase):
    def setUp(self):
        super().setUp()
        self.events=[]
        real=security_service.log_osint_event
        def record(event,success=True,**fields):
            self.events.append((event,dict(fields)))
            return real(event,success,**fields)
        self.audit=mock.patch.object(security_service,"log_osint_event",record)
        self.audit.start()
        self.api=OsintAPI()
    def tearDown(self):
        self.audit.stop()
        super().tearDown()
    def node(self,type_name,value):return self.api.node_create({"target_id":self.target_id,"type":type_name,"value":value})["entity"]["ref"]
    def graph(self,reveal=True):return merged.target_graph(self.workspace_id,self.row(),{"reveal":reveal},True)
class LayerTests(unittest.TestCase):
    def test_every_relation_has_a_layer_and_unknown_ones_go_to_other(self):
        for relation in model.RELATIONS:self.assertIn(layers.category(relation),layers.CATEGORIES)
        self.assertEqual([layers.category(name) for name in ("has_email","resolves_to","works_for","located_at","appears_in","related_to","made_up","",None)],["identity","infrastructure","organisation","location","evidence","other","other","other","other"])
        self.assertEqual(layers.category("runs_service"),"network")
    def test_counts_keep_the_layer_order_and_skip_empty_layers(self):
        found=layers.counts([{"relation":"appears_in"},{"relation":"has_email"},{"relation":"has_phone"},{"relation":"x"}])
        self.assertEqual([(row["id"],row["count"]) for row in found],[("identity",2),("evidence",1),("other",1)])
        self.assertTrue(all(row["label"] and row["hint"] for row in found))
class LinkTests(Studio2Case):
    def test_graph_edges_carry_the_layer_the_note_and_the_ai_mark(self):
        person=self.node("person","Jane Example");mail=self.node("email","jane@example.com");doc=self.node("document","Report.pdf")
        actions.link_add(self.store(),self.target_id,person,mail,"has_email","high","From the staff page")
        actions.link_add(self.store(),self.target_id,person,doc,"appears_in","low","Guess","ai")
        found=self.graph()
        stored={edge["relation"]:edge for edge in found["edges"] if edge["origin"]=="stored"}
        self.assertEqual((stored["has_email"]["category"],stored["has_email"]["note"],stored["has_email"].get("suggested")),("identity","From the staff page",None))
        self.assertEqual((stored["appears_in"]["category"],stored["appears_in"]["suggested"]),("evidence",True))
        self.assertTrue(all(edge.get("category") in layers.CATEGORIES for edge in found["edges"]))
        self.assertIn("identity",[row["id"] for row in found["layers"]])
    def test_the_explanation_of_a_link_can_be_set_and_cleared_and_is_audited(self):
        person=self.node("person","Jane Example");mail=self.node("email","jane@example.com")
        link=actions.link_add(self.store(),self.target_id,person,mail,"has_email")
        changed=self.api.link_note({"target_id":self.target_id,"link_id":link["id"],"note":"Seen in the signature of a public post"})
        self.assertEqual((changed["note"],changed["category"]),("Seen in the signature of a public post","identity"))
        self.assertEqual(self.api.link_note(self.target_id,link["id"],"")["note"],"")
        self.assertIn(("osint_link",{"action":"changed","profile":self.target_id,"relation":"has_email","count":1}),self.events)
        with self.assertRaises(ValueError):self.api.link_note(self.target_id,999999,"x")
    def test_an_ai_link_is_accepted_once(self):
        person=self.node("person","Jane Example");doc=self.node("document","Report.pdf")
        link=actions.link_add(self.store(),self.target_id,person,doc,"appears_in","low","Guess","ai")
        self.assertEqual(self.api.link_accept({"target_id":self.target_id,"link_id":link["id"]})["created_by"],"operator")
        self.assertNotIn("suggested",[key for edge in self.graph()["edges"] if edge.get("id")==link["id"] for key in edge])
        with self.assertRaises(ValueError):self.api.link_accept(self.target_id,link["id"])
    def test_notes_and_accepts_need_an_authorization_and_an_unlocked_database(self):
        person=self.node("person","Jane Example");mail=self.node("email","jane@example.com")
        link=actions.link_add(self.store(),self.target_id,person,mail,"has_email")
        with mock.patch.object(model._common_db,"is_locked",lambda:True):
            with self.assertRaises(ValueError):self.api.link_note(self.target_id,link["id"],"x")
        with model.connection() as con:policy.forget_authorization(self.workspace_id,self.target_id,con)
        with self.assertRaises(ValueError):self.api.link_note(self.target_id,link["id"],"x")
        with self.assertRaises(ValueError):self.api.link_accept(self.target_id,link["id"])
        self.assertEqual(links.get(self.workspace_id,self.target_id,link["id"])["note"],"")
    def test_located_at_is_a_relation_of_the_location_layer(self):
        place=self.node("text","HQ: 1 Example Street")
        root=actions._known_refs(self.store(),self.target_id)[1].root
        link=actions.link_add(self.store(),self.target_id,root,place,"located_at","high","Company register")
        self.assertEqual([edge["category"] for edge in self.graph()["edges"] if edge.get("id")==link["id"]],["location"])
class ExportTests(Studio2Case):
    def fill(self):
        self.person=self.node("person","Jane Example");self.mail=self.node("email","jane@example.com");self.domain=self.node("domain","example.com")
        actions.link_add(self.store(),self.target_id,self.person,self.mail,"has_email","high","Jane Example wrote from jane@example.com on the list")
        return self.store()
    def test_masked_by_default_names_emails_and_notes(self):
        data=graph_export.build(self.fill(),self.target_id,{})
        text=graph_export.html_document(data)
        self.assertTrue(data["masked"])
        self.assertNotIn("Jane Example",text);self.assertNotIn("jane@example.com",text)
        self.assertIn("example.com",text)
        self.assertNotIn("rec:employees",text)
        self.assertEqual(sorted(layer["id"] for layer in data["layers"])[0],"identity")
    def test_full_export_holds_the_values_and_is_audited_as_full(self):
        out=os.path.join(self.dir,"graph.html")
        result=graph_export.export_html(self.fill(),self.target_id,out,{"unmask":True})
        with open(out,"r",encoding="utf-8") as handle:text=handle.read()
        self.assertIn("Jane Example",text);self.assertIn("jane@example.com on the list",text)
        self.assertEqual((result["masked"],result["nodes"]>=4),(False,True))
        self.assertIn(("osint_export",{"mode":"full","format":"html","kind":"view","values":result["nodes"]}),self.events)
    def test_the_html_is_self_contained_and_loads_nothing(self):
        text=graph_export.html_document(graph_export.build(self.fill(),self.target_id,{}))
        self.assertIn("default-src 'none'",text)
        body=re.sub(r"data:[a-z/+-]+;base64,[A-Za-z0-9+/=]+","",text)
        self.assertEqual(re.findall(r"(?:src|href)\s*=\s*[\"'](?!#)[^\"']+",re.sub(r"<script>.*?</script>","",body,flags=re.S)),[])
        self.assertEqual([found for found in re.findall(r"https?://[^\s\"'<>)]+",body) if not found.startswith("http://www.w3.org/")],[])
        self.assertNotIn("@import",body);self.assertNotIn("url(http",body)
        self.assertIn("LoyaSans",text);self.assertIn("LoyaOsintPlanes",text);self.assertIn("loya-osint-data",text)
        self.assertEqual(text.count("</script>"),2)
    def test_hostile_text_cannot_leave_the_data_block(self):
        self.fill()
        actions.link_add(self.store(),self.target_id,self.person,self.domain,"related_to","low","</script><script>alert(1)</script><img src=x onerror=alert(2)>")
        data=graph_export.build(self.store(),self.target_id,{"unmask":True})
        text=graph_export.html_document(data)
        self.assertNotIn("<script>alert(1)",text);self.assertEqual(text.count("</script>"),2)
        printed=graph_export.print_document(data)
        self.assertNotIn("<script",printed);self.assertNotIn("<img src=x",printed);self.assertIn("&lt;img src=x",printed)
    def test_positions_are_validated_and_used(self):
        self.fill()
        data=graph_export.build(self.store(),self.target_id,{"positions":{self.person:[120.26,-40],self.mail:["a",1],"nope":[1,2],self.domain:[float("inf"),0]}})
        name=next(node["id"] for node in data["nodes"] if node["type"]=="person")
        self.assertEqual(data["positions"][name],[120.3,-40.0])
        self.assertEqual(len(data["positions"]),len(data["nodes"]))
        with self.assertRaises(ValueError):graph_export.build(self.store(),self.target_id,{"bad":1})
        with self.assertRaises(ValueError):graph_export.build(self.store(),self.target_id,{"theme":"pink"})
    def test_photos_only_when_asked_and_never_of_people_while_masked(self):
        from Cores.Services.osint import studio
        self.fill()
        studio.image_attach(self.store(),self.target_id,demo.avatar((40,90,160)),"face.png",self.person)
        studio.image_attach(self.store(),self.target_id,demo.avatar((160,90,40)),"building.png","")
        self.assertEqual(graph_export.build(self.store(),self.target_id,{})["photos"],0)
        masked=graph_export.build(self.store(),self.target_id,{"include_photos":True})
        self.assertEqual([node["text"] for node in masked["nodes"] if node.get("photo")],["building.png"])
        full=graph_export.build(self.store(),self.target_id,{"include_photos":True,"unmask":True})
        self.assertEqual(full["photos"],3)
    def test_the_print_page_has_a_graph_a_page_per_layer_the_tables_and_no_script(self):
        data=graph_export.build(self.fill(),self.target_id,{"theme":"light"})
        text=graph_export.print_document(data)
        self.assertEqual(text.count("<section class=\"page"),2+len(data["layers"]))
        self.assertEqual(text.count("<svg"),1+len(data["layers"]))
        self.assertNotIn("<script",text);self.assertNotIn("Jane Example",text)
        self.assertIn("<th>Explanation</th>",text);self.assertIn("Personal data is masked.",text)
    def test_the_pdf_goes_through_the_print_engine_and_is_audited(self):
        seen=[]
        def fake(jobs,timeout=90):
            seen.extend(jobs)
            for job in jobs:
                with open(job["pdf"],"wb") as handle:handle.write(b"%PDF-1.7\n"+b"0"*200)
        out=os.path.join(self.dir,"graph.pdf")
        with mock.patch.object(report_pdf_native,"engine",lambda:"chromium"),mock.patch.object(report_pdf_native,"print_jobs",fake):result=graph_export.export_pdf(self.fill(),self.target_id,out,{})
        with open(out,"rb") as handle:self.assertTrue(handle.read().startswith(b"%PDF"))
        self.assertEqual((len(seen),"<script" in seen[0]["html"],result["masked"]),(1,False,True))
        self.assertFalse(os.path.exists(seen[0]["file"]))
        self.assertIn(("osint_export",{"mode":"masked","format":"pdf","kind":"view","values":result["nodes"]}),self.events)
        with mock.patch.object(report_pdf_native,"engine",lambda:""):
            with self.assertRaises(ValueError):graph_export.export_pdf(self.store(),self.target_id,out,{})
    def test_exports_refuse_while_locked_and_the_bridge_asks_for_a_file(self):
        self.fill()
        with mock.patch.object(model._common_db,"is_locked",lambda:True):
            with self.assertRaises(ValueError):graph_export.export_html(self.store(),self.target_id,os.path.join(self.dir,"x.html"),{})
        with self.assertRaises(ValueError):self.api.export_html({"target_id":self.target_id})
        with self.assertRaises(ValueError):self.api.export_html({"target_id":self.target_id,"evil":1})
class DemoTests(Studio2Case):
    def test_the_demo_is_fictional_covers_every_layer_and_is_removed_in_one_call(self):
        self.assertFalse(self.api.demo_status()["exists"])
        made=self.api.demo_create()
        self.assertTrue(made["name"].startswith("Demo:"))
        self.assertTrue(25<=made["entities"]<=40,made)
        store=targets_service.Store()
        row=store.get_target(made["target_id"])
        found=merged.target_graph(store.profile_id,row,{"reveal":True},True)
        self.assertEqual({layer["id"] for layer in found["layers"]},set(layers.CATEGORIES))
        self.assertGreaterEqual(len([edge for edge in found["edges"] if edge.get("note")]),15)
        self.assertEqual(len([edge for edge in found["edges"] if edge.get("suggested")]),2)
        self.assertGreaterEqual(len([node for node in found["nodes"] if node.get("thumbnail")]),4)
        self.assertTrue(any(node.get("completeness",100)<50 for node in found["nodes"]))
        labels=" ".join(node["label"] for node in found["nodes"])
        self.assertEqual(re.findall(r"[\w.-]+\.(?:com|net|org|io)\b",labels),[])
        self.assertTrue(all(re.match(r"10\.0\.\d+\.\d+$",node["label"]) for node in found["nodes"] if node["type"]=="host"))
        self.assertEqual(self.api.held_list(made["target_id"])["counts"]["total"] if "counts" in self.api.held_list(made["target_id"]) else len(self.api.held_list(made["target_id"])["items"]),3)
        self.assertEqual(policy.authorization(store.profile_id,made["target_id"])["state"],"authorized")
        self.assertTrue(self.api.demo_status()["exists"])
        with self.assertRaises(ValueError):self.api.demo_create()
        self.assertIn(("osint_review",{"action":"add","profile":made["target_id"],"kept":made["entities"],"skipped":0}),self.events)
        gone=self.api.demo_remove()
        self.assertTrue(gone["removed"])
        self.assertIsNone(targets_service.Store().get_target(made["target_id"]))
        self.assertFalse(self.api.demo_status()["exists"])
        self.assertFalse(self.api.demo_remove()["removed"])
        self.assertIsNotNone(targets_service.Store().get_target(self.target_id))
    def test_the_demo_needs_an_unlocked_database_and_never_touches_other_profiles(self):
        with mock.patch.object(model._common_db,"is_locked",lambda:True):
            with self.assertRaises(ValueError):self.api.demo_create()
        self.assertFalse(demo.is_demo(self.row()))
        self.assertEqual(demo.remove(self.store()),{"ok":True,"removed":False})
class EraseTests(Studio2Case):
    def test_erasing_a_profile_also_cleans_its_people_from_the_physical_maps(self):
        from Cores.Services.osint import erase
        from Cores.Services.physical import store as physical
        seen=[]
        with mock.patch.object(physical,"erase_personal",lambda target_id:seen.append(target_id) or {"ok":True,"items":4,"photos":1}):counts=erase.erase(self.store(),self.target_id,self.row()["name"])["counts"]
        self.assertEqual((seen,counts["physical"]),([self.target_id],4))
    def test_a_failing_map_cleanup_does_not_stop_the_erase(self):
        from Cores.Services.osint import erase
        from Cores.Services.physical import store as physical
        self.node("person","Jane Example")
        def broken(target_id):raise RuntimeError("no maps")
        with mock.patch.object(physical,"erase_personal",broken),self.assertLogs("loya.osint","WARNING"):counts=erase.erase(self.store(),self.target_id,self.row()["name"])["counts"]
        self.assertEqual(counts["physical"],0)
        self.assertGreaterEqual(counts["records"],1)
if __name__=="__main__":unittest.main()
