import json,os,unittest
from _isolate import IsolatedData
from Cores.Services.osint import model
from Cores.Services.profiles import catalog
from Cores.Services.profiles import model as profile_model
class RefTests(unittest.TestCase):
    def test_valid_refs_pass(self):
        for ref in ("rec:employees:r_1a2b3c4d5e6f","val:company.business_emails:v_0123456789ab","tgt:abcdef0123456789","loot:42","ev:9f86d081884c7d65","fnd:f_1","note:7"):self.assertEqual(ref,model.clean_ref(ref))
    def test_bad_refs_fail(self):
        for ref in ("","rec:employees:1","val:company:v_0123456789ab","rec:employees:r_1a2b3c4d5e6f;drop","tgt:../x","x"*300,None,"loot:abc"):
            with self.assertRaises(ValueError):model.clean_ref(ref)
    def test_parse_ref(self):
        self.assertEqual({"kind":"rec","section":"employees","id":"r_1a2b3c4d5e6f"},model.parse_ref("rec:employees:r_1a2b3c4d5e6f"))
        self.assertEqual({"kind":"val","section":"company","field":"business_emails","path":"company.business_emails","id":"v_0123456789ab"},model.parse_ref("val:company.business_emails:v_0123456789ab"))
        self.assertEqual({"kind":"tgt","id":"abc"},model.parse_ref("tgt:abc"))
    def test_ref_lists_and_ids_are_capped(self):
        with self.assertRaises(ValueError):model.clean_refs(["loot:1"]*(model.REFS_MAX+1))
        self.assertEqual(["loot:1"],model.clean_refs(["loot:1","loot:1"]))
        self.assertEqual([3,4],model.clean_ids(["3",4,3]))
        for bad in ([True],["x"],[0],[-1]):
            with self.assertRaises(ValueError):model.clean_ids(bad)
    def test_relations_and_confidence_are_fixed_lists(self):
        self.assertEqual("works_for",model.clean_relation("Works_For"))
        with self.assertRaises(ValueError):model.clean_relation("knows")
        self.assertEqual("unrated",model.clean_confidence(""))
        self.assertEqual("high",model.clean_confidence("HIGH"))
        with self.assertRaises(ValueError):model.clean_confidence("sure")
        self.assertEqual(set(model.RELATIONS),set(model.RELATION_LABELS))
    def test_symmetric_relations_sort_their_refs(self):
        self.assertEqual(("loot:1","loot:2"),model.ordered("loot:2","loot:1","related_to"))
        self.assertEqual(("loot:2","loot:1"),model.ordered("loot:2","loot:1","works_for"))
    def test_dates(self):
        self.assertEqual("2030-02-28",model.clean_date("2030-02-28"))
        for bad in ("2030-02-30","30-02-2030",""):
            with self.assertRaises(ValueError):model.clean_date(bad)
        self.assertEqual("",model.clean_date("",False))
        with self.assertRaises(ValueError):model.clean_stamp("yesterday")
class SettingsTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.dir=self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_defaults_and_clamps(self):
        self.assertEqual(model.SETTINGS_DEFAULTS,model.settings())
        with open(os.path.join(self.dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump({"osint":{"held_days":999,"retention_days_after_project":-5,"report_personal":"full","ai_personal":"everything","keep_gps":True}},handle)
        found=model.settings()
        self.assertEqual((60,0,"full","never",True),(found["held_days"],found["retention_days_after_project"],found["report_personal"],found["ai_personal"],found["keep_gps"]))
class ProfileModelTests(unittest.TestCase):
    def test_confidence_key_on_entries(self):
        entry=profile_model.new_entry("example.com","amass",confidence="high")
        self.assertEqual("high",entry["confidence"])
        self.assertNotIn("confidence",profile_model.new_entry("example.com","amass"))
        profile_model.set_confidence(entry,"unrated")
        self.assertNotIn("confidence",entry)
        self.assertEqual("unrated",profile_model.confidence_of(entry))
        with self.assertRaises(ValueError):profile_model.set_confidence(entry,"maybe")
    def test_new_tools_are_sources(self):
        for source in ("sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail"):
            self.assertIn(source,profile_model.TOOL_SOURCES)
            self.assertIn(source,model.OSINT_TOOL_SOURCES)
    def test_catalog_has_the_osint_sections(self):
        self.assertEqual("asn",catalog.section("asns")["title_field"])
        self.assertEqual("asn",catalog.field("asns.asn")["format"])
        self.assertEqual("employees",catalog.field("breaches.affected_employees")["ref"])
        self.assertEqual("identity",catalog.field("breaches.affected_accounts")["ref"])
        for path in ("documents.authors","documents.software","documents.internal_paths","documents.evidence_uid"):self.assertIsNotNone(catalog.field(path),path)
        self.assertIn("Image",catalog.field("documents.document_type")["options"])
        for kind in ("organization","custom"):self.assertTrue({"asns","breaches"}<=set(catalog.sections_for_kind(kind)))
        for section_id in model.SECTIONS:self.assertIsNotNone(catalog.section(section_id),section_id)
    def test_no_personal_fields_in_the_catalog(self):
        words=("birth","home_address","spouse","family","gps","latitude","personal_email")
        for spec in catalog.fields():
            self.assertFalse(any(word in spec["id"] for word in words),spec["path"])
if __name__=="__main__":unittest.main()
