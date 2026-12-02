import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,recycle_bin
from Cores.Services.projects import elements,store,time_store,transfer
SECRET="ProjectElementSecret-55"
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.project=store.create({"name":"Acme external 2026","client":"Acme Ltd"})
    def tearDown(self):
        store.wait_pending(5)
        common_db.set_locked(False)
        self.iso.stop()
class ElementTests(Base):
    def test_crud_secret_flag_and_reveal(self):
        item=elements.set_value(self.project["id"],"{User_Agent}","Mozilla/5.0 AcmeScanner","Client asked for it")
        self.assertEqual(("User_Agent","Mozilla/5.0 AcmeScanner",False),(item["name"],item["value"],item["secret"]))
        secret=elements.set_value(self.project["id"],"Password",SECRET)
        self.assertTrue(secret["secret"]);self.assertEqual(elements.MASK,secret["value"])
        listed=elements.list_values(self.project["id"])
        self.assertEqual(["Password","User_Agent"],[row["name"] for row in listed["items"]])
        self.assertNotIn(SECRET,json.dumps(listed))
        self.assertIn("User_Agent",listed["known"]+["User_Agent"])
        self.assertEqual(SECRET,elements.reveal(self.project["id"],"password"))
        elements.set_value(self.project["id"],"user_agent","curl/8")
        self.assertEqual("curl/8",[row for row in elements.list_values(self.project["id"])["items"] if row["key"]=="user_agent"][0]["value"])
        self.assertTrue(elements.delete_value(self.project["id"],"User_Agent"))
        self.assertRaises(ValueError,elements.delete_value,self.project["id"],"User_Agent")
        self.assertRaises(ValueError,elements.reveal,self.project["id"],"User_Agent")
        self.assertRaises(ValueError,elements.set_value,self.project["id"],"bad;name","x")
        self.assertRaises(ValueError,elements.set_value,self.project["id"],"12345","x")
        self.assertRaises(ValueError,elements.set_value,self.project["id"],"Api_Token","x",source="ai")
        self.assertEqual([SECRET],elements.secret_values(self.project["uid"]))
        self.assertEqual([SECRET],elements.secret_values())
    def test_values_for_uid(self):
        elements.set_value(self.project["id"],"User_Agent","AcmeUA")
        found=elements.values_for(self.project["uid"])
        self.assertEqual("AcmeUA",found["user_agent"]["value"]);self.assertEqual("Acme external 2026",found["user_agent"]["project_name"])
        self.assertEqual({},elements.values_for("pj_0000000000000000"));self.assertEqual({},elements.values_for(""))
    def test_export_skips_secrets_and_import_restores(self):
        elements.set_value(self.project["id"],"User_Agent","AcmeUA")
        elements.set_value(self.project["id"],"Password",SECRET)
        document=transfer.export_document(self.project["id"])
        self.assertNotIn(SECRET,json.dumps(document))
        self.assertEqual(["User_Agent"],[item["name"] for item in document["elements"]])
        result=transfer.import_apply(transfer.import_preview(json.dumps(document))["token"])
        self.assertEqual(["User_Agent"],[row["name"] for row in elements.list_values(result["project_id"])["items"]])
    def test_recycle_bin_round_trip_keeps_time_and_elements(self):
        elements.set_value(self.project["id"],"Password",SECRET)
        time_store.time_add(self.project["id"],{"started_at":"2026-12-01T09:00:00Z","minutes":30})
        store.delete(self.project["id"])
        with store.connection() as con:
            self.assertEqual(0,con.execute("SELECT COUNT(*) FROM ProjectElementValues").fetchone()[0])
            self.assertEqual(0,con.execute("SELECT COUNT(*) FROM ProjectTime").fetchone()[0])
        entry=[row for row in recycle_bin.list_entries() if row.get("entity_type")=="project"][0]
        recycle_bin.restore_entry(entry["id"])
        project=store.by_uid(self.project["uid"])
        self.assertEqual(SECRET,elements.reveal(project["id"],"Password"))
        self.assertEqual(1800,time_store.time_list(project["id"])["totals"]["total_seconds"])
if __name__=="__main__":unittest.main()
