import os,subprocess,unittest
from unittest import mock
from _isolate import ROOT
from Cores.Services import terminal_service as terminal
from Cores.Update import update_service
DETACHED_PROCESS=0x00000008
CREATE_NO_WINDOW=0x08000000
class CapturedPopen:
    calls=[]
    def __init__(self,argv,**keywords):
        CapturedPopen.calls.append((argv,keywords))
        self.pid=4242
@unittest.skipUnless(os.name=="nt","Windows process flags")
class HiddenWindowTests(unittest.TestCase):
    def setUp(self):
        CapturedPopen.calls=[]
    def test_the_job_runner_gets_a_hidden_console_not_a_detached_one(self):
        with mock.patch.object(terminal,"_IS_WINDOWS",True),mock.patch.object(terminal.subprocess,"Popen",CapturedPopen):
            terminal.spawn_runner(os.path.join(ROOT,"no_such_dir","x.log"),os.path.join(ROOT,"no_such_dir","x.json"),["cmd.exe","/c","echo hi"])
        flags=CapturedPopen.calls[0][1]["creationflags"]
        self.assertFalse(flags&DETACHED_PROCESS,"a detached venv launcher gives the real python a visible console that Windows Terminal grabs")
        self.assertTrue(flags&CREATE_NO_WINDOW)
    def test_the_update_helper_gets_a_hidden_console_not_a_detached_one(self):
        with mock.patch.object(update_service.subprocess,"Popen",CapturedPopen):
            update_service._spawn_apply_helper(os.path.join(ROOT,"Cores","Update","apply_update.py"),os.path.join(ROOT,"no_such_plan.json"))
        flags=CapturedPopen.calls[0][1]["creationflags"]
        self.assertFalse(flags&DETACHED_PROCESS)
        self.assertTrue(flags&CREATE_NO_WINDOW)
if __name__=="__main__":
    unittest.main()
