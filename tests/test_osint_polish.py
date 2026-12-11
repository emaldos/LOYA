import os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _osint_fixture import OsintCase
from Cores import recycle_bin
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services import osint_glue,run_schedules
from Cores.Services.osint import actions,erase,graph,held,links,model,recycle,view
from Cores.Services.profiles import import_log,ingest
from Cores.Services.projects import overview as project_overview
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PEOPLE=[{"match":{"full_name":"Person %02d"%number},"fields":{"full_name":"Person %02d"%number,"job_title":"Analyst"}} for number in range(120)]
class PolishCase(OsintCase):
    def projection(self):return view.project(self.row())
    def ref(self,type_name,label):return next(ref for ref,entity in self.projection().entities.items() if entity["type"]==type_name and entity["label"]==label)
    def add(self,*lines):
        for line in lines:self.assertTrue(actions.quick_add(self.store(),self.target_id,line)["saved"],line)
    def events(self,kind):return project_overview.timeline(self.project["id"],"",50,[kind])
    def bin(self):return recycle_bin.list_entries(entity_type=recycle_bin.TYPE_OSINT_ENTITY)
class ProjectEventHookTests(PolishCase):
    def test_a_commit_adds_one_import_event_without_values(self):
        self.add("email jane.doe@example.com")
        found=self.events("osint_import")
        self.assertEqual(1,len(found))
        self.assertIn("Example Corp",found[0]["title"])
        self.assertNotIn("jane",found[0]["title"]+found[0]["detail"])
    def test_a_review_adds_one_review_event_and_no_import_event_for_the_keep(self):
        held.add_many(self.workspace_id,self.target_id,[{"reason":"low_confidence","kind":"record","label":"old.example.com","type":"domain","batch":{"records":{"domains":[{"match":{"domain_name":"old.example.com"},"fields":{"domain_name":"old.example.com"}}]}}}],"amass","")
        item=held.list_for(self.workspace_id,self.target_id)[0]
        out=actions.review_decide(self.store(),self.target_id,[item["id"]],"keep")
        self.assertEqual(1,out["kept"])
        self.assertEqual(1,len(self.events("osint_review")))
        self.assertEqual([],self.events("osint_import"))
        self.assertIn("1 kept",self.events("osint_review")[0]["detail"])
    def test_a_failing_hook_never_breaks_the_commit_or_the_review(self):
        with mock.patch.object(osint_glue,"project_event_import",side_effect=RuntimeError("boom")),mock.patch.object(osint_glue,"project_event_review",side_effect=RuntimeError("boom")):
            self.add("domain example.com")
            ref=self.ref("domain","example.com")
            self.assertEqual({"done":1,"missing":0},actions._clear_unchecked(self.store(),self.target_id,[ref],False))
            actions.review_decide(self.store(),self.target_id,[ref],"skip")
        self.assertEqual([],[entity for entity in self.projection().entities.values() if entity["type"]=="domain"])
class GraphBackendTests(PolishCase):
    def setUp(self):
        super().setUp()
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"online.domains":["example.com"]},"records":{"employees":PEOPLE+[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"],"work_account_names":["jexample"]}}],"documents":[{"match":{"title":"Report"},"fields":{"title":"Report","authors":["Jane Example"]}}]}})
    def test_nodes_carry_the_personal_flag(self):
        nodes={node["id"]:node for node in graph.graph(self.workspace_id,self.row(),{"max_nodes":5000})["nodes"]}
        self.assertTrue(nodes[self.ref("person","Jane Example")]["personal"])
        self.assertTrue(nodes[self.ref("email","jane@example.com")]["personal"])
        self.assertFalse(nodes[self.ref("domain","example.com")]["personal"])
        self.assertFalse(nodes[self.projection().root]["personal"])
        self.assertTrue(all(isinstance(node["personal"],bool) for node in nodes.values()))
    def test_expand_pages_through_the_neighbours(self):
        root=self.projection().root
        seen=[];offset=0;pages=0
        while True:
            found=graph.graph(self.workspace_id,self.row(),{"expand":root,"expand_offset":offset})
            page=[node["id"] for node in found["nodes"] if node["id"]!=root]
            self.assertLessEqual(len(page),graph.EXPAND_MAX)
            self.assertEqual({"ref":root,"offset":offset,"count":len(page)},{key:found["expand"][key] for key in ("ref","offset","count")})
            seen+=page;pages+=1
            if found["expand"]["next_offset"] is None:
                self.assertFalse(found["truncated"]);break
            self.assertTrue(found["truncated"])
            offset=found["expand"]["next_offset"]
        self.assertGreaterEqual(pages,3)
        self.assertEqual(len(seen),len(set(seen)))
        self.assertEqual(found["expand"]["total"],len(seen))
        self.assertGreaterEqual(len(seen),121)
        past=graph.graph(self.workspace_id,self.row(),{"expand":root,"expand_offset":len(seen)+50})
        self.assertEqual([root],[node["id"] for node in past["nodes"]])
    def test_the_expand_offset_is_validated(self):
        root=self.projection().root
        for bad in (-1,"x",True,graph.EXPAND_OFFSET_MAX+1):
            with self.assertRaises(ValueError,msg=repr(bad)):graph.graph(self.workspace_id,self.row(),{"expand":root,"expand_offset":bad})
        self.assertNotIn("expand",graph.graph(self.workspace_id,self.row(),{"expand_offset":50}))
    def test_paths_respect_include_derived(self):
        document=self.ref("document","Report");person=self.ref("person","Jane Example")
        row=self.row()
        with mock.patch.object(view,"all_links",wraps=view.all_links) as spy:
            graph.paths(self.workspace_id,row,document,person,4,None,False)
            self.assertFalse(spy.call_args.args[3])
            graph.paths(self.workspace_id,row,document,person,4)
            self.assertTrue(spy.call_args.args[3])
        derived={(link["from"],link["to"]) for link in self.projection().derived}
        pair=next(((start,end) for start,end in derived if graph.paths(self.workspace_id,row,start,end,1,None,False)["status"]!="found"),None)
        self.assertIsNotNone(pair)
        self.assertEqual("found",graph.paths(self.workspace_id,row,pair[0],pair[1],1)["status"])
        self.assertEqual("found",OsintAPI().paths(self.target_id,pair[0],pair[1],1,None,True)["status"])
        self.assertNotEqual(1,OsintAPI().paths(self.target_id,pair[0],pair[1],6,None,False).get("hops"))
class TimelineBackendTests(PolishCase):
    def setUp(self):
        super().setUp()
        self.add("domain example.com","email jane.doe@example.com",'person "Jane Doe"')
    def imports(self,**filters):return [item for item in view.timeline(self.workspace_id,self.row(),**filters)["items"] if item["kind"]=="import"]
    def test_import_rows_carry_per_type_counts(self):
        rows=self.imports()
        self.assertEqual(3,len(rows))
        self.assertEqual([{"person":1},{"email":1},{"domain":1}],[row["added"] for row in rows])
        self.assertTrue(all(row["types"].get(next(iter(row["added"])))==1 for row in rows))
    def test_a_type_filter_keeps_the_imports_that_touched_the_type(self):
        rows=self.imports(types=["email"])
        self.assertEqual(1,len(rows))
        self.assertEqual({"email":1},rows[0]["added"])
        self.assertEqual([],self.imports(types=["asn"]))
        changes=[item for item in view.timeline(self.workspace_id,self.row(),types=["email"])["items"] if item["kind"]=="change"]
        self.assertTrue(changes and all(item["type"]=="email" for item in changes))
    def test_type_counts_hold_no_values(self):
        text=repr([(row["types"],row["added"]) for row in self.imports()])
        self.assertNotIn("jane",text.lower())
        self.assertNotIn("example.com",text)
class PasteTests(PolishCase):
    def setUp(self):
        super().setUp()
        self.add("domain example.com")
    def test_extract_then_commit_lands_unchecked_as_one_quick_import(self):
        found=OsintAPI().extract("Contact it@example.com or see https://vpn.example.com/login from 203.0.113.9")
        lines=[item["line"] for item in found["items"]]
        preview=actions.paste_commit(self.store(),self.target_id,lines,True)
        self.assertEqual((False,len(lines),True),(preview["saved"],preview["items"],preview["writable"]))
        before=len(self.profile()["imports"])
        out=OsintAPI().paste_commit(self.target_id,lines)
        self.assertTrue(out["saved"])
        self.assertTrue(out["osint"]["unchecked"])
        self.assertEqual(before+1,len(self.profile()["imports"]))
        meta=import_log.find(self.row(),out["import_id"])
        self.assertEqual(("manual","paste","Pasted text"),(meta["source"],meta["format"],meta["label"]))
        entities=self.projection().entities
        self.assertTrue(entities[self.ref("email","it@example.com")]["review"])
        self.assertTrue(entities[self.ref("host","203.0.113.9")]["review"])
    def test_a_personal_mailbox_is_held_not_stored(self):
        out=actions.paste_commit(self.store(),self.target_id,['email "someone@gmail.com"'])
        self.assertEqual(1,out["osint"]["held"])
        self.assertEqual(["personal"],[item["reason"] for item in out["held"]])
        self.assertNotIn("someone@gmail.com",repr(self.profile()))
    def test_lines_are_validated_server_side(self):
        for bad in ([],None,"",['person "Jane Doe"'],['email a@example.com has_email email b@example.com'],["nonsense value"],['email "a@example.com'],["email x"]*(actions.PASTE_LINES_MAX+1)):
            with self.assertRaises(ValueError,msg=repr(bad)[:60]):actions.paste_commit(self.store(),self.target_id,bad)
    def test_it_needs_the_authorization(self):
        from Cores.Services.osint import policy
        with model.connection() as con:policy.forget_authorization(self.workspace_id,self.target_id,con)
        self.assertFalse(actions.paste_commit(self.store(),self.target_id,["domain new.example.com"],True)["writable"])
        with self.assertRaises(ValueError):actions.paste_commit(self.store(),self.target_id,["domain new.example.com"])
    def test_the_audit_source_is_paste(self):
        from Cores.Services import security_service
        with mock.patch.object(security_service,"log_audit_event") as logged:actions.paste_commit(self.store(),self.target_id,["domain new.example.com"])
        details=[call.args[1] for call in logged.call_args_list if call.args[0]=="osint_import"]
        self.assertEqual(1,len(details))
        self.assertIn("source=paste",details[0])
        self.assertNotIn("new.example.com",details[0])
class ReviewDrawerTests(PolishCase):
    def setUp(self):
        super().setUp()
        self.add('person "Jane Doe"',"domain example.com")
    def hold(self,item):
        held.add_many(self.workspace_id,self.target_id,[item],"theharvester","")
        return held.list_for(self.workspace_id,self.target_id)[-1]
    def test_a_held_email_merges_into_a_person(self):
        item=self.hold({"reason":"out_of_scope","kind":"value","label":"jane@partner.example","type":"email","batch":{"fields":{"company.business_emails":["jane@partner.example"]}}})
        person=self.ref("person","Jane Doe")
        out=actions.review_decide(self.store(),self.target_id,[item["id"]],"merge","",person)
        self.assertEqual((1,0),(out["merged"],out["not_keepable"]))
        self.assertEqual(["jane@partner.example"],[entry["value"] for entry in self.records("employees")[0]["fields"]["work_emails"]])
        self.assertEqual([],self.profile()["fields"].get("company.business_emails") or [])
        self.assertEqual([],held.list_for(self.workspace_id,self.target_id))
    def test_merge_into_is_validated(self):
        item=self.hold({"reason":"personal","kind":"value","label":"jane@gmail.com","type":"email","batch":{"fields":{"company.business_emails":["jane@gmail.com"]}}})
        person=self.ref("person","Jane Doe")
        with self.assertRaises(ValueError):actions.review_decide(self.store(),self.target_id,[item["id"]],"merge","","rec:employees:r_ffffffffffff")
        with self.assertRaises(ValueError):actions.review_decide(self.store(),self.target_id,[item["id"]],"merge","","")
        with self.assertRaises(ValueError):actions.review_decide(self.store(),self.target_id,[item["id"]],"merge","",person)
        self.assertEqual(1,len(held.list_for(self.workspace_id,self.target_id)))
        out=actions.review_decide(self.store(),self.target_id,[item["id"]],"merge","work_contact",self.ref("domain","example.com"))
        self.assertEqual((0,1),(out["merged"],out["not_keepable"]))
        self.assertEqual(1,actions.review_decide(self.store(),self.target_id,[item["id"]],"merge","work_contact",person)["merged"])
    def test_change_type_rebuilds_the_held_batch(self):
        item=self.hold({"reason":"low_confidence","kind":"record","label":"vpn.example.com","type":"domain","batch":{"records":{"domains":[{"match":{"domain_name":"vpn.example.com"},"fields":{"domain_name":"vpn.example.com"}}]}}})
        out=OsintAPI().review_retype(self.target_id,item["id"],"host")
        self.assertEqual({"id":item["id"],"type":"host","from_type":"domain"},out)
        again=held.list_for(self.workspace_id,self.target_id,None,True)[0]
        self.assertEqual(("host","low_confidence",["hosts"]),(again["type"],again["reason"],sorted(again["batch"]["records"])))
        self.assertEqual(1,actions.review_decide(self.store(),self.target_id,[item["id"]],"keep")["kept"])
        self.assertEqual(["vpn.example.com"],[entity["label"] for entity in self.projection().entities.values() if entity["type"]=="host"])
    def test_change_type_is_validated(self):
        item=self.hold({"reason":"personal","kind":"value","label":"jane@gmail.com","type":"email","batch":{"fields":{"company.business_emails":["jane@gmail.com"]}}})
        conflict=self.hold({"reason":"conflict","kind":"value","label":"Registrar: X","type":"domain","batch":{"fields":{"company.industry":["x"]}}})
        gps=self.hold({"reason":"personal","kind":"gps","label":"Photo: GPS","type":"image","batch":{}})
        for held_id,new_type in ((item["id"],"organization"),(item["id"],"nonsense"),(item["id"],"email"),(conflict["id"],"host"),(gps["id"],"host"),(999999,"host"),("x","host")):
            with self.assertRaises(ValueError,msg=repr((held_id,new_type))):actions.review_retype(self.store(),self.target_id,held_id,new_type)
        actions.review_retype(self.store(),self.target_id,item["id"],"username")
        again=[row for row in held.list_for(self.workspace_id,self.target_id) if row["id"]==item["id"]][0]
        self.assertEqual(("username","personal"),(again["type"],again["reason"]))
        with self.assertRaises(ValueError):actions.review_decide(self.store(),self.target_id,[item["id"]],"keep")
class MonitorTests(PolishCase):
    def schedule(self,name,kind,targets,enabled=1,chain_id=None):
        with run_schedules.connection() as con:
            con.execute("INSERT INTO RunSchedules(uid,name,kind,chain_id,command_id,project_uid,workspace_id,target_ids,spec,approval,enabled,state,last_run_at,next_run_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",("u_"+name,name,kind,chain_id,None,"",self.workspace_id,__import__("json").dumps(targets),"{}","{}",enabled,"","","","2026-12-01T00:00:00+00:00","2026-12-01T00:00:00+00:00"))
    def test_the_overview_and_the_view_count_the_schedules_that_feed_the_profile(self):
        ok,_message,other=self.store().create_profile_target("Other Corp","organization")
        self.schedule("rescan-on","rescan",[self.target_id,other["id"]])
        self.schedule("rescan-off","rescan",[self.target_id],0)
        self.schedule("plain-chain","chain",[self.target_id],1,987654)
        rows={item["target_id"]:item for item in actions.overview(self.store())["items"]}
        self.assertEqual({"total":2,"enabled":1},rows[self.target_id]["monitors"])
        self.assertEqual({"total":1,"enabled":1},rows[other["id"]]["monitors"])
        found=OsintAPI().monitors(self.target_id)
        self.assertEqual((2,1,["rescan-off","rescan-on"]),(found["total"],found["enabled"],sorted(item["name"] for item in found["items"])))
        self.assertEqual({"id","name","kind","enabled","next_run_at","last_run_at","when"},set(found["items"][0]))
    def test_a_chain_with_a_profile_ingest_node_counts(self):
        self.schedule("watch","chain",[self.target_id],1,4242)
        with mock.patch.object(run_schedules,"has_diagram",lambda chain_id:True),mock.patch("Cores.Services.flow_service.get",lambda chain_id:{"graph":{"nodes":[{"id":"n1","type":"profile_ingest","config":{"mode":"review"}}]}}):
            self.assertEqual(1,actions.monitors(self.store(),self.target_id)["total"])
        with mock.patch.object(run_schedules,"has_diagram",lambda chain_id:True),mock.patch("Cores.Services.flow_service.get",lambda chain_id:{"graph":{"nodes":[{"id":"n1","type":"command"}]}}):
            self.assertEqual(0,actions.monitors(self.store(),self.target_id)["total"])
    def test_a_broken_schedule_store_never_breaks_the_overview(self):
        with mock.patch.object(run_schedules,"list_schedules",side_effect=RuntimeError("boom")):
            self.assertEqual({"total":0,"enabled":0},actions.overview(self.store())["items"][0]["monitors"])
class RecycleTests(PolishCase):
    def setUp(self):
        super().setUp()
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"company.business_emails":["info@example.com","sales@example.com"]},"records":{"employees":[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example","job_title":"IT Manager","work_emails":["jane@example.com"]}}],"domains":[{"match":{"domain_name":"example.com"},"fields":{"domain_name":"example.com"}}]}})
    def revision(self):return int(self.row()["revision"])
    def test_the_view_gives_the_revision(self):
        self.assertEqual(self.revision(),view.view(self.workspace_id,self.row())["target"]["revision"])
    def test_a_deleted_record_restores_with_its_values_and_links(self):
        person=self.ref("person","Jane Example");domain=self.ref("domain","example.com")
        links.add(self.workspace_id,self.target_id,person,domain,"related_to","high","owner")
        before=self.records("employees")[0]
        out=OsintAPI().delete(self.target_id,[person],self.revision())
        self.assertEqual((1,1,0),(out["deleted"],out["recycled"],out["missing"]))
        self.assertEqual([],self.records("employees"))
        self.assertEqual([],links.list_for(self.workspace_id,self.target_id))
        entries=self.bin()
        self.assertEqual(1,len(entries))
        self.assertEqual(("J. E.","OSINT: Example Corp",recycle.entity_key(self.workspace_id,self.target_id)),(entries[0]["label"],entries[0]["source"],entries[0]["entity_key"]))
        ok,message=recycle_bin.restore_entry(entries[0]["id"])
        self.assertTrue(ok,message)
        self.assertEqual(before["fields"],self.records("employees")[0]["fields"])
        self.assertEqual(before["id"],self.records("employees")[0]["id"])
        self.assertEqual([({person,domain},"related_to","high")],[({link["from"],link["to"]},link["relation"],link["confidence"]) for link in links.list_for(self.workspace_id,self.target_id)])
        self.assertEqual([],self.bin())
    def test_a_deleted_value_restores_once(self):
        email=self.ref("email","info@example.com")
        self.assertEqual(1,actions.delete(self.store(),self.target_id,[email],self.revision())["recycled"])
        self.assertEqual(["sales@example.com"],[entry["value"] for entry in self.profile()["fields"]["company.business_emails"]])
        entry=self.bin()[0]
        self.assertEqual("i***@example.com",entry["label"])
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry["id"]))
        self.assertEqual(["info@example.com","sales@example.com"],sorted(item["value"] for item in self.profile()["fields"]["company.business_emails"]))
        self.assertEqual(email,self.ref("email","info@example.com"))
    def test_a_restore_that_would_duplicate_stays_in_the_bin(self):
        email=self.ref("email","info@example.com")
        actions.delete(self.store(),self.target_id,[email])
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"company.business_emails":["info@example.com"]}})
        ok,message=recycle_bin.restore_entry(self.bin()[0]["id"])
        self.assertFalse(ok)
        self.assertIn("already in the profile",message)
        self.assertEqual(1,len(self.bin()))
    def test_the_revision_check_stays(self):
        person=self.ref("person","Jane Example")
        with self.assertRaises(ValueError) as caught:actions.delete(self.store(),self.target_id,[person],self.revision()+5)
        self.assertIn("changed meanwhile",str(caught.exception))
        with self.assertRaises(ValueError):actions.delete(self.store(),self.target_id,[person],"x")
        with self.assertRaises(ValueError):actions.delete(self.store(),self.target_id,["tgt:"+self.target_id],self.revision())
        self.assertEqual([],self.bin())
        self.assertEqual(1,len(self.records("employees")))
    def test_restore_needs_the_profile_and_an_unlocked_database(self):
        person=self.ref("person","Jane Example")
        actions.delete(self.store(),self.target_id,[person])
        entry=self.bin()[0]
        with mock.patch.object(model,"tables_ready",lambda:False):self.assertFalse(recycle_bin.restore_entry(entry["id"])[0])
        for payload in ({},{"item":{"kind":"rec","section":"nonsense","record":{"id":"r_1","fields":{}}},"workspace_id":self.workspace_id,"target_id":self.target_id},dict(entry["payload"],workspace_id="missing-workspace"),dict(entry["payload"],target_id="t_ffffffffffff")):
            with self.assertRaises(ValueError,msg=repr(payload)[:80]):recycle.restore_from_bin(payload)
        self.assertEqual(1,len(self.bin()))
    def test_erase_purges_the_recycled_entities(self):
        actions.delete(self.store(),self.target_id,[self.ref("person","Jane Example"),self.ref("email","info@example.com")])
        self.assertEqual(2,len(self.bin()))
        erase.erase(self.store(),self.target_id,"Example Corp")
        self.assertEqual([],self.bin())
    def test_the_audit_log_holds_no_value(self):
        from Cores.Services import security_service
        with mock.patch.object(security_service,"log_audit_event") as logged:
            actions.delete(self.store(),self.target_id,[self.ref("person","Jane Example")])
            recycle_bin.restore_entry(self.bin()[0]["id"])
        text=repr(logged.call_args_list)
        self.assertIn("action=remove",text)
        self.assertIn("action=add",text)
        self.assertNotIn("Jane",text)
    def test_the_ui_uses_the_recycle_path(self):
        with open(os.path.join(ROOT,"UI","js","pages","osint_detail.js"),encoding="utf-8") as handle:text=handle.read()
        self.assertIn('osvCall("delete",[osvState.targetId,',text)
        self.assertIn("osvState.view.target.revision",text)
        self.assertNotIn("pfRemoveRecord",text)
        with open(os.path.join(ROOT,"UI","js","pages","settings.js"),encoding="utf-8") as handle:self.assertIn('osint_entity:"OSINT entity"',handle.read())
if __name__=="__main__":unittest.main()
