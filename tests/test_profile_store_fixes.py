import json,os,sqlite3,threading,time,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import search_service
from Cores.Services import targets_service as ts
from Cores.Services.profiles import element_config,migrate,model,resolve
REGISTRY={name:{"priority":0,"manual":False} for name in ("IPv4","Domain","LHOST","Wordlist")}
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with sqlite3.connect(common_db.db_path()) as con:common_db.ensure_schema(con)
    def tearDown(self):self.iso.stop()
    def write_old(self,rows,registry=None,workspace=None):
        values_path,targets_path=ts._paths(workspace)
        os.makedirs(os.path.dirname(targets_path),exist_ok=True)
        with open(values_path,"w",encoding="utf-8") as handle:json.dump(registry or REGISTRY,handle)
        with open(targets_path,"w",encoding="utf-8") as handle:json.dump(rows,handle)
        return values_path,targets_path
    def backups(self):
        with sqlite3.connect(common_db.db_path()) as con:return {(row[0],row[1]):row[2] for row in con.execute("SELECT workspace_id,doc_name,data FROM TargetsV1Backup")}
    def row(self,target_id,workspace=None):return next(item for item in ts.Store(workspace).targets if item["id"]==target_id)
    def addresses(self,target_id):return [entry["value"] for entry in self.row(target_id)["profile"]["fields"].get("network.ipv4_addresses",[])]
    def new_target(self,name="P1"):
        ok,_message,row=ts.Store().create_profile_target(name,"host")
        self.assertTrue(ok)
        return row["id"]
def add_address(address,delay=0):
    def change(work):
        if delay:time.sleep(delay)
        return model.add_values(work,"network.ipv4_addresses",[address],"manual")
    return change
class LockTests(_Isolated):
    def test_two_threads_on_one_store_keep_both_changes(self):
        target_id=self.new_target()
        store=ts.Store()
        results=[]
        slow=threading.Thread(target=lambda:results.append(store.mutate(target_id,add_address("10.0.0.1",0.4))[0]))
        slow.start();time.sleep(0.1)
        results.append(store.mutate(target_id,add_address("10.0.0.2"))[0])
        slow.join()
        self.assertEqual([True,True],results)
        self.assertEqual(["10.0.0.1","10.0.0.2"],self.addresses(target_id))
    def test_a_stale_store_reloads_before_every_writer(self):
        target_id=self.new_target();other_id=self.new_target("P2")
        writers=(lambda store:store.set_target_engagement_status(target_id,"in_progress"),lambda store:store.set_live_target(target_id),lambda store:store.set_target_status(target_id,"live"),lambda store:store.delete_target(other_id),lambda store:store.set_target_services(target_id,[{"port":22}]))
        for index,writer in enumerate(writers):
            first=ts.Store();stale=ts.Store()
            self.assertTrue(first.mutate(target_id,add_address(f"10.0.1.{index+1}"))[0])
            self.assertTrue(writer(stale)[0])
            self.assertIn(f"10.0.1.{index+1}",self.addresses(target_id),index)
    def test_a_stale_direct_save_writes_only_its_own_rows(self):
        target_id=self.new_target();other_id=self.new_target("P2")
        stale=ts.Store()
        self.assertTrue(ts.Store().mutate(target_id,add_address("10.0.0.7"))[0])
        row=next(item for item in stale.targets if item["id"]==other_id)
        row["archived"]=True;row["archived_at"]="2026-12-01T00:00:00+00:00";row["archived_reason"]="done"
        self.assertTrue(stale.save_targets())
        self.assertEqual(["10.0.0.7"],self.addresses(target_id))
        self.assertTrue(self.row(other_id)["archived"])
    def test_the_lock_is_one_per_workspace(self):
        self.assertIs(ts.workspace_lock("a"),ts.workspace_lock("a"))
        self.assertIsNot(ts.workspace_lock("a"),ts.workspace_lock("b"))
class BackupTests(_Isolated):
    def test_backup_holds_the_values_file_from_before_the_upgrade(self):
        values_path,targets_path=self.write_old([{"id":"a1","name":"one","status":"live","values":{"IPv4":"10.0.0.5"}}])
        with open(values_path,encoding="utf-8") as handle:original=handle.read()
        store=ts.Store()
        self.assertTrue(set(element_config.visible_builtin_names())<=set(store.values))
        self.assertEqual(original,self.backups()[("default","target_values.json")])
    def test_nothing_on_schema_2_is_written_until_a_backup_exists(self):
        _values_path,targets_path=self.write_old([{"id":"a1","name":"one","status":"live","values":{"IPv4":"10.0.0.5"}}])
        with open(targets_path,encoding="utf-8") as handle:original=handle.read()
        real=migrate.ensure_backup
        migrate.ensure_backup=lambda workspace_id,documents=None:False
        try:
            store=ts.Store()
            self.assertEqual((False,"Save failed"),store.upsert_target("a1","one","live",{"IPv4":"10.0.0.6"}))
            self.assertEqual((False,"Save failed"),store.set_target_engagement_status("a1","in_progress"))
        finally:migrate.ensure_backup=real
        with open(targets_path,encoding="utf-8") as handle:self.assertEqual(original,handle.read())
        store=ts.Store()
        self.assertEqual(original,self.backups()[("default","Targets.json")])
        self.assertEqual(2,self.row("a1")["schema"])
    def test_deleting_a_workspace_drops_its_backup(self):
        ok,_message,workspace=ts.create_profile("Second")
        self.write_old([{"id":"b1","name":"two","values":{"IPv4":"10.0.0.8"}}],workspace=workspace)
        ts.Store(workspace)
        self.assertIn((workspace,"Targets.json"),self.backups())
        self.assertTrue(ts.delete_profile(workspace)[0])
        self.assertFalse(any(key[0]==workspace for key in self.backups()))
class ChoiceLeakTests(_Isolated):
    def test_old_listener_values_stay_on_their_own_target(self):
        self.write_old([{"id":"a1","name":"attacker","status":"live","values":{"IPv4":"10.0.0.5","LHOST":"10.9.9.9","Wordlist":"/w.txt"}},{"id":"a2","name":"other","values":{"IPv4":"10.0.0.6"}}])
        ok,_message,workspace=ts.create_profile("Second")
        ts.Store(workspace).upsert_target(None,"elsewhere","not_used",{})
        ts.Store()
        self.assertEqual([],element_config.element("LHOST")["choices"])
        self.assertEqual([choice["value"] for choice in next(item for item in element_config.builtin_definitions() if item["id"]=="wordlist")["choices"]],[choice["value"] for choice in element_config.element("Wordlist")["choices"]])
        own=resolve.RunContext(target_id="a1",strict=True)
        self.assertEqual(("10.9.9.9","/w.txt","10.0.0.5"),(own.map.get("lhost"),own.map.get("wordlist"),own.map.get("ipv4")))
        other=resolve.RunContext(target_id="a2",strict=True)
        self.assertNotIn("lhost",other.map);self.assertEqual("10.0.0.6",other.map["ipv4"])
        self.assertEqual("{LHOST} 10.0.0.6",search_service.CommandReplacer(other).apply("{LHOST} {IPv4}"))
        elsewhere=ts.Store(workspace).targets[0]
        self.assertNotIn("lhost",resolve.RunContext(target_id=elsewhere["id"],workspace_id=workspace).map)
    def test_a_lone_choice_fills_only_as_the_default_choice(self):
        element_config.set_element("Wordlist",{"choices":["/a.txt"]})
        row={"id":"t1","name":"ACME","status":"live","schema":2,"kind":"host","revision":1,"values":{},"profile":model.empty_profile()}
        self.assertEqual("choose",resolve.candidates(row,["Wordlist"])["wordlist"]["state"])
        self.assertNotIn("wordlist",resolve.default_map(row,None))
        element_config.set_element("Wordlist",{"default_choice":"/a.txt"})
        self.assertEqual("single",resolve.candidates(row,["Wordlist"])["wordlist"]["state"])
        self.assertEqual("/a.txt",resolve.default_map(row,None)["wordlist"])
class RemoveKeyTests(_Isolated):
    def test_element_settings_stay_while_another_workspace_lists_the_element(self):
        ok,_message,workspace=ts.create_profile("Second")
        self.assertTrue(ts.Store(workspace).add_key("VpnSecret",0)[0])
        element_config.set_element("VpnSecret",{"value_type":"secret"})
        store=ts.Store();store.add_key("VpnSecret",0)
        self.assertEqual((True,"Removed"),store.remove_key("VpnSecret"))
        self.assertEqual("secret",element_config.element("VpnSecret")["value_type"])
        self.assertEqual((True,"Removed"),ts.Store(workspace).remove_key("VpnSecret"))
        self.assertEqual("text",element_config.element("VpnSecret")["value_type"])
class SecretMessageTests(_Isolated):
    def test_choose_message_never_shows_a_secret(self):
        config=element_config.load()
        row={"id":"t1","name":"ACME","status":"live","schema":2,"kind":"host","revision":1,"values":{},"profile":model.empty_profile()}
        model.add_values(row,"element:Password",["Winter2024!","Hi"],"manual",config=config)
        result=resolve.selection_map(resolve.candidates(row,["Password"],config),{},strict=True)
        self.assertEqual(1,len(result["errors"]))
        self.assertNotIn("Winter2024!",result["errors"][0]);self.assertNotIn("Hi,",result["errors"][0]+",")
        self.assertIn(model.MASK,result["errors"][0])
        self.assertTrue(all(candidate["display"]==model.MASK for candidate in resolve.candidates(row,["Password"],config)["password"]["candidates"]))
class SecretProjectionTests(_Isolated):
    def test_secret_typed_elements_stay_out_of_values_and_still_fill_runs(self):
        self.write_old([{"id":"a1","name":"one","status":"live","values":{"IPv4":"10.0.0.5","Password":"Winter2024!"}}],{"IPv4":{"priority":0},"Password":{"priority":0},"SNMPCommunity":{"priority":0}})
        ts.Store()
        element_config.set_element("SNMPCommunity",{"value_type":"secret"})
        self.assertTrue(ts.Store().mutate("a1",lambda work:model.add_values(work,"element:SNMPCommunity",["c0mmun1ty"],"manual"))[0])
        row=self.row("a1")
        self.assertEqual({"IPv4":"10.0.0.5"},row["values"])
        self.assertEqual({"Password":"Winter2024!","SNMPCommunity":"c0mmun1ty"},model.secret_projection(row))
        live=search_service.LiveTargetContext()
        self.assertEqual("10.0.0.5 Winter2024! c0mmun1ty",search_service.CommandReplacer(live).apply("{IPv4} {Password} {SNMPCommunity}"))
        self.assertIn("c0mmun1ty",live.secret_values)
        self.assertEqual((True,"Updated"),ts.Store().upsert_target("a1","one","live",{"Password":""}))
        self.assertNotIn("password",resolve.RunContext(target_id="a1").map)
        self.assertEqual((True,"Updated"),ts.Store().upsert_target("a1","one","live",{"Password":"Summer2025!"}))
        self.assertEqual("Summer2025!",resolve.RunContext(target_id="a1").map["password"])
        self.assertNotIn("Password",self.row("a1")["values"])
class LegacyClearTests(_Isolated):
    def test_an_empty_old_style_write_clears_like_2_0_1(self):
        store=ts.Store();store.add_key("Domain_X",0)
        self.assertEqual((True,"Created"),store.upsert_target(None,"T1","not_used",{"IPv4":"10.0.0.1","Domain_X":"a.example"}))
        target_id=ts.Store().targets[0]["id"]
        self.assertEqual({"IPv4":"10.0.0.1","Domain_X":"a.example"},self.row(target_id)["values"])
        self.assertEqual((True,"Updated"),ts.Store().upsert_target(target_id,"T1","not_used",{"IPv4":"","Domain_X":""}))
        self.assertEqual({},self.row(target_id)["values"])
    def test_a_chain_write_and_its_clear(self):
        target_id=self.new_target()
        ts.Store().upsert_target(target_id,"P1","not_used",{"IPv4":"10.0.0.77"},source="chain")
        self.assertEqual("10.0.0.77",self.row(target_id)["values"]["IPv4"])
        ts.Store().upsert_target(target_id,"P1","not_used",{"IPv4":""},source="chain")
        self.assertNotIn("IPv4",self.row(target_id)["values"])
    def test_scan_and_form_values_survive_a_clear(self):
        target_id=self.new_target()
        ts.Store().mutate(target_id,lambda work:model.add_values(work,"network.ipv4_addresses",["10.0.0.5"],"nmap"))
        ts.Store().upsert_target(target_id,"P1","not_used",{"IPv4":"10.0.0.9"})
        self.assertEqual("10.0.0.9",self.row(target_id)["values"]["IPv4"])
        ts.Store().upsert_target(target_id,"P1","not_used",{"IPv4":""})
        self.assertEqual(["10.0.0.5"],self.addresses(target_id))
        ts.Store().upsert_target(target_id,"P1","not_used",{"IPv4":""})
        self.assertEqual(["10.0.0.5"],self.addresses(target_id))
    def test_migrated_values_clear_and_direct_pops_route_the_same_way(self):
        self.write_old([{"id":"a1","name":"one","status":"live","values":{"IPv4":"10.0.0.5","Domain":"acme.example"}}])
        store=ts.Store()
        store.targets[0]["values"].pop("Domain")
        self.assertTrue(store.save_targets())
        self.assertEqual((True,"Updated"),ts.Store().upsert_target("a1","one","live",{"IPv4":""}))
        self.assertEqual({},self.row("a1")["values"])
    def test_set_target_services_replaces_the_ports_it_wrote(self):
        target_id=self.new_target()
        ts.Store().mutate(target_id,lambda work:model.merge_ports(work,[{"port":443,"protocol":"tcp","status":"open"}],"nmap"))
        ts.Store().set_target_services(target_id,[{"port":22,"proto":"tcp","service":"ssh"}])
        ts.Store().set_target_services(target_id,[{"port":80,"proto":"tcp"}])
        self.assertEqual([80,443],sorted(item["port"] for item in self.row(target_id)["services"]))
        ts.Store().set_target_services(target_id,[])
        self.assertEqual([443],[item["port"] for item in self.row(target_id)["services"]])
class MalformedDocumentTests(_Isolated):
    def test_entries_without_string_ids_do_not_crash(self):
        config=element_config.load()
        row={"id":"t1","name":"ACME","status":"live","schema":2,"kind":"host","revision":1,"values":{},"profile":model.empty_profile()}
        row["profile"]["element_values"]["Foo"]=[{"value":"a"},{"id":["x"],"value":"b"}]
        row["profile"]["ports"]=[{"port":21,"protocol":"tcp","status":"open"},{"id":["y"],"port":25,"protocol":"tcp","status":"open"}]
        document={"element_values":{"Foo":[{"value":"a"},{"id":["x"],"value":"b"},{"id":None,"value":"c"}]},"ports":[{"port":22,"id":["x"]},{"port":23}],"records":{"hosts":[{"id":["x"],"fields":{"host_name":"web"}},{"fields":{"host_name":"db"}}]}}
        self.assertEqual([],model.apply_document(row,document,"import",config))
        self.assertEqual(["a","b","c"],[entry["value"] for entry in row["profile"]["element_values"]["Foo"]])
        self.assertEqual([22,23],[entry["port"] for entry in row["profile"]["ports"]])
        self.assertEqual(2,len(row["profile"]["records"]["hosts"]))
        model.merge_ports(row,[{"port":22,"id":["x"]}],"api")
        self.assertEqual(0,model.remove_values(row,"element:Foo",["nothing"]))
        self.assertEqual(0,model.remove_ports(row,["nothing"]))
class RenameMergeTests(_Isolated):
    def test_merging_secret_elements_keeps_values_that_differ_in_case(self):
        target_id=self.new_target()
        store=ts.Store()
        for name in ("SecretA","SecretB"):
            store.add_key(name,0);element_config.set_element(name,{"value_type":"secret"})
        def change(work):
            model.add_values(work,"element:SecretA",["Passw0rd"],"manual")
            work["profile"]["element_values"]["SecretB"]={"id":"v_aaaaaaaaaaaa","value":"passw0rd","source":"manual"}
        self.assertTrue(ts.Store().mutate(target_id,change)[0])
        self.assertTrue(ts.Store().bulk_rename(["SecretA"],"SecretB")[0])
        self.assertEqual(["passw0rd","Passw0rd"],[entry["value"] for entry in self.row(target_id)["profile"]["element_values"]["SecretB"]])
class SpeedTests(_Isolated):
    def test_the_parity_check_resolves_only_the_old_keys(self):
        seen=[]
        real=resolve.candidates
        def spy(row,names,config=None,loot_rows=None):
            seen.append(len(list(names)))
            return real(row,names,config,loot_rows)
        resolve.candidates=spy
        try:migrate.upgrade_row({"id":"a1","name":"one","values":{"IPv4":"10.0.0.5","Domain":"acme.example"}},["IPv4","Domain"],element_config.load())
        finally:resolve.candidates=real
        self.assertEqual(2,seen[0])
    def test_element_from_returns_a_copy(self):
        config=element_config.load()
        found=element_config.element_from(config,"LPORT")
        found["choices"].append({"id":"c","value":"1","label":""});found["feeds"].append("x");found["choices"][0]["value"]="changed"
        again=element_config.element_from(config,"LPORT")
        self.assertEqual(["4444","443","8080"],[choice["value"] for choice in again["choices"]])
        self.assertEqual([],again["feeds"])
if __name__=="__main__":unittest.main()
