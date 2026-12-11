import json,os,shutil,sqlite3,subprocess,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores import target_profiles
from Cores.Services import ai_service as ai
from Cores.Services import flow_service as flows
from Cores.Services import flow_store as store
from Cores.Services import history_chain as hc
from Cores.Services import playbooks_service as chains
from Cores.Services import tags_service as tags
from Cores.Services import terminal_service as terminal
from Cores.Services.profiles import model
from Cores.Bridge import history_chain_api
from Cores.Bridge import mcp_history_chain_tools as tools
PASSWORD="Winter2024!Corp"
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER=os.path.join(ROOT,"tests","js","history_chain.js")
def value(text,name,order=0,insensitive=False):return {"value":text,"name":name,"order":order,"insensitive":insensitive}
def swapped(text,values,accepted=None,choices=None):
    return hc.apply_replacements(text,hc.find_replacements(text,values),accepted,choices)
class FakeServer:
    def __init__(self):self.tools={}
    def tool(self,description=""):
        def wrap(function):
            self.tools[function.__name__]=function
            return function
        return wrap
class ReplacementTests(unittest.TestCase):
    def test_value_becomes_its_placeholder(self):
        self.assertEqual("nmap -sV {IPv4}",swapped("nmap -sV 10.0.0.5",[value("10.0.0.5","IPv4")]))
    def test_longest_value_wins_over_one_it_contains(self):
        values=[value("example.com","Domain",0,True),value("dc01.example.com","DC_FQDN",1,True)]
        self.assertEqual("ping {DC_FQDN} && dig {Domain}",swapped("ping dc01.example.com && dig example.com",values))
    def test_value_inside_a_longer_number_is_left_alone(self):
        values=[value("10.0.0.5","IPv4")]
        for text in ("ping 10.0.0.50","ping 110.0.0.5","ping 10.0.0.5x","ping x10.0.0.5"):
            self.assertEqual([],hc.find_replacements(text,values),text)
    def test_value_joined_to_another_token_is_offered_but_not_picked(self):
        found=hc.find_replacements("cat scan-10.0.0.5.txt",[value("10.0.0.5","IPv4")])
        self.assertEqual([False],[item["suggested"] for item in found])
        self.assertEqual("cat scan-10.0.0.5.txt",swapped("cat scan-10.0.0.5.txt",[value("10.0.0.5","IPv4")]))
        self.assertEqual("cat scan-{IPv4}.txt",swapped("cat scan-10.0.0.5.txt",[value("10.0.0.5","IPv4")],[0]))
        self.assertEqual([False],[item["suggested"] for item in hc.find_replacements("nmap -oA scans/10.0.0.5_top",[value("10.0.0.5","IPv4")])])
    def test_values_inside_urls(self):
        values=[value("10.0.0.5","IPv4"),value("8443","Port",1),value("example.com","Domain",2,True)]
        self.assertEqual("curl -sk https://{IPv4}:{Port}/login?next=/",swapped("curl -sk https://10.0.0.5:8443/login?next=/",values))
        self.assertEqual("curl http://{Domain}/a mailto:bob@{Domain}",swapped("curl http://example.com/a mailto:bob@example.com",values))
    def test_short_values_are_never_swapped(self):
        values=[value("1","Threads"),value("a","Share"),value("ab","Share")]
        self.assertEqual([],hc.find_replacements("tool -t 1 -s a --x ab",values))
    def test_two_digit_port_is_swapped_only_as_a_whole_number(self):
        values=[value("80","Port")]
        self.assertEqual("nmap -p {Port} 192.168.80.1 --rate 800",swapped("nmap -p 80 192.168.80.1 --rate 800",values))
    def test_ipv6(self):
        values=[value("fe80::1","IPv6",0,True),value("::1","LHOST",1,True)]
        self.assertEqual("ping6 {IPv6} && curl http://[{IPv6}]:8080/",swapped("ping6 FE80::1 && curl http://[fe80::1]:8080/",values))
        self.assertEqual([],hc.find_replacements("ping6 fe80::1:2",[value("fe80::1","IPv6",0,True)]))
        self.assertEqual([],hc.find_replacements("ping6 2001:db8::1",[value("::1","LHOST",0,True)]))
    def test_case_matters_unless_the_value_type_ignores_it(self):
        self.assertEqual("dig {Domain}",swapped("dig EXAMPLE.com",[value("example.com","Domain",0,True)]))
        self.assertEqual("su Admin && su {Username}",swapped("su Admin && su admin",[value("admin","Username")]))
    def test_existing_placeholders_and_flow_values_are_not_touched(self):
        values=[value("IPv4","Share"),value("last","Username"),value("redacted","Username")]
        self.assertEqual([],hc.find_replacements("ping {IPv4} ${last} [redacted]",values))
    def test_same_value_offers_every_placeholder_and_keeps_the_first(self):
        values=[value("10.0.0.5","IPv4",0),value("10.0.0.5","DC_IP",5)]
        found=hc.find_replacements("ping 10.0.0.5",values)
        self.assertEqual(("IPv4",["IPv4","DC_IP"]),(found[0]["placeholder"],found[0]["options"]))
        self.assertEqual("ping {DC_IP}",swapped("ping 10.0.0.5",values,[0],{"0":"DC_IP"}))
        with self.assertRaises(ValueError):swapped("ping 10.0.0.5",values,[0],{"0":"Password"})
    def test_rejecting_and_unknown_indexes(self):
        values=[value("10.0.0.5","IPv4"),value("445","Port",1)]
        self.assertEqual("nmap -p 445 {IPv4}",swapped("nmap -p 445 10.0.0.5",values,[1]))
        self.assertEqual("nmap -p 445 10.0.0.5",swapped("nmap -p 445 10.0.0.5",values,[]))
        with self.assertRaises(ValueError):swapped("nmap -p 445 10.0.0.5",values,[7])
        with self.assertRaises(ValueError):swapped("nmap -p 445 10.0.0.5",values,["x"])
    def test_regex_characters_in_a_value_are_literal(self):
        self.assertEqual("cat {File_Path} a+b",swapped("cat C:\\tmp\\a.b(1) a+b",[value("C:\\tmp\\a.b(1)","File_Path")]))
class SecretTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_redacted_values_get_a_named_placeholder(self):
        self.assertEqual("nxc smb {IPv4} -u bob -p {Password}",hc.hide_secrets("nxc smb {IPv4} -u bob -p [redacted]"))
        self.assertEqual("secretsdump.py -hashes {NT_Hash} corp/bob@dc",hc.hide_secrets("secretsdump.py -hashes [redacted] corp/bob@dc"))
        self.assertEqual("curl -H 'Authorization: Bearer {Token}",hc.hide_secrets("curl -H 'Authorization: Bearer [redacted]"))
        self.assertEqual("mysql://root:{Password}@db/x",hc.hide_secrets("mysql://root:[redacted]@db/x"))
        self.assertEqual("echo {Secret}",hc.hide_secrets("echo [redacted]"))
    def test_a_plain_secret_in_a_command_is_removed(self):
        out=hc.hide_secrets("nxc smb 10.0.0.5 -u bob -p "+PASSWORD)
        self.assertNotIn(PASSWORD,out)
        self.assertEqual("nxc smb 10.0.0.5 -u bob -p {Password}",out)
    def test_target_secret_values_become_their_placeholder(self):
        out=hc.hide_secrets("echo "+PASSWORD+" | tool --stdin",[value(PASSWORD,"Password")])
        self.assertEqual("echo {Password} | tool --stdin",out)
    def test_secret_value_is_not_swapped_inside_a_placeholder(self):
        self.assertEqual("tool {Password} {Password}",hc.hide_secrets("tool {Password} Password",[value("Password","Password")]))
    def test_short_secret_needs_word_boundaries(self):
        self.assertEqual("tool --pin={PIN} xab",hc.hide_secrets("tool --pin=ab xab",[value("ab","PIN")]))
    def test_secret_placeholder_detection(self):
        self.assertTrue(hc.has_secret_placeholder("x -p {Password}"))
        self.assertTrue(hc.has_secret_placeholder("x {Secret}"))
        self.assertFalse(hc.has_secret_placeholder("ping {IPv4} ${Password}"))
        self.assertTrue(hc.holds_secret("a "+PASSWORD,[PASSWORD]))
        self.assertFalse(hc.holds_secret("a {Password}",["Password"]))
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        with sqlite3.connect(common_db.db_path()) as con:common_db.ensure_schema(con)
        row={"id":"t1","name":"ACME","status":"live","schema":2,"kind":"host","revision":1,"values":{},"profile":model.empty_profile()}
        model.add_values(row,"network.ipv4_addresses",["10.0.0.5"],"manual")
        model.add_values(row,"online.domains",["example.com"],"manual")
        model.add_values(row,"element:Password",[PASSWORD],"manual")
        other={"id":"t2","name":"Other","status":"","schema":2,"kind":"host","revision":1,"values":{},"profile":model.empty_profile()}
        model.add_values(other,"network.ipv4_addresses",["192.0.2.9"],"manual")
        with open(target_profiles.profile_targets_json_path(),"w",encoding="utf-8") as handle:json.dump([row,other],handle)
        self.keys=[]
        self.job("nmap -sV 10.0.0.5",0)
        self.job("curl -sk https://example.com/login",0)
        self.job("nxc smb 10.0.0.5 -u bob -p "+PASSWORD,0)
        self.job("ls /nope",2)
        self.job("ping 192.0.2.9",0,project="pj_0123456789abcdef",target="t2")
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def job(self,command,code,project="",target=""):
        key="job%d"%(len(self.keys)+1)
        terminal.start_job(key,"s1" if not project else "s2",command)
        terminal.finish_job(key,code)
        if project or target:
            con=terminal._job_con()
            try:
                con.execute("UPDATE TerminalJobs SET project_uid=?,target_id=? WHERE job_key=?",(project or None,target or None,key))
                con.commit()
            finally:con.close()
        self.keys.append(key)
        return key
    def request(self,**extra):
        return dict({"name":"Web recon","kind":"diagram","job_keys":self.keys[:3]},**extra)
class HistoryTests(Base):
    def commands(self,**filters):return [item["command"] for item in hc.list_history(filters)["items"]]
    def test_success_only_is_the_default_and_newest_is_first(self):
        found=self.commands()
        self.assertEqual(4,len(found))
        self.assertEqual("ping 192.0.2.9",found[0])
        self.assertNotIn("ls /nope",found)
        self.assertIn("ls /nope",self.commands(success_only=False))
    def test_history_never_shows_the_secret(self):
        page=hc.list_history({"success_only":False})
        self.assertNotIn(PASSWORD,json.dumps(page))
        self.assertEqual([True],[item["needs_secret"] for item in page["items"] if item["job_key"]=="job3"])
    def test_filters(self):
        self.assertEqual(["ping 192.0.2.9"],self.commands(project_uid="pj_0123456789abcdef"))
        self.assertEqual(["ping 192.0.2.9"],self.commands(target_id="t2"))
        self.assertEqual(["ping 192.0.2.9"],self.commands(session_id="s2"))
        self.assertEqual(["nmap -sV 10.0.0.5"],self.commands(query="NMAP 10.0"))
        self.assertEqual([],self.commands(query="100%"))
        self.assertEqual([],self.commands(date_from="2999-01-01"))
        self.assertEqual(4,len(self.commands(date_from="2000-01-01",date_to="2999-01-01T00:00:00Z")))
        self.assertEqual(1,len(hc.list_history({"limit":1})["items"]))
        self.assertEqual(4,hc.list_history({"limit":1})["total"])
    def test_bad_filters_are_refused(self):
        for filters in ({"project_uid":"x' OR 1=1"},{"date_from":"yesterday"},{"date_from":"2026-02-01","date_to":"2026-01-01"}):
            with self.assertRaises(ValueError):hc.list_history(filters)
    def test_options_list_targets_and_limits(self):
        found=hc.options()
        self.assertEqual([("t1",True),("t2",False)],[(item["target_id"],item["live"]) for item in found["targets"]])
        self.assertEqual(hc.STEPS_MAX,found["limits"]["steps"])
class PreviewTests(Base):
    def test_preview_uses_the_live_target_and_hides_secrets(self):
        out=hc.preview({"job_keys":self.keys[:3]})
        self.assertEqual("ACME",out["target"]["name"])
        self.assertNotIn(PASSWORD,json.dumps(out))
        self.assertEqual(["IPv4"],[item["placeholder"] for item in out["steps"][0]["replacements"]])
        self.assertEqual(["Domain"],[item["placeholder"] for item in out["steps"][1]["replacements"]])
        self.assertEqual([False,False,True],[step["flagged"] for step in out["steps"]])
        self.assertEqual("nxc smb 10.0.0.5 -u bob -p {Password}",out["steps"][2]["text"])
    def test_preview_with_a_picked_target(self):
        out=hc.preview({"job_keys":[self.keys[4],self.keys[0]],"target_id":"t2"})
        self.assertEqual([1,0],[len(step["replacements"]) for step in out["steps"]])
        with self.assertRaises(ValueError):hc.preview({"job_keys":self.keys[:1],"target_id":"missing"})
    def test_bad_job_keys_are_refused(self):
        for keys in (None,[],["nope"],[self.keys[0],self.keys[0]],[7],["x"]*(hc.STEPS_MAX+1),"job1"):
            with self.assertRaises(ValueError):hc.preview({"job_keys":keys})
class BuildTests(Base):
    def test_diagram_is_linear_operator_made_and_holds_no_secret(self):
        out=hc.build(self.request(tags=["recon","web"]))
        chain=flows.get(out["playbook_id"])
        commands=[node["config"]["commands"][0]["text"] for node in chain["graph"]["nodes"] if node["type"]=="command"]
        self.assertEqual(["nmap -sV {IPv4}","curl -sk https://{Domain}/login","nxc smb {IPv4} -u bob -p {Password}"],commands)
        self.assertEqual((False,True),(bool(chain["ai_made"]),chain["ai_reviewed"]))
        self.assertEqual("",chain["origin"])
        self.assertEqual([3],out["flagged"])
        self.assertEqual(["success"],sorted({edge["port"] for edge in chain["graph"]["edges"] if edge["from"]!="n1"}))
        self.assertNotIn(PASSWORD,json.dumps(chain)+json.dumps(out))
        self.assertEqual(["recon","web"],tags.tags_of("chain",[str(out["playbook_id"])])[str(out["playbook_id"])])
        with common_db.connection(common_db.db_path()) as con:
            self.assertNotIn(PASSWORD,json.dumps(con.execute("SELECT graph FROM ChainGraphs").fetchall()))
    def test_continue_after_a_failed_step_adds_fail_edges(self):
        out=hc.build(self.request(stop_on_fail=False))
        graph=flows.get(out["playbook_id"])["graph"]
        self.assertEqual([("n2","n3"),("n3","n4")],[(edge["from"],edge["to"]) for edge in graph["edges"] if edge["port"]=="fail"])
        self.assertTrue(flows.validate(graph)["ok"])
    def test_rejected_replacement_stays_literal_and_choice_is_checked(self):
        out=hc.build(self.request(accepted={"job1":[]}))
        self.assertEqual("nmap -sV 10.0.0.5",out["steps"][0]["text"])
        self.assertEqual("curl -sk https://{Domain}/login",out["steps"][1]["text"])
        with self.assertRaises(ValueError):hc.build(self.request(name="Other",accepted={"job1":[3]}))
        with self.assertRaises(ValueError):hc.build(self.request(name="Other",choices={"job1":{"0":"Password"}}))
    def test_classic_chain_keeps_step_order_and_reuses_library_commands(self):
        out=hc.build(self.request(kind="chain",job_keys=[self.keys[1],self.keys[0],self.keys[2]]))
        book=chains.get_playbook(out["playbook_id"])
        self.assertEqual(["curl -sk https://{Domain}/login","nmap -sV {IPv4}","nxc smb {IPv4} -u bob -p {Password}"],[step["command"]["command"] for step in book["steps"]])
        self.assertIsNone(store.get_graph_row(out["playbook_id"]))
        self.assertIsNone(out["stop_on_fail"])
        again=hc.build(self.request(kind="chain",name="Second"))
        first_ids={step["command_id"] for step in book["steps"]}
        self.assertEqual(first_ids,{step["command_id"] for step in chains.get_playbook(again["playbook_id"])["steps"]})
        with common_db.connection(common_db.db_path()) as con:
            self.assertNotIn(PASSWORD,json.dumps(con.execute("SELECT command FROM CommandsNotes").fetchall()))
    def test_invalid_requests_create_nothing(self):
        before=len(chains.list_playbooks())
        for request in (self.request(name=""),self.request(name="x"*(hc.NAME_MAX+1)),self.request(kind="script"),self.request(job_keys=[]),self.request(job_keys=["gone"]),self.request(project_uid="pj_ffffffffffffffff"),self.request(tags=["t"]*(tags.TAGS_PER_ITEM+1)),None):
            with self.assertRaises(ValueError):hc.build(request)
        self.assertEqual(before,len(chains.list_playbooks()))
    def test_a_leftover_secret_blocks_the_save(self):
        original=hc.hide_secrets
        hc.hide_secrets=lambda text,entries=(),scrub=None:text+" "+PASSWORD
        try:
            with self.assertRaises(ValueError):hc.build(self.request())
        finally:hc.hide_secrets=original
        self.assertEqual([],chains.list_playbooks())
    def test_project_link(self):
        from Cores.Services.projects import store as projects
        project=projects.create({"name":"Engagement"})
        out=hc.build(self.request(project_uid=project["uid"]))
        self.assertEqual(project["uid"],out["project_uid"])
        self.assertEqual([str(out["playbook_id"])],[link["ref"] for link in projects.links(project["id"],"chain")])
        skipped=hc.build(self.request(name="No link",project_uid=project["uid"],link_project=False))
        self.assertEqual("",skipped["project_uid"])
    def test_bridge_refuses_non_dict_input_and_creates(self):
        api=history_chain_api.HistoryChainAPI()
        with self.assertRaises(ValueError):api.create("x")
        with self.assertRaises(ValueError):api.preview(None)
        self.assertEqual(4,api.history(None)["total"])
        self.assertEqual("diagram",api.create(self.request())["kind"])
        self.assertIn("targets",api.options())
class McpTests(Base):
    def setUp(self):
        super().setUp()
        tools.register_permissions()
        self.calls=[]
        self.server=FakeServer()
        tools.register(self.server,lambda name,arguments,**keywords:self.calls.append((name,arguments)))
    def test_tools_sit_under_existing_permissions(self):
        self.assertEqual(sorted(tools.all_tool_names()),sorted(self.server.tools))
        self.assertEqual("terminal_read",ai.permission_key("terminal_history_list"))
        self.assertEqual("chain_diagrams_add",ai.permission_key("chain_from_history"))
    def test_history_tool_is_checked_and_secret_free(self):
        out=self.server.tools["terminal_history_list"](success_only=False,limit=1000)
        self.assertEqual("terminal_history_list",self.calls[0][0])
        self.assertEqual(5,len(out["items"]))
        self.assertNotIn(PASSWORD,json.dumps(out))
    def test_chain_from_history_is_ai_made_and_unreviewed(self):
        out=self.server.tools["chain_from_history"]("AI recon",self.keys[:3],tags=["ai"])
        self.assertEqual("chain_from_history",self.calls[0][0])
        self.assertNotIn(PASSWORD,json.dumps(self.calls))
        chain=flows.get(out["playbook_id"])
        self.assertEqual((True,False,"ai"),(bool(chain["ai_made"]),bool(chain["ai_reviewed"]),chain["origin"]))
        self.assertTrue(flows._needs_review(store.get_graph_row(out["playbook_id"])))
        self.assertEqual(["nmap -sV {IPv4}","curl -sk https://{Domain}/login","nxc smb {IPv4} -u bob -p {Password}"],[step["text"] for step in out["steps"]])
        self.assertEqual([False,False,True],[step["held_secret"] for step in out["steps"]])
        self.assertNotIn(PASSWORD,json.dumps(out)+json.dumps(chain))
    def test_an_ai_cannot_make_an_unflagged_classic_chain(self):
        with self.assertRaises(ValueError):hc.build(self.request(kind="chain"),ai_client="Test AI")
    def test_a_refused_check_creates_nothing(self):
        def refuse(name,arguments,**keywords):raise PermissionError("denied")
        server=FakeServer()
        tools.register(server,refuse)
        with self.assertRaises(PermissionError):server.tools["chain_from_history"]("AI recon",self.keys[:3])
        self.assertEqual([],chains.list_playbooks())
class ViewTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_javascript_core(self):
        done=subprocess.run(["node",RUNNER],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(0,done.returncode,done.stdout+done.stderr)
    def test_new_python_files_follow_the_code_style(self):
        for parts in (("Cores","Services","history_chain.py"),("Cores","Bridge","history_chain_api.py"),("Cores","Bridge","mcp_history_chain_tools.py")):
            with open(os.path.join(ROOT,*parts),encoding="utf-8",newline="") as handle:body=handle.read()
            self.assertNotIn(chr(13),body,parts)
            self.assertNotIn(chr(10)*2,body,parts)
            self.assertNotIn(chr(34)*3,body,parts)
            self.assertFalse([line for line in body.split(chr(10)) if line.strip().startswith("#")],parts)
            self.assertFalse([char for char in body if ord(char) in (8211,8212)],parts)
if __name__=="__main__":
    unittest.main()
