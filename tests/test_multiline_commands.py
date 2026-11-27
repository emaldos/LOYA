import unittest
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
from Cores.Services import dashboard_service as dashboard
from Cores.Services import evidence_service as evidence
LOOP="for host in 10.0.0.1 10.0.0.2\ndo\n  nmap -sV $host\ndone"
class MultilineCommandTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):
        self.isolated.stop()
    def test_job_row_keeps_every_line_and_labels_by_the_first_line(self):
        terminal.start_job("jloop1","s1",LOOP,"terminal")
        job=terminal.get_job("jloop1")
        self.assertEqual(LOOP,job["command"])
        self.assertEqual("for host in 10.0.0.1 10.0.0.2",job["label"])
    def test_job_label_of_a_one_line_command_is_the_line(self):
        terminal.start_job("jone1","s1","  nmap -sV 10.0.0.1  ","terminal")
        self.assertEqual("nmap -sV 10.0.0.1",terminal.get_job("jone1")["label"])
    def test_job_label_is_capped(self):
        terminal.start_job("jlong1","s1","echo "+"x"*300,"terminal")
        self.assertEqual(80,len(terminal.get_job("jlong1")["label"]))
    def test_dashboard_feed_titles_by_the_first_line_and_keeps_the_rest_for_the_tooltip(self):
        terminal.start_job("jloop2","s1",LOOP,"terminal")
        terminal.finish_job("jloop2",0)
        terminal.start_job("jone2","s1","whoami","terminal")
        terminal.finish_job("jone2",0)
        events={event["ref_id"]:event for event in dashboard._activity_feed(limit=50) if event["kind"]=="job"}
        self.assertEqual("for host in 10.0.0.1 10.0.0.2 (+3 more lines)",events["jloop2"]["title"])
        self.assertEqual(LOOP,events["jloop2"]["detail"])
        self.assertEqual("whoami",events["jone2"]["title"])
        self.assertEqual("",events["jone2"]["detail"])
    def test_evidence_keeps_the_whole_command_with_a_first_line_title(self):
        saved=evidence.save_job({"command":LOOP,"output":"Nmap scan report for 10.0.0.1\n","session_id":"s1","job_key":"jloop3"})
        stored=evidence.get(saved["id"])
        self.assertEqual("for host in 10.0.0.1 10.0.0.2",stored["title"])
        self.assertEqual(LOOP,stored["command"])
if __name__=="__main__":
    unittest.main()
