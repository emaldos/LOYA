import dataclasses,json,logging,os,re,sys,time,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services.ai_futures import contracts,models
from Cores.Services.ai_futures.processors import classify,common,pipeline,provenance,pseudonym,restricted,sanitize,secrets
KEY=b"fake-test-pseudonym-key-0001"
OTHER_KEY=b"fake-test-pseudonym-key-0002"
LOOT_SECRET="LootFakeSecret77"
TARGET_IP="10.66.77.88"
TARGET_HOST="fakeclient-dc01.example-corp.net"
TARGET_NAME="fakeclient-web01"
PROFILE_NAME="Fake Client Ltd"
RESTRICTED=restricted.RestrictedValues(loot=[LOOT_SECRET,"lootuser_fake"],target_values=[TARGET_IP,TARGET_HOST,"admin","80"],target_names=[TARGET_NAME],profile_names=[PROFILE_NAME])
SELECTED=("db:Notes","db:CommandsNotes","db:ReportEvidence","dir:Attachments","db:FindingLibrary","db:NotesHistory","cveindex:cve","db:QuicSpace")
PRIVATE_KEY="-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAAAMwAAAAtzc2gtZWQy\nTESTFAKEexampleKEYmaterialONLYforUNITtestsAAAAAAAAAAAAAAAAAAAAAAAAAAAA\n-----END OPENSSH PRIVATE KEY-----"
TEXT_SECRETS={
    "Password: TextFakePw_test1":"TextFakePw_test1",
    "hydra -l admin -p HydraFake_test2 ssh://{IPv4}":"HydraFake_test2",
    "curl -u bob:CurlFake_test3 https://h.example/":"CurlFake_test3",
    "mysql://dbuser:ConnFake_test4@db.example/app":"ConnFake_test4",
    "export AWS_SECRET_ACCESS_KEY=AwsFakeSecret_test5":"AwsFakeSecret_test5",
    "Authorization: Bearer BearerFake_test6":"BearerFake_test6",
    "clone with ghp_testFAKEabcdefghijklmnopqrstuvwxyz0123 now":"ghp_testFAKEabcdefghijklmnopqrstuvwxyz0123",
    "key sk-ant-test-fake-0123456789abcdefghij here":"sk-ant-test-fake-0123456789abcdefghij",
    "id AKIATESTFAKE00000000 used":"AKIATESTFAKE00000000",
    "Administrator:500:aad3b435b51404eeaad3b435b51404ee:8846f7eaee8fb117ad06bdd830b7586c:::":"8846f7eaee8fb117ad06bdd830b7586c",
    "got $krb5tgs$23$*svc_sql$CORP.EXAMPLE.COM$MSSQLSvc/db01.example.com*$"+"1"*32+"$"+"2"*64+" back":"$krb5tgs$23$",
    "session eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJmYWtlLXRlc3QifQ.ZmFrZS10ZXN0LXNpZ25hdHVyZQ cookie":"eyJzdWIiOiJmYWtlLXRlc3QifQ",
    "NTLM hash: 31d6cfe0d16ae931b73c59d7e0c089c0":"31d6cfe0d16ae931b73c59d7e0c089c0",
    "redis://:RedisFake_test7@cache.example:6379":"RedisFake_test7",
    "Server=db;User Id=sa;Password=OdbcFake_test8;":"OdbcFake_test8",
    "client_secret = ClientFake_test9":"ClientFake_test9",
    "admin password: \"Quoted Fake test10\"":"Quoted Fake test10",
    "the key file\n"+PRIVATE_KEY:"TESTFAKEexampleKEYmaterial",
}
def context(**overrides):
    values=dict(export_id="export-test",dataset_key="dataset-test",source_keys=SELECTED,include_review=True,pseudonym_key=KEY)
    values.update(overrides)
    return contracts.ExportContext(**values)
def make(content="",content_format="text",record_type="note",key="db:Notes",natural_key="1",title="A note",fields=None,**extra):
    source=models.source_info(key,natural_key,fields if fields is not None else {"title":title,"content":content},adapter="tests.fake_adapter:FakeAdapter",url=extra.pop("url",None))
    return models.Record(id=models.stable_id(record_type,key,natural_key),record_type=record_type,title=title,content=content,content_format=content_format,source=source,**extra).finalized()
def dumped(value):
    if isinstance(value,models.Record):value=value.to_dict()
    return json.dumps(value,ensure_ascii=False)
def secret_filter():return secrets.SecretFilter(RESTRICTED)
class Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG);self.lines=[]
    def emit(self,record):self.lines.append(record.getMessage())
class ReasonCheck:
    def assertCleanReasons(self,reasons,secret_values=()):
        for reason in reasons:
            self.assertRegex(reason,contracts.REASON_CODE_PATTERN)
            for value in secret_values:self.assertNotIn(value.lower(),reason.lower())
class ClassifierTests(unittest.TestCase):
    def setUp(self):self.classifier=classify.SourceClassifier()
    def test_target_loot_is_rejected_outright(self):
        result=self.classifier.process(make("anything",record_type="note",key="db:TargetLoot"),context())
        self.assertEqual(contracts.REJECT,result.decision);self.assertIn("target_loot_source",result.reasons)
        self.assertEqual(models.REVIEW_REJECTED,result.record.review_status)
    def test_target_stores_are_rejected(self):
        for key in ("doc:Targets.json","doc:Profiles/abc/Targets.json","doc:profiles.json"):
            result=self.classifier.process(make("x",key=key),context(source_keys=(key,)))
            self.assertEqual(contracts.REJECT,result.decision,key);self.assertIn("target_store_source",result.reasons,key)
        self.assertEqual(contracts.REJECT,self.classifier.process(make("x",key="db:ReportTargets"),context(source_keys=("db:ReportTargets",))).decision)
    def test_unregistered_and_excluded_sources(self):
        self.assertIn("source_unregistered",self.classifier.process(make("x",key="db:BrandNewTable"),context()).reasons)
        self.assertIn("source_excluded",self.classifier.process(make("x",key="db:Secrets"),context()).reasons)
        self.assertIn("relationship_only_source",self.classifier.process(make("x",key="db:NoteTargets"),context(source_keys=("db:NoteTargets",))).reasons)
    def test_review_sources_need_explicit_inclusion(self):
        record=make("old text",record_type="note_revision",key="db:NotesHistory")
        self.assertIn("review_source_not_included",self.classifier.process(record,context(include_review=False)).reasons)
        result=self.classifier.process(record,context())
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertIn("review_source",result.reasons)
    def test_selection_and_record_types(self):
        self.assertIn("source_not_selected",self.classifier.process(make("x"),context(source_keys=())).reasons)
        self.assertIn("record_type_not_allowed",self.classifier.process(make("x",record_type="finding"),context()).reasons)
        drafted=make("x",record_type="generated_example")
        drafted=dataclasses.replace(drafted,source=dict(drafted.source,origin=models.ORIGIN_AI_DRAFT))
        result=self.classifier.process(drafted,context())
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertIn("ai_draft",result.reasons)
    def test_approved_status_from_an_adapter_is_reset(self):
        record=dataclasses.replace(make("x"),review_status=models.REVIEW_APPROVED)
        result=self.classifier.process(record,context())
        self.assertEqual(models.REVIEW_PENDING,result.record.review_status);self.assertIn("review_status_reset",result.reasons)
    def test_empty_records_are_quarantined(self):
        result=self.classifier.process(make("",title=""),context())
        self.assertEqual(contracts.QUARANTINE,result.decision);self.assertEqual(models.REVIEW_QUARANTINED,result.record.review_status);self.assertIn("empty_record",result.reasons)
class SecretFilterTests(unittest.TestCase,ReasonCheck):
    def test_text_secrets_are_masked(self):
        for text,secret in TEXT_SECRETS.items():
            result=secret_filter().process(make(text),context())
            self.assertNotIn(secret,dumped(result.record),text)
            self.assertIn(common.MARKER,result.record.content,text)
            self.assertCleanReasons(result.reasons,[secret])
    def test_placeholders_and_generic_text_survive(self):
        for text in ("sshpass -p {Password} ssh {User}@{IPv4}","nmap -p 1-1000 -sV {IPv4}","mysql -u root -p","Hash type: NTLM","Password: [REDACTED]","password=$PASSWORD","export TOKEN=<token>","The admin password policy is weak."):
            result=secret_filter().process(make(text),context())
            self.assertEqual(text,result.record.content,text);self.assertEqual(contracts.ACCEPT,result.decision,text)
    def test_flattened_redactions_are_honored(self):
        result=secret_filter().process(make("a [redacted] b [hidden] c **[REDACTED]** d ████ e x********"),context())
        self.assertEqual("a [REDACTED] b [REDACTED] c [REDACTED] d [REDACTED] e [REDACTED]",result.record.content)
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertIn("normalized_redaction",result.reasons)
    def test_structured_and_nested_fields(self):
        record=make("plain body",title="Login password: TitleFake_test34",url="https://u:SourceUrlFake_test35@example.com/",tags=["password=TagFake_test31"],category_path=["Creds","token: CatFake_test32"],interpretation="apikey=InterpFake_test33",references=[models.reference("url","https://example.com/doc",url="https://user:RefFake_test29@example.com/x")],relationships=[models.relationship("links_to",models.stable_id("note","db:Notes","2"),caption="secret: RelFake_test30")],observations=[models.observation("service","login with password=ObsFake_test27",cookie="ObsCookieFake_test28")],attributes={"password":"AttrPassFake_test22","nested":{"api_key":"NestedKeyFake_test23","items":[{"token":"ListTokenFake_test24"},{"note":"pass=ListNoteFake_test25"}]},"pin":4821,"command":"psexec.py corp/admin:PsexecFake_test26@dc01","noise_level":"normal","priority":3})
        result=secret_filter().process(record,context())
        text=dumped(result.record)
        for secret in ("TitleFake_test34","SourceUrlFake_test35","TagFake_test31","CatFake_test32","InterpFake_test33","RefFake_test29","RelFake_test30","ObsFake_test27","ObsCookieFake_test28","AttrPassFake_test22","NestedKeyFake_test23","ListTokenFake_test24","ListNoteFake_test25","4821","PsexecFake_test26"):self.assertNotIn(secret,text,secret)
        self.assertEqual("normal",result.record.attributes["noise_level"]);self.assertEqual(3,result.record.attributes["priority"])
        self.assertEqual([],models.validate_record(result.record))
    def test_nested_json_content_stays_valid_json(self):
        content=json.dumps({"config":{"db":"postgres://app:JsonFakePw_test@db.example/x","users":[{"name":"svc","password":"JsonListFake_test"}],"note":"Authorization: Bearer JsonBearerFake_test"},"port":5432})
        result=secret_filter().process(make(content,content_format="json"),context())
        data=json.loads(result.record.content)
        self.assertEqual("svc",data["config"]["users"][0]["name"]);self.assertEqual(5432,data["port"])
        for secret in ("JsonFakePw_test","JsonListFake_test","JsonBearerFake_test"):self.assertNotIn(secret,result.record.content)
    def test_markdown_and_code_blocks(self):
        content="# Heading\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```bash\nsshpass -p FenceFake_test10 ssh {User}@{IPv4}\n```\n\nSee [[Other note]] and `token=InlineFake_test11`."
        result=secret_filter().process(make(content,content_format="markdown"),context())
        self.assertNotIn("FenceFake_test10",result.record.content);self.assertNotIn("InlineFake_test11",result.record.content)
        for kept in ("# Heading","| a | b |","```bash","{User}@{IPv4}","[[Other note]]"):self.assertIn(kept,result.record.content)
    def test_html_callouts_masked_blocks_attributes_and_comments(self):
        content='<h2>Creds</h2><p><b>Password:</b> HtmlFake_test12</p><div class="note-callout" data-callout="credential"><p>User: bob</p><p>Secret: CalloutFake_test13</p><div><p>nested CalloutNested_test14</p></div></div><p>After <span class="note-secret">SpanFake_test15</span> and <span class="rpt-redact">RedactFake_test16</span></p><a href="https://u:AttrFake_test17@h.example/">link</a><!-- token=CommentFake_test18 --><p>p&#97;ssword=EntityFake_test19</p><p>tail</p>'
        result=secret_filter().process(make(content,content_format="html"),context())
        for secret in ("HtmlFake_test12","CalloutFake_test13","CalloutNested_test14","SpanFake_test15","RedactFake_test16","AttrFake_test17","CommentFake_test18","EntityFake_test19","bob"):self.assertNotIn(secret,result.record.content,secret)
        self.assertIn('<div class="note-callout" data-callout="credential"><p>[REDACTED]</p></div><p>After',result.record.content)
        self.assertIn("<h2>Creds</h2>",result.record.content);self.assertIn("<p>tail</p>",result.record.content)
        self.assertTrue({"removed_credential_callout","removed_masked_block","removed_password"}<=set(result.reasons))
    def test_a_second_pass_changes_nothing(self):
        for content,content_format in (("\n".join(TEXT_SECRETS),"text"),('<div class="note-callout" data-callout="credential"><p>Secret: AgainFake_test1</p></div><p><span class="note-secret">AgainSpan_test2</span> Password: AgainPw_test3</p>',"html")):
            first=secret_filter().process(make(content,content_format=content_format),context())
            second=secret_filter().process(first.record,context())
            self.assertEqual(first.record.content,second.record.content);self.assertEqual((),second.reasons)
        self.assertEqual("Use -p to pick a port",secret_filter().process(make("Use -p to pick a port"),context()).record.content)
    def test_command_cards_are_decoded_and_cleaned(self):
        from Cores.Services import targets_service
        token=targets_service._encode_cmd_token({"command":"hydra -l admin -p CardFake_test20 ftp://{IPv4}","title":"Brute"})
        content='<p>Run</p><a href="cmd:edit:'+token+'"><img src="cmdcard:'+token+'" width="320" height="90" /></a>'
        result=secret_filter().process(make(content,content_format="html"),context())
        found=re.findall(r'cmdcard:([A-Za-z0-9_-]+)',result.record.content)
        self.assertTrue(found)
        command=targets_service._decode_cmd_token(found[0])["command"]
        self.assertNotIn("CardFake_test20",command);self.assertIn("{IPv4}",command);self.assertIn(common.MARKER,command)
    def test_attachment_text_and_file_names(self):
        result=secret_filter().process(make("admin password: AttachFake_test21\n"+PRIVATE_KEY,record_type="attachment_derivative",key="dir:Attachments",title="creds.txt"),context())
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertNotIn("AttachFake_test21",result.record.content);self.assertNotIn("TESTFAKEexampleKEYmaterial",result.record.content)
        for name in ("id_rsa","backup.kdbx",".env.production",".env","server.pem","ntds.dit"):
            rejected=secret_filter().process(make("text",record_type="attachment_derivative",key="dir:Attachments",title=name),context())
            self.assertEqual(contracts.REJECT,rejected.decision,name);self.assertIn("sensitive_file",rejected.reasons,name)
        named=secret_filter().process(make("x",record_type="attachment_derivative",key="dir:Attachments",title="password=FileNameFake_test22.txt"),context())
        self.assertNotIn("FileNameFake_test22",named.record.title)
    def test_uncertain_tokens_are_masked_and_quarantined(self):
        result=secret_filter().process(make("blob Zk3qP9vX2mL7tR4wY8nB1cD6fG0hJ5sA end"),context())
        self.assertEqual(contracts.QUARANTINE,result.decision);self.assertIn("possible_secret",result.reasons)
        self.assertNotIn("Zk3qP9vX2mL7tR4wY8nB1cD6fG0hJ5sA",result.record.content);self.assertEqual(models.REVIEW_QUARANTINED,result.record.review_status)
        for text in ("see /usr/share/wordlists/SecLists/Discovery/Web-Content/raft-large-words.txt","id 123e4567-e89b-12d3-a456-426614174000","CVE-2024-12345 affects Apache HTTP Server 2.4.49"):
            self.assertEqual(contracts.ACCEPT,secret_filter().process(make(text),context()).decision,text)
    def test_loot_and_target_values_are_rejected(self):
        cases={"reuse "+LOOT_SECRET+" on ssh":"loot_value_present","host "+TARGET_IP+" is up":"target_value_present","visit "+TARGET_HOST.upper():"target_value_present","the "+TARGET_NAME+" box":"target_name_present","engagement for "+PROFILE_NAME:"profile_name_present"}
        for text,reason in cases.items():
            result=secret_filter().process(make(text),context())
            self.assertEqual(contracts.REJECT,result.decision,text);self.assertIn(reason,result.reasons,text)
            for value in (LOOT_SECRET,TARGET_IP,TARGET_HOST,TARGET_NAME,PROFILE_NAME):self.assertNotIn(value.lower(),dumped(result.record).lower())
            self.assertCleanReasons(result.reasons,[LOOT_SECRET,TARGET_IP,TARGET_HOST,TARGET_NAME,PROFILE_NAME])
        for text in ("log in as admin on port 80","10.66.77.880 is not an address","10.66.77.8 differs"):self.assertEqual(contracts.ACCEPT,secret_filter().process(make(text),context()).decision,text)
    def test_loot_csv_export_is_rejected(self):
        result=secret_filter().process(make('"Target","Kind","Username","Secret","Hash type"\n"x","Password","u","[hidden]",""'),context())
        self.assertEqual(contracts.REJECT,result.decision);self.assertIn("loot_export_content",result.reasons)
    def test_sanitize_text_reports_kinds_not_values(self):
        out=secret_filter().sanitize_text("Password: KindFake_test1 and ghp_testFAKEabcdefghijklmnopqrstuvwxyz0123",context())
        self.assertIsInstance(out,contracts.SanitizedText)
        self.assertNotIn("KindFake_test1",out.text)
        self.assertEqual({"password","token"},{kind for kind,_count in out.removed})
        self.assertNotIn("KindFake",repr(out.removed))
    def test_nothing_secret_reaches_logs(self):
        handler=Capture();root=logging.getLogger();level=root.level
        root.addHandler(handler);root.setLevel(logging.DEBUG)
        try:
            chain=pipeline.ProcessorChain(restricted=RESTRICTED,store=MemoryStore())
            for text in list(TEXT_SECRETS)+["reuse "+LOOT_SECRET]:chain.process(make(text),context())
        finally:
            root.removeHandler(handler);root.setLevel(level)
        joined="\n".join(handler.lines)
        for secret in list(TEXT_SECRETS.values())+[LOOT_SECRET]:self.assertNotIn(secret,joined)
class MemoryStore(contracts.ApprovalStore):
    def __init__(self):self.rows={}
    def status(self,dataset_key,record_id,source_hash):
        row=self.rows.get((dataset_key,record_id))
        return row[1] if row and row[0]==source_hash else models.REVIEW_PENDING
    def decide(self,dataset_key,record_id,source_hash,content_hash,decision):self.rows[(dataset_key,record_id)]=(source_hash,decision)
    def approve_source(self,dataset_key,source_key,records):
        for record in records:self.decide(dataset_key,record.id,record.source["source_hash"],record.content_hash,models.REVIEW_APPROVED)
    def forget(self,dataset_key):self.rows={key:value for key,value in self.rows.items() if key[0]!=dataset_key}
class SanitizerTests(unittest.TestCase):
    def setUp(self):self.sanitizer=sanitize.ContentSanitizer()
    def test_executable_html_is_stripped_and_structure_kept(self):
        content='<h1>Title</h1><script>alert(1)</script><p onclick="steal()">Text <a href="javascript:alert(2)">bad</a> <a href="notelink:abc123">Other</a> [[Linked note]]</p><img src="x" onerror="alert(3)"><iframe src="https://evil.example"></iframe><table><tr><th>A</th></tr><tr><td>1</td></tr></table><pre><code>&lt;script&gt;alert(4)&lt;/script&gt;</code></pre><img src="data:image/png;base64,iVBORw0KGgo"><p style="width:expression(alert(5))">s</p><!-- hidden --><svg onload="alert(6)"></svg>'
        result=self.sanitizer.process(make(content,content_format="html"),context())
        out=result.record.content
        for gone in ("<script>","onclick","javascript:","onerror","<iframe","data:image","expression(","<!--","onload","<svg"):self.assertNotIn(gone,out,gone)
        for kept in ("<h1>Title</h1>","notelink:abc123","[[Linked note]]","<table>","<td>1</td>","<pre><code>&lt;script&gt;alert(4)&lt;/script&gt;</code></pre>"):self.assertIn(kept,out,kept)
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertIn("removed_executable_markup",result.reasons);self.assertIn("removed_embedded_data",result.reasons)
    def test_markdown_code_is_kept_and_prose_markup_stripped(self):
        content="## Payloads\n\n```html\n<script>alert(1)</script>\n```\n\nInline `<img src=x onerror=alert(1)>` example.\n\n<script>alert(2)</script>\n\n[click](javascript:alert(3)) and <javascript:alert(4)>\n\n[ref]: javascript:alert(5)\n\n| h | v |\n|---|---|\n| a | b |"
        result=self.sanitizer.process(make(content,content_format="markdown"),context())
        out=result.record.content
        self.assertIn("```html\n<script>alert(1)</script>\n```",out);self.assertIn("`<img src=x onerror=alert(1)>`",out)
        self.assertNotIn("<script>alert(2)</script>",out);self.assertIn("[click](#)",out);self.assertNotIn("alert(4)",out);self.assertNotIn("alert(5)",out)
        self.assertIn("## Payloads",out);self.assertIn("| a | b |",out)
    def test_control_characters_and_unsafe_urls(self):
        record=make("red \x1b[31mtext\x1b[0m and ‮gnp.exe",title="t\x07itle",references=[models.reference("url","x",url="javascript:alert(1)"),models.reference("url","y",url="https://example.com/ok")])
        result=self.sanitizer.process(record,context())
        self.assertEqual("red text and gnp.exe",result.record.content);self.assertEqual("title",result.record.title)
        self.assertNotIn("url",result.record.references[0]);self.assertEqual("https://example.com/ok",result.record.references[1]["url"])
        self.assertIn("removed_unsafe_url",result.reasons);self.assertIn("removed_control_characters",result.reasons)
    def test_json_strings_are_sanitized(self):
        content=json.dumps({"node":{"label":"<b onmouseover=\"x()\">Scan</b>","kind":"command"}})
        result=self.sanitizer.process(make(content,content_format="json"),context())
        self.assertNotIn("onmouseover",result.record.content);self.assertEqual("command",json.loads(result.record.content)["node"]["kind"])
    def test_sanitize_text_returns_kinds(self):
        out=self.sanitizer.sanitize_text("<script>x</script>ok",context())
        self.assertEqual("ok",out.text);self.assertEqual((("executable_markup",1),),out.removed)
class PseudonymizerTests(unittest.TestCase):
    TEXT="Scan 10.20.30.40 and 10.20.30.40 then 192.0.2.10, 127.0.0.1, 255.255.255.0, 8.8.8.8 and 169.254.169.254. Mail bob@acme-fake.com and help@example.com. Host dc01.fakecorp.local, share \\\\fs01\\data, mac 00:1a:2b:3c:4d:5e, v6 2001:470:1:2::10 and ::1"
    def test_identifiers_become_stable_pseudonyms(self):
        result=pseudonym.Pseudonymizer().process(make(self.TEXT),context())
        out=result.record.content
        for gone in ("10.20.30.40","bob@acme-fake.com","dc01.fakecorp","fs01","00:1a:2b:3c:4d:5e","2001:470:1:2::10"):self.assertNotIn(gone,out,gone)
        for kept in ("192.0.2.10","127.0.0.1","255.255.255.0","8.8.8.8","169.254.169.254","help@example.com","::1",".local"):self.assertIn(kept,out,kept)
        tokens=re.findall(r"ipv4-[0-9a-f]{12}",out)
        self.assertEqual(2,len(tokens));self.assertEqual(tokens[0],tokens[1])
        self.assertTrue({"pseudonymized_ipv4","pseudonymized_email","pseudonymized_host","pseudonymized_mac","pseudonymized_ipv6"}<=set(result.reasons))
    def test_same_key_same_pseudonym_other_key_other_pseudonym(self):
        first=pseudonym.Pseudonymizer().process(make("a 10.20.30.40",natural_key="1"),context()).record.content
        second=pseudonym.Pseudonymizer().process(make("b 10.20.30.40",natural_key="2"),context()).record.content
        other=pseudonym.Pseudonymizer().process(make("a 10.20.30.40",natural_key="1"),context(pseudonym_key=OTHER_KEY)).record.content
        self.assertEqual(first[2:],second[2:]);self.assertNotEqual(first,other)
    def test_idempotent_and_ids_untouched(self):
        record=make(self.TEXT,relationships=[models.relationship("tied_to_target",models.target_entity("p1","t1",KEY))])
        once=pseudonym.Pseudonymizer().process(record,context()).record
        twice=pseudonym.Pseudonymizer().process(once,context()).record
        self.assertEqual(once.content,twice.content);self.assertEqual(record.id,twice.id);self.assertEqual(record.relationships,twice.relationships)
    def test_html_attributes_and_json(self):
        html_result=pseudonym.Pseudonymizer().process(make('<a href="http://10.20.30.40/admin">10.20.30.40</a>',content_format="html"),context()).record.content
        tokens=re.findall(r"ipv4-[0-9a-f]{12}",html_result)
        self.assertEqual(2,len(tokens));self.assertEqual(1,len(set(tokens)));self.assertNotIn("10.20.30.40",html_result)
        json_result=pseudonym.Pseudonymizer().process(make(json.dumps({"hosts":["10.20.30.40"],"port":445}),content_format="json"),context()).record.content
        self.assertNotIn("10.20.30.40",json_result);self.assertEqual(445,json.loads(json_result)["port"])
    def test_no_reverse_mapping_is_kept(self):
        processor=pseudonym.Pseudonymizer()
        processor.process(make(self.TEXT),context())
        self.assertNotIn("10.20.30.40",repr(vars(processor)));self.assertNotIn("acme-fake",repr(vars(processor)))
        self.assertEqual("Pseudonyms()",repr(pseudonym.Pseudonyms(KEY)))
        out=processor.sanitize_text("x 10.20.30.40",context())
        self.assertEqual((("ipv4",1),),out.removed)
    def test_a_missing_key_is_an_error(self):
        with self.assertRaises(ValueError):pseudonym.Pseudonymizer().process(make("10.20.30.40"),context(pseudonym_key=b"short"))
class ProvenanceTests(unittest.TestCase):
    def check(self,record,**overrides):return provenance.ProvenanceCheck(RESTRICTED).process(record,context(**overrides))
    def test_a_clean_record_passes(self):
        result=self.check(make("Use {IPv4} with nmap."))
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertEqual((),result.reasons)
    def test_source_problems_quarantine(self):
        record=make("text")
        cases={"source_hash_missing":dict(record.source,source_hash=""),"source_hash_invalid":dict(record.source,source_hash="md5:abc"),"license_missing":dict(record.source,licenses=[]),"license_unknown":dict(record.source,licenses=["made-up"]),"license_mismatch":dict(record.source,licenses=["mitre-attack"]),"origin_mismatch":dict(record.source,origin="public"),"origin_unknown":dict(record.source,origin="elsewhere"),"natural_key_missing":dict(record.source,natural_key="")}
        for reason,source in cases.items():
            result=self.check(dataclasses.replace(record,source=source))
            self.assertEqual(contracts.QUARANTINE,result.decision,reason);self.assertIn(reason,result.reasons,reason)
        result=self.check(dataclasses.replace(record,id="note:bad"))
        self.assertIn("record_id_invalid",result.reasons)
    def test_rejections(self):
        record=make("text")
        self.assertIn("source_not_readable",self.check(dataclasses.replace(record,source=dict(record.source,key="db:TargetLoot"))).reasons)
        self.assertIn("ai_draft_wrong_type",self.check(dataclasses.replace(record,source=dict(record.source,origin=models.ORIGIN_AI_DRAFT))).reasons)
        self.assertIn("target_value_present",self.check(make("ping "+TARGET_IP)).reasons)
    def test_residual_secrets_and_markup_are_caught(self):
        self.assertIn("residual_secret",self.check(make("Password: ResidualFake_test1")).reasons)
        self.assertIn("residual_secret",self.check(make("x",attributes={"deep":{"list":["token=DeepFake_test2"]}})).reasons)
        result=self.check(make('<p onclick="x()">a</p>',content_format="html"))
        self.assertEqual(contracts.QUARANTINE,result.decision);self.assertIn("executable_markup_left",result.reasons)
class RestrictedValuesTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.dir=self.iso.start();common_db.set_locked(False)
    def tearDown(self):self.iso.stop()
    def write(self,relative,data):
        path=os.path.join(self.dir,relative);os.makedirs(os.path.dirname(path),exist_ok=True)
        with open(path,"w",encoding="utf-8") as handle:json.dump(data,handle)
    def test_values_come_from_the_stores_and_stay_hidden(self):
        self.write("profiles.json",[{"id":"default","name":"Default","active":True},{"id":"p2","name":PROFILE_NAME}])
        self.write("Targets.json",[{"id":"t1","name":TARGET_NAME,"values":{"IPv4":TARGET_IP,"Password":"TargetPwFake_test40"}}])
        self.write(os.path.join("Profiles","p2","Targets.json"),[{"id":"t2","name":"fakeclient-mail","values":{"Domain":"fakeclient-test.example"}}])
        with common_db.connection() as connection:
            common_db.ensure_schema(connection)
            connection.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,created_at,updated_at) VALUES('default','t1','password','svc_fake_user',?,'2026-01-01','2026-01-01')",(LOOT_SECRET,))
            connection.execute("INSERT INTO ReportTargets(report_id,uid,name,snapshot,position) VALUES(1,'u1','fakeclient-api',?,0)",(json.dumps({"values":{"URL":"https://api.fakeclient-test.example/v1"}}),))
            connection.execute("INSERT INTO ReportFindings(report_id,uid,title,data) VALUES(1,'f1','x',?)",(json.dumps({"affected":[{"target_id":"t9","name":"fakeclient-legacy","value":"172.31.99.12"}]}),))
        before=sorted(os.listdir(self.dir))
        values=restricted.RestrictedValues.from_stores()
        self.assertEqual(before,sorted(os.listdir(self.dir)))
        self.assertNotIn(TARGET_IP,repr(values));self.assertNotIn(LOOT_SECRET,repr(values))
        cases={"loot "+LOOT_SECRET:"loot_value_present","user svc_fake_user":"loot_value_present","ip "+TARGET_IP:"target_value_present","pw TargetPwFake_test40":"target_value_present","box "+TARGET_NAME:"target_name_present","mail fakeclient-mail":"target_name_present","dns fakeclient-test.example":"target_value_present","api fakeclient-api":"target_name_present","old 172.31.99.12":"target_value_present","for "+PROFILE_NAME:"profile_name_present"}
        for text,reason in cases.items():self.assertIn(reason,values.reasons(text),text)
        self.assertEqual(set(),values.reasons("Default profile notes about nmap"))
        result=secrets.SecretFilter().process(make("reuse "+LOOT_SECRET),context())
        self.assertEqual(contracts.REJECT,result.decision)
class ChainTests(unittest.TestCase):
    def test_full_chain_leaves_nothing_restricted(self):
        chain=pipeline.ProcessorChain(restricted=RESTRICTED,store=MemoryStore())
        content="<h2>Notes</h2><p>Host 10.20.30.40 password: ChainFake_test1</p><script>alert(1)</script><div class=\"note-callout\" data-callout=\"credential\"><p>ChainCallout_test2</p></div>"
        result=chain.process(make(content,content_format="html"),context())
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertEqual("review",result.stage)
        text=dumped(result.record)
        for gone in ("10.20.30.40","ChainFake_test1","ChainCallout_test2","<script>"):self.assertNotIn(gone,text)
        self.assertEqual(models.REVIEW_PENDING,result.record.review_status);self.assertIn("review.approval_pending",result.reasons)
        self.assertEqual([],models.validate_record(result.record))
        for reason in result.reasons:self.assertRegex(reason.split(".",1)[1],contracts.REASON_CODE_PATTERN)
    def test_every_masked_secret_passes_the_final_check(self):
        chain=pipeline.ProcessorChain(restricted=RESTRICTED,store=MemoryStore())
        for text,secret in TEXT_SECRETS.items():
            result=chain.process(make(text),context())
            self.assertEqual(contracts.ACCEPT,result.decision,text);self.assertEqual("review",result.stage,text);self.assertNotIn(secret,dumped(result.record),text)
    def test_checksums_are_not_secrets(self):
        digest="ab"*32
        record=make("Screenshot of the login page",record_type="evidence_asset",key="db:ReportAssets",title="login.png",attributes={"sha256":digest,"mime":"image/png"})
        result=pipeline.ProcessorChain(restricted=RESTRICTED,store=MemoryStore()).process(record,context(source_keys=("db:ReportAssets",)))
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertEqual(digest,result.record.attributes["sha256"])
    def test_large_and_pathological_input_stays_fast(self):
        many=restricted.RestrictedValues(loot=["LootValue%05dFake"%number for number in range(3000)],target_values=["10.%d.%d.7"%(number%250,number//250) for number in range(3000)])
        chain=pipeline.ProcessorChain(restricted=many,store=MemoryStore())
        start=time.monotonic()
        for text,content_format in (("a-"*2000,"text"),("a_b."*2000,"text"),("<a "*3000,"html"),("password: \""*2000,"text"),("<p>Run <code>nmap -sV {IPv4}</code> then check port 8080 for weak plugins.</p>"*2000,"html")):chain.process(make(text,content_format=content_format),context())
        self.assertLess(time.monotonic()-start,30)
    def test_chain_stops_at_the_first_refusal(self):
        chain=pipeline.ProcessorChain(restricted=RESTRICTED,store=MemoryStore())
        result=chain.process(make("x",key="db:TargetLoot"),context())
        self.assertEqual(contracts.REJECT,result.decision);self.assertEqual("classify",result.stage)
        result=chain.process(make("blob Zk3qP9vX2mL7tR4wY8nB1cD6fG0hJ5sA"),context())
        self.assertEqual(contracts.QUARANTINE,result.decision);self.assertEqual("secrets",result.stage)
    def test_default_processors_follow_the_contract(self):
        names=[processor.name for processor in pipeline.default_processors(RESTRICTED,MemoryStore())]
        self.assertEqual([name for name,_path in contracts.PROCESSORS],names)
        for _name,component in contracts.processor_classes():self.assertTrue(issubclass(component,contracts.Processor))
        for component in (secrets.SecretFilter,sanitize.ContentSanitizer,pseudonym.Pseudonymizer):self.assertTrue(issubclass(component,contracts.Sanitizer))
if __name__=="__main__":unittest.main()
