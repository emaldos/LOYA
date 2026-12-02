import ast,os,shutil,subprocess,sys,tempfile,unittest
from _isolate import ROOT
from Cores import launcher
from Cores.Update import update_helpers,update_service
RELEASED_REQUIRED_FILES=("LOYA_Note.py","RunNote.py","Requirements.json","Cores/Update/CurrentVersion.info","Cores/Update/apply_update.py","UI/windows/main.html")
RELEASED_ALLOWED_FILES=("LOYA_Note.py","RunNote.py","Requirements.json","README.md","LICENSE","DISCLAIMER.md","resetPIN.py")
ENTRIES={"RunLOYA.py":"launcher","RunNote.py":"launcher","LOYA_NG.py":"app_main","LOYA_Note.py":"app_main"}
def read(name):
    with open(os.path.join(ROOT,name),encoding="utf-8") as handle:return handle.read()
class EntryScriptTests(unittest.TestCase):
    def test_every_entry_only_starts_the_code_in_cores(self):
        for name,module in ENTRIES.items():
            tree=ast.parse(read(name))
            self.assertEqual(2,len(tree.body),name)
            self.assertEqual("from Cores import "+module,ast.unparse(tree.body[0]),name)
            self.assertIn(module+".main()",ast.unparse(tree.body[1]),name)
    def test_a_package_still_has_what_released_updaters_require(self):
        for name in RELEASED_REQUIRED_FILES:self.assertTrue(os.path.isfile(os.path.join(ROOT,name)),name)
        for name in ("RunLOYA.py","LOYA_NG.py"):self.assertIn(name,update_service._REQUIRED_UPDATE_FILES)
        for name in ENTRIES:self.assertIn(name,update_service._ALLOWED_UPDATE_FILES)
    def test_after_an_update_by_an_older_updater_the_old_names_still_start_loya(self):
        self.assertNotIn("RunLOYA.py",RELEASED_ALLOWED_FILES)
        folder=tempfile.mkdtemp(prefix="loya_entry_")
        try:
            for name in ("RunNote.py","LOYA_Note.py"):open(os.path.join(folder,name),"w").close()
            self.assertEqual(os.path.join(folder,"RunNote.py"),update_helpers.entry_script("launcher",folder))
            self.assertEqual(os.path.join(folder,"LOYA_Note.py"),update_helpers.entry_script("app",folder))
            for name in ("RunLOYA.py","LOYA_NG.py"):open(os.path.join(folder,name),"w").close()
            self.assertEqual(os.path.join(folder,"RunLOYA.py"),update_helpers.entry_script("launcher",folder))
            self.assertEqual(os.path.join(folder,"LOYA_NG.py"),update_helpers.entry_script("app",folder))
            shutil.rmtree(folder);os.makedirs(folder)
            self.assertEqual(os.path.join(folder,"RunLOYA.py"),update_helpers.entry_script("launcher",folder))
        finally:shutil.rmtree(folder,ignore_errors=True)
    def test_the_code_in_cores_finds_the_app_folder(self):
        self.assertEqual(os.path.realpath(os.path.join(ROOT,"Requirements.json")),os.path.realpath(launcher._abs("Requirements.json")))
        self.assertEqual(os.path.realpath(os.path.join(ROOT,"RunLOYA.py")),os.path.realpath(launcher._entry("launcher")))
        self.assertEqual(os.path.realpath(os.path.join(ROOT,"LOYA_NG.py")),os.path.realpath(launcher._entry("app")))
        self.assertEqual(os.path.realpath(os.path.join(ROOT,"RunLOYA.py")),os.path.realpath(update_service.default_launcher()[1]))
    def test_both_launcher_names_answer_from_the_command_line(self):
        for name in ("RunLOYA.py","RunNote.py"):
            done=subprocess.run([sys.executable,"-B",os.path.join(ROOT,name),"--version"],cwd=ROOT,capture_output=True,text=True,timeout=120)
            self.assertEqual(0,done.returncode,name+": "+done.stderr[-400:])
            self.assertEqual(f"{launcher._UPDATE_APP_NAME} v{launcher._get_app_version()}",done.stdout.strip(),name)
if __name__=="__main__":unittest.main()
