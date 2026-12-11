import os,sys,json,shutil,subprocess,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _isolate
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(1,ROOT)
RUNNERS=("osint_graph.js","osint_timeline.js")
SOURCES=(("UI","js","components","osint-graph-core.js"),("UI","js","components","osint-graph.js"),("UI","js","pages","osint_timeline_core.js"),("UI","js","pages","osint_timeline.js"))
ICONS=("zoom-in","zoom-out","path","labels","derived","expand")
class OsintGraphViewTest(unittest.TestCase):
    def _run(self,name):
        done=subprocess.run(["node",os.path.join(ROOT,"tests","js",name)],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_graph_logic_runner_passes(self):self._run("osint_graph.js")
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_timeline_logic_runner_passes(self):self._run("osint_timeline.js")
    def test_every_file_is_there_with_unix_line_ends(self):
        paths=[os.path.join(ROOT,*parts) for parts in SOURCES]+[os.path.join(ROOT,"tests","js",name) for name in RUNNERS]+[os.path.join(ROOT,"Assets","icons","osint",name+".svg") for name in ICONS]
        for path in paths:
            with open(path,"rb") as handle:data=handle.read()
            self.assertTrue(data,path)
            self.assertNotIn(b"\r",data,path)
            self.assertNotIn(b"\n\n",data,path)
            self.assertNotIn("\u2014".encode("utf-8"),data,path)
            self.assertNotIn("\u2013".encode("utf-8"),data,path)
    def test_the_panes_never_build_html_from_data(self):
        for parts in SOURCES:
            with open(os.path.join(ROOT,*parts),encoding="utf-8") as handle:text=handle.read()
            for word in ("innerHTML","outerHTML","insertAdjacentHTML","document.write","http://","https://"):self.assertNotIn(word,text,parts[-1])
    def test_icons_are_local_and_have_no_script(self):
        with open(os.path.join(ROOT,"UI","css","pages","osint.css"),encoding="utf-8") as handle:css=handle.read()
        for name in ICONS:
            self.assertIn("Assets/icons/osint/"+name+".svg",css,name)
            with open(os.path.join(ROOT,"Assets","icons","osint",name+".svg"),encoding="utf-8") as handle:svg=handle.read()
            for word in ("<script","href","onload","<foreignObject","url("):self.assertNotIn(word,svg,name)
    def test_the_graph_rules_have_no_motion_and_no_viewport_units(self):
        with open(os.path.join(ROOT,"UI","css","pages","osint.css"),encoding="utf-8") as handle:lines=[line for line in handle.read().split("\n") if line.startswith((".osg",".otl",".icon-osg"))]
        self.assertGreater(len(lines),100)
        for line in lines:
            for word in ("animation","transition","vh","vw","@import","expression("):self.assertNotIn(word,line,line[:60])
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_the_graph_speaks_the_words_of_the_service(self):
        try:
            from Cores.Services.osint import model,graph,view,merged
        except ImportError:self.skipTest("the osint service is not in this tree")
        refs=["rec:employees:r_0123456789ab","val:employees.work_emails:v_0123456789ab","tgt:t-1.x","loot:12","ev:abc","fnd:a:b","note:5","rec:Employees:r_0123456789ab","cluster:person","rec:employees:r_1","","tgt:"+"a"*121,"x"]
        script="const g=require('./UI/js/components/osint-graph-core.js'),t=require('./UI/js/pages/osint_timeline_core.js');console.log(JSON.stringify({nodesDefault:g.OGC_NODES_DEFAULT,nodesMax:g.OGC_NODES_MAX,hops:g.OGC_HOPS_MAX,pins:g.OGC_PINS_MAX,hostRelations:g.OGC_HOST_RELATIONS,kinds:Object.keys(g.OGC_KINDS),origins:Object.keys(g.OGC_ORIGIN_STYLES),statuses:Object.keys(g.OGC_PATH_MESSAGES),options:Object.keys(g.ogcRequest({reveal:true,maxNodes:10})),refs:JSON.parse(process.argv[1]).map((ref)=>g.OGC_REF_PATTERN.test(ref)),timelineMax:t.OTC_ITEMS_MAX,changes:Object.keys(t.OTC_CHANGES)}))"
        done=subprocess.run(["node","-e",script,json.dumps(refs)],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=60)
        self.assertEqual(done.returncode,0,done.stderr)
        mine=json.loads(done.stdout)
        self.assertEqual(mine["nodesDefault"],graph.NODES_MAX)
        self.assertEqual(mine["nodesMax"],graph.NODES_HARD_MAX)
        self.assertEqual(mine["hops"],graph.HOPS_MAX)
        self.assertEqual(mine["pins"],graph.LAYOUT_PINS_MAX)
        self.assertEqual(set(model.ENTITY_TYPES)-set(mine["kinds"]),set())
        self.assertEqual(set(model.ORIGINS)-set(mine["origins"]),set())
        self.assertIn(merged.HOST_ORIGIN,mine["origins"])
        self.assertEqual(set(merged.HOST_RELATIONS.values()),set(mine["hostRelations"]))
        self.assertEqual({relation:merged.RELATION_LABELS[relation] for relation in merged.HOST_RELATIONS.values()},mine["hostRelations"])
        self.assertEqual(set(merged.HOST_TYPES.values())-set(mine["kinds"]),set())
        self.assertEqual(set(mine["statuses"]),{"found","no_match","limit_reached"})
        self.assertEqual(set(mine["options"])-set(merged.OPTION_KEYS),set())
        self.assertEqual(mine["refs"],[graph.pin_ref(ref) for ref in refs])
        self.assertEqual(mine["timelineMax"],view.TIMELINE_MAX)
        try:
            from Cores.Services.osint import history
            self.assertEqual(mine["changes"],list(history.CHANGES))
        except ImportError:pass
if __name__=="__main__":unittest.main()
