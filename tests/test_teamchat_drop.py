import base64,inspect,io,os,shutil,sys,tempfile,time,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
from PIL import Image
from Cores.Bridge import mcp_teamchat_tools
from Cores.Bridge.teamchat_api import TeamChatAPI
from Cores.Services.teamchat import files,staging,store
def png_bytes(size=(40,30)):
    out=io.BytesIO()
    Image.new("RGB",size,(30,120,200)).save(out,format="PNG")
    return out.getvalue()
def jpeg_bytes():
    out=io.BytesIO()
    Image.new("RGB",(20,20),(10,10,10)).save(out,format="JPEG")
    return out.getvalue()
def encode(data):return base64.b64encode(data).decode("ascii")
class FakeChat:
    def __init__(self):
        self.enabled=True
        self.max_mb=1
        self.offered=[]
        self.panicked=False
    def status(self):return {"enabled":self.enabled}
    def settings_get(self):return {"file_max_mb":self.max_mb}
    def room_view(self,uid):
        if uid not in ("room_a","room_b"):raise ValueError("Room not found.")
        return {"uid":uid,"left_at":""}
    def file_offer(self,room_uid,path):
        info=files.read_outgoing(path,{"file_max_mb":self.max_mb})
        self.offered.append({"room":room_uid,"path":path,"name":info["name"],"data":b"".join(info["chunks"]),"mime":info["mime"]})
        return {"uid":"file_"+str(len(self.offered)),"name":info["name"],"size":info["size"]}
    def panic(self,options):
        self.panicked=True
        return {"ok":True}
class DropBridgeTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp(prefix="loya_drop_test_")
        self.root=os.path.join(self.dir,"staging")
        os.mkdir(self.root)
        self.chat=FakeChat()
        self.api=TeamChatAPI(self.chat)
        self.api._staging=staging.Staging(self.root)
        self.secret=os.path.join(self.dir,"secret.txt")
        with open(self.secret,"wb") as handle:handle.write(b"TOP SECRET LOCAL FILE")
    def tearDown(self):shutil.rmtree(self.dir,True)
    def staged_files(self):return [os.path.join(folder,name) for folder,_dirs,names in os.walk(self.root) for name in names]
    def stage(self,data,name="notes.txt",room="room_a",part=7):
        opened=self.api.file_stage_open(room,name,len(data))
        for start in range(0,len(data),part):self.api.file_stage_write(opened["token"],encode(data[start:start+part]))
        return self.api.file_stage_close(opened["token"])
    def test_a_plain_path_string_from_the_page_is_refused(self):
        for value in (self.secret,"file:///"+self.secret.replace("\\","/"),os.path.join("..",os.path.basename(self.dir),"secret.txt")):
            with self.assertRaises(ValueError):self.api.file_send_staged("room_a",[value])
            with self.assertRaises(ValueError):self.api.file_stage_write(value,encode(b"x"))
            with self.assertRaises(ValueError):self.api.file_stage_close(value)
        opened=self.api.file_stage_open("room_a",self.secret,os.path.getsize(self.secret))
        self.assertEqual("secret.txt",opened["name"])
        self.assertNotEqual(self.secret,opened["token"])
        with self.assertRaises(ValueError):self.api.file_stage_close(opened["token"])
        self.assertEqual([],self.chat.offered)
        self.assertEqual([],self.staged_files())
    def test_no_bridge_method_takes_a_path(self):
        for name,member in inspect.getmembers(TeamChatAPI,inspect.isfunction):
            if name.startswith("_"):continue
            self.assertNotIn("path",inspect.signature(member).parameters,name)
    def test_a_drop_token_is_single_use(self):
        data=b"hello from the drop\n"*20
        view=self.stage(data)
        self.assertEqual(("notes.txt",len(data),"text/plain",""),(view["name"],view["size"],view["mime"],view["preview"]))
        result=self.api.file_send_staged("room_a",[view["token"]])
        self.assertEqual(1,len(result["sent"]))
        self.assertEqual(data,self.chat.offered[0]["data"])
        self.assertEqual("notes.txt",self.chat.offered[0]["name"])
        self.assertTrue(os.path.realpath(self.chat.offered[0]["path"]).startswith(os.path.realpath(self.root)))
        with self.assertRaises(ValueError):self.api.file_send_staged("room_a",[view["token"]])
        self.assertEqual(1,len(self.chat.offered))
        self.assertEqual([],self.staged_files())
    def test_a_token_is_bound_to_its_room_and_expires(self):
        view=self.stage(b"room bound")
        with self.assertRaises(ValueError):self.api.file_send_staged("room_b",[view["token"]])
        with self.assertRaises(ValueError):self.api.file_send_staged("room_a",[view["token"]])
        old=self.stage(b"too old")
        self.api._staging.entries[old["token"]]["at"]-=staging.TOKEN_SECONDS+1
        with self.assertRaises(ValueError):self.api.file_send_staged("room_a",[old["token"]])
        self.assertEqual([],self.chat.offered)
        self.assertEqual([],self.staged_files())
    def test_a_drop_over_the_limit_or_growing_is_refused(self):
        cap=1024*1024
        with self.assertRaisesRegex(ValueError,"1 MB"):self.api.file_stage_open("room_a","big.bin",cap+1)
        with self.assertRaises(ValueError):self.api.file_stage_open("room_a","empty.bin",0)
        opened=self.api.file_stage_open("room_a","grows.bin",10)
        with self.assertRaises(ValueError):self.api.file_stage_write(opened["token"],encode(b"x"*11))
        with self.assertRaises(ValueError):self.api.file_stage_close(opened["token"])
        self.assertEqual([],self.staged_files())
    def test_a_too_big_paste_is_refused(self):
        image=png_bytes()
        big=image+b"\x00"*(1024*1024)
        with self.assertRaisesRegex(ValueError,"1 MB"):self.api.file_stage_paste("room_a",encode(big))
        with self.assertRaisesRegex(ValueError,"1 MB"):self.api.file_stage_paste("room_a","A"*(4*1024*1024))
        self.assertEqual(0,self.api._staging.pending())
    def test_non_png_paste_is_refused(self):
        image=png_bytes()
        for data in (jpeg_bytes(),b"GIF89a"+b"\x00"*40,b"plain text, not an image",image[:40],staging.PNG_MAGIC+b"\x00"*64):
            with self.assertRaises(ValueError):self.api.file_stage_paste("room_a",encode(data))
        with self.assertRaises(ValueError):self.api.file_stage_paste("room_a","not base64 !!")
        with self.assertRaises(ValueError):self.api.file_stage_paste("room_a",None)
        self.assertEqual(0,self.api._staging.pending())
        view=self.api.file_stage_paste("room_a",encode(image))
        self.assertRegex(view["name"],r"^Screenshot \d{4}-\d\d-\d\d \d\d-\d\d-\d\d\.png$")
        self.assertEqual("image/png",view["mime"])
        self.assertTrue(view["preview"].startswith(files.DATA_URL_PREFIX))
        self.api.file_send_staged("room_a",[view["token"]])
        self.assertEqual(image,self.chat.offered[0]["data"])
    def test_a_folder_is_refused(self):
        folder=os.path.join(self.dir,"loot")
        os.mkdir(folder)
        with self.assertRaisesRegex(staging.StagingError,"Folders are not sent"):self.api._staging.stage_path("room_a",folder,1024*1024)
        from Cores.Bridge import api as bridge
        kept=dict(bridge._dropped_state)
        try:
            bridge._dropped_state.update({"paths":[folder,self.secret],"at":time.monotonic()})
            result=self.api.file_stage_dropped("room_a")
        finally:bridge._dropped_state.update(kept)
        self.assertEqual(["secret.txt"],[item["name"] for item in result["items"]])
        self.assertEqual([("loot",staging.FOLDER_TEXT)],[(item["name"],item["reason"]) for item in result["refused"]])
        self.assertEqual([],self.api.file_stage_dropped("room_a")["items"])
    def test_native_drops_are_single_use_and_age_out(self):
        from Cores.Bridge import api as bridge
        kept=dict(bridge._dropped_state)
        try:
            bridge._dropped_state.update({"paths":[self.secret],"at":time.monotonic()-bridge.DROP_KEEP_SECONDS-1})
            self.assertEqual([],self.api.file_stage_dropped("room_a")["items"])
            bridge._dropped_state.update({"paths":[self.secret],"at":time.monotonic()})
            self.assertEqual(1,len(self.api.file_stage_dropped("room_a")["items"]))
            self.assertEqual([],self.api.file_stage_dropped("room_a")["items"])
        finally:bridge._dropped_state.update(kept)
    def test_nothing_happens_while_chat_is_off_or_no_room_is_open(self):
        self.chat.enabled=False
        with self.assertRaisesRegex(ValueError,"off"):self.api.file_stage_open("room_a","a.txt",3)
        with self.assertRaisesRegex(ValueError,"off"):self.api.file_stage_paste("room_a",encode(png_bytes()))
        with self.assertRaisesRegex(ValueError,"off"):self.api.file_stage_dropped("room_a")
        self.chat.enabled=True
        with self.assertRaisesRegex(ValueError,"room"):self.api.file_stage_open("","a.txt",3)
        with self.assertRaises(ValueError):self.api.file_stage_open("room_missing","a.txt",3)
        self.assertEqual(0,self.api._staging.pending())
    def test_cancel_and_panic_remove_staged_files(self):
        first=self.stage(b"first");second=self.stage(b"second")
        self.assertEqual({"removed":1},self.api.file_discard_staged([first["token"]]))
        with self.assertRaises(ValueError):self.api.file_send_staged("room_a",[first["token"]])
        self.api.panic({})
        self.assertTrue(self.chat.panicked)
        self.assertEqual([],self.staged_files())
        with self.assertRaises(ValueError):self.api.file_send_staged("room_a",[second["token"]])
    def test_waiting_files_are_capped(self):
        kept=staging.ENTRIES_MAX
        staging.ENTRIES_MAX=2
        try:
            self.stage(b"one");self.stage(b"two")
            with self.assertRaisesRegex(ValueError,"Too many files"):self.api.file_stage_open("room_a","three.txt",5)
        finally:staging.ENTRIES_MAX=kept
        kept=staging.STAGED_BYTES_MAX
        staging.STAGED_BYTES_MAX=10
        try:
            with self.assertRaisesRegex(ValueError,"Too many files"):self.api.file_stage_open("room_a","big.txt",11)
        finally:staging.STAGED_BYTES_MAX=kept
    def test_staged_names_cannot_escape_the_private_folder(self):
        view=self.stage(b"escape",name="..\\..\\..\\evil.exe")
        self.assertEqual("evil.exe",view["name"])
        self.assertTrue(view["executable"])
        self.assertTrue(all(os.path.realpath(path).startswith(os.path.realpath(self.root)) for path in self.staged_files()))
    def test_mcp_and_ai_get_no_file_sending(self):
        self.assertEqual(("teamchat_summary",),mcp_teamchat_tools.TOOL_NAMES)
        with open(mcp_teamchat_tools.__file__,encoding="utf-8") as handle:source=handle.read()
        for word in ("file_","staging","stage","TeamChatAPI"):self.assertNotIn(word,source)
class DropServiceTests(TeamChatCase):
    def test_a_pasted_screenshot_becomes_a_normal_file_offer(self):
        alpha=self.chat();bravo=self.chat(second=True)
        for chat in (alpha,bravo):chat.load_identity(create=True)
        bravo.store_paired({"device_id":alpha.identity.device_id,"label":"peer","public_key":alpha.identity.public_key_b64,"spki_sha256":alpha.identity.spki_sha256,"cert_pem":alpha.identity.cert_pem})
        room=bravo.direct_room(alpha.identity.device_id)["uid"]
        bravo.db(store.put_setting,"enabled","1")
        api=TeamChatAPI(bravo)
        api._staging=staging.Staging(os.path.join(self.dir,"chat_staging"))
        image=png_bytes()
        view=api.file_stage_paste(room,encode(image))
        result=api.file_send_staged(room,[view["token"]])
        record=bravo.db(store.file,result["sent"][0]["uid"])
        self.assertEqual(("out","image/png",view["name"]),(record["direction"],record["mime"],record["name"]))
        self.assertEqual(image,bravo.db(files.assembled,record["uid"]))
        self.assertEqual(0,api._staging.pending())
if __name__=="__main__":unittest.main()
