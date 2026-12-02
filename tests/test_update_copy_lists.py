import os,shutil,tempfile,unittest
from _isolate import ROOT
from Cores.Update import apply_update as apply_helper
from Cores.Update import update_service as service
class UpdateCopyListTests(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.mkdtemp(prefix="loya_lists_")
        self.package=tempfile.mkdtemp(prefix="loya_lists_pkg_")
    def tearDown(self):
        shutil.rmtree(self.root,ignore_errors=True)
        shutil.rmtree(self.package,ignore_errors=True)
    def write(self,base,relative,text):
        path=os.path.join(base,*relative.split("/"))
        os.makedirs(os.path.dirname(path),exist_ok=True)
        with open(path,"w",encoding="utf-8") as handle:handle.write(text)
    def read(self,relative):
        with open(os.path.join(self.root,*relative.split("/")),encoding="utf-8") as handle:return handle.read()
    def test_docs_and_tools_are_copied_by_an_update(self):
        self.assertEqual(("Assets","Cores","UI","AI Template","Docs","tools"),service._ALLOWED_UPDATE_DIRS)
    def test_required_lists_stay_the_3_0_0_lists(self):
        self.assertEqual(("Assets","Cores","UI"),service._REQUIRED_UPDATE_DIRS)
        self.assertEqual(("LOYA_NG.py","RunLOYA.py","Requirements.json","Cores/Update/CurrentVersion.info","Cores/Update/apply_update.py","UI/windows/main.html"),service._REQUIRED_UPDATE_FILES)
        self.assertNotIn("Docs",service._REQUIRED_UPDATE_DIRS);self.assertNotIn("tools",service._REQUIRED_UPDATE_DIRS)
    def test_plan_names_are_single_top_level_folders(self):
        for name in service._ALLOWED_UPDATE_DIRS:
            self.assertFalse("/" in name or "\\" in name or name in apply_helper._SKIP_TOP_LEVEL,name)
    def test_owner_internal_documents_survive_a_docs_update(self):
        self.assertIn("Docs/Internal Documents",service._PRESERVE_UPDATE_PATHS)
        self.write(self.root,"Docs/IMPORT-FORMATS.md","old")
        self.write(self.root,"Docs/old-only.md","old")
        self.write(self.root,"Docs/Internal Documents/plan.md","private")
        self.write(self.package,"Docs/IMPORT-FORMATS.md","new")
        self.write(self.package,"Docs/Internal Documents/plan.md","from package")
        preserve=tuple(path.split("/",1)[1] for path in service._PRESERVE_UPDATE_PATHS if path.startswith("Docs/"))
        apply_helper._replace_dir(self.root,self.package,"Docs",preserve_paths=preserve)
        self.assertEqual(("new","private"),(self.read("Docs/IMPORT-FORMATS.md"),self.read("Docs/Internal Documents/plan.md")))
        self.assertFalse(os.path.exists(os.path.join(self.root,"Docs","old-only.md")))
    def test_tools_folder_is_replaced(self):
        self.write(self.root,"tools/old_helper.py","old")
        self.write(self.package,"tools/ci_checks.py","new")
        apply_helper._replace_dir(self.root,self.package,"tools")
        self.assertEqual("new",self.read("tools/ci_checks.py"))
        self.assertFalse(os.path.exists(os.path.join(self.root,"tools","old_helper.py")))
if __name__=="__main__":unittest.main()
