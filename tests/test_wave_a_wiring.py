import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from Cores import common_db,storage_migration
from Cores.Services import security_service as security
class RechainAfterSplitTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.folder=self.isolated.start();common_db.set_locked(False)
    def tearDown(self):self.isolated.stop()
    def audit_path(self):return os.path.join(self.folder,"security_audit.jsonl")
    def write_chained(self,events):
        lines=[];previous=""
        for index,event in enumerate(events):
            entry=security._chained_entry({"ts":f"2026-11-0{index+1}T10:00:00+00:00","event":event,"detail":f"entry {index}","success":True},previous)
            previous=entry["hash"];lines.append(json.dumps(entry))
        with open(self.audit_path(),"w",encoding="utf-8",newline="") as audit_file:audit_file.write("".join(line+"\n" for line in lines))
    def test_enable_split_leaves_a_chain_that_verifies(self):
        self.write_chained(["unlock","terminal_command","lock","terminal_command","pin_change"])
        storage_migration._audit_keep_only_security()
        with open(self.audit_path(),encoding="utf-8") as audit_file:events=[json.loads(line)["event"] for line in audit_file if line.strip()]
        self.assertEqual(["unlock","lock","pin_change"],events)
        result=security._verify_audit_file()
        self.assertEqual([],result["problems"],result)
    def test_rechain_failure_never_stops_the_migration(self):
        original=security.rechain_audit_file
        def broken():raise OSError("disk")
        security.rechain_audit_file=broken
        try:self.assertEqual(0,storage_migration._rechain_audit())
        finally:security.rechain_audit_file=original
class StartupRestoreRecoveryTests(unittest.TestCase):
    def test_interrupted_restore_is_recovered_before_the_health_check(self):
        with open(os.path.join(ROOT,"LOYA_NG.py"),encoding="utf-8") as handle:text=handle.read()
        main=text[text.index("def main():"):]
        self.assertLess(main.index("recover_interrupted_restore()"),main.index("run_health_check("))
        self.assertIn("except Exception as e:_log(\"[!]\",f\"Interrupted restore check failed",main)
class BridgeVerifyTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.folder=self.isolated.start();common_db.set_locked(False)
    def tearDown(self):self.isolated.stop()
    def test_security_bridge_verifies_the_audit_chain(self):
        from Cores.Bridge import api
        security.log_audit_event("lock","one",True);security.log_audit_event("lock","two",True)
        result=api.SecurityAPI().verify_audit_chain()
        self.assertTrue(result["ok"],result);self.assertEqual(2,result["file"]["chained"])
    def test_backup_verify_only_takes_a_picked_path(self):
        from Cores.Bridge import api
        bridge=api.BackupAPI()
        with self.assertRaises(ValueError):bridge.verify(os.path.join(self.folder,"elsewhere.loyabak"))
        picked=os.path.join(self.folder,"picked.loyabak")
        api._remember_pick(picked)
        result=bridge.verify(picked,"","")
        self.assertFalse(result["ok"]);self.assertEqual(["Backup not found."],result["problems"])
if __name__=="__main__":unittest.main()
