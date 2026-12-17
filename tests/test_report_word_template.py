import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import io,re,shutil,zipfile,tempfile,unittest
from _isolate import IsolatedData
import _report_fixture as fx
from Cores.Services import report_export as rx
from Cores.Services import report_export_word_template as wt
from unittest import mock
def setUpModule():
    global _parser_patch
    _parser_patch=mock.patch.object(wt,"libxml_version",lambda:wt.LIBXML_SAFE_VERSION)
    _parser_patch.start()
def tearDownModule():_parser_patch.stop()
W="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
def template_bytes():
    from docx import Document
    document=Document()
    document.sections[0].header.paragraphs[0].text="{{company}} for {{client}}"
    paragraph=document.add_paragraph();paragraph.add_run("Client: {{cli");paragraph.add_run("ent}} on ");bold=paragraph.add_run("{{");bold.bold=True;paragraph.add_run("report_date}} {{not_a_field}}")
    document.add_paragraph("Critical findings: {{critical_count}} of {{total_findings}}")
    document.add_paragraph("{{severity_table}}")
    table=document.add_table(rows=2,cols=4)
    for index,label in enumerate(("ID","Title","Severity","CVSS")):table.rows[0].cells[index].text=label
    for index,value in enumerate(("{{#findings}}{{finding.id}}","{{finding.title}}","{{finding.severity}}","{{finding.cvss}}{{/findings}}")):table.rows[1].cells[index].text=value
    document.add_paragraph("{{#findings}}")
    document.add_paragraph("Finding {{finding.id}}: {{finding.remediation}}")
    document.add_paragraph("{{/findings}}")
    document.add_paragraph("{{section.executive_summary}}")
    document.add_paragraph("{{sections}}")
    buffer=io.BytesIO();document.save(buffer)
    return buffer.getvalue()
def repack(data,add=None,drop=(),replace=None):
    source=zipfile.ZipFile(io.BytesIO(data));output=io.BytesIO()
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as archive:
        for info in source.infolist():
            if info.filename in drop:continue
            body=source.read(info)
            if replace and info.filename in replace:body=replace[info.filename](body)
            archive.writestr(info.filename,body)
        for name,body in (add or {}).items():archive.writestr(name,body)
    return output.getvalue()
class InspectTests(unittest.TestCase):
    def setUp(self):self.data=template_bytes()
    def test_placeholders_found_across_runs_and_unknown_listed(self):
        found=wt.inspect(self.data,"report.docx")
        self.assertIn("{{client}}",found["placeholders"]);self.assertIn("{{report_date}}",found["placeholders"]);self.assertIn("{{company}}",found["placeholders"])
        self.assertEqual(["{{not_a_field}}"],found["unknown"])
        self.assertEqual([],found["warnings"])
    def test_rejects_macro_files_and_parts(self):
        with self.assertRaisesRegex(ValueError,"Macro-enabled"):wt.inspect(self.data,"report.docm")
        with self.assertRaisesRegex(ValueError,"macros"):wt.inspect(repack(self.data,{"word/vbaProject.bin":b"\x00"*10}),"report.docx")
        macro_type=lambda body:body.replace(wt.DOCUMENT_TYPE.encode(),b"application/vnd.ms-word.document.macroEnabled.main+xml")
        with self.assertRaisesRegex(ValueError,"macro"):wt.inspect(repack(self.data,replace={"[Content_Types].xml":macro_type}),"report.docx")
        with self.assertRaisesRegex(ValueError,"embedded objects"):wt.inspect(repack(self.data,{"word/embeddings/oleObject1.bin":b"x"}),"report.docx")
        with self.assertRaisesRegex(ValueError,"does not accept"):wt.inspect(repack(self.data,{"word/strange/thing.xml":b"<a/>"}),"report.docx")
    def test_rejects_unsafe_packages(self):
        with self.assertRaisesRegex(ValueError,"not a Word document"):wt.inspect(b"plain text, not a zip","report.docx")
        with self.assertRaisesRegex(ValueError,"Choose a Word template"):wt.inspect(self.data,"report.pdf")
        with self.assertRaisesRegex(ValueError,"unsafe part name"):wt.inspect(repack(self.data,{"../evil.xml":b"<a/>"}),"report.docx")
        with self.assertRaisesRegex(ValueError,"zip bomb"):wt.inspect(repack(self.data,{"word/media/image9.png":b"\x00"*(4*1024*1024)}),"report.docx")
        with self.assertRaisesRegex(ValueError,"larger than"):wt.inspect(b"PK"+b"\x00"*(wt.MAX_FILE_BYTES),"report.docx")
        dtd=lambda body:body.replace(b"<w:styles",b"<!DOCTYPE x [<!ENTITY a \"aaaa\">]><w:styles",1)
        with self.assertRaisesRegex(ValueError,"DTD"):wt.inspect(repack(self.data,replace={"word/styles.xml":dtd}),"report.docx")
    def test_external_relationships_are_rejected_or_removed(self):
        rels="word/_rels/document.xml.rels"
        ole=lambda body:body.replace(b"</Relationships>",b'<Relationship Id="rIdX" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/oleObject" Target="file:///C:/evil.bin" TargetMode="External"/></Relationships>')
        with self.assertRaisesRegex(ValueError,"outside file"):wt.inspect(repack(self.data,replace={rels:ole}),"report.docx")
        link=lambda body:body.replace(b"</Relationships>",b'<Relationship Id="rIdH" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.com/" TargetMode="External"/></Relationships>')
        self.assertTrue(wt.inspect(repack(self.data,replace={rels:link}),"report.docx")["data"])
        settings_rels=b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate" Target="file:///C:/Users/x/Normal.dotm" TargetMode="External"/></Relationships>'
        attach=lambda body:body.replace(b"</w:settings>",b'<w:attachedTemplate r:id="rId1"/></w:settings>') if b'xmlns:r=' in body else body.replace(b"<w:settings ",b'<w:settings xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ',1).replace(b"</w:settings>",b'<w:attachedTemplate r:id="rId1"/></w:settings>')
        found=wt.inspect(repack(self.data,{"word/_rels/settings.xml.rels":settings_rels},replace={"word/settings.xml":attach}),"report.docx")
        self.assertTrue(found["warnings"])
        with zipfile.ZipFile(io.BytesIO(found["data"])) as archive:
            self.assertNotIn(b"attachedTemplate",archive.read("word/settings.xml"))
            self.assertNotIn(b"Normal.dotm",archive.read("word/_rels/settings.xml.rels"))
            self.assertIn(b"mc:Ignorable",archive.read("word/settings.xml"))
class TemplateExportTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start();self.tmp=tempfile.mkdtemp(prefix="loya_tpl_")
        self.saved=wt.import_bytes(template_bytes(),"Client Template.docx")
    def tearDown(self):
        self.iso.stop();shutil.rmtree(self.tmp,ignore_errors=True)
    def render(self,options=None,name="out.docx"):
        path=os.path.join(self.tmp,name)
        rx.render(fx.report(),"docx",path,dict({"word_template":self.saved["id"]},**(options or {})))
        return path
    def test_storage_list_rename_delete(self):
        self.assertEqual("Client Template",self.saved["name"]);self.assertEqual(["{{not_a_field}}"],self.saved["unknown"])
        self.assertEqual([self.saved["id"]],[t["id"] for t in wt.list_templates()])
        self.assertEqual("Renamed",wt.rename(self.saved["id"],"Renamed")["name"])
        self.assertTrue(wt.data_of(self.saved["id"]).startswith(b"PK"))
        wt.delete(self.saved["id"]);self.assertEqual([],wt.list_templates())
        with self.assertRaisesRegex(ValueError,"not found"):self.render()
    def test_export_fills_scalars_loops_and_blocks(self):
        from docx import Document
        path=self.render()
        document=Document(path)
        texts=[p.text for p in document.paragraphs]
        self.assertIn("Client: ACME Corp on 2026-11-23 {{not_a_field}}",texts)
        self.assertIn("Critical findings: 1 of 5",texts)
        self.assertEqual("RedTeam Ltd for ACME Corp",document.sections[0].header.paragraphs[0].text)
        self.assertFalse(any("{{#findings}}" in t or "{{/findings}}" in t or "{{sections}}" in t or "{{finding." in t for t in texts))
        self.assertEqual(5,sum(1 for t in texts if re.match(r"^Finding F-0\d: ",t)))
        self.assertIn("Finding F-01: Use parameterised queries. Validate input server-side. Apply least privilege to the database account.",texts)
        loop=[t for t in document.tables if t.rows[0].cells[0].text=="ID"][0]
        self.assertEqual(6,len(loop.rows));self.assertEqual(["F-01","SQL Injection in product catalogue","Critical","9.8"],[c.text for c in loop.rows[1].cells])
        self.assertIn('w:fill="F6E4E4"',loop.rows[1].cells[2]._tc.xml)
        headings=[p.text for p in document.paragraphs if p.style.name.startswith("Heading")]
        self.assertIn("2. Executive Summary",headings);self.assertIn("6. Detailed Findings",headings)
        with zipfile.ZipFile(path) as archive:
            body=archive.read("word/document.xml").decode("utf-8")
            media=[n for n in archive.namelist() if n.startswith("word/media/")]
            numbering=archive.read("word/numbering.xml").decode("utf-8")
        self.assertTrue(media)
        ids=re.findall(r'<wp:docPr id="(\d+)"',body);self.assertEqual(len(ids),len(set(ids)))
        for num in set(re.findall(r'<w:numId w:val="(\d+)"/>',body))-{"0"}:self.assertIn(f'w:numId="{num}"',numbering)
        rels=zipfile.ZipFile(path).read("word/_rels/document.xml.rels").decode("utf-8")
        for rid in set(re.findall(r'r:(?:embed|id)="(rId\d+)"',body)):self.assertIn(f'Id="{rid}"',rels)
    def test_dotx_templates_are_exported_as_documents(self):
        dotx=repack(template_bytes(),replace={"[Content_Types].xml":lambda body:body.replace(wt.DOCUMENT_TYPE.encode(),wt.TEMPLATE_TYPE.encode())})
        saved=wt.import_bytes(dotx,"Corporate.dotx")
        path=os.path.join(self.tmp,"from-dotx.docx")
        rx.render(fx.report(),"docx",path,{"word_template":saved["id"]})
        with zipfile.ZipFile(path) as archive:self.assertIn(wt.DOCUMENT_TYPE.encode(),archive.read("[Content_Types].xml"))
    def test_arabic_template_export_marks_inserted_content_rtl(self):
        from docx import Document
        path=self.render({"language":"ar"},"ar.docx")
        document=Document(path)
        loop=[t for t in document.tables if t.rows[0].cells[0].text=="ID"][0]
        self.assertEqual("حرج",loop.rows[1].cells[2].text)
        body=zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
        self.assertIn("<w:bidi/>",body);self.assertIn("الملخص التنفيذي",body)
    def test_paragraph_replacement_keeps_formatting_of_the_first_run(self):
        from docx import Document
        document=Document()
        paragraph=document.add_paragraph();first=paragraph.add_run("Dear {{cl");first.bold=True;paragraph.add_run("ient}}, see {{a}} and {{b}}")
        changed=wt.replace_in_paragraph(paragraph._p,lambda prefix,name:{"client":"ACME\nCorp","a":"A"}.get(name))
        self.assertTrue(changed)
        self.assertEqual("Dear ACME\nCorp, see A and {{b}}",paragraph.text)
        self.assertTrue(paragraph.runs[0].bold)
        self.assertIn("<w:br/>",paragraph._p.xml)
class BridgeTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_bridge_lists_imports_and_remembers_choices(self):
        from Cores.Bridge import reports_io_api
        api=reports_io_api.ReportsIOAPI()
        self.assertEqual(["en","ar"],[l["id"] for l in api.languages()])
        self.assertIn("{{#findings}}",api.word_template_syntax()["loop"]["start"])
        norm=api._prefs_norm({"language":"ar","word_template":"0"*32});self.assertEqual({"language":"ar","word_template":"0"*32},norm)
        self.assertEqual({},api._prefs_norm({"language":"xx","word_template":"../x"}))
        tmp=tempfile.mkdtemp(prefix="loya_tpl_")
        try:
            path=os.path.join(tmp,"bridge.docx")
            with open(path,"wb") as handle:handle.write(template_bytes())
            from Cores.Bridge import api as bridge
            original=bridge._pick_paths
            bridge._pick_paths=lambda window,label,ext,staged=None,extra_exts=():[path]
            try:info=api.word_template_import()
            finally:bridge._pick_paths=original
            self.assertEqual("bridge",info["name"]);self.assertEqual([info["id"]],[t["id"] for t in api.word_templates()])
            self.assertTrue(api.word_template_delete(info["id"])["ok"])
        finally:shutil.rmtree(tmp,ignore_errors=True)
if __name__=="__main__":unittest.main()
