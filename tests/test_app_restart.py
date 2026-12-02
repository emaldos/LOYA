import os,unittest
from unittest import mock
import _isolate
try:
    from Cores.Bridge import api
except Exception:
    api=None
CREATE_NO_WINDOW=0x08000000
@unittest.skipIf(api is None,"the bridge needs pywebview")
class AppRestartTests(unittest.TestCase):
    def setUp(self):
        self.spawned=[]
        self.quits=[]
        self.tasks=[]
        self.window_api=api.WindowAPI()
        self.patches=[mock.patch.object(api,"_running_tasks_safe",lambda:self.tasks),mock.patch.object(api,"_spawn_restart_launcher",lambda python_path,launcher_path:self.spawned.append((python_path,launcher_path))),mock.patch.object(api,"_quit_for_update",lambda:self.quits.append(True))]
        for patch in self.patches:patch.start()
    def tearDown(self):
        for patch in self.patches:patch.stop()
    def test_restart_starts_the_launcher_then_closes(self):
        self.assertTrue(self.window_api.restart())
        self.assertEqual(1,len(self.spawned))
        self.assertTrue(self.spawned[0][1].endswith("RunNote.py"))
        self.assertEqual([True],self.quits)
    def test_restart_is_refused_while_tasks_run(self):
        self.tasks=[{"id":"job:1","name":"scan"}]
        with self.assertRaises(ValueError):self.window_api.restart()
        self.assertEqual([],self.spawned)
        self.assertEqual([],self.quits)
@unittest.skipIf(api is None,"the bridge needs pywebview")
class RestartLauncherSpawnTests(unittest.TestCase):
    def test_launcher_waits_for_this_process_and_skips_the_pip_steps(self):
        calls=[]
        with mock.patch.object(api.subprocess,"Popen",lambda arguments,**keywords:calls.append((arguments,keywords))):
            api._spawn_restart_launcher("python","/app/RunNote.py")
        arguments,keywords=calls[0]
        self.assertEqual(["python","/app/RunNote.py","--skip-update","--wait-pid",str(os.getpid())],arguments)
        if os.name=="nt":
            self.assertTrue(keywords["creationflags"]&CREATE_NO_WINDOW)
            self.assertFalse(keywords["creationflags"]&0x00000008)
        else:
            self.assertTrue(keywords["start_new_session"])
if __name__=="__main__":unittest.main()
