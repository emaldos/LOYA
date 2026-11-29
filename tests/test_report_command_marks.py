import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import html,json,re,subprocess,sys,unittest,zipfile
from _isolate import IsolatedData,ROOT
from Cores.Services import report_ai,report_export,report_import,reports_service
COMMAND="awk '{!print}' {File} {{=Host}} ${!arr} {IPv4}"
SENT="awk '{print}' {File} {{Host}} ${!arr} {IPv4}"
CODE="<pre>keep {!this} and {=that}</pre>"
def block(command):return '<figure class="rpt-cmd" data-type="bash" data-cat="Recon"><figcaption>Title</figcaption><p>About</p><pre>'+html.escape(command,quote=False)+"</pre></figure>"
def marks(text):return re.findall(r"(?<!\$)\{[!=][A-Za-z]+\}",text)
class ReportMarkTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        report=reports_service.create_report({"title":"Marked"})
        self.report_id=report["id"]
        self.section_id=reports_service.add_section(self.report_id,{"kind":"custom","title":"Commands","content":"<p>Before</p>"+block(COMMAND)+"<p>After</p>"})["id"]
        self.finding_id=reports_service.add_finding(self.report_id,{"title":"Finding","severity":"high"})["id"]
        for field in ("description","impact","steps","remediation"):reports_service.update_finding(self.finding_id,{field:"<p>"+field+"</p>"+block(COMMAND)})
    def tearDown(self):self.iso.stop()
    def report(self,report_id=None):return reports_service.get_report(report_id or self.report_id)
    def section(self,report=None):return next(section for section in (report or self.report())["sections"] if "rpt-cmd" in section["content"])
    def rich_fields(self,report=None):
        report=report or self.report()
        return [self.section(report)["content"]]+[report["findings"][0][field] for field in ("description","impact","steps","remediation")]
    def assert_kept(self,report=None):
        for content in self.rich_fields(report):self.assertEqual(["{!print}","{=Host}"],marks(html.unescape(content)),content)
    def test_saved_reopened_and_edited_blocks_keep_their_marks(self):
        self.assert_kept()
        reports_service.update_section(self.section_id,{"content":self.section()["content"].replace("After","Edited")})
        self.assertIn("Edited",self.section()["content"])
        self.assert_kept()
        reports_service.update_report(self.report_id,{"title":"New title"})
        self.assert_kept()
    def test_every_export_shows_the_command_without_marks(self):
        report=self.report()
        for fmt in ("pdf","docx","html","markdown","csv","xlsx","sarif"):
            with self.subTest(format=fmt):
                path=os.path.join(self.dir,"out."+report_export.FORMAT_BY_ID[fmt]["ext"])
                report_export.render(report,fmt,path)
                self.assertGreater(os.path.getsize(path),0)
                if fmt=="pdf":continue
                if fmt in ("docx","xlsx","markdown"):
                    with zipfile.ZipFile(path) as archive:text="".join(archive.read(name).decode("utf-8","replace") for name in archive.namelist() if name.endswith((".xml",".md")))
                else:
                    with open(path,encoding="utf-8-sig") as handle:text=handle.read()
                text=html.unescape(re.sub(r"<[^>]*>","",text) if fmt in ("docx","xlsx") else text)
                self.assertEqual([],marks(text))
                self.assertIn("{print}",text.replace("\\",""))
    def test_the_document_every_writer_gets_has_no_marks(self):
        doc=report_export.prepare(self.report())
        def shown(value):
            if isinstance(value,dict):return {key:shown(item) for key,item in value.items() if key!="raw"}
            return [shown(item) for item in value] if isinstance(value,(list,tuple)) else value if isinstance(value,(str,int,float,bool)) or value is None else ""
        text=json.dumps(shown(doc))
        self.assertEqual([],marks(text))
        self.assertIn("{print}",text)
        self.assertEqual([],marks(report_export.build_html(self.report())))
    def test_a_code_block_is_not_a_command_block(self):
        reports_service.update_section(self.section_id,{"content":CODE+block(COMMAND)})
        text=report_export.rich_text(self.section()["content"])
        self.assertIn("keep {!this} and {=that}",text)
        self.assertIn(SENT,text)
    def test_the_loya_export_keeps_the_marks_and_imports_them(self):
        path=os.path.join(self.dir,"report.json")
        report_export.render(self.report(),"json",path)
        with open(path,encoding="utf-8") as handle:data=json.load(handle)
        imported=report_import.import_reports(data)["report_ids"][0]
        self.assert_kept(self.report(imported))
        bundle=os.path.join(self.dir,"bundle.json")
        report_export.render_many([self.report()],"json",bundle)
        with open(bundle,encoding="utf-8") as handle:data=json.load(handle)
        self.assert_kept(self.report(report_import.import_reports(data)["report_ids"][0]))
    def test_duplicate_version_and_restore_keep_the_marks(self):
        copy=reports_service.duplicate_report(self.report_id)
        self.assert_kept(self.report(copy["id"]))
        reports_service.version_create(self.report_id,"one")
        version=reports_service.versions(self.report_id)[0]["id"]
        reports_service.update_section(self.section_id,{"content":block("echo {print}")})
        reports_service.version_restore(self.report_id,version)
        self.assert_kept()
    def compare(self,command):
        reports_service.version_create(self.report_id,"one")
        version=reports_service.versions(self.report_id)[0]["id"]
        reports_service.update_section(self.section_id,{"content":"<p>Before</p>"+block(command)+"<p>After</p>"})
        return reports_service.version_compare(self.report_id,version,"current")
    def test_compare_shows_no_marks(self):
        shown=json.dumps(self.compare(COMMAND.replace("{IPv4}","{Other}")))
        self.assertEqual([],marks(shown))
        self.assertIn("{Other}",shown)
        self.assertNotIn("(not an element)",shown)
    def test_compare_says_when_only_the_choice_changed(self):
        result=self.compare(COMMAND.replace("{!print}","{print}"))
        changed=[section for section in result["sections"] if section["state"]=="changed"]
        self.assertEqual([["content"]],[section["changes"] for section in changed])
        shown=json.dumps(changed)
        self.assertEqual([],marks(shown))
        self.assertIn("(not",re.sub(r"\s+"," ",shown))
    def test_compare_of_the_same_text_is_the_same(self):self.assertTrue(self.compare(COMMAND)["same"])
    def test_findings_compare_shows_no_marks(self):
        reports_service.version_create(self.report_id,"one")
        version=reports_service.versions(self.report_id)[0]["id"]
        reports_service.update_finding(self.finding_id,{"steps":block(COMMAND.replace("{=Host}","{Host}"))})
        rows=reports_service.version_compare(self.report_id,version,"current")["findings"][0]["fields"]
        self.assertEqual(["steps"],[row["field"] for row in rows])
        self.assertEqual([],marks(json.dumps(rows)))
    def test_text_for_the_ai_has_no_marks(self):
        for fmt in ("markdown","html","json","csv","sarif"):
            content=report_ai.export_text(self.report_id,fmt)["content"]
            self.assertEqual([],marks(html.unescape(content)),fmt)
            self.assertIn("{print}",content.replace("\\",""),fmt)
        self.assertIn(SENT,report_ai.plain(self.section()["content"]))
        self.assert_kept()
    def test_only_the_command_of_a_command_block_changes(self):
        rich="<p>{!a}</p>"+CODE+block("x {!b} <i> & {=c}")+'<figure class="rpt-ev"><pre>{!d}</pre></figure>'
        self.assertEqual("<p>{!a}</p>"+CODE+block("x {b} <i> & {c}")+'<figure class="rpt-ev"><pre>{!d}</pre></figure>',reports_service.shown_rich(rich))
        for broken in ('<figure class="rpt-cmd">','<figure class="rpt-cmd"></figure>','<figure class="rpt-cmd"><pre>{!a}</figure>','<figure class="rpt-cmd"><pre','',None):self.assertEqual(broken or "",reports_service.shown_rich(broken))
    def test_hostile_text_finishes(self):
        code="from Cores.Services import reports_service as r\nfor unit in ('<figure class=\"rpt-cmd\">','<figure class=\"rpt-cmd\"><pre>','<figure class=\"rpt-cmd\"><pre>{!a}</pre></figure>','<figure class=\"rpt-cmd\"><pre><'):r.shown_rich(unit*(300000//len(unit)))\nprint('done')"
        child=subprocess.run([sys.executable,"-B","-c",code],cwd=ROOT,capture_output=True,text=True,timeout=600)
        self.assertEqual("done",child.stdout.strip(),child.stderr[-300:])
if __name__=="__main__":unittest.main()
