import json,os,sys,types,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,doc_store
from Cores import target_profiles
import Cores.Services
from Cores.Services import graph_service as graph
from Cores.Services import reports_service
SECRET_ONE="Winter2024!Graph"
SECRET_TWO="aad3b435b51404eeaad3b435b51404ee"
def entry(value,number=0):return {"id":"v_%012x"%(abs(hash((str(value),number)))%(16**12)),"value":value}
def values(*items):return [entry(item,index) for index,item in enumerate(items)]
def record(record_id,fields):return {"id":record_id,"fields":fields}
def port(number,status="open",service="",host_id="",host_address="",protocol="tcp"):return {"id":"p_%012x"%number,"port":number,"protocol":protocol,"status":status,"service":service,"host_id":host_id,"host_address":host_address}
def profile_row(target_id,name,kind,profile,engagement="in_progress"):return {"id":target_id,"name":name,"kind":kind,"engagement_status":engagement,"status":"not_used","profile":profile}
class Checks:
    def __init__(self,rows):self.rows=rows
    def for_graph(self,workspace_id,target_ids=None):return [dict(row) for row in self.rows]
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.ws=target_profiles.active_profile_id()
        self.checks=Checks([])
        self.patches=[mock.patch.dict(sys.modules,{"Cores.Services.loot_checks":self.checks}),mock.patch.object(Cores.Services,"loot_checks",self.checks,create=True)]
        for patch in self.patches:patch.start()
    def tearDown(self):
        for patch in reversed(self.patches):patch.stop()
        self.iso.stop()
    def write_rows(self,rows):doc_store.write_json(target_profiles.profile_targets_json_path(self.ws),rows)
    def loot(self,target_id,kind,username,secret,hash_type=""):
        with common_db.connection() as con:
            cur=con.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,hash_type,created_at,updated_at) VALUES(?,?,?,?,?,?,'x','x')",(self.ws,target_id,kind,username,secret,hash_type))
            return int(cur.lastrowid)
    def seed(self):
        network={"fields":{},"records":{"hosts":[record("r_000000000001",{"host_name":entry("dc01"),"ipv4_addresses":values("10.0.0.10"),"hostnames":values("dc01.corp.local"),"operating_system":entry("Windows Server 2019"),"segment":entry("r_0000000000s1")}),record("r_000000000002",{"host_name":entry("web01"),"ipv4_addresses":values("10.0.0.20")})],"segments":[record("r_0000000000s1",{"segment_name":entry("Servers"),"ipv4_cidrs":values("10.0.0.0/24"),"vlan_id":entry(20)})],"domains":[record("r_0000000000d1",{"domain_name":entry("corp.local")})],"findings":[record("r_0000000000f1",{"title":entry("SMB signing not required"),"severity":entry("High"),"affected_hosts":values("r_000000000001")})]},"ports":[port(445,service="microsoft-ds",host_id="r_000000000001"),port(80,service="http",host_address="10.0.0.20"),port(22,status="closed",host_id="r_000000000002")]}
        web={"fields":{"network.ipv4_addresses":values("10.0.0.20")},"records":{},"ports":[port(443,service="https")]}
        workstation={"fields":{"network.ipv4_addresses":values("10.0.1.5")},"records":{},"ports":[]}
        self.write_rows([profile_row("t_net","corp-net","network",network),profile_row("t_web","web01","host",web,"compromised"),profile_row("t_ws","ws01","host",workstation)])
        self.admin=self.loot("t_web","password","administrator",SECRET_ONE)
        self.svc=self.loot("t_web","hash","svc",SECRET_TWO,"NTLM")
        self.orphan=self.loot("t_net","username","guest","")
        self.checks.rows[:]=[{"loot_id":self.admin,"host":"10.0.0.10","target_id":"t_net","host_record_id":"r_000000000001","service":"smb","port":445,"admin":True},{"loot_id":self.svc,"host":"ws01","target_id":"","host_record_id":"","service":"winrm","port":5985,"admin":False}]
        report=reports_service.create_report({"title":"Acme internal","profile_id":self.ws,"findings":[{"title":"Kerberoasting","severity":"critical","affected":[{"name":"","value":"10.0.0.10:445"}]}]})
        self.report=report
    def nodes(self,result,kind=None):return {node["id"]:node for node in result["nodes"] if kind is None or node["kind"]==kind}
    def edges(self,result,kind):return {(edge["source"],edge["target"]) for edge in result["edges"] if edge["kind"]==kind}
class BuildTests(Base):
    def test_merges_hosts_by_ip_and_name(self):
        self.seed()
        result=graph.build({})
        hosts=self.nodes(result,"host")
        self.assertEqual({"h:ip:10.0.0.10","h:ip:10.0.0.20","h:ip:10.0.1.5"},set(hosts))
        web=hosts["h:ip:10.0.0.20"]
        self.assertEqual({"t_net","t_web"},{item["id"] for item in web["profiles"]})
        self.assertTrue(web["owned"])
        dc=hosts["h:ip:10.0.0.10"]
        self.assertEqual(("dc01",["dc01.corp.local"],"Windows Server 2019"),(dc["label"],dc["names"][:1],dc["os"]))
        self.assertTrue(dc["owned"] and dc["admin"])
        self.assertFalse(hosts["h:ip:10.0.1.5"]["owned"])
    def test_services_collapsed_by_default_and_closed_ports_left_out(self):
        self.seed()
        result=graph.build({})
        self.assertFalse(self.nodes(result,"service"))
        hosts=self.nodes(result,"host")
        self.assertEqual([80,443],[item["port"] for item in hosts["h:ip:10.0.0.20"]["services"]])
        self.assertEqual(1,hosts["h:ip:10.0.0.10"]["service_count"])
        expanded=graph.build({"collapse":False})
        services=self.nodes(expanded,"service")
        self.assertIn("s:ip:10.0.0.10:445/tcp",services)
        self.assertEqual("445/tcp microsoft-ds",services["s:ip:10.0.0.10:445/tcp"]["label"])
        self.assertIn(("h:ip:10.0.0.20","s:ip:10.0.0.20:443/tcp"),self.edges(expanded,"has_service"))
        self.assertNotIn("s:ip:10.0.0.20:22/tcp",services)
    def test_edges_of_every_kind(self):
        self.seed()
        result=graph.build({})
        finding_ids={node["id"] for node in result["nodes"] if node["kind"]=="finding"}
        self.assertEqual({"f:p:t_net:r_0000000000f1"},{item for item in finding_ids if item.startswith("f:p:")})
        report_finding=next(item for item in finding_ids if item.startswith("f:r:"))
        self.assertEqual({("f:p:t_net:r_0000000000f1","h:ip:10.0.0.10"),(report_finding,"h:ip:10.0.0.10")},self.edges(result,"affects"))
        self.assertEqual("critical",self.nodes(result)[report_finding]["severity"])
        self.assertEqual("high",self.nodes(result)["f:p:t_net:r_0000000000f1"]["severity"])
        self.assertEqual("critical",self.nodes(result)["h:ip:10.0.0.10"]["severity"])
        self.assertEqual({("c:%d"%self.admin,"h:ip:10.0.0.20"),("c:%d"%self.svc,"h:ip:10.0.0.20")},self.edges(result,"found_on"))
        self.assertEqual({("c:%d"%self.admin,"h:ip:10.0.0.10"),("c:%d"%self.svc,"h:ip:10.0.1.5")},self.edges(result,"works_on"))
        admin_edge=next(edge for edge in result["edges"] if edge["kind"]=="works_on" and edge["source"]=="c:%d"%self.admin)
        self.assertEqual((True,["smb 445"]),(admin_edge["admin"],admin_edge["services"]))
        self.assertEqual({("h:ip:10.0.0.10","g:servers"),("h:ip:10.0.0.20","g:servers")},self.edges(result,"in_segment"))
        self.assertEqual({("h:ip:10.0.0.10","d:corp.local")},self.edges(result,"in_domain"))
        self.assertIn("c:%d"%self.orphan,self.nodes(result,"credential"))
        self.assertFalse([edge for edge in result["edges"] if "c:%d"%self.orphan in (edge["source"],edge["target"])])
    def test_no_secret_reaches_the_graph_or_paths(self):
        self.seed()
        text=json.dumps(graph.build({"collapse":False}))+json.dumps(graph.paths({},"owned","10.0.1.5",20))
        for secret in (SECRET_ONE,SECRET_TWO):self.assertNotIn(secret,text)
        credential=self.nodes(graph.build({}),"credential")["c:%d"%self.svc]
        self.assertEqual(("svc","Hash, NTLM"),(credential["label"],credential["sub"]))
        self.assertNotIn("secret",credential)
    def test_kinds_filter_keeps_edges_between_present_nodes(self):
        self.seed()
        result=graph.build({"kinds":["host","credential"]})
        self.assertEqual({"host","credential"},{node["kind"] for node in result["nodes"]})
        self.assertEqual({"found_on","works_on"},{edge["kind"] for edge in result["edges"]})
    def test_project_scope_uses_linked_profiles_and_reports(self):
        self.seed()
        from Cores.Services.projects import store
        project=store.create({"name":"Workstations","target_ids":["t_ws"]})
        result=graph.build({"project_uid":project["uid"]})
        self.assertEqual({"h:ip:10.0.1.5"},set(self.nodes(result,"host")))
        self.assertEqual({"c:%d"%self.svc},set(self.nodes(result,"credential")))
        self.assertFalse(self.nodes(result,"finding"))
        self.assertEqual(project["uid"],result["scope"]["project_uid"])
        store.link(project["id"],[{"kind":"report","ref":self.report["uid"]}])
        self.assertEqual(1,len(self.nodes(graph.build({"project_uid":project["uid"]}),"finding")))
        with self.assertRaises(ValueError):graph.build({"project_uid":"pj_0000000000000000"})
        with self.assertRaises(ValueError):graph.build({"workspace_id":"nope"})
class TargetFocusTests(Base):
    def test_target_scope_keeps_the_target_and_its_direct_neighbours(self):
        self.seed()
        result=graph.build({"target_id":"t_ws"})
        self.assertEqual("t_ws",result["scope"]["target_id"])
        self.assertEqual({"h:ip:10.0.1.5","c:%d"%self.svc},set(self.nodes(result)))
        self.assertEqual({("c:%d"%self.svc,"h:ip:10.0.1.5")},self.edges(result,"works_on"))
        self.assertEqual([],result["owned"])
        self.assertEqual(1,result["counts"]["host"])
    def test_target_scope_holds_its_loot_and_where_it_works(self):
        self.seed()
        result=graph.build({"target_id":"t_web"})
        ids=set(self.nodes(result))
        self.assertTrue({"h:ip:10.0.0.20","c:%d"%self.admin,"c:%d"%self.svc,"g:servers"}<=ids)
        self.assertNotIn("c:%d"%self.orphan,ids)
        self.assertTrue({"h:ip:10.0.1.5","h:ip:10.0.0.10"}<=ids)
        self.assertNotIn("d:corp.local",ids)
        self.assertFalse([node for node in result["nodes"] if node["kind"]=="finding"])
        self.assertEqual("t_web",self.nodes(result)["c:%d"%self.admin]["target_id"])
        self.assertEqual(["h:ip:10.0.0.10","h:ip:10.0.0.20"],result["owned"])
    def test_unknown_target_gives_an_empty_graph_and_no_scope_means_everything(self):
        self.seed()
        self.assertEqual([],graph.build({"target_id":"t_missing"})["nodes"])
        self.assertEqual("",graph.build({})["scope"]["target_id"])
        self.assertEqual(3,graph.build({})["counts"]["host"])
    def test_target_scope_has_its_own_pinned_layout(self):
        self.seed()
        self.assertEqual("workspace:%s|target:t_ws"%self.ws,graph.layout_key({"target_id":"t_ws"}))
        graph.layout_save({"target_id":"t_ws"},{"h:ip:10.0.1.5":[5,6]})
        self.assertEqual({},graph.layout_get({})["pins"])
        self.assertEqual({"h:ip:10.0.1.5":[5.0,6.0]},graph.layout_get({"target_id":"t_ws"})["pins"])
class LimitTests(Base):
    def many_hosts(self,count,per_network):
        rows=[];index=0
        for block in range(0,count,per_network):
            hosts=[]
            for offset in range(min(per_network,count-block)):
                address="10.%d.%d.%d"%(index//(250*250),(index//250)%250,index%250+1) if per_network>1 else "10.%d.%d.1"%(index//250,index%250)
                hosts.append(record("r_%012x"%index,{"host_name":entry("host%d"%index),"ipv4_addresses":values(address)}))
                index+=1
            rows.append(profile_row("t_%d"%block,"net %d"%block,"network",{"fields":{},"records":{"hosts":hosts},"ports":[]}))
        self.write_rows(rows)
    def test_clusters_by_24_above_the_threshold(self):
        self.many_hosts(700,700)
        result=graph.build({})
        self.assertTrue(result["clustered"])
        clusters=self.nodes(result,"cluster")
        self.assertEqual(3,len(clusters))
        self.assertEqual(250,clusters["k:10.0.0.0/24"]["count"])
        self.assertEqual(700,sum(node["count"] for node in clusters.values()))
        self.assertFalse(self.nodes(result,"host"))
        expanded=graph.build({"expand":["k:10.0.2.0/24"]})
        self.assertEqual(200,len(self.nodes(expanded,"host")))
        self.assertEqual(2,len(self.nodes(expanded,"cluster")))
        self.assertFalse(graph.build({"cluster":"off"})["clustered"])
        self.assertEqual(700,len(self.nodes(graph.build({"cluster":"off"}),"host")))
    def test_hard_cap_of_2000_nodes(self):
        self.many_hosts(2300,1)
        result=graph.build({})
        self.assertEqual(graph.MAX_NODES,len(result["nodes"]))
        self.assertTrue(result["truncated"])
        self.assertEqual(300,result["dropped"]["host"])
        present={node["id"] for node in result["nodes"]}
        self.assertTrue(all(edge["source"] in present and edge["target"] in present for edge in result["edges"]))
    def test_five_hundred_hosts_stay_unclustered(self):
        self.many_hosts(500,500)
        result=graph.build({})
        self.assertFalse(result["clustered"])
        self.assertEqual(500,result["counts"]["host"])
class PathTests(Base):
    def test_owned_to_host_through_found_and_works_on(self):
        self.seed()
        result=graph.paths({},"owned","ws01")
        self.assertTrue(result["reachable"])
        self.assertEqual(1,len(result["paths"]))
        path=result["paths"][0]
        self.assertEqual(["h:ip:10.0.0.20","c:%d"%self.svc,"h:ip:10.0.1.5"],path["nodes"])
        self.assertEqual("svc found on web01; svc works on ws01 (winrm 5985)",path["text"])
    def test_credential_start_and_admin_wording(self):
        self.seed()
        result=graph.paths({},"loot:%d"%self.admin,"10.0.0.10")
        self.assertEqual("administrator works as admin on dc01 (smb 445)",result["paths"][0]["text"])
        self.assertEqual(1,result["paths"][0]["length"])
    def test_unreachable_unknown_and_nothing_owned(self):
        self.seed()
        self.assertFalse(graph.paths({},"10.0.1.5","10.0.0.10")["reachable"])
        with self.assertRaises(ValueError):graph.paths({},"owned","203.0.113.9")
        self.write_rows([profile_row("t_ws","ws01","host",{"fields":{"network.ipv4_addresses":values("10.0.1.5")},"records":{},"ports":[]})])
        self.checks.rows[:]=[]
        with self.assertRaises(ValueError):graph.paths({},"owned","ws01")
    def test_shortest_paths_are_listed_up_to_the_limit(self):
        self.seed()
        extra=self.loot("t_web","password","backup","Other-Secret-1")
        self.checks.rows.append({"loot_id":extra,"host":"10.0.1.5","target_id":"t_ws","host_record_id":"","service":"","port":None,"admin":False})
        result=graph.paths({},"owned","10.0.1.5",5)
        self.assertEqual(2,len(result["paths"]))
        self.assertEqual(1,len(graph.paths({},"owned","10.0.1.5",1)["paths"]))
        self.assertNotIn("Other-Secret-1",json.dumps(result))
class LayoutAndExportTests(Base):
    def test_layout_round_trip_and_cleaning(self):
        self.seed()
        self.assertEqual({},graph.layout_get({})["pins"])
        saved=graph.layout_save({},{"h:ip:10.0.0.10":[12.345,-40],"bad id":[1,2],"h:x":["a",1],"c:1":[1e9,0]})
        self.assertTrue(saved["saved"])
        self.assertEqual({"h:ip:10.0.0.10":[12.3,-40.0]},graph.layout_get({})["pins"])
        self.assertEqual("workspace:"+self.ws,graph.layout_get({})["key"])
        graph.layout_save({},{})
        self.assertEqual({},graph.layout_get({})["pins"])
    def test_layout_not_written_as_plain_file_without_its_doc_pattern(self):
        self.seed()
        with mock.patch.object(graph._doc_store,"is_doc_path",return_value=False),mock.patch.object(graph.common_db,"encryption_configured",return_value=True):
            result=graph.layout_save({},{"h:ip:10.0.0.10":[1,2]})
        self.assertFalse(result["saved"])
        self.assertFalse(os.path.exists(os.path.join(common_db.data_dir(),graph.LAYOUT_NAME)))
    def test_export_checks(self):
        self.assertTrue(graph.export_bytes("svg",'<svg xmlns="http://www.w3.org/2000/svg"></svg>').startswith(b"<svg"))
        for bad in ("<svg><script>alert(1)</script></svg>","<html></html>",'<svg><image href="http://x/a.png"/></svg>'):
            with self.assertRaises(ValueError):graph.export_bytes("svg",bad)
        png="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
        self.assertTrue(graph.export_bytes("png",png).startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):graph.export_bytes("png","data:image/png;base64,R0lGODlh")
        with self.assertRaises(ValueError):graph.export_bytes("pdf","x")
class TokenTests(unittest.TestCase):
    def test_host_tokens(self):
        self.assertEqual("ip:10.0.0.5",graph.host_token("10.0.0.5:445"))
        self.assertEqual("ip:2001:db8::1",graph.host_token("[2001:db8::1]:443"))
        self.assertEqual("ip:2001:db8::1",graph.host_token("2001:db8::1"))
        self.assertEqual("name:web01.example.com",graph.host_token("https://WEB01.example.com/login"))
        self.assertEqual("",graph.host_token("Primary web server"))
        self.assertEqual(["ip:192.0.2.1","ip:192.0.2.2"],graph._tokens_of("192.0.2.1, 192.0.2.2"))
        self.assertEqual("info",graph.severity_of("Informational"))
        self.assertEqual("info",graph.severity_of("weird"))
if __name__=="__main__":unittest.main()
