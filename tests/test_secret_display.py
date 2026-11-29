import os,re,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import secret_keys
from Cores.Services import dashboard_service,flow_service,search_service
SECRET="Winter2026!"
TARGETS=[{"id":"t1","name":"box","status":"live","values":{"IPv4":"10.0.0.5","Password":SECRET}},{"id":"t2","name":"old","status":"","values":{"API Token":"tok-123"}}]
COMMAND="login {Password}@{IPv4}"
class SecretDisplayTest(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.ctx=mock.Mock(map={"ipv4":"10.0.0.5","password":SECRET},names=[])
    def tearDown(self):self.iso.stop()
    def test_the_rule_is_the_same_in_both_languages(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","UI","js","components","elements.js"),encoding="utf-8") as source:text=source.read()
        self.assertEqual(re.search(r"const SECRET=/([^/]+)/i",text).group(1),secret_keys.SECRET_KEY_PATTERN)
        self.assertEqual(re.search(r'const MASK="([^"]+)"',text).group(1),secret_keys.MASK)
    def test_hide_values(self):
        self.assertEqual(secret_keys.hide_values(f"a {SECRET} tok-123 10.0.0.5",TARGETS),f"a {secret_keys.MASK} {secret_keys.MASK} 10.0.0.5")
        self.assertEqual(secret_keys.hide_values("",None),"")
    def test_the_shown_replacer_masks_and_the_real_one_does_not(self):
        self.assertEqual(search_service.CommandReplacer(self.ctx).apply(COMMAND),f"login {SECRET}@10.0.0.5")
        shown=search_service.ShownReplacer(self.ctx)
        self.assertEqual(shown.apply(COMMAND),f"login {secret_keys.MASK}@10.0.0.5")
        self.assertEqual(shown.apply("{Token} {!Password}"),"{Token} {Password}")
    def test_dashboard_rows_carry_both_texts(self):
        rows={("CommandsNotes",1):{"title":"T","command":COMMAND,"noise_level":"normal","meta":"","note_id":None}}
        with mock.patch.object(search_service,"load_favorites",return_value=(["CommandsNotes:1"],False)),mock.patch.object(dashboard_service,"_command_rows",return_value=rows),mock.patch.object(dashboard_service,"_live_context",return_value=self.ctx):
            item=dashboard_service._favorite_snippets()[0]
        self.assertEqual((item["resolved"],item["shown"]),(f"login {SECRET}@10.0.0.5",f"login {secret_keys.MASK}@10.0.0.5"))
    def test_jobs_and_activity_show_no_secret(self):
        con=dashboard_service._connect()
        with con as opened:
            opened.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at) VALUES('k','s','',?,'command','done',0,'2026-11-29T10:00:00+00:00','2026-11-29T10:00:01+00:00')",(f"login {SECRET}@10.0.0.5",))
            opened.commit()
        with mock.patch.object(dashboard_service,"_read_targets",return_value=TARGETS):
            job=dashboard_service._recent_jobs()["items"][0]
            feed=[event for event in dashboard_service._activity_feed() if event["kind"]=="job"][0]
        self.assertEqual((job["command"],job["shown"]),(f"login {SECRET}@10.0.0.5",f"login {secret_keys.MASK}@10.0.0.5"))
        self.assertNotIn(SECRET,feed["title"]+feed["detail"])
    def test_the_palette_shows_no_secret(self):
        from Cores.Services import targets_service
        with mock.patch.object(targets_service,"Store",return_value=mock.Mock(targets=TARGETS)):rows=[row for row in search_service.global_search("box") if row["kind"]=="target"]
        self.assertTrue(rows)
        self.assertEqual(rows[0]["preview"],f"IPv4: 10.0.0.5, Password: {secret_keys.MASK}")
    def test_the_plan_of_a_chain_carries_both_texts(self):
        real=search_service.CommandReplacer(self.ctx)
        self.assertEqual(flow_service._engine.resolve_command(COMMAND+" ${x}",flow_service._shown_replacer(real),keep_tokens=True)[0],f"login {secret_keys.MASK}@10.0.0.5 ${{x}}")
        self.assertIs(flow_service._shown_replacer(None),None)
if __name__=="__main__":unittest.main()
