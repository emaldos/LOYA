import sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import loot_service,search_service
from Cores.Services import targets_service as ts
from Cores.Services.profiles import element_config,model,resolve
def new_row():return {"id":"t1","name":"ACME","status":"live","schema":2,"kind":"host","revision":1,"values":{},"profile":model.empty_profile()}
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        with sqlite3.connect(common_db.db_path()) as con:common_db.ensure_schema(con)
        self.config=element_config.load()
        self.row=new_row()
    def tearDown(self):self.iso.stop()
    def state(self,name,loot_rows=None):return resolve.candidates(self.row,[name],self.config,loot_rows)[name.lower()]
class CandidateTests(_Isolated):
    def test_order_dedupe_and_also_in(self):
        model.add_values(self.row,"network.ipv4_addresses",["10.0.0.5"],"manual")
        record,_created,_errors=model.upsert_record(self.row,"hosts",{"host_name":"dc01","host_type":"Domain controller","ipv4_addresses":["10.0.0.10","10.0.0.5"]},"nmap")
        model.add_values(self.row,"element:IPv4",["10.0.0.5"],"migrated")
        state=self.state("IPv4")
        self.assertEqual(["10.0.0.5","10.0.0.10"],[candidate["value"] for candidate in state["candidates"]])
        first,second=state["candidates"]
        self.assertEqual(("field","network.ipv4_addresses"),(first["origin"],first["path"]))
        self.assertEqual([{"origin":"record","path":"hosts.ipv4_addresses","record_id":record["id"]},{"origin":"direct","path":"element:IPv4","record_id":""}],first["also_in"])
        self.assertEqual(("record",record["id"],"dc01",record["id"],"10.0.0.10 (dc01)"),(second["origin"],second["record_id"],second["record_title"],second["host_id"],second["display"]))
        self.assertEqual(first["id"],self.state("IPv4")["candidates"][0]["id"])
        self.assertEqual("choose",state["state"])
        self.assertEqual(["10.0.0.10","10.0.0.5"],[candidate["value"] for candidate in self.state("DC_IP")["candidates"]])
    def test_ports_by_status_and_number(self):
        model.merge_ports(self.row,[{"port":443,"service":"https","host_address":"10.0.0.5"},{"port":22},{"port":8080,"status":"filtered"},{"port":22,"protocol":"udp"}],"nmap")
        state=self.state("Ports")
        self.assertEqual(["22","443"],[candidate["value"] for candidate in state["candidates"]])
        self.assertEqual("443/tcp https on 10.0.0.5",state["candidates"][1]["display"])
        self.assertTrue(state["candidates"][0]["id"].startswith("p_"))
        element_config.set_element("Ports",{"port_statuses":["open","filtered"]})
        self.assertEqual(["22","443","8080"],[candidate["value"] for candidate in resolve.candidates(self.row,["Ports"])["ports"]["candidates"]])
    def test_loot_feeds_and_secrets(self):
        rows=[{"id":7,"kind":"password","username":"alice","secret":"Winter2024!","kind_label":"Password"},{"id":8,"kind":"hash","username":"","secret":"aad3b435b51404eeaad3b435b51404ee","kind_label":"Hash"}]
        password=self.state("Password",rows)
        self.assertEqual([("loot:7","Winter2024!","alice (password)",True)],[(c["id"],c["value"],c["display"],c["secret"]) for c in password["candidates"]])
        self.assertEqual("single",password["state"])
        self.assertEqual(["alice"],[candidate["value"] for candidate in self.state("Username",rows)["candidates"]])
        self.assertEqual("missing",self.state("Password")["state"])
    def test_choose_message_hides_values_of_secret_looking_names(self):
        model.add_values(self.row,"element:VpnPassphrase",["Plain-one","Plain-two"],"manual")
        model.add_values(self.row,"element:Session_Id",["abc-123","def-456"],"manual")
        model.add_values(self.row,"element:Basedir",["/srv/a","/srv/b"],"manual")
        states=resolve.candidates(self.row,["VpnPassphrase","Session_Id","Basedir"],self.config)
        self.assertFalse(states["vpnpassphrase"]["secret"])
        result=resolve.selection_map(states,{},strict=True)
        self.assertEqual(3,len(result["errors"]))
        text=" ".join(result["errors"])
        for value in ("Plain-one","Plain-two","abc-123","def-456"):self.assertNotIn(value,text)
        self.assertIn(resolve.SECRET_MASK,result["errors"][0]);self.assertIn(states["vpnpassphrase"]["candidates"][0]["id"],result["errors"][0])
        self.assertIn("/srv/a, /srv/b",result["errors"][2])
    def test_nt_hash_and_token_read_their_own_loot(self):
        rows=[{"id":1,"kind":"hash","username":"admin","secret":"31d6cfe0d16ae931b73c59d7e0c089c0","hash_type":"NTLM","hashcat_mode":1000,"kind_label":"Hash"},{"id":2,"kind":"hash","username":"","secret":"$2y$10$abcdefghijklmnopqrstuu","hash_type":"bcrypt","hashcat_mode":3200,"kind_label":"Hash"},{"id":3,"kind":"hash","username":"bob","secret":"8846f7eaee8fb117ad06bdd830b7586c","hash_type":"nt","hashcat_mode":None,"kind_label":"Hash"},{"id":4,"kind":"token","username":"","secret":"eyJhbGciOi.x.y","kind_label":"Token"}]
        self.assertIn("loot:nt_hash",element_config.feed_options("secret"));self.assertIn("loot:token",element_config.feed_options("secret"))
        element_config.set_element("NT_Hash",{"feeds":["loot:nt_hash"]})
        element_config.set_element("Token",{"feeds":["loot:token"]})
        config=element_config.load()
        states=resolve.candidates(self.row,["NT_Hash","Token","Hash"],config,rows)
        self.assertEqual(["loot:1","loot:3"],[candidate["id"] for candidate in states["nt_hash"]["candidates"]])
        self.assertEqual(["loot:4"],[candidate["id"] for candidate in states["token"]["candidates"]])
        self.assertEqual(["loot:1","loot:2","loot:3"],[candidate["id"] for candidate in states["hash"]["candidates"]])
    def test_states(self):
        self.assertEqual("missing",self.state("Output")["state"])
        self.assertEqual("choose",self.state("Wordlist")["state"])
        model.add_values(self.row,"element:Wordlist",["/w.txt"],"migrated")
        self.assertEqual(("single","/w.txt"),(self.state("Wordlist")["state"],resolve.default_value(self.state("Wordlist"))))
        self.assertEqual("choose",self.state("LPORT")["state"])
        element_config.set_element("LPORT",{"default_choice":"4444"})
        lport=resolve.candidates(self.row,["LPORT"])["lport"]
        self.assertEqual("single",lport["state"]);self.assertEqual("4444",resolve.default_value(lport))
        model.add_values(self.row,"element:LPORT",["9001"],"manual")
        lport=resolve.candidates(self.row,["LPORT"])["lport"]
        self.assertEqual(("single","9001"),(lport["state"],resolve.default_value(lport)))
        model.add_values(self.row,"online.domains",["a.example","b.example"],"manual")
        domain=self.state("Domain")
        self.assertEqual("choose",domain["state"])
        model.set_default(self.row,"Domain",[domain["candidates"][1]["id"]])
        domain=self.state("Domain")
        self.assertEqual(("default","b.example"),(domain["state"],resolve.default_value(domain)))
        self.assertTrue(domain["candidates"][1]["is_default"])
class SelectionTests(_Isolated):
    def setUp(self):
        super().setUp()
        model.add_values(self.row,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"],"manual")
        model.merge_ports(self.row,[{"port":22},{"port":80},{"port":443}],"nmap")
        self.states=resolve.candidates(self.row,["IPv4","Ports","Password"],self.config,[{"id":3,"kind":"password","username":"bob","secret":"S3cret!","kind_label":"Password"}])
    def test_strict_mode_names_the_choices(self):
        result=resolve.selection_map(self.states,{},strict=True)
        self.assertEqual({"password":"S3cret!"},result["map"])
        self.assertEqual(['Choose a value for {IPv4}: pass values={"IPv4": ...}. Candidates: 10.0.0.5, 10.0.0.6','Choose a value for {Ports}: pass values={"Ports": ...}. Candidates: 22, 80, 443'],result["errors"])
        self.assertEqual([],resolve.selection_map(self.states,{}).get("errors"))
    def test_literals_refs_and_new_values(self):
        ports=self.states["ports"]["candidates"]
        result=resolve.selection_map(self.states,{"ipv4":"10.0.0.6","Ports":{"refs":[ports[0]["id"],ports[2]["id"]]},"Password":{"ref":"loot:3"}},strict=True)
        self.assertEqual({"ipv4":"10.0.0.6","ports":"22,443","password":"S3cret!"},result["map"])
        self.assertEqual([],result["errors"])
        result=resolve.selection_map(self.states,{"IPv4":"10.0.0.99","Ports":["22","80"]})
        self.assertEqual([{"element":"IPv4","value":"10.0.0.99"}],result["new_values"])
        self.assertEqual("22,80",result["map"]["ports"])
        self.assertTrue(resolve.selection_map(self.states,{"IPv4":["10.0.0.5","10.0.0.6"]})["errors"])
        self.assertTrue(resolve.selection_map(self.states,{"IPv4":"not-an-ip"})["errors"])
        self.assertTrue(resolve.selection_map(self.states,{"IPv4":{"ref":"c_nope"}})["errors"])
    def test_each(self):
        result=resolve.selection_map(self.states,{"Ports":{"values":["22","80"],"mode":"each"}})
        self.assertEqual({"element":"ports","values":["22","80"]},result["each"])
        self.assertEqual("22",result["map"]["ports"])
    def test_default_map(self):
        self.assertEqual({},{key:value for key,value in resolve.default_map(self.row,self.config).items() if key in ("ipv4","ports")})
        loose=resolve.default_map(self.row,self.config,strict=False)
        self.assertEqual(("10.0.0.5","22,80,443"),(loose["ipv4"],loose["ports"]))
class LiveContextTests(_Isolated):
    def live(self,values):
        store=ts.Store()
        self.assertTrue(store.upsert_target(None,"web01","not_used",values)[0])
        store=ts.Store();store.set_live_target(store.targets[0]["id"])
        return store.targets[0]["id"]
    def test_live_context_fills_unambiguous_values_and_counts_the_rest(self):
        tid=self.live({"IPv4":"10.0.0.5"})
        ok,_message,_result=ts.Store().mutate(tid,lambda row:model.add_values(row,"online.domains",["a.example","b.example"],"manual"))
        self.assertTrue(ok)
        ctx=search_service.LiveTargetContext()
        self.assertEqual(("web01",tid,"10.0.0.5"),(ctx.name,ctx.target_id,ctx.map["ipv4"]))
        self.assertNotIn("domain",ctx.map)
        self.assertEqual(["Domain"],ctx.choose)
        data=ctx.live_target_data()
        self.assertEqual({"domain":2},data["choices"]);self.assertEqual(tid,data["target_id"])
        self.assertIn("IPv4",data["names"])
        self.assertEqual("nmap 10.0.0.5 {Domain}",search_service.CommandReplacer(ctx).apply("nmap {IPv4} {Domain}"))
        self.assertFalse(ctx.changed())
        ts.Store().mutate(tid,lambda row:model.add_values(row,"network.hostnames",["web01"],"manual"))
        self.assertTrue(ctx.changed())
        ctx.reload()
        self.assertEqual("web01",ctx.map["host"])
    def test_selections_and_loot(self):
        tid=self.live({"IPv4":"10.0.0.5"})
        loot_service.add({"target_id":tid,"kind":"password","username":"alice","secret":"Winter2024!"})
        ctx=resolve.RunContext(selections={"IPv4":"10.0.0.7"})
        self.assertEqual("10.0.0.7",ctx.map["ipv4"])
        self.assertEqual(("Winter2024!","alice"),(ctx.map["password"],ctx.map["username"]))
        self.assertIn("Winter2024!",ctx.secret_values)
        other=ts.Store();other.upsert_target(None,"db01","not_used",{"IPv4":"10.0.0.9"})
        db=next(row for row in ts.Store().targets if row["name"]=="db01")
        self.assertEqual("10.0.0.9",resolve.RunContext(target_id=db["id"]).map["ipv4"])
    def test_run_candidates(self):
        tid=self.live({"IPv4":"10.0.0.5"})
        ts.Store().mutate(tid,lambda row:model.add_values(row,"online.domains",["a.example","b.example"],"manual"))
        found=resolve.run_candidates(["nmap {IPv4}","curl {URL} {Domain} {ipv4}","echo {Custom}"])
        self.assertEqual({"target_id":tid,"name":"web01","live":True},found["profile"])
        self.assertEqual(["IPv4","URL","Domain","Custom"],[element["name"] for element in found["elements"]])
        by_name={element["name"]:element for element in found["elements"]}
        self.assertEqual([1,2],by_name["IPv4"]["steps"])
        self.assertEqual(("single","missing","choose","missing"),tuple(by_name[name]["state"] for name in ("IPv4","URL","Domain","Custom")))
        self.assertTrue(found["needs_card"])
        self.assertEqual([{"target_id":tid,"name":"web01","live":True}],found["profiles"])
        with self.assertRaises(ValueError):resolve.run_candidates(["x {IPv4}"],target_id="nope")
    def test_no_live_profile(self):
        found=resolve.run_candidates(["nmap {IPv4}"])
        self.assertEqual("",found["profile"]["target_id"])
        self.assertEqual("missing",found["elements"][0]["state"])
        self.assertEqual({},{key:value for key,value in search_service.LiveTargetContext().map.items() if key=="ipv4"})
if __name__=="__main__":unittest.main()
