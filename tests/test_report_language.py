import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import io,re,shutil,zipfile,tempfile,unittest
from _isolate import IsolatedData
import _report_fixture as fx
from Cores.Services import report_export as rx
from Cores.Services import report_export_html as rh
from Cores.Services import report_export_language as lang
from Cores.Services import report_design as rd
from Cores.Services import report_pdf_native as native
class LanguageTableTests(unittest.TestCase):
    def test_language_ids_fall_back_to_english(self):
        self.assertEqual("ar",lang.language_id(" AR "));self.assertEqual("en",lang.language_id("fr"));self.assertEqual("en",lang.language_id(None))
        self.assertTrue(lang.is_rtl("ar"));self.assertFalse(lang.is_rtl("en"))
    def test_labels_and_patterns(self):
        self.assertEqual("الخطورة",lang.text("ar","Severity"));self.assertEqual("Severity",lang.text("en","Severity"))
        self.assertEqual("Something the user wrote",lang.phrase("ar","Something the user wrote"))
        self.assertEqual("الملحق A: الأدوات المستخدمة",lang.phrase("ar","Appendix A - Tools Used"))
        self.assertEqual("الطرفية (3)",lang.phrase("ar","Terminal (3)"))
        self.assertEqual("المخاطر العامة: حرج",lang.phrase("ar","Overall risk: Critical"))
        self.assertIn("2 مُعالجة",lang.phrase("ar","3 findings retested: 2 fixed, 1 not fixed."))
        self.assertEqual("23 نوفمبر 2026",lang.dates("ar","23 November 2026"));self.assertEqual("23 November 2026",lang.dates("en","23 November 2026"))
        self.assertEqual("صفحة 2 من 9",lang.page_label("ar",2,9));self.assertEqual("Page 2 of 9",lang.page_label("en",2,9))
    def test_arabic_shaping_uses_joined_forms_and_lam_alef(self):
        self.assertEqual("ﻻ",lang.shape("لا"))
        self.assertEqual("ﺳﻼﻡ",lang.shape("سلام"))
        self.assertEqual("ﺏ",lang.shape("ب"))
        self.assertEqual("ﺑﺒﺐ",lang.shape("ببب"))
        self.assertEqual("ACME 1",lang.shape("ACME 1"))
    def test_visual_order_puts_the_number_on_the_left(self):
        self.assertEqual("2 \ufe94\ufea4\ufed4\ufebb",lang.visual("\u0635\u0641\u062d\u0629 2",True))
        self.assertEqual("Plain text",lang.visual("Plain text"))
class PrepareArabicTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_headings_and_labels_translated_user_text_kept(self):
        report=fx.report()
        report["sections"].append({"id":99,"uid":"s-own","kind":"custom","title":"Our Own Heading","content":"<p>Description</p>","position":50,"hidden":False,"options":{}})
        doc=rx.prepare(report,{"language":"ar"})
        titles=[s["title"] for s in doc["sections"]]
        self.assertIn("الملخص التنفيذي",titles);self.assertIn("Our Own Heading",titles);self.assertNotIn("Executive Summary",titles)
        own=[s for s in doc["sections"] if s["title"]=="Our Own Heading"][0]
        self.assertEqual("Description",rx.blocks_text(own["blocks"]).strip())
        summary=[s for s in doc["sections"] if s["kind"]=="executive_summary"][0]
        self.assertIn("performed an external penetration test",rx.blocks_text(summary["blocks"]))
        findings=[s for s in doc["sections"] if s["kind"]=="findings"][0]
        labels=[b["text"] for b in findings["blocks"] if b["t"]=="label"]
        self.assertIn("الوصف",labels);self.assertNotIn("Description",labels)
        self.assertEqual("SQL Injection in product catalogue",doc["findings"][0]["title"])
        self.assertIn(("العميل","ACME Corp"),doc["cover"]["facts"])
        self.assertTrue(all(entry["text"]==s["heading"] for entry,s in zip([t for t in doc["toc"] if t["level"]==1],doc["sections"])))
        english=rx.prepare(fx.report())
        self.assertIn("Executive Summary",[s["title"] for s in english["sections"]])
        self.assertEqual("en",english["options"]["language"])
    def test_generated_tables_translate_headers_and_values(self):
        doc=rx.prepare(fx.report(),{"language":"ar"})
        summary=[s for s in doc["sections"] if s["kind"]=="findings_summary"][0]
        table=[b for b in summary["blocks"] if b["t"]=="table"][0]
        self.assertEqual("الخطورة",table["rows"][0][0]["text"]);self.assertEqual("الإجمالي",table["rows"][-1][0]["text"])
class HtmlArabicTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_html_is_right_to_left_with_the_arabic_font(self):
        text=rx.build_html(fx.report(),{"language":"ar","embed_fonts":False})
        self.assertIn('<html lang="ar" dir="rtl"',text)
        self.assertIn("html[dir=rtl] body{direction:rtl}",text)
        self.assertIn('font-family:"LOYA Report Arabic"',text)
        self.assertIn('"LOYA Report Arabic",',text)
        self.assertIn("المحتويات",text);self.assertIn("أُعدّ لصالح",text)
        self.assertIn(' dir="auto"',text)
        self.assertIn("performed an external penetration test",text)
    def test_english_html_is_unchanged(self):
        text=rx.build_html(fx.report(),{"embed_fonts":False})
        self.assertIn('<html lang="en" dir="ltr"',text)
        self.assertNotIn("LOYA Report Arabic",text);self.assertNotIn("html[dir=rtl]",text);self.assertNotIn(' dir="auto"',text)
    def test_print_parts_keep_their_markers(self):
        doc=rx.prepare(fx.report(),{"language":"ar"})
        html,marks=rh.render(doc,{"engine":"chromium","part":"body"})
        self.assertTrue(marks);self.assertIn('dir="rtl"',html)
class DocxArabicTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start();self.tmp=tempfile.mkdtemp(prefix="loya_lang_")
    def tearDown(self):
        self.iso.stop();shutil.rmtree(self.tmp,ignore_errors=True)
    def _xml(self,path,name="word/document.xml"):
        with zipfile.ZipFile(path) as archive:return archive.read(name).decode("utf-8")
    def test_word_export_sets_bidi_rtl_and_bidi_visual(self):
        path=os.path.join(self.tmp,"ar.docx")
        rx.render(fx.report(),"docx",path,{"language":"ar"})
        body=self._xml(path)
        self.assertGreater(body.count("<w:bidi/>"),20);self.assertIn("<w:bidiVisual/>",body);self.assertIn("<w:rtl/>",body);self.assertIn("<w:bCs/>",body)
        self.assertRegex(body,r"<w:sectPr[^>]*>.*<w:bidi/>.*</w:sectPr>")
        self.assertIn("الملخص التنفيذي",body);self.assertIn("جدول المحتويات",body)
        from docx import Document
        document=Document(path)
        code=[p for p in document.paragraphs if p.style.name=="Code Block"]
        self.assertTrue(code)
        self.assertTrue(all(p._p.pPr is None or p._p.pPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}bidi") is None for p in code))
        footers="".join(self._xml(path,n) for n in zipfile.ZipFile(path).namelist() if n.startswith("word/footer"))
        self.assertIn("صفحة",footers)
        styles=self._xml(path,"word/styles.xml")
        self.assertIn('w:bidi="ar-SA"',styles)
    def test_english_word_export_has_no_bidi(self):
        path=os.path.join(self.tmp,"en.docx")
        rx.render(fx.report(),"docx",path)
        body=self._xml(path)
        self.assertNotIn("<w:bidi/>",body);self.assertNotIn("<w:bidiVisual/>",body)
class PdfArabicTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start();self.tmp=tempfile.mkdtemp(prefix="loya_lang_")
    def tearDown(self):
        self.iso.stop();shutil.rmtree(self.tmp,ignore_errors=True)
    def test_arabic_pdf_refuses_the_basic_writer(self):
        with self.assertRaises(ValueError) as caught:rx.render(fx.report(),"pdf",os.path.join(self.tmp,"ar.pdf"),{"language":"ar","pdf_engine":"fallback"})
        self.assertIn("print engine",str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.tmp,"ar.pdf")))
    def test_page_furniture_shapes_arabic_with_the_bundled_font(self):
        doc=rx.prepare(fx.report(),{"language":"ar"})
        stamp=native._Stamp(doc,[(595.0,842.0)]*2)
        stamp.page(0,2,"",[],False);stamp.page(1,2,doc["sections"][0]["title"],[(100.0,"3",True)])
        data=stamp.output()
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertIn(b"NotoNaskhArabic",data)
        self.assertTrue(stamp.rtl)
class FontTests(unittest.TestCase):
    def test_arabic_font_is_bundled_with_its_license(self):
        from fontTools.ttLib import TTFont
        for style in ("","B"):
            path=rd.font_path("arabic",style);self.assertTrue(os.path.isfile(path),style)
            cmap=TTFont(path).getBestCmap()
            for code in (0x0627,0x0644,0xFEFB,0xFE91,0x0661):self.assertIn(code,cmap)
        license_path=os.path.join(rd.FONT_DIR,"NotoNaskhArabic-OFL.txt")
        with open(license_path,encoding="utf-8") as handle:text=handle.read()
        self.assertIn("SIL Open Font License",text);self.assertIn("Noto Project Authors",text)
    def test_design_adds_the_arabic_family_only_for_arabic(self):
        arabic=rd.resolve({},{"language":"ar"});english=rd.resolve({})
        self.assertTrue(arabic["arabic"]);self.assertFalse(english["arabic"])
        self.assertIn("LOYA Report Arabic",rd.css_family(arabic,"body"));self.assertNotIn("LOYA Report Arabic",rd.css_family(arabic,"mono"));self.assertNotIn("LOYA Report Arabic",rd.css_family(english,"body"))
        self.assertIn("LOYA Report Arabic",rd.font_face_css(arabic,False));self.assertEqual("",rd.font_face_css(english,False))
        self.assertNotIn("arabic",rd.FAMILIES)
if __name__=="__main__":unittest.main()
