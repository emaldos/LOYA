import os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services import loot_service,notes_service,reports_service,targets_service
from Cores.Services.projects import binding,elements,move,overview,store,time_store
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.old=target_profiles.active_profile_id()
        ok,_message,self.new=target_profiles.create_profile("Lab")
        self.assertTrue(ok)
        self.web=self.target("web01");self.api=self.target("api01")
        self.project=store.create({"name":"Acme external 2026","target_ids":[self.web,self.api]})
    def tearDown(self):
        store.wait_pending(5)
        common_db.set_locked(False)
        self.iso.stop()
    def target(self,name,workspace=None):
        ok,message,row=targets_service.Store(workspace).create_profile_target(name,"host")
        self.assertTrue(ok,message)
        return row["id"]
class MovePreviewTests(Base):
    def test_preview_counts_what_is_dropped(self):
        note_id,_count,_action=notes_service.save_note(common_db.db_path(),None,"Recon","Recon","<p>x</p>",None,"")
        with common_db.connection() as con:
            con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(?,?,?)",(note_id,self.old,self.web));con.commit()
        loot_service.add({"kind":"password","username":"alice","secret":"Pw-1","target_id":self.web},self.old)
        preview=move.move_preview(self.project["id"],self.new)
        self.assertEqual((2,2,True),(preview["targets"]["count"],preview["dropped_targets"]["count"],preview["default_target_cleared"]))
        self.assertEqual("web01",preview["default_target"])
        self.assertEqual((1,["Recon"]),(preview["notes_via_targets"]["count"],preview["notes_via_targets"]["names"]))
        self.assertEqual(1,preview["loot_left"])
        self.assertTrue(preview["drops_anything"]);self.assertTrue(preview["token"])
        self.assertEqual(("Default","Lab"),(preview["from"]["name"],preview["to"]["name"]))
        self.assertRaises(ValueError,move.move_preview,self.project["id"],self.old)
        self.assertRaises(ValueError,move.move_preview,self.project["id"],"nope")
    def test_apply_needs_the_typed_name_and_the_revision(self):
        preview=move.move_preview(self.project["id"],self.new)
        self.assertRaises(ValueError,move.move_apply,preview["token"],preview["project"]["revision"],"")
        store.update(self.project["id"],{"client":"Changed"})
        with self.assertRaises(ValueError) as caught:move.move_apply(preview["token"],preview["project"]["revision"],"Acme external 2026")
        self.assertTrue(str(caught.exception).startswith("conflict:"))
    def test_apply_drops_links_moves_own_data_and_logs(self):
        elements.set_value(self.project["id"],"User_Agent","AcmeUA")
        time_store.time_add(self.project["id"],{"started_at":"2026-12-01T09:00:00Z","minutes":30})
        report=reports_service.create_report({"title":"Acme external"})
        store.link(self.project["id"],[{"kind":"report","ref":report["uid"]}])
        preview=move.move_preview(self.project["id"],self.new)
        result=move.move_apply(preview["token"],preview["project"]["revision"],"acme EXTERNAL 2026")
        moved=result["project"]
        self.assertEqual((self.new,"",0,2),(moved["workspace_id"],moved["default_target_id"],result["kept_targets"],result["dropped_targets"]))
        self.assertEqual([report["uid"]],[link["ref"] for link in store.links(moved["id"])])
        self.assertEqual("AcmeUA",elements.values_for(moved["uid"])["user_agent"]["value"])
        self.assertEqual(1800,time_store.time_list(moved["id"])["totals"]["total_seconds"])
        with store.connection() as con:event=con.execute("SELECT title,detail FROM ProjectEvents WHERE project_id=? AND kind='moved'",(moved["id"],)).fetchone()
        self.assertIn("to Lab",event[0]);self.assertIn("2 dropped",event[1])
        self.assertEqual("other_workspace",binding.binding_state(moved["uid"])["state"])
        self.assertRaises(ValueError,move.move_apply,preview["token"],None,"x")
    def test_copy_profiles_remaps_links(self):
        existing=self.target("web01",self.new)
        preview=move.move_preview(self.project["id"],self.new,{"copy_profiles":True})
        self.assertEqual((2,0,False),(preview["targets"]["copied"],preview["dropped_targets"]["count"],preview["default_target_cleared"]))
        result=move.move_apply(preview["token"],None,"")
        self.assertEqual((2,0,2),(result["kept_targets"],result["dropped_targets"],result["copied_profiles"]))
        moved=result["project"]
        refs=[link["ref"] for link in store.links(moved["id"],"target")]
        self.assertIn(existing,refs)
        self.assertEqual(existing,moved["default_target_id"])
        names={row["id"]:row["name"] for row in targets_service.Store(self.new).targets}
        self.assertEqual({"web01","api01"},{names[ref] for ref in refs})
        self.assertEqual(2,len([row for row in targets_service.Store(self.old).targets]))
    def test_schedules_are_paused_when_the_service_exists(self):
        with common_db.connection() as con:
            con.execute("INSERT INTO RunSchedules(uid,name,kind,project_uid,workspace_id,spec,enabled,created_at,updated_at) VALUES('rs_1','Nightly','chain',?,?,'{}',1,'2026-12-01','2026-12-01')",(self.project["uid"],self.old));con.commit()
        preview=move.move_preview(self.project["id"],self.new,{"copy_profiles":True})
        self.assertEqual(1,preview["schedules_paused"])
        fake=mock.Mock(pause_project=mock.Mock(return_value=1))
        with mock.patch.dict(sys.modules,{"Cores.Services.run_schedules":fake}):
            import Cores.Services as services
            with mock.patch.object(services,"run_schedules",fake,create=True):result=move.move_apply(preview["token"],None,"Acme external 2026")
        self.assertEqual(1,result["schedules_paused"]);fake.pause_project.assert_called_once_with(self.project["uid"])
class ChipsAndFinalizeTests(Base):
    def test_chips_for_targets_and_notes(self):
        note=str(notes_service.save_note(common_db.db_path(),None,"Recon","Recon","<p>x</p>",None,"")[0])
        store.link(self.project["id"],[{"kind":"note","ref":note}])
        other=store.create({"name":"Beta","target_ids":[self.web]})
        chips=store.chips_for("target",[self.web,self.api,"none"])
        self.assertEqual(["Acme external 2026","Beta"],[chip["name"] for chip in chips[self.web]])
        self.assertEqual([],chips["none"])
        self.assertEqual([self.project["uid"]],[chip["uid"] for chip in store.chips_for("note",[note])[note]])
        from Cores.Services import archive_service
        archive_service.archive("projects",[other["id"]],"manual")
        self.assertEqual(1,len(store.chips_for("target",[self.web])[self.web]))
        self.assertRaises(ValueError,store.chips_for,"loot",["1"])
    def test_finalize_offer_and_apply(self):
        first=reports_service.create_report({"title":"Acme external"})
        second=reports_service.create_report({"title":"Acme retest"})
        store.link(self.project["id"],[{"kind":"report","ref":first["uid"]},{"kind":"report","ref":second["uid"]}])
        time_store.timer_start(self.project["id"])
        offer=overview.finalize_offer(self.project["id"])
        self.assertTrue(offer["offer"]);self.assertEqual(self.project["id"],offer["timer"]["project_id"])
        self.assertEqual([(first["uid"],True),(second["uid"],False)],[(report["uid"],report["default"]) for report in offer["reports"]])
        self.assertTrue(offer["schedules_available"]);self.assertEqual(0,offer["schedules"])
        result=overview.finalize_apply(self.project["id"],{"reports":[first["uid"],"r_unknown"],"stop_timer":True})
        self.assertEqual([first["uid"]],result["finalized"]);self.assertEqual(1,len(result["failed"]));self.assertTrue(result["timer_stopped"])
        self.assertEqual("final",reports_service.get_report(first["uid"])["status"])
        self.assertEqual("draft",reports_service.get_report(second["uid"])["status"])
        again=overview.finalize_offer(self.project["id"])
        self.assertEqual([second["uid"]],[report["uid"] for report in again["reports"]])
        self.assertIsNone(again["timer"])
if __name__=="__main__":unittest.main()
