import sqlite3,sys,types,unittest
from datetime import datetime,timezone
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores import target_profiles as profiles
from Cores.Services import commands_service as commands
from Cores.Services import playbooks_service as playbooks
from Cores.Services import run_scheduler as scheduler
from Cores.Services import run_schedules as schedules
from Cores.Services import targets_service as targets
NOW=datetime(2026,12,3,10,0,0,tzinfo=timezone.utc)
SECRET="Winter2026!secret"
class FakeGate:
    def __init__(self):
        self.verdicts={}
        self.calls=[]
    def _answer(self,commands_list,context):
        self.calls.append((list(commands_list),dict(context)))
        status=self.verdicts.get(context.get("target_id"),"in_scope")
        items=[{"host":"203.0.113.9","kind":"ip","verdict":"not_included","rule":""}] if status=="out_of_scope" else []
        return {"status":status,"enforcement":"block" if status=="blocked" else "warn","items":items,"window":None,"fingerprint":"f","scope_label":"Project","sources":[]}
    def evaluate(self,commands_list,context):return self._answer(commands_list,context)
    def unattended(self,commands_list,context):return self._answer(commands_list,context)
def install_gate(gate):
    package=types.ModuleType("Cores.Services.scope")
    package.gate=gate
    return mock.patch.dict(sys.modules,{"Cores.Services.scope":package,"Cores.Services.scope.gate":gate})
class ScheduleCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=targets.Store()
        store.add_key("IPv4",0)
        store.add_key("Password",0)
        store.upsert_target(None,"web01","not_used",{"IPv4":"192.0.2.10","Password":SECRET})
        store.upsert_target(None,"db01","not_used",{"IPv4":"192.0.2.20","Password":SECRET})
        found={row["name"]:row["id"] for row in targets.Store().targets}
        self.web=found["web01"];self.db=found["db01"]
        self.workspace=str(profiles.active_profile_id())
        self.ping=commands._insert_cmd(common_db.db_path(),"Ping","Recon","Basic","ping -c 1 {IPv4}","","")
        self.login=commands._insert_cmd(common_db.db_path(),"Login","Access","Basic","hydra -p {Password} {IPv4} ssh","","","other","noisy")
        self.scan=commands._insert_cmd(common_db.db_path(),"Nmap","Recon","Scan","nmap -sV -oX {Output_File} {IPv4}","","")
        self.chain=playbooks.create_playbook("Nightly recon")
        playbooks.add_step(self.chain,self.ping,"CommandsNotes")
        playbooks.add_step(self.chain,self.login,"CommandsNotes")
        scheduler._active.clear();scheduler._queued.clear();scheduler._deferred.clear();scheduler._waiting.clear();scheduler._notices.clear();scheduler._expiry_noticed.clear()
        scheduler._state.update(thread=None,stop=None,started_at=None)
        schedules._ready.clear()
    def tearDown(self):
        scheduler._state.update(thread=None,stop=None,started_at=None)
        scheduler._active.clear();scheduler._queued.clear();scheduler._deferred.clear();scheduler._waiting.clear();scheduler._notices.clear();scheduler._expiry_noticed.clear()
        schedules._ready.clear()
        self.iso.stop()
    def payload(self,**changes):
        base={"name":"Nightly","kind":"chain","chain_id":self.chain,"target_ids":[self.web,self.db],"spec":{"type":"daily","time":"02:00"},"workspace_id":self.workspace}
        base.update(changes)
        return base
    def approve(self,payload=None,now=NOW,typed=""):
        payload=payload or self.payload()
        found=schedules.plan(payload,now)
        return schedules.save(payload,{"confirm":True,"fingerprint":found["fingerprint"],"typed_name":typed},now)
    def set_due(self,schedule_id,planned):
        schedules.set_run_times(schedule_id,next_run_at=schedules.iso(planned))
        return schedules.raw(schedule_id)
