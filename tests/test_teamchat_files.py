import base64,hashlib,io,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
from PIL import Image,PngImagePlugin
from Cores.Services.teamchat import files,limits,messages,store
FRAME=messages.FRAME
def png_bytes(text=None,size=(40,30)):
    image=Image.new("RGB",size,(200,30,30))
    info=PngImagePlugin.PngInfo()
    if text:info.add_text("Comment",text)
    out=io.BytesIO()
    image.save(out,format="PNG",pnginfo=info)
    return out.getvalue()
class SniffTests(unittest.TestCase):
    def test_magic_sniffing_and_labels(self):
        self.assertEqual("image/png",files.sniff(png_bytes()))
        self.assertEqual("application/pdf",files.sniff(b"%PDF-1.7 rest"))
        self.assertEqual("application/zip",files.sniff(b"PK\x03\x04rest"))
        self.assertEqual("application/gzip",files.sniff(b"\x1f\x8b\x08rest"))
        self.assertEqual("application/x-msdownload",files.sniff(b"MZ\x90\x00"))
        self.assertEqual("application/x-elf",files.sniff(b"\x7fELF\x02\x01"))
        self.assertEqual("text/plain",files.sniff("héllo wörld".encode("utf-8")))
        self.assertEqual("application/octet-stream",files.sniff(b"\xff\xfe\x00\x01\x02"))
        self.assertEqual("text/plain",files.sniff(("a"*4095+"é").encode("utf-8")+b"tail"))
    def test_extension_warning_and_executable_label(self):
        self.assertIn("PNG",files.type_warning("report.pdf","image/png"))
        self.assertEqual("",files.type_warning("shot.png","image/png"))
        self.assertTrue(files.executable("setup.png","application/x-msdownload"))
        self.assertTrue(files.executable("run.sh","text/plain"))
        self.assertIn("Executable",files.type_warning("setup.png","application/x-msdownload"))
        self.assertFalse(files.executable("notes.txt","text/plain"))
        self.assertEqual("x.exe",files.clean_name("..\\..\\x.exe"))
        self.assertEqual("passwd",files.clean_name("/etc/passwd"))
    def test_pillow_reencode_strips_metadata_and_refuses_bad_input(self):
        crafted=png_bytes("MARKER-METADATA")
        url=files.preview_data_url(crafted,"image/png")
        self.assertTrue(url.startswith(files.DATA_URL_PREFIX))
        decoded=base64.b64decode(url[len(files.DATA_URL_PREFIX):])
        self.assertNotIn(b"MARKER-METADATA",decoded)
        with Image.open(io.BytesIO(decoded)) as image:self.assertEqual("PNG",image.format)
        big=png_bytes(size=(3000,200))
        with Image.open(io.BytesIO(base64.b64decode(files.preview_data_url(big,"image/png")[len(files.DATA_URL_PREFIX):]))) as image:self.assertLessEqual(max(image.size),files.PREVIEW_EDGE)
        self.assertEqual("",files.preview_data_url(crafted[:60],"image/png"))
        self.assertEqual("",files.preview_data_url(b"<svg onload=alert(1)></svg>","image/svg+xml"))
        self.assertEqual("",files.preview_data_url(b"<svg onload=alert(1)></svg>","text/plain"))
    def test_limits_come_from_the_core(self):
        self.assertEqual(limits.TRANSFERS_PER_PEER,messages.limit("TRANSFERS_PER_PEER"))
        self.assertEqual(limits.TRANSFERS_TOTAL,messages.limit("TRANSFERS_TOTAL"))
        self.assertEqual(limits.CHUNK_MAX,messages.limit("CHUNK_BYTES"))
        self.assertEqual(limits.FILE_STORE_TOTAL,messages.limit("FILE_STORE_BYTES"))
class FileFrameTests(TeamChatCase):
    def setUp(self):
        super().setUp()
        self.alpha=self.chat();self.bravo=self.chat(second=True)
        for chat in (self.alpha,self.bravo):chat.load_identity(create=True)
        for chat,other in ((self.alpha,self.bravo),(self.bravo,self.alpha)):chat.store_paired({"device_id":other.identity.device_id,"label":"peer","public_key":other.identity.public_key_b64,"spki_sha256":other.identity.spki_sha256,"cert_pem":other.identity.cert_pem})
        self.room=self.bravo.direct_room(self.alpha.identity.device_id)["uid"]
    def offer(self,data,name="data.bin"):
        uid=messages.new_uid()
        body={"uid":uid,"room":self.room,"name":name,"size":len(data),"sha256":hashlib.sha256(data).hexdigest(),"mime":files.sniff(data[:4096]),"sent_at":store.now()}
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["FILE_OFFER"],messages.encode(body))
        return uid
    def chunk(self,uid,index,data):return self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["FILE_CHUNK"],{"uid":uid,"index":index,"data":data})
    def test_size_cap_is_checked_before_accept(self):
        self.bravo.settings_set({"file_max_mb":1})
        uid=self.offer(b"x"*(1024*1024+1))
        self.assertEqual("refused",self.bravo.db(store.file,uid)["state"])
        with self.assertRaises(ValueError):self.bravo.file_accept(uid)
    def test_sha_mismatch_discards_and_order_is_enforced(self):
        data=os.urandom(1000)
        uid=self.offer(data)
        self.bravo.file_accept(uid)
        with self.assertRaises(messages.Malformed):self.chunk(uid,1,data)
        self.chunk(uid,0,bytes(reversed(data)))
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["FILE_DONE"],messages.encode({"uid":uid}))
        record=self.bravo.db(store.file,uid)
        self.assertEqual(("failed",0),(record["state"],record["chunks_done"]))
        self.assertEqual([],self.bravo.db(store.chunks,uid))
        self.bravo.file_accept(uid)
        self.chunk(uid,0,data)
        self.chunk(uid,0,data)
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["FILE_DONE"],messages.encode({"uid":uid}))
        self.assertEqual("done",self.bravo.db(store.file,uid)["state"])
        self.assertEqual({"data_url":""},self.bravo.file_preview(uid))
    def test_image_preview_and_svg_never_rendered(self):
        image=png_bytes("META")
        uid=self.offer(image,"shot.png")
        self.bravo.file_accept(uid)
        self.chunk(uid,0,image)
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["FILE_DONE"],messages.encode({"uid":uid}))
        self.assertTrue(self.bravo.file_preview(uid)["data_url"].startswith(files.DATA_URL_PREFIX))
        svg=b"<svg xmlns='http://www.w3.org/2000/svg' onload='alert(1)'/>"
        uid=self.offer(svg,"pic.svg")
        self.bravo.file_accept(uid);self.chunk(uid,0,svg)
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["FILE_DONE"],messages.encode({"uid":uid}))
        self.assertEqual("",self.bravo.file_preview(uid)["data_url"])
        view=[item for item in self.bravo.messages(self.room) if item["uid"]==uid][0]["file"]
        self.assertFalse(view["previewable"])
    def test_chunks_from_another_sender_are_refused(self):
        charlie=self.chat(second=True);charlie.load_identity(create=True)
        self.bravo.store_paired({"device_id":charlie.identity.device_id,"label":"c","public_key":charlie.identity.public_key_b64,"spki_sha256":charlie.identity.spki_sha256,"cert_pem":charlie.identity.cert_pem})
        data=b"abc"
        uid=self.offer(data)
        self.bravo.file_accept(uid)
        with self.assertRaises(messages.Malformed):self.bravo.db(self.bravo.handle_frame,charlie.identity.device_id,FRAME["FILE_CHUNK"],{"uid":uid,"index":0,"data":data})
    def test_storage_cap_prunes_oldest_finished_files(self):
        data=os.urandom(500)
        first=self.offer(data);self.bravo.file_accept(first);self.chunk(first,0,data)
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["FILE_DONE"],messages.encode({"uid":first}))
        previous=limits.FILE_STORE_TOTAL
        limits.FILE_STORE_TOTAL=600
        try:
            second=self.offer(data);self.bravo.file_accept(second);self.chunk(second,0,data)
            self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["FILE_DONE"],messages.encode({"uid":second}))
        finally:limits.FILE_STORE_TOTAL=previous
        self.assertEqual("pruned",self.bravo.db(store.file,first)["state"])
        self.assertEqual("done",self.bravo.db(store.file,second)["state"])
    def test_outgoing_file_is_chunked_into_the_database(self):
        path=os.path.join(self.dir,"out.bin")
        data=os.urandom(limits.CHUNK_MAX+10)
        with open(path,"wb") as handle:handle.write(data)
        view=self.bravo.file_offer(self.room,path)
        self.assertEqual(2,view["chunks_total"])
        self.assertEqual(data,self.bravo.db(files.assembled,view["uid"]))
        self.bravo.settings_set({"file_max_mb":1})
        big=os.path.join(self.dir,"big.bin")
        with open(big,"wb") as handle:handle.write(b"x"*(1024*1024+1))
        with self.assertRaises(files.FileError):self.bravo.file_offer(self.room,big)
if __name__=="__main__":unittest.main()
