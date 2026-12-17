import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from _teamchat_devices import HOST,TeamChatCase,audit_text,wait_for
from Cores import common_db
from Cores.Bridge import projects_api
from Cores.Services import reports_service
from Cores.Services.projects import assignments,store
from Cores.Services.teamchat import messages,tasks
def task_body(uid,assignee,action="assign",state="open",title="Enumerate SMB shares"):return {"action":action,"uid":uid,"project_uid":"pj_0123456789abcdef","project_name":"Acme external","kind":"task","ref":"7","title":title,"detail":"Recon","note":"start with dc01","due":"2026-12-20","assignee":assignee,"state":state}
class LocalAssignmentTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        assignments.forget()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.project=store.create({"name":"Acme external 2026","client":"Acme Ltd"})
        self.task=store.task_add(self.project["id"],"Enumerate SMB shares","","recon")
    def tearDown(self):
        assignments.forget()
        common_db.set_locked(False)
        self.iso.stop()
    def test_assign_to_self_shows_in_my_tasks_and_is_audited(self):
        result=assignments.assign(self.project["id"],{"kind":"task","ref":self.task["id"],"assignee":"self","note":"today","due":"2026-12-20"})
        item=result["assignment"]
        self.assertTrue(item["mine"]);self.assertEqual("open",item["state"]);self.assertEqual("Enumerate SMB shares",item["title"]);self.assertEqual("Recon",item["detail"])
        self.assertFalse(result["sent"]);self.assertEqual("",result["hint"])
        listed=assignments.list_all("mine","open")
        self.assertEqual([item["uid"]],[row["uid"] for row in listed["items"]]);self.assertEqual(1,listed["counts"]["mine"])
        self.assertEqual(self.project["id"],listed["items"][0]["project"]["id"])
        from Cores.Services import security_service
        events=[row["event"] for row in security_service.list_audit_events(50)]
        self.assertIn("project_task_assigned",events)
    def test_team_chat_off_gives_a_hint_and_only_self(self):
        team=assignments.teammates()
        self.assertEqual(["self"],[person["id"] for person in team["people"]])
        self.assertFalse(team["chat"]["ready"]);self.assertEqual(assignments.HINT_NO_ENCRYPTION,team["hint"])
    def test_free_text_assignee_is_refused(self):
        for name in ("Bob","tc_deadbeef","admin'--"):
            with self.assertRaises(ValueError):assignments.assign(self.project["id"],{"kind":"task","ref":self.task["id"],"assignee":name})
        self.assertEqual(0,assignments.list_all("by_me","all")["count"])
    def test_items_must_belong_to_the_project(self):
        other=store.create({"name":"Other"})
        foreign=store.task_add(other["id"],"Foreign task")
        with self.assertRaises(ValueError):assignments.assign(self.project["id"],{"kind":"task","ref":foreign["id"]})
        with self.assertRaises(ValueError):assignments.assign(self.project["id"],{"kind":"host","ref":"nope"})
        with self.assertRaises(ValueError):assignments.assign(self.project["id"],{"kind":"finding","ref":"missing"})
        with self.assertRaises(ValueError):assignments.assign(self.project["id"],{"kind":"note","ref":"1"})
        with self.assertRaises(ValueError):assignments.assign(self.project["id"],{"kind":"task","ref":self.task["id"],"due":"tomorrow"})
    def test_finding_of_a_linked_report_can_be_assigned(self):
        report=reports_service.create_report({"title":"Acme report"})
        finding=reports_service.add_finding(report["id"],{"title":"SQL injection in login","severity":"high"})
        store.link(self.project["id"],[{"kind":"report","ref":report["uid"]}])
        view=assignments.project_view(self.project["id"])
        groups={group["kind"]:group["items"] for group in view["groups"]}
        self.assertEqual(["SQL injection in login"],[item["title"] for item in groups["finding"]])
        result=assignments.assign(self.project["id"],{"kind":"finding","ref":finding["uid"]})
        self.assertEqual("high",result["assignment"]["detail"])
        again={group["kind"]:group["items"] for group in assignments.project_view(self.project["id"])["groups"]}
        self.assertEqual(result["assignment"]["uid"],again["finding"][0]["assignment"]["uid"])
    def test_done_reopen_unassign_and_remove(self):
        uid=assignments.assign(self.project["id"],{"kind":"task","ref":self.task["id"]})["assignment"]["uid"]
        self.assertEqual("done",assignments.set_state(uid,"done")["assignment"]["state"])
        self.assertEqual(0,assignments.list_all("mine","open")["count"]);self.assertEqual(1,assignments.list_all("mine","done")["count"])
        self.assertEqual("open",assignments.set_state(uid,"open")["assignment"]["state"])
        with self.assertRaises(ValueError):assignments.set_state(uid,"paused")
        self.assertEqual("unassigned",assignments.unassign(uid)["assignment"]["state"])
        with self.assertRaises(ValueError):assignments.unassign(uid)
        with self.assertRaises(ValueError):assignments.set_state(uid,"done")
        self.assertTrue(assignments.remove(uid)["removed"])
        with self.assertRaises(ValueError):assignments.remove(uid)
        from Cores.Services import security_service
        self.assertIn("project_task_unassigned",[row["event"] for row in security_service.list_audit_events(50)])
    def test_assigning_again_updates_the_same_row(self):
        first=assignments.assign(self.project["id"],{"kind":"task","ref":self.task["id"],"note":"one"})["assignment"]
        second=assignments.assign(self.project["id"],{"kind":"task","ref":self.task["id"],"note":"two"})["assignment"]
        self.assertEqual(first["uid"],second["uid"]);self.assertEqual("two",second["note"])
        self.assertEqual(1,assignments.list_all("mine","all")["count"])
    def test_archived_project_is_read_only(self):
        from Cores.Services import archive_service
        archive_service.archive("projects",[self.project["id"]])
        with self.assertRaises(ValueError):assignments.assign(self.project["id"],{"kind":"task","ref":self.task["id"]})
    def test_bridge_methods(self):
        api=projects_api.ProjectsAPI()
        made=api.assignment_assign(self.project["id"],{"kind":"task","ref":self.task["id"]})
        self.assertEqual(1,api.assignments(self.project["id"])["assigned"])
        self.assertEqual(1,api.assignments_list("mine","open")["count"])
        api.assignment_state(made["assignment"]["uid"],"done")
        self.assertTrue(api.assignment_remove(made["assignment"]["uid"])["removed"])
class ReceiveRuleTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        assignments.forget()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.own={"tc_me"};self.members={"tc_me","tc_alpha","tc_bravo"};self.labels={"tc_alpha":"Alpha","tc_bravo":"Bravo"}
    def tearDown(self):
        assignments.forget()
        self.iso.stop()
    def receive(self,sender,task,members=None):
        with assignments.connection() as con:
            out=assignments.receive(con.cursor(),self.own,sender,self.labels,"rm_x",members or self.members,tasks.check(dict(task,v=1)))
            con.commit()
        return out
    def row(self,uid):
        with assignments.connection() as con:return assignments._get(con.cursor(),uid)
    def test_assign_to_me_and_to_someone_else(self):
        mine="a"*32;team="b"*32
        self.assertTrue(self.receive("tc_alpha",task_body(mine,"tc_me"))["mine"])
        self.assertFalse(self.receive("tc_alpha",task_body(team,"tc_bravo"))["mine"])
        self.assertEqual("Alpha",self.row(mine)["assigner_label"]);self.assertEqual("tc_alpha",self.row(mine)["assigner_device"])
        self.assertEqual([mine],[item["uid"] for item in assignments.list_all("mine","open")["items"]])
        self.assertEqual([team],[item["uid"] for item in assignments.list_all("team","open")["items"]])
        self.assertEqual("Bravo",assignments.list_all("team","open")["items"][0]["assignee"]["label"])
    def test_assigner_identity_is_the_session_device_not_the_body(self):
        uid="c"*32
        body=dict(task_body(uid,"tc_me"),assigner="tc_bravo",assigner_label="The boss",sender="tc_bravo")
        self.receive("tc_alpha",body)
        self.assertEqual("tc_alpha",self.row(uid)["assigner_device"]);self.assertEqual("Alpha",self.row(uid)["assigner_label"])
    def test_assignee_outside_the_room_is_refused(self):
        self.assertIsNone(self.receive("tc_alpha",task_body("d"*32,"tc_stranger")))
        self.assertIsNone(self.row("d"*32))
    def test_other_peer_cannot_take_over_withdraw_or_close(self):
        uid="e"*32
        self.receive("tc_alpha",task_body(uid,"tc_me"))
        self.assertIsNone(self.receive("tc_bravo",task_body(uid,"tc_me",title="Hijacked")))
        self.assertIsNone(self.receive("tc_bravo",task_body(uid,"tc_me","unassign")))
        self.assertIsNone(self.receive("tc_bravo",task_body(uid,"tc_me","status","done")))
        row=self.row(uid)
        self.assertEqual("Enumerate SMB shares",row["title"]);self.assertEqual("open",row["state"])
        self.assertEqual("status",self.receive("tc_alpha",task_body(uid,"tc_me","status","done"))["action"])
        self.assertEqual("done",self.row(uid)["state"])
        self.assertEqual("unassign",self.receive("tc_alpha",task_body(uid,"tc_me","unassign"))["action"])
        self.assertEqual("unassigned",self.row(uid)["state"])
        self.assertIsNone(self.receive("tc_alpha",task_body(uid,"tc_me","status","open")))
    def test_peer_cannot_overwrite_my_own_assignment(self):
        project=store.create({"name":"Mine"})
        task=store.task_add(project["id"],"Own task")
        uid=assignments.assign(project["id"],{"kind":"task","ref":task["id"]})["assignment"]["uid"]
        self.assertIsNone(self.receive("tc_alpha",task_body(uid,"tc_me",title="Hijacked")))
        self.assertIsNone(self.receive("tc_alpha",task_body(uid,"tc_me","unassign")))
        self.assertEqual("Own task",self.row(uid)["title"]);self.assertEqual("open",self.row(uid)["state"])
    def test_my_own_device_as_sender_is_ignored(self):self.assertIsNone(self.receive("tc_me",task_body("f"*32,"tc_me")))
    def test_malformed_bodies_are_refused(self):
        good=dict(task_body("a"*32,"tc_me"),v=1)
        for patch in ({"v":2},{"action":"delete"},{"kind":"note"},{"state":"unassigned"},{"uid":"short"},{"assignee":"bad id!"},{"due":"soon"},{"title":""},{"title":"x"*301},{"note":5}):
            with self.assertRaises(messages.Malformed,msg=str(patch)):tasks.check(dict(good,**patch))
        self.assertEqual("start with dc01",tasks.check(good)["note"])
class TeamChatAssignmentTests(TeamChatCase):
    def setUp(self):
        super().setUp()
        assignments.forget()
        self.real_chat=assignments._chat
    def tearDown(self):
        assignments._chat=self.real_chat
        assignments.forget()
        super().tearDown()
    def pair(self):
        alpha=self.chat();bravo=self.chat(second=True)
        self.configure(alpha,"Alpha");self.configure(bravo,"Bravo")
        alpha.enable({"confirm":True});bravo.enable({"confirm":True})
        alpha.test_auto_confirm=True;bravo.test_auto_confirm=True
        window=alpha.pair_listen_start()
        pairing=bravo.pair_connect(HOST,window["port"])
        self.assertTrue(wait_for(lambda:bravo.pair_state(pairing["pair_id"])["state"]=="paired"))
        self.assertTrue(wait_for(lambda:alpha.pair_state(window["pair_id"])["state"]=="paired"))
        self.assertTrue(wait_for(lambda:bravo.identity.device_id in alpha.online() and alpha.identity.device_id in bravo.online()))
        assignments._chat=lambda:alpha
        return alpha,bravo
    def bravo_row(self,bravo,uid):
        def read(cur):
            assignments.ensure_cursor(cur)
            return assignments._get(cur,uid)
        return bravo.db(read)
    def test_assignment_reaches_the_teammate_and_comes_back_done(self):
        alpha,bravo=self.pair()
        project=store.create({"name":"Acme external 2026"})
        task=store.task_add(project["id"],"Enumerate SMB shares","","recon")
        team=assignments.teammates()
        self.assertEqual(["self",bravo.identity.device_id],[person["id"] for person in team["people"]]);self.assertEqual("Bravo",team["people"][1]["label"]);self.assertEqual("",team["hint"])
        result=assignments.assign(project["id"],{"kind":"task","ref":task["id"],"assignee":bravo.identity.device_id,"note":"start with dc01","due":"2026-12-20"})
        uid=result["assignment"]["uid"]
        self.assertTrue(result["sent"]);self.assertEqual("sent",result["assignment"]["delivery"]);self.assertEqual("Bravo",result["assignment"]["assignee"]["label"])
        self.assertTrue(wait_for(lambda:self.bravo_row(bravo,uid) is not None))
        row=self.bravo_row(bravo,uid)
        self.assertEqual(1,row["mine"]);self.assertEqual("peer",row["origin"]);self.assertEqual(alpha.identity.device_id,row["assigner_device"]);self.assertEqual("Alpha",row["assigner_label"])
        self.assertEqual("Enumerate SMB shares",row["title"]);self.assertEqual("start with dc01",row["note"]);self.assertEqual("2026-12-20",row["due"]);self.assertEqual(project["uid"],row["project_uid"])
        room_uid=row["room_uid"]
        shown=[item for item in bravo.messages(room_uid) if item["kind"]=="text"]
        self.assertIn("Task for Bravo: Checklist task \"Enumerate SMB shares\" in Acme external 2026",shown[-1]["body"])
        self.assertTrue(any(event["type"]=="task" and event.get("mine") for event in bravo.poll(0)["events"]))
        self.assertEqual(1,assignments.list_all("by_me","open")["count"])
        status=tasks.send(bravo,alpha.identity.device_id,project["uid"],lambda label:tasks.body("status",row,"done"))
        self.assertTrue(status["reached"])
        self.assertTrue(wait_for(lambda:assignments.list_all("by_me","done")["count"]==1))
        withdrawn=assignments.unassign(uid)
        self.assertTrue(withdrawn["sent"])
        self.assertTrue(wait_for(lambda:self.bravo_row(bravo,uid)["state"]=="unassigned"))
        text=audit_text()
        self.assertIn("project_task_assigned",text);self.assertIn("project_task_unassigned",text);self.assertIn("teamchat_task",text)
    def test_incoming_task_is_mine_and_done_goes_back(self):
        alpha,bravo=self.pair()
        uid=messages.new_uid()
        row={"uid":uid,"project_uid":"pj_0123456789abcdef","project_name":"Bravo project","kind":"host","ref":"t1","title":"dc01.acme.local","detail":"host","note":"","due":"","assignee_device":alpha.identity.device_id,"state":"open"}
        tasks.send(bravo,alpha.identity.device_id,"",lambda label:tasks.body("assign",row))
        self.assertTrue(wait_for(lambda:assignments.list_all("mine","open")["count"]==1))
        item=assignments.list_all("mine","open")["items"][0]
        self.assertEqual("Bravo",item["assigner"]["label"]);self.assertEqual("Bravo project",item["project"]["name"]);self.assertFalse(item["project"]["local"]);self.assertFalse(item["can_unassign"])
        with self.assertRaises(ValueError):assignments.unassign(uid)
        done=assignments.set_state(uid,"done")
        self.assertTrue(done["sent"])
        room_uid=assignments._own(uid)["room_uid"]
        self.assertTrue(wait_for(lambda:any("Task done: Host \"dc01.acme.local\"" in item["body"] for item in bravo.messages(room_uid))))
    def test_team_chat_off_keeps_the_assignment_local_until_sent(self):
        alpha,bravo=self.pair()
        project=store.create({"name":"Acme"})
        task=store.task_add(project["id"],"Review scope")
        alpha.disable()
        result=assignments.assign(project["id"],{"kind":"task","ref":task["id"],"assignee":bravo.identity.device_id})
        self.assertFalse(result["sent"]);self.assertEqual(assignments.HINT_OFF,result["hint"]);self.assertEqual("local",result["assignment"]["delivery"]);self.assertTrue(result["assignment"]["sendable"])
        self.assertEqual(assignments.HINT_OFF,assignments.teammates()["hint"])
        alpha.enable({"confirm":True})
        self.assertTrue(wait_for(lambda:bravo.identity.device_id in alpha.online()))
        sent=assignments.send(result["assignment"]["uid"])
        self.assertTrue(sent["sent"]);self.assertEqual("sent",sent["assignment"]["delivery"])
        self.assertTrue(wait_for(lambda:self.bravo_row(bravo,result["assignment"]["uid"]) is not None))
if __name__=="__main__":unittest.main()
