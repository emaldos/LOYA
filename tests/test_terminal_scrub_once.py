import sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import terminal_service
class ScrubOnceTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.con=sqlite3.connect(common_db.db_path())
        common_db.ensure_schema(self.con)
        rows=[("k"+str(index),"s","hydra -p Winter2024! host"+str(index),"hydra -p Winter2024! host"+str(index),"terminal","done","2026-12-17T10:00:00") for index in range(6)]
        self.con.executemany("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,started_at) VALUES(?,?,?,?,?,?,?)",rows)
        self.con.commit()
    def tearDown(self):
        self.con.close()
        self.iso.stop()
    def test_the_secret_lists_are_built_once_for_every_stored_job(self):
        calls={"values":0,"placeholders":0}
        def values():
            calls["values"]+=1
            return ["Winter2024!"]
        def placeholders():
            calls["placeholders"]+=1
            return ()
        with mock.patch.object(terminal_service,"known_secret_values",values),mock.patch.object(terminal_service,"secret_placeholders",placeholders):
            changed=terminal_service.scrub_stored_jobs()
        self.assertEqual(6,changed)
        self.assertEqual({"values":1,"placeholders":1},calls)
        stored=[row[0] for row in self.con.execute("SELECT command FROM TerminalJobs").fetchall()]
        self.assertTrue(all("Winter2024!" not in command for command in stored),stored)
    def test_an_empty_job_table_builds_nothing(self):
        self.con.execute("DELETE FROM TerminalJobs");self.con.commit()
        with mock.patch.object(terminal_service,"known_secret_values",side_effect=AssertionError("built")),mock.patch.object(terminal_service,"secret_placeholders",side_effect=AssertionError("built")):
            self.assertEqual(0,terminal_service.scrub_stored_jobs())
if __name__=="__main__":unittest.main()
