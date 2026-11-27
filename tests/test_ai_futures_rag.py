import base64,json,os,re,sys,unittest,unicodedata
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
from Cores.Services.ai_futures import contracts,layout,models,profiles,schema_lite
from Cores.Services.ai_futures.converters import markup,rag
KEY=b"fake-test-pseudonym-key-0001"
SECRETS=("Winter2024!","hunter2-fake","S3cr3tToken-fake","fake-cloud-key-0000","p@ss-in-table","alert-me-fake")
def link_token(note_id,name="Other note"):return base64.urlsafe_b64encode(json.dumps({"note_id":note_id,"note_name":name}).encode("utf-8")).decode("ascii").rstrip("=")
def make_record(record_type,natural_key,title,content,content_format="html",source_key="db:Notes",review=models.REVIEW_APPROVED,**fields):
    return models.Record(id=models.stable_id(record_type,source_key,natural_key),record_type=record_type,title=title,content=content,content_format=content_format,source=models.source_info(source_key,natural_key,{"title":title,"content":content}),review_status=review,**fields).finalized()
NOTE_HTML=("<h1>Kerberoasting</h1><p>Request a <b>TGS</b> for every SPN, see <a href=\"notelink:"+link_token(8)+"\">AS-REP roasting</a> and <a href=\"https://attack.mitre.org/techniques/T1558/003/\">ATT&amp;CK</a>.</p>"
    "<h2>Commands</h2><pre><code class=\"language-powershell\">Rubeus.exe kerberoast /outfile:hashes.txt\nGet-DomainUser -SPN | select ```name```</code></pre>"
    "<h2>Ports</h2><table class=\"note-table\"><thead><tr><th>Port</th><th>Service</th></tr></thead><tbody><tr><td>88</td><td>Kerberos | KDC</td></tr><tr><td>389</td><td>LDAP</td></tr></tbody></table>"
    "<div class=\"note-callout\" data-callout=\"credential\"><p><b>User: </b>svc_sql</p><p><b>Secret: </b><span class=\"note-secret\">Winter2024!</span></p></div>"
    "<p>Inline secret <span class=\"note-secret\">hunter2-fake</span> and <span class=\"rpt-redact\">S3cr3tToken-fake</span> and <span data-secret=\"1\">fake-cloud-key-0000</span>.</p>"
    "<table><tr><td>Login</td><td><span class=\"note-secret\">p@ss-in-table</span></td></tr></table>"
    "<script>alert('alert-me-fake')</script><style>p{color:red}</style><iframe src=\"https://evil.example\"></iframe>"
    "<p><img src=\"x\" onerror=\"alert(1)\" alt=\"diagram\"><a href=\"javascript:alert(1)\">click</a> &lt;script&gt;shown as text&lt;/script&gt;</p>"
    "<ul><li>Find SPNs<ul><li>setspn -Q */*</li></ul></li><li>Crack offline</li></ul>"
    "<p><a href=\"cmd:edit:abc\"><img src=\"cmdcard:abc\" width=\"320\"></a></p>")
def note_record(content=NOTE_HTML,natural_key="7",**fields):
    values=dict(category_path=["AD","Kerberos"],tags=["kerberos","ad"],platform=["windows"],relationships=[models.relationship("links_to",models.stable_id("note","db:Notes","8")),models.relationship("tied_to_target",models.target_entity("default","t1",KEY))],references=[models.reference("attack","T1558.003",url="https://attack.mitre.org/techniques/T1558/003/",title="Kerberoasting")],created_at="2026-01-02T10:00:00+00:00")
    values.update(fields)
    return make_record("note",natural_key,"Kerberoasting",content,**values)
def context(**changes):
    values=dict(export_id="e1",profile_ids=("rag",),source_keys=("db:Notes",))
    values.update(changes)
    return contracts.ExportContext(**values)
def convert(records,export_context=None):
    export_context=export_context or context()
    converter=rag.RagConverter();rows=[]
    for record in records:rows.extend(converter.convert(record,export_context))
    rows.extend(converter.finish(export_context))
    return converter,rows
def rows_at(rows,path):return [row for row in rows if row.path==path]
def dump(rows):return "\n".join(row.payload if isinstance(row.payload,str) else json.dumps(row.payload,ensure_ascii=False,sort_keys=True) for row in rows)
def long_document(paragraphs=20,code_lines=0,table_rows=0):
    blocks=["# Guide"]
    for number in range(paragraphs):blocks.append(f"Paragraph {number} "+" ".join(f"word{number}x{position}" for position in range(60)))
    if code_lines:blocks+=["## Code","```bash\n"+"\n".join(f"echo line {number} with padding text here" for number in range(code_lines))+"\n```"]
    if table_rows:blocks+=["## Table","| Name | Value |\n| --- | --- |\n"+"\n".join(f"| row{number} | value {number} padding padding |" for number in range(table_rows))]
    blocks+=["## After","Closing paragraph."]
    return "\n\n".join(blocks)
class HtmlToMarkdownTests(unittest.TestCase):
    def setUp(self):self.result=markup.html_to_markdown(NOTE_HTML)
    def test_structure_is_preserved(self):
        text=self.result.text
        self.assertTrue(text.startswith("# Kerberoasting\n\nRequest a **TGS** for every SPN"))
        self.assertIn("## Commands",text);self.assertIn("## Ports",text)
        self.assertIn("````powershell\nRubeus.exe kerberoast /outfile:hashes.txt\nGet-DomainUser -SPN | select ```name```\n````",text)
        self.assertIn("| Port | Service |\n| --- | --- |\n| 88 | Kerberos \\| KDC |\n| 389 | LDAP |",text)
        self.assertIn("- Find SPNs\n  - setspn -Q */*\n- Crack offline",text)
        self.assertIn("[ATT&CK](https://attack.mitre.org/techniques/T1558/003/)",text)
    def test_note_links_become_record_ids(self):
        target=models.stable_id("note","db:Notes","8")
        self.assertEqual((target,),self.result.links)
        self.assertIn("[AS-REP roasting]("+target+")",self.result.text)
        self.assertNotIn("notelink:",self.result.text)
        broken=markup.html_to_markdown('<p><a href="notelink:not-base64!">Gone</a> <a href="notelink:'+link_token("x")+'">Bad id</a></p>')
        self.assertEqual("Gone Bad id",broken.text);self.assertEqual((),broken.links)
    def test_credentials_and_executable_markup_are_removed(self):
        text=self.result.text
        for secret in SECRETS:self.assertNotIn(secret,text)
        self.assertNotIn("svc_sql",text)
        self.assertIn(markup.CREDENTIAL_BLOCK_TEXT,text);self.assertIn("Inline secret [redacted] and [redacted] and [redacted].",text)
        self.assertIn("| Login | [redacted] |",text)
        for marker in ("<script","<style","<iframe","onerror","javascript:","color:red","cmdcard:","cmd:edit"):self.assertNotIn(marker,text)
        self.assertIn("&lt;script>shown as text&lt;/script>",text)
        self.assertIn("[image: diagram]",text);self.assertIn("click",text)
        self.assertEqual({"credential_markup":5,"executable_markup":4,"command_cards":1,"images":1},self.result.removed)
    def test_secrets_inside_code_and_nested_markup(self):
        result=markup.html_to_markdown('<pre>user=admin\npass=<span class="note-secret">Winter2024!</span></pre><div data-callout="credential"><div><p>deep <b>hunter2-fake</b></p></div></div><p class="x masked">S3cr3tToken-fake</p>')
        for secret in SECRETS:self.assertNotIn(secret,result.text)
        self.assertIn("```\nuser=admin\npass=[redacted]\n```",result.text)
    def test_malformed_html_fails_closed(self):
        result=markup.html_to_markdown("<p>Before<script>steal('alert-me-fake')<p>after</p>")
        self.assertEqual("Before",result.text)
        result=markup.html_to_markdown('<ul><li>one<li>two</ul><p>a<p>b<table><tr><td>1<td>2<tr><td>3</table>')
        self.assertIn("- one\n- two",result.text);self.assertIn("| 1 | 2 |\n| 3 |  |",result.text)
class MarkdownCleanupTests(unittest.TestCase):
    def test_markdown_input_is_cleaned_outside_code(self):
        source="Intro <script>alert('alert-me-fake')</script> done\n\n> [!credential]\n> Password: Winter2024!\n\n<div data-callout=\"credential\"><div>x</div>hunter2-fake</div>\n\n<span class='note-secret'>S3cr3tToken-fake</span> tail\n\n```html\n<script>kept()</script>\n```\n\n<img src=x onerror=alert(1)>\n\n[Other](notelink:"+link_token(8)+")\n\n![card](cmdcard:abc)"
        result=markup.clean_markdown(source)
        for secret in SECRETS:self.assertNotIn(secret,result.text)
        self.assertIn("```html\n<script>kept()</script>\n```",result.text)
        self.assertIn("&lt;img src=x onerror=alert(1)>",result.text)
        self.assertIn("[Other]("+models.stable_id("note","db:Notes","8")+")",result.text)
        self.assertNotIn("cmdcard",result.text)
        self.assertEqual({"credential_markup":3,"executable_markup":1,"command_cards":1},result.removed)
    def test_fragment_detection_keeps_placeholders(self):
        self.assertEqual("Run nmap -p- <target>",markup.clean_fragment("Run nmap -p- <target>").text)
        self.assertEqual("Use **TLS**",markup.clean_fragment("<p>Use <b>TLS</b></p>").text)
class ChunkingTests(unittest.TestCase):
    def assert_chunks_are_sound(self,document,chunks,max_tokens):
        self.assertTrue(chunks)
        for chunk in chunks:
            self.assertLessEqual(markup.estimate_tokens(chunk["text"]),max_tokens)
            fences=[line for line in chunk["text"].split("\n") if markup.FENCE_OPEN_RX.match(line)]
            self.assertEqual(0,len(fences)%2,chunk["text"][:80])
            if chunk["verbatim"]:self.assertEqual(document[chunk["start"]:chunk["end"]],chunk["text"])
            else:self.assertIn(document[chunk["start"]:chunk["end"]],chunk["text"])
    def test_default_sizes_and_overlap(self):
        document=long_document(30)
        chunks=rag.chunk_markdown(document)
        self.assert_chunks_are_sound(document,chunks,800)
        self.assertGreater(len(chunks),2)
        for previous,chunk in zip(chunks,chunks[1:]):
            if chunk["heading_path"]==previous["heading_path"]==["Guide"]:
                self.assertGreater(chunk["overlap_chars"],0)
                self.assertLessEqual(markup.estimate_tokens(document[chunk["start"]:previous["end"]]),100)
                self.assertEqual(previous["end"]-chunk["start"],chunk["overlap_chars"])
    def test_code_and_tables_are_never_cut_when_they_fit(self):
        document=long_document(6,code_lines=20,table_rows=10)
        chunks=rag.chunk_markdown(document,200,50)
        self.assert_chunks_are_sound(document,chunks,200)
        code=[chunk for chunk in chunks if "code" in chunk["contains"]]
        self.assertEqual(1,len(code));self.assertIn("echo line 0",code[0]["text"]);self.assertIn("echo line 19",code[0]["text"])
        table=[chunk for chunk in chunks if "table" in chunk["contains"]]
        self.assertEqual(1,len(table));self.assertIn("| row0 |",table[0]["text"]);self.assertIn("| row9 |",table[0]["text"])
    def test_oversized_code_and_tables_split_on_lines(self):
        document=long_document(1,code_lines=200,table_rows=120)
        chunks=rag.chunk_markdown(document,200,50)
        self.assert_chunks_are_sound(document,chunks,200)
        code=[chunk for chunk in chunks if chunk.get("part",{}).get("of")=="code"]
        self.assertGreater(len(code),3)
        for chunk in code:
            self.assertTrue(chunk["text"].startswith("```bash\n"));self.assertTrue(chunk["text"].endswith("\n```"))
            self.assertEqual(["Guide","Code"],chunk["heading_path"]);self.assertFalse(chunk["verbatim"])
        self.assertEqual(list(range(len(code))),[chunk["part"]["index"] for chunk in code])
        joined="\n".join(chunk["text"][len("```bash\n"):-len("\n```")] for chunk in code)
        self.assertEqual(200,len(joined.split("\n")))
        tables=[chunk for chunk in chunks if chunk.get("part",{}).get("of")=="table"]
        self.assertGreater(len(tables),1)
        for chunk in tables:self.assertTrue(chunk["text"].startswith("| Name | Value |\n| --- | --- |\n| row"))
        self.assertEqual(120,sum(chunk["text"].count("| row") for chunk in tables))
    def test_headings_bound_chunks_in_heading_mode(self):
        document="# Doc\n\n## One\n\nAlpha text.\n\n## Two\n\nBeta text.\n\n### Two A\n\nGamma text."
        chunks=rag.chunk_markdown(document,200,50,"heading")
        self.assertEqual([["Doc","One"],["Doc","Two"],["Doc","Two","Two A"]],[chunk["heading_path"] for chunk in chunks])
        self.assertTrue(chunks[0]["text"].startswith("# Doc\n\n## One"));self.assertEqual("### Two A\n\nGamma text.",chunks[2]["text"])
        self.assertEqual(0,sum(chunk["overlap_chars"] for chunk in chunks))
        token_chunks=rag.chunk_markdown(document,200,50,"token")
        self.assertEqual(1,len(token_chunks));self.assertEqual(document,token_chunks[0]["text"])
        self.assertEqual([],rag.chunk_markdown(document,200,50,"none"))
    def test_unbroken_text_is_split(self):
        document="# Blob\n\n"+"A"*5000
        chunks=rag.chunk_markdown(document,100,10)
        self.assert_chunks_are_sound(document,chunks,100)
        self.assertEqual(5000,sum(chunk["text"].count("A") for chunk in chunks)-sum(chunk["overlap_chars"] for chunk in chunks))
class UnicodeTests(unittest.TestCase):
    def test_unicode_is_normalized_and_counted(self):
        decomposed="Café 漢字 \U0001f512 العربية"
        record=note_record(content="<h2>Résumé</h2><p>"+decomposed+"</p>",natural_key="20")
        _converter,rows=convert([record])
        document=rows_at(rows,rag.DOCUMENTS_PATH)[0].payload
        self.assertIn(unicodedata.normalize("NFC",decomposed),document["content"])
        self.assertNotIn("é",document["content"])
        self.assertEqual(json.loads(json.dumps(document,ensure_ascii=False)),document)
        chunk=rows_at(rows,rag.CHUNKS_PATH)[0].payload
        self.assertEqual(document["content"][chunk["offsets"]["start"]:chunk["offsets"]["end"]],chunk["text"])
        self.assertEqual(rag.OFFSET_UNIT,chunk["offsets"]["unit"])
        self.assertEqual(4,markup.estimate_tokens("漢字\U0001f512é"));self.assertEqual(2,markup.estimate_tokens("abcdefg"))
    def test_control_characters_are_dropped(self):
        self.assertEqual("ab",markup.html_to_markdown("<p>a\x00\x07b</p>").text)
class RagConverterTests(unittest.TestCase):
    def setUp(self):
        self.record=note_record()
        self.converter,self.rows=convert([self.record])
    def test_rows_and_paths(self):
        paths=[row.path for row in self.rows]
        self.assertEqual(rag.markdown_path(self.record),paths[0]);self.assertEqual(rag.DOCUMENTS_PATH,paths[1]);self.assertEqual(rag.INDEX_PATH,paths[-1])
        for row in self.rows:
            self.assertTrue(layout.is_safe_relative_path(row.resolved_path()),row.path)
            self.assertEqual("rag",row.profile_id);self.assertIn(row.file_format,profiles.get("rag").formats)
        self.assertEqual(f"knowledge/documents/note-{self.record.id.split(':')[1]}.md",paths[0])
    def test_documents_and_chunks_match_their_schemas(self):
        for schema in (rag.DOCUMENT_SCHEMA,rag.CHUNK_SCHEMA):self.assertEqual([],schema_lite.unsupported_keywords(schema))
        for row in rows_at(self.rows,rag.DOCUMENTS_PATH):self.assertEqual([],schema_lite.validate(row.payload,rag.DOCUMENT_SCHEMA))
        chunks=rows_at(self.rows,rag.CHUNKS_PATH)
        self.assertTrue(chunks)
        for row in chunks:self.assertEqual([],schema_lite.validate(row.payload,rag.CHUNK_SCHEMA))
        broken=dict(chunks[0].payload,text="");self.assertTrue(schema_lite.validate(broken,rag.CHUNK_SCHEMA))
        broken=dict(chunks[0].payload,secret="x");self.assertTrue(schema_lite.validate(broken,rag.CHUNK_SCHEMA))
    def test_document_payload(self):
        document=rows_at(self.rows,rag.DOCUMENTS_PATH)[0].payload
        self.assertEqual(self.record.id,document["id"]);self.assertEqual("markdown",document["content_format"])
        self.assertEqual(self.record.content_hash,document["content_hash"]);self.assertEqual("db:Notes",document["source"]["key"])
        self.assertEqual(["AD","Kerberos"],document["category_path"]);self.assertEqual(self.record.relationships,document["relationships"])
        self.assertEqual([models.stable_id("note","db:Notes","8")],document["links"])
        self.assertEqual({"tokens":markup.estimate_tokens(document["content"]),"label":"estimated","method":markup.TOKEN_METHOD},document["token_estimate"])
        self.assertEqual([{"level":1,"text":"Kerberoasting"},{"level":2,"text":"Commands"},{"level":2,"text":"Ports"},{"level":2,"text":"References"}],document["headings"])
        self.assertIn("## References\n\n- [Kerberoasting](https://attack.mitre.org/techniques/T1558/003/) (attack)",document["content"])
        self.assertEqual(1,document["content"].count("# Kerberoasting\n"))
        self.assertEqual(5,document["removed"]["credential_markup"])
    def test_markdown_file(self):
        text=self.rows[0].payload
        self.assertTrue(text.startswith("---\nid: \""+self.record.id+"\"\nrecord_type: \"note\"\ntitle: \"Kerberoasting\"\n"))
        self.assertIn("\ntoken_estimate: ",text);self.assertIn(" # estimated\n---\n# Kerberoasting\n",text)
        self.assertTrue(text.endswith("\n"));self.assertNotIn("\r",text)
    def test_chunk_provenance(self):
        document=rows_at(self.rows,rag.DOCUMENTS_PATH)[0].payload
        chunks=[row.payload for row in rows_at(self.rows,rag.CHUNKS_PATH)]
        settings=rag.chunk_settings(context())
        for index,chunk in enumerate(chunks):
            self.assertEqual(models.derived_id(self.record.id,"chunk:heading:800:100:"+str(index)),chunk["id"])
            self.assertTrue(chunk["id"].startswith("note:"));self.assertNotEqual(self.record.id,chunk["id"])
            self.assertEqual(self.record.id,chunk["parent_id"]);self.assertEqual(index,chunk["chunk_index"]);self.assertEqual(len(chunks),chunk["chunk_count"])
            self.assertEqual("db:Notes",chunk["source"]["key"]);self.assertEqual("7",chunk["source"]["natural_key"]);self.assertEqual(self.record.source["source_hash"],chunk["source"]["source_hash"])
            self.assertEqual(self.record.content_hash,chunk["parent_content_hash"]);self.assertEqual(settings.describe(),chunk["chunking"])
            self.assertEqual(document["content"][chunk["offsets"]["start"]:chunk["offsets"]["end"]],chunk["text"])
            self.assertEqual("estimated",chunk["token_estimate"]["label"])
        self.assertEqual(len(chunks),document["chunk_count"])
        self.assertEqual(len(chunks),len({chunk["id"] for chunk in chunks}))
        self.assertIn("code",[kind for chunk in chunks for kind in chunk["contains"]])
    def test_nothing_restricted_reaches_any_row(self):
        text=dump(self.rows)
        for secret in SECRETS+("svc_sql","notelink:","cmdcard:","<script","onerror","javascript:"):self.assertNotIn(secret,text)
        self.assertNotIn(KEY.decode(),text)
    def test_index(self):
        index=self.rows[-1].payload
        self.assertEqual("json",self.rows[-1].file_format)
        self.assertEqual({"documents":1,"chunks":len(rows_at(self.rows,rag.CHUNKS_PATH)),"skipped":0},index["counts"])
        self.assertEqual("estimated",index["token_estimate"]["label"]);self.assertEqual("heading",index["chunking"]["mode"]);self.assertEqual(rag.OFFSET_UNIT,index["chunking"]["offset_unit"])
        self.assertEqual(self.record.id,index["documents"][0]["id"]);self.assertEqual(rag.markdown_path(self.record),index["documents"][0]["path"])
    def test_deterministic_output(self):
        records=[note_record(),note_record(content="<p>Second</p><h2>More</h2><p>Text</p>",natural_key="9"),make_record("command","3","List SPNs","Find accounts with an SPN.","text","db:CommandsNotes",attributes={"command":"setspn -Q */*","noise_level":"low"})]
        _first,first_rows=convert(records)
        _second,second_rows=convert(list(reversed(records)))
        self.assertEqual(dump(first_rows[-1:]),dump(second_rows[-1:]))
        self.assertEqual(sorted(dump([row]) for row in first_rows),sorted(dump([row]) for row in second_rows))
        _third,third_rows=convert(records)
        self.assertEqual(dump(first_rows),dump(third_rows))
class ConverterRulesTests(unittest.TestCase):
    def test_only_approved_records_of_rag_types(self):
        converter=rag.RagConverter()
        pending=note_record(review=models.REVIEW_PENDING)
        finding=make_record("finding","r1/f1","Finding","<p>x</p>",source_key="db:ReportFindings")
        quarantined=note_record(review=models.REVIEW_QUARANTINED,natural_key="11")
        self.assertTrue(converter.accepts(note_record()))
        for record in (pending,finding,quarantined):
            self.assertFalse(converter.accepts(record))
            self.assertEqual([],converter.convert(record,context()))
        empty=note_record(content="<script>x()</script><p> </p>",natural_key="12",references=[])
        self.assertEqual([],converter.convert(empty,context()))
        self.assertEqual(["not_accepted","not_accepted","not_accepted","no_content"],[item["reason"] for item in converter.skipped])
        issues=converter.issues()
        self.assertEqual(4,len(issues));self.assertTrue(all(issue.severity=="info" for issue in issues))
        index=converter.finish(context())[0].payload
        self.assertEqual(4,index["counts"]["skipped"]);self.assertEqual(0,index["counts"]["documents"])
    def test_settings_come_from_the_context(self):
        _converter,rows=convert([make_record("note","30","Long",long_document(12),"markdown")],context(chunk_tokens=200,chunk_overlap=20))
        chunks=[row.payload for row in rows_at(rows,rag.CHUNKS_PATH)]
        self.assertGreater(len(chunks),3)
        for chunk in chunks:
            self.assertLessEqual(chunk["token_estimate"]["tokens"],200);self.assertEqual(200,chunk["chunking"]["max_tokens"]);self.assertEqual(20,chunk["chunking"]["overlap_tokens"])
        self.assertTrue(chunks[0]["id"]!=models.derived_id(chunks[0]["parent_id"],"chunk:heading:800:100:0"))
        _converter,rows=convert([note_record()],context(options={"rag":{"chunk_mode":"none","markdown_files":False}}))
        self.assertEqual([rag.DOCUMENTS_PATH,rag.INDEX_PATH],[row.path for row in rows])
        document=rows[0].payload
        self.assertEqual(0,document["chunk_count"]);self.assertNotIn("path",document)
        self.assertEqual([],schema_lite.validate(document,rag.DOCUMENT_SCHEMA))
        for changes in ({"chunk_tokens":10},{"chunk_tokens":100000},{"chunk_overlap":500},{"chunk_overlap":-1},{"chunk_tokens":"many"},{"chunk_tokens":True},{"options":{"rag":{"chunk_mode":"sentences"}}}):
            with self.assertRaises(ValueError):rag.RagConverter().convert(note_record(),context(**changes))
    def test_other_record_types_and_formats(self):
        command=make_record("command","3","List SPNs","Find accounts with an SPN.","text","db:CommandsNotes",attributes={"command":"setspn -Q */*"})
        template=make_record("note_template","t1","Recon template","## Scope\n\n- Hosts\n\n## Findings\n\n| Id | Title |\n| --- | --- |\n| 1 | x |","markdown","doc:notes_templates.json")
        element=make_record("target_element","IPv4","IPv4",json.dumps({"name":"IPv4","aliases":["ip"]}),"json","builtin:ai_element_rules.ELEMENT_MEANINGS")
        _converter,rows=convert([command,template,element])
        documents={row.payload["record_type"]:row.payload for row in rows_at(rows,rag.DOCUMENTS_PATH)}
        self.assertIn("Find accounts with an SPN.\n\n```\nsetspn -Q */*\n```",documents["command"]["content"])
        self.assertIn("| 1 | x |",documents["note_template"]["content"])
        self.assertIn("```json\n{\n  \"name\": \"IPv4\"",documents["target_element"]["content"])
        for document in documents.values():self.assertEqual([],schema_lite.validate(document,rag.DOCUMENT_SCHEMA))
    def test_profile_loads_the_converter(self):
        self.assertIs(rag.RagConverter,profiles.converter_class("rag"))
        self.assertTrue(issubclass(rag.RagConverter,contracts.Converter))
if __name__=="__main__":unittest.main()
