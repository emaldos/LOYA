import contextlib,sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores import target_profiles as profiles
from Cores.Services import targets_service as ts
from Cores.Services import loot_service as loot
SECRET_ALICE="Winter2026!alice"
SECRET_HASH="8846f7eaee8fb117ad06bdd830b7586c"
class LootCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=ts.Store();store.add_key("IPv4",0)
        store.upsert_target(None,"dc01","not_used",{"IPv4":"192.0.2.5"})
        store.upsert_target(None,"web01","not_used",{"IPv4":"192.0.2.10"})
        targets={t["name"]:t["id"] for t in ts.Store().targets}
        self.dc=targets["dc01"];self.web=targets["web01"]
        self.workspace=str(profiles.active_profile_id())
        path=profiles.profile_targets_json_path(self.workspace)
        rows=profiles._read_json(path,[])
        for row in rows:
            if row.get("id")==self.dc:
                profile=row.setdefault("profile",{})
                records=profile.setdefault("records",{})
                records["hosts"]=[{"id":"h_files","fields":{"host_name":[{"value":"files01"}],"ipv4_addresses":[{"value":"192.0.2.20"}],"hostnames":[{"value":"files01.corp.example.com"}]}}]
        profiles._write_json(path,rows)
        self.alice=loot.add({"username":"alice","secret":SECRET_ALICE,"kind":"password","target_id":self.dc})["item"]["id"]
        self.admin=loot.add({"username":"Administrator","secret":SECRET_HASH,"kind":"hash"})["item"]["id"]
        self.bob=loot.add({"username":"bob","kind":"username"})["item"]["id"]
    def tearDown(self):
        common_db.set_locked(False);self.iso.stop()
    @contextlib.contextmanager
    def db(self):
        con=sqlite3.connect(common_db.db_path())
        try:
            yield con
            con.commit()
        finally:con.close()
