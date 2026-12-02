import json,os,unittest
from _isolate import ROOT,IsolatedData
from Cores.Services.profiles import catalog,element_config,values
class CatalogShapeTests(unittest.TestCase):
    def test_every_section_and_field_is_well_formed(self):
        data=catalog.load_catalog()
        self.assertEqual(1,data["schema"])
        groups={group["id"] for group in data["groups"]}
        ids=[section["id"] for section in data["sections"]]
        self.assertEqual(len(ids),len(set(ids)))
        for section in data["sections"]:
            self.assertIn(section["group"],groups,section["id"])
            if section.get("type")=="port_set":
                self.assertEqual([],section["fields"]);continue
            names=[field["id"] for field in section["fields"]]
            self.assertEqual(len(names),len(set(names)),section["id"])
            for field in section["fields"]:
                self.assertIn(field["type"],values.FIELD_TYPES,field["path"])
                self.assertRegex(field["id"],r"^[a-z][a-z0-9_]*$")
                if field["type"] in ("select","multi_select"):self.assertTrue(field["options"],field["path"])
                if field["type"] in ("record_ref","record_ref_list"):self.assertIn(field["ref"],ids,field["path"])
            if section["repeatable"]:
                self.assertIn(section["title_field"],names,section["id"])
                title=catalog.field(section["id"]+"."+section["title_field"])
                self.assertTrue(title.get("required"),section["id"])
                for name in section.get("match_fields",[])+section.get("subtitle_fields",[]):self.assertIn(name,names,section["id"])
    def test_the_plan_sections_are_all_there(self):
        expected={"overview","company","online","social_accounts","locations","departments","employees","vendors","network","ports","segments","hosts","domains","certificates","wireless","ot_systems","applications","repositories","cloud","identity","identity_policy","mail_comms","data_holdings","backups","documents","physical_systems","scope","controls","findings","evidence","incidents"}
        self.assertEqual(expected,set(catalog.section_ids()))
        self.assertEqual(5000,catalog.section("hosts")["max_records"])
        self.assertEqual(2000,catalog.section("employees")["max_records"])
        self.assertEqual(19,len(catalog.section("controls")["fields"]))
    def test_kinds_and_their_sections(self):
        self.assertEqual(["host","organization","web_application","network","custom"],catalog.kind_ids())
        self.assertEqual("host",catalog.default_kind())
        self.assertEqual("host",catalog.normalize_kind("nonsense"))
        self.assertEqual(catalog.section_ids(),catalog.sections_for_kind("organization"))
        self.assertEqual(catalog.section_ids(),catalog.sections_for_kind("custom"))
        self.assertEqual(["overview","online","network","ports","domains","certificates","applications","identity","scope","findings","evidence"],catalog.sections_for_kind("host"))
        for kind in catalog.kinds():
            for section_id in kind["sections"]:self.assertIsNotNone(catalog.section(section_id),section_id)
    def test_option_sets_are_resolved(self):
        field=catalog.field("hosts.environment")
        self.assertEqual(["Production","Staging","Development","Test","Unknown"],field["options"])
        self.assertEqual("environment",field["option_set"])
        self.assertEqual(["Not reviewed","Effective","Partial","Gap","Not applicable"],catalog.field("controls.mfa")["options"])
    def test_field_lookup(self):
        self.assertTrue(catalog.field("hosts.ipv4_addresses")["repeatable"])
        self.assertFalse(catalog.field("network.ipv4_addresses")["repeatable"])
        self.assertEqual("hosts.ipv4_addresses",catalog.field("hosts.ipv4_addresses?host_type=Domain controller")["path"])
        self.assertIsNone(catalog.field("network.nothing"))
        self.assertEqual(4,catalog.field("network.ipv4_ranges")["ip_version"])
        self.assertEqual("domain",catalog.field("domains.domain_name")["format"])
    def test_the_file_is_plain_json_without_blank_lines(self):
        with open(catalog.CATALOG_FILE,encoding="utf-8",newline="") as handle:text=handle.read()
        self.assertNotIn("\r",text);self.assertNotIn("\n\n",text)
        json.loads(text)
class PublicCatalogTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_fields_carry_the_elements_that_read_them(self):
        public=catalog.public_catalog()
        fields={field["path"]:field for section in public["sections"] for field in section["fields"]}
        self.assertEqual(["IPv4"],fields["network.ipv4_addresses"]["elements"])
        self.assertEqual(["IPv4","DC_IP"],fields["hosts.ipv4_addresses"]["elements"])
        self.assertEqual([],fields["overview.notes"]["elements"])
        ports=next(section for section in public["sections"] if section["id"]=="ports")
        self.assertEqual({"Ports","Port"},set(ports["elements"]))
        self.assertEqual("host",public["default_kind"])
    def test_a_custom_feed_shows_up_and_the_source_is_not_changed(self):
        element_config.set_element("IP",{"value_type":"ipv4","feeds":["network.ipv4_addresses"]})
        public=catalog.public_catalog()
        fields={field["path"]:field for section in public["sections"] for field in section["fields"]}
        self.assertEqual(["IPv4","IP"],fields["network.ipv4_addresses"]["elements"])
        self.assertNotIn("elements",catalog.field("network.ipv4_addresses"))
    def test_hidden_elements_are_not_shown(self):
        element_config.set_element("Company",{"hidden":True})
        public=catalog.public_catalog()
        fields={field["path"]:field for section in public["sections"] for field in section["fields"]}
        self.assertEqual([],fields["company.company_name"]["elements"])
if __name__=="__main__":unittest.main()
