import os,subprocess,sys,unittest
from _isolate import ROOT
import RunLOYA
from Cores.Update import update_service
class EntryScriptTests(unittest.TestCase):
    def test_the_launcher_is_runloya_and_the_app_loya_ng(self):
        for name in ("RunLOYA.py","LOYA_NG.py"):self.assertTrue(os.path.isfile(os.path.join(ROOT,name)),name)
        for name in ("RunNote.py","LOYA_Note.py"):self.assertFalse(os.path.exists(os.path.join(ROOT,name)),name)
    def test_the_updater_wants_the_new_names_only(self):
        for name in ("RunLOYA.py","LOYA_NG.py"):
            self.assertIn(name,update_service._REQUIRED_UPDATE_FILES)
            self.assertIn(name,update_service._ALLOWED_UPDATE_FILES)
        for name in ("RunNote.py","LOYA_Note.py"):
            self.assertNotIn(name,update_service._REQUIRED_UPDATE_FILES+update_service._ALLOWED_UPDATE_FILES)
        self.assertEqual(os.path.realpath(os.path.join(ROOT,"RunLOYA.py")),os.path.realpath(update_service.default_launcher()[1]))
    def test_the_launcher_answers_from_the_command_line(self):
        done=subprocess.run([sys.executable,"-B",os.path.join(ROOT,"RunLOYA.py"),"--version"],cwd=ROOT,capture_output=True,text=True,timeout=120)
        self.assertEqual(0,done.returncode,done.stderr[-400:])
        self.assertEqual(f"{RunLOYA._UPDATE_APP_NAME} v{RunLOYA._get_app_version()}",done.stdout.strip())
if __name__=="__main__":unittest.main()
