import json,sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db,secret_keys
from Cores.Services import commands_service,loot_service,targets_service
class CommandRunTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=targets_service.Store()
        self.assertTrue(store.upsert_target(None,"web01","not_used",{"IPv4":"10.0.0.5"})[0])
        self.assertTrue(store.upsert_target(None,"db01","not_used",{"IPv4":"10.0.0.9"})[0])
        store=targets_service.Store()
        self.live_id=next(row["id"] for row in store.targets if row["name"]=="web01")
        self.other_id=next(row["id"] for row in store.targets if row["name"]=="db01")
        store.set_live_target(self.live_id)
        loot_service.add({"target_id":self.live_id,"kind":"password","username":"alice","secret":"Winter2024!"})
    def tearDown(self):self.iso.stop()
    def test_a_run_stores_the_live_profile_and_masks_secrets(self):
        self.assertTrue(commands_service.log_command_run(7,"CommandsNotes","login 10.0.0.5 Winter2024!",{"ipv4":"10.0.0.5","password":"Winter2024!"}))
        run=commands_service.list_command_runs(7,"CommandsNotes")[0]
        self.assertEqual((self.live_id,"web01"),(run["target_id"],run["profile"]))
        self.assertEqual({"ipv4":"10.0.0.5","password":secret_keys.MASK},run["target_snapshot"])
        self.assertEqual("login 10.0.0.5 "+secret_keys.MASK,run["text"])
        con=sqlite3.connect(common_db.db_path())
        try:stored=con.execute("SELECT text,target_snapshot FROM CommandRuns").fetchall()
        finally:con.close()
        self.assertNotIn("Winter2024!",json.dumps(stored))
    def test_a_run_against_another_profile_names_that_profile(self):
        commands_service.log_command_run(8,"CommandsNotes","ping 10.0.0.9",{"target_id":self.other_id,"map":{"ipv4":"10.0.0.9"}})
        commands_service.log_command_run(8,"CommandsNotes","ping 10.0.0.9",{"ipv4":"10.0.0.9"},self.other_id)
        runs=commands_service.list_command_runs(8,"CommandsNotes")
        self.assertEqual([(self.other_id,"db01",{"ipv4":"10.0.0.9"})]*2,[(run["target_id"],run["profile"],run["target_snapshot"]) for run in runs])
    def test_runs_stored_before_the_change_are_masked_when_read(self):
        con=sqlite3.connect(common_db.db_path())
        try:
            con.execute("INSERT INTO CommandRuns(command_id,src,text,target_snapshot,ran_at) VALUES(?,?,?,?,?)",(9,"CommandsNotes","login Summer2025!",json.dumps({"password":"Summer2025!"}),"2026-01-01T00:00:00+00:00"))
            con.commit()
        finally:con.close()
        run=commands_service.list_command_runs(9,"CommandsNotes")[0]
        self.assertEqual(("login "+secret_keys.MASK,{"password":secret_keys.MASK},"",""),(run["text"],run["target_snapshot"],run["target_id"],run["profile"]))
if __name__=="__main__":unittest.main()
