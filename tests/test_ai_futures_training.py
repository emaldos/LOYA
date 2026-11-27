import json,os,subprocess,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
from Cores.Services.ai_futures import contracts,layout,models,profiles,schema_lite
from Cores.Services.ai_futures.converters import cpt,dpo,frameworks,markup,sft,training
SECRETS=("Winter2024!","hunter2-fake","S3cr3tToken-fake")
def make_record(record_type,natural_key,title,content,content_format="text",source_key="db:Notes",review=models.REVIEW_APPROVED,origin=None,**fields):
    return models.Record(id=models.stable_id(record_type,source_key,natural_key),record_type=record_type,title=title,content=content,content_format=content_format,source=models.source_info(source_key,natural_key,{"title":title,"content":content},origin=origin),review_status=review,**fields).finalized()
def command_record(**fields):
    values=dict(attributes={"command":"GetUserSPNs.py {Domain}/{User} -request","noise_level":"medium"},platform=["windows"],tags=["kerberos"])
    values.update(fields)
    return make_record("command","5","Kerberoast with Impacket","Request service tickets for accounts with an SPN so they can be cracked offline.","text","db:CommandsNotes",**values)
def finding_template(**fields):
    values=dict(severity="medium",attributes={"remediation":"<p>Require <b>SMB signing</b> on all hosts through Group Policy.</p>","impact":"An attacker on the network can relay NTLM authentication."})
    values.update(fields)
    return make_record("finding_template","lib1","SMB signing not required","<p>Signing is not enforced on SMB servers.</p>","html","db:FindingLibrary",**values)
def evidence_record(**fields):
    values=dict(attributes={"command":"nmap -p445 --script smb2-security-mode {IPv4}"},interpretation="Message signing is enabled but not required, so relay is possible.",assessment="confirmed",confidence="high",observations=[models.observation("service","445/tcp microsoft-ds",state="observed")])
    values.update(fields)
    return make_record("evidence","ev1","SMB security mode","| smb2-security-mode:\n|_  Message signing enabled but not required","text","db:ReportEvidence",**values)
def chat_record(messages,natural_key="chat1.json"):
    return make_record("ai_chat",natural_key,"Chat",json.dumps({"messages":messages}),"json","doc:ai_sessions/"+natural_key)
def context(**changes):
    values=dict(export_id="e1",profile_ids=("sft","cpt","dpo"))
    values.update(changes)
    return contracts.ExportContext(**values)
def convert(converter,records,export_context=None):
    export_context=export_context or context();rows=[]
    for record in records:rows.extend(converter.convert(record,export_context))
    rows.extend(converter.finish(export_context))
    return rows
def dump(rows):return "\n".join(row.payload if isinstance(row.payload,str) else json.dumps(row.payload,ensure_ascii=False,sort_keys=True) for row in rows)
def base_rows(rows,converter):return [row for row in rows if row.path==converter.split_path()]
class MessageValidationTests(unittest.TestCase):
    def test_valid_and_invalid_conversations(self):
        good=[{"role":"system","content":"s"},{"role":"user","content":"q"},{"role":"assistant","content":"a"}]
        self.assertEqual([],training.validate_messages(good))
        self.assertEqual([],training.validate_messages(good[1:]+[{"role":"user","content":"q2"},{"role":"assistant","content":"a2"}]))
        cases={"conversation_empty":[],"unknown_role":[{"role":"tool","content":"x"},{"role":"user","content":"q"},{"role":"assistant","content":"a"}],"empty_content":[{"role":"user","content":" "},{"role":"assistant","content":"a"}],"system_not_first":[{"role":"user","content":"q"},{"role":"system","content":"s"},{"role":"assistant","content":"a"}],"first_turn_not_user":[{"role":"assistant","content":"a"}],"roles_not_alternating":[{"role":"user","content":"q"},{"role":"user","content":"q"},{"role":"assistant","content":"a"}],"last_turn_not_assistant":[{"role":"user","content":"q"}],"message_shape":[{"role":"user","content":"q","name":"x"},{"role":"assistant","content":"a"}]}
        for code,messages in cases.items():self.assertIn(code,training.validate_messages(messages),code)
    def test_preference_validation(self):
        self.assertEqual([],training.validate_preference({"prompt":"p","chosen":"a","rejected":"b"}))
        self.assertEqual(["chosen_equals_rejected"],training.validate_preference({"prompt":"p","chosen":"Same  text","rejected":"same text"}))
        self.assertEqual(["empty_rejected"],training.validate_preference({"prompt":"p","chosen":"a","rejected":""}))
class SftTests(unittest.TestCase):
    def setUp(self):self.converter=sft.SftConverter()
    def assert_valid(self,rows):
        self.assertTrue(rows)
        for row in base_rows(rows,self.converter):
            self.assertEqual([],schema_lite.validate(row.payload,sft.EXAMPLE_SCHEMA))
            self.assertEqual([],training.validate_messages(row.payload["messages"]))
            self.assertEqual("training/sft/{split}.jsonl",row.path);self.assertEqual(row.record_ids[0],row.group_key)
            row.split="train";self.assertTrue(layout.is_safe_relative_path(row.resolved_path()))
    def test_schema_uses_supported_keywords(self):
        for schema in (sft.EXAMPLE_SCHEMA,cpt.TEXT_SCHEMA,dpo.PAIR_SCHEMA):self.assertEqual([],schema_lite.unsupported_keywords(schema))
    def test_command_examples_use_documented_purpose(self):
        record=command_record()
        rows=convert(self.converter,[record]);self.assert_valid(rows)
        examples={row.payload["metadata"]["task"]:row.payload for row in rows}
        self.assertEqual({"command_from_purpose","purpose_from_command"},set(examples))
        forward=examples["command_from_purpose"]["messages"]
        self.assertEqual(["system","user","assistant"],[message["role"] for message in forward])
        self.assertEqual(sft.DEFAULT_SYSTEM_PROMPT,forward[0]["content"])
        self.assertIn("Kerberoast with Impacket\n\nRequest service tickets",forward[1]["content"]);self.assertIn("Platform: windows",forward[1]["content"])
        self.assertEqual("```\nGetUserSPNs.py {Domain}/{User} -request\n```",forward[2]["content"])
        backward=examples["purpose_from_command"]["messages"]
        self.assertIn("GetUserSPNs.py {Domain}/{User} -request",backward[1]["content"]);self.assertEqual(record.content,backward[2]["content"])
        metadata=examples["command_from_purpose"]["metadata"]
        self.assertEqual(record.id,metadata["source_record_id"]);self.assertEqual("attributes.command",metadata["answer_source"]);self.assertEqual("content",examples["purpose_from_command"]["metadata"]["answer_source"])
        self.assertEqual("db:CommandsNotes",metadata["source_key"]);self.assertEqual("estimated",metadata["token_estimate"]["label"])
        self.assertEqual(models.derived_id(record.id,"sft:command_from_purpose"),examples["command_from_purpose"]["id"])
    def test_commands_without_an_answer_are_skipped(self):
        no_purpose=make_record("command","6","nmap","","text","db:CommandsNotes",attributes={"command":"nmap -sV {IPv4}"})
        same=make_record("command","7","x","nmap -sV {IPv4}","text","db:CommandsNotes",attributes={"command":"nmap -sV {IPv4}"})
        no_command=make_record("command","8","Scan","Scan all ports.","text","db:CommandsNotes")
        self.assertEqual([],convert(self.converter,[no_purpose,same,no_command]))
        self.assertEqual(["missing_documented_purpose","missing_documented_purpose","missing_command"],[item["reason"] for item in self.converter.skipped])
        described=make_record("command","9","nmap","","text","db:CommandsNotes",attributes={"command":"nmap -sV {IPv4}","description":"Detect service versions."})
        rows=convert(sft.SftConverter(),[described])
        self.assertEqual("Detect service versions.",rows[1].payload["messages"][-1]["content"]);self.assertEqual("attributes.description",rows[1].payload["metadata"]["answer_source"])
    def test_finding_remediation_and_impact(self):
        rows=convert(self.converter,[finding_template()]);self.assert_valid(rows)
        examples={row.payload["metadata"]["task"]:row.payload for row in rows}
        self.assertEqual("Require **SMB signing** on all hosts through Group Policy.",examples["finding_remediation"]["messages"][-1]["content"])
        self.assertEqual("An attacker on the network can relay NTLM authentication.",examples["finding_impact"]["messages"][-1]["content"])
        prompt=examples["finding_remediation"]["messages"][1]["content"]
        self.assertIn("SMB signing not required\nSeverity: medium\n\nSigning is not enforced on SMB servers.",prompt)
        self.assertNotIn("Group Policy",prompt);self.assertNotIn("relay NTLM",prompt)
    def test_finding_sections_in_content(self):
        content="<p>Old TLS versions are enabled.</p><h3>Remediation</h3><p>Disable TLS 1.0 and 1.1.</p><h3>References</h3><p>RFC 8996</p>"
        record=make_record("finding","r1/f2","Weak TLS",content,"html","db:ReportFindings",severity="low")
        rows=convert(self.converter,[record]);self.assert_valid(rows)
        self.assertEqual(1,len(rows))
        payload=rows[0].payload
        self.assertEqual("Disable TLS 1.0 and 1.1.",payload["messages"][-1]["content"]);self.assertEqual("content.section",payload["metadata"]["answer_source"])
        self.assertNotIn("Disable TLS",payload["messages"][1]["content"]);self.assertIn("RFC 8996",payload["messages"][1]["content"])
    def test_findings_without_answers_and_masked_answers(self):
        bare=make_record("finding","r1/f3","Open port","<p>Port 8080 is open.</p>","html","db:ReportFindings")
        masked=finding_template(attributes={"remediation":"<div data-callout=\"credential\"><p>Winter2024!</p></div>"})
        self.assertEqual([],convert(self.converter,[bare,masked]))
        self.assertEqual(["missing_expected_answer","missing_expected_answer"],[item["reason"] for item in self.converter.skipped])
        leaky=finding_template(attributes={"remediation":"<p>Rotate the service password <span class=\"note-secret\">hunter2-fake</span> and require signing.</p>"})
        rows=convert(sft.SftConverter(),[leaky])
        text=dump(rows)
        for secret in SECRETS:self.assertNotIn(secret,text)
        self.assertIn("[redacted] and require signing.",rows[0].payload["messages"][-1]["content"])
    def test_evidence_interpretation(self):
        rows=convert(self.converter,[evidence_record()]);self.assert_valid(rows)
        messages=rows[0].payload["messages"]
        self.assertIn("Command:\n```\nnmap -p445 --script smb2-security-mode {IPv4}\n```",messages[1]["content"])
        self.assertIn("Output:\n```\n| smb2-security-mode:",messages[1]["content"]);self.assertIn("- 445/tcp microsoft-ds (Observed)",messages[1]["content"])
        self.assertEqual("Message signing is enabled but not required, so relay is possible.\n\nAssessment: Confirmed. Confidence: high.",messages[-1]["content"])
        self.assertEqual("interpretation+assessment",rows[0].payload["metadata"]["answer_source"])
        self.assertEqual([],convert(sft.SftConverter(),[evidence_record(interpretation=None)]))
        section=make_record("report_section","s1","Summary","<p>Overall the scope was small.</p>","html","db:ReportSections")
        converter=sft.SftConverter();self.assertEqual([],convert(converter,[section]))
        self.assertEqual("missing_interpretation",converter.skipped[0]["reason"])
    def test_notes_need_question_headings(self):
        note=make_record("note","40","Kerberos FAQ","<h2>What is Kerberoasting?</h2><p>Requesting service tickets to crack them offline.</p><h2>Which tools?</h2><p><span class=\"note-secret\">S3cr3tToken-fake</span></p><h2>Background</h2><p>Kerberos uses tickets.</p>","html")
        rows=convert(self.converter,[note]);self.assert_valid(rows)
        self.assertEqual(1,len(rows))
        self.assertEqual(["What is Kerberoasting?","Requesting service tickets to crack them offline."],[message["content"] for message in rows[0].payload["messages"][1:]])
        self.assertEqual("note_question:0",rows[0].payload["metadata"]["task"])
        plain=make_record("note","41","Notes","<p>Just text.</p>","html")
        converter=sft.SftConverter();self.assertEqual([],convert(converter,[plain]));self.assertEqual("no_question_answer_pairs",converter.skipped[0]["reason"])
    def test_chats_keep_only_answered_turns(self):
        record=chat_record([{"role":"assistant","content":"Hello"},{"role":"user","content":"How do I list SPNs?"},{"role":"tool","content":"raw output"},{"role":"assistant","content":""},{"role":"user","content":"On Windows."},{"role":"assistant","content":"Use setspn -Q */*."},{"role":"user","content":"Thanks"}])
        rows=convert(self.converter,[record]);self.assert_valid(rows)
        self.assertEqual([("system",sft.DEFAULT_SYSTEM_PROMPT),("user","How do I list SPNs?\n\nOn Windows."),("assistant","Use setspn -Q */*.")],[(message["role"],message["content"]) for message in rows[0].payload["messages"]])
        own_system=chat_record([{"role":"system","content":"Be brief."},{"role":"user","content":"Which port is SMB?"},{"role":"assistant","content":"Port 445."}],"chat2.json")
        rows=convert(sft.SftConverter(),[own_system])
        self.assertEqual("Be brief.",rows[0].payload["messages"][0]["content"]);self.assertEqual(3,len(rows[0].payload["messages"]))
        converter=sft.SftConverter()
        self.assertEqual([],convert(converter,[chat_record([{"role":"user","content":"Unanswered?"}],"chat3.json")]))
        self.assertEqual("no_answered_turn",converter.skipped[0]["reason"])
    def test_generated_examples_need_review(self):
        draft=make_record("generated_example","g1","Draft","","text",origin=models.ORIGIN_AI_DRAFT,attributes={"prompt":"What does -sV do in nmap?","response":"It probes open ports to detect service versions."})
        pending=make_record("generated_example","g2","Draft","","text",review=models.REVIEW_PENDING,origin=models.ORIGIN_AI_DRAFT,attributes={"prompt":"q","response":"a"})
        rows=convert(self.converter,[draft,pending]);self.assert_valid(rows)
        self.assertEqual(1,len(rows));self.assertEqual("ai_draft",rows[0].payload["metadata"]["origin"])
        self.assertEqual("not_accepted",self.converter.skipped[0]["reason"])
        converter=sft.SftConverter()
        self.assertEqual([],convert(converter,[make_record("generated_example","g3","Draft","","text",attributes={"prompt":"Which port is SMB?"})]))
        self.assertEqual("missing_expected_answer",converter.skipped[0]["reason"])
    def test_system_prompt_options(self):
        rows=convert(self.converter,[command_record()],context(options={"sft":{"include_system":False}}))
        self.assertEqual("user",rows[0].payload["messages"][0]["role"])
        rows=convert(sft.SftConverter(),[command_record()],context(options={"sft":{"system_prompt":"Custom."}}))
        self.assertEqual("Custom.",rows[0].payload["messages"][0]["content"])
        with self.assertRaises(ValueError):sft.SftConverter().convert(command_record(),context(options={"sft":{"system_prompt":" "}}))
    def test_rejected_and_foreign_records(self):
        for review in (models.REVIEW_REJECTED,models.REVIEW_QUARANTINED,models.REVIEW_PENDING):
            record=command_record(review=review)
            for converter in (sft.SftConverter(),cpt.CptConverter(),dpo.DpoConverter()):
                self.assertFalse(converter.accepts(record));self.assertEqual([],converter.convert(record,context()))
                self.assertEqual("not_accepted",converter.skipped[0]["reason"])
        cve=make_record("cve","CVE-2024-1234","CVE-2024-1234","A flaw.","text","db:CveRecords")
        self.assertFalse(sft.SftConverter().accepts(cve));self.assertTrue(cpt.CptConverter().accepts(cve));self.assertFalse(dpo.DpoConverter().accepts(cve))
    def test_issues_report_reasons_without_values(self):
        converter=sft.SftConverter()
        convert(converter,[make_record("finding","r1/f9","Leak Winter2024!","<p>x</p>","html","db:ReportFindings")])
        issues=converter.issues()
        self.assertEqual(1,len(issues));self.assertEqual("missing_expected_answer",issues[0].code)
        self.assertNotIn("Winter2024!",repr(issues))
        with self.assertRaises(ValueError):converter.skip(command_record(),"made_up")
class CptTests(unittest.TestCase):
    def test_corpus_rows(self):
        converter=cpt.CptConverter()
        records=[command_record(),make_record("cve","CVE-2024-1234","CVE-2024-1234","A <b>heap overflow</b> in the fake parser lets remote attackers run code.","html","db:CveRecords"),make_record("note_template","t1","Tiny","ok","text","doc:notes_templates.json")]
        rows=convert(converter,records)
        jsonl=[row for row in rows if row.file_format=="jsonl"];txt=[row for row in rows if row.file_format=="txt"]
        self.assertEqual(2,len(jsonl));self.assertEqual(2,len(txt))
        for row in jsonl:
            self.assertEqual([],schema_lite.validate(row.payload,cpt.TEXT_SCHEMA));self.assertEqual("training/cpt/{split}.jsonl",row.path)
        for row in txt:
            self.assertEqual(cpt.CORPUS_PATH,row.path);self.assertTrue(row.payload.endswith("\n\n"));self.assertTrue(layout.is_safe_relative_path(row.path))
        self.assertIn("# Kerberoast with Impacket\n\nRequest service tickets",jsonl[0].payload["text"]);self.assertIn("```\nGetUserSPNs.py",jsonl[0].payload["text"])
        self.assertIn("A **heap overflow** in the fake parser",jsonl[1].payload["text"])
        self.assertEqual("too_short",converter.skipped[0]["reason"])
        self.assertFalse(any(row.file_format=="parquet" for row in rows))
    def test_plain_text_option(self):
        rows=convert(cpt.CptConverter(),[finding_template()],context(options={"cpt":{"text_format":"plain","txt":False}}))
        self.assertEqual(1,len(rows))
        text=rows[0].payload["text"]
        self.assertTrue(text.startswith("SMB signing not required\n\nSigning is not enforced"));self.assertNotIn("**",text);self.assertNotIn("# ",text)
        with self.assertRaises(ValueError):cpt.CptConverter().convert(finding_template(),context(options={"cpt":{"text_format":"html"}}))
        with self.assertRaises(ValueError):cpt.CptConverter().convert(finding_template(),context(options={"cpt":{"min_tokens":-1}}))
    def test_parquet_is_optional(self):
        with mock.patch.object(profiles,"optional_format_available",return_value=False):
            converter=cpt.CptConverter()
            rows=convert(converter,[command_record()],context(options={"cpt":{"parquet":True}}))
        self.assertEqual(["jsonl","txt"],[row.file_format for row in rows])
        self.assertEqual(["parquet_unavailable"],[issue.code for issue in converter.issues()])
        with mock.patch.object(profiles,"optional_format_available",return_value=True):
            rows=convert(cpt.CptConverter(),[command_record()],context(options={"cpt":{"parquet":True}}))
        parquet=[row for row in rows if row.file_format=="parquet"]
        self.assertEqual(1,len(parquet));self.assertEqual("training/cpt/{split}.parquet",parquet[0].path)
        parquet[0].split="train";self.assertIn(parquet[0].resolved_path(),profiles.get("cpt").primary_files)
        self.assertEqual(set(cpt.PARQUET_COLUMNS),set(parquet[0].payload))
        self.assertTrue(all(isinstance(value,(str,int,list)) for value in parquet[0].payload.values()))
    def test_optional_dependencies_are_never_imported(self):
        code="import sys;from Cores.Services.ai_futures import contracts;from Cores.Services.ai_futures.converters import rag,sft,cpt,dpo,frameworks;c=cpt.CptConverter();ctx=contracts.ExportContext(export_id='x',options={'cpt':{'parquet':True}});print(sorted(m for m in ('pyarrow','yaml','jsonschema') if m in sys.modules))"
        flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
        out=subprocess.run([sys.executable,"-c",code],cwd=ROOT,capture_output=True,text=True,timeout=60,creationflags=flags)
        self.assertEqual(0,out.returncode,out.stderr);self.assertEqual("[]",out.stdout.strip())
class DpoTests(unittest.TestCase):
    def pair_record(self,natural_key="p1",record_type="generated_example",**attributes):
        values={"prompt":"Is SMB signing required on this host?","chosen":"No. Signing is enabled but not required, so NTLM relay is possible.","rejected":"Yes, SMB is secure."}
        values.update(attributes)
        source="db:NotesHistory" if record_type=="note_revision" else "db:Notes"
        if record_type=="generated_example":return make_record(record_type,natural_key,"Pair","","text",origin=models.ORIGIN_AI_DRAFT,attributes=values)
        return make_record(record_type,natural_key,"Revision","<p>text</p>","html",source,attributes={"preference":values})
    def test_reviewed_pairs(self):
        converter=dpo.DpoConverter()
        rows=convert(converter,[self.pair_record(),self.pair_record("r1","note_revision")])
        self.assertEqual(2,len(rows))
        for row in rows:
            self.assertEqual([],schema_lite.validate(row.payload,dpo.PAIR_SCHEMA));self.assertEqual("training/dpo/{split}.jsonl",row.path)
            self.assertEqual([],training.validate_preference(row.payload))
        self.assertEqual("attributes",rows[0].payload["metadata"]["answer_source"]);self.assertEqual("attributes.preference",rows[1].payload["metadata"]["answer_source"])
        self.assertEqual("Yes, SMB is secure.",rows[0].payload["rejected"])
    def test_pairs_are_never_invented(self):
        converter=dpo.DpoConverter()
        revision=make_record("note_revision","r2","Old","<p>old text</p>","html","db:NotesHistory",relationships=[models.relationship("revision_of",models.stable_id("note","db:Notes","7"))])
        finding=make_record("finding","r1/f1","SMB","<p>x</p>","html","db:ReportFindings",attributes={"remediation":"Require signing."})
        report=make_record("report_revision","v1","Report","<p>x</p>","html","db:ReportVersions")
        cases=[revision,finding,report,self.pair_record("p2",rejected=""),self.pair_record("p3",chosen="Same answer",rejected="same  answer"),self.pair_record("p4",prompt=""),self.pair_record("p5",rejected="<span class=\"note-secret\">Winter2024!</span>")]
        self.assertEqual([],convert(converter,cases))
        self.assertEqual(["no_reviewed_preference","no_reviewed_preference","no_reviewed_preference","missing_preference_pair","chosen_equals_rejected","missing_prompt","missing_preference_pair"],[item["reason"] for item in converter.skipped])
    def test_conversational_framework(self):
        rows=convert(dpo.DpoConverter(),[self.pair_record()],context(options={"dpo":{"frameworks":["trl_conversational_preference"]}}))
        self.assertEqual(["training/dpo/{split}.jsonl","training/dpo/trl_conversational/{split}.jsonl"],[row.path for row in rows])
        adapted=rows[1].payload
        self.assertEqual([{"role":"user","content":"Is SMB signing required on this host?"}],adapted["prompt"]);self.assertEqual("assistant",adapted["chosen"][0]["role"])
        self.assertEqual(rows[0].group_key,rows[1].group_key)
class FrameworkTests(unittest.TestCase):
    def test_layouts_are_declared_as_data(self):
        json.dumps(frameworks.FRAMEWORKS);json.dumps(frameworks.DEFAULT_LAYOUTS)
        for framework_id,entry in frameworks.FRAMEWORKS.items():
            self.assertIn(entry["profile"],(profiles.SFT,profiles.CPT,profiles.DPO),framework_id)
            self.assertTrue(entry["path"].startswith(profiles.get(entry["profile"]).folder+"/"),framework_id)
            self.assertTrue(layout.is_safe_relative_path(entry["path"].replace("{split}","train")),framework_id)
            self.assertIn(entry["shape"],("messages","instruction","preference_messages","text"))
        self.assertEqual(("alpaca","sharegpt"),frameworks.for_profile("sft"))
    def test_sft_layouts(self):
        rows=convert(sft.SftConverter(),[command_record(),chat_record([{"role":"user","content":"q1?"},{"role":"assistant","content":"a1."},{"role":"user","content":"q2?"},{"role":"assistant","content":"a2."}])],context(options={"sft":{"frameworks":["sharegpt","alpaca"]}}))
        sharegpt=[row.payload for row in rows if "/sharegpt/" in row.path];alpaca=[row.payload for row in rows if "/alpaca/" in row.path]
        self.assertEqual(3,len(sharegpt));self.assertEqual(2,len(alpaca))
        self.assertEqual(["system","human","gpt"],[turn["from"] for turn in sharegpt[0]["conversations"]])
        self.assertEqual({"system","instruction","input","output"},set(alpaca[0]));self.assertEqual("",alpaca[0]["input"])
        self.assertEqual("```\nGetUserSPNs.py {Domain}/{User} -request\n```",alpaca[0]["output"])
        self.assertIsNone(frameworks.adapt("alpaca",{"messages":[{"role":"user","content":"a"},{"role":"assistant","content":"b"},{"role":"user","content":"c"},{"role":"assistant","content":"d"}]}))
        rows=convert(cpt.CptConverter(),[command_record()],context(options={"cpt":{"frameworks":"text_only"}}))
        self.assertEqual({"text"},set(rows[-1].payload));self.assertEqual("training/cpt/text_only/{split}.jsonl",rows[-1].path)
    def test_unknown_or_foreign_layouts_are_refused(self):
        with self.assertRaises(ValueError):sft.SftConverter().convert(command_record(),context(options={"sft":{"frameworks":["axolotl_magic"]}}))
        with self.assertRaises(ValueError):sft.SftConverter().convert(command_record(),context(options={"sft":{"frameworks":["trl_conversational_preference"]}}))
class ProfileOutputTests(unittest.TestCase):
    def test_profiles_produce_distinct_outputs(self):
        record=make_record("finding","r1/f5","SMB signing","<p>Signing not required.</p>","html","db:ReportFindings",attributes={"remediation":"Require signing.","preference":{"prompt":"Fix?","chosen":"Require signing.","rejected":"Disable SMB logging."}})
        sft_rows=convert(sft.SftConverter(),[record]);dpo_rows=convert(dpo.DpoConverter(),[record])
        self.assertEqual({"id","messages","metadata"},set(sft_rows[0].payload));self.assertEqual({"id","prompt","chosen","rejected","metadata"},set(dpo_rows[0].payload))
        self.assertNotEqual(sft_rows[0].payload["id"],dpo_rows[0].payload["id"])
        self.assertFalse(cpt.CptConverter().accepts(record))
        for module,name in ((sft,"SftConverter"),(cpt,"CptConverter"),(dpo,"DpoConverter")):self.assertIs(getattr(module,name),profiles.converter_class(getattr(module,name).profile_id))
    def test_deterministic_output(self):
        records=[command_record(),finding_template(),evidence_record(),chat_record([{"role":"user","content":"q?"},{"role":"assistant","content":"a."}])]
        for factory in (sft.SftConverter,cpt.CptConverter,dpo.DpoConverter):
            first=dump(convert(factory(),records,context(options={"sft":{"frameworks":["sharegpt"]}})));second=dump(convert(factory(),records,context(options={"sft":{"frameworks":["sharegpt"]}})))
            self.assertEqual(first,second)
if __name__=="__main__":unittest.main()
