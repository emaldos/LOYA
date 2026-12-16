import json,os,shutil,tempfile,threading,unittest
from _isolate import ROOT
from Cores.Theme import tokens
try:
    from Cores.Bridge import api
except Exception:
    api=None
DEFAULT_LINES=['document.documentElement.setAttribute("data-style","glass");','document.documentElement.setAttribute("data-zoom","100");','document.documentElement.setAttribute("data-motion-setting","system");','document.documentElement.setAttribute("data-motion",window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches?"reduce":"full");']
class AppearanceBackgroundTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp(prefix="loya_background_")
        self._paths=(tokens.SETTINGS_PATH,tokens.BOOT_JS_PATH)
        tokens.SETTINGS_PATH=os.path.join(self.dir,"settings.json")
        tokens.BOOT_JS_PATH=os.path.join(self.dir,"appearance-boot.js")
    def tearDown(self):
        tokens.SETTINGS_PATH,tokens.BOOT_JS_PATH=self._paths
        shutil.rmtree(self.dir,ignore_errors=True)
    def _write(self,d):
        with open(tokens.SETTINGS_PATH,"w",encoding="utf-8") as f:json.dump(d,f)
    def _read(self):
        with open(tokens.SETTINGS_PATH,encoding="utf-8") as f:return json.load(f)
    def _boot(self):
        with open(tokens.BOOT_JS_PATH,encoding="utf-8") as f:return f.read()
    def test_default_is_calm_for_users_who_never_chose(self):
        expected={"style":"calm","intensity":60,"speed":50,"pointer":True}
        self.assertEqual(expected,tokens.current_background())
        self._write({"appearance":{"mode":"light","style":"classic","zoom":120}})
        self.assertEqual(expected,tokens.current_background())
        self.assertEqual(("calm","aurora","constellation","grid","matrix","noise","none"),tokens.BACKGROUND_STYLES)
    def test_default_background_leaves_the_boot_script_unchanged(self):
        self.assertEqual(DEFAULT_LINES,tokens.render_boot_js().splitlines())
        self.assertTrue(tokens.set_background({"style":"calm","intensity":60,"speed":50,"pointer":True}))
        self.assertEqual(DEFAULT_LINES,self._boot().splitlines())
    def test_saved_background_is_applied_before_first_paint(self):
        self.assertTrue(tokens.set_background({"style":"constellation","intensity":35,"speed":80,"pointer":False}))
        self.assertEqual({"style":"constellation","intensity":35,"speed":80,"pointer":False},self._read()["appearance"]["background"])
        lines=self._boot().splitlines()
        self.assertEqual(DEFAULT_LINES,lines[:4])
        self.assertEqual(['document.documentElement.setAttribute("data-background","constellation");','document.documentElement.setAttribute("data-background-intensity","35");','document.documentElement.setAttribute("data-background-speed","80");','document.documentElement.setAttribute("data-background-pointer","off");','document.documentElement.style.setProperty("--background-strength","0.35");'],lines[4:])
        self.assertTrue(self._boot().endswith("\n"))
        self.assertNotIn("\r",self._boot())
    def test_partial_updates_keep_the_other_values(self):
        self.assertTrue(tokens.set_background({"style":"grid"}))
        self.assertTrue(tokens.set_background({"intensity":90}))
        self.assertTrue(tokens.set_background({"pointer":False}))
        self.assertEqual({"style":"grid","intensity":90,"speed":50,"pointer":False},tokens.current_background())
        self.assertTrue(tokens.set_background({"style":"  Aurora ","speed":"20"}))
        self.assertEqual({"style":"aurora","intensity":90,"speed":20,"pointer":False},tokens.current_background())
        self.assertTrue(tokens.set_background({"intensity":250,"speed":-4}))
        self.assertEqual((100,0),(tokens.current_background()["intensity"],tokens.current_background()["speed"]))
    def test_bad_values_are_refused_and_change_nothing(self):
        self.assertTrue(tokens.set_background({"style":"matrix","intensity":30}))
        before=self._read()
        for bad in (None,"matrix",["matrix"],{"style":"neon"},{"style":7},{"intensity":"lots"},{"speed":True},{"intensity":float("nan")},{"pointer":"yes"},{"pointer":1}):
            self.assertFalse(tokens.set_background(bad),bad)
        self.assertEqual(before,self._read())
    def test_a_damaged_setting_reads_as_the_default(self):
        for damaged in ("aurora",7,[],{"style":"neon","intensity":"x","speed":None,"pointer":"on"}):
            self._write({"appearance":{"background":damaged}})
            self.assertEqual({"style":"calm","intensity":60,"speed":50,"pointer":True},tokens.current_background(),damaged)
        self._write({"appearance":{"background":{"style":"noise","intensity":300}}})
        self.assertEqual({"style":"noise","intensity":100,"speed":50,"pointer":True},tokens.current_background())
    def test_boot_values_cannot_carry_script(self):
        self._write({"appearance":{"background":{"style":'calm");alert(1);//',"intensity":'5");alert(1);//',"speed":"9e9"}}})
        src=tokens.render_boot_js()
        self.assertNotIn("alert",src)
        self.assertEqual(DEFAULT_LINES,src.splitlines())
    def test_other_appearance_settings_survive_and_the_writers_do_not_race(self):
        self._write({"appearance":{"mode":"royal","style":"classic","zoom":130,"motion":"reduce","accent_a":"#14b8a6","accent_b":"#06b6d4"},"other":{"kept":True}})
        self.assertTrue(tokens.set_background({"style":"noise"}))
        threads=[threading.Thread(target=tokens.set_zoom,args=(120,)),threading.Thread(target=tokens.set_background,args=({"intensity":45},)),threading.Thread(target=tokens.set_motion,args=("full",))]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        data=self._read()
        self.assertEqual({"kept":True},data["other"])
        self.assertEqual(("royal","classic",120,"full","#14b8a6"),tuple(data["appearance"][key] for key in ("mode","style","zoom","motion","accent_a")))
        self.assertEqual({"style":"noise","intensity":45,"speed":50,"pointer":True},data["appearance"]["background"])
        self.assertIn('"data-background","noise"',self._boot())
        self.assertIn('"data-zoom","120"',self._boot())
    def test_render_boot_takes_an_explicit_background(self):
        src=tokens.render_boot_js("glass",100,"full",{"style":"grid","intensity":10,"speed":5,"pointer":True})
        self.assertIn('"data-background","grid"',src)
        self.assertIn('"--background-strength","0.10"',src)
        self.assertIn('"data-background-pointer","on"',src)
    @unittest.skipIf(api is None,"bridge not importable")
    def test_bridge_reads_and_saves(self):
        theme=api.ThemeAPI()
        state=theme.background()
        self.assertEqual("calm",state["style"])
        self.assertEqual(list(tokens.BACKGROUND_STYLES),state["styles"])
        saved=theme.set_background({"style":"matrix","intensity":25,"speed":60,"pointer":False})
        self.assertEqual(("matrix",25,60,False),(saved["style"],saved["intensity"],saved["speed"],saved["pointer"]))
        self.assertEqual("matrix",theme.background()["style"])
        with self.assertRaises(ValueError):theme.set_background({"style":"lava"})
        with self.assertRaises(ValueError):theme.set_background("matrix")
        self.assertEqual("matrix",theme.background()["style"])
    def test_main_window_loads_the_layer_and_the_boot_script_first(self):
        with open(os.path.join(ROOT,"UI","windows","main.html"),encoding="utf-8") as f:html=f.read()
        self.assertLess(html.index("../css/background.css"),html.index("../js/appearance-boot.js"))
        self.assertLess(html.index("../js/appearance-boot.js"),html.index("</head>"))
        self.assertLess(html.index('id="appBackground"'),html.index('id="root"'))
        self.assertNotIn('class="blob',html)
if __name__=="__main__":
    unittest.main()
