import json,os,sqlite3,unittest
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Bridge import ad_checklist_api
from Cores.Services import ad_checklist,playbooks_service
from Cores.Services import scan_import as si
from Cores.Services import targets_service as ts
from Cores.Services.projects import store,templates
FOLDER=os.path.join(ROOT,"tests","fixtures","importers","ad")
def text(name):return si.read_file(os.path.join(FOLDER,name))
class AdChecklistLinkTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        ad_checklist.forget()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,made=ts.Store().create_profile_target("ACME Demo Corp","organization")
        self.assertTrue(ok,message)
        self.target_id=made["id"]
        self.project=store.create({"name":"ACME internal AD"})
        store.link(self.project["id"],[{"kind":"target","ref":self.target_id}])
        templates.apply(self.project["id"],ad_checklist.TEMPLATE_UID)
    def tearDown(self):
        ad_checklist.forget()
        self.iso.stop()
    def run_import(self,name,target_id=None):
        options={"destination":"profile","target_id":target_id or self.target_id}
        preview=si.preview(text(name),"auto",ts.Store(),options)
        return si.apply(preview["plan_id"],options,ts.Store())
    def rows(self,view):return {row["key"]:row for row in view["tasks"]}
    def done(self):return {task["template_task"] for task in store.tasks(self.project["id"]) if task["done"]}
    def test_every_ad_task_with_links_points_at_real_tools(self):
        view=ad_checklist.state(self.project["id"])
        self.assertTrue(view["applied"])
        self.assertEqual(31,len(view["tasks"]))
        builder_ids={"nmap","hashcat","john","hydra","curl","ffuf","gobuster","netcat","nikto","openssl","sqlmap","ssh","tcpdump-tshark"}
        with open(os.path.join(ROOT,"Assets","knowledge","tools_index.json"),encoding="utf-8") as handle:index=json.load(handle)
        intel={str(item.get("name") or "").lower() for item in index["items"]}
        rows=self.rows(view)
        for key,links in ad_checklist.LINKS.items():
            self.assertIn(key,rows)
            self.assertTrue(set(links["builder"])<=builder_ids,key)
            for name in links["intel"]:self.assertIn(name.lower(),intel,key)
            self.assertTrue(links["builder"] or links["intel"] or links["chains"],key)
        self.assertEqual(["hashcat","john"],rows["ad-16"]["builder"])
        self.assertEqual([],rows["ad-01"]["intel"])
    def test_a_bloodhound_import_ticks_the_collection_steps_with_proof(self):
        self.assertEqual(set(),self.done())
        self.run_import("bloodhound.zip")
        view=ad_checklist.sync(self.project["id"])
        ticked={item["key"] for item in view["ticked"]}
        self.assertTrue({"ad-05","ad-06"}<=ticked,ticked)
        self.assertTrue(ticked<=set(ad_checklist.PROOFS),ticked)
        self.assertEqual(ticked,self.done())
        rows=self.rows(view)
        self.assertEqual("auto",rows["ad-05"]["tick"])
        self.assertIn("BloodHound import",rows["ad-05"]["proof"]["text"])
        self.assertIn("ACME Demo Corp",rows["ad-05"]["proof"]["text"])
        self.assertIn("4 users",rows["ad-05"]["proof"]["text"])
        self.assertEqual(self.target_id,rows["ad-05"]["proof"]["target_id"])
        self.assertFalse(rows["ad-01"]["done"])
        self.assertIsNone(rows["ad-01"]["proof"])
        self.assertEqual([],ad_checklist.sync(self.project["id"])["ticked"])
        with store.connection() as con:events=con.execute("SELECT kind,title,source FROM ProjectEvents WHERE project_id=? AND title LIKE 'AD checklist%'",(self.project["id"],)).fetchall()
        self.assertEqual(1,len(events))
        self.assertEqual(("entry","import"),(events[0][0],events[0][2]))
    def test_a_kerberos_service_ticket_import_ticks_the_roasting_step(self):
        self.run_import("bob.ccache")
        view=ad_checklist.sync(self.project["id"])
        self.assertIn("ad-10",{item["key"] for item in view["ticked"]})
        proof=self.rows(view)["ad-10"]["proof"]
        self.assertEqual("kerberos",proof["format"])
        self.assertIn("service tickets",proof["text"])
        self.assertNotIn("ad-05",self.done())
    def test_a_tgt_alone_does_not_tick_the_roasting_step(self):
        self.run_import("alice_tgt.kirbi")
        self.assertNotIn("ad-10",{item["key"] for item in ad_checklist.sync(self.project["id"])["ticked"]})
    def test_metasploit_credentials_and_keytabs_tick_the_dump_step(self):
        self.run_import("metasploit.xml")
        view=ad_checklist.sync(self.project["id"])
        self.assertIn("ad-22",{item["key"] for item in view["ticked"]})
        self.assertIn("in Loot",self.rows(view)["ad-22"]["proof"]["text"])
    def test_untick_sticks_until_the_user_lets_imports_tick_again(self):
        self.run_import("bloodhound.zip")
        ad_checklist.sync(self.project["id"])
        view=ad_checklist.untick(self.project["id"],"ad-05")
        row=self.rows(view)["ad-05"]
        self.assertEqual(("dismissed",False),(row["tick"],row["done"]))
        self.assertIsNotNone(row["proof"])
        self.run_import("bloodhound.zip")
        self.assertNotIn("ad-05",{item["key"] for item in ad_checklist.sync(self.project["id"])["ticked"]})
        self.assertNotIn("ad-05",self.done())
        view=ad_checklist.allow_auto(self.project["id"],"ad-05")
        self.assertIn("ad-05",{item["key"] for item in view["ticked"]})
        self.assertIn("ad-05",self.done())
        with self.assertRaisesRegex(ValueError,"not in this project"):ad_checklist.untick(self.project["id"],"ext-01")
    def test_a_step_ticked_by_hand_keeps_no_auto_mark(self):
        task=next(task for task in store.tasks(self.project["id"]) if task["template_task"]=="ad-05")
        store.task_update(task["id"],{"done":True})
        self.run_import("bloodhound.zip")
        view=ad_checklist.sync(self.project["id"])
        self.assertNotIn("ad-05",{item["key"] for item in view["ticked"]})
        self.assertEqual("",self.rows(view)["ad-05"]["tick"])
        self.assertTrue(self.rows(view)["ad-05"]["proof_current"])
    def test_only_linked_targets_count_when_the_project_links_some(self):
        ok,message,other=ts.Store().create_profile_target("Other client","organization")
        self.assertTrue(ok,message)
        self.run_import("bloodhound.zip",other["id"])
        view=ad_checklist.sync(self.project["id"])
        self.assertTrue(view["linked_targets"])
        self.assertEqual([],view["ticked"])
        store.unlink(self.project["id"],"target",self.target_id)
        view=ad_checklist.sync(self.project["id"])
        self.assertFalse(view["linked_targets"])
        self.assertIn("ad-05",{item["key"] for item in view["ticked"]})
        self.assertEqual("Other client",self.rows(view)["ad-05"]["proof"]["target_name"])
    def test_an_archived_project_is_never_changed(self):
        self.run_import("bloodhound.zip")
        with store.connection() as con:
            con.execute("UPDATE Projects SET archived_at='2026-12-17T00:00:00+00:00' WHERE id=?",(self.project["id"],))
            con.commit()
        view=ad_checklist.sync(self.project["id"])
        self.assertEqual([],view["ticked"])
        self.assertEqual(set(),self.done())
        self.assertTrue(self.rows(view)["ad-05"]["proof_current"])
        with self.assertRaisesRegex(ValueError,"archived"):ad_checklist.untick(self.project["id"],"ad-05")
        self.assertEqual(0,ad_checklist.sync_workspace()["ticked"])
    def test_sync_workspace_ticks_every_ad_project_and_reports_them(self):
        plain=store.create({"name":"No checklist"})
        self.run_import("bloodhound.zip")
        result=ad_checklist_api.AdChecklistAPI().sync_workspace("")
        self.assertEqual([self.project["id"]],[item["project_id"] for item in result["projects"]])
        self.assertGreaterEqual(result["ticked"],2)
        self.assertFalse(ad_checklist.state(plain["id"])["applied"])
        self.assertEqual(0,ad_checklist.sync_workspace()["ticked"])
    def test_matching_chains_are_offered_linked_first(self):
        other=playbooks_service.create_playbook("Kerberoast with GetUserSPNs","")
        linked=playbooks_service.create_playbook("Roast all the things","")
        playbooks_service.create_playbook("Web sweep","")
        store.link(self.project["id"],[{"kind":"chain","ref":str(linked)}])
        chains=self.rows(ad_checklist.state(self.project["id"]))["ad-10"]["chains"]
        self.assertEqual([linked,other],[chain["id"] for chain in chains])
        self.assertEqual([True,False],[chain["linked"] for chain in chains])
    def test_ticks_are_kept_per_project_and_can_be_forgotten(self):
        self.run_import("bloodhound.zip")
        ad_checklist.sync(self.project["id"])
        self.assertTrue(ad_checklist._ticks(self.project["uid"]))
        ad_checklist.forget_project(self.project["uid"])
        self.assertEqual({},ad_checklist._ticks(self.project["uid"]))
if __name__=="__main__":unittest.main()
