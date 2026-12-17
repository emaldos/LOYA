from unittest import mock
from _osint_fixture import OsintCase
from _physical_fixture import PhysicalCase
from Cores import common_db
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services import loot_service
from Cores.Services.osint import library,sources,view
from Cores.Services.profiles import ingest
SCAN={"source":"nmap","records":{"hosts":[{"match":{"ipv4_addresses":"10.0.20.15"},"fields":{"host_name":"10.0.20.15","ipv4_addresses":["10.0.20.15"],"hostnames":["files01.example.com"],"operating_system":"Windows Server 2019","mac_addresses":["02:00:5e:10:14:0f"]}},{"match":{"ipv4_addresses":"10.0.20.30"},"fields":{"host_name":"10.0.20.30","ipv4_addresses":["10.0.20.30"],"operating_system":"Linux"}},{"match":{"ipv4_addresses":"10.0.30.40"},"fields":{"host_name":"10.0.30.40","ipv4_addresses":["10.0.30.40"]}}],"segments":[{"match":{"segment_name":"Server VLAN"},"fields":{"segment_name":"Server VLAN","ipv4_cidrs":["10.0.20.0/24"]}}]},"ports":[{"port":445,"protocol":"tcp","service":"microsoft-ds","product":"Windows SMB","version":"3.1.1","host_match":{"ipv4_addresses":"10.0.20.15"}},{"port":3389,"protocol":"tcp","service":"ms-wbt-server","host_match":{"ipv4_addresses":"10.0.20.15"}},{"port":443,"protocol":"tcp","service":"https","product":"nginx","version":"1.24","host_match":{"ipv4_addresses":"10.0.20.15"}},{"port":5432,"protocol":"tcp","service":"postgresql","host_match":{"ipv4_addresses":"10.0.20.30"}}]}
PEOPLE={"source":"manual","fields":{"online.domains":["example.com"]},"records":{"employees":[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"]}}],"domains":[{"match":{"domain_name":"example.com"},"fields":{"domain_name":"example.com"}}]}}
class DataMixin:
    def load(self):
        library.forget();sources.forget_cache()
        ingest.commit(self.store(),self.target_id,SCAN)
        ingest.commit(self.store(),self.target_id,PEOPLE)
        self.loot=loot_service.add({"kind":"password","username":"svc_backup","secret":"Winter-Pass-2026","target_id":self.target_id,"source":"secretsdump"})["item"]["id"]
        entities=view.project(self.row()).entities
        self.hosts={entity["label"]:ref for ref,entity in entities.items() if entity["type"]=="host" and ref.startswith("rec:hosts:")}
        self.person=next(ref for ref,entity in entities.items() if entity["type"]=="person")
        self.files=self.hosts["10.0.20.15"]
    def group(self,out,name):return next(group for group in out["kinds"] if group["id"]==name)
    def ports_of(self,host):return [record["ref"] for record in self.group(self.api.data_sources({"target_id":self.target_id,"kind":"services"}),"services")["records"] if record["parent"]==host]
class DataCase(DataMixin,OsintCase):
    def setUp(self):
        super().setUp()
        self.api=OsintAPI()
        self.load()
    def tearDown(self):
        common_db.set_locked(False)
        library.forget();sources.forget_cache()
        super().tearDown()
class DataSourceTests(DataCase):
    def test_records_are_grouped_by_kind_with_stable_references(self):
        out=self.api.data_sources({"target_id":self.target_id})
        self.assertEqual(["hosts","services","subnets","domains","accounts","findings","loot","physical","osint"],[group["id"] for group in out["kinds"]])
        self.assertTrue(out["masked"])
        hosts=self.group(out,"hosts")
        self.assertEqual((3,3,0,None),(hosts["total"],hosts["count"],hosts["offset"],hosts["next_offset"]))
        self.assertEqual(["10.0.20.15","10.0.20.30","10.0.30.40"],[record["label"] for record in hosts["records"]])
        files=hosts["records"][0]
        self.assertEqual((self.files,"hosts","host",3,"",False),(files["ref"],files["kind"],files["type"],files["children"],files["parent"],files["personal"]))
        self.assertIn("Windows Server 2019",files["sub"]);self.assertIn("3 ports",files["sub"])
        services=self.group(out,"services")
        self.assertEqual(["443/tcp https","445/tcp microsoft-ds","3389/tcp ms-wbt-server","5432/tcp postgresql"],[record["label"] for record in services["records"]])
        self.assertTrue(all(record["ref"].startswith("hg:s:") for record in services["records"]))
        self.assertEqual([self.files]*3+[self.hosts["10.0.20.30"]],[record["parent"] for record in services["records"]])
        self.assertIn("10.0.20.15",services["records"][0]["sub"]);self.assertIn("nginx 1.24",services["records"][0]["sub"])
        self.assertEqual(["10.0.30.0/24","Server VLAN"],sorted(record["label"] for record in self.group(out,"subnets")["records"]))
        self.assertIn("example.com",[record["label"] for record in self.group(out,"domains")["records"]])
        again=self.api.data_sources({"target_id":self.target_id})
        self.assertEqual([record["ref"] for record in services["records"]],[record["ref"] for record in self.group(again,"services")["records"]])
        self.assertEqual(out["total"],sum(group["total"] for group in out["kinds"]))
    def test_loot_shows_names_only_and_personal_labels_are_masked(self):
        out=self.api.data_sources({"target_id":self.target_id})
        loot=self.group(out,"loot")["records"]
        self.assertEqual([("loot:%d"%self.loot,"s***",True,True)],[(record["ref"],record["label"],record["personal"],record["masked"]) for record in loot])
        self.assertNotIn("Winter-Pass-2026",repr(out));self.assertNotIn("svc_backup",repr(out));self.assertNotIn("Jane Example",repr(out))
        shown=self.api.data_sources({"target_id":self.target_id,"reveal":True})
        self.assertEqual("svc_backup",self.group(shown,"loot")["records"][0]["label"])
        self.assertNotIn("Winter-Pass-2026",repr(shown));self.assertFalse(shown["masked"])
    def test_kind_query_and_paging(self):
        page=self.api.data_sources({"target_id":self.target_id,"kind":"services","limit":3})
        self.assertEqual(["services"],[group["id"] for group in page["kinds"]])
        self.assertEqual((4,3,3),(page["kinds"][0]["total"],page["kinds"][0]["count"],page["kinds"][0]["next_offset"]))
        rest=self.api.data_sources({"target_id":self.target_id,"kind":"services","limit":3,"offset":3})["kinds"][0]
        self.assertEqual((1,None,["5432/tcp postgresql"]),(rest["count"],rest["next_offset"],[record["label"] for record in rest["records"]]))
        found=self.api.data_sources({"target_id":self.target_id,"query":"POSTGRES"})
        self.assertEqual(1,found["total"]);self.assertEqual(1,self.group(found,"services")["total"])
        self.assertEqual(1,self.group(self.api.data_sources({"target_id":self.target_id,"query":"windows server"}),"hosts")["total"])
        for bad in ({"kind":"secrets"},{"offset":-1},{"limit":"many"},{"offset":True},{"query":"x"*81},{"surprise":1},{"layer_uid":"ol_0000000000000000"}):
            with self.assertRaises(ValueError,msg=repr(bad)):self.api.data_sources(dict(bad,target_id=self.target_id))
    def test_on_layer_marks_records_and_hides_placed_osint_items(self):
        made=self.api.layer_save({"target_id":self.target_id,"name":"Plan","items":[self.files,self.person]})["layer"]
        out=self.api.data_sources({"target_id":self.target_id,"layer_uid":made["uid"]})
        self.assertEqual([True,False,False],[record["on_layer"] for record in self.group(out,"hosts")["records"]])
        self.assertNotIn(self.person,[record["ref"] for record in self.group(out,"osint")["records"]])
        self.assertTrue(self.group(out,"osint")["total"]>=1)
        canvas=self.api.data_sources({"target_id":self.target_id})
        self.assertTrue(all(record["on_layer"] for record in self.group(canvas,"hosts")["records"]))
        self.assertEqual(0,self.group(canvas,"osint")["total"])
class ReferenceTests(DataCase):
    def test_a_reference_reads_the_live_record_and_is_never_a_copy(self):
        made=self.api.layer_save({"target_id":self.target_id,"name":"Servers"})["layer"]
        added=self.api.reference_add({"target_id":self.target_id,"layer_uid":made["uid"],"ref":self.files,"position":{"x":100,"y":50}})
        self.assertEqual((True,made["uid"],[self.files],[],[]),(added["ok"],added["layer_uid"],added["added"],added["already"],added["children"]))
        self.assertEqual({self.files:[100.0,50.0]},added["pins"])
        self.assertTrue(added["nodes"][0]["reference"]);self.assertEqual("Windows Server 2019",added["nodes"][0]["network"]["os"])
        stored=self.api.layer_get({"layer_uid":made["uid"]})
        self.assertEqual([self.files],stored["layer"]["items"])
        self.assertNotIn("Windows",repr(library.layer(self.workspace_id,made["uid"])))
        again=self.api.reference_add({"target_id":self.target_id,"layer_uid":made["uid"],"ref":self.files})
        self.assertEqual(([],[self.files]),(again["added"],again["already"]))
        ingest.commit(self.store(),self.target_id,{"source":"nmap","records":{"hosts":[{"match":{"ipv4_addresses":"10.0.20.15"},"fields":{"operating_system":"Windows Server 2022"}}]},"ports":[{"port":5985,"protocol":"tcp","service":"winrm","host_match":{"ipv4_addresses":"10.0.20.15"}}]})
        live=self.api.layer_get({"layer_uid":made["uid"]})["nodes"][0]
        self.assertEqual((self.files,4,"+4 ports"),(live["id"],live["network"]["ports"],live["network"]["ports_label"]))
        self.assertIn("Windows Server 2022",live["network"]["os"])
    def test_with_children_adds_the_ports_around_the_host(self):
        made=self.api.layer_save({"target_id":self.target_id,"name":"Servers"})["layer"]
        added=self.api.reference_add({"target_id":self.target_id,"layer_uid":made["uid"],"ref":self.files,"position":{"x":0,"y":0},"with_children":True})
        self.assertEqual(3,len(added["children"]));self.assertEqual(sorted(self.ports_of(self.files)),sorted(added["children"]))
        self.assertEqual([self.files]+added["children"],added["added"])
        self.assertEqual(4,len(added["pins"]))
        for child in added["children"]:self.assertAlmostEqual(sources.CHILD_RADIUS,(added["pins"][child][0]**2+added["pins"][child][1]**2)**0.5,delta=0.2)
        self.assertEqual(3,len([edge for edge in added["edges"] if edge["relation"]=="runs_service" and edge["category"]=="network"]))
        shown=self.api.layer_get({"layer_uid":made["uid"]})
        self.assertEqual(4,len(shown["nodes"]));self.assertEqual(3,len(shown["edges"]));self.assertEqual([],shown["missing"])
        self.assertEqual({"445/tcp microsoft-ds","443/tcp https","3389/tcp ms-wbt-server"},{node["label"] for node in shown["nodes"] if node["type"]=="service"})
    def test_drop_on_a_node_links_it_on_the_layer(self):
        made=self.api.layer_save({"target_id":self.target_id,"name":"Servers","items":[self.files]})["layer"]
        other=self.hosts["10.0.20.30"]
        added=self.api.reference_add({"target_id":self.target_id,"layer_uid":made["uid"],"ref":other,"link_to":self.files})
        self.assertEqual(("ll|"+self.files+"|"+other+"|related_to",self.files,other,"related_to","layer","other"),tuple(added["link"][key] for key in ("id","from","to","relation","origin","category")))
        shown=self.api.layer_get({"layer_uid":made["uid"]})
        self.assertIn(added["link"]["id"],[edge["id"] for edge in shown["edges"]])
        self.assertEqual([{"from":self.files,"to":other,"relation":"related_to"}],shown["layer"]["extra_links"])
        typed=self.api.reference_add({"target_id":self.target_id,"layer_uid":made["uid"],"ref":self.ports_of(other)[0],"link_to":other,"relation":"runs_service"})
        self.assertEqual("network",typed["link"]["category"])
        for bad in ({"ref":other,"link_to":other},{"ref":other,"link_to":"rec:hosts:r_000000000000"},{"ref":"rec:hosts:r_000000000000"},{"ref":"nope"},{"ref":other,"relation":"hates","link_to":self.files},{"ref":other,"position":[1,2]},{"ref":other,"position":{"x":"a","y":1}}):
            with self.assertRaises(ValueError,msg=repr(bad)):self.api.reference_add(dict(bad,target_id=self.target_id,layer_uid=made["uid"]))
        gone=self.api.reference_remove({"target_id":self.target_id,"layer_uid":made["uid"],"refs":[other,"txt:99"]})
        self.assertEqual([other],gone["removed"])
        after=self.api.layer_get({"layer_uid":made["uid"]})["layer"]
        self.assertNotIn(other,after["items"]);self.assertEqual([],[link for link in after["extra_links"] if other in (link["from"],link["to"])])
    def test_a_deleted_record_shows_as_missing(self):
        made=self.api.layer_save({"target_id":self.target_id,"name":"People","items":[self.person,self.files],"links":["999999"]})["layer"]
        self.api.delete(self.target_id,[self.person])
        shown=self.api.layer_get({"layer_uid":made["uid"]})
        self.assertEqual([self.person],shown["missing"])
        gone=next(node for node in shown["nodes"] if node["id"]==self.person)
        self.assertEqual(("missing",True,"(no longer in the profile)"),(gone["type"],gone["missing"],gone["label"]))
        self.assertEqual("host",next(node for node in shown["nodes"] if node["id"]==self.files)["type"])
        self.assertEqual(["1 link is no longer in the profile and was left out.","1 item is no longer in the profile."],shown["notes"])
    def test_erase_drops_the_references_of_erased_items_and_keeps_the_layer(self):
        text=self.api.node_create({"target_id":self.target_id,"type":"text","value":"Badge check only at the main door"})["entity"]["ref"]
        made=self.api.layer_save({"target_id":self.target_id,"name":"Mixed","items":[self.person,self.files,text,"loot:%d"%self.loot],"pins":{self.person:[1,2],self.files:[3,4]},"extra_links":[{"from":self.person,"to":self.files,"relation":"related_to"}]})["layer"]
        self.api.reference_add({"target_id":self.target_id,"ref":self.person,"link_to":self.files})
        out=self.api.erase(self.target_id,"Example Corp")
        self.assertEqual(3,out["counts"]["layers"])
        kept=self.api.layer_get({"layer_uid":made["uid"]})
        self.assertEqual(([self.files,"loot:%d"%self.loot],{self.files:[3.0,4.0]},[],[]),(kept["layer"]["items"],kept["layer"]["pins"],kept["layer"]["extra_links"],kept["missing"]))
        self.assertRegex(kept["layer"]["note"],r"^2 items were erased from the profile and left this layer on \d{4}-\d{2}-\d{2}\.$")
        self.assertIn(kept["layer"]["note"],kept["notes"])
        self.assertEqual(([self.files],[]),(library.canvas(self.workspace_id,self.target_id)["items"],library.canvas(self.workspace_id,self.target_id)["extra_links"]))
        self.assertEqual(1,self.api.library(self.target_id)["counts"]["layers"])
    def test_search_inside_one_layer_finds_items_and_links(self):
        made=self.api.layer_save({"target_id":self.target_id,"name":"Servers","items":[self.files]+self.ports_of(self.files)+[self.hosts["10.0.20.30"]],"extra_links":[{"from":self.files,"to":self.hosts["10.0.20.30"],"relation":"related_to","note":"Same rack in room B"}]})["layer"]
        found=self.api.layer_search({"layer_uid":made["uid"],"query":"SMB"})
        self.assertEqual(["445/tcp microsoft-ds"],[item["label"] for item in found["items"]])
        self.assertEqual(3,len(self.api.layer_search({"layer_uid":made["uid"],"query":"runs"})["links"]))
        rack=self.api.layer_search(made["uid"],"room b")
        self.assertEqual((1,1,"related_to"),(rack["total"],len(rack["links"]),rack["links"][0]["relation"]))
        self.assertEqual(0,self.api.layer_search({"layer_uid":made["uid"],"query":"zzz"})["total"])
        self.assertTrue(self.api.layer_search({"layer_uid":"cat:network","target_id":self.target_id,"query":"in segment"})["total"]==0)
        with self.assertRaises(ValueError):self.api.layer_search({"layer_uid":made["uid"],"query":""})
        with self.assertRaises(ValueError):self.api.layer_search({"layer_uid":"cat:gossip","target_id":self.target_id,"query":"x"})
class NetworkTests(DataCase):
    def test_the_view_is_empty_until_scan_data_is_shown(self):
        off=self.api.network_view({"target_id":self.target_id})
        self.assertEqual((False,[],[],True),(off["show_scan_data"],off["nodes"],off["edges"],off["folded"]))
        self.assertEqual({"devices":3,"ports":4,"subnets":2},off["available"])
        self.api.reference_add({"target_id":self.target_id,"ref":self.files,"with_children":True})
        picked=self.api.network_view({"target_id":self.target_id})
        self.assertEqual({"devices":1,"ports":3,"subnets":0,"findings":0},picked["counts"])
        on=self.api.network_view({"target_id":self.target_id,"sync":True})
        self.assertTrue(on["show_scan_data"]);self.assertEqual({"devices":3,"ports":4,"subnets":2,"findings":0},on["counts"])
        self.assertTrue(self.api.library(self.target_id)["show_scan_data"])
        self.assertTrue(self.api.network_view({"target_id":self.target_id})["show_scan_data"])
        self.assertFalse(self.api.network_view({"target_id":self.target_id,"sync":False})["show_scan_data"])
        with self.assertRaises(ValueError):self.api.network_view({"target_id":self.target_id,"sync":"yes"})
    def test_devices_ports_and_subnets_carry_the_scan_data(self):
        out=self.api.network_view({"target_id":self.target_id,"sync":True})
        by_id={node["id"]:node for node in out["nodes"]}
        device=by_id[self.files]["network"]
        self.assertEqual(("device","files01.example.com","10.0.20.15","Windows Server 2019",3,"+3 ports","high"),tuple(device[key] for key in ("role","hostname","ip","os","ports","ports_label","risk")))
        ports={node["label"]:node["network"] for node in out["nodes"] if node["network"]["role"]=="port"}
        self.assertEqual(("port",self.files,445,"tcp","microsoft-ds","Windows SMB 3.1.1","high",False),tuple(ports["445/tcp microsoft-ds"][key] for key in ("role","host","port","protocol","service","version","risk","finding")))
        self.assertEqual(("low","medium","high"),(ports["443/tcp https"]["risk"],ports["5432/tcp postgresql"]["risk"],ports["3389/tcp ms-wbt-server"]["risk"]))
        subnets={node["label"]:node["network"] for node in out["nodes"] if node["network"]["role"]=="subnet"}
        self.assertEqual((False,["10.0.20.0/24"],{self.files,self.hosts["10.0.20.30"]}),(subnets["Server VLAN"]["derived"],subnets["Server VLAN"]["cidrs"],set(subnets["Server VLAN"]["members"])))
        self.assertEqual((True,[self.hosts["10.0.30.40"]]),(subnets["10.0.30.0/24"]["derived"],subnets["10.0.30.0/24"]["members"]))
        self.assertEqual(device["subnets"],[next(node["id"] for node in out["nodes"] if node["label"]=="Server VLAN")])
        self.assertEqual({"runs_service":4,"in_segment":3},{relation:len([edge for edge in out["edges"] if edge["relation"]==relation]) for relation in ("runs_service","in_segment")})
        self.assertTrue(all(edge["category"]=="network" for edge in out["edges"]))
        self.assertEqual(["subnet","subnet","device","device","device","port","port","port","port"],[node["network"]["role"] for node in out["nodes"]])
    def test_a_linked_finding_marks_the_port(self):
        ingest.commit(self.store(),self.target_id,{"source":"manual","records":{"findings":[{"match":{"title":"SMB signing not required on 445/tcp"},"fields":{"title":"SMB signing not required on 445/tcp","severity":"Critical","affected_hosts":[self.files.rsplit(":",1)[-1]]}}]}})
        out=self.api.network_view({"target_id":self.target_id,"sync":True})
        ports={node["label"]:node["network"] for node in out["nodes"] if node["network"]["role"]=="port"}
        self.assertEqual((True,"critical"),(ports["445/tcp microsoft-ds"]["finding"],ports["445/tcp microsoft-ds"]["risk"]))
        self.assertEqual((False,False),(ports["443/tcp https"]["finding"],ports["5432/tcp postgresql"]["finding"]))
        device=next(node for node in out["nodes"] if node["id"]==self.files)["network"]
        self.assertEqual((1,1,"critical"),(device["findings"],device["port_findings"],device["risk"]))
        self.assertEqual(1,out["counts"]["findings"])
    def test_the_view_is_cached_by_the_store_signature_and_follows_new_imports(self):
        self.api.network_view({"target_id":self.target_id,"sync":True})
        first=self.api.network_view({"target_id":self.target_id})
        with mock.patch.object(sources._merged,"target_graph",side_effect=AssertionError("built again")):second=self.api.network_view({"target_id":self.target_id})
        self.assertEqual(first["signature"],second["signature"])
        self.assertIs(sources.catalog(self.store(),self.target_id),sources.catalog(self.store(),self.target_id))
        self.assertNotIn("microsoft-ds",repr(library.canvas(self.workspace_id,self.target_id)))
        ingest.commit(self.store(),self.target_id,{"source":"nmap","ports":[{"port":22,"protocol":"tcp","service":"ssh","product":"OpenSSH","version":"9.5","host_match":{"ipv4_addresses":"10.0.30.40"}}]})
        third=self.api.network_view({"target_id":self.target_id})
        self.assertNotEqual(first["signature"],third["signature"])
        self.assertEqual(5,third["counts"]["ports"])
        self.assertIn("22/tcp ssh",[node["label"] for node in third["nodes"]])
    def test_built_in_layers_are_computed(self):
        off=self.api.layer_get({"layer_uid":"cat:network","target_id":self.target_id})
        self.assertEqual(("cat:network","Network",True,[]),(off["layer"]["uid"],off["layer"]["name"],off["layer"]["readonly"],off["nodes"]))
        self.api.network_view({"target_id":self.target_id,"sync":True})
        on=self.api.layer_get({"layer_uid":"cat:network","target_id":self.target_id})
        self.assertEqual(9,len(on["nodes"]));self.assertEqual(7,len(on["edges"]));self.assertEqual(9,len(on["layer"]["items"]))
        identity=self.api.layer_get({"layer_uid":"cat:identity","target_id":self.target_id})
        self.assertTrue(identity["edges"]);self.assertTrue(all(edge["category"]=="identity" for edge in identity["edges"]))
        self.assertTrue(identity["masked"]);self.assertNotIn("Jane Example",repr(identity))
        self.assertIn("Jane Example",repr(self.api.layer_get({"layer_uid":"cat:identity","target_id":self.target_id,"reveal":True})))
        with self.assertRaises(ValueError):self.api.layer_get({"layer_uid":"cat:network"})
        with self.assertRaises(ValueError):self.api.layer_get({"layer_uid":"cat:gossip","target_id":self.target_id})
        graph=self.api.target_graph(self.target_id)
        self.assertEqual(["network"],sorted({edge["category"] for edge in graph["edges"] if edge["relation"] in ("runs_service","in_segment")}))
        self.assertIn("network",[layer["id"] for layer in graph["layers"]])
class PhysicalSourceTests(DataMixin,PhysicalCase):
    def setUp(self):
        super().setUp()
        self.load()
    def tearDown(self):
        library.forget();sources.forget_cache()
        super().tearDown()
    def test_physical_items_can_be_referenced_and_go_missing_when_removed(self):
        _found,floor=self.make()
        device=self.add(floor,"device",w=0.6,h=0.5,data={"type":"server","name":"Rack server","host_ref":{"target_id":self.target_id,"ref":self.files}})
        pin=self.add(floor,"pin",data={"type":"person","name":"Jane Example"})
        self.add(floor,"wall",x=0,y=0,u=5,v=0,w=0.2)
        listed=self.group(self.osint.data_sources({"target_id":self.target_id}),"physical")
        self.assertEqual({"phys:"+device["uid"]:"Rack server","phys:"+pin["uid"]:"J. E."},{record["ref"]:record["label"] for record in listed["records"]})
        self.assertIn("HQ",listed["records"][0]["sub"]);self.assertFalse(any(record["on_layer"] for record in listed["records"]))
        self.assertNotIn("Jane Example",repr(listed))
        ref="phys:"+device["uid"]
        added=self.osint.reference_add({"target_id":self.target_id,"ref":ref,"position":{"x":40,"y":60}})
        self.assertEqual(("canvas",[ref]),(added["layer_uid"],added["added"]))
        self.assertEqual("located_at",next(edge for edge in added["edges"] if edge["to"]==ref)["relation"])
        graph=self.osint.target_graph(self.target_id)
        node=next(node for node in graph["nodes"] if node["id"]==ref)
        self.assertEqual(("physical","Rack server","physical",True),(node["type"],node["label"],node["origin"],node["reference"]))
        self.assertEqual({"items":[ref],"missing":[]},graph["references"])
        self.assertEqual([40.0,60.0],graph["layout"]["pins"][ref])
        self.assertIn(("pm|"+self.files+"|"+ref),[edge["id"] for edge in graph["edges"]])
        self.assertEqual({ref:True,"phys:"+pin["uid"]:False},{record["ref"]:record["on_layer"] for record in self.group(self.osint.data_sources({"target_id":self.target_id}),"physical")["records"]})
        self.api.item_delete({"uid":device["uid"]})
        after=self.osint.target_graph(self.target_id)
        self.assertNotIn(ref,[node["id"] for node in after["nodes"]]);self.assertEqual([ref],after["references"]["missing"])
        canvas=self.osint.layer_get({"layer_uid":"canvas","target_id":self.target_id})
        self.assertEqual(("canvas",[ref],True),(canvas["layer"]["uid"],canvas["missing"],canvas["nodes"][0]["missing"]))
        self.assertEqual([ref],self.osint.reference_remove({"target_id":self.target_id,"refs":[ref]})["removed"])
        self.assertNotIn("references",self.osint.target_graph(self.target_id))
    def test_the_map_lists_the_same_data_and_a_dropped_host_fills_the_card(self):
        found,floor=self.make()
        out=self.api.data_sources({"map_uid":found["uid"],"kind":"hosts"})
        record=next(item for item in out["kinds"][0]["records"] if item["label"]=="10.0.20.15")
        self.assertEqual(({"target_id":self.target_id,"ref":self.files},None,None),(record["host_ref"],record["person_ref"],record["account_ref"]))
        services=self.api.data_sources({"target_id":self.target_id,"kind":"services"})["kinds"][0]["records"]
        self.assertTrue(services);self.assertTrue(all(item["host_ref"] is None for item in services))
        people=self.api.data_sources({"map_uid":found["uid"],"kind":"osint","reveal":True})["kinds"][0]["records"]
        self.assertEqual({"target_id":self.target_id,"ref":self.person},next(item for item in people if item["type"]=="person")["person_ref"])
        device=self.add(floor,"device",w=0.6,h=0.5,data={"type":"server","host_ref":record["host_ref"]})
        card=self.api.item_card({"uid":device["uid"]})
        fields={field["key"]:field["value"] for field in card["fields"]}
        self.assertEqual(("files01.example.com","10.0.20.15","02:00:5e:10:14:0f","Windows Server 2019"),(fields["hostname"],fields["ip"],fields["mac"],fields["os"]))
        self.assertEqual("443/tcp https, 445/tcp microsoft-ds, 3389/tcp ms-wbt-server",", ".join(sorted(fields["open_ports"].split(", "),key=lambda text:int(text.split("/")[0]))))
        self.assertEqual(3,card["scan"]["total"])
        smb=next(port for port in card["scan"]["ports"] if port["port"]==445)
        self.assertEqual(("tcp","microsoft-ds","Windows SMB 3.1.1","high"),(smb["protocol"],smb["service"],smb["version"],smb["risk"]))
        self.assertNotIn("scan",self.api.item_card({"uid":self.add(floor,"camera",x=8,y=8)["uid"]}))
        ingest.commit(self.store(),self.target_id,{"source":"nmap","ports":[{"port":5985,"protocol":"tcp","service":"winrm","host_match":{"ipv4_addresses":"10.0.20.15"}}]})
        self.assertEqual(4,self.api.item_card({"uid":device["uid"]})["scan"]["total"])
    def test_a_map_without_a_profile_has_nothing_to_drag(self):
        found,_floor=self.make("Loose",target=False)
        out=self.api.data_sources({"map_uid":found["uid"]})
        self.assertEqual(([],0),(out["kinds"],out["total"]));self.assertIn("not linked",out["note"])
        with self.assertRaises(ValueError):self.api.data_sources({"map_uid":"pm_0000000000000000"})
        with self.assertRaises(ValueError):self.api.data_sources({"target_id":"missing-profile"})
        common_db.set_locked(True)
        with self.assertRaisesRegex(ValueError,"locked"):self.api.data_sources({"map_uid":found["uid"]})
if __name__=="__main__":
    import unittest
    unittest.main()
