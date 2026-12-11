import json,os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db,doc_store
from Cores.Services.profiles import element_config as config
from Cores.Services import targets_service as ts
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with sqlite3.connect(common_db.db_path()) as con:common_db.ensure_schema(con)
    def tearDown(self):self.iso.stop()
    def stored(self):
        with open(os.path.join(self.dir,config.CONFIG_DOC),encoding="utf-8") as handle:return json.load(handle)
class BuiltinTests(_Isolated):
    def test_builtins_match_the_plan(self):
        names=[item["name"] for item in config.builtin_definitions()]
        self.assertEqual(["IPv4","IPv6","CIDR","Host","Domain","Subdomain","URL","Ports","Port","Email","Username","Password","Hash","Company","Employee","SSID","Repository","DC_IP","LHOST","LPORT","Interface","Wordlist","Userlist","Passlist","Output","Share","Domain_NetBIOS","Domain_FQDN","DC_FQDN","Base_DN","NT_Hash","Cookie","Token","SNMP_Community","User_Agent","Threads","Extensions","Proxy","ASN","File_Path","Output_Dir","Recon_Workspace"],names)
        merged=config.load()["elements"]
        self.assertEqual(",",merged["ports"]["separator"]);self.assertTrue(merged["ports"]["multi"]);self.assertEqual("join",merged["ports"]["multi_mode"])
        self.assertEqual(["open"],merged["port"]["port_statuses"])
        self.assertTrue(merged["password"]["secret"]);self.assertFalse(merged["username"]["secret"])
        self.assertEqual(["4444","443","8080"],[choice["value"] for choice in merged["lport"]["choices"]])
        self.assertTrue(all(choice["id"].startswith("c_") for choice in merged["lport"]["choices"]))
        self.assertFalse(os.path.exists(os.path.join(self.dir,config.CONFIG_DOC)))
    def test_feeds_are_valid_catalog_paths(self):
        for definition in config.load()["elements"].values():
            for feed in definition["feeds"]:
                self.assertTrue(config._feed_ok(feed,definition["value_type"]),(definition["name"],feed))
    def test_names_match_the_ai_element_meanings(self):
        from Cores.Services import ai_element_rules
        defaults={default for _label,default,_aliases in ai_element_rules.ELEMENT_MEANINGS}
        self.assertTrue(defaults<={item["name"] for item in config.builtin_definitions()})
    def test_an_unknown_name_is_a_text_user_element(self):
        found=config.element("{RHOST}".strip("{}"))
        self.assertEqual(("RHOST","","text",[]),(found["name"],found["builtin_id"],found["value_type"],found["feeds"]))
        self.assertEqual("ipv4",config.element("ipv4")["builtin_id"])
        self.assertIsNone(config.element(""))
class EditTests(_Isolated):
    def test_builtin_overrides_are_stored_as_a_diff(self):
        found=config.set_element("IPv4",{"multi":True,"multi_mode":"join","separator":","})
        self.assertTrue(found["multi"]);self.assertEqual(",",found["separator"])
        self.assertEqual({"ipv4":{"multi":True,"multi_mode":"join","separator":","}},self.stored()["builtin"])
        self.assertTrue(config.reset_element("IPv4")["multi"] is False)
        self.assertEqual({},self.stored()["builtin"])
    def test_validation(self):
        with self.assertRaises(ValueError):config.set_element("IPv4",{"value_type":"text"})
        with self.assertRaises(ValueError):config.set_element("IPv4",{"separator":""})
        with self.assertRaises(ValueError):config.set_element("IPv4",{"multi_mode":"both"})
        with self.assertRaises(ValueError):config.set_element("IPv4",{"feeds":["company.company_name"]})
        with self.assertRaises(ValueError):config.set_element("IPv4",{"choices":["not an ip"]})
        with self.assertRaises(ValueError):config.set_element("RHOST",{"hidden":True})
        with self.assertRaises(ValueError):config.set_element("Ports",{"port_statuses":["nope"]})
        with self.assertRaises(ValueError):config.set_element("IPv4",{"colour":"red"})
        self.assertEqual("\n",config.set_element("Email",{"separator":"\\n"})["separator"])
    def test_user_element_with_feeds_and_a_filter(self):
        found=config.set_element("IP",{"value_type":"ipv4","feeds":["network.ipv4_addresses","hosts.ipv4_addresses?host_type=Server"]})
        self.assertEqual(["network.ipv4_addresses","hosts.ipv4_addresses?host_type=Server"],found["feeds"])
        self.assertEqual("IP",self.stored()["custom"]["ip"]["name"])
        with self.assertRaises(ValueError):config.set_element("IP",{"feeds":["hosts.ipv4_addresses?host_type=Spaceship"]})
        with self.assertRaises(ValueError):config.set_element("IP",{"feeds":["network.ipv4_addresses?host_type=Server"]})
        self.assertEqual("text",config.reset_element("IP")["value_type"])
    def test_choices_and_default_choice(self):
        found=config.set_element("Wordlist",{"choices":["/a.txt",{"value":"/b.txt","label":"big"},"/a.txt"],"default_choice":"/b.txt"})
        self.assertEqual(["/a.txt","/b.txt"],[choice["value"] for choice in found["choices"]])
        self.assertEqual(found["choices"][1]["id"],found["default_choice"])
        with self.assertRaises(ValueError):config.set_element("Wordlist",{"default_choice":"/c.txt"})
        found=config.add_choices("Wordlist",["/c.txt","/a.txt"])
        self.assertEqual(["/a.txt","/b.txt","/c.txt"],[choice["value"] for choice in found["choices"]])
        with self.assertRaises(ValueError):config.set_element("Wordlist",{"choices":["x"*1001]})
        with self.assertRaises(ValueError):config.set_element("Wordlist",{"choices":[f"/w{n}" for n in range(501)]})
    def test_changing_the_value_type_checks_choices_and_feeds(self):
        config.set_element("Target",{"choices":["web01"],"feeds":["company.company_name"]})
        with self.assertRaises(ValueError):config.set_element("Target",{"value_type":"ipv4"})
        found=config.set_element("Target",{"value_type":"hostname","choices":["web01"]})
        self.assertEqual([],found["feeds"])
class NameTests(_Isolated):
    def test_rename_a_builtin_keeps_its_id(self):
        config.set_element("IPv4",{"multi":True})
        config.rename_element("IPv4","IP")
        found=config.element("IP")
        self.assertEqual(("ipv4",True),(found["builtin_id"],found["multi"]))
        self.assertEqual("",config.element("IPv4")["builtin_id"])
        config.rename_element("IP","IPv4")
        self.assertNotIn("name",self.stored()["builtin"]["ipv4"])
    def test_rename_a_user_element_moves_its_key(self):
        config.set_element("Target_IP",{"value_type":"ipv4"})
        config.rename_element("Target_IP","TIP")
        self.assertEqual(["tip"],list(self.stored()["custom"]))
        self.assertEqual("ipv4",config.element("tip")["value_type"])
    def test_builtins_cannot_be_removed_or_merged(self):
        with self.assertRaises(ValueError):config.remove_element("Ports")
        with self.assertRaises(ValueError):config.rename_element("IPv4","IPv6")
        config.set_element("Old",{"value_type":"path"})
        config.remove_element("Old")
        self.assertEqual({},self.stored()["custom"])
    def test_adopt_moves_the_name_and_the_choices(self):
        ts.Store()
        config.set_element("IP",{"value_type":"ipv4","choices":["10.9.9.9"]})
        found=config.adopt_builtin("ipv4","IP")
        self.assertEqual(("IP","ipv4",["10.9.9.9"]),(found["name"],found["builtin_id"],[choice["value"] for choice in found["choices"]]))
        self.assertNotIn("ip",self.stored()["custom"])
        self.assertNotIn("IPv4",ts.Store().values)
        self.assertIn("IP",ts.Store().values)
        with self.assertRaises(ValueError):config.adopt_builtin("nope","X")
class PortSettingTests(_Isolated):
    def test_statuses(self):
        statuses=config.set_port_statuses([{"id":"tested","label":"Tested"},{"id":"open","label":"x"}])
        self.assertEqual(["open","filtered","closed","unknown","open|filtered","closed|filtered","tested"],[item["id"] for item in statuses])
        self.assertFalse(statuses[-1]["builtin"])
        for bad in ([{"id":"Bad Id"}],[{"id":"a"},{"id":"a"}]):
            with self.assertRaises(ValueError):config.set_port_statuses(bad)
    def test_a_status_in_use_cannot_be_removed(self):
        from Cores.Services.profiles import model
        config.set_port_statuses([{"id":"tested","label":"Tested"}])
        store=ts.Store();store.upsert_target(None,"web01","not_used",{})
        tid=ts.Store().targets[0]["id"]
        ok,_message,_result=ts.Store().mutate(tid,lambda row:model.merge_ports(row,[{"port":22,"status":"tested"}],"manual"))
        self.assertTrue(ok)
        with self.assertRaises(ValueError):config.set_port_statuses([])
        self.assertEqual(["tested"],[item["id"] for item in config.port_statuses() if not item["builtin"]])
    def test_known_ports(self):
        ports={(item["port"],item["protocol"]):item for item in config.known_ports()}
        self.assertEqual(("ssh","Remote access"),(ports[(22,"tcp")]["service"],ports[(22,"tcp")]["category"]));self.assertIn((53,"udp"),ports);self.assertIn((443,"udp"),ports)
        self.assertTrue(all(item["category"] for item in ports.values()))
        found={(item["port"],item["protocol"]):item for item in config.add_known_ports([{"port":8081,"protocol":"tcp","service":"admin-panel","category":"Web"},{"port":9999,"service":"custom"},{"port":22,"service":"sshd"}])}
        self.assertEqual(("admin-panel","Web",False),(found[(8081,"tcp")]["service"],found[(8081,"tcp")]["category"],found[(8081,"tcp")]["builtin"]))
        self.assertEqual(("custom",""),(found[(9999,"tcp")]["service"],found[(9999,"tcp")]["category"]))
        self.assertEqual(("sshd","Remote access",False),(found[(22,"tcp")]["service"],found[(22,"tcp")]["category"],found[(22,"tcp")]["builtin"]))
        self.assertIn((9999,"tcp"),found)
        with self.assertRaises(ValueError):config.add_known_ports([{"port":70000,"service":"x"}])
        with self.assertRaises(ValueError):config.add_known_ports([{"port":7,"service":""}])
    def test_feed_options(self):
        self.assertIn("network.ipv4_addresses",config.feed_options("ipv4"))
        self.assertIn("network.dns_resolvers",config.feed_options("ipv4"))
        self.assertNotIn("network.ipv6_addresses",config.feed_options("ipv4"))
        self.assertEqual(["ports"],config.feed_options("port"))
        self.assertIn("domains.domain_name",config.feed_options("domain"))
        self.assertIn("loot:username",config.feed_options("text"))
        self.assertEqual(["loot:password","loot:hash","loot:nt_hash","loot:token"],config.feed_options("secret"))
class EncryptedStorageTests(_Isolated):
    def test_the_config_is_a_doc_store_document(self):
        self.assertTrue(doc_store.is_doc_path(os.path.join(self.dir,config.CONFIG_DOC)))
if __name__=="__main__":unittest.main()
