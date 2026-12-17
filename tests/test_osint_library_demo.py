import os,shutil,sqlite3,tempfile,unittest
from unittest import mock
from _osint_fixture import OsintCase
from Cores import common_db
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services.osint import demo,library,sources
class DemoLibraryTests(OsintCase):
    def setUp(self):
        super().setUp()
        library.forget();sources.forget_cache()
        self.api=OsintAPI()
    def tearDown(self):
        library.forget();sources.forget_cache()
        super().tearDown()
    def rows(self,target_id):
        con=sqlite3.connect(common_db.db_path())
        try:return sum(con.execute("SELECT COUNT(*) FROM "+table+" WHERE target_id=?",(target_id,)).fetchone()[0] for table in library.TABLE_NAMES)
        finally:con.close()
    def test_the_demo_fills_the_library_and_the_network_layer(self):
        made=self.api.demo_create()
        target_id=made["target_id"]
        self.assertEqual((3,4,len(demo.SCAN_PORTS)),(made["folders"],made["layers"],made["ports"]))
        tree=self.api.library(target_id)
        self.assertEqual({"folders":3,"layers":4},tree["counts"]);self.assertTrue(tree["show_scan_data"])
        folders={folder["name"]:folder for folder in tree["folders"]}
        self.assertEqual(folders["Office"]["uid"],folders["Floor 2"]["parent_uid"]);self.assertEqual(2,folders["Office"]["layers_total"])
        self.assertEqual({"People and accounts","Floor 2 staff","Servers and services","Domains to hosts"},{layer["name"] for layer in tree["layers"] if not layer["builtin"]})
        self.assertTrue(all(layer["items"]>=5 for layer in tree["layers"] if not layer["builtin"]))
        network=self.api.network_view({"target_id":target_id})
        self.assertEqual({"devices":6,"ports":len(demo.SCAN_PORTS),"subnets":3,"findings":1},network["counts"])
        devices=[node for node in network["nodes"] if node["network"]["role"]=="device"]
        self.assertTrue(all(node["network"]["ip"].startswith("10.0.") and node["network"]["os"] and node["network"]["ports"]>=2 for node in devices))
        self.assertTrue(all(node["network"]["hostname"].endswith(".northwind.example") for node in devices))
        smb=next(node for node in network["nodes"] if node["label"]=="445/tcp microsoft-ds")
        self.assertEqual((True,"high"),(smb["network"]["finding"],smb["network"]["risk"]))
        self.assertEqual({"Server VLAN","Perimeter","10.0.30.0/24"},{node["label"] for node in network["nodes"] if node["network"]["role"]=="subnet"})
        servers=next(layer for layer in tree["layers"] if layer["name"]=="Servers and services")
        shown=self.api.layer_get({"layer_uid":servers["uid"]})
        self.assertEqual([],shown["missing"]);self.assertEqual(3,len([node for node in shown["nodes"] if node["type"]=="host"]));self.assertEqual(9,len([node for node in shown["nodes"] if node["type"]=="service"]))
        self.assertEqual(9,len([edge for edge in shown["edges"] if edge["relation"]=="runs_service"]))
        people=self.api.layer_get({"layer_uid":next(layer for layer in tree["layers"] if layer["name"]=="People and accounts")["uid"]})
        self.assertEqual([],people["missing"]);self.assertNotIn("Mara Lindqvist",repr(people));self.assertTrue(people["edges"])
        self.assertEqual(8,self.rows(target_id))
        self.assertTrue(self.api.demo_remove()["removed"])
        self.assertEqual(0,self.rows(target_id))
    def test_demo_pictures_come_from_the_asset_folder_when_they_are_there(self):
        folder=tempfile.mkdtemp(dir=self.dir)
        for name,color in (("person-1.png",(40,90,160)),("person-5.png",(90,40,160)),("org-northwind.png",(20,120,90)),("office-hq.png",(120,120,40)),("server-room.png",(60,60,60))):
            with open(os.path.join(folder,name),"wb") as handle:handle.write(demo.avatar(color))
        def from_folder(name):
            path=os.path.join(folder,name)
            if not os.path.isfile(path):return None
            with open(path,"rb") as handle:return handle.read()
        with mock.patch.object(demo,"_image_file",from_folder):made=self.api.demo_create()
        graph=self.api.target_graph(made["target_id"],{"reveal":True})
        images=sorted(node["label"] for node in graph["nodes"] if node["type"]=="image")
        self.assertEqual(["demo jonas photo.png","demo lena photo.png","demo mara photo.png","demo northwind logo.png","demo office hq.png","demo sam photo.png","demo server room.png"],images)
        by_label={node["label"]:node["id"] for node in graph["nodes"]}
        pairs={(edge["from"],edge["to"],edge["relation"]) for edge in graph["edges"]}
        self.assertIn((by_label["demo office hq.png"],by_label["HQ: 12 Harbour Street, Demo City"],"located_at"),pairs)
        self.assertTrue(any(by_label["demo server room.png"] in (first,second) and by_label["10.0.20.7"] in (first,second) for first,second,_relation in pairs))
        self.assertNotIn("demo branch office.png",by_label)
        shutil.rmtree(folder,ignore_errors=True)
        self.assertTrue(self.api.demo_remove()["removed"])
    def test_missing_picture_files_fall_back_to_the_drawn_avatars(self):
        with mock.patch.object(demo,"_image_file",lambda name:None):made=self.api.demo_create()
        graph=self.api.target_graph(made["target_id"],{"reveal":True})
        self.assertEqual(["demo jonas photo.png","demo lena photo.png","demo mara photo.png","demo sam photo.png"],sorted(node["label"] for node in graph["nodes"] if node["type"]=="image"))
        self.assertIsNone(demo._image_file("no-such-file.png"))
    def test_the_shipped_demo_pictures_are_used_and_removed_with_the_demo(self):
        shipped=[name for name in ["person-%d.png"%number for number in range(1,7)]+[item[0] for item in demo.EXTRA_IMAGES] if demo._image_file(name) is not None]
        if not shipped:self.skipTest("The demo pictures are not in Assets/demo/osint yet.")
        made=self.api.demo_create()
        graph=self.api.target_graph(made["target_id"],{"reveal":True})
        images=[node for node in graph["nodes"] if node["type"]=="image"]
        self.assertGreaterEqual(len(images),len(shipped))
        self.assertTrue(all(node["label"].startswith("demo ") for node in images))
        self.assertTrue(self.api.demo_remove()["removed"])
        self.assertFalse(self.api.demo_status()["exists"])
if __name__=="__main__":unittest.main()
