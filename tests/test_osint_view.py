import os,sys,json,shutil,subprocess,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _isolate
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(1,ROOT)
RUNNERS=("osint_view.js","osint_review.js","osint_quick_add.js")
PAGES=("osint_core.js","osint_review_core.js","osint_quick_add_core.js","osint_view.js","osint_table.js","osint_detail.js","osint_review.js","osint_quick_add.js","osint_data_area.js")
class OsintViewTest(unittest.TestCase):
    def _run(self,name):
        done=subprocess.run(["node",os.path.join(ROOT,"tests","js",name)],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_view_logic_runner_passes(self):self._run("osint_view.js")
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_review_logic_runner_passes(self):self._run("osint_review.js")
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_quick_add_logic_runner_passes(self):self._run("osint_quick_add.js")
    def test_every_file_of_the_view_is_there_with_unix_line_ends(self):
        paths=[os.path.join(ROOT,"UI","js","pages",name) for name in PAGES]+[os.path.join(ROOT,"UI","css","pages","osint.css")]+[os.path.join(ROOT,"tests","js",name) for name in RUNNERS]
        for path in paths:
            with open(path,"rb") as handle:data=handle.read()
            self.assertTrue(data,path)
            self.assertNotIn(b"\r",data,path)
            self.assertNotIn("\u2014".encode("utf-8"),data,path)
            self.assertNotIn("\u2013".encode("utf-8"),data,path)
    def test_the_view_never_builds_html_from_data(self):
        for name in PAGES:
            with open(os.path.join(ROOT,"UI","js","pages",name),encoding="utf-8") as handle:text=handle.read()
            for word in ("innerHTML","outerHTML","insertAdjacentHTML","document.write"):self.assertNotIn(word,text,name)
    def test_icons_are_local_files(self):
        folder=os.path.join(ROOT,"Assets","icons","osint")
        names=[name for name in os.listdir(folder) if name.endswith(".svg")]
        self.assertGreater(len(names),20)
        css=""
        for sheet in ("osint.css","osint_studio.css"):
            with open(os.path.join(ROOT,"UI","css","pages",sheet),encoding="utf-8") as handle:css+=handle.read()
        self.assertNotIn("http",css)
        for name in names:self.assertIn("Assets/icons/osint/"+name,css,name)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_the_view_speaks_the_words_of_the_service(self):
        try:
            from Cores.Services.osint import model,held,policy,quick,merged
        except ImportError:self.skipTest("the osint service is not in this tree")
        extra=["person Jane Example works-for company Example Corp","account github:jexample","person \"Jane \\ O'Neil\"","person 'Jane \"JJ\" Example'","host 2001:db8::1","leak Example2024"]
        script="const c=require('./UI/js/pages/osint_core.js'),r=require('./UI/js/pages/osint_review_core.js'),q=require('./UI/js/pages/osint_quick_add_core.js');const lines=q.OQC_EXAMPLES.concat(JSON.parse(process.argv[1]));console.log(JSON.stringify({types:c.OSC_TYPES.map((t)=>t.id),personal:c.OSC_TYPES.filter((t)=>t.personal).map((t)=>t.id),relations:c.OSC_RELATIONS,symmetric:c.OSC_SYMMETRIC,confidence:c.OSC_CONFIDENCE.map((l)=>l.id),origins:c.OSC_ORIGINS.map((o)=>o.id),held:Object.keys(r.ORC_REASONS),keep:r.ORC_KEEP_REASONS.map((k)=>k.id),quickRelations:q.OQC_RELATIONS,wireKinds:Object.values(q.OQC_WIRE),aliases:Object.keys(q.OQC_KINDS),lineMax:q.OQC_LINE_MAX,lines:lines.map((line)=>[q.oqcParse(line).parts.map((part)=>part.value),q.oqcWireLine(line)])}))"
        done=subprocess.run(["node","-e",script,json.dumps(extra)],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=60)
        self.assertEqual(done.returncode,0,done.stderr)
        mine=json.loads(done.stdout)
        self.assertEqual(set(model.ENTITY_TYPES)-set(mine["types"]),set())
        self.assertEqual(set(model.PERSONAL_TYPES)-{"breach"},set(mine["personal"])-{"credential"})
        self.assertEqual(mine["relations"],list(model.RELATIONS))
        self.assertEqual(mine["quickRelations"],list(model.RELATIONS))
        self.assertEqual(mine["symmetric"],list(model.SYMMETRIC_RELATIONS))
        self.assertEqual(mine["confidence"],list(model.CONFIDENCE_LEVELS))
        self.assertEqual(mine["origins"],list(model.ORIGINS)+[merged.HOST_ORIGIN])
        self.assertEqual(set(mine["held"])-{"unchecked"},set(held.REASONS))
        self.assertEqual(mine["keep"],list(policy.KEEP_REASONS))
        self.assertEqual(mine["lineMax"],quick.LINE_MAX)
        self.assertEqual(set(mine["aliases"])-set(quick.TYPE_ALIASES),set())
        for word in mine["wireKinds"]:self.assertIn(word,quick.TYPE_ALIASES)
        for values,wire in mine["lines"]:
            self.assertTrue(wire,values)
            parsed=quick.parse(wire)
            got=[parsed["subject"]["value"]]+([parsed["object"]["value"]] if parsed["object"] else [])
            self.assertEqual(got,[model.text(value,300) for value in values],wire)
if __name__=="__main__":unittest.main()
