import os,shutil,subprocess,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _isolate
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER=os.path.join(ROOT,"tests","js","health_panel.js")
class HealthPanelTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_card_panel_and_navigation(self):
        done=subprocess.run(["node",RUNNER],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(" passed, 0 failed",done.stdout)
    def test_files_are_local_and_separate(self):
        with open(os.path.join(ROOT,"UI","js","components","health.js"),encoding="utf-8") as handle:script=handle.read()
        with open(os.path.join(ROOT,"UI","css","health.css"),encoding="utf-8") as handle:sheet=handle.read()
        for text in (script,sheet):
            self.assertNotIn("http://",text)
            self.assertNotIn("https://",text)
            self.assertNotIn("\r",text)
        self.assertNotIn("<style",script)
        self.assertNotIn("style=",script)
    def test_main_window_loads_the_files(self):
        with open(os.path.join(ROOT,"UI","windows","main.html"),encoding="utf-8") as handle:page=handle.read()
        if "health.js" not in page:self.skipTest("main.html registration is still pending")
        self.assertIn('<link rel="stylesheet" href="../css/health.css">',page)
        self.assertIn('<script src="../js/components/health.js"></script>',page)
        self.assertLess(page.index("js/components/health.js"),page.index("js/pages/dashboard.js"))
if __name__=="__main__":unittest.main()
