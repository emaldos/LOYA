import json,os,sys,time,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
from Cores.Services import chain_history as history
from Cores.Services import playbooks_service as playbooks
try:
    from Cores.Bridge import api
except Exception:
    api=None
def wait_until(check,timeout=15):
    deadline=time.time()+timeout
    while time.time()<deadline:
        found=check()
        if found:return found
        time.sleep(0.02)
    return check()
@unittest.skipIf(api is None,"pywebview not installed for this interpreter")
class BridgeStoredCommandTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        self.placeholders=mock.patch.object(terminal,"secret_placeholders",lambda:())
        self.placeholders.start()
        self.bridge=api.TerminalAPI()
        self.shell=terminal.list_shells()[0]["id"]
    def tearDown(self):
        self.placeholders.stop()
        terminal.clear_batch_output()
        self.isolated.stop()
    def test_job_start_forwards_the_stored_command(self):
        self.bridge.job_start("k1","s1","login -p hunter2pass","terminal","login -p {Password}")
        self.assertEqual("login -p {Password}",terminal.get_job("k1")["command"])
    def test_job_start_without_the_stored_command_keeps_working(self):
        self.bridge.job_start("k2","s1","echo hi","terminal")
        self.assertEqual("echo hi",terminal.get_job("k2")["command"])
    def test_chain_start_takes_groups_stored_text_and_history_fields_inside_the_profile(self):
        book=playbooks.create_playbook("Sweep")
        calls=[]
        def execute(shell_id,job_key,command):
            calls.append(command)
            return True,(1 if command=="scan a hunter2pass" else 0),"out"
        items=[{"command":"scan "+value+" hunter2pass","stored_command":"scan "+value+" {Password}","group":index,"label":"Scan ["+value+"]"} for index,value in enumerate(("a","b"))]+[{"command":"tail "+value,"stored_command":"tail "+value,"group":index} for index,value in enumerate(("a","b"))]
        items=[items[0],items[2],items[1],items[3]]
        profile={"target_id":"t1","name":"Acme","playbook_id":book,"values":{"ipv4":"10.0.0.5","password":"••••••"},"selections":{"IPv4":{"ids":[],"values":["a","b"],"mode":"each"}}}
        with mock.patch.object(terminal,"_execute_job",execute):
            started=self.bridge.chain_start(self.shell,items,"stop","playbook","Renamed chain",profile)
            status=wait_until(lambda:(lambda found:found if found and not found["active"] else None)(terminal.chain_status(started["chain_id"])))
        self.assertEqual(["scan a hunter2pass","scan b hunter2pass","tail b"],calls)
        self.assertEqual(["failed","skipped","done","done"],[step["state"] for step in status["steps"]])
        self.assertEqual("scan a {Password}",status["steps"][0]["command"])
        row=wait_until(lambda:next((found for found in history.list_runs({})["items"] if found["run_id"]==started["chain_id"]),None))
        self.assertEqual((book,"t1","Acme"),(row["playbook_id"],row["target_id"],row["target"]))
        self.assertEqual(["a","b"],row["selections"]["IPv4"]["values"])
        self.assertNotIn("hunter2pass",json.dumps(row))
if __name__=="__main__":unittest.main()
