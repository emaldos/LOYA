import json,os,shutil,sys,tempfile,time,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from Cores.Services import ai_service
from Cores.Services import knowledge_service as knowledge
from Cores.Bridge import knowledge_api
from Cores.Bridge import mcp_knowledge_tools
def write_pack(folder,name,items,reviewed="2026-11",page="Data/Test.html"):
    with open(os.path.join(folder,name+".json"),"w",encoding="utf-8",newline="\n") as handle:json.dump({"pack":name,"title":name.title(),"version":1,"source":{"name":"Cyber Epistemology","version":"3.2.2","page":page},"reviewed":reviewed,"count":len(items),"items":items},handle)
class TempPacks(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_knowledge_service_")
        self.patch=mock.patch.object(knowledge,"PACKS_FOLDER",self.folder)
        self.patch.start()
        knowledge.clear_cache()
        write_pack(self.folder,"glossary",[{"id":"phishing","term":"Phishing","definition":"Tricking people into giving secrets."},{"id":"spear-phishing","term":"Spear phishing","definition":"Phishing aimed at one person."},{"id":"zero-trust","term":"Zero trust","definition":"Never trust, always verify.","reviewed":"2026-12"}])
        write_pack(self.folder,"os_paths",[{"id":"w-sam","os":"Windows 11","category":"Credentials","path":"C:\\Windows\\System32\\config\\SAM","risk":"Critical","attack":["T1003.002"],"page":"Data/OS/Windows_11.html"},{"id":"u-shadow","os":"Ubuntu Server","category":"Credentials","path":"/etc/shadow","risk":"Critical","attack":["T1003.008"]},{"id":"u-hosts","os":"Ubuntu Server","category":"Network","path":"/etc/hosts","risk":"Medium","attack":[]}])
        write_pack(self.folder,"ports",[{"id":"22-tcp","port":22,"protocols":["tcp"],"service":"SSH","notes":"Use keys.","c2":False},{"id":"4444-tcp","port":4444,"protocols":["tcp"],"service":"Metasploit default handler","notes":"Alert on it.","c2":True}])
    def tearDown(self):
        self.patch.stop()
        knowledge.clear_cache()
        shutil.rmtree(self.folder,ignore_errors=True)
class PackTests(TempPacks):
    def test_packs_lists_title_count_and_reviewed(self):
        found={entry["pack"]:entry for entry in knowledge.packs()}
        self.assertEqual(["glossary","os_paths","ports"],sorted(found))
        self.assertEqual(("Glossary",3,"2026-11"),(found["glossary"]["title"],found["glossary"]["count"],found["glossary"]["reviewed"]))
        self.assertEqual("Data/Test.html",found["glossary"]["source"]["page"])
    def test_query_matches_case_insensitive_across_fields(self):
        result=knowledge.pack("glossary","PHISHING")
        self.assertEqual(2,result["total"])
        self.assertEqual(["phishing","spear-phishing"],[item["id"] for item in result["items"]])
        self.assertEqual(1,knowledge.pack("glossary","one person")["total"])
        self.assertEqual(0,knowledge.pack("glossary","phishing zebra")["total"])
    def test_items_carry_their_source_page_and_reviewed_month(self):
        items={item["id"]:item for item in knowledge.pack("glossary")["items"]}
        self.assertEqual(("Data/Test.html","2026-11"),(items["phishing"]["page"],items["phishing"]["reviewed"]))
        self.assertEqual("2026-12",items["zero-trust"]["reviewed"])
        self.assertEqual("Data/OS/Windows_11.html",knowledge.pack("os_paths","sam")["items"][0]["page"])
    def test_filters_by_field_values_and_lists(self):
        self.assertEqual(["u-shadow","u-hosts"],[item["id"] for item in knowledge.pack("os_paths","",{"os":"ubuntu server"})["items"]])
        self.assertEqual(["u-shadow"],[item["id"] for item in knowledge.pack("os_paths","",{"os":"Ubuntu Server","risk":["critical","high"]})["items"]])
        self.assertEqual(["w-sam"],[item["id"] for item in knowledge.pack("os_paths","",{"attack":"T1003.002"})["items"]])
        self.assertEqual(["4444-tcp"],[item["id"] for item in knowledge.pack("ports","",{"port":4444})["items"]])
        self.assertEqual(["4444-tcp"],[item["id"] for item in knowledge.pack("ports","",{"c2":True})["items"]])
        self.assertEqual(3,knowledge.pack("os_paths","",{"os":[]})["total"])
    def test_offset_and_limit_page_the_results(self):
        result=knowledge.pack("os_paths","",None,1,1)
        self.assertEqual((3,1,1),(result["total"],result["offset"],result["limit"]))
        self.assertEqual(["u-shadow"],[item["id"] for item in result["items"]])
        self.assertEqual(knowledge.PAGE_MAX,knowledge.pack("os_paths","",None,0,10**9)["limit"])
        self.assertEqual(1,knowledge.pack("os_paths","",None,-5,0)["limit"])
        self.assertEqual(0,knowledge.pack("os_paths","",None,-5,0)["offset"])
    def test_bad_input_gives_safe_errors(self):
        for name in ("../glossary","glossary.json","Glossary;","","x"*60,None,"missing"):
            with self.assertRaises(ValueError):knowledge.pack(name)
        with self.assertRaises(ValueError):knowledge.pack("glossary","a"*(knowledge.QUERY_MAX+1))
        with self.assertRaises(ValueError):knowledge.pack("glossary"," ".join(["a"]*(knowledge.QUERY_WORDS_MAX+1)))
        with self.assertRaises(ValueError):knowledge.pack("glossary",{"x":1})
        with self.assertRaises(ValueError):knowledge.pack("glossary","",["os"])
        with self.assertRaises(ValueError):knowledge.pack("glossary","",{"Bad Field":"x"})
        with self.assertRaises(ValueError):knowledge.pack("glossary","",{"os":{"nested":1}})
        with self.assertRaises(ValueError):knowledge.pack("glossary","",{f"f{number}":"x" for number in range(knowledge.FILTERS_MAX+1)})
        with self.assertRaises(ValueError):knowledge.pack("glossary","",None,"many")
        with self.assertRaises(ValueError):knowledge.pack("glossary","",None,0,True)
        try:knowledge.pack("../../secret")
        except ValueError as error:self.assertNotIn(self.folder,str(error))
    def test_a_broken_pack_is_skipped_and_refused(self):
        with open(os.path.join(self.folder,"broken.json"),"w",encoding="utf-8") as handle:handle.write("{not json")
        with open(os.path.join(self.folder,"shape.json"),"w",encoding="utf-8") as handle:json.dump({"pack":"shape","items":"no"},handle)
        self.assertNotIn("broken",[entry["pack"] for entry in knowledge.packs()])
        self.assertNotIn("shape",[entry["pack"] for entry in knowledge.packs()])
        with self.assertRaises(ValueError):knowledge.pack("broken")
    def test_packs_reload_when_the_file_changes(self):
        self.assertEqual(3,knowledge.pack("glossary")["total"])
        path=os.path.join(self.folder,"glossary.json")
        stamp=os.stat(path).st_mtime_ns
        write_pack(self.folder,"glossary",[{"id":"one","term":"One","definition":"Only one now."}])
        os.utime(path,ns=(stamp+2_000_000_000,stamp+2_000_000_000))
        self.assertEqual(1,knowledge.pack("glossary")["total"])
        self.assertIs(knowledge._load("glossary"),knowledge._load("glossary"))
class SearchTests(TempPacks):
    def test_search_ranks_the_exact_title_first(self):
        result=knowledge.search("phishing")
        self.assertEqual(2,result["total"])
        self.assertEqual(("glossary","Phishing"),(result["items"][0]["pack"],result["items"][0]["title"]))
        self.assertEqual("Tricking people into giving secrets.",result["items"][0]["snippet"])
        self.assertEqual("Data/Test.html",result["items"][0]["item"]["page"])
    def test_search_spans_packs_and_limits(self):
        result=knowledge.search("critical",1)
        self.assertEqual((2,1),(result["total"],len(result["items"])))
        self.assertEqual("4444 Metasploit default handler",knowledge.search("metasploit")["items"][0]["title"])
        self.assertEqual({"query":"","items":[],"total":0},knowledge.search("  "))
        self.assertEqual(knowledge.SEARCH_MAX,knowledge._int_in(10**6,1,1,knowledge.SEARCH_MAX))
        with self.assertRaises(ValueError):knowledge.search("x"*(knowledge.QUERY_MAX+1))
    def test_page_and_reviewed_are_not_searchable(self):
        self.assertEqual(0,knowledge.search("2026")["total"])
        self.assertEqual(0,knowledge.search("Data/Test.html")["total"])
class BridgeTests(TempPacks):
    def test_the_bridge_takes_a_request_object_or_plain_arguments(self):
        api=knowledge_api.KnowledgeAPI()
        self.assertEqual(3,len(api.packs()))
        self.assertEqual(["u-shadow"],[item["id"] for item in api.pack({"pack":"os_paths","query":"shadow"})["items"]])
        self.assertEqual(["u-hosts"],[item["id"] for item in api.pack({"pack":"os_paths","filters":{"risk":"medium"},"offset":0,"limit":5})["items"]])
        self.assertEqual(2,api.pack("glossary","phishing")["total"])
        self.assertEqual(2,api.search({"query":"phishing","limit":5})["total"])
        self.assertEqual(1,len(api.search("phishing",1)["items"]))
        with self.assertRaises(ValueError):api.pack({"pack":"../x"})
    def test_the_namespace_is_registered_in_the_bridge(self):
        with open(os.path.join(ROOT,"Cores","Bridge","api.py"),encoding="utf-8") as handle:source=handle.read()
        self.assertIn("from Cores.Bridge.knowledge_api import KnowledgeAPI",source)
        self.assertIn("self.knowledge=KnowledgeAPI()",source)
        self.assertEqual({"packs","pack","search","os_match","user","favourite","site_save","site_delete"},{name for name in vars(knowledge_api.KnowledgeAPI) if not name.startswith("_")})
class OsMatchTests(unittest.TestCase):
    def test_target_os_text_maps_to_a_pack_os(self):
        cases={"Microsoft Windows Server 2019":"Windows Server","Windows 10 Pro":"Windows 11","Linux 5.15 (Ubuntu)":"Ubuntu Server","Debian GNU/Linux 12":"Ubuntu Server","Kali GNU/Linux Rolling":"Kali Linux","Android 15":"Android","iPadOS 18":"iOS","Mac OS X 10.15":"macOS","Cisco IOS 15.2":"","":"","printer":""}
        for text,expected in cases.items():self.assertEqual(expected,knowledge.os_match(text)["os"],text)
        self.assertEqual(["Kali Linux","Ubuntu Server"],knowledge.os_match("Kali GNU/Linux")["candidates"])
        self.assertEqual({"os":"","candidates":[]},knowledge.os_match(None))
        with self.assertRaises(ValueError):knowledge.os_match(["windows"])
        self.assertEqual("macOS",knowledge_api.KnowledgeAPI().os_match({"os":"Darwin 23"})["os"])
class UserStoreTests(TempPacks):
    def setUp(self):
        super().setUp()
        self.isolated=IsolatedData()
        self.isolated.start()
        self.api=knowledge_api.KnowledgeAPI()
    def tearDown(self):
        self.isolated.stop()
        super().tearDown()
    def test_favourites_toggle_per_pack(self):
        self.assertEqual({"favourites":{},"sites":[]},self.api.user())
        self.api.favourite({"pack":"glossary","id":"phishing"})
        self.api.favourite({"pack":"glossary","id":"zero-trust","on":True})
        self.api.favourite({"pack":"glossary","id":"phishing"})
        self.assertEqual({"glossary":["zero-trust","phishing"]},self.api.user()["favourites"])
        self.api.favourite({"pack":"glossary","id":"zero-trust","on":False})
        self.assertEqual({},self.api.favourite({"pack":"glossary","id":"phishing","on":False})["favourites"])
        for bad in ({"pack":"missing","id":"x"},{"pack":"../glossary","id":"x"},{"pack":"glossary","id":"../x"},{"pack":"glossary","id":""},"glossary"):
            with self.assertRaises(ValueError):self.api.favourite(bad)
    def test_own_sites_are_checked_saved_edited_and_deleted(self):
        state=self.api.site_save({"name":"  Client   portal ","url":"https://portal.example.com/login","category":"Work","tags":"vpn, sso,vpn","description":"Scope page"})
        site=state["sites"][0]
        self.assertTrue(site["id"].startswith("own-"))
        self.assertEqual(("Client portal","https://portal.example.com/login","Work",["vpn","sso"]),(site["name"],site["url"],site["category"],site["tags"]))
        edited=self.api.site_save({"id":site["id"],"name":"Portal","url":"http://10.0.0.5:8443/"})["sites"]
        self.assertEqual([("Portal","http://10.0.0.5:8443/","")],[(entry["name"],entry["url"],entry["category"]) for entry in edited])
        for bad in ({"name":"x","url":"javascript:alert(1)"},{"name":"x","url":"file:///etc/passwd"},{"name":"","url":"https://a.example"},{"name":"x","url":"https://a.example/<script>"},{"name":"x"*200,"url":"https://a.example"},{"name":"x","url":"https://a.example","tags":["t"]*20},{"id":"own-missing","name":"x","url":"https://a.example"},{"id":"phishing","name":"x","url":"https://a.example"},"https://a.example"):
            with self.assertRaises(ValueError):self.api.site_save(bad)
        self.assertEqual([],self.api.site_delete({"id":site["id"]})["sites"])
        with self.assertRaises(ValueError):self.api.site_delete(site["id"])
        with self.assertRaises(ValueError):self.api.site_delete("phishing")
    def test_a_resource_favourite_of_an_own_site_goes_with_the_site(self):
        write_pack(self.folder,"resources",[{"id":"mitre","name":"MITRE","category":"Standards","url":"https://attack.mitre.org/"}])
        site=self.api.site_save({"name":"Mine","url":"https://mine.example"})["sites"][0]
        self.api.favourite({"pack":"resources","id":site["id"]})
        self.api.favourite({"pack":"resources","id":"mitre"})
        self.assertEqual({"resources":["mitre"]},self.api.site_delete(site["id"])["favourites"])
    def test_nothing_is_written_in_plain_text_while_encryption_is_on(self):
        with mock.patch.object(knowledge._common_db,"encryption_configured",return_value=True),mock.patch.object(knowledge._doc_store,"is_doc_path",return_value=False):
            with self.assertRaises(ValueError):self.api.favourite({"pack":"glossary","id":"phishing"})
            with self.assertRaises(ValueError):self.api.site_save({"name":"x","url":"https://a.example"})
        self.assertFalse(os.path.exists(os.path.join(self.isolated.dir,knowledge.USER_FILE_NAME)))
    def test_a_damaged_user_file_reads_as_empty(self):
        with open(os.path.join(self.isolated.dir,knowledge.USER_FILE_NAME),"w",encoding="utf-8") as handle:json.dump({"favourites":{"glossary":["ok","../bad",7],"Bad Pack":["x"]},"sites":["junk",{"id":"own-1","name":"A","url":"https://a.example"},{"id":"own-2","name":"B","url":"javascript:alert(1)"},{"id":"phishing","name":"C","url":"https://c.example"}]},handle)
        self.assertEqual({"favourites":{"glossary":["ok"]},"sites":[{"name":"A","url":"https://a.example","category":"","tags":[],"description":"","id":"own-1","created_at":"","updated_at":""}]},self.api.user())
class LockTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):
        from Cores import common_db
        common_db.set_locked(False)
        self.isolated.stop()
    def test_the_namespace_is_on_the_bridge_and_refused_while_locked(self):
        from Cores import common_db
        from Cores.Bridge import api
        bridge=api.Api()
        self.assertIsInstance(bridge.knowledge,knowledge_api.KnowledgeAPI)
        self.assertGreaterEqual(len(bridge.knowledge.packs()),17)
        common_db.set_locked(True)
        for call in (lambda:bridge.knowledge.packs(),lambda:bridge.knowledge.pack({"pack":"glossary"}),lambda:bridge.knowledge.search({"query":"phishing"}),lambda:bridge.knowledge.user(),lambda:bridge.knowledge.site_save({"name":"x","url":"https://a.example"})):
            with self.assertRaises(ValueError) as caught:call()
            self.assertIn("locked",str(caught.exception))
class McpTests(TempPacks):
    def test_permission_is_knowledge_read_allowed_by_default(self):
        mcp_knowledge_tools.register_permissions()
        self.assertEqual(["knowledge_search"],ai_service.PERMISSION_TOOL_MAP["knowledge_read"])
        self.assertEqual(("Knowledge","Read"),ai_service.PERMISSION_LABELS["knowledge_read"])
        self.assertEqual("knowledge_read",ai_service.permission_key("knowledge_search"))
        self.assertEqual("allow",ai_service._DEFAULT_LEVELS["knowledge_read"])
        self.assertNotIn("knowledge_read",ai_service._SENSITIVE_PERMISSION_KEYS)
        self.assertNotIn("knowledge_read",ai_service._SHELL_PERMISSION_KEYS)
        self.assertNotIn("knowledge_read",ai_service._DELETE_PERMISSION_KEYS)
        for preset in ("read_only","assistant","full"):self.assertEqual("allow",ai_service.preset_levels(preset)["knowledge_read"])
    def test_one_read_tool_checked_before_it_answers(self):
        tools={}
        class Server:
            def tool(self,description=""):
                def wrap(function):
                    tools[function.__name__]=(function,description)
                    return function
                return wrap
        checks=[]
        mcp_knowledge_tools.register(Server(),lambda name,arguments:checks.append((name,dict(arguments))))
        self.assertEqual(["knowledge_search"],list(tools))
        self.assertEqual(["knowledge_search"],mcp_knowledge_tools.all_tool_names())
        result=tools["knowledge_search"][0]("phishing")
        self.assertEqual([("knowledge_search",{"query":"phishing","pack":"","limit":20})],checks)
        self.assertEqual(2,result["total"])
        self.assertIn("Read only",result["note"])
        self.assertEqual(3,len(result["packs"]))
        listed=tools["knowledge_search"][0]("","ports",1)
        self.assertEqual((2,1),(listed["total"],len(listed["items"])))
        write_pack(self.folder,"glossary",[{"id":f"term-{number}","term":f"Term {number}","definition":"Filler."} for number in range(80)])
        self.assertEqual(mcp_knowledge_tools.RESULTS_MAX,len(tools["knowledge_search"][0]("","glossary",500)["items"]))
        self.assertEqual(20,len(tools["knowledge_search"][0]("","glossary","lots")["items"]))
    def test_a_denied_check_stops_the_tool(self):
        class Server:
            def tool(self,description=""):return lambda function:setattr(Server,"found",function) or function
        def deny(name,arguments):raise PermissionError("denied")
        mcp_knowledge_tools.register(Server(),deny)
        with self.assertRaises(PermissionError):Server.found("phishing")
    def test_the_tool_is_served(self):
        with open(os.path.join(ROOT,"Cores","Bridge","mcp_server.py"),encoding="utf-8") as handle:source=handle.read()
        self.assertIn("_knowledge_tools.register(server,_check)",source)
class ShippedPackTests(unittest.TestCase):
    def setUp(self):knowledge.clear_cache()
    def test_shipped_packs_load_and_search_fast(self):
        listed={entry["pack"]:entry["count"] for entry in knowledge.packs()}
        self.assertGreaterEqual(len(listed),17)
        self.assertGreaterEqual(listed["cheatsheets"],1200)
        started=time.perf_counter()
        result=knowledge.search("kerberoasting",10)
        self.assertLess(time.perf_counter()-started,1.0)
        self.assertGreater(result["total"],0)
        critical=knowledge.pack("os_paths","",{"os":"Windows 11","risk":"Critical"},0,100)["items"]
        self.assertTrue(critical and all(item["os"]=="Windows 11" and item["risk"]=="Critical" for item in critical))
if __name__=="__main__":unittest.main()
