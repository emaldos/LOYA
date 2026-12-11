import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import json,shutil,sys,tempfile,unittest,zipfile
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
import _report_fixture as fx
from Cores import common_db
from Cores import settings_lock
from Cores.Services import osint_privacy as privacy
from Cores.Services import report_export as rx
EMAIL="jane.example@example.com"
NAME="Jane Example"
VALUES={"Email":EMAIL,"Employee":NAME,"IPv4":"10.0.0.5","Username":"svc_web"}
def report(options=None):
    rep=fx.report()
    rep["options"]=dict(rep.get("options") or {},**(options or {}))
    rep["targets"]=[{"uid":"lnk1","target_id":"t1","name":"web01","snapshot":{"values":dict(VALUES),"engagement_status":"in_progress"},"allowed_secret_keys":[]}]
    spans='<p>Contact <span class="rpt-tv" data-target="lnk1" data-key="Email">'+EMAIL+'</span> and <span class="rpt-tv" data-target="lnk1" data-key="Employee">'+NAME+'</span> on <span class="rpt-tv" data-target="lnk1" data-key="IPv4">10.0.0.5</span>. Old <span class="rpt-tv" data-target="gone" data-key="Email">old.person@example.com</span>.</p>'
    rep["sections"].append({"id":99,"uid":"s-osint","kind":"custom","title":"People","content":spans,"position":99,"hidden":False,"options":{}})
    return rep
class Masks(unittest.TestCase):
    def test_plan_examples(self):
        self.assertEqual("j***@example.com",privacy.mask_email("jane@example.com"))
        self.assertEqual("J. E.",privacy.mask_name("Jane Example"))
        self.assertEqual("+1 555 01**",privacy.mask_phone("+1 555 0123"))
        self.assertEqual("j***",privacy.mask_handle("@jexample"))
        self.assertEqual("https://github.com/j***",privacy.mask_url("https://github.com/jexample"))
    def test_masking_is_stable(self):
        for kind,value in (("email","j***@example.com"),("name","J. E."),("handle","j***")):self.assertEqual(value,privacy.mask_value(value,kind))
class Exports(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.tmp=tempfile.mkdtemp(prefix="loya_osint_mask_",dir=os.environ.get("TEMP") or None)
        self.audit=mock.patch("Cores.Services.security_service.log_audit_event",return_value={})
        self.logged=self.audit.start()
    def tearDown(self):
        self.audit.stop();shutil.rmtree(self.tmp,ignore_errors=True);self.isolated.stop()
    def html(self,rep,options=None):
        with open(rx.render(rep,"html",os.path.join(self.tmp,"r.html"),options),encoding="utf-8") as handle:return handle.read()
    def test_masked_by_default(self):
        text=self.html(report())
        for value in (EMAIL,NAME,"old.person@example.com"):self.assertNotIn(value,text)
        for value in ("j***@example.com","J. E.","o***@example.com","10.0.0.5"):self.assertIn(value,text)
    def test_full_only_by_explicit_choice(self):
        text=self.html(report({"osint_personal":"full"}))
        self.assertIn(EMAIL,text);self.assertIn(NAME,text)
        self.assertIn(EMAIL,self.html(report(),{"osint_personal":"full"}))
    def test_global_full_is_not_enough(self):
        path=os.path.join(common_db.data_dir(),"settings.json")
        data=settings_lock.read_settings(path);data["osint"]={"report_personal":"full"};settings_lock.save_settings(path,data)
        self.assertEqual("masked",privacy.report_mode({}))
        self.assertNotIn(EMAIL,self.html(report()))
        data["osint"]={"report_personal":"omitted"};settings_lock.save_settings(path,data)
        self.assertEqual("omitted",privacy.report_mode({}))
    def test_omitted(self):
        text=self.html(report({"osint_personal":"omitted"}))
        for value in (EMAIL,NAME,"j***@example.com","J. E.","old.person"):self.assertNotIn(value,text)
        self.assertIn(privacy.OMITTED_TEXT,text);self.assertIn("10.0.0.5",text)
    def test_json_keeps_markup_and_masks(self):
        with open(rx.render(report(),"json",os.path.join(self.tmp,"r.json")),encoding="utf-8") as handle:data=json.load(handle)
        text=json.dumps(data["report"])
        self.assertNotIn(EMAIL,text);self.assertNotIn(NAME,text);self.assertNotIn("old.person@example.com",text)
        self.assertEqual("j***@example.com",data["report"]["targets"][0]["snapshot"]["values"]["Email"])
        content=[section for section in data["report"]["sections"] if section["uid"]=="s-osint"][0]["content"]
        self.assertIn('data-key="Email">j***@example.com</span>',content);self.assertIn(">10.0.0.5</span>",content)
    def test_markdown_and_bundles(self):
        with zipfile.ZipFile(rx.render(report(),"markdown",os.path.join(self.tmp,"r.zip"))) as archive:text="".join(archive.read(name).decode("utf-8","replace") for name in archive.namelist() if name.endswith(".md"))
        self.assertNotIn(EMAIL,text);self.assertIn("j\\*\\*\\*@example.com",text)
        with open(rx.render_many([report(),report()],"json",os.path.join(self.tmp,"b.json")),encoding="utf-8") as handle:self.assertNotIn(EMAIL,handle.read())
    def test_export_is_audited_without_values(self):
        self.html(report({"osint_personal":"full"}))
        calls=[call.args for call in self.logged.call_args_list if call.args and call.args[0]=="osint_export"]
        self.assertEqual(1,len(calls))
        detail=calls[0][1]
        self.assertEqual("mode=full; format=html; kind=report; reports=1; values=2",detail)
        self.assertNotIn(EMAIL,detail);self.assertNotIn(NAME,detail)
    def test_no_personal_values_no_audit(self):
        self.html(fx.report())
        self.assertFalse([call for call in self.logged.call_args_list if call.args and call.args[0]=="osint_export"])
if __name__=="__main__":unittest.main()
