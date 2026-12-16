import base64,hashlib,io,json,os,unittest
from _isolate import IsolatedData
from PIL import Image,ImageDraw
from Cores.Services import evidence_service as evidence
from Cores.Services import monitor_feed,screenshot_compare
from Cores.Services.tools import output
URL="https://app.example.com/login"
def page(blocks=(),size=(640,480),background="white"):
    image=Image.new("RGB",size,background)
    draw=ImageDraw.Draw(image)
    draw.rectangle((0,0,size[0],size[1]//12),fill=(30,60,120))
    for box,color in blocks:draw.rectangle(box,fill=color)
    buffer=io.BytesIO()
    image.save(buffer,"PNG")
    return buffer.getvalue()
BASE=(((40,80,300,200),(200,40,40)),((340,80,600,400),(20,140,60)))
class CompareCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.data_dir=self.isolated.start()
        monitor_feed.forget_summary()
    def tearDown(self):self.isolated.stop()
    def attach(self,raw,url=URL,name="shot.png"):
        saved=evidence.save_image(name,base64.b64encode(raw).decode("ascii"),"Screenshot: "+url)
        return saved,screenshot_compare.record(saved,url,raw)
    def feed(self):return monitor_feed.feed(None,{"sources":["screenshot"]})["items"]
class FingerprintTest(CompareCase):
    def test_same_image_is_no_change(self):
        raw=page(BASE)
        result=screenshot_compare.compare(screenshot_compare.fingerprint(raw),screenshot_compare.fingerprint(raw))
        self.assertEqual((0.0,0,[],False),(result["ratio"],result["distance"],result["cells"],result["flagged"]))
    def test_small_change_stays_below_the_threshold(self):
        result=screenshot_compare.compare(screenshot_compare.fingerprint(page(BASE)),screenshot_compare.fingerprint(page(BASE+(((40,240,80,270),(0,0,0)),))))
        self.assertTrue(result["cells"])
        self.assertLess(result["ratio"],screenshot_compare.THRESHOLD_DEFAULT)
        self.assertFalse(result["flagged"])
    def test_big_change_is_flagged(self):
        changed=(((40,80,600,460),(240,200,0)),)
        result=screenshot_compare.compare(screenshot_compare.fingerprint(page(BASE)),screenshot_compare.fingerprint(page(changed)))
        self.assertTrue(result["flagged"])
        self.assertGreaterEqual(result["ratio"],0.3)
        self.assertGreater(result["distance"],0)
    def test_a_different_size_is_compared_on_the_same_grid(self):
        old=screenshot_compare.fingerprint(page(BASE))
        new=screenshot_compare.fingerprint(page((((80,160,600,400),(200,40,40)),((680,160,1200,800),(20,140,60))),size=(1280,960)))
        result=screenshot_compare.compare(old,new)
        self.assertTrue(result["size_changed"])
        self.assertEqual(screenshot_compare.GRID*screenshot_compare.GRID,len(new["grid"]))
        self.assertFalse(result["flagged"])
    def test_settings_are_clamped(self):
        self.assertEqual({"enabled":True,"threshold":0.1},screenshot_compare.clean_settings(None))
        self.assertEqual({"enabled":False,"threshold":0.9},screenshot_compare.clean_settings({"enabled":False,"threshold":7}))
        self.assertEqual(0.01,screenshot_compare.clean_settings({"threshold":-1})["threshold"])
        self.assertEqual(0.1,screenshot_compare.clean_settings({"threshold":"nan"})["threshold"])
    def test_not_an_image_gives_no_fingerprint(self):
        self.assertIsNone(screenshot_compare.record_safely({"uid":"x"},URL,b"not an image"))
class EvidenceFlowTest(CompareCase):
    def test_missing_previous_stores_the_hash_only(self):
        saved,result=self.attach(page(BASE))
        self.assertIsNone(result)
        meta=evidence.get(saved["uid"])["meta"]
        self.assertEqual(URL,meta["screenshot_url"])
        self.assertEqual(16,len(meta["screenshot_fingerprint"]["dhash"]))
        self.assertNotIn("screenshot_compare",meta)
        self.assertEqual("ok",evidence.verify(saved["uid"])["state"])
        self.assertEqual([],self.feed())
    def test_same_url_unchanged_is_not_in_the_feed(self):
        self.attach(page(BASE))
        _saved,result=self.attach(page(BASE))
        self.assertFalse(result["flagged"])
        self.assertEqual([],self.feed())
    def test_big_change_is_a_feed_entry_without_image_bytes(self):
        first,_result=self.attach(page(BASE))
        second,result=self.attach(page((((40,80,600,460),(240,200,0)),)))
        self.assertTrue(result["flagged"])
        self.assertEqual(first["uid"],result["previous_uid"])
        items=self.feed()
        self.assertEqual(1,len(items))
        item=items[0]
        self.assertEqual(("screenshot","screenshot","changed","medium",URL),(item["source"],item["kind"],item["change"],item["severity"],item["label"]))
        self.assertEqual({"current_uid":second["uid"],"previous_uid":first["uid"]},{key:item["compare"][key] for key in ("current_uid","previous_uid")})
        self.assertGreaterEqual(item["compare"]["ratio"],0.3)
        text=json.dumps(items)
        for marker in ("data:image","iVBORw0KGgo","base64","screenshot_fingerprint","dhash"):self.assertNotIn(marker,text)
    def test_other_urls_do_not_compare(self):
        self.attach(page(BASE))
        _saved,result=self.attach(page((((40,80,600,460),(240,200,0)),)),"https://other.example.com/")
        self.assertIsNone(result)
    def test_turned_off_in_settings(self):
        with open(os.path.join(self.data_dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump({"screenshot_compare":{"enabled":False}},handle)
        self.attach(page(BASE))
        _saved,result=self.attach(page((((40,80,600,460),(240,200,0)),)))
        self.assertIsNone(result)
        self.assertEqual([],self.feed())
    def test_a_higher_threshold_keeps_a_change_out(self):
        with open(os.path.join(self.data_dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump({"screenshot_compare":{"threshold":0.9}},handle)
        self.attach(page(BASE))
        _saved,result=self.attach(page((((40,80,300,300),(240,200,0)),)))
        self.assertFalse(result["flagged"])
    def test_tool_attach_counts_changed_screenshots(self):
        items=[]
        for index,raw in enumerate((page(BASE),page((((40,80,600,460),(240,200,0)),)))):
            path=os.path.join(self.data_dir,"shot%d.png"%index)
            with open(path,"wb") as handle:handle.write(raw)
            items.append({"url":URL,"path":path,"sha256":hashlib.sha256(raw).hexdigest()})
        first=output.attach_screenshots(output.stash_screenshots(items[:1]),"","gowitness")
        second=output.attach_screenshots(output.stash_screenshots(items[1:]),"","gowitness")
        self.assertEqual((1,0,1,1),(first["saved"],first["changed"],second["saved"],second["changed"]))
        self.assertEqual(1,len(self.feed()))
if __name__=="__main__":unittest.main()
