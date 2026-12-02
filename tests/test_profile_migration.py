import json,os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db,doc_store,recycle_bin,target_profiles
from Cores.Services import search_service
from Cores.Services import targets_service as ts
from Cores.Services.profiles import element_config,migrate,model,resolve
OLD_ROWS=[
 {"id":"a1","name":"plain","status":"live","engagement_status":"in_progress","created":"2025-01-01T00:00:00+00:00","updated":"2025-01-02T00:00:00+00:00","values":{"IPv4":"10.0.0.5","Domain":"acme.example","URL":"https://acme.example/login","Ports":"22,80,443","Port":"8443","Host":"web01"}},
 {"id":"a2","name":"odd shapes","status":"not_used","values":{"IPv4":"10.0.0.1, 10.0.0.2","CIDR":"10.0.0.0/24 10.0.1.0/24","Ports":"22, 80","Port":"8000-8100","Host":"DC01","URL":"HTTP://ACME.example","Domain":"localhost"}},
 {"id":"a3","name":"cidr in ipv4","status":"not_used","values":{"IPv4":"10.0.0.0/24","Ports":"80,80","Wordlist":"/usr/share/wordlists/rockyou.txt","LPORT":"9001"}},
 {"id":"a4","name":"secrets","status":"not_used","values":{"Password":"Winter2024!","Hash":"aad3b435b51404eeaad3b435b51404ee","Username":"alice","API_Key":"sk-123"}},
 {"id":"a5","name":"user elements","status":"not_used","values":{"IP":"10.0.0.9","RHOST":"10.0.0.10","Target":"box one","ipv4":"10.9.9.9"}},
 {"id":"a6","name":"archived","status":"live","archived":True,"archived_at":"2025-03-01T00:00:00+00:00","archived_reason":"done","last_used_at":"2025-02-01T00:00:00+00:00","values":{"IPv4":"192.0.2.1"},"services":[{"port":22,"proto":"tcp","service":"ssh","version":"OpenSSH 9.6"},{"port":53,"proto":"udp","service":"domain","version":""}]},
 {"id":"a7","name":"services and ports","status":"not_used","values":{"Ports":"443,22"},"services":[{"port":22,"proto":"tcp","service":"ssh","version":"OpenSSH 9.6"},{"port":443,"proto":"tcp","service":"https","version":"nginx 1.24"}]},
 {"id":"a8","name":"empty","status":"not_used","values":{}},
]
REGISTRY={name:{"priority":0,"manual":False} for name in ("IPv4","Domain","URL","Ports","Port","Host","CIDR","Wordlist","LPORT","Password","Hash","Username","API_Key","IP","RHOST","Target")}
def command_for(values):return " ".join("{%s}"%key for key in values)
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with sqlite3.connect(common_db.db_path()) as con:common_db.ensure_schema(con)
    def tearDown(self):self.iso.stop()
    def write_old(self,rows=None,registry=None,workspace=None):
        values_path,targets_path=ts._paths(workspace)
        os.makedirs(os.path.dirname(targets_path),exist_ok=True)
        with open(values_path,"w",encoding="utf-8") as handle:json.dump(registry or REGISTRY,handle)
        with open(targets_path,"w",encoding="utf-8") as handle:json.dump(rows if rows is not None else OLD_ROWS,handle)
        return targets_path
    def on_disk(self,workspace=None):
        with open(ts._paths(workspace)[1],encoding="utf-8") as handle:return json.load(handle)
    def backups(self):
        with sqlite3.connect(common_db.db_path()) as con:return {(row[0],row[1]):row[2] for row in con.execute("SELECT workspace_id,doc_name,data FROM TargetsV1Backup")}
class UpgradeRowTests(_Isolated):
    def test_every_old_value_resolves_exactly_as_before(self):
        config=element_config.load()
        for old in OLD_ROWS:
            new,changed=migrate.upgrade_row(dict(old),list(REGISTRY),config)
            self.assertTrue(changed)
            self.assertEqual({},migrate.parity_report(old,new,config),old["name"])
            strict=resolve.default_map(new,config,strict=True)
            for key,value in old["values"].items():self.assertEqual(value,strict[key.lower()],(old["name"],key))
            self.assertEqual([],model.validate_row(new),old["name"])
    def test_rule_choices(self):
        config=element_config.load()
        plain,_changed=migrate.upgrade_row(dict(OLD_ROWS[0]),list(REGISTRY),config)
        profile=plain["profile"]
        self.assertEqual(["10.0.0.5"],[entry["value"] for entry in profile["fields"]["network.ipv4_addresses"]])
        self.assertEqual(["acme.example"],[entry["value"] for entry in profile["fields"]["online.domains"]])
        self.assertEqual(["web01"],[entry["value"] for entry in profile["fields"]["network.hostnames"]])
        self.assertEqual([22,80,443,8443],[entry["port"] for entry in profile["ports"]])
        self.assertTrue(all(entry["source"]=="migrated" and entry["status"]=="open" for entry in profile["ports"]))
        self.assertEqual(3,len(profile["defaults"]["ports"]["ids"]))
        self.assertTrue(all(pin["by"]=="migration" for pin in profile["defaults"].values()))
        self.assertEqual({},profile["element_values"])
        self.assertEqual((2,"host",1),(plain["schema"],plain["kind"],plain["revision"]))
        self.assertEqual(("in_progress","live"),(plain["engagement_status"],plain["status"]))
        odd,_changed=migrate.upgrade_row(dict(OLD_ROWS[1]),list(REGISTRY),config)
        direct=odd["profile"]["element_values"]
        self.assertEqual({"IPv4","CIDR","Ports","Port","Host","URL","Domain"},set(direct))
        self.assertTrue(all(entry["unchecked"] for entries in direct.values() for entry in entries))
        self.assertEqual({},odd["profile"]["fields"])
    def test_services_merge_with_port_values(self):
        config=element_config.load()
        new,_changed=migrate.upgrade_row(dict(OLD_ROWS[6]),list(REGISTRY),config)
        self.assertEqual([(443,"https","nginx 1.24"),(22,"ssh","OpenSSH 9.6")],[(entry["port"],entry["service"],entry["version"]) for entry in new["profile"]["ports"]])
        self.assertEqual(sorted(OLD_ROWS[6]["services"],key=lambda item:item["port"]),sorted(new["services"],key=lambda item:item["port"]))
        self.assertEqual("443,22",new["values"]["Ports"])
        archived,_changed=migrate.upgrade_row(dict(OLD_ROWS[5]),list(REGISTRY),config)
        self.assertEqual(OLD_ROWS[5]["services"],archived["services"])
        for key in ("archived","archived_at","archived_reason","last_used_at"):self.assertEqual(OLD_ROWS[5][key],archived[key])
    def test_udp_service_port_in_old_ports_is_not_doubled_as_tcp(self):
        config=element_config.load()
        row={"id":"a9","name":"udp service","status":"not_used","values":{"Ports":"22,161"},"services":[{"port":22,"proto":"tcp","service":"ssh","version":""},{"port":161,"proto":"udp","service":"snmp","version":""}]}
        new,_changed=migrate.upgrade_row(dict(row),list(REGISTRY),config)
        self.assertEqual([(22,"tcp"),(161,"udp")],sorted((entry["port"],entry["protocol"]) for entry in new["profile"]["ports"]))
        self.assertEqual({},migrate.parity_report(row,new,config))
    def test_idempotent(self):
        config=element_config.load()
        new,_changed=migrate.upgrade_row(dict(OLD_ROWS[0]),list(REGISTRY),config)
        again,changed=migrate.upgrade_row(new,list(REGISTRY),config)
        self.assertFalse(changed);self.assertIs(new,again)
class StoreUpgradeTests(_Isolated):
    def test_store_load_backs_up_upgrades_and_keeps_every_fill(self):
        path=self.write_old()
        with open(path,encoding="utf-8") as handle:original=handle.read()
        store=ts.Store()
        rows={row["name"]:row for row in self.on_disk()}
        self.assertTrue(all(row["schema"]==2 for row in rows.values()))
        self.assertEqual(original,self.backups()[("default","Targets.json")])
        self.assertIn(("default","target_values.json"),self.backups())
        for old in OLD_ROWS:
            row=rows[old["name"]]
            lowered={key.lower():value for key,value in row["values"].items()}
            for key,value in old["values"].items():
                if element_config.element(key)["secret"]:self.assertNotIn(key.lower(),lowered,(old["name"],key))
                else:self.assertEqual(value,lowered[key.lower()],(old["name"],key))
        self.assertEqual("10.9.9.9",rows["user elements"]["values"]["IPv4"])
        self.assertTrue(rows["archived"]["archived"]);self.assertEqual("not_used",rows["archived"]["status"])
        self.assertEqual("live",rows["plain"]["status"])
        ctx=search_service.LiveTargetContext()
        self.assertEqual("plain",ctx.name)
        old=OLD_ROWS[0]["values"]
        self.assertEqual(" ".join(old.values()),search_service.CommandReplacer(ctx).apply(command_for(old)))
        self.assertEqual([choice["value"] for choice in next(item for item in element_config.builtin_definitions() if item["id"]=="wordlist")["choices"]],[choice["value"] for choice in element_config.element("Wordlist")["choices"]])
        self.assertNotIn("9001",[choice["value"] for choice in element_config.element("LPORT")["choices"]])
        self.assertEqual("9001",resolve.RunContext(target_id="a3",strict=True).map["lport"])
        self.assertTrue(set(element_config.visible_builtin_names())<=set(store.values))
    def test_every_row_fills_every_command_as_before(self):
        self.write_old()
        ts.Store()
        for old in OLD_ROWS:
            if not old["values"] or old.get("archived_at"):continue
            ctx=resolve.RunContext(target_id=old["id"],strict=True)
            self.assertEqual(" ".join(old["values"].values()),search_service.CommandReplacer(ctx).apply(command_for(old["values"])),old["name"])
    def test_second_load_changes_nothing(self):
        self.write_old()
        ts.Store()
        first=self.on_disk()
        before=self.backups()
        ts.Store()
        self.assertEqual(first,self.on_disk())
        self.assertEqual(before,self.backups())
    def test_no_save_without_a_backup(self):
        path=self.write_old()
        with open(path,encoding="utf-8") as handle:original=handle.read()
        real=migrate.ensure_backup
        migrate.ensure_backup=lambda workspace_id,documents=None:False
        try:store=ts.Store()
        finally:migrate.ensure_backup=real
        with open(path,encoding="utf-8") as handle:self.assertEqual(original,handle.read())
        self.assertTrue(all(row["schema"]==2 for row in store.targets))
        ts.Store()
        self.assertEqual(2,self.on_disk()[0]["schema"])
    def test_backup_is_written_once_and_restore_brings_back_the_old_rows(self):
        path=self.write_old()
        with open(path,encoding="utf-8") as handle:original=json.load(handle)
        ts.Store()
        store=ts.Store();store.upsert_target(None,"later","not_used",{"IPv4":"10.1.1.1"})
        self.assertEqual(original,json.loads(self.backups()[("default","Targets.json")]))
        store=ts.Store();self.assertTrue(store.upsert_target("a1","plain renamed","live",{"IPv4":"10.0.0.50"})[0])
        preview=ts.restore_targets_preview()
        states={item["key"]:item["state"] for item in preview["profiles"]}
        self.assertEqual(("changed","unchanged"),(states["a1"],states["a2"]))
        self.assertEqual(({"changed":1,"unchanged":len(OLD_ROWS)-1,"deleted":0,"new_since":1},["later"]),(preview["counts"],[item["name"] for item in preview["new_since"]]))
        self.assertEqual("plain renamed",next(item for item in preview["profiles"] if item["key"]=="a1")["current_name"])
        result=ts.restore_targets_backup(None,["a2"])
        self.assertEqual((1,0),(result["restored"],result["recycled"]))
        self.assertEqual("plain renamed",ts.Store().get_target("a1")["name"])
        result=ts.restore_targets_backup()
        self.assertEqual((len(OLD_ROWS),1),(result["restored"],result["recycled"]))
        with sqlite3.connect(common_db.db_path()) as con:self.assertEqual(1,con.execute("SELECT COUNT(*) FROM RecycleBin WHERE entity_type=?",(recycle_bin.TYPE_TARGET,)).fetchone()[0])
        self.assertEqual(original,[row for row in self.on_disk() if row["name"]!="later"])
        self.assertEqual(sorted([row["name"] for row in OLD_ROWS]+["later"]),sorted(row["name"] for row in ts.Store().targets))
        self.assertEqual(0,ts.restore_targets_preview()["counts"]["changed"])
        with self.assertRaises(ValueError):ts.restore_targets_backup(None,["nope"])
        with self.assertRaises(ValueError):migrate.restore_backup("nowhere")
        self.assertFalse(migrate.restore_preview("nowhere")["available"])
        self.assertIn("default",migrate.backup_workspaces())
    def test_other_workspaces_and_the_old_file_name(self):
        ok,_message,workspace=target_profiles.create_profile("Client B")
        self.write_old([OLD_ROWS[0]],workspace=workspace)
        ts.Store(workspace)
        self.assertEqual(2,self.on_disk(workspace)[0]["schema"])
        self.assertIn((workspace,"Targets.json"),self.backups())
        old_path=os.path.join(self.dir,"Targes.json")
        with open(old_path,"w",encoding="utf-8") as handle:json.dump([OLD_ROWS[1]],handle)
        with open(ts._paths()[0],"w",encoding="utf-8") as handle:json.dump(REGISTRY,handle)
        store=ts.Store()
        self.assertEqual("10.0.0.1, 10.0.0.2",store.targets[0]["values"]["IPv4"])
        with open(old_path,encoding="utf-8") as handle:self.assertEqual(2,json.load(handle)[0]["schema"])
    def test_recycle_bin_payloads_upgrade_on_the_next_load(self):
        recycle_bin._restore_target({"target":dict(OLD_ROWS[0],status="not_used"),"profile_id":"default"})
        row=ts.Store().targets[0]
        self.assertEqual((2,"10.0.0.5"),(row["schema"],row["values"]["IPv4"]))
        tid=row["id"]
        self.assertTrue(ts.Store().delete_target(tid)[0])
        with sqlite3.connect(common_db.db_path()) as con:entry=con.execute("SELECT id FROM RecycleBin ORDER BY id DESC").fetchone()[0]
        self.assertTrue(recycle_bin.restore_entry(entry)[0])
        restored=ts.Store().targets[0]
        self.assertEqual((row["profile"],row["revision"]),(restored["profile"],restored["revision"]))
class LegacyWriteTests(_Isolated):
    def test_old_style_writes_go_through_the_model(self):
        self.write_old([OLD_ROWS[0]])
        store=ts.Store()
        tid=store.targets[0]["id"]
        revision=store.targets[0]["revision"]
        self.assertEqual((True,"Updated"),store.upsert_target(tid,"plain","not_used",{"IPv4":"10.0.0.99","Domain":""}))
        row=ts.Store().get_target(tid)
        self.assertEqual("10.0.0.99",row["values"]["IPv4"])
        self.assertEqual(["10.0.0.5","10.0.0.99"],[entry["value"] for entry in row["profile"]["fields"]["network.ipv4_addresses"]])
        self.assertEqual("legacy_api",row["profile"]["defaults"]["ipv4"]["by"])
        self.assertNotIn("domain",row["profile"]["defaults"])
        self.assertNotIn("Domain",row["values"])
        self.assertNotIn("online.domains",row["profile"]["fields"])
        self.assertEqual(revision+1,row["revision"])
    def test_direct_edits_of_values_and_services_are_routed(self):
        self.write_old([OLD_ROWS[0]])
        store=ts.Store()
        store.targets[0]["values"]["Host"]="web02"
        store.targets[0]["services"]=[{"port":3306,"proto":"tcp","service":"mysql","version":"8.0"}]
        self.assertTrue(store.save_targets())
        row=ts.Store().targets[0]
        self.assertEqual("web02",row["values"]["Host"])
        self.assertIn(3306,[entry["port"] for entry in row["profile"]["ports"]])
        self.assertIn({"port":3306,"proto":"tcp","service":"mysql","version":"8.0"},row["services"])
        self.assertEqual(4,len(row["profile"]["ports"])-1)
    def test_set_target_services_replaces_only_its_own_ports(self):
        store=ts.Store();store.upsert_target(None,"web01","not_used",{})
        tid=ts.Store().targets[0]["id"]
        ts.Store().mutate(tid,lambda work:model.merge_ports(work,[{"port":443,"protocol":"tcp","status":"open"}],"nmap"))
        ts.Store().set_target_services(tid,[{"port":22,"proto":"tcp","service":"ssh","version":""}])
        ts.Store().set_target_services(tid,[{"port":80,"proto":"tcp","service":"http","version":""}])
        self.assertEqual([80,443],sorted(item["port"] for item in ts.Store().targets[0]["services"]))
class StoreMethodTests(_Isolated):
    def test_create_save_and_conflict(self):
        store=ts.Store()
        ok,errors,_row=store.create_profile_target("ACME","organization",{"fields":{"company.company_name":"x"*201}})
        self.assertFalse(ok);self.assertEqual("company.company_name",errors[0]["path"])
        ok,message,row=store.create_profile_target("ACME","organization",{"fields":{"company.company_name":"ACME Corp","online.domains":["acme.example"]}})
        self.assertTrue(ok);self.assertEqual(("Created","organization",1,"ACME Corp"),(message,row["kind"],row["revision"],row["values"]["Company"]))
        self.assertFalse(ts.Store().create_profile_target("acme","host")[0])
        ok,message,saved=ts.Store().save_profile_document(row["id"],{"name":"ACME Ltd","kind":"network","document":{"fields":{"online.domains":["acme.example","acme.test"]}}},1)
        self.assertTrue(ok)
        self.assertEqual(("ACME Ltd","network",2),(saved["name"],saved["kind"],saved["revision"]))
        self.assertEqual({},saved["profile"]["fields"].get("company.company_name") or {})
        self.assertEqual((False,"conflict",None),ts.Store().save_profile_document(row["id"],{"name":"Late"},1))
        self.assertEqual((False,"Not found",None),ts.Store().save_profile_document("nope",{},1))
    def test_mutate_and_stale_stores(self):
        store=ts.Store();store.upsert_target(None,"web01","not_used",{})
        tid=store.targets[0]["id"]
        stale=ts.Store()
        ok,_message,result=ts.Store().mutate(tid,lambda row:model.add_values(row,"network.hostnames",["web01"],"manual"))
        self.assertTrue(ok);self.assertEqual(1,len(result["added"]))
        ok,_message,_result=stale.mutate(tid,lambda row:model.add_values(row,"network.ipv4_addresses",["10.0.0.5"],"manual"))
        self.assertTrue(ok)
        row=ts.Store().get_target(tid)
        self.assertEqual({"network.hostnames","network.ipv4_addresses"},set(row["profile"]["fields"]))
        def boom(row):raise ValueError("No.")
        self.assertEqual((False,"No.",None),ts.Store().mutate(tid,boom))
        self.assertEqual(row["revision"],ts.Store().get_target(tid)["revision"])
    def test_rename_and_remove_move_profile_data(self):
        store=ts.Store();store.add_key("RHOST",0)
        store=ts.Store();store.upsert_target(None,"web01","not_used",{"RHOST":"10.0.0.5"})
        self.assertTrue(ts.Store().rename_key("RHOST","Target_IP")[0])
        row=ts.Store().targets[0]
        self.assertEqual({"Target_IP"},set(row["profile"]["element_values"]))
        self.assertIn("target_ip",row["profile"]["defaults"])
        self.assertEqual("10.0.0.5",row["values"]["Target_IP"])
        self.assertTrue(ts.Store().remove_key("Target_IP")[0])
        row=ts.Store().targets[0]
        self.assertEqual(({},{}),(row["profile"]["element_values"],row["profile"]["defaults"]))
        self.assertEqual((False,ts.BUILTIN_REMOVE_MESSAGE),ts.Store().remove_key("Ports"))
        self.assertFalse(ts.Store().bulk_rename(["IPv4"],"IPv6")[0])
if __name__=="__main__":unittest.main()
