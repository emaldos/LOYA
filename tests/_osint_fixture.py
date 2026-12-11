import sqlite3,unittest
from datetime import date,timedelta
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import targets_service
from Cores.Services.osint import model,policy
from Cores.Services.projects import store as projects_store
def future(days=30):return (date.today()+timedelta(days=days)).isoformat()
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
def allow_osint(case,target_id):
    patch=mock.patch.object(model,"encryption_ready",lambda:True)
    patch.start();case.addCleanup(patch.stop)
    project=projects_store.create({"name":"OSINT test "+target_id,"end_date":future(60)})
    policy.authorize(targets_service.Store().profile_id,target_id,project["uid"],"SOW-TEST",future(30))
    return project
class OsintCase(unittest.TestCase):
    encrypted=True
    authorized=True
    kind="organization"
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.encryption=mock.patch.object(common_db,"encryption_configured",lambda:self.encrypted)
        self.encryption.start()
        ok,message,row=targets_service.Store().create_profile_target("Example Corp",self.kind)
        self.assertTrue(ok,message)
        self.target_id=row["id"]
        self.workspace_id=targets_service.Store().profile_id
        self.project=projects_store.create({"name":"Atlas","client":"Example Corp","end_date":future(60)})
        if self.authorized:policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW-2026-014",future(30))
    def tearDown(self):
        self.encryption.stop()
        self.iso.stop()
    def store(self):return targets_service.Store()
    def row(self):return self.store().get_target(self.target_id)
    def profile(self):return self.row()["profile"]
    def records(self,section):return self.profile()["records"].get(section) or []
