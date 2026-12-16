import json,os,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores.Services import evidence_service as evidence
from Cores.Services import session_cast
from Cores.Bridge.evidence_api import EvidenceAPI
def recording(events,**extra):
    data={"id":7,"uid":"abc","kind":"recording","title":"Session recording - bash 1","started_at":"2026-11-23T10:00:00+00:00","ended_at":"2026-11-23T10:01:00+00:00","target":"web01","meta":{"state":"stopped","shell":"bash","redact":True},"events":events}
    data.update(extra)
    return data
def event(seconds,kind,data):
    return {"seq":0,"ts":"2026-11-23T10:%02d:%02d+00:00"%(seconds//60,seconds%60),"kind":kind,"data":data}
SAMPLE=[event(0,"cmd","id"),event(0,"out","kali@kali:~$ id\nuid=1000(kali)\n"),event(0,"exit",json.dumps({"code":0,"duration":0.4})),event(12,"mark","lunch"),event(30,"cmd","false"),event(31,"exit",json.dumps({"code":1}))]
class FrameTests(unittest.TestCase):
    def test_frames_follow_the_transcript_and_drop_the_command_echo(self):
        frames,markers=session_cast.frames(recording(SAMPLE),SAMPLE)
        self.assertEqual(["cmd","out","exit","mark","cmd","exit"],[frame["kind"] for frame in frames])
        self.assertEqual(["$ id\n","uid=1000(kali)\n","[exit 0, 0.4s]\n","-- lunch --\n","$ false\n","[exit 1]\n"],[frame["text"] for frame in frames])
    def test_events_in_one_second_are_spread_in_order(self):
        frames,markers=session_cast.frames(recording(SAMPLE),SAMPLE)
        times=[frame["time"] for frame in frames]
        self.assertEqual(sorted(times),times)
        self.assertEqual(0.0,times[0])
        self.assertTrue(0<times[1]<times[2]<1)
        self.assertEqual([12.0,30.0,31.0],times[3:])
    def test_markers_carry_command_start_end_and_exit_code(self):
        frames,markers=session_cast.frames(recording(SAMPLE),SAMPLE)
        self.assertEqual([("id",0,0),("false",1,4)],[(marker["command"],marker["code"],marker["frame"]) for marker in markers])
        self.assertEqual(frames[2]["time"],markers[0]["end"])
        self.assertEqual((30.0,31.0),(markers[1]["time"],markers[1]["end"]))
    def test_a_command_without_an_exit_keeps_an_open_marker(self):
        events=[event(0,"cmd","sleep 100"),event(1,"out","still here\n")]
        frames,markers=session_cast.frames(recording(events),events)
        self.assertEqual([None],[marker["end"] for marker in markers])
    def test_bad_timestamps_never_go_backwards(self):
        events=[event(5,"out","a\n"),{"ts":"junk","kind":"out","data":"b\n"},event(2,"out","c\n"),{"ts":"","kind":"bogus","data":"x"}]
        frames,markers=session_cast.frames(recording(events),events)
        times=[frame["time"] for frame in frames]
        self.assertEqual(3,len(frames))
        self.assertEqual(sorted(times),times)
class CastTests(unittest.TestCase):
    def lines(self,events=SAMPLE,**extra):
        return [json.loads(line) for line in session_cast.cast_lines(recording(events,**extra),do_redact=False)]
    def test_header_is_asciinema_version_two(self):
        header=self.lines()[0]
        self.assertEqual(2,header["version"])
        self.assertEqual((120,30),(header["width"],header["height"]))
        self.assertEqual(1795428000,header["timestamp"])
        self.assertEqual("Session recording - bash 1",header["title"])
        self.assertEqual("bash",header["env"]["SHELL"])
        self.assertEqual(31.0,header["duration"])
    def test_every_line_is_one_json_value_and_events_are_ordered(self):
        raw=session_cast.cast_lines(recording(SAMPLE),do_redact=False)
        self.assertTrue(all("\n" not in line for line in raw))
        events=self.lines()[1:]
        self.assertTrue(all(isinstance(item,list) and len(item)==3 and item[1] in ("o","m") for item in events))
        self.assertEqual(sorted(item[0] for item in events),[item[0] for item in events])
    def test_output_events_use_terminal_line_endings(self):
        output=[item[2] for item in self.lines()[1:] if item[1]=="o"]
        self.assertEqual("$ id\r\n",output[0])
        self.assertEqual("uid=1000(kali)\r\n",output[1])
        self.assertTrue(all("\n" not in text.replace("\r\n","") for text in output))
    def test_command_starts_are_marker_events(self):
        self.assertEqual(["id","false"],[item[2] for item in self.lines()[1:] if item[1]=="m"])
    def test_wide_output_widens_the_terminal_up_to_the_limit(self):
        self.assertEqual(150,self.lines([event(0,"out","x"*150+"\n")])[0]["width"])
        self.assertEqual(session_cast.MAX_WIDTH,self.lines([event(0,"out","x"*900+"\n")])[0]["width"])
    def test_a_live_recording_a_non_recording_and_an_empty_one_are_refused(self):
        with self.assertRaises(ValueError):session_cast.cast_lines(recording(SAMPLE,meta={"state":"recording"}))
        with self.assertRaises(ValueError):session_cast.cast_lines(recording(SAMPLE,kind="command"))
        with self.assertRaises(ValueError):session_cast.cast_lines(recording([]),do_redact=False)
    def test_default_filename_is_safe(self):
        self.assertEqual("Session recording - bash 1.cast",session_cast.default_filename(recording([])))
        self.assertEqual("a-b-c.cast",session_cast.default_filename({"title":"../a/b\\c:"}))
        self.assertEqual("session-recording.cast",session_cast.default_filename({"title":"///"}))
class StoredRecordingTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.data_dir=self.isolated.start()
        evidence._streams.clear()
    def tearDown(self):
        evidence._streams.clear()
        self.isolated.stop()
    def settings(self,reports):
        with open(os.path.join(self.data_dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump({"reports":reports},handle)
    def record(self,events):
        started=evidence.recording_start({"session_id":"s1","label":"bash 1","shell":"bash"})
        evidence.recording_append(started["id"],events)
        return evidence.recording_stop(started["id"])
    def test_export_keeps_the_redaction_of_the_recording(self):
        stopped=self.record([{"kind":"cmd","data":"cat .env"},{"kind":"out","data":"DB_HOST=db\nDB_PASSWORD=s3cr3tvalue\n"},{"kind":"exit","data":{"code":0,"duration":0.2}}])
        exported=session_cast.export(stopped["id"])
        self.assertNotIn("s3cr3tvalue",exported["content"])
        self.assertIn("DB_PASSWORD=[redacted]",exported["content"])
        self.assertTrue(exported["filename"].endswith(".cast"))
        self.assertEqual(len(exported["content"].strip().split("\n"))-1,exported["count"])
        replay=session_cast.replay(stopped["id"])
        self.assertTrue(replay["redacted"])
        self.assertNotIn("s3cr3tvalue",json.dumps(replay))
        self.assertEqual("cat .env",replay["markers"][0]["command"])
    def test_a_recording_made_with_redaction_off_is_redacted_on_export_once_it_is_on(self):
        self.settings({"redact_evidence":False})
        if evidence.redact_enabled():self.skipTest("redaction cannot be turned off with this settings key")
        stopped=self.record([{"kind":"out","data":"DB_PASSWORD=s3cr3tvalue\n"}])
        self.assertIn("s3cr3tvalue",stopped["content"])
        self.settings({"redact_evidence":True})
        self.assertNotIn("s3cr3tvalue",session_cast.export(stopped["id"])["content"])
        self.assertNotIn("s3cr3tvalue",json.dumps(session_cast.replay(stopped["id"])))
    def test_a_live_recording_is_refused(self):
        started=evidence.recording_start({"session_id":"s1"})
        evidence.recording_append(started["id"],[{"kind":"out","data":"hello\n"}])
        with self.assertRaises(ValueError):session_cast.replay(started["id"])
        with self.assertRaises(ValueError):session_cast.export(started["id"])
        evidence.recording_stop(started["id"])
        self.assertEqual("hello\n",session_cast.replay(started["id"])["frames"][0]["text"])
    def test_other_evidence_kinds_are_refused(self):
        saved=evidence.save_text({"title":"Scope","content":"only 10.0.0.0/24"})
        with self.assertRaises(ValueError):session_cast.replay(saved["id"])
    def test_bridge_export_writes_the_file_from_the_save_dialog(self):
        stopped=self.record([{"kind":"cmd","data":"id"},{"kind":"out","data":"uid=1000(kali)\n"}])
        target=os.path.join(self.data_dir,"out.cast")
        bridge=EvidenceAPI()
        with mock.patch("Cores.Bridge.api._save_dialog",return_value=target) as dialog:
            result=bridge.export_cast(stopped["id"])
        self.assertEqual("cast",dialog.call_args[0][2])
        self.assertEqual(target,result["path"])
        with open(target,encoding="utf-8") as handle:lines=handle.read().strip().split("\n")
        self.assertEqual(2,json.loads(lines[0])["version"])
        self.assertEqual(result["count"],len(lines)-1)
        self.assertEqual(stopped["id"],bridge.replay(stopped["id"])["id"])
    def test_bridge_export_cancelled_writes_nothing(self):
        stopped=self.record([{"kind":"out","data":"hello\n"}])
        with mock.patch("Cores.Bridge.api._save_dialog",return_value=None):
            self.assertIsNone(EvidenceAPI().export_cast(stopped["id"]))
if __name__=="__main__":unittest.main()
