import json,os,sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,doc_store,recycle_bin
from Cores.Services import work_export
from Cores.Services.ai_futures import registry as ai_registry
from Cores.Services.tools import launch,model,store
ENVIRONMENT={"platform":"windows","kali":{"available":True,"reason":"","shell_id":"wsl:kali-linux","setup_finished":True,"gui":None,"gui_reason":""},"windows":{"available":True}}
def errors_of(error):
    message=str(error.exception)
    return json.loads(message[message.index("errors:")+7:])
def user_tool(**changes):
    record={"name":"My scanner","alias":"myscan","kind":"cli","target":"kali","binary":"myscan","arguments":"-t {IPv4}","category":"custom"}
    record.update(changes)
    return record
class _Store(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.audit=[]
        patches=[mock.patch.object(launch,"environment",side_effect=lambda refresh=False:json.loads(json.dumps(ENVIRONMENT))),mock.patch.object(launch,"default_windows_shell",return_value="powershell"),mock.patch.object(launch,"platform",return_value="windows"),mock.patch("Cores.Services.security_service.log_audit_event",side_effect=lambda event,detail="",success=True:self.audit.append((event,detail,success)))]
        for patch in patches:
            patch.start();self.addCleanup(patch.stop)
    def tearDown(self):self.iso.stop()
    def stored(self):
        with open(store.path(),encoding="utf-8") as handle:return json.load(handle)
    def write_file(self,data):
        with open(store.path(),"w",encoding="utf-8") as handle:json.dump(data,handle)
class StorageTests(_Store):
    def test_doc_pattern_classification_and_registry(self):
        self.assertIn("tools.json",doc_store.DOC_PATTERNS)
        self.assertTrue(doc_store.is_doc_path(store.path()))
        self.assertEqual(work_export.MACHINE,work_export.CLASSIFICATION["doc:tools.json"]["class"])
        self.assertEqual(ai_registry.EXCLUDED,ai_registry.BY_KEY["doc:tools.json"].classification)
    def test_overview_shape(self):
        overview=store.overview()
        self.assertEqual({"version","read_only","settings","categories","icons","tools","environment"},set(overview))
        self.assertEqual((1,False,model.DEFAULT_SETTINGS,40,10),(overview["version"],overview["read_only"],overview["settings"],len(overview["tools"]),len(overview["categories"])))
        nmap=next(view for view in overview["tools"] if view["id"]=="b_nmap")
        self.assertEqual((True,False,False,None,True,"","sudo apt install nmap","wsl:kali-linux"),(nmap["builtin"],nmap["modified"],nmap["hidden"],nmap["installed"],nmap["available"],nmap["unavailable_reason"],nmap["install_command"],nmap["shell_id"]))
        self.assertFalse(os.path.exists(store.path()))
class CrudTests(_Store):
    def test_create_update_conflict_and_delete(self):
        view=store.save(user_tool(id="",source="builtin"))
        self.assertTrue(model.USER_ID_RX.match(view["id"]))
        self.assertEqual(("user",1,False),(view["source"],view["revision"],view["builtin"]))
        updated=store.save(dict(view,arguments="-p 80 {IPv4}"),1)
        self.assertEqual((2,"-p 80 {IPv4}"),(updated["revision"],updated["arguments"]))
        with self.assertRaises(ValueError) as error:store.save(dict(view,name="Stale"),1)
        self.assertTrue(str(error.exception).startswith("conflict:"))
        self.assertEqual(view["id"],store.by_alias("@MYSCAN")["id"])
        self.assertEqual({"deleted":True,"recycled":True,"hidden":False},store.delete(view["id"]))
        with self.assertRaises(ValueError):store.get(view["id"])
        self.assertEqual("tool",recycle_bin.list_entries(entity_type="tool")[0]["entity_type"])
        self.assertEqual(["tool_saved","tool_saved","tool_deleted"],[event for event,_detail,_success in self.audit])
    def test_field_errors(self):
        with self.assertRaises(ValueError) as error:store.save(user_tool(alias="nmap",binary="bad;id"))
        self.assertEqual({"alias","binary"},{item["field"] for item in errors_of(error)})
        self.assertIn("Nmap",next(item for item in errors_of(error) if item["field"]=="alias")["message"])
    def test_duplicate_alias_and_hotkey_are_refused(self):
        first=store.save(user_tool(hotkey="Alt+Shift+M"))
        with self.assertRaises(ValueError) as error:store.save(user_tool(name="Other",hotkey="alt+shift+m"))
        self.assertEqual({"alias","hotkey"},{item["field"] for item in errors_of(error)})
        with self.assertRaises(ValueError) as error:store.set_hotkey("b_nmap","Alt+Shift+M")
        self.assertEqual("hotkey",errors_of(error)[0]["field"])
        copy=store.duplicate(first["id"])
        self.assertEqual(("myscan-2","My scanner (copy)","",False,"user"),(copy["alias"],copy["name"],copy["hotkey"],copy["favorite"],copy["source"]))
        builtin_copy=store.duplicate("b_nmap")
        self.assertEqual(("nmap-2","user","nmap"),(builtin_copy["alias"],builtin_copy["source"],builtin_copy["binary"]))
    def test_builtin_override_and_reset_keep_favourite_and_hotkey(self):
        nmap=store.get("b_nmap")
        changed=store.save(dict(nmap,arguments="-A {IPv4}",description="Mine."),nmap["revision"])
        self.assertTrue(changed["modified"])
        store.set_favorite("b_nmap",True)
        store.set_hotkey("b_nmap","alt+shift+n")
        override=self.stored()["builtin"]["b_nmap"]
        self.assertEqual({"arguments","description","favorite","hotkey","revision","updated_at"},set(override))
        reset=store.reset_builtin("b_nmap")
        self.assertEqual(("-sV -Pn {IPv4}",True,"Alt+Shift+N",False),(reset["arguments"],reset["favorite"],reset["hotkey"],reset["modified"]))
        self.assertEqual({"favorite","hotkey","revision","updated_at"},set(self.stored()["builtin"]["b_nmap"]))
        with self.assertRaises(ValueError):store.reset_builtin(store.save(user_tool())["id"])
    def test_builtin_id_and_source_cannot_change(self):
        nmap=store.get("b_nmap")
        saved=store.save(dict(nmap,source="user",schema=5,name="Nmap 7"))
        self.assertEqual(("b_nmap","builtin",1,"Nmap 7"),(saved["id"],saved["source"],saved["schema"],saved["name"]))
    def test_hide_and_show(self):
        self.assertEqual({"deleted":False,"recycled":False,"hidden":True},store.delete("b_kismet"))
        self.assertNotIn("b_kismet",[view["id"] for view in store.views()])
        self.assertIn("b_kismet",[view["id"] for view in store.views(include_hidden=True)])
        self.assertIsNone(store.by_alias("kismet"))
        with self.assertRaises(ValueError) as error:store.save(user_tool(alias="kismet"))
        self.assertEqual("alias",errors_of(error)[0]["field"])
        for show_hidden in (False,True):
            store.set_settings({"show_hidden":show_hidden})
            overview=store.overview()
            self.assertEqual(40,len(overview["tools"]))
            self.assertEqual(["b_kismet"],[view["id"] for view in overview["tools"] if view["hidden"]])
        self.assertFalse(store.set_hidden("b_kismet",False)["hidden"])
        with self.assertRaises(ValueError):store.set_hidden(store.save(user_tool())["id"],True)
    def test_settings(self):
        self.assertEqual({"hotkeys_enabled":False,"confirm_mode":"always","show_hidden":False},store.set_settings({"hotkeys_enabled":False,"confirm_mode":"always"}))
        with self.assertRaises(ValueError):store.set_settings({"confirm_mode":"maybe"})
class RecycleTests(_Store):
    def test_delete_to_recycle_bin_and_restore_with_alias_and_hotkey_clash(self):
        first=store.save(user_tool(hotkey="Alt+Shift+K",integration={"key":"owner.x","version":1,"config":{"a":1}}))
        store.delete(first["id"])
        store.save(user_tool(name="Newer",hotkey="Alt+Shift+K"))
        entry=recycle_bin.list_entries(entity_type="tool")[0]
        self.assertEqual(("My scanner","Tools",first["id"]),(entry["label"],entry["source"],entry["entity_key"]))
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry["id"]))
        restored=store.get(first["id"])
        self.assertEqual(("myscan-2","",{"key":"owner.x","version":1,"config":{"a":1}}),(restored["alias"],restored["hotkey"],restored["integration"]))
        self.assertEqual([],recycle_bin.list_entries(entity_type="tool"))
        self.assertEqual("Tool",recycle_bin.TYPE_LABELS["tool"])
    def test_restore_gives_a_new_id_when_the_id_is_taken(self):
        first=store.save(user_tool())
        recycle_bin.put_entry(recycle_bin.TYPE_TOOL,"Copy",{"tool":store.get(first["id"])},source="Tools",entity_key=first["id"])
        entry=recycle_bin.list_entries(entity_type="tool")[0]
        self.assertTrue(recycle_bin.restore_entry(entry["id"])[0])
        self.assertEqual(2,len([view for view in store.views() if view["binary"]=="myscan"]))
        bad=recycle_bin.put_entry(recycle_bin.TYPE_TOOL,"Bad",{"tool":{"source":"builtin","id":"b_nmap"}})[1]
        ok,message=recycle_bin.restore_entry(bad)
        self.assertFalse(ok);self.assertIn("invalid",message)
class ReadOnlyTests(_Store):
    def test_newer_library_refuses_writes_but_reads(self):
        self.write_file({"format":"loya-tools","version":model.LIBRARY_VERSION+1,"tools":[],"builtin":{"b_nmap":{"favorite":True}}})
        overview=store.overview()
        self.assertTrue(overview["read_only"])
        self.assertTrue(store.get("b_nmap")["favorite"])
        for call in (lambda:store.save(user_tool()),lambda:store.set_favorite("b_nmap",False),lambda:store.delete("b_nmap"),lambda:store.set_settings({"show_hidden":True}),lambda:store.duplicate("b_nmap"),lambda:store.import_apply(store.export_payload())):
            with self.assertRaises(ValueError) as error:call()
            self.assertEqual(store.READ_ONLY_MESSAGE,str(error.exception))
        self.assertEqual(model.LIBRARY_VERSION+1,self.stored()["version"])
    def test_unknown_keys_are_kept(self):
        record,_errors=model.normalize_record(user_tool(id="t_0123456789ab",extra={"keep":[1,2]}))
        self.write_file({"format":"loya-tools","version":1,"tools":[record],"builtin":{"b_nmap":{"future_field":"x"}},"future_top":{"a":1}})
        store.save(user_tool(name="Second",alias="second",binary="second"))
        store.save(dict(store.get("t_0123456789ab"),name="Renamed"))
        stored=self.stored()
        self.assertEqual({"a":1},stored["future_top"])
        self.assertEqual("x",stored["builtin"]["b_nmap"]["future_field"])
        self.assertEqual({"keep":[1,2]},next(item for item in stored["tools"] if item["id"]=="t_0123456789ab")["extra"])
class DetectionAndTransferTests(_Store):
    def test_record_detection_and_add_detected(self):
        result=store.record_detection({"platform":"windows","checked":["nmap","amass","bad;id"],"binaries":{"nmap":"/usr/bin/nmap"},"menu":[{"name":"Nmap","binary":"nmap"},{"name":"Dirb","binary":"dirb"}]})
        self.assertIn("b_nmap",result["installed"]);self.assertIn("b_amass",result["missing"])
        self.assertEqual(["dirb"],[item["binary"] for item in result["menu"]])
        self.assertEqual((True,False),(store.get("b_nmap")["installed"],store.get("b_amass")["installed"]))
        added=store.add_detected([{"binary":"dirb","name":"Dirb","kind":"cli","category":"web"},{"binary":"nmap"},{"binary":"x;rm"},{"binary":"Start","name":"Start","kind":"gui","category":"nope"}])
        self.assertEqual(2,added["added"])
        by_binary={view["binary"]:view for view in added["tools"]}
        self.assertEqual(("detected","dirb","web","globe"),(by_binary["dirb"]["source"],by_binary["dirb"]["alias"],by_binary["dirb"]["category"],by_binary["dirb"]["icon"]))
        self.assertEqual(("start-2","gui","other"),(by_binary["Start"]["alias"],by_binary["Start"]["kind"],by_binary["Start"]["category"]))
        self.assertIn("dirb",store.detect_binaries())
    def test_export_and_import(self):
        mine=store.save(user_tool(hotkey="Alt+Shift+J"))
        store.save(dict(store.get("b_nmap"),arguments="-A {IPv4}"))
        store.delete("b_kismet")
        payload=store.export_payload()
        self.assertEqual(("loya-tools-export",1,1,["b_kismet"]),(payload["format"],payload["version"],len(payload["tools"]),payload["hidden"]))
        self.assertEqual("-A {IPv4}",payload["builtin"]["b_nmap"]["arguments"])
        preview=store.import_preview(payload)
        self.assertEqual((0,[mine["name"]]),(preview["count"],[item["name"] for item in preview["skipped"]]))
        os.remove(store.path())
        store.save(user_tool(name="Clash",binary="clash",hotkey="Alt+Shift+J"))
        preview=store.import_preview(payload)
        self.assertEqual((1,1,1),(preview["count"],preview["alias_changes"],preview["hotkeys_dropped"]))
        self.assertEqual({"added":1},store.import_apply(payload))
        imported=store.get(mine["id"])
        self.assertEqual(("myscan-2",""),(imported["alias"],imported["hotkey"]))
        self.assertEqual("-A {IPv4}",store.get("b_nmap")["arguments"])
        self.assertTrue(store.get("b_kismet")["hidden"])
        with self.assertRaises(ValueError):store.import_preview({"format":"other"})
        with self.assertRaises(ValueError):store.import_preview(dict(payload,version=2))
        bad=dict(payload,tools=[{"source":"user","name":"Bad","alias":"bad","binary":"x;y"},{"source":"builtin","name":"B"},"x"])
        self.assertEqual(3,len(store.import_preview(bad)["skipped"]))
        self.assertIn("tool_import",[event for event,_detail,_success in self.audit])
if __name__=="__main__":unittest.main()
