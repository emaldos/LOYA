import contextlib,io,json,os,re,shutil,sys,tempfile,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
sys.path.insert(0,os.path.join(ROOT,"tools"))
import build_knowledge
PACKS_FOLDER=os.path.join(ROOT,"Assets","knowledge")
KNOWN_PORTS=os.path.join(ROOT,"Cores","Services","profiles","known_ports.json")
SITE_FOLDER=os.environ.get("LOYA_KNOWLEDGE_SITE") or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(ROOT))),"cyeber securty website")
MINIMUMS={"resources":205,"os_paths":560,"os_triage":177,"os_hardening":95,"os_artifact_map":11,"cheatsheets":1200,"three_shell":18,"event_ids":26,"filters":184,"cloud":69,"cloud_misconfig":16,"cloud_logs":13,"tools_index":781,"ai_security":100,"playbooks":10,"glossary":189,"ports":114}
REQUIRED={"resources":("id","name","category","url"),"os_paths":("id","os","category","path"),"os_triage":("id","os","task","command"),"os_hardening":("id","os","item"),"os_artifact_map":("artifact",),"cheatsheets":("id","shell","section","command"),"three_shell":("task","bash","powershell"),"event_ids":("id","log","meaning"),"filters":("id","kind","filter","shows"),"cloud":("id","provider","command","purpose"),"cloud_misconfig":("id","title","find","fix"),"cloud_logs":("id","log","provider"),"tools_index":("name","category","url"),"ai_security":("id","section","title"),"playbooks":("id","title","audience","summary","phases"),"glossary":("term","definition"),"ports":("id","port","protocols","service")}
REMOTE_MARKUP_RX=re.compile(r"<\s*(script|img|iframe|link|object|embed|style)\b|\bsrc\s*=\s*[\"']|@import",re.I)
def read_pack(name):
    with open(os.path.join(PACKS_FOLDER,name+".json"),encoding="utf-8") as handle:return json.load(handle)
def strings(value,path=""):
    if isinstance(value,str):yield path,value
    elif isinstance(value,dict):
        for key,inner in value.items():yield from strings(inner,key)
    elif isinstance(value,list):
        for inner in value:yield from strings(inner,path)
class PackFileTests(unittest.TestCase):
    def test_every_pack_is_there_with_the_contract_header(self):
        for name in MINIMUMS:
            pack=read_pack(name)
            self.assertEqual(name,pack["pack"])
            self.assertEqual(1,pack["version"])
            self.assertTrue(pack["title"])
            self.assertEqual("Cyber Epistemology",pack["source"]["name"])
            self.assertRegex(pack["source"]["version"],r"^\d+\.\d+\.\d+$")
            self.assertTrue(pack["source"]["page"].startswith("Data/"),name)
            self.assertRegex(pack["reviewed"],r"^\d{4}-\d{2}$")
            self.assertEqual(len(pack["items"]),pack["count"])
    def test_counts_are_above_the_minimums(self):
        for name,minimum in MINIMUMS.items():self.assertGreaterEqual(len(read_pack(name)["items"]),minimum,name)
    def test_required_fields_are_filled(self):
        for name,fields in REQUIRED.items():
            for item in read_pack(name)["items"]:
                for field in fields:self.assertNotIn(item.get(field),(None,"",[],{}),f"{name} {field} {item}")
    def test_ids_are_unique(self):
        for name in MINIMUMS:
            items=read_pack(name)["items"]
            keys=[item.get("id") or item.get("name") or item.get("term") or item.get("artifact") or item.get("task") for item in items]
            self.assertEqual(len(keys),len(set(keys)),name)
    def test_item_page_and_reviewed_overrides_are_well_formed(self):
        for name in MINIMUMS:
            for item in read_pack(name)["items"]:
                if "page" in item:self.assertTrue(item["page"].startswith("Data/") and item["page"].endswith(".html"),item)
                if "reviewed" in item:self.assertRegex(item["reviewed"],r"^\d{4}-\d{2}$")
    def test_tools_index_keeps_no_third_party_descriptions(self):
        for item in read_pack("tools_index")["items"]:
            self.assertEqual(set(),set(item)-{"name","category","url","page","reviewed"},item)
            self.assertTrue(item["url"].startswith("https://www.kali.org/tools/"),item)
            self.assertLess(len(item["category"]),60)
    def test_no_remote_assets_only_item_urls(self):
        for name in MINIMUMS:
            pack=read_pack(name)
            for field,text in strings(pack):
                self.assertIsNone(REMOTE_MARKUP_RX.search(text),f"{name} {field}: {text[:80]}")
                if field=="url":self.assertTrue(text.startswith("https://"),f"{name}: {text}")
            for field,text in strings({key:value for key,value in pack.items() if key!="items"}):self.assertNotIn("http",text,name)
    def test_files_are_compact_lf_and_one_item_per_line(self):
        for name in MINIMUMS:
            with open(os.path.join(PACKS_FOLDER,name+".json"),"rb") as handle:data=handle.read()
            self.assertNotIn(b"\r",data,name)
            lines=data.decode("utf-8").split("\n")
            self.assertEqual("",lines[-1])
            self.assertEqual(len(read_pack(name)["items"])+3,len(lines),name)
            self.assertFalse(any(line.startswith(" ") for line in lines),name)
    def test_not_available_cells_became_null(self):
        for name in MINIMUMS:
            for _field,text in strings(read_pack(name)["items"]):self.assertNotEqual("not available",text.strip().lower(),name)
    def test_resources_have_pricing_and_seventeen_categories(self):
        items=read_pack("resources")["items"]
        self.assertEqual(17,len({item["category"] for item in items}))
        self.assertTrue({"Free","Freemium"}<={item["pricing"] for item in items})
        self.assertTrue(all(item["url"].startswith("https://") for item in items))
    def test_os_paths_cover_every_os_with_risk_and_attack_ids(self):
        items=read_pack("os_paths")["items"]
        self.assertEqual({"Windows 11","Windows Server","Ubuntu Server","Kali Linux","macOS","Android","iOS"},{item["os"] for item in items})
        sam=next(item for item in items if item["path"]=="C:\\Windows\\System32\\config\\SAM")
        self.assertEqual("Critical",sam["risk"])
        self.assertIn("T1003.002",sam["attack"])
        for item in items:
            for technique in item["attack"]:self.assertRegex(technique,r"^T\d{4}(\.\d{3})?$")
    def test_cheatsheets_use_the_four_shells(self):
        self.assertEqual({"bash","powershell","cmd","macos"},{item["shell"] for item in read_pack("cheatsheets")["items"]})
    def test_filters_have_the_three_kinds(self):
        kinds=[item["kind"] for item in read_pack("filters")["items"]]
        self.assertEqual((148,14,22),(kinds.count("wireshark"),kinds.count("bpf"),kinds.count("tshark")))
    def test_playbooks_have_four_phases_and_all_steps(self):
        items=read_pack("playbooks")["items"]
        self.assertEqual(186,sum(len(steps) for item in items for steps in item["phases"].values()))
        for item in items:
            self.assertEqual(["contain","investigate","recover","report"],list(item["phases"]))
            self.assertIn(item["audience"],("everyday","professional"))
            for steps in item["phases"].values():
                for step in steps:
                    self.assertTrue(step["text"])
                    for command in step["commands"]:self.assertTrue(command["shell"] and command["code"])
    def test_ai_security_maps_the_owasp_llm_top_10(self):
        items=read_pack("ai_security")["items"]
        found={value for item in items for value in item["ids"] if re.match(r"^LLM\d{2}$",value)}
        self.assertEqual({f"LLM{number:02d}" for number in range(1,11)},found)
        self.assertTrue(any(value.startswith("AML.T") for item in items for value in item["ids"]))
        self.assertTrue({"table","checklist","steps"}<={item["kind"] for item in items})
class KnownPortsTests(unittest.TestCase):
    def setUp(self):
        with open(KNOWN_PORTS,encoding="utf-8") as handle:self.ports=json.load(handle)["ports"]
        self.table={(entry["port"],entry["protocol"]):entry for entry in self.ports}
    def test_existing_fields_stay_and_keys_are_unique(self):
        self.assertEqual(len(self.ports),len(self.table))
        for entry in self.ports:
            self.assertTrue({"port","protocol","service","category"}<=set(entry),entry)
            self.assertTrue(set(entry)<={"port","protocol","service","category","label","notes","c2"},entry)
            self.assertIn(entry["protocol"],("tcp","udp","sctp"))
            self.assertTrue(entry["service"] and entry["category"])
        self.assertEqual(("ssh","Remote access"),(self.table[(22,"tcp")]["service"],self.table[(22,"tcp")]["category"]))
    def test_every_site_port_has_defender_notes(self):
        for item in read_pack("ports")["items"]:
            for protocol in item["protocols"]:
                entry=self.table.get((item["port"],protocol))
                self.assertIsNotNone(entry,(item["port"],protocol))
                self.assertEqual(item["notes"],entry.get("notes"))
                self.assertEqual(item["c2"],entry.get("c2",False))
    def test_c2_defaults_are_marked(self):
        self.assertTrue(self.table[(4444,"tcp")]["c2"])
        self.assertTrue(self.table[(50050,"tcp")]["c2"])
        self.assertNotIn("c2",self.table[(22,"tcp")])
    def test_the_file_keeps_one_port_per_line(self):
        with open(KNOWN_PORTS,"rb") as handle:data=handle.read()
        self.assertNotIn(b"\r",data)
        self.assertTrue(data.startswith(b'{"schema":1,\n"ports":[\n {"port":'))
        self.assertEqual(len(self.ports)+4,len(data.decode("utf-8").split("\n")))
    def test_profile_known_ports_still_load(self):
        from Cores.Services.profiles import element_config
        found={(entry["port"],entry["protocol"]):entry for entry in element_config._merge_known_ports([])}
        self.assertEqual(set(self.table),set(found))
        self.assertTrue(all(entry["category"] and entry["builtin"] for entry in found.values()))
class ParserTests(unittest.TestCase):
    def test_tables_tags_attack_ids_and_reviewed_months(self):
        parser=build_knowledge.PageParser()
        parser.feed('<main data-reviewed="2026-11"><section id="a"><h2>Credentials</h2><table><thead><tr><th>Path</th><th>Contents</th><th>Why it matters</th><th>Risk</th></tr></thead><tbody><tr><td><code>C:\\SAM</code></td><td>Not available</td><td>Hashes<br>here</td><td><span class="tag tag-critical">Critical</span><a class="attack-tag" href="https://attack.mitre.org/techniques/T1003/002/">T1003.002</a></td></tr></tbody></table></section><section id="hardening" data-reviewed="2026-12"><h2>Hardening</h2><ul class="checklist"><li><strong>Patch:</strong> install updates.</li></ul></section></main>')
        parser.close()
        table,checklist=parser.blocks
        self.assertEqual(["Path","Contents","Why it matters","Risk"],table["headers"])
        self.assertEqual(("Credentials","2026-11","a"),(table["heading"],table["reviewed"],table["section_id"]))
        row=table["rows"][0]
        self.assertEqual("C:\\SAM",build_knowledge.cell_text(row,0))
        self.assertIsNone(build_knowledge.cell_text(row,1))
        self.assertEqual("Hashes here",build_knowledge.cell_text(row,2))
        self.assertEqual("Critical",build_knowledge.cell_risk(row,3))
        self.assertEqual(["T1003.002"],build_knowledge.cell_attack(row,3))
        self.assertEqual(("checklist","2026-12","hardening"),(checklist["kind"],checklist["reviewed"],checklist["section_id"]))
        self.assertEqual("Patch:",checklist["items"][0]["lead"])
    def test_playbook_strings_decode(self):
        self.assertEqual('say "hi" it\'s',build_knowledge.js_string('say \\"hi\\" it\\\'s'))
    def test_ids_are_unique_and_readable(self):
        maker=build_knowledge.IdMaker()
        self.assertEqual(["bash-ls-la","bash-ls-la-2"],[maker.make("bash","ls -la"),maker.make("bash","ls  -la")])
@unittest.skipUnless(os.path.isdir(os.path.join(SITE_FOLDER,"Data")),"the Cyber Epistemology site folder is not on this machine")
class RebuildTests(unittest.TestCase):
    def test_a_rebuild_gives_the_same_files(self):
        folder=tempfile.mkdtemp(prefix="loya_knowledge_")
        try:
            ports=os.path.join(folder,"known_ports.json")
            shutil.copyfile(KNOWN_PORTS,ports)
            with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(0,build_knowledge.main([SITE_FOLDER,"--out",os.path.join(folder,"packs"),"--known-ports",ports]))
            for name in MINIMUMS:
                with open(os.path.join(folder,"packs",name+".json"),"rb") as built,open(os.path.join(PACKS_FOLDER,name+".json"),"rb") as shipped:self.assertEqual(shipped.read(),built.read(),name)
            with open(ports,"rb") as built,open(KNOWN_PORTS,"rb") as shipped:self.assertEqual(shipped.read(),built.read())
        finally:shutil.rmtree(folder,ignore_errors=True)
if __name__=="__main__":unittest.main()
