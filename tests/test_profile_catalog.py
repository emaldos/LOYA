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
        expected={"overview","company","online","social_accounts","locations","departments","employees","vendors","network","ports","segments","hosts","domains","certificates","wireless","ot_systems","applications","repositories","cloud","identity","identity_policy","mail_comms","data_holdings","research","backups","documents","physical_systems","scope","controls","findings","evidence","incidents","asns","breaches","ad_domains","ad_users","ad_groups","ad_computers","kerberos_tickets"}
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
        self.assertEqual(["overview","online","network","ports","domains","certificates","applications","identity","kerberos_tickets","scope","findings","evidence"],catalog.sections_for_kind("host"))
        for kind in catalog.kinds():
            for section_id in kind["sections"]:self.assertIsNotNone(catalog.section(section_id),section_id)
    def test_fields_for_the_wide_imports(self):
        for path,field_type in (("applications.api_endpoints","list"),("applications.mobile_platform","select"),("applications.package_identifier","text"),("applications.mobile_permissions","list"),("wireless.encryption_details","text"),("wireless.channels","list"),("wireless.client_macs","mac_list"),("findings.affected_cloud_resources","record_ref_list")):
            self.assertEqual(field_type,catalog.field(path)["type"],path)
        self.assertEqual("cloud",catalog.field("findings.affected_cloud_resources")["ref"])
        self.assertEqual(["Android","iOS","Other"],catalog.field("applications.mobile_platform")["options"])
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
    def test_help_and_placeholders_are_short_plain_text(self):
        for field in catalog.fields():
            for key in ("help","placeholder"):
                if key not in field:continue
                text=field[key]
                self.assertIsInstance(text,str,field["path"])
                self.assertTrue(text.strip(),field["path"])
                self.assertLessEqual(len(text),120,field["path"])
                self.assertNotRegex(text,"[–—\n]",field["path"])
        for path in ("network.asn","domains.dns_records","domains.dkim_selectors","segments.dhcp_ranges","findings.report_link","evidence.evidence_link","network.ipv4_ranges","data_holdings.retention_period","certificates.sha256_fingerprint"):
            self.assertTrue(catalog.field(path).get("help"),path)
            self.assertTrue(catalog.field(path).get("placeholder"),path)
    def test_placeholders_of_formatted_fields_validate(self):
        typed=("url","email","date","ipv4_list","ipv6_list","ip_list","cidr_list","hostname_list","domain_list","url_list","email_list","phone_list","mac_list")
        for field in catalog.fields():
            if not field.get("placeholder"):continue
            if field["type"] not in typed and not (field["type"] in ("text","list") and field.get("format")):continue
            self.assertEqual("",values.normalize(field["type"],field["placeholder"],field)[1],field["path"])
    def test_record_links_from_the_checklist(self):
        links={"findings.evidence":("record_ref_list","evidence"),"findings.affected_locations":("record_ref_list","locations"),"hosts.owning_department":("record_ref","departments"),"hosts.hosting_provider":("record_ref","vendors"),"hosts.technical_contact":("record_ref","employees"),"applications.owning_department":("record_ref","departments"),"applications.location":("record_ref","locations"),"incidents.affected_accounts":("record_ref_list","identity"),"identity.access_approver":("record_ref","employees"),"scope.included_sites":("record_ref_list","locations"),"scope.included_hosts":("record_ref_list","hosts"),"scope.included_applications":("record_ref_list","applications"),"research.data_owner":("record_ref","employees")}
        for path,(field_type,ref) in links.items():
            field=catalog.field(path)
            self.assertEqual((field_type,ref),(field["type"],field["ref"]),path)
    def test_fields_added_for_the_owner_lists(self):
        for path in ("company.technologies_in_use","locations.ownership","locations.property_owner","evidence.log_type","evidence.metadata_type","evidence.access_classification","evidence.retention_date","evidence.dump_handling","findings.category","findings.affected_company","findings.business_impact","findings.corrective_action","findings.discovery_date","hosts.auth_device_type","hosts.assigned_role","hosts.lifecycle_status","mail_comms.mail_header_review","mail_comms.sip_servers","mail_comms.gateway_access_controls","data_holdings.approval_workflow","backups.storage_classification","scope.included_environments","identity_policy.ad_domain_fqdns","identity_policy.ad_netbios_names","identity_policy.ldap_base_dns"):
            self.assertIsNotNone(catalog.field(path),path)
        self.assertEqual(["Owned","Leased","Shared"],catalog.field("locations.ownership")["options"])
        self.assertTrue({"Procurement","Logistics","Benefits","Loyalty","Trading"}<=set(catalog.field("data_holdings.business_function")["options"]))
        self.assertTrue({"Market research","Government tender or contract"}<=set(catalog.field("documents.document_type")["options"]))
        self.assertIn("Knowledge base or Wiki",catalog.field("applications.application_type")["options"])
        self.assertEqual(["Production","Staging","Development","Test","Unknown"],catalog.field("scope.included_environments")["options"])
        research=catalog.section("research")
        self.assertEqual(("systems",True,"program_name"),(research["group"],research["repeatable"],research["title_field"]))
        self.assertIn("research",catalog.sections_for_kind("organization"))
        self.assertNotIn("research",catalog.sections_for_kind("host"))
    def test_no_secret_value_fields(self):
        for field in catalog.fields():
            self.assertFalse(field.get("secret"),field["path"])
            self.assertNotRegex(field["id"],r"^(password|passwd|secret|token|private_key|api_key|cookie|nt_hash|community_string)s?$",field["path"])
    def test_the_file_is_plain_json_without_blank_lines(self):
        with open(catalog.CATALOG_FILE,encoding="utf-8",newline="") as handle:text=handle.read()
        self.assertNotIn("\r",text);self.assertNotIn("\n\n",text)
        json.loads(text)
class BuiltinFilesTests(unittest.TestCase):
    def read(self,name):
        with open(os.path.join(os.path.dirname(catalog.CATALOG_FILE),name),encoding="utf-8",newline="") as handle:text=handle.read()
        self.assertNotIn("\r",text);self.assertNotIn("\n\n",text);self.assertNotRegex(text,"[–—]")
        return json.loads(text)
    def test_known_ports_are_unique_sorted_and_have_a_category(self):
        ports=self.read("known_ports.json")["ports"]
        keys=[(item["port"],item["protocol"]) for item in ports]
        self.assertEqual(sorted(set(keys)),keys)
        for item in ports:
            self.assertIn(item["protocol"],element_config.PROTOCOLS,item)
            self.assertTrue(1<=item["port"]<=65535 and item["service"] and item["category"],item)
        for key in ((102,"tcp"),(502,"tcp"),(20000,"tcp"),(44818,"tcp"),(47808,"udp"),(8009,"tcp"),(9389,"tcp"),(10250,"tcp"),(1900,"udp"),(2222,"tcp"),(5800,"tcp")):self.assertIn(key,keys)
        self.assertEqual({"Industrial"},{item["category"] for item in ports if item["port"] in (102,502,20000,44818,47808)})
    def test_builtin_elements_are_well_formed(self):
        elements=self.read("builtin_elements.json")["elements"]
        ids=[item["id"] for item in elements];names=[item["name"].lower() for item in elements]
        self.assertEqual(len(ids),len(set(ids)));self.assertEqual(len(names),len(set(names)))
        for item in elements:
            self.assertRegex(item["name"],r"^[A-Za-z][A-Za-z0-9_]*$")
            self.assertIn(item["value_type"],values.ELEMENT_VALUE_TYPES,item["id"])
            for feed in item["feeds"]:self.assertTrue(element_config._feed_ok(feed,item["value_type"]),(item["id"],feed))
            for choice in item["choices"]:
                value=choice["value"] if isinstance(choice,dict) else choice
                self.assertEqual("",values.normalize_element(item["value_type"],value)[1],(item["id"],value))
            if item["value_type"]=="secret":
                self.assertEqual([],item["choices"],item["id"])
                self.assertTrue(all(feed.startswith("loot:") for feed in item["feeds"]),item["id"])
        for name in ("Domain_NetBIOS","Domain_FQDN","DC_FQDN","NT_Hash","Cookie","Token","User_Agent","Threads","Extensions","SNMP_Community","Base_DN","Proxy"):self.assertIn(name.lower(),names)
        by_id={item["id"]:item for item in elements}
        self.assertEqual(("secret","secret","secret","secret"),tuple(by_id[key]["value_type"] for key in ("nt_hash","cookie","token","snmp_community")))
        for key in ("wordlist","userlist","passlist"):
            self.assertTrue(by_id[key]["choices"],key)
            self.assertTrue(all(choice["value"].startswith("/usr/share/") for choice in by_id[key]["choices"]),key)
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
