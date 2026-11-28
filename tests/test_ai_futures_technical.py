import copy,fnmatch,json,os,random,subprocess,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
from Cores.Services import flow_demos
from Cores.Services.ai_futures import contracts,layout,models,profiles
from Cores.Services.ai_futures.converters import evidence,methodology,reporting,technical,tool,vulnerability
KEY=b"fake-test-pseudonym-key-0001"
TARGET=models.target_entity("default","fake-target-1",KEY)
FORBIDDEN_KEYS={"code","commands","command","shell","url","headers","body","expr","template","path","content","assign","pass_vars","playbook_id"}
def make(record_type,source_key,natural_key,title,content="",review=models.REVIEW_APPROVED,**fields):
    return models.Record(id=models.stable_id(record_type,source_key,natural_key),record_type=record_type,title=title,content=content,source=models.source_info(source_key,natural_key,{"title":title,"content":content}),review_status=review,**fields).finalized()
def command_record(command="nmap -sV -p {Ports} {IPv4}",natural_key="1",**fields):
    values=dict(category_path=["Recon","Port scan"],tags=["nmap"],platform=["linux"],attributes={"command":command,"description":"Service scan of the chosen ports.","noise_level":"noisy","command_type":"scan"})
    values.update(fields)
    return make("command","db:CommandsNotes",natural_key,"Nmap service scan",command,**values)
def element_record():return make("target_element","builtin:ai_element_rules.ELEMENT_MEANINGS","IPv4","IPv4","IP address",attributes={"element":"IPv4","meaning":"IP address","aliases":["ip","rhost"]})
def note_record(content="<h2>Recon</h2><ol><li>Scan {IPv4} with nmap</li><li>Enumerate SMB shares</li></ol>",relationships=None,natural_key="7"):
    return make("note","db:Notes",natural_key,"SMB recon",content,content_format="html",category_path=["AD"],relationships=relationships if relationships is not None else [models.relationship("uses_command",command_record().id,position=0)])
def cve_record(cve="CVE-2024-1234",published="2024-03-01",product="acme:widget",licenses=None,**fields):
    values=dict(entity_id=models.entity_id("cve",cve),severity="critical",scores={"cvss":[models.cvss_entry("3.1","CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",9.8,"critical"),models.cvss_entry("4.0","CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N",9.3,"critical"),models.cvss_entry("2.0","AV:N/AC:L/Au:N/C:C/I:C/A:C",10.0,"high")],"epss":models.epss_entry(0.91,[cve],basis="cve"),"kev":True},references=[models.reference("cwe","CWE-78"),models.reference("url","https://example.org/advisory")],attributes={"published":published,"products":[product]},created_at=published)
    values.update(fields)
    record=make("cve","db:CveRecords",cve,cve+" command injection in Acme Widget","An OS command injection in the fake Acme Widget.",**values)
    if licenses is not None:
        record.source=dict(record.source,licenses=licenses)
    return record
def finding_record(assessment="confirmed",natural_key="rpt1/f1",severity="high",confidence="medium",**fields):
    cve=models.entity_id("cve","CVE-2024-1234")
    values=dict(severity=severity,confidence=confidence,assessment=assessment,content="<p>The fake widget runs shell input.</p>",content_format="html",observations=[models.observation("service","8080/tcp http",state="observed")],interpretation="Remote code execution is possible.",scores={"cvss":[models.cvss_entry("3.1","CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",9.8,"critical")],"epss":models.epss_entry(0.91,["CVE-2024-1234"]),"kev":True},references=[models.reference("owasp","A03:2021")],relationships=[models.relationship("references_cve",cve,epss=0.91,kev=True,cvss_version="3.1"),models.relationship("maps_to_attack",models.entity_id("attack","T1190"),tactics=["initial-access"]),models.relationship("has_cwe",models.entity_id("cwe","78")),models.relationship("affects_target",TARGET),models.relationship("part_of",models.stable_id("report","db:Reports","rpt1"),position=1)],attributes={"status":"open","description":"<p>The fake widget runs <b>shell</b> input.</p>","impact":"Full control of the host.","remediation":"<p>Update the widget to 2.0.</p>"})
    values.update(fields)
    content=values.pop("content")
    return make("finding","db:ReportFindings",natural_key,"Command injection in widget",content,**values)
def evidence_record(assessment=None,command="curl -s http://{Host}/status",natural_key="ev1",**fields):
    values=dict(assessment=assessment,observations=[models.observation("output_line","HTTP/1.1 200 OK",state="observed")],relationships=[models.relationship("evidence_for",finding_record().id,caption="Status page")],attributes={"kind":"command","command":command,"exit_code":0,"redacted":2,"started_at":"2026-01-02 10:00:00"})
    values.update(fields)
    return make("evidence","db:ReportEvidence",natural_key,"Status request","HTTP/1.1 200 OK\nServer: fake",**values)
def observation_record():return make("target_observation","derived:Targets.json#services","fake-target-1/445/tcp","445/tcp microsoft-ds","445/tcp microsoft-ds",observations=[models.observation("service","445/tcp microsoft-ds")],relationships=[models.relationship("observed_on",TARGET)])
def chain_record(graph=None,natural_key="1",**fields):
    values=dict(attributes={"graph":graph if graph is not None else copy.deepcopy(flow_demos.DEMOS[0]["graph"]),"description":"Scan a host and sort the ports."},tags=["recon"])
    values.update(fields)
    return make("chain","db:Playbooks",natural_key,"Nmap host triage","",**values)
def script_graph():
    return {"schema":2,"nodes":[{"id":"n1","type":"start","title":"Start","config":{"trigger":"manual"}},{"id":"n2","type":"script","title":"Parse","config":{"language":"python","code":"import os\nos.system('fake-danger')","network":False,"timeout":30,"branches":[]}},{"id":"n3","type":"http","title":"Probe","config":{"method":"GET","url":"http://10.10.10.5/secret","headers":[{"name":"Authorization","value":"Bearer fake-token"}],"body":"x","timeout":5,"var":"response"}},{"id":"n4","type":"decision","title":"Open?","config":{"branches":[{"name":"open","match":"any","conditions":[{"source":"var","field":"response.status","op":"equals","value":"200","ci":True}]}],"else":"closed"}},{"id":"n5","type":"target_update","title":"Save","config":{"target":"live","key":"WebServer","value":"10.10.10.5","create_missing":False}},{"id":"n6","type":"end","title":"Done","config":{"status":"success","message":"Finished."}},{"id":"n7","type":"comment","title":"About","config":{"text":"Probe the host and record the answer.","color":"yellow","w":200,"h":100}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"n2"},{"id":"e2","from":"n2","port":"out","to":"n3"},{"id":"e3","from":"n3","port":"success","to":"n4"},{"id":"e4","from":"n4","port":"open","to":"n5"},{"id":"e5","from":"n5","port":"out","to":"n6"}]}
def report_record():return make("report","db:Reports","rpt1","Fake web assessment","",attributes={"meta":{"report_type":"web","methodology":"OWASP testing guide"}})
def section_record(natural_key,title,content,position,hidden=False):return make("report_section","db:ReportSections",natural_key,title,content,content_format="html",relationships=[models.relationship("part_of",models.stable_id("report","db:Reports","rpt1"),position=position)],attributes={"kind":title.lower(),"position":position,"hidden":hidden})
def template_record():return make("report_template","builtin:report_templates.BUILTIN","web","Web application test","",attributes={"sections":[{"kind":"summary","title":"Executive summary","content":"<p>Summarise the risk.</p>"},{"kind":"scope","title":"Scope","content":"List what was tested."}],"methodology":"OWASP testing guide"})
def finding_template_record():return make("finding_template","db:FindingLibrary","lib1","Missing security headers","Headers are not set.",severity="low",references=[models.reference("cwe","CWE-693")],attributes={"remediation":"Set the headers."})
def attack_record():return make("attack_technique","asset:attack/attack-enterprise.json","T1190","Exploit Public-Facing Application","",entity_id=models.entity_id("attack","T1190"),attributes={"tactics":["initial-access"]})
def context(**options):return contracts.ExportContext(export_id="fake-export",profile_ids=(profiles.TOOL,),options=options,pseudonym_key=KEY)
def run(converter,records,context_value=None):
    context_value=context_value or context()
    rows=[]
    for record in records:rows.extend(converter.convert(record,context_value))
    rows.extend(converter.finish(context_value))
    return rows
def all_records():return [command_record(),command_record("sudo responder -I {Interface}",natural_key="2"),element_record(),note_record(),cve_record(),finding_record(),finding_template_record(),attack_record(),evidence_record(),observation_record(),chain_record(),chain_record(script_graph(),natural_key="2"),report_record(),section_record("s1","Summary","<p>Short summary.</p>",0),section_record("s2","Scope","<p>Only the fake host.</p>",1),template_record()]
CONVERTERS=(tool.ToolConverter,vulnerability.VulnerabilityConverter,evidence.EvidenceConverter,methodology.MethodologyConverter,reporting.ReportingConverter)
def keys_in(value):
    if isinstance(value,dict):
        for key,item in value.items():
            yield key
            yield from keys_in(item)
    elif isinstance(value,list):
        for item in value:yield from keys_in(item)
class ContractTests(unittest.TestCase):
    def test_profiles_load_these_converters(self):
        for converter in CONVERTERS:
            self.assertIs(converter,profiles.converter_class(converter.profile_id))
            self.assertTrue(issubclass(converter,contracts.Converter))
    def test_only_approved_records_of_profile_types_are_accepted(self):
        for converter_class in CONVERTERS:
            converter=converter_class()
            types=profiles.get(converter.profile_id).record_types
            for record in all_records():
                self.assertEqual(record.record_type in types,converter.accepts(record))
                for status in (models.REVIEW_PENDING,models.REVIEW_REJECTED,models.REVIEW_QUARANTINED):
                    held=copy.copy(record);held.review_status=status
                    self.assertFalse(converter.accepts(held))
                    self.assertEqual([],list(converter.convert(held,context())))
    def test_paths_formats_and_payloads_follow_the_profile(self):
        with mock.patch.object(profiles,"optional_format_available",return_value=True):
            for converter_class in CONVERTERS:
                profile=profiles.get(converter_class.profile_id)
                rows=run(converter_class(),all_records(),context(optional_formats=["parquet","yaml"]))
                self.assertTrue(rows,profile.id)
                for row in rows:
                    self.assertEqual(profile.id,row.profile_id)
                    self.assertTrue(layout.is_safe_relative_path(row.path),row.path)
                    self.assertTrue(any(fnmatch.fnmatch(row.path,pattern) for pattern in profile.primary_files),row.path)
                    self.assertIn(row.file_format,profile.formats+profile.optional_formats)
                    self.assertEqual(row.path,row.resolved_path())
                    self.assertTrue(row.record_ids and all(models.is_record_id(item) for item in row.record_ids))
                    self.assertTrue(row.group_key)
                    self.assertIsInstance(row.token_estimate,int)
                    if row.file_format=="md":self.assertIsInstance(row.payload,str)
                    else:
                        models.canonical_json(row.payload)
                        self.assertTrue(str(row.payload.get("schema","loya.")).startswith("loya.") or row.file_format=="parquet")
    def test_output_is_deterministic(self):
        first=[(row.path,models.canonical_json(row.payload),row.record_ids) for converter in CONVERTERS for row in run(converter(),all_records())]
        second=[(row.path,models.canonical_json(row.payload),row.record_ids) for converter in CONVERTERS for row in run(converter(),all_records())]
        self.assertEqual(first,second)
        shuffled=all_records();random.Random(7).shuffle(shuffled)
        for converter in CONVERTERS:
            ordered=sorted((row.path,models.canonical_json(row.payload)) for row in run(converter(),all_records()))
            again=sorted((row.path,models.canonical_json(row.payload)) for row in run(converter(),shuffled))
            self.assertEqual(ordered,again,converter.profile_id)
    def test_nothing_is_executed(self):
        def refuse(*arguments,**keywords):raise AssertionError("A converter tried to run a process.")
        patches=[mock.patch.object(subprocess,"Popen",side_effect=refuse),mock.patch.object(subprocess,"run",side_effect=refuse),mock.patch.object(subprocess,"call",side_effect=refuse),mock.patch.object(subprocess,"check_output",side_effect=refuse),mock.patch.object(os,"system",side_effect=refuse),mock.patch.object(os,"popen",side_effect=refuse)]
        if hasattr(os,"startfile"):patches.append(mock.patch.object(os,"startfile",side_effect=refuse))
        for item in patches:item.start()
        try:
            with mock.patch("builtins.exec",side_effect=refuse),mock.patch("builtins.eval",side_effect=refuse):
                for converter in CONVERTERS:self.assertTrue(run(converter(),all_records()))
        finally:
            for item in patches:item.stop()
    def test_converters_do_not_import_runners(self):
        folder=os.path.join(ROOT,"Cores","Services","ai_futures","converters")
        for name in ("technical.py","tool.py","vulnerability.py","evidence.py","methodology.py","reporting.py"):
            with open(os.path.join(folder,name),encoding="utf-8") as handle:text=handle.read()
            for banned in ("subprocess","os.system","flow_engine","terminal_service","job_runner","import yaml","pyarrow","adapters","processors","eval(","exec("):self.assertNotIn(banned,text,name)
            self.assertNotIn("\r",text);self.assertNotIn("\n\n",text);self.assertNotIn(chr(0x2014),text);self.assertNotIn(chr(0x2013),text)
class ToolTests(unittest.TestCase):
    def test_command_becomes_a_tool_entry_with_generic_parameters(self):
        rows=list(tool.ToolConverter().convert(command_record(),context()))
        self.assertEqual(1,len(rows));row=rows[0]
        self.assertEqual("tools/tools.jsonl",row.path);self.assertEqual("jsonl",row.file_format)
        payload=row.payload
        self.assertEqual("loya.tool.v1",payload["schema"]);self.assertEqual("nmap",payload["tool"])
        self.assertEqual("nmap -sV -p {Ports} {IPv4}",payload["syntax"]);self.assertEqual("approved",payload["syntax_review"]);self.assertEqual("generic",payload["syntax_status"])
        self.assertEqual([{"name":"{Ports}","kind":"element_placeholder"},{"name":"{IPv4}","kind":"element_placeholder"}],payload["parameters"])
        self.assertEqual("Service scan of the chosen ports.",payload["description"])
        self.assertEqual(["Recon / Port scan"],payload["capabilities"])
        codes=[item["code"] for item in payload["limitations"]]
        self.assertEqual(["noise_noisy","platform_specific","needs_parameters"],codes)
    def test_real_values_never_reach_the_syntax(self):
        payload=next(iter(tool.ToolConverter().convert(command_record("nmap -sV 10.10.10.5"),context()))).payload
        self.assertNotIn("syntax",payload);self.assertEqual(tool.WITHHELD_SYNTAX,payload["syntax_status"])
        self.assertNotIn("10.10.10.5",json.dumps(payload))
        kept=next(iter(tool.ToolConverter().convert(command_record("nmap -sV 127.0.0.1 192.0.2.10"),context()))).payload
        self.assertEqual("generic",kept["syntax_status"])
        mail=next(iter(tool.ToolConverter().convert(command_record("kerbrute userenum -d {Domain} --user fake.person@corp-fake.io"),context()))).payload
        self.assertNotIn("syntax",mail)
    def test_tool_names(self):
        self.assertEqual("nmap",tool.tool_name("/usr/bin/nmap -sV {IPv4}"))
        self.assertEqual("responder",tool.tool_name("sudo responder -I {Interface}"))
        self.assertEqual("gobuster",tool.tool_name("TERM=xterm timeout 60 gobuster dir -u {URL}"))
        self.assertEqual("hydra",tool.tool_name("\n  hydra -L users.txt {IPv4} ssh\nsecond line"))
        self.assertIsNone(tool.tool_name("{Tool} --help"))
        self.assertIsNone(tool.tool_name(""))
    def test_elevated_and_explicit_fields(self):
        record=command_record("sudo responder -I {Interface}",attributes={"command":"sudo responder -I {Interface}","capabilities":["LLMNR poisoning"],"limitations":["Only works on the local segment."],"noise_level":"destructive"},platform=[])
        payload=next(iter(tool.ToolConverter().convert(record,context()))).payload
        self.assertEqual(["LLMNR poisoning"],payload["capabilities"])
        self.assertEqual(["documented","noise_destructive","needs_elevated_privileges","needs_parameters"],[item["code"] for item in payload["limitations"]])
    def test_elements_notes_and_catalog(self):
        converter=tool.ToolConverter()
        rows=run(converter,[command_record(),command_record("nmap -sU {IPv4}",natural_key="9",platform=["windows"]),element_record(),note_record(),note_record(content="<p>No commands here.</p>",relationships=[],natural_key="8")])
        kinds=[row.payload.get("kind") for row in rows if row.path=="tools/tools.jsonl"]
        self.assertEqual(["command","command","parameter","tool_guide"],kinds)
        parameter=[row.payload for row in rows if row.payload.get("kind")=="parameter"][0]
        self.assertEqual("{IPv4}",parameter["parameter"]);self.assertEqual(["ip","rhost"],parameter["aliases"]);self.assertEqual("generic_placeholder_only",parameter["value_policy"])
        catalog=[row for row in rows if row.path=="tools/tools.json"]
        self.assertEqual(1,len(catalog));self.assertEqual("json",catalog[0].file_format)
        entry=catalog[0].payload["tools"][0]
        self.assertEqual("nmap",entry["tool"]);self.assertEqual(["{IPv4}","{Ports}"],entry["parameters"]);self.assertEqual(["linux","windows"],entry["platform"])
        self.assertEqual(2,len(entry["commands"]))
        self.assertEqual(["{IPv4}"],[item["parameter"] for item in catalog[0].payload["parameters"]])
    def test_revision_groups_with_its_command(self):
        current=command_record()
        revision=make("command_revision","db:CommandsNotesHistory","3","Nmap service scan","nmap -sV {IPv4}",relationships=[models.relationship("revision_of",current.id,action="update")])
        row=next(iter(tool.ToolConverter().convert(revision,context())))
        self.assertEqual("command_revision",row.payload["kind"]);self.assertEqual(current.id,row.group_key);self.assertEqual([current.id],row.payload["revision_of"])
class VulnerabilityTests(unittest.TestCase):
    def test_cve_row_keeps_scores_and_is_not_applicability(self):
        row=next(iter(vulnerability.VulnerabilityConverter().convert(cve_record(),context())))
        payload=row.payload
        self.assertEqual("vulnerabilities/vulnerabilities.jsonl",row.path)
        self.assertEqual(["4.0","3.1","2.0"],[item["version"] for item in payload["cvss"]])
        self.assertEqual({"score":0.91,"basis":"cve","cve_ids":["CVE-2024-1234"]},payload["epss"])
        self.assertIs(True,payload["kev"]);self.assertEqual(["CWE-78"],payload["cwe"]);self.assertEqual(["CVE-2024-1234"],payload["cve"])
        self.assertEqual("2024-03-01",payload["published"]);self.assertEqual(["acme:widget"],payload["products"])
        self.assertEqual({"status":"not_assessed","basis":"published_record","proof_of_applicability":False,"note":vulnerability.APPLICABILITY_NOTE},payload["applicability"])
        self.assertEqual("CVE-2024-1234",row.group_key)
    def test_finding_applicability_comes_from_the_assessment(self):
        converter=vulnerability.VulnerabilityConverter()
        expected={"confirmed":"confirmed","suspected":"suspected","observed":"observed_unverified","false_positive":"not_affected","inconclusive":"inconclusive","not_tested":"not_tested","informational":"informational",None:"not_assessed"}
        for assessment,status in expected.items():
            payload=next(iter(converter.convert(finding_record(assessment=assessment),context()))).payload
            self.assertEqual(status,payload["applicability"]["status"])
            self.assertEqual(status=="confirmed",payload["applicability"]["proof_of_applicability"])
            self.assertEqual(["CVE-2024-1234"],payload["applicability"]["cve"])
        payload=next(iter(converter.convert(finding_record(),context()))).payload
        self.assertEqual([TARGET],payload["applicability"]["affected_targets"])
        self.assertEqual([{"cve":"CVE-2024-1234","epss":0.91,"kev":True,"cvss_version":"3.1"}],payload["cve_context"])
        self.assertEqual(["T1190"],payload["attack"]);self.assertEqual(["initial-access"],payload["tactics"]);self.assertEqual(["A03:2021"],payload["owasp"])
        self.assertEqual("The fake widget runs shell input.",payload["description"]);self.assertEqual("Update the widget to 2.0.",payload["remediation"])
    def test_a_confirmed_finding_does_not_change_the_cve_record(self):
        converter=vulnerability.VulnerabilityConverter()
        rows=run(converter,[finding_record(),cve_record()])
        cve=[row.payload for row in rows if row.payload["kind"]=="cve"][0]
        self.assertEqual("not_assessed",cve["applicability"]["status"]);self.assertFalse(cve["applicability"]["proof_of_applicability"])
    def test_templates_and_techniques(self):
        converter=vulnerability.VulnerabilityConverter()
        template=next(iter(converter.convert(finding_template_record(),context()))).payload
        self.assertEqual("generic_template",template["applicability"]["basis"]);self.assertEqual(["CWE-693"],template["cwe"])
        technique=next(iter(converter.convert(attack_record(),context()))).payload
        self.assertEqual("not_applicable",technique["applicability"]["status"]);self.assertEqual(["T1190"],technique["attack"]);self.assertEqual(["initial-access"],technique["tactics"])
    def test_cve_selection_filters(self):
        records=[cve_record("CVE-2024-1234","2024-03-01","acme:widget"),cve_record("CVE-2023-0001","2023-05-01","other:thing"),cve_record("CVE-2025-0002","2025-01-01","acme:gadget")]
        def chosen(**options):return [row.payload["cve"][0] for row in run(vulnerability.VulnerabilityConverter(),records,context(**options))]
        self.assertEqual(["CVE-2024-1234","CVE-2023-0001","CVE-2025-0002"],chosen())
        self.assertEqual(["CVE-2023-0001"],chosen(cve_scope="selected",cve_ids=["cve-2023-0001"]))
        self.assertEqual(["CVE-2025-0002"],chosen(cve_scope="referenced",referenced_cve_ids=["CVE-2025-0002"]))
        self.assertEqual(["CVE-2024-1234","CVE-2025-0002"],chosen(cve_products=["ACME"]))
        self.assertEqual(["CVE-2024-1234"],chosen(cve_published_from="2024-01-01",cve_published_to="2024-12-31"))
        self.assertEqual([],chosen(cve_scope="selected"))
        with self.assertRaises(ValueError):chosen(cve_scope="everything")
        converter=vulnerability.VulnerabilityConverter()
        run(converter,records+[finding_record()],context(cve_scope="selected",cve_ids=["CVE-2023-0001"]))
        self.assertEqual({"license":0,"filter":2},converter.skipped)
    def test_unlicensed_records_are_skipped(self):
        converter=vulnerability.VulnerabilityConverter()
        self.assertEqual([],run(converter,[cve_record(licenses=["fake-unknown"]),cve_record(licenses=[])]))
        self.assertEqual([],run(converter,[cve_record()],context(excluded_licenses=["nvd-terms"])))
        self.assertEqual(3,converter.skipped["license"])
    def test_full_corpus_streams_lazily_with_cancel_checks(self):
        produced=[0];reports=[]
        def corpus():
            for number in range(1200):
                produced[0]+=1
                yield cve_record("CVE-2020-%04d"%(number+1),"2020-01-01")
        export=contracts.ExportContext(export_id="fake",progress=lambda stage,done,total:reports.append((stage,done,total)))
        stream=vulnerability.VulnerabilityConverter().stream(corpus(),export)
        first=next(stream)
        self.assertEqual(1,produced[0]);self.assertEqual("CVE-2020-0001",first.payload["cve"][0])
        rest=list(stream)
        self.assertEqual(1199,len(rest));self.assertEqual(("convert",1200,1200),reports[-1]);self.assertIn(("convert",500,None),reports)
        cancelled=contracts.ExportContext(export_id="fake")
        stream=vulnerability.VulnerabilityConverter().stream(corpus(),cancelled,batch_size=10)
        for _ in range(5):next(stream)
        cancelled.cancel()
        with self.assertRaises(contracts.ExportCancelled):list(stream)
        locked=contracts.ExportContext(export_id="fake",is_locked=lambda:True)
        with self.assertRaises(contracts.ExportLocked):list(vulnerability.VulnerabilityConverter().stream(corpus(),locked))
    def test_parquet_only_when_requested_and_available(self):
        def formats(available,**options):
            with mock.patch.object(profiles,"optional_format_available",return_value=available):return [row.file_format for row in run(vulnerability.VulnerabilityConverter(),[cve_record()],context(**options))]
        self.assertEqual(["jsonl"],formats(True))
        self.assertEqual(["jsonl"],formats(False,optional_formats=["parquet"]))
        self.assertEqual(["jsonl","parquet"],formats(True,optional_formats={"vulnerability":["parquet"]}))
        with mock.patch.object(profiles,"optional_format_available",return_value=True):
            flat=[row for row in run(vulnerability.VulnerabilityConverter(),[cve_record()],context(optional_formats=["parquet"])) if row.file_format=="parquet"][0]
        self.assertEqual("vulnerabilities/vulnerabilities.parquet",flat.path)
        self.assertEqual({"id","kind","entity_id","title","severity","cvss_version","cvss_vector","cvss_score","epss","kev","cve","cwe","attack","published","applicability","licenses"},set(flat.payload))
        self.assertEqual("4.0",flat.payload["cvss_version"]);self.assertEqual("not_assessed",flat.payload["applicability"])
class EvidenceTests(unittest.TestCase):
    def test_every_evidence_state_is_kept_with_its_label(self):
        for state in models.EVIDENCE_STATES:
            payload=next(iter(evidence.EvidenceConverter().convert(evidence_record(assessment=state),context()))).payload
            self.assertEqual(state,payload["assessment"]);self.assertEqual(models.EVIDENCE_STATE_LABELS[state],payload["assessment_label"]);self.assertEqual("record",payload["assessment_basis"])
        self.assertEqual(7,len(models.EVIDENCE_STATES))
    def test_severity_is_separate_from_confidence(self):
        payload=next(iter(evidence.EvidenceConverter().convert(finding_record(severity="critical",confidence="low"),context()))).payload
        self.assertEqual("critical",payload["severity"]);self.assertEqual("low",payload["confidence"])
        payload=next(iter(evidence.EvidenceConverter().convert(finding_record(severity="info",confidence="high"),context()))).payload
        self.assertEqual("info",payload["severity"]);self.assertEqual("high",payload["confidence"])
        payload=next(iter(evidence.EvidenceConverter().convert(finding_record(severity="high",confidence=None),context()))).payload
        self.assertEqual("high",payload["severity"]);self.assertNotIn("confidence",payload)
    def test_assessment_fallbacks_never_invent_confirmation(self):
        converter=evidence.EvidenceConverter()
        captured=next(iter(converter.convert(evidence_record(observations=[]),context()))).payload
        self.assertEqual(("observed","captured_evidence"),(captured["assessment"],captured["assessment_basis"]))
        from_observations=next(iter(converter.convert(evidence_record(observations=[models.observation("line","a",state="observed"),models.observation("line","b",state="suspected")]),context()))).payload
        self.assertEqual(("suspected","observations"),(from_observations["assessment"],from_observations["assessment_basis"]))
        finding=next(iter(converter.convert(finding_record(assessment=None,observations=[]),context()))).payload
        self.assertEqual(("inconclusive","not_stated"),(finding["assessment"],finding["assessment_basis"]))
        scan=next(iter(converter.convert(observation_record(),context()))).payload
        self.assertEqual("observed",scan["assessment"]);self.assertEqual([TARGET],scan["targets"])
    def test_evidence_fields(self):
        row=next(iter(evidence.EvidenceConverter().convert(evidence_record(),context())))
        payload=row.payload
        self.assertEqual("evidence/evidence.jsonl",row.path);self.assertEqual(finding_record().id,row.group_key)
        self.assertEqual("curl -s http://{Host}/status",payload["command"]);self.assertEqual(["{Host}"],payload["parameters"]);self.assertEqual(0,payload["exit_code"]);self.assertEqual(2,payload["redacted"])
        self.assertEqual(["Status page"],payload["captions"]);self.assertEqual([finding_record().id],payload["evidence_for"])
        self.assertEqual("HTTP/1.1 200 OK\nServer: fake",payload["content"]);self.assertEqual("2026-01-02T10:00:00",payload["observed_at"])
        self.assertEqual([{"kind":"output_line","text":"HTTP/1.1 200 OK","state":"observed","state_label":"Observed"}],payload["observations"])
    def test_real_values_in_commands_are_withheld_and_long_output_is_cut(self):
        payload=next(iter(evidence.EvidenceConverter().convert(evidence_record(command="curl http://10.10.10.5/"),context(evidence_max_chars=10)))).payload
        self.assertNotIn("command",payload);self.assertEqual(evidence.WITHHELD_COMMAND,payload["command_status"])
        self.assertEqual("HTTP/1.1 2",payload["content"]);self.assertIs(True,payload["content_truncated"])
    def test_finding_interpretation_stays_apart_from_observations(self):
        payload=next(iter(evidence.EvidenceConverter().convert(finding_record(),context()))).payload
        self.assertEqual("Remote code execution is possible.",payload["interpretation"])
        self.assertEqual(["8080/tcp http"],[item["text"] for item in payload["observations"]])
        self.assertEqual("The fake widget runs shell input.",payload["summary"]);self.assertNotIn("content",payload)
class MethodologyTests(unittest.TestCase):
    def test_chain_diagram_becomes_a_declarative_workflow(self):
        rows=run(methodology.MethodologyConverter(),[chain_record()])
        workflow=[row for row in rows if row.path.startswith("methodology/workflows/")][0]
        self.assertEqual("json",workflow.file_format);self.assertTrue(workflow.path.endswith(".json"))
        payload=workflow.payload
        self.assertIs(True,payload["declarative"]);self.assertIs(False,payload["executable"]);self.assertEqual("graph",payload["structure"])
        self.assertEqual("Scan a host and sort the ports.",payload["description"])
        command=[step for step in payload["steps"] if step["type"]=="command"][0]
        self.assertEqual(["nmap"],command["tools"]);self.assertEqual(["{IPv4}"],command["parameters"]);self.assertIn("commands",command["omitted_fields"]);self.assertIs(True,command["executes_at_run_time"])
        self.assertIn({"type":"element_placeholder","name":"{IPv4}"},payload["inputs"])
        decision=[step for step in payload["steps"] if step["type"]=="decision"][0]
        self.assertEqual("web",decision["branches"][0]["name"]);self.assertEqual("regex",decision["branches"][0]["conditions"][0]["op"])
        self.assertTrue(payload["notes"]);self.assertNotIn("comment",[step["type"] for step in payload["steps"]])
        self.assertTrue(all(step["type"]!="start" or step["id"] in payload["entry_steps"] for step in payload["steps"]))
        self.assertNotIn("nmap -Pn",json.dumps(payload))
        index=[row for row in rows if row.path=="methodology/index.json"][0]
        self.assertEqual([workflow.path],index.payload["workflows"][0]["files"]);self.assertIs(False,index.payload["executable"])
    def test_no_executable_fields_survive_any_demo(self):
        graphs=[demo["graph"] for demo in flow_demos.DEMOS]+[script_graph()]
        for position,graph in enumerate(graphs):
            payload=next(iter(methodology.MethodologyConverter().convert(chain_record(copy.deepcopy(graph),natural_key=str(position)),context()))).payload
            found=set(keys_in(payload))&FORBIDDEN_KEYS
            self.assertEqual(set(),found,position)
            text=json.dumps(payload)
            for banned in ("os.system","fake-danger","Bearer","10.10.10.5","45.33.32.156","${summary}"):self.assertNotIn(banned,text)
        payload=next(iter(methodology.MethodologyConverter().convert(chain_record(script_graph()),context()))).payload
        script=[step for step in payload["steps"] if step["type"]=="script"][0]
        self.assertEqual("omitted",script["executable_content"]);self.assertEqual("python",script["settings"]["language"]);self.assertIn("code",script["omitted_fields"])
        http=[step for step in payload["steps"] if step["type"]=="http"][0]
        self.assertEqual({"method":"GET","timeout":5,"var":"response"},http["settings"]);self.assertEqual(["body","headers","url"],http["omitted_fields"])
        update=[step for step in payload["steps"] if step["type"]=="target_update"][0]
        self.assertNotIn("value",update["settings"]);self.assertEqual("WebServer",update["settings"]["key"])
    def test_linear_chain_points_at_its_commands(self):
        record=chain_record(natural_key="5",attributes={"steps":[{"command_id":4,"command_src":"Commands","position":1},{"command_id":2,"command_src":"CommandsNotes","position":0}]})
        payload=next(iter(methodology.MethodologyConverter().convert(record,context()))).payload
        self.assertEqual("linear",payload["structure"])
        self.assertEqual([models.stable_id("command","db:CommandsNotes","2"),models.stable_id("command","db:Commands","4")],[step["uses_command"] for step in payload["steps"]])
        self.assertEqual([{"port":"out","to":"s2"}],payload["steps"][0]["next"])
        related=chain_record(natural_key="6",attributes={},relationships=[models.relationship("uses_command",command_record().id,position=0)])
        payload=next(iter(methodology.MethodologyConverter().convert(related,context()))).payload
        self.assertEqual([command_record().id],[step["uses_command"] for step in payload["steps"]])
        self.assertEqual([],list(methodology.MethodologyConverter().convert(chain_record(natural_key="7",attributes={}),context())))
        adapter_shaped=chain_record(natural_key="8",attributes={"steps":[{"position":0,"command_id":4,"src":"Commands","command_src":"Commands"}],"graph":{"nodes":[],"edges":[]},"node_count":0,"edge_count":0})
        payload=next(iter(methodology.MethodologyConverter().convert(adapter_shaped,context()))).payload
        self.assertEqual("linear",payload["structure"]);self.assertEqual([models.stable_id("command","db:Commands","4")],[step["uses_command"] for step in payload["steps"]])
    def test_notes_and_templates(self):
        payload=next(iter(methodology.MethodologyConverter().convert(note_record(),context()))).payload
        self.assertEqual("procedure",payload["structure"])
        self.assertEqual([("Recon","Scan {IPv4} with nmap"),("Recon","Enumerate SMB shares")],[(step["phase"],step["instruction"]) for step in payload["steps"]])
        self.assertEqual([{"type":"element_placeholder","name":"{IPv4}"}],payload["inputs"])
        self.assertEqual([],list(methodology.MethodologyConverter().convert(note_record(content="<p>Just text.</p>",natural_key="9"),context())))
        outline=next(iter(methodology.MethodologyConverter().convert(template_record(),context()))).payload
        self.assertEqual("report_outline",outline["structure"]);self.assertEqual(["Executive summary","Scope"],[step["instruction"] for step in outline["steps"]]);self.assertEqual("OWASP testing guide",outline["methodology"])
    def test_yaml_only_when_requested_and_available(self):
        def formats(available,**options):
            with mock.patch.object(profiles,"optional_format_available",return_value=available):return [row.file_format for row in methodology.MethodologyConverter().convert(chain_record(),context(**options))]
        self.assertEqual(["json"],formats(True))
        self.assertEqual(["json"],formats(False,optional_formats=["yaml"]))
        self.assertEqual(["json","yaml"],formats(True,optional_formats=["yaml"]))
        with mock.patch.object(profiles,"optional_format_available",return_value=True):
            rows=run(methodology.MethodologyConverter(),[chain_record()],context(optional_formats=["yaml"]))
        yaml_row=[row for row in rows if row.file_format=="yaml"][0]
        self.assertTrue(yaml_row.path.endswith(".yaml"));self.assertEqual(rows[0].payload,yaml_row.payload)
        self.assertEqual(2,len(rows[-1].payload["workflows"][0]["files"]))
class ReportingTests(unittest.TestCase):
    def test_finding_write_up(self):
        row=next(iter(reporting.ReportingConverter().convert(finding_record(),context())))
        payload=row.payload
        self.assertEqual("reporting/findings.jsonl",row.path);self.assertEqual(models.stable_id("report","db:Reports","rpt1"),row.group_key)
        self.assertEqual({"description":"The fake widget runs **shell** input.","impact":"Full control of the host.","remediation":"Update the widget to 2.0."},payload["write_up"])
        self.assertEqual("Update the widget to 2.0.",payload["remediation_language"])
        self.assertEqual(["CWE-78"],payload["cwe"]);self.assertEqual("open",payload["status"]);self.assertEqual(1,payload["position"])
        template=next(iter(reporting.ReportingConverter().convert(finding_template_record(),context()))).payload
        self.assertEqual({"description":"Headers are not set.","remediation":"Set the headers."},template["write_up"]);self.assertNotIn("report",template)
    def test_report_document_assembles_sections_and_findings(self):
        records=[section_record("s2","Scope","<p>Only the fake host.</p>",1),finding_record(),section_record("s3","Hidden","<p>Draft.</p>",2,hidden=True),report_record(),section_record("s1","Summary","<h2>Overview</h2><ul><li>One issue</li></ul>",0)]
        rows=run(reporting.ReportingConverter(),records)
        sections=[row.payload for row in rows if row.path=="reporting/sections.jsonl"]
        self.assertEqual(["Scope","Summary"],[item["title"] for item in sections])
        self.assertEqual("## Overview\n- One issue",sections[1]["content"]);self.assertEqual("summary",sections[1]["section_kind"])
        documents=[row for row in rows if row.file_format=="md"]
        self.assertEqual(1,len(documents))
        report=report_record()
        self.assertEqual("reporting/reports/report-"+report.id.split(":")[1]+".md",documents[0].path)
        text=documents[0].payload
        self.assertLess(text.index("## Summary"),text.index("## Scope"));self.assertNotIn("Hidden",text);self.assertIn("- Command injection in widget (high)",text)
        self.assertIn("- Methodology: OWASP testing guide",text);self.assertIn("- Report type: web",text)
        self.assertEqual(4,len(documents[0].record_ids))
    def test_template_sections_are_patterns(self):
        rows=run(reporting.ReportingConverter(),[template_record()])
        sections=[row.payload for row in rows if row.path=="reporting/sections.jsonl"]
        self.assertEqual(["template_section","template_section"],[item["kind"] for item in sections])
        self.assertEqual("Summarise the risk.",sections[0]["content"])
        self.assertEqual(len({item["id"] for item in sections}),2)
        self.assertTrue(all(models.is_record_id(item["id"]) for item in sections))
        document=[row for row in rows if row.file_format=="md"][0].payload
        self.assertTrue(document.startswith("# Web application test\n"));self.assertIn("## Executive summary",document)
class TechnicalTests(unittest.TestCase):
    def test_placeholders(self):
        self.assertEqual(["{Ports}","{IPv4}"],technical.placeholders("nmap -p {Ports} {IPv4} ${HOME} {a,b} {2,3} {IPv4} {\"x\":1} {123}"))
    def test_html_to_markdown_strips_executable_markup(self):
        text=technical.html_to_markdown("<h1>T</h1><script>alert(1)</script><p>a <code>b</code></p><pre>x\ny</pre><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table><iframe src=x>bad</iframe>")
        self.assertEqual("# T\na `b`\n```\nx\ny\n```\n| A | B |\n| --- | --- |\n| 1 | 2 |",text)
    def test_real_values(self):
        self.assertEqual(["ipv4"],technical.real_values("ping 10.1.2.3"))
        self.assertEqual([],technical.real_values("ping 127.0.0.1 0.0.0.0 203.0.113.9 {IPv4} 1.2.3"))
        self.assertEqual(["email"],technical.real_values("mail fake@corp-fake.io"))
        self.assertEqual([],technical.real_values("mail user@example.com"))
if __name__=="__main__":unittest.main()
