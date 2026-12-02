import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import json,unittest
from unittest import mock
from Cores.Services import evidence_service as evidence
from Cores.Services import terminal_service
from Cores.Bridge.evidence_api import EvidenceAPI
from test_report_project import ProjectBase
class EvidenceProjectBase(ProjectBase):
    def setUp(self):
        super().setUp()
        evidence._streams.clear()
        self.api_ev=EvidenceAPI()
        self.bindings={}
        self.jobs={}
        self.binding_patch=mock.patch.object(terminal_service,"session_binding",create=True,new=lambda session_id:self.bindings.get(session_id))
        self.job_patch=mock.patch.object(terminal_service,"job_project",create=True,new=lambda job_key:self.jobs.get(job_key,""))
        self.binding_patch.start();self.job_patch.start()
    def tearDown(self):
        self.job_patch.stop();self.binding_patch.stop()
        evidence._streams.clear()
        super().tearDown()
    def job(self,**extra):
        info={"session_id":"s1","job_key":"j1","command":"nmap -sV 10.0.0.5","output":"80/tcp open http nginx 1.18.0\n","exit_code":0,"started_at":"2026-12-01T10:00:00Z","ended_at":"2026-12-01T10:00:05Z"}
        info.update(extra)
        return self.api_ev.save_job(info)
class StampTests(EvidenceProjectBase):
    def test_stamp_from_the_session_binding_with_its_target(self):
        self.bindings["s1"]={"project_uid":self.project["uid"],"project_target_id":"t-api","target_name":"api01"}
        item=self.job()
        self.assertEqual(self.project["uid"],item["project_uid"])
        self.assertEqual("api01",item["target"])
    def test_stamp_from_the_job_when_the_session_is_not_bound(self):
        self.jobs["j9"]=self.project["uid"]
        item=self.job(session_id="",job_key="j9")
        self.assertEqual(self.project["uid"],item["project_uid"])
        self.assertEqual("web01",item["target"])
    def test_stamp_from_info_only_for_a_known_project(self):
        self.assertEqual(self.project["uid"],self.api_ev.save_text({"content":"pasted","project_uid":self.project["uid"]})["project_uid"])
        self.assertEqual("",self.api_ev.save_text({"content":"pasted","project_uid":"pj_ffffffffffffffff"})["project_uid"])
    def test_unbound_work_has_no_project(self):
        item=self.job()
        self.assertEqual("",item["project_uid"])
        self.assertEqual("web01",item["target"])
    def test_recordings_of_a_bound_session_are_stamped(self):
        self.bindings["s2"]={"project_uid":self.project["uid"],"target_name":"web01"}
        rec=self.api_ev.recording_start({"session_id":"s2","label":"Tab 1"})
        self.assertEqual(self.project["uid"],rec["project_uid"])
        self.api_ev.recording_stop(rec["id"])
    def test_redaction_still_applies(self):
        self.bindings["s1"]={"project_uid":self.project["uid"],"target_name":"web01"}
        item=self.job(output="api_key=SUPERSECRET1\nfine\n")
        self.assertNotIn("SUPERSECRET1",item["content"])
        self.assertEqual(self.project["uid"],item["project_uid"])
    def test_list_filters_on_the_project(self):
        self.bindings["s1"]={"project_uid":self.project["uid"],"target_name":"web01"}
        mine=self.job()
        other=self.job(session_id="s3",job_key="j3")
        self.assertEqual([mine["id"]],[row["id"] for row in self.api_ev.list({"project_uid":self.project["uid"]})])
        self.assertEqual({mine["id"],other["id"]},{row["id"] for row in self.api_ev.list({})})
        self.assertIn("project_uid",self.api_ev.list({})[0])
    def test_recycle_restore_keeps_the_project(self):
        self.bindings["s1"]={"project_uid":self.project["uid"],"target_name":"web01"}
        item=self.job()
        evidence.delete(item["id"])
        from Cores import recycle_bin
        payload=recycle_bin.list_entries(entity_type=evidence.RECYCLE_TYPE)[0]["payload"]
        self.assertEqual(self.project["uid"],payload["evidence"]["project_uid"])
        new_id=evidence.restore_entry(payload)
        self.assertEqual(self.project["uid"],evidence.get(new_id)["project_uid"])
class AutogenTests(EvidenceProjectBase):
    def test_autogen_is_scoped_to_the_project_and_linked(self):
        self.store.link(7,[{"kind":"target","ref":"t-web","label":"web01"},{"kind":"target","ref":"t-api","label":"api01"}],"user")
        self.bindings["s1"]={"project_uid":self.project["uid"],"target_name":"web01"}
        item=self.job()
        preview=self.api_ev.autogen_preview({"evidence_ids":[item["id"]],"project_id":7})
        self.assertEqual([item["uid"]],[ev["uid"] for ev in preview["evidence"]])
        res=self.api_ev.autogen_create({"title":"Generated","evidence_ids":[item["id"]],"project_id":7,"accepted":[]})
        rep=self.api.get(res["report_id"])
        self.assertEqual("default",rep["profile_id"])
        self.assertEqual(["web01","api01"],[link["name"] for link in rep["targets"]])
        self.assertEqual(rep["uid"],self.store.projects[7]["default_report_uid"])
        self.assertTrue(any(row["kind"]=="report" and row["ref"]==rep["uid"] and row["project_id"]==7 for row in self.store.link_rows))
        self.assertEqual("Acme Ltd",rep["meta"]["profile_fields"]["company.legal_name"])
    def test_autogen_without_project_is_unchanged(self):
        item=self.job()
        res=self.api_ev.autogen_create({"title":"Generated","evidence_ids":[item["id"]],"project_id":"","accepted":[]})
        rep=self.api.get(res["report_id"])
        self.assertNotIn("project",rep["meta"])
        self.assertFalse(any(row["kind"]=="report" for row in self.store.link_rows))
if __name__=="__main__":unittest.main()
