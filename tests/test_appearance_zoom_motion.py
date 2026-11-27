import json,os,re,shutil,tempfile,threading,unittest
from _isolate import ROOT
from Cores.Theme import tokens
try:
    from Cores.Bridge import api
except Exception:
    api=None
REDUCE_EXPRESSION='window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches?"reduce":"full"'
def read_ui(*parts):
    with open(os.path.join(ROOT,"UI",*parts),encoding="utf-8") as f:return f.read()
class AppearanceZoomMotionTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp(prefix="loya_zoom_")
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
    def test_defaults_for_users_who_never_chose(self):
        self.assertEqual((80,90,100,110,120,130,140,150),tokens.ZOOM_LEVELS)
        self.assertEqual(100,tokens.current_zoom())
        self.assertEqual("system",tokens.current_motion())
        self._write({"appearance":{"mode":"light","style":"classic"}})
        self.assertEqual(100,tokens.current_zoom())
        self.assertEqual("system",tokens.current_motion())
    def test_zoom_round_trip_keeps_every_other_key(self):
        self._write({"appearance":{"mode":"royal","theme":"royal","style":"classic","accent_a":"#14b8a6","accent_b":"#06b6d4"},"window":{"w":900},"terminal":{"font_size":14}})
        for level in tokens.ZOOM_LEVELS:
            self.assertTrue(tokens.set_zoom(level),level)
            self.assertEqual(level,tokens.current_zoom())
            self.assertEqual(level,self._read()["appearance"]["zoom"])
        d=self._read()
        self.assertEqual("classic",d["appearance"]["style"])
        self.assertEqual("royal",d["appearance"]["mode"])
        self.assertEqual("#06b6d4",d["appearance"]["accent_b"])
        self.assertEqual({"w":900},d["window"])
        self.assertEqual({"font_size":14},d["terminal"])
    def test_motion_round_trip_keeps_zoom(self):
        tokens.set_zoom(130)
        for motion in ("reduce","full","system"):
            self.assertTrue(tokens.set_motion(motion),motion)
            self.assertEqual(motion,tokens.current_motion())
            self.assertEqual(motion,self._read()["appearance"]["motion"])
        self.assertEqual(130,tokens.current_zoom())
        self.assertTrue(tokens.set_motion("  Reduce "))
        self.assertEqual("reduce",self._read()["appearance"]["motion"])
    def test_zoom_accepts_numbers_and_percent_text(self):
        self.assertTrue(tokens.set_zoom("120"))
        self.assertEqual(120,self._read()["appearance"]["zoom"])
        self.assertTrue(tokens.set_zoom(" 90% "))
        self.assertEqual(90,self._read()["appearance"]["zoom"])
        self.assertTrue(tokens.set_zoom(140.0))
        self.assertIs(type(self._read()["appearance"]["zoom"]),int)
    def test_invalid_values_are_rejected_and_change_nothing(self):
        tokens.set_zoom(110)
        tokens.set_motion("reduce")
        for bad in (None,"",True,False,70,160,105,"105","abc",1.1,110.5,"1e2",[110],{"zoom":110},-100):
            self.assertFalse(tokens.set_zoom(bad),bad)
        for bad in (None,"","off","auto",1,True,["reduce"],"reduce;x"):
            self.assertFalse(tokens.set_motion(bad),bad)
        self.assertEqual(110,tokens.current_zoom())
        self.assertEqual("reduce",tokens.current_motion())
    def test_corrupt_stored_values_fall_back(self):
        for stored in (170,"big",None,True,[120],12.5):
            self._write({"appearance":{"zoom":stored,"motion":stored}})
            self.assertEqual(100,tokens.current_zoom(),stored)
            self.assertEqual("system",tokens.current_motion(),stored)
        self._write({"appearance":"zoom"})
        self.assertEqual(100,tokens.current_zoom())
        with open(tokens.SETTINGS_PATH,"w",encoding="utf-8") as f:f.write("{not json")
        self.assertEqual(100,tokens.current_zoom())
        self.assertEqual("system",tokens.current_motion())
    def test_boot_script_applies_zoom_and_motion_before_first_paint(self):
        self.assertTrue(tokens.set_zoom(140))
        src=self._boot()
        self.assertIn('document.documentElement.setAttribute("data-zoom","140");\n',src)
        self.assertIn('document.documentElement.setAttribute("data-motion-setting","system");\n',src)
        self.assertIn("document.documentElement.setAttribute(\"data-motion\","+REDUCE_EXPRESSION+");\n",src)
        self.assertTrue(tokens.set_motion("reduce"))
        src=self._boot()
        self.assertIn('document.documentElement.setAttribute("data-motion","reduce");\n',src)
        self.assertNotIn("matchMedia",src)
        self.assertIn('"data-zoom","140"',src)
        self.assertTrue(tokens.set_motion("full"))
        self.assertIn('document.documentElement.setAttribute("data-motion","full");\n',self._boot())
        self.assertTrue(tokens.set_style("classic"))
        lines=self._boot().splitlines()
        self.assertEqual(['document.documentElement.setAttribute("data-style","classic");','document.documentElement.setAttribute("data-zoom","140");','document.documentElement.setAttribute("data-motion-setting","full");','document.documentElement.setAttribute("data-motion","full");'],lines)
    def test_render_boot_takes_explicit_values_and_ignores_bad_ones(self):
        self.assertIn('"data-zoom","80"',tokens.render_boot_js("glass",80,"reduce"))
        src=tokens.render_boot_js("glass",999,"neon")
        self.assertIn('"data-zoom","100"',src)
        self.assertIn('"data-motion-setting","system"',src)
        self.assertNotIn("999",src)
        self.assertNotIn("neon",src)
    def test_parallel_writers_do_not_drop_each_other(self):
        self._write({"appearance":{}})
        threads=[threading.Thread(target=tokens.set_zoom,args=(120,)),threading.Thread(target=tokens.set_motion,args=("reduce",)),threading.Thread(target=tokens.set_style,args=("classic",))]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        appearance=self._read()["appearance"]
        self.assertEqual((120,"reduce","classic"),(appearance.get("zoom"),appearance.get("motion"),appearance.get("style")))
    @unittest.skipIf(api is None,"bridge not importable here")
    def test_bridge_get_and_set(self):
        theme=api.ThemeAPI()
        self.assertEqual({"zoom":100,"levels":[80,90,100,110,120,130,140,150]},theme.zoom())
        self.assertEqual({"motion":"system","motions":["system","reduce","full"]},theme.motion())
        self.assertEqual(150,theme.set_zoom(150)["zoom"])
        self.assertEqual("reduce",theme.set_motion("reduce")["motion"])
        with self.assertRaises(ValueError):theme.set_zoom(200)
        with self.assertRaises(ValueError):theme.set_motion("slow")
        self.assertEqual(150,theme.zoom()["zoom"])
        self.assertEqual("reduce",theme.motion()["motion"])
    @unittest.skipIf(api is None,"bridge not importable here")
    def test_theme_namespace_stays_open_while_locked(self):
        self.assertIsNone(api._LOCK_OPEN.get("theme","missing"))
    def test_base_css_has_the_zoom_levels_and_one_global_reduce_rule(self):
        css=read_ui("css","base.css")
        for level in tokens.ZOOM_LEVELS:
            if level==100:continue
            self.assertIn('html[data-zoom="%d"]{zoom:%s}'%(level,("%g"%(level/100))),css,level)
        rule=re.search(r'html\[data-motion="reduce"\] \*,html\[data-motion="reduce"\] \*::before,html\[data-motion="reduce"\] \*::after\{([^}]*)\}',css)
        self.assertIsNotNone(rule)
        for declaration in ("animation-duration:0.01ms!important","animation-iteration-count:1!important","transition-duration:0.01ms!important","transition-delay:0s!important","animation-delay:0s!important"):
            self.assertIn(declaration,rule.group(1))
        self.assertIn(":root{--ui-vu:1}",css)
    def test_existing_reduced_motion_media_queries_stay(self):
        count=0
        for folder,_dirs,files in os.walk(os.path.join(ROOT,"UI","css")):
            for name in files:
                if name.endswith(".css"):
                    with open(os.path.join(folder,name),encoding="utf-8") as f:count+=f.read().count("@media (prefers-reduced-motion:reduce)")
        self.assertGreaterEqual(count,12)
    def test_viewport_units_follow_the_zoom(self):
        offenders=[]
        for folder,_dirs,files in os.walk(os.path.join(ROOT,"UI","css")):
            for name in files:
                if not name.endswith(".css") or name=="theme.css":continue
                with open(os.path.join(folder,name),encoding="utf-8") as f:
                    for number,line in enumerate(f,1):
                        if line.startswith(".ui-zoom-probe"):continue
                        for match in re.finditer(r"(?<![\w.#-])\d*\.?\d+v[hw](?![\w-])",line):
                            if not line[match.end():].startswith("*var(--ui-vu)"):offenders.append(f"{name}:{number}:{match.group(0)}")
        self.assertEqual([],offenders)
        self.assertRegex(read_ui("css","layout.css"),r"\.shell\{position:relative;width:100%;height:100%;")
        self.assertRegex(read_ui("css","windows","mini.css"),r"\.mini-shell\{position:relative;width:100%;height:100%;")
    def test_both_windows_load_the_zoom_helpers_after_the_nav_guard(self):
        for page in ("main.html","mini.html"):
            html=read_ui("windows",page)
            guard=html.index('<script src="../js/components/nav-guard.js"></script>')
            zoom=html.index('<script src="../js/components/ui-zoom.js"></script>')
            self.assertGreater(zoom,guard,page)
            self.assertLess(html.index("../js/appearance-boot.js"),html.index("</head>"),page)
            if page=="main.html":
                self.assertLess(zoom,html.index("components/titlebar.js"))
                self.assertLess(zoom,html.index("components/shortcuts.js"))
    def test_settings_page_offers_zoom_and_motion(self):
        html=read_ui("pages","settings.html")
        panel=html.split('data-tab-panel="appearance"')[1].split('data-tab-panel=')[0]
        zoom=re.search(r'<select id="setZoomSelect"[^>]*>(.*?)</select>',panel)
        self.assertIsNotNone(zoom)
        self.assertEqual([str(level) for level in tokens.ZOOM_LEVELS],re.findall(r'<option value="(\d+)">\1%</option>',zoom.group(1)))
        motion=re.search(r'<select id="setMotionSelect"[^>]*>(.*?)</select>',panel)
        self.assertIsNotNone(motion)
        self.assertEqual([("system","Follow system"),("reduce","Reduce"),("full","Full")],re.findall(r'<option value="(\w+)">([^<]+)</option>',motion.group(1)))
if __name__=="__main__":
    unittest.main()
