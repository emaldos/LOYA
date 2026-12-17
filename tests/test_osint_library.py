import unittest
from unittest import mock
from _osint_fixture import OsintCase
from Cores import common_db
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services import security_service
from Cores.Services.osint import layers,library,model,sources
from Cores.Services.profiles import ingest
class LibraryCase(OsintCase):
    def setUp(self):
        super().setUp()
        library.forget();sources.forget_cache()
        self.api=OsintAPI()
        self.events=[]
        real=security_service.log_audit_event
        def record(event,detail="",success=True):
            self.events.append((event,str(detail)))
            return real(event,detail,success)
        self.audit=mock.patch.object(security_service,"log_audit_event",record)
        self.audit.start()
    def tearDown(self):
        self.audit.stop()
        common_db.set_locked(False)
        library.forget();sources.forget_cache()
        super().tearDown()
    def folder(self,name,parent=""):return self.api.folder_save({"target_id":self.target_id,"name":name,"parent_uid":parent})["folder"]
    def layer(self,name,**extra):return self.api.layer_save(dict({"target_id":self.target_id,"name":name},**extra))["layer"]
    def actions(self):return [detail.split(" ",1)[0] for event,detail in self.events if event in ("osint_library","osint_reference")]
    def host(self,value="10.0.20.15"):return self.api.node_create({"target_id":self.target_id,"type":"host","value":value})["entity"]["ref"]
    def person(self,name="Jane Example"):return self.api.node_create({"target_id":self.target_id,"type":"person","value":name})["entity"]["ref"]
class FolderTests(LibraryCase):
    def test_tables_are_made_on_first_use_and_stay_out_of_the_lazy_steps(self):
        import inspect,sqlite3
        self.assertEqual(("OsintFolders","OsintLayers","OsintLibraryPrefs"),library.TABLE_NAMES)
        source=inspect.getsource(common_db)
        for name in library.TABLE_NAMES:self.assertNotIn(name,source)
        self.api.library({"target_id":self.target_id})
        con=sqlite3.connect(common_db.db_path())
        found={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()};con.close()
        self.assertTrue(set(library.TABLE_NAMES)<=found)
    def test_empty_library_shows_the_built_in_connection_layers(self):
        out=self.api.library(self.target_id)
        self.assertEqual({"folders":0,"layers":0},out["counts"])
        self.assertEqual([library.BUILTIN_FOLDER],[folder["uid"] for folder in out["folders"]])
        self.assertTrue(out["folders"][0]["readonly"]);self.assertEqual("Connection layers",out["folders"][0]["name"])
        self.assertEqual(["Identity","Infrastructure","Organisation","Location","Evidence","Network","Other"],[layer["name"] for layer in out["layers"]])
        self.assertTrue(all(layer["builtin"] and layer["folder_uid"]==library.BUILTIN_FOLDER for layer in out["layers"]))
        self.assertEqual({"depth":6,"layers":500,"folders":200,"name":80,"items":2000,"links":5000,"extra_links":2000},out["limits"])
        self.assertFalse(out["show_scan_data"])
    def test_folders_nest_rename_and_count(self):
        office=self.folder("Office");floor=self.folder("Floor 2",office["uid"])
        self.assertEqual((1,2),(office["depth"],floor["depth"]));self.assertEqual(office["uid"],floor["parent_uid"])
        self.layer("Desks",folder_uid=floor["uid"]);self.layer("Lobby",folder_uid=office["uid"])
        renamed=self.api.folder_save({"target_id":self.target_id,"uid":office["uid"],"name":"  Head   office "})
        self.assertFalse(renamed["created"]);self.assertEqual("Head office",renamed["folder"]["name"])
        tree={folder["uid"]:folder for folder in self.api.library(self.target_id)["folders"]}
        self.assertEqual((1,1,2),(tree[office["uid"]]["folders"],tree[office["uid"]]["layers"],tree[office["uid"]]["layers_total"]))
        self.assertEqual((0,1,1),(tree[floor["uid"]]["folders"],tree[floor["uid"]]["layers"],tree[floor["uid"]]["layers_total"]))
    def test_names_and_depth_are_limited(self):
        for bad in (""," ","x"*81,None,5):
            with self.assertRaises(ValueError):self.folder(bad)
        self.assertEqual("x"*80,self.folder("x"*80)["name"])
        self.folder("Office")
        with self.assertRaisesRegex(ValueError,"already here"):self.folder("office")
        parent=""
        for level in range(library.DEPTH_MAX):parent=self.folder("Level "+str(level),parent)["uid"]
        with self.assertRaisesRegex(ValueError,"6 levels"):self.folder("Too deep",parent)
        with mock.patch.object(library,"FOLDERS_MAX",8):
            with self.assertRaisesRegex(ValueError,"at most 8 folders"):self.folder("One more")
    def test_delete_refuses_a_folder_that_is_not_empty_unless_asked(self):
        office=self.folder("Office");floor=self.folder("Floor 2",office["uid"]);self.layer("Desks",folder_uid=floor["uid"])
        with self.assertRaisesRegex(ValueError,"not empty. It holds 1 folders and 1 layers"):self.api.folder_delete({"target_id":self.target_id,"uid":office["uid"]})
        self.assertEqual({"folders":2,"layers":1},self.api.library(self.target_id)["counts"])
        gone=self.api.folder_delete({"target_id":self.target_id,"uid":office["uid"],"force":True})
        self.assertEqual({"folders":2,"layers":1},gone["removed"])
        self.assertEqual({"folders":0,"layers":0},self.api.library(self.target_id)["counts"])
        empty=self.folder("Empty")
        self.assertEqual({"folders":1,"layers":0},self.api.folder_delete(self.target_id,empty["uid"])["removed"])
    def test_move_keeps_the_tree_sound(self):
        first=self.folder("A");second=self.folder("B",first["uid"]);third=self.folder("C")
        moved=self.api.folder_move({"target_id":self.target_id,"uid":third["uid"],"parent_uid":second["uid"]})["folder"]
        self.assertEqual((second["uid"],3),(moved["parent_uid"],moved["depth"]))
        for parent in (first["uid"],second["uid"],third["uid"]):
            with self.assertRaisesRegex(ValueError,"into itself"):self.api.folder_move({"target_id":self.target_id,"uid":first["uid"],"parent_uid":parent})
        top=self.api.folder_move({"target_id":self.target_id,"uid":third["uid"],"parent_uid":"","position":0})["folder"]
        self.assertEqual(("",1,0),(top["parent_uid"],top["depth"],top["position"]))
        parent=""
        for level in range(5):parent=self.folder("Deep "+str(level),parent)["uid"]
        with self.assertRaisesRegex(ValueError,"6 levels"):self.api.folder_move({"target_id":self.target_id,"uid":first["uid"],"parent_uid":parent})
        with self.assertRaises(ValueError):self.api.folder_move({"target_id":self.target_id,"uid":"of_0000000000000000","parent_uid":""})
    def test_built_in_folder_and_layers_cannot_be_changed(self):
        for call,request in ((self.api.folder_save,{"uid":library.BUILTIN_FOLDER,"name":"Mine"}),(self.api.folder_delete,{"uid":library.BUILTIN_FOLDER,"force":True}),(self.api.folder_move,{"uid":library.BUILTIN_FOLDER,"parent_uid":""}),(self.api.folder_save,{"name":"Inside","parent_uid":library.BUILTIN_FOLDER}),(self.api.layer_save,{"uid":"cat:network","name":"Mine"}),(self.api.layer_save,{"name":"Inside","folder_uid":library.BUILTIN_FOLDER}),(self.api.layer_delete,{"uid":"cat:identity"}),(self.api.layer_duplicate,{"uid":"cat:identity"}),(self.api.layer_move,{"uid":"cat:identity","folder_uid":""})):
            with self.assertRaisesRegex(ValueError,"built in"):call(dict(request,target_id=self.target_id))
        made=self.layer("Mine")
        with self.assertRaisesRegex(ValueError,"built in"):self.api.layer_move({"target_id":self.target_id,"uid":made["uid"],"folder_uid":library.BUILTIN_FOLDER})
        self.assertEqual(7,len([layer for layer in self.api.library(self.target_id)["layers"] if layer["builtin"]]))
    def test_another_profile_cannot_reach_the_folders(self):
        office=self.folder("Office");made=self.layer("Plan")
        ok,_message,other=self.store().create_profile_target("Other Corp","organization")
        self.assertTrue(ok)
        self.assertEqual({"folders":0,"layers":0},self.api.library(other["id"])["counts"])
        for call,request in ((self.api.folder_save,{"uid":office["uid"],"name":"Taken"}),(self.api.folder_delete,{"uid":office["uid"]}),(self.api.layer_delete,{"uid":made["uid"]}),(self.api.layer_save,{"uid":made["uid"],"name":"Taken"}),(self.api.layer_save,{"name":"New","folder_uid":office["uid"]})):
            with self.assertRaises(ValueError):call(dict(request,target_id=other["id"]))
        with self.assertRaises(ValueError):self.api.layer_get({"layer_uid":made["uid"],"target_id":other["id"]})
        with self.assertRaises(ValueError):self.api.library("missing-profile")
class LayerTests(LibraryCase):
    def test_a_layer_keeps_every_part_and_updates_only_what_is_sent(self):
        host=self.host();other=self.host("10.0.20.30");folder=self.folder("Infra")
        made=self.api.layer_save({"target_id":self.target_id,"name":"Servers","folder_uid":folder["uid"],"items":[host,other,host],"links":["12","structural-x"],"extra_links":[{"from":host,"to":other,"relation":"related_to","note":"same rack"}],"pins":{host:[10,20.26],other:[1,2,3],"bad ref":[1,2],"txt:9":["a",2]},"filters":{"types":["host"],"query":"srv"},"view_mode":"3d","category":"network"})
        self.assertTrue(made["created"])
        layer=made["layer"]
        self.assertRegex(layer["uid"],r"^ol_[0-9a-f]{16}$")
        self.assertEqual(([host,other],["12","structural-x"],{host:[10.0,20.3],other:[1.0,2.0,3.0]},{"types":["host"],"query":"srv"},"3d","network",folder["uid"]),(layer["items"],layer["links"],layer["pins"],layer["filters"],layer["view_mode"],layer["category"],layer["folder_uid"]))
        self.assertEqual([{"from":host,"to":other,"relation":"related_to","note":"same rack"}],layer["extra_links"])
        self.assertTrue(layer["created_at"] and layer["updated_at"]);self.assertEqual(self.target_id,layer["target_id"])
        changed=self.api.layer_save({"target_id":self.target_id,"uid":layer["uid"],"view_mode":"2d","links":None})["layer"]
        self.assertEqual(("Servers","2d",None,[host,other],"network"),(changed["name"],changed["view_mode"],changed["links"],changed["items"],changed["category"]))
        trimmed=self.api.layer_save({"target_id":self.target_id,"uid":layer["uid"],"items":[host]})["layer"]
        self.assertEqual(({host:[10.0,20.3]},[]),(trimmed["pins"],trimmed["extra_links"]))
        summary=next(item for item in self.api.library(self.target_id)["layers"] if item["uid"]==layer["uid"])
        self.assertEqual((1,0,"2d"),(summary["items"],summary["links"],summary["view_mode"]))
    def test_bad_layer_input_is_refused(self):
        host=self.host()
        for request in ({"name":""},{"name":"x"*81},{},{"name":"A","view_mode":"4d"},{"name":"A","category":"gossip"},{"name":"A","items":"rec"},{"name":"A","items":["not a ref"]},{"name":"A","items":["phys:pi_12"]},{"name":"A","links":[True]},{"name":"A","links":["x"*301]},{"name":"A","extra_links":[{"from":host,"to":host,"relation":"related_to"}]},{"name":"A","extra_links":[{"from":host,"to":"txt:1","relation":"hates"}]},{"name":"A","filters":{"blob":"x"*5000}},{"name":"A","filters":[1]},{"name":"A","folder_uid":"of_0000000000000000"},{"name":"A","surprise":1},{"uid":"ol_0000000000000000","name":"A"}):
            with self.assertRaises(ValueError,msg=repr(request)[:80]):self.api.layer_save(dict(request,target_id=self.target_id))
        self.assertEqual(0,self.api.library(self.target_id)["counts"]["layers"])
        with self.assertRaises(ValueError):self.api.layer_save("Servers")
        with self.assertRaises(ValueError):self.api.layer_save({"target_id":self.target_id,"name":"A","items":["txt:1"]*2001})
    def test_names_are_unique_inside_a_folder_and_layers_are_capped(self):
        folder=self.folder("Infra")
        self.layer("Servers");self.layer("Servers",folder_uid=folder["uid"])
        with self.assertRaisesRegex(ValueError,"already in this folder"):self.layer("servers")
        with mock.patch.object(library,"LAYERS_MAX",2):
            with self.assertRaisesRegex(ValueError,"at most 2 layers"):self.layer("Third")
            with self.assertRaisesRegex(ValueError,"at most 2 layers"):self.api.layer_duplicate({"target_id":self.target_id,"uid":self.api.library(self.target_id)["layers"][-1]["uid"]})
    def test_duplicate_move_and_delete(self):
        host=self.host();folder=self.folder("Infra")
        made=self.layer("Servers",items=[host],pins={host:[5,6]},view_mode="3d")
        copy=self.api.layer_duplicate({"target_id":self.target_id,"uid":made["uid"]})["layer"]
        self.assertEqual(("Servers copy",[host],{host:[5.0,6.0]},"3d",""),(copy["name"],copy["items"],copy["pins"],copy["view_mode"],copy["folder_uid"]))
        self.assertNotEqual(made["uid"],copy["uid"])
        self.assertEqual("Servers copy 2",self.api.layer_duplicate({"target_id":self.target_id,"uid":made["uid"]})["layer"]["name"])
        named=self.api.layer_duplicate({"target_id":self.target_id,"uid":made["uid"],"name":"Lab","folder_uid":folder["uid"]})["layer"]
        self.assertEqual(("Lab",folder["uid"]),(named["name"],named["folder_uid"]))
        with self.assertRaisesRegex(ValueError,"already in this folder"):self.api.layer_duplicate({"target_id":self.target_id,"uid":made["uid"],"name":"servers copy"})
        moved=self.api.layer_move({"target_id":self.target_id,"uid":copy["uid"],"folder_uid":folder["uid"],"position":0})["layer"]
        self.assertEqual((folder["uid"],0),(moved["folder_uid"],moved["position"]))
        self.assertEqual(1,next(item for item in self.api.library(self.target_id)["layers"] if item["uid"]==named["uid"])["position"])
        with self.assertRaises(ValueError):self.api.layer_move({"target_id":self.target_id,"uid":copy["uid"],"folder_uid":"of_0000000000000000"})
        self.assertEqual("",self.api.layer_move({"target_id":self.target_id,"uid":copy["uid"],"folder_uid":""})["layer"]["folder_uid"])
        self.assertTrue(self.api.layer_delete({"target_id":self.target_id,"uid":made["uid"]})["removed"])
        with self.assertRaises(ValueError):self.api.layer_get({"layer_uid":made["uid"]})
        with self.assertRaises(ValueError):self.api.layer_delete({"target_id":self.target_id,"uid":made["uid"]})
        self.assertEqual(3,self.api.library(self.target_id)["counts"]["layers"])
    def test_search_finds_folder_and_layer_names(self):
        office=self.folder("Office");floor=self.folder("Floor 2",office["uid"])
        self.layer("Floor plan staff",folder_uid=floor["uid"]);self.layer("Servers")
        found=self.api.library_search({"target_id":self.target_id,"query":"FLOOR"})
        self.assertEqual((["Floor 2"],[["Office"]]),([folder["name"] for folder in found["folders"]],[folder["path"] for folder in found["folders"]]))
        self.assertEqual((["Floor plan staff"],[["Office","Floor 2"]]),([layer["name"] for layer in found["layers"]],[layer["path"] for layer in found["layers"]]))
        built=self.api.library_search(self.target_id,"net")
        self.assertEqual(["cat:network"],[layer["uid"] for layer in built["layers"]]);self.assertEqual([["Connection layers"]],[layer["path"] for layer in built["layers"]])
        self.assertEqual([library.BUILTIN_FOLDER],[folder["uid"] for folder in self.api.library_search(self.target_id,"connection")["folders"]])
        self.assertEqual(([],[]),tuple(self.api.library_search(self.target_id,"zzz")[key] for key in ("folders","layers")))
        for bad in (""," ","x"*81):
            with self.assertRaises(ValueError):self.api.library_search(self.target_id,bad)
    def test_everything_is_lock_guarded(self):
        folder=self.folder("Office");made=self.layer("Plan")
        common_db.set_locked(True)
        calls=((self.api.library,{}),(self.api.folder_save,{"name":"X"}),(self.api.folder_delete,{"uid":folder["uid"]}),(self.api.folder_move,{"uid":folder["uid"],"parent_uid":""}),(self.api.layer_save,{"name":"X"}),(self.api.layer_delete,{"uid":made["uid"]}),(self.api.layer_duplicate,{"uid":made["uid"]}),(self.api.layer_move,{"uid":made["uid"],"folder_uid":""}),(self.api.library_search,{"query":"x"}),(self.api.data_sources,{}),(self.api.reference_add,{"ref":"txt:1"}),(self.api.reference_remove,{"refs":["txt:1"]}),(self.api.network_view,{}))
        for call,request in calls:
            with self.assertRaisesRegex(ValueError,"locked",msg=call.__name__):call(dict(request,target_id=self.target_id))
        for call,request in ((self.api.layer_get,{"layer_uid":made["uid"]}),(self.api.layer_get,{"layer_uid":"cat:network","target_id":self.target_id}),(self.api.layer_search,{"layer_uid":made["uid"],"query":"x"})):
            with self.assertRaisesRegex(ValueError,"locked"):call(request)
    def test_changes_are_audited_without_names(self):
        host=self.host()
        office=self.folder("Secret office");self.api.folder_save({"target_id":self.target_id,"uid":office["uid"],"name":"Quiet office"})
        other=self.folder("Other");self.api.folder_move({"target_id":self.target_id,"uid":other["uid"],"parent_uid":office["uid"]})
        made=self.layer("Hidden plan");self.api.layer_save({"target_id":self.target_id,"uid":made["uid"],"name":"Plan B"})
        self.api.layer_move({"target_id":self.target_id,"uid":made["uid"],"folder_uid":office["uid"]})
        self.api.layer_duplicate({"target_id":self.target_id,"uid":made["uid"]})
        self.api.reference_add({"target_id":self.target_id,"layer_uid":made["uid"],"ref":host})
        self.api.layer_delete({"target_id":self.target_id,"uid":made["uid"]})
        self.api.folder_delete({"target_id":self.target_id,"uid":office["uid"],"force":True})
        self.assertEqual(["action=folder_create","action=folder_rename","action=folder_create","action=folder_move","action=layer_create","action=layer_rename","action=layer_move","action=layer_create","action=reference_add","action=layer_delete","action=folder_delete"],self.actions())
        text=" ".join(detail for _event,detail in self.events)
        for secret in ("Secret office","Quiet","Hidden plan","Plan B","10.0.20.15"):self.assertNotIn(secret,text)
        self.assertIn("profile="+self.target_id,text)
        self.assertEqual(1,len([event for event,_detail in self.events if event=="osint_reference"]))
class CategoryTests(unittest.TestCase):
    def test_network_is_a_connection_category(self):
        self.assertEqual(("identity","infrastructure","organisation","location","evidence","network","other"),layers.CATEGORIES)
        self.assertEqual(("network","network"),(layers.category("runs_service"),layers.category("in_segment")))
        self.assertEqual("infrastructure",layers.category("resolves_to"))
        self.assertEqual("Network",layers.CATEGORY_LABELS["network"]);self.assertIn("ports",layers.CATEGORY_HINTS["network"])
        self.assertEqual(set(layers.CATEGORIES),set(layers.CATEGORY_LABELS));self.assertEqual(set(layers.CATEGORIES),set(layers.CATEGORY_HINTS))
        self.assertEqual([{"id":"network","label":"Network","hint":layers.CATEGORY_HINTS["network"],"count":2}],layers.counts([{"relation":"runs_service"},{"relation":"in_segment"}]))
class UnauthorizedTests(LibraryCase):
    authorized=False
    def test_personal_references_need_the_osint_authorization(self):
        ingest.commit(self.store(),self.target_id,{"source":"manual","records":{"employees":[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example"}}],"hosts":[{"match":{"ipv4_addresses":"10.0.20.15"},"fields":{"host_name":"10.0.20.15","ipv4_addresses":["10.0.20.15"]}}]}})
        from Cores.Services.osint import view
        entities=view.project(self.row()).entities
        person=next(ref for ref,entity in entities.items() if entity["type"]=="person");host=next(ref for ref,entity in entities.items() if entity["type"]=="host")
        made=self.layer("Servers",items=[host])
        self.assertEqual([host],made["items"])
        with self.assertRaisesRegex(ValueError,"authoriz"):self.layer("People",items=[person])
        with self.assertRaisesRegex(ValueError,"authoriz"):self.api.layer_save({"target_id":self.target_id,"uid":made["uid"],"items":[host,person]})
        with self.assertRaisesRegex(ValueError,"authoriz"):self.api.reference_add({"target_id":self.target_id,"layer_uid":made["uid"],"ref":person})
        with self.assertRaisesRegex(ValueError,"authoriz"):self.api.reference_add({"target_id":self.target_id,"ref":host,"link_to":person})
        self.assertEqual([host],self.api.layer_get({"layer_uid":made["uid"]})["layer"]["items"])
        self.assertTrue(self.api.reference_add({"target_id":self.target_id,"ref":host,"position":{"x":1,"y":2}})["ok"])
        self.assertEqual(model.LOCKED_MESSAGE,"LOYA NG is locked. Unlock it to continue.")
if __name__=="__main__":unittest.main()
