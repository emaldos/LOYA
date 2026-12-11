import os,sys,types,shutil,subprocess,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services import loot_service,notes_service,reports_service,security_service,targets_service
from Cores.Services.projects import closeout,store
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER=os.path.join(ROOT,"tests","js","projects_closeout.js")
SECRET="Sup3r-S3cret-Pw!"
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        closeout.forget()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.workspace=target_profiles.active_profile_id()
        self.web=self.target("web01");self.other=self.target("other01")
        self.project=store.create({"name":"Acme external 2026","client":"Acme","end_date":"2026-12-01","target_ids":[self.web]})
        self.pid=self.project["id"];self.uid=self.project["uid"]
    def tearDown(self):
        store.wait_pending(5)
        common_db.set_locked(False)
        closeout.forget()
        self.iso.stop()
    def target(self,name):
        ok,message,row=targets_service.Store().create_profile_target(name,"host")
        self.assertTrue(ok,message)
        return row["id"]
    def job(self,command,uid=None,state="done",target="web01"):
        self.counter=getattr(self,"counter",0)+1
        with common_db.connection() as con:
            con.execute("INSERT INTO TerminalJobs(job_key,command,state,started_at,profile,project_uid) VALUES(?,?,?,?,?,?)",("job%d"%self.counter,command,state,"2026-11-2%dT10:00:00+00:00"%(self.counter%10),target,self.uid if uid is None else uid));con.commit()
    def note(self,name,content,tags=""):
        note_id,_count,_action=notes_service.save_note(common_db.db_path(),None,name,"Recon",content,None,tags)
        store.link(self.pid,[{"kind":"note","ref":str(note_id)}])
        return note_id
    def descriptions(self,view):return [item["description"] for item in view["items"]]
    def audit(self):return [(entry["event"],entry["detail"]) for entry in security_service.list_audit_events(500) if str(entry["event"]).startswith("closeout_")]
class ClassifyTests(unittest.TestCase):
    def test_commands_that_leave_something_behind(self):
        cases={"useradd -m pentest":"account","sudo useradd pentest":"account","net user pentest P@ss /add":"account","net localgroup administrators pentest /add":"account","New-LocalUser -Name pentest":"account","schtasks /create /tn upd /tr c:\\x.exe /sc minute":"task","echo '* * * * * /tmp/x' | crontab -":"task","crontab -e":"task","systemctl enable evil.service":"service","systemctl --now enable evil":"service","sc create upd binPath= c:\\x.exe":"service","msfvenom -p windows/x64/shell_reverse_tcp LHOST=10.0.0.1 -f exe -o s.exe":"implant","scp shell.php www@10.0.0.5:/var/www/html/":"file","scp -P 2222 a.txt b.txt root@host:/tmp":"file","put shell.aspx":"file","upload /tmp/linpeas.sh":"file","curl -T shell.php http://10.0.0.5/up/":"file","echo ssh-rsa AAAA >> /root/.ssh/authorized_keys":"persistence","ssh-copy-id root@10.0.0.5":"persistence","reg add HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run /v upd /d c:\\x.exe":"persistence","cd /tmp && useradd bob":"account","proxychains useradd bob":"account"}
        for command,category in cases.items():
            found=closeout.classify_command(command)
            self.assertIsNotNone(found,command)
            self.assertEqual(category,found["category"],command)
    def test_commands_that_leave_nothing(self):
        for command in ("net user","net user pentest","net user pentest /delete","userdel pentest","grep useradd /var/log/auth.log","man useradd","history | grep useradd","cat /etc/passwd","schtasks /query","schtasks /delete /tn upd","crontab -l","crontab -u www -l","crontab -r","systemctl status ssh","systemctl disable evil","sc query","scp www@10.0.0.5:/etc/passwd .","scp root@host:/tmp/loot.txt C:\\loot","nmap -sV 10.0.0.5","searchsploit useradd","cat notes.txt | grep 'schtasks /create'","reg query HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run","curl http://10.0.0.5/","ls -la /root/.ssh/authorized_keys","","   ",None):
            self.assertIsNone(closeout.classify_command(command),command)
    def test_account_commands_lose_their_password(self):
        cases={"net user loya_test "+SECRET+" /add /domain":"net user loya_test [hidden] /add /domain","net user bob /add":"net user bob /add","useradd -m -p "+SECRET+" bob":"useradd -m -p [hidden] bob","New-LocalUser -Name bob -Password "+SECRET:"New-LocalUser -Name bob -Password [hidden]","useradd bob && echo bob:"+SECRET+" | chpasswd":"useradd bob && echo [hidden] | chpasswd"}
        for command,expected in cases.items():self.assertEqual(expected,closeout.mask_account_secrets(command))
    def test_cleanup_lines_of_a_note(self):
        html_text="<p>Found admin panel</p><p>CLEANUP: remove /tmp/linpeas.sh on web01</p><ul><li>clean up the test user</li><li>cleanups are fun</li><li>#cleanup shell.php &amp; logs</li></ul><p>precleanup nothing</p>"
        self.assertEqual(["CLEANUP: remove /tmp/linpeas.sh on web01","clean up the test user","#cleanup shell.php & logs"],closeout.cleanup_lines(html_text))
        self.assertEqual([],closeout.cleanup_lines("<p>nothing here</p>"))
        self.assertEqual([],closeout.cleanup_lines(None))
    def test_loot_categories(self):
        self.assertEqual("account",closeout.loot_category("password","","account created by us for testing"))
        self.assertEqual("key",closeout.loot_category("key","","we added this key to authorized_keys"))
        self.assertEqual("shell",closeout.loot_category("other","web shell at /up/s.php",""))
        self.assertEqual("persistence",closeout.loot_category("other","","persistence via run key"))
        self.assertEqual("",closeout.loot_category("password","Terminal: hydra","found in dump"))
        self.assertEqual("",closeout.loot_category("hash","secretsdump",""))
class CollectTests(Base):
    def test_open_collects_from_loot_commands_and_notes(self):
        loot_service.add({"kind":"password","username":"pentest","secret":SECRET,"target_id":self.web,"note":"account created by us, password "+SECRET},self.workspace)
        loot_service.add({"kind":"password","username":"admin","secret":"found-it-1","target_id":self.web,"note":"from config file"},self.workspace)
        loot_service.add({"kind":"password","username":"elsewhere","secret":"x-12345","target_id":self.other,"note":"account created by us"},self.workspace)
        self.job("useradd -m pentest");self.job("useradd -m pentest");self.job("nmap -sV 10.0.0.5");self.job("useradd skipped",state="skipped");self.job("useradd foreign",uid="pj_0000000000000000")
        self.note("Recon","<p>CLEANUP: remove /tmp/linpeas.sh</p><p>other line</p>")
        self.note("Tagged","<p>nothing special</p>","cleanup, web")
        view=closeout.open_wizard(self.pid)
        texts=self.descriptions(view)
        self.assertEqual(4,len(texts),texts)
        self.assertEqual(4,view["added"])
        self.assertTrue(any("pentest" in text and "Loot" in text for text in texts))
        self.assertTrue(any(text.startswith("Local account created: useradd -m pentest") for text in texts))
        self.assertIn("CLEANUP: remove /tmp/linpeas.sh",texts)
        self.assertIn("Note tagged cleanup: Tagged",texts)
        self.assertFalse(any(SECRET in str(item) for item in view["items"]))
        self.assertFalse(any("elsewhere" in text or "admin" in text or "foreign" in text for text in texts))
        loot=next(item for item in view["items"] if item["origin"]=="loot")
        self.assertEqual(("account","web01","loot","todo"),(loot["category"],loot["target"],loot["evidence_kind"],loot["state"]))
        self.assertEqual({"todo":4,"removed":0,"client_informed":0,"not_applicable":0,"total":4},view["counts"])
    def test_rescan_adds_only_new_candidates_and_keeps_states(self):
        self.job("useradd -m pentest")
        view=closeout.open_wizard(self.pid)
        item=view["items"][0]
        closeout.item_update(item["id"],{"state":"removed","note":"userdel done"})
        self.job("schtasks /create /tn upd /tr x")
        view=closeout.rescan(self.pid)
        self.assertEqual(1,view["added"])
        states={row["id"]:row["state"] for row in view["items"]}
        self.assertEqual("removed",states[item["id"]])
        self.assertEqual(2,len(states))
        self.assertEqual(0,closeout.rescan(self.pid)["added"])
    def test_status_before_start_changes_nothing(self):
        view=closeout.status(self.pid)
        self.assertFalse(view["started"]);self.assertEqual([],view["items"])
        self.assertRaises(ValueError,closeout.rescan,self.pid)
        self.assertRaises(ValueError,closeout.record,self.pid)
        self.assertRaises(ValueError,closeout.status,999999)
        self.assertEqual([],self.audit())
class ItemTests(Base):
    def test_manual_items_and_state_changes(self):
        closeout.open_wizard(self.pid)
        view=closeout.item_add(self.pid,{"description":"  Web shell   /up/s.php ","target":"web01","category":"shell"})
        item=next(row for row in view["items"] if row["id"]==view["item_id"])
        self.assertEqual(("Web shell /up/s.php","web01","shell","manual","todo"),(item["description"],item["target"],item["category"],item["origin"],item["state"]))
        for state in ("removed","client_informed","not_applicable","todo"):
            view=closeout.item_update(item["id"],{"state":state,"note":"note "+state})
            row=view["items"][0]
            self.assertEqual((state,"note "+state),(row["state"],row["note"]))
        for bad in ({"state":"gone"},{"category":"nope"},{"description":""},{"description":"x"*401},{"note":"x"*1001}):
            self.assertRaises(ValueError,closeout.item_update,item["id"],bad)
        for bad in ({},{"description":" "},None,{"description":"ok","state":"done"}):
            self.assertRaises(ValueError,closeout.item_add,self.pid,bad)
        for bad in (None,"x",999999,True):
            self.assertRaises(ValueError,closeout.item_update,bad,{"state":"removed"})
        self.assertEqual(0,len(closeout.item_delete(item["id"])["items"]))
    def test_collected_items_keep_their_text_and_cannot_be_deleted(self):
        self.job("useradd -m pentest")
        item=closeout.open_wizard(self.pid)["items"][0]
        view=closeout.item_update(item["id"],{"description":"changed","target":"x","category":"file","state":"client_informed"})
        self.assertEqual((item["description"],item["target"],item["category"],"client_informed"),tuple(view["items"][0][key] for key in ("description","target","category","state")))
        self.assertRaises(ValueError,closeout.item_delete,item["id"])
    def test_cleanup_step_needs_every_item_handled_or_a_confirmation(self):
        self.job("useradd -m pentest")
        item=closeout.open_wizard(self.pid)["items"][0]
        self.assertRaises(ValueError,closeout.step_set,self.pid,"cleanup","done")
        view=closeout.step_set(self.pid,"cleanup","done",True)
        self.assertEqual("done",view["steps"][0]["status"]);self.assertIn("1 left open",view["steps"][0]["detail"])
        closeout.step_set(self.pid,"cleanup","open")
        closeout.item_update(item["id"],{"state":"removed"})
        view=closeout.step_set(self.pid,"cleanup","done")
        self.assertIn("1 removed",view["steps"][0]["detail"])
        view=closeout.item_update(item["id"],{"state":"todo"})
        self.assertEqual("open",view["steps"][0]["status"])
        self.assertRaises(ValueError,closeout.step_set,self.pid,"nope","done")
        self.assertRaises(ValueError,closeout.step_set,self.pid,"cleanup","finished")
class ResumeTests(Base):
    def test_progress_survives_a_restart(self):
        self.job("useradd -m pentest")
        item=closeout.open_wizard(self.pid)["items"][0]
        closeout.item_update(item["id"],{"state":"client_informed","note":"told Bob"})
        closeout.step_set(self.pid,"cleanup","done")
        closeout.set_step(self.pid,"report")
        closeout.forget();store.wait_pending(5)
        view=closeout.open_wizard(self.pid)
        self.assertEqual(("report","done",0),(view["step"],view["steps"][0]["status"],view["added"]))
        self.assertEqual(("client_informed","told Bob"),(view["items"][0]["state"],view["items"][0]["note"]))
        self.assertEqual(1,len([event for event in self.audit() if event[0]=="closeout_started"]))
        self.assertRaises(ValueError,closeout.set_step,self.pid,"nope")
    def test_a_tampered_state_is_read_as_defaults(self):
        closeout.open_wizard(self.pid)
        with closeout.connection() as con:
            con.execute("UPDATE ProjectCloseout SET state=? WHERE project_id=?",('{"step":"<img>","steps":{"cleanup":{"status":"hacked"},"report":7},"osint_plans":{"a":"not a date"},"schedules_paused":"many","manifest":{"path":["x"]}}',self.pid));con.commit()
        view=closeout.status(self.pid)
        self.assertEqual("cleanup",view["step"])
        self.assertEqual(["open"]*6,[step["status"] for step in view["steps"]])
        self.assertEqual({},view["manifest"]["result"])
    def test_a_row_of_another_project_is_not_reused(self):
        closeout.open_wizard(self.pid)
        with closeout.connection() as con:
            con.execute("UPDATE ProjectCloseout SET project_uid='pj_ffffffffffffffff' WHERE project_id=?",(self.pid,));con.commit()
        self.assertFalse(closeout.status(self.pid)["started"])
class StepTests(Base):
    def closeout_rows(self,project_id):
        with closeout.connection() as con:return tuple(int(con.execute(f"SELECT COUNT(*) FROM {table} WHERE project_id=?",(project_id,)).fetchone()[0]) for table in ("ProjectCloseout","ProjectCloseoutItems"))
    def test_actions_need_a_started_closeout(self):
        from Cores.Services import run_schedules
        report=reports_service.create_report({"title":"Acme external"})
        store.link(self.pid,[{"kind":"report","ref":report["uid"]}])
        module=types.ModuleType("fake_manifest");built=[]
        module.build_and_sign=lambda project_uid:built.append(project_uid) or {"signed":True}
        erased=[]
        class Erase:
            @staticmethod
            def erase(target_store,target_id,confirm_name):erased.append(target_id);return {}
        with mock.patch.object(run_schedules,"pause_project",return_value={"paused":2}) as pause,mock.patch.object(closeout,"_manifest_module",return_value=module),mock.patch.object(closeout,"_osint_modules",return_value=(Erase,None)):
            for call in (lambda:closeout.pause_schedules(self.pid),lambda:closeout.finalize_reports(self.pid,[report["uid"]]),lambda:closeout.manifest_build(self.pid),lambda:closeout.osint_erase(self.pid,self.web,"web01"),lambda:closeout.archive(self.pid,True),lambda:closeout.osint_plan(self.pid,self.web,"2027-01-01")):
                with self.assertRaises(ValueError) as caught:call()
                self.assertEqual("Start the close-out first.",str(caught.exception))
            pause.assert_not_called()
        self.assertEqual(([],[]),(built,erased))
        self.assertEqual("draft",reports_service.get_report(report["uid"])["status"])
        self.assertFalse(store.get(self.pid)["archived"])
        self.assertEqual((0,0),self.closeout_rows(self.pid))
        self.assertEqual([],[event for event,_detail in self.audit()])
    def test_closeout_rows_go_with_the_project_and_come_back_with_it(self):
        from Cores import recycle_bin
        closeout.open_wizard(self.pid)
        closeout.item_add(self.pid,{"description":"Remove the test account","target":"web01","category":"account"})
        closeout.step_set(self.pid,"schedules","skipped")
        self.assertEqual((1,1),self.closeout_rows(self.pid))
        store.delete(self.pid)
        self.assertEqual((0,0),self.closeout_rows(self.pid))
        entry=next(item for item in recycle_bin.list_entries() if item["entity_type"]=="project")
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry["id"]))
        restored=store.by_uid(self.uid)
        view=closeout.status(restored["id"])
        self.assertTrue(view["started"])
        self.assertEqual(["Remove the test account"],self.descriptions(view))
        self.assertEqual("skipped",view["steps"][1]["status"])
    def test_pause_schedules_reads_the_count(self):
        closeout.open_wizard(self.pid)
        from Cores.Services import run_schedules
        with mock.patch.object(run_schedules,"pause_project",return_value={"paused":3}) as pause:view=closeout.pause_schedules(self.pid)
        pause.assert_called_once_with(self.uid)
        self.assertEqual((3,3,"done"),(view["paused_now"],view["schedules"]["paused"],view["steps"][1]["status"]))
    def test_reports_are_marked_final_through_the_finalize_flow(self):
        report=reports_service.create_report({"title":"Acme external"})
        store.link(self.pid,[{"kind":"report","ref":report["uid"]}])
        view=closeout.open_wizard(self.pid)
        self.assertEqual([("Acme external","draft",True)],[(row["title"],row["status"],row["default"]) for row in view["reports"]])
        view=closeout.finalize_reports(self.pid,[report["uid"],"rp_unknown"])
        self.assertEqual([report["uid"]],view["finalized"]);self.assertEqual(1,len(view["failed"]))
        self.assertEqual("open",view["steps"][2]["status"])
        view=closeout.finalize_reports(self.pid,[])
        self.assertEqual(("final","done"),(view["reports"][0]["status"],view["steps"][2]["status"]))
        self.assertEqual("final",reports_service.get_report(report["uid"])["status"])
    def test_manifest_falls_back_when_the_module_is_missing(self):
        with mock.patch.object(closeout,"_manifest_module",return_value=None):
            view=closeout.open_wizard(self.pid)
            self.assertEqual((False,closeout.MANIFEST_MISSING),(view["manifest"]["available"],view["manifest"]["message"]))
            with self.assertRaises(ValueError) as caught:closeout.manifest_build(self.pid)
            self.assertEqual(closeout.MANIFEST_MISSING,str(caught.exception))
            self.assertEqual("skipped",closeout.step_set(self.pid,"manifest","skipped")["steps"][3]["status"])
    def test_a_module_without_a_build_function_counts_as_missing(self):
        with mock.patch.object(closeout,"_manifest_module",return_value=types.ModuleType("empty")):
            self.assertFalse(closeout.manifest_available())
            self.assertRaises(ValueError,closeout.manifest_build,self.pid)
    def test_the_real_manifest_service_signs_when_it_is_there(self):
        if not closeout.manifest_available():self.skipTest("evidence manifest service not in this tree")
        closeout.open_wizard(self.pid)
        view=closeout.manifest_build(self.pid)
        result=view["manifest"]["result"]
        self.assertEqual("done",view["steps"][3]["status"])
        self.assertTrue(result.get("built_at"));self.assertTrue(result.get("signed"))
        self.assertNotIn("signature",result);self.assertNotIn("manifest",result)
    def test_manifest_is_built_when_the_module_is_there(self):
        closeout.open_wizard(self.pid)
        calls=[]
        module=types.ModuleType("fake_manifest")
        def build_and_sign(project_uid):
            calls.append(project_uid)
            return {"path":"C:/x/manifest.json","sha256":"ab"*32,"signed":True,"items":[1,2,3],"counts":{"evidence":4,"withheld":1,"extra":9},"private_key":"KEY","nested":{"secret":SECRET}}
        module.build_and_sign=build_and_sign
        with mock.patch.object(closeout,"_manifest_module",return_value=module):
            self.assertTrue(closeout.manifest_available())
            view=closeout.manifest_build(self.pid)
        self.assertEqual([self.uid],calls)
        result=view["manifest"]["result"]
        self.assertEqual(("C:/x/manifest.json",True,3,4,1),(result["path"],result["signed"],result["items"],result["evidence"],result["withheld"]))
        self.assertNotIn("private_key",result);self.assertNotIn("nested",result);self.assertNotIn("extra",result)
        self.assertEqual(("done","Manifest built and signed"),(view["steps"][3]["status"],view["steps"][3]["detail"]))
    def test_manifest_failure_is_reported_without_the_error_text(self):
        closeout.open_wizard(self.pid)
        module=types.ModuleType("fake_manifest")
        def build(project_id):raise RuntimeError("boom "+SECRET)
        module.build=build
        with mock.patch.object(closeout,"_manifest_module",return_value=module):
            with self.assertRaises(ValueError) as caught:closeout.manifest_build(self.pid)
        self.assertNotIn(SECRET,str(caught.exception))
        self.assertFalse(any(SECRET in detail for _event,detail in self.audit()))
    def test_osint_is_skipped_when_the_service_is_missing(self):
        with mock.patch.object(closeout,"_osint_modules",return_value=(None,None)):
            view=closeout.open_wizard(self.pid)
            self.assertEqual((False,[],closeout.OSINT_MISSING),(view["osint"]["available"],view["osint"]["profiles"],view["osint"]["message"]))
            self.assertRaises(ValueError,closeout.osint_plan,self.pid,self.web,"2027-03-01")
            self.assertRaises(ValueError,closeout.osint_erase,self.pid,self.web,"web01")
            self.assertIn("OSINT is not part of this install.",closeout.record(self.pid)["content"])
    def test_osint_dates_plan_and_erase_with_a_fake_service(self):
        erased=[]
        class Erase:
            @staticmethod
            def erase(target_store,target_id,confirm_name):
                if confirm_name!="web01":raise ValueError("Type the profile name exactly to confirm the erase.")
                erased.append((target_store.profile_id,target_id))
                return {"note":"Older backups keep this data."}
        class Policy:
            @staticmethod
            def authorization(workspace_id,target_id):return {"project_uid":self.uid if target_id==self.web else "","reference":"SOW-1","retention_date":"2027-03-01"}
        with mock.patch.object(closeout,"_osint_modules",return_value=(Erase,Policy)):
            view=closeout.open_wizard(self.pid)
            self.assertEqual([("web01","2027-03-01","","")],[(row["name"],row["retention_date"],row["planned_date"],row["erased_at"]) for row in view["osint"]["profiles"]])
            self.assertRaises(ValueError,closeout.osint_plan,self.pid,self.web,"tomorrow")
            self.assertRaises(ValueError,closeout.osint_plan,self.pid,self.other,"2027-03-01")
            self.assertEqual("2027-02-01",closeout.osint_plan(self.pid,self.web,"2027-02-01")["osint"]["profiles"][0]["planned_date"])
            self.assertRaises(ValueError,closeout.osint_erase,self.pid,self.web,"wrong")
            self.assertRaises(ValueError,closeout.osint_erase,self.pid,self.other,"other01")
            self.assertEqual([],erased)
            view=closeout.osint_erase(self.pid,self.web,"web01")
            self.assertEqual([(self.workspace,self.web)],erased)
            self.assertEqual("Older backups keep this data.",view["erase_note"])
            self.assertTrue(view["osint"]["profiles"][0]["erased_at"]);self.assertEqual("",view["osint"]["profiles"][0]["planned_date"])
    def test_the_real_osint_service_is_read_when_it_is_there(self):
        view=closeout.open_wizard(self.pid)
        self.assertIn("available",view["osint"]);self.assertIsInstance(view["osint"]["profiles"],list)
    def test_archive_needs_a_real_confirmation(self):
        closeout.open_wizard(self.pid)
        for value in (False,None,"yes",1):
            self.assertRaises(ValueError,closeout.archive,self.pid,value)
        self.assertFalse(store.get(self.pid)["archived"])
        self.assertRaises(ValueError,closeout.step_set,self.pid,"archive","done")
        view=closeout.archive(self.pid,True)
        self.assertTrue(store.get(self.pid)["archived"])
        self.assertEqual((True,"done"),(view["project"]["archived"],view["steps"][5]["status"]))
        self.assertEqual("done",closeout.archive(self.pid,True)["steps"][5]["status"])
    def test_completed_when_every_step_is_done_or_skipped(self):
        closeout.open_wizard(self.pid)
        for step in ("cleanup","schedules","report","manifest","osint"):view=closeout.step_set(self.pid,step,"skipped" if step!="cleanup" else "done")
        self.assertEqual("",view["completed_at"])
        view=closeout.archive(self.pid,True)
        self.assertTrue(view["completed_at"])
        self.assertEqual(1,len([event for event in self.audit() if event[0]=="closeout_completed"]))
        self.assertEqual("",closeout.step_set(self.pid,"schedules","open")["completed_at"])
class RecordTests(Base):
    def test_record_lists_what_was_cleaned_and_what_the_client_was_told(self):
        closeout.open_wizard(self.pid)
        first=closeout.item_add(self.pid,{"description":"Test account pentest","target":"web01","category":"account"})["item_id"]
        second=closeout.item_add(self.pid,{"description":"Agent | on host","target":"web01","category":"implant"})["item_id"]
        closeout.item_add(self.pid,{"description":"Open thing","category":"file"})
        closeout.item_update(first,{"state":"removed","note":"userdel -r pentest"})
        closeout.item_update(second,{"state":"client_informed","note":"Told Bob by mail\non 1 Dec"})
        data=closeout.record(self.pid)
        text=data["content"]
        self.assertTrue(data["filename"].startswith("closeout_Acme_external_2026_") and data["filename"].endswith(".md"))
        self.assertEqual(3,data["count"])
        self.assertIn("# Close-out record: Acme external 2026",text);self.assertIn("- Client: Acme",text)
        removed=text.index("## Removed from the client's systems");told=text.index("## Left in place, client informed");still=text.index("## Still open")
        self.assertTrue(removed<text.index("Account: Test account pentest")<told<text.index("Implant: Agent \\| on host")<still<text.index("File: Open thing"))
        self.assertIn("Told Bob by mail on 1 Dec",text);self.assertIn("userdel -r pentest",text)
        self.assertNotIn("\u2014",text);self.assertNotIn("\u2013",text)
        self.assertIn("The project is not archived.",text)
class AuditTests(Base):
    def test_every_step_is_audited_without_secrets_or_item_text(self):
        loot_service.add({"kind":"password","username":"pentest","secret":SECRET,"target_id":self.web,"note":"account created by us, password "+SECRET},self.workspace)
        self.job("net user pentest "+SECRET+" /add")
        view=closeout.open_wizard(self.pid)
        self.assertFalse(any(SECRET in str(item) for item in view["items"]))
        self.assertTrue(any("net user pentest [hidden] /add" in item["description"] for item in view["items"]))
        for item in view["items"]:closeout.item_update(item["id"],{"state":"removed","note":"removed with "+SECRET})
        added=closeout.item_add(self.pid,{"description":"hidden thing "+SECRET})["item_id"]
        closeout.item_update(added,{"state":"client_informed"})
        closeout.step_set(self.pid,"cleanup","done")
        from Cores.Services import run_schedules
        with mock.patch.object(run_schedules,"pause_project",return_value={"paused":0}):closeout.pause_schedules(self.pid)
        closeout.finalize_reports(self.pid,[])
        closeout.step_set(self.pid,"manifest","skipped");closeout.step_set(self.pid,"osint","skipped")
        closeout.archive(self.pid,True);closeout.record(self.pid);closeout.item_delete(added)
        events=self.audit()
        names={event for event,_detail in events}
        for expected in ("closeout_started","closeout_item_state","closeout_item_added","closeout_item_deleted","closeout_step","closeout_schedules","closeout_reports","closeout_archive","closeout_record"):self.assertIn(expected,names)
        for _event,detail in events:
            self.assertNotIn(SECRET,detail);self.assertNotIn("hidden thing",detail);self.assertNotIn("pentest",detail)
        with store.connection() as con:rows=con.execute("SELECT title,detail FROM ProjectEvents WHERE project_id=? AND kind='closeout'",(self.pid,)).fetchall()
        self.assertTrue(rows)
        self.assertFalse(any(SECRET in str(row) or "pentest" in str(row) for row in rows))
class McpToolTests(Base):
    def setUp(self):
        super().setUp()
        from Cores.Bridge import mcp_closeout_tools
        from Cores.Services import ai_service
        mcp_closeout_tools.register_permissions()
        with open(os.path.join(ROOT,"Cores","Bridge","mcp_server.py"),encoding="utf-8") as handle:served="mcp_closeout_tools" in handle.read()
        def forget_unserved_tool():
            tools=ai_service.PERMISSION_TOOL_MAP.get(mcp_closeout_tools.PERMISSION_KEY) or []
            for name in mcp_closeout_tools.TOOL_NAMES:
                if not served and name in tools:tools.remove(name)
        self.addCleanup(forget_unserved_tool)
    def test_progress_lists_steps_and_open_items_only(self):
        from Cores.Bridge import mcp_closeout_tools
        self.assertFalse(mcp_closeout_tools.closeout_status(self.pid)["started"])
        self.job("useradd -m pentest");self.job("schtasks /create /tn upd /tr x")
        view=closeout.open_wizard(self.pid)
        closeout.item_update(view["items"][0]["id"],{"state":"removed","note":"done"})
        data=mcp_closeout_tools.closeout_status(self.pid)
        self.assertEqual((True,6,1,2),(data["started"],len(data["steps"]),len(data["open_items"]),data["counts"]["total"]))
        self.assertEqual({"id","category","description","target","origin","evidence_kind","evidence_ref","note"},set(data["open_items"][0]))
        self.assertIn("project_closeout_status",mcp_closeout_tools.all_tool_names())
        from Cores.Services import ai_service
        self.assertIn("project_closeout_status",ai_service.PERMISSION_TOOL_MAP["projects_read"])
    def test_the_tool_registers_as_read_only(self):
        from Cores.Bridge import mcp_closeout_tools
        tools={};checks=[]
        class Server:
            def tool(self,description=""):
                def wrap(function):
                    tools[function.__name__]=(function,description);return function
                return wrap
        mcp_closeout_tools.register(Server(),lambda name,arguments:checks.append((name,arguments)))
        self.assertEqual(["project_closeout_status"],list(tools))
        self.assertIn("Read only",tools["project_closeout_status"][1])
        self.assertFalse(tools["project_closeout_status"][0](self.pid)["started"])
        self.assertEqual([("project_closeout_status",{"project_id":self.pid})],checks)
class BridgeTests(Base):
    def test_bridge_methods_pass_through(self):
        from Cores.Bridge import projects_api
        api=projects_api.ProjectsAPI()
        self.assertFalse(api.closeout_status(self.pid)["started"])
        view=api.closeout_open(self.pid)
        self.assertTrue(view["started"])
        added=api.closeout_item_add(self.pid,{"description":"shell"})["item_id"]
        self.assertEqual("removed",api.closeout_item_update(added,{"state":"removed"})["items"][0]["state"])
        self.assertEqual("report",api.closeout_set_step(self.pid,"report")["step"])
        self.assertRaises(ValueError,api.closeout_archive,self.pid,"true")
        self.assertRaises(ValueError,api.closeout_step,self.pid,"archive","done","yes")
class JsTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_closeout_logic_runner_passes(self):
        done=subprocess.run(["node",RUNNER],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
if __name__=="__main__":unittest.main()
