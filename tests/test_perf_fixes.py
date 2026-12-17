import random,sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,doc_store,secret_keys
from Cores.Services import dashboard_service as dash
from Cores.Services import notes_service as ns
def naive_note_targets(note,terms):
    hay="\n".join([note.get("note_name",""),note.get("group_name",""),note.get("tags",""),ns._sb_text(note)]).lower()
    return [t["name"] for t in terms if any(x in hay for x in t["terms"])]
class NoteTargetIndexTests(unittest.TestCase):
    def test_the_index_finds_exactly_what_the_plain_scan_finds(self):
        generator=random.Random(1712)
        words=["web01","web010","dc","dc01.corp.local","10.0.0.1","10.0.0.10","acme","acme-corp.example","https://portal.acme.example/login","db","x9","host00042.corp.example"]
        targets=[{"name":"T%d %s"%(index,generator.choice(words)),"values":{"Host":generator.choice(words),"IPv4":generator.choice(words)}} for index in range(60)]+[{"name":"dc","values":{}},{"name":"Db","values":{"URL":"HTTPS://Portal.Acme.Example/login"}}]
        terms=ns.target_terms(targets)
        index=ns.target_term_index(terms)
        for number in range(200):
            body=" ".join(generator.choice(words+["nothing","here","<b>web</b>","10.0.0.","acm"]) for _word in range(generator.randint(0,30)))
            note={"id":number,"note_name":"Note "+generator.choice(words),"group_name":"G","tags":generator.choice(["","acme"]),"content":"<p>"+body+"</p>","updated_at":"2026-12-17"}
            self.assertEqual(naive_note_targets(note,terms),ns.note_targets(note,terms,index),body)
            self.assertEqual(naive_note_targets(note,terms),ns.note_targets(note,terms),body)
    def test_terms_with_a_shared_prefix_land_in_small_buckets(self):
        terms=ns.target_terms([{"name":"host%05d.corp.example"%index,"values":{"IPv4":"10.%d.%d.%d"%(index//65536,index//256%256,index%256)}} for index in range(20000)])
        index=ns.target_term_index(terms)
        self.assertLess(max(len(bucket) for bucket in index["grams"].values()),200)
        note={"id":1,"note_name":"n","group_name":"","tags":"","content":"<p>"+" ".join("host%05d.corp.example"%number for number in (5,19999,123))+" 10.0.0.7</p>","updated_at":"x"}
        self.assertEqual(["host00005.corp.example","host00007.corp.example","host00123.corp.example","host19999.corp.example"],ns.note_targets(note,terms,index))
    def test_the_sidebar_cache_key_stays_small_with_many_targets(self):
        targets=[{"id":"t%05d"%index,"name":"host%05d.corp.example"%index,"values":{}} for index in range(3000)]
        notes=[{"id":index+1,"note_name":"Note %d"%index,"group_name":"G","tags":"","content":"<p>see host%05d.corp.example</p>"%(index*7),"created_at":"2026-12-01T00:00:00+00:00","updated_at":"2026-12-01T00:00:00+00:00","archived":False} for index in range(40)]
        ns._SB_TEXT_CACHE.clear()
        with mock.patch.object(ns,"_load_notes",return_value=notes),mock.patch.object(ns,"_load_notes_meta",return_value={"groups":[],"nav_collapsed_groups":[]}),mock.patch.object(ns,"pinned_order_ids",return_value=[]),mock.patch.object(ns,"recent_note_ids",return_value=[]),mock.patch.object(ns,"sidebar_prefs",return_value={}),mock.patch.object(ns,"_sidebar_order",return_value=({},[])):
            data=ns.sidebar_data("unused.db",targets)
        self.assertEqual(["host00021.corp.example"],next(row for row in data["notes"] if row["id"]==4)["targets"])
        keys=[value[0] for key,value in ns._SB_TEXT_CACHE.items() if isinstance(key,tuple)]
        self.assertEqual(40,len(keys))
        self.assertLess(max(len(key[2]) for key in keys),200)
        ns._SB_TEXT_CACHE.clear()
class DashboardTargetMemoTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.targets=[{"id":"t1","name":"web01","values":{"Password":"Hunter2-Secret!"}},{"id":"t2","name":"db01","values":{"IPv4":"10.0.0.5"},"profile":{"element_values":{"api_token":[{"value":"tok-ABCDEF-123456"}]}}}]
        doc_store.write_json(dash._targets_path(),self.targets)
    def tearDown(self):self.iso.stop()
    def test_targets_are_read_once_until_the_file_changes(self):
        real=doc_store.read_json
        reads=[]
        def counting(path,default=None):
            reads.append(path)
            return real(path,default)
        with mock.patch.object(dash._doc_store,"read_json",side_effect=counting):
            first=dash._read_targets()
            second=dash._read_targets()
            self.assertEqual(1,len(reads))
            self.assertEqual(first,second)
            second.append({"id":"x"})
            self.assertEqual(2,len(dash._read_targets()))
            doc_store.write_json(dash._targets_path(),self.targets+[{"id":"t3","name":"new01","values":{}}])
            self.assertEqual(["web01","db01","new01"],[row["name"] for row in dash._read_targets()])
            self.assertEqual(2,len(reads))
    def test_job_lists_hide_secrets_and_collect_them_once(self):
        with common_db.connection() as con:
            con.executemany("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,cwd,bytes_out) VALUES(?,?,?,?,?,?,?,?,?,?,?)",[("k%d"%index,"s","l","curl -u admin:Hunter2-Secret! -H 'X: tok-ABCDEF-123456' http://10.0.0.5/%d"%index,"terminal","done",0,"2026-12-17T10:00:00+00:00","2026-12-17T10:01:00+00:00","",0) for index in range(12)])
            con.commit()
        real=secret_keys._direct_secret_values
        calls=[]
        with mock.patch.object(secret_keys,"_direct_secret_values",side_effect=lambda targets:(calls.append(1),real(targets))[1]):
            jobs=dash._recent_jobs(8)
            feed=dash._activity_feed()
        self.assertEqual(2,len(calls))
        shown=[item["shown"] for item in jobs["items"]]+[item["title"] for item in feed if item.get("kind")=="job"]
        self.assertTrue(shown)
        for text in shown:
            self.assertNotIn("Hunter2-Secret!",text)
            self.assertNotIn("tok-ABCDEF-123456",text)
            self.assertIn(secret_keys.MASK,text)
    def test_hide_values_with_precomputed_secrets_matches_the_plain_call(self):
        secrets=secret_keys.secret_values(self.targets)
        self.assertEqual(("tok-ABCDEF-123456","Hunter2-Secret!"),secrets)
        text="a Hunter2-Secret! b tok-ABCDEF-123456 c"
        self.assertEqual(secret_keys.hide_values(text,self.targets),secret_keys.hide_values(text,[],secrets))
        self.assertEqual("plain",secret_keys.hide_values("plain",None))
class LootTargetNamesTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
    def tearDown(self):self.iso.stop()
    def test_names_are_read_once_until_the_targets_change(self):
        from Cores import target_profiles
        from Cores.Services import loot_service
        workspace=target_profiles.active_profile_id()
        path=target_profiles.profile_targets_json_path(workspace)
        doc_store.write_json(path,[{"id":"t1","name":"web01"}])
        real=target_profiles._read_json
        reads=[]
        with mock.patch.object(loot_service._profiles,"_read_json",side_effect=lambda *arguments:(reads.append(1),real(*arguments))[1]):
            first=loot_service.target_names(workspace)
            first["t9"]="changed by a caller"
            self.assertEqual({"t1":"web01"},loot_service.target_names(workspace))
            self.assertEqual(1,len(reads))
            doc_store.write_json(path,[{"id":"t1","name":"web01"},{"id":"t2","name":"db01-renamed"}])
            self.assertEqual({"t1":"web01","t2":"db01-renamed"},loot_service.target_names(workspace))
            self.assertEqual(2,len(reads))
if __name__=="__main__":unittest.main()
