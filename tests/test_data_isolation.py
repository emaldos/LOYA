import os,re,unittest
from _isolate import IsolatedData,ROOT
from Cores.Bridge import api
from Cores.Services import ai_sessions_service,notes_service,quick_space_service,search_service
from Cores.Theme import tokens
ALLOWED={"Cores/common_db.py","Cores/Theme/tokens.py","Cores/Update/apply_update.py"}
HARD_CODED=re.compile(r"_(?:abs|root)\(\s*[\"']Data[\"']")
class DataIsolationTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData()
        self.dir=self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_every_data_path_stays_in_the_isolated_folder(self):
        paths={
            "api settings":api._settings_path(),
            "ai sessions":ai_sessions_service._sessions_dir(),
            "notes meta":notes_service._notes_meta_path(),
            "notes templates":notes_service._templates_path(),
            "notes settings":notes_service._settings_path(),
            "note images":notes_service._note_images_dir(),
            "quick space settings":quick_space_service._settings_path(),
            "quick space":quick_space_service._quick_space_path(),
            "search settings":search_service._settings_path(),
            "palette recent":search_service._palette_recent_path(),
            "appearance settings":tokens.SETTINGS_PATH,
        }
        root=os.path.realpath(self.dir)
        outside={name:path for name,path in paths.items() if os.path.commonpath([root,os.path.realpath(path)])!=root}
        self.assertEqual({},outside)
    def test_starring_a_command_writes_the_isolated_settings(self):
        search=api.SearchAPI()
        self.assertTrue(search.set_favorites(["CommandsNotes:41"],False))
        with open(os.path.join(self.dir,"settings.json"),encoding="utf-8") as handle:self.assertIn("CommandsNotes:41",handle.read())
    def test_the_real_paths_come_back_after_a_test(self):
        self.iso.stop()
        expected=os.path.realpath(os.path.join(ROOT,"Data","settings.json"))
        self.assertEqual(expected,os.path.realpath(tokens.SETTINGS_PATH))
        self.iso.start()
class NoHardCodedDataFolderTests(unittest.TestCase):
    def test_services_ask_common_db_for_the_data_folder(self):
        found=[]
        for folder,_directories,files in os.walk(os.path.join(ROOT,"Cores")):
            for name in files:
                if not name.endswith(".py"):continue
                path=os.path.join(folder,name)
                relative=os.path.relpath(path,ROOT).replace(os.sep,"/")
                if relative in ALLOWED:continue
                with open(path,encoding="utf-8") as handle:
                    for number,line in enumerate(handle,1):
                        if HARD_CODED.search(line):found.append(relative+":"+str(number))
        self.assertEqual([],found)
if __name__=="__main__":unittest.main()
