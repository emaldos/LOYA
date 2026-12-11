import os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores.Services import security_service as security
PERSONAL=("jane.example@example.com","Jane Example","+1 555 0123","jexample","https://github.com/jexample","J. E.","j***@example.com")
EVENTS=("osint_authorize","osint_import","osint_review","osint_link","osint_erase","osint_export","osint_ai_read","osint_notice_ack")
def hostile(field,value):
    if field=="counts":return {value:3,"email":2}
    if field=="reasons":return [value,"personal"]
    return value
class Registration(unittest.TestCase):
    def test_every_event_is_registered_and_encrypted(self):
        self.assertEqual(set(EVENTS),set(security.OSINT_AUDIT_EVENTS))
        for event in EVENTS:self.assertNotIn(event,security.AUDIT_PLAINTEXT_EVENTS)
    def test_unknown_events_are_refused(self):
        with self.assertRaises(ValueError):security.osint_detail("osint_dossier",{})
class NoValues(unittest.TestCase):
    def test_no_value_name_email_or_handle_in_any_field_of_any_event(self):
        for event,fields in security.OSINT_AUDIT_EVENTS.items():
            for value in PERSONAL:
                detail=security.osint_detail(event,{field:hostile(field,value) for field in fields})
                for item in PERSONAL:self.assertNotIn(item.lower(),detail.lower(),(event,value,detail))
                self.assertNotIn("@",detail)
    def test_known_words_ids_and_counts_pass(self):
        self.assertEqual("tool=sherlock; profile=0123456789abcdef; source=tool; counts=email:2,username:5",security.osint_detail("osint_import",{"tool":"Sherlock","profile":"0123456789abcdef","source":"tool","counts":{"username":5,"email":2}}))
        self.assertEqual("action=keep; profile=other; kept=3; skipped=0; reasons=out_of_scope,personal",security.osint_detail("osint_review",{"action":"keep","profile":"Jane Example","kept":3,"skipped":-4,"reasons":["personal","out_of_scope"]}))
        self.assertEqual("action=recorded; project=pj_0123456789abcdef; valid_until=2027-01-31",security.osint_detail("osint_authorize",{"action":"recorded","project":"pj_0123456789abcdef","valid_until":"2027-01-31"}))
        self.assertEqual("version=invalid",security.osint_detail("osint_notice_ack",{"version":"jexample"}))
class Writes(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
    def tearDown(self):self.isolated.stop()
    def test_log_osint_event_writes_the_clean_detail(self):
        with mock.patch.object(security,"log_audit_event",return_value={"ok":True}) as logged:
            security.log_osint_event("osint_export",mode="masked",format="pdf",kind="report",reports=1,values=2)
        logged.assert_called_once_with("osint_export","mode=masked; format=pdf; kind=report; reports=1; values=2",True)
    def test_report_export_audit_uses_the_helper(self):
        from Cores.Services import report_export as rx
        with mock.patch.object(rx,"personal_count",return_value=3),mock.patch.object(security,"log_audit_event",return_value={}) as logged:
            rx.audit_personal_export([{"options":{"osint_personal":"omitted"}}],"docx")
        logged.assert_called_once_with("osint_export","mode=omitted; format=docx; kind=report; reports=1; values=3",True)
if __name__=="__main__":unittest.main()
