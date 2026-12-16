import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Bridge import projects_api
from Cores.Services import knowledge_service
from Cores.Services.projects import model
PHASES=("contain","investigate","recover","report")
def playbook_tasks(playbook):
    found=[];seen=set()
    for phase in PHASES:
        for step in playbook["phases"].get(phase) or []:
            title=" ".join(str(step.get("text") or "").split())
            if title and title.lower() not in seen:
                seen.add(title.lower());found.append((title,phase))
    return found
class PlaybookChecklistTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.bridge=projects_api.ProjectsAPI()
        self.playbooks=knowledge_service.pack("playbooks",limit=500)["items"]
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def test_the_ui_file_uses_the_same_phases_and_limits(self):
        with open(os.path.join(ROOT,"UI","js","pages","intel_playbook_checklist.js"),encoding="utf-8") as handle:source=handle.read()
        self.assertIn('const PHASES=[["contain","Contain"],["investigate","Investigate"],["recover","Recover"],["report","Report"]]',source)
        self.assertIn(f"const TITLE_MAX={model.TASK_TITLE_MAX}\n",source)
        self.assertIn(f"const PROJECT_TASKS_MAX={model.TASKS_MAX}\n",source)
    def test_every_playbook_step_is_a_valid_task_as_it_is(self):
        self.assertGreaterEqual(len(self.playbooks),10)
        for playbook in self.playbooks:
            self.assertEqual(set(PHASES),set(playbook["phases"]),playbook["id"])
            tasks=playbook_tasks(playbook)
            self.assertGreaterEqual(len(tasks),10,playbook["id"])
            for title,phase in tasks:
                self.assertEqual(title,model.normalize_task_title(title))
                self.assertEqual(phase,model.normalize_phase(phase))
    def test_a_playbook_becomes_a_phased_checklist_through_the_existing_bridge(self):
        project=self.bridge.create({"name":"Acme incident"})
        playbook=next(item for item in self.playbooks if item["id"]=="server-compromise")
        tasks=playbook_tasks(playbook)
        for title,phase in tasks:self.bridge.task_add(project["id"],title,"",phase)
        self.bridge.event_add(project["id"],{"kind":"entry","title":"Playbook added as checklist: "+playbook["title"],"detail":f"{len(tasks)} tasks from the Intel hub playbook."})
        overview=self.bridge.overview(project["id"])
        self.assertEqual(len(tasks),overview["tasks_total"])
        self.assertEqual([title for title,_phase in tasks],[task["title"] for task in overview["tasks_open"]])
        self.assertEqual([phase for _title,phase in tasks],[task["phase"] for task in overview["tasks_open"]])
        self.assertEqual([("contain","Contain"),("investigate","Investigate"),("recover","Recover"),("report","Report")],[(group["phase"],group["label"]) for group in overview["tasks_phases"]])
        self.assertEqual([len(playbook["phases"][phase]) for phase in PHASES],[group["total"] for group in overview["tasks_phases"]])
        self.assertIn("Playbook added as checklist: "+playbook["title"],[event["title"] for event in self.bridge.timeline(project["id"])])
    def test_open_tasks_tell_the_ui_what_to_skip_and_done_steps_can_be_added_again(self):
        project=self.bridge.create({"name":"Acme incident"})
        playbook=self.playbooks[0]
        tasks=playbook_tasks(playbook)
        first=self.bridge.task_add(project["id"],tasks[0][0],"",tasks[0][1])
        second=self.bridge.task_add(project["id"],tasks[1][0],"",tasks[1][1])
        self.bridge.task_update(second["id"],{"done":True})
        open_titles={task["title"].lower() for task in self.bridge.overview(project["id"])["tasks_open"]}
        fresh=[task for task in tasks if task[0].lower() not in open_titles]
        self.assertEqual(len(tasks)-1,len(fresh))
        self.assertNotIn(first["title"],[title for title,_phase in fresh])
        self.assertIn(second["title"],[title for title,_phase in fresh])
    def test_the_project_task_limit_still_applies(self):
        project=self.bridge.create({"name":"Full"})
        con=common_db.connect()
        try:
            con.executemany("INSERT INTO ProjectTasks(project_id,title,done,due,position,created_at,done_at,phase) VALUES(?,?,0,'',?,'2026-12-17T00:00:00','','')",[(project["id"],f"task {number}",number) for number in range(model.TASKS_MAX)])
            con.commit()
        finally:con.close()
        with self.assertRaisesRegex(ValueError,"up to 500 tasks"):self.bridge.task_add(project["id"],"one more","","contain")
if __name__=="__main__":unittest.main()
