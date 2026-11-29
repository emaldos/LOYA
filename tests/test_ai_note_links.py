import html,os,re,threading,time,unittest
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Bridge import api
from Cores.Services import ai_service as ai
from Cores.Services import ai_chat_service as chat
from Cores.Services import archive_service as archive
from Cores.Services import notes_service as ns
from Cores.Services import targets_service as ts
def call(tool_name,**arguments):
    ok,result=chat._call_tool(tool_name,arguments)
    if not ok:raise AssertionError(f"{tool_name} failed: {result}")
    return result
def error_of(tool_name,**arguments):
    ok,result=chat._call_tool(tool_name,arguments)
    if ok:raise AssertionError(f"{tool_name} should have failed: {result}")
    return str(result)
class LinkCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.absolute=ns._abs
        ns._abs=lambda *parts:os.path.join(self.isolated.dir,*(parts[1:] if parts and parts[0]=="Data" else parts))
        ai.revoke_session_grant()
    def tearDown(self):
        common_db.set_locked(False)
        ai.revoke_session_grant()
        ns._abs=self.absolute
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.isolated.stop()
    def note(self,name,group="",tags="",content=""):
        return call("notes_create",name=name,content=content or f"<p>body of {html.escape(name)}</p>",group=group,tags=tags)["id"]
    def stored(self,note_id):return ns.note_by_id(note_id)["content"]
    def tokens(self,content):return [ns._decode_note_link_data(token) for token in re.findall(r"notelink:([A-Za-z0-9_-]+)",content)]
    def linked_ids(self,note_id):return [data["note_id"] for data in self.tokens(self.stored(note_id))]
    def opened(self,note_id):return [int(found) for found in re.findall(r'data-note-id="(\d+)"',call("notes_get",note_id=note_id)["content_html"])]
    def save_from_editor(self,note_id):
        bridge=api.NotesAPI()
        edit=bridge.edit_content(note_id)
        markers=re.sub(r'<div class="cmd-card cmd-card-embed.*?</pre>(?:<div class="cmd-card-tags">.*?</div>)?</div>',"",edit["content_html"],flags=re.S)
        return bridge.save(note_id,edit["note_name"],edit["group_name"],markers,edit["commands"],edit["tags"])
class MarkupTests(LinkCase):
    def test_an_index_written_with_brackets_gets_working_buttons(self):
        first=self.note("Kerberoasting","AD");second=self.note("AS-REP roasting","AD")
        made=call("notes_create",name="AD index",content="<h1>AD</h1><ul><li>[[Kerberoasting]]</li><li>[[AS-REP roasting|AS-REP]]</li></ul>",group="AD")
        self.assertEqual([first,second],self.linked_ids(made["id"]),self.stored(made["id"]))
        self.assertEqual([first,second],self.opened(made["id"]))
        self.assertEqual([{"id":first,"name":"Kerberoasting"},{"id":second,"name":"AS-REP roasting"}],made["links"]["linked"])
        shown=call("notes_get",note_id=made["id"])["content_html"]
        self.assertEqual(2,shown.count('class="note-link note-link-button"'))
        self.assertIn(">AS-REP</a>",shown)
        self.assertNotIn("[[",shown)
        self.assertEqual({(made["id"],first),(made["id"],second)},{(edge["source"],edge["target"]) for edge in ns.note_link_graph()["edges"]})
    def test_the_links_survive_the_editor_and_a_second_save(self):
        first=self.note("Kerberoasting","AD")
        made=call("notes_create",name="AD index",content="<p>[[Kerberoasting]]</p>",group="AD")["id"]
        before=self.stored(made)
        edit=api.NotesAPI().edit_content(made)["content_html"]
        self.assertIn('class="note-link-button" href="notelink:',edit)
        self.assertEqual("unchanged",self.save_from_editor(made)["action"])
        self.assertEqual(before,self.stored(made))
        self.assertEqual([first],self.opened(made))
    def test_link_html_a_model_guesses_becomes_a_real_link(self):
        target=self.note("Kerberoasting")
        guesses=('<a href="notelink:Kerberoasting">go</a>','<a href="notelink:'+str(target)+'">go</a>','<a href="note:Kerberoasting">go</a>','<a href="loya://note/'+str(target)+'">go</a>','<a href="/notes/'+str(target)+'">go</a>','<a href="#note-'+str(target)+'">go</a>','<a href="#" data-note-id="'+str(target)+'">go</a>','<button type="button" data-note-id="'+str(target)+'">go</button>','<a href="#">Kerberoasting</a>','<a href="#">[[Kerberoasting]]</a>','<button>[[Kerberoasting]]</button>')
        for index,guess in enumerate(guesses):
            with self.subTest(guess=guess):
                made=call("notes_create",name=f"Guess {index}",content="<p>"+guess+"</p>")
                self.assertEqual([target],self.linked_ids(made["id"]),self.stored(made["id"]))
                self.assertEqual([target],self.opened(made["id"]))
    def test_names_with_special_characters(self):
        names=("SMB & NetBIOS","C++ <templates>","Quotes \" and '","Pipe | in name","Index [web]","50% / done","Ünïcode ☢","[lead] bracket")
        ids={name:self.note(name) for name in names}
        for index,name in enumerate(names):
            with self.subTest(name=name):
                made=call("notes_create",name=f"Link {index}",content="<p>[["+html.escape(name,quote=False)+"]]</p>")
                self.assertEqual([ids[name]],self.linked_ids(made["id"]),made)
                self.assertEqual([name],[row["name"] for row in made["links"]["linked"]])
                by_id=call("notes_create",name=f"Id {index}",content=f"<p>[[id:{ids[name]}|see it]]</p>")
                self.assertEqual([ids[name]],self.opened(by_id["id"]))
                self.assertIn(">see it</a>",self.stored(by_id["id"]))
    def test_markdown_content_is_converted_and_linked(self):
        first=self.note("Kerberoasting");second=self.note("Index [web]")
        block=call("notes_command_block_html",command="nmap {IPv4}",cmd_note_title="scan",category="Recon",sub_category="Ports")
        made=call("notes_create",name="Markdown index",content="# Attacks\n\n- [[Kerberoasting|roast]]\n- [[id:"+str(second)+"]]\n- [[Index [web]]]\n\n"+block+"\n\n```\nif [[ -f x ]]; then [[Kerberoasting]]\n```\n")
        self.assertEqual([first,second,second],self.linked_ids(made["id"]),self.stored(made["id"]))
        self.assertIn("<h1>Attacks</h1>",self.stored(made["id"]))
        self.assertIn("if [[ -f x ]]; then [[Kerberoasting]]",self.stored(made["id"]))
        self.assertEqual(1,made["command_count"])
        self.assertIn("content_format",error_of("notes_create",name="Bad",content="x",content_format="rtf"))
        plain=call("notes_create",name="Plain text",content="just a line with * and - signs")
        self.assertEqual("just a line with * and - signs",self.stored(plain["id"]))
    def test_code_stays_text(self):
        self.note("Kerberoasting")
        made=call("notes_create",name="Code",content="<pre>[[Kerberoasting]]</pre><p><code>[[Kerberoasting]]</code></p><p>[[ -f /etc/passwd ]]</p>")
        self.assertEqual([],self.linked_ids(made["id"]))
        self.assertIn("<pre>[[Kerberoasting]]</pre>",self.stored(made["id"]))
        self.assertIn("[[ -f /etc/passwd ]]",self.stored(made["id"]))
        self.assertEqual(["-f /etc/passwd"],made["links"]["not_links"])
    def test_append_and_update_resolve_links_too(self):
        target=self.note("Kerberoasting")
        made=self.note("Index")
        appended=call("notes_append",note_id=made,content="<p>[[Kerberoasting]]</p>")
        self.assertEqual([target],[row["id"] for row in appended["links"]["linked"]])
        self.assertEqual([target],self.opened(made))
        updated=call("notes_update",note_id=made,name="Index",content="<p>new [[kerberoasting]]</p>")
        self.assertEqual([target],[row["id"] for row in updated["links"]["linked"]])
        self.assertEqual([target],self.opened(made))
    def test_web_links_are_left_alone(self):
        made=call("notes_create",name="Refs",content='<p><a href="https://example.com/notes/1">site</a></p>')
        self.assertEqual('<p><a href="https://example.com/notes/1">site</a></p>',self.stored(made["id"]))
        self.assertNotIn("links",made)
LINKED=("See [[Kerberoasting]].","- [[DCSync]]","([[ACL abuse]])","[[web01 - 443 HTTPS]], [[AD index]]; and [[C# notes]]!","Next: [[Pass the hash]] then [[Target]]","if [[Target]] fails","[[Target]]'s page","See [[Recon plan|the plan]]","[[running]] is a note","\u5b89 [[\u5b89\u5168]]","[[Index [web]]]","[[Recon - phase 1]]")
CODE=("grep [[:alpha:]]+ file","json [[1,2],[3,4]]","[[1,2],[3,4]]","if [[ $x == y ]]; then","if [[$x == y]]; then","if [[running]]; then x; fi","while [[Running]]; do","arr[[0]]","[[0]]","x = [[Foo]]","s=[[Target]]","print([[Hello World]])","print [[Hello World]]","local s = [[Hello]]","local s =\n[[Hello]]","return [[Hello World]]","--[[ Comment ]]","--[[Comment text]]","[[ -f /etc/passwd ]] &amp;&amp; echo","[[Target]] &amp;&amp; echo","echo [[Target]]","grep -E [[Target]] f","foo([[Target]])","a[[Target]]","[[Target]](x)","[[Target]]+","[[Target]]*","[[Target]]{2}","[['A','B']]","[[&quot;a&quot;, &quot;b&quot;]]","[[A, B], [C, D]]","[[A, B]]","[[nodiscard]] int f();","[[System.String]]","[[TARGET_IP]]","[[Note name]] makes a link","[[note name|text]]","[[lower case words]]","[[kerberoasting]]","[[$Var]]","[[!Foo]]","[[^A-Z]]","[[A-Z]]*","[[foo]]","${x} [[Foo]]","List[[Foo]]","[[https://Evil.example]]","[[../Etc]]","[[A=B]]","'[[Foo]]'","x[[Foo]]y","[[Foo]] = 1","[[Foo]].bar","cat a | grep [[Foo]]","Get-Content x | Select-String [[Foo]]","$a -match [[Foo]]","a &amp;&amp; b [[Foo]]","[[a [[b]] c]]","[[[Foo]]]","[[ [[Foo]] ]]","[[:space:][:digit:]]","[[=a=]]","[[.hyphen.]]","dict[&quot;a&quot;][[Foo]]","[[Foo]][0]","A(\n[[Foo]]\n)","const a = {\n  b: [[Foo]]\n}","[[Maybe_unused]]","$ [[Foo]]","std::vector&lt;[[Foo]]&gt;","@[[Foo]]","perl -e [[Foo]]","function f() {\n[[Foo]]\n}")
class TextStaysTextTests(LinkCase):
    def setUp(self):
        super().setUp()
        self.ids={name:self.note(name) for name in ("Target","running","0","Index [web]")}
    def test_code_shell_and_array_text_stays_byte_for_byte(self):
        for index,text in enumerate(CODE):
            with self.subTest(text=text):
                content="<p>"+text+"</p>"
                made=call("notes_create",name=f"Code {index}",content=content)
                self.assertEqual(content,self.stored(made["id"]))
                self.assertTrue(made["links"]["not_links"])
                for key in ("linked","unresolved","ambiguous"):self.assertNotIn(key,made["links"])
    def test_the_same_text_stays_in_markdown(self):
        from Cores.Services.ai_note_links import LinkResolver,note_html
        notes=ns._load_notes(ns._db_path())
        for text in CODE:
            with self.subTest(text=text):
                plain=html.unescape(text)
                resolver=LinkResolver(True,notes)
                content=resolver.resolve(note_html("# T\n\n"+plain,"markdown"))
                self.assertTrue(resolver.report()["not_links"])
                shown=html.unescape(re.sub(r"<[^<>]*>","",content))
                for span in re.findall(r"\[\[[^\n]*?\]\]",plain):self.assertIn(span,shown)
                self.assertNotIn("notelink:",content)
    def test_note_references_become_links_in_html_and_markdown(self):
        for index,text in enumerate(LINKED):
            for content_format,content in (("html","<p>"+text+"</p>"),("markdown","# T\n\n"+text)):
                with self.subTest(text=text,content_format=content_format):
                    made=call("notes_create",name=f"Link {content_format} {index}",content=content,content_format=content_format)
                    self.assertNotIn("[[",self.stored(made["id"]))
                    self.assertEqual(text.count("[["),len(self.tokens(self.stored(made["id"]))),made)
                    self.assertNotIn("not_links",made["links"])
    def test_markdown_code_of_every_kind_stays_text(self):
        from Cores.Services.ai_note_links import LinkResolver,note_html
        notes=ns._load_notes(ns._db_path())
        source="# T\n\nuse `[[Target]]` and `[[:digit:]]`\n\n```\nif [[ -f x ]]; then [[Target]]\n```\n\n    grep x\n\n    see [[Target]]\n\nText [[Target]] here\n\n- item\n\n    still the item [[Target]]\n"
        content=LinkResolver(True,notes).resolve(note_html(source,"markdown"))
        self.assertEqual(2,content.count("notelink:"),content)
        self.assertIn("<code>[[Target]]</code>",content)
        self.assertIn("<pre>grep x\n\nsee [[Target]]",content)
        self.assertIn("if [[ -f x ]]; then [[Target]]",content)
    def test_markdown_markers_inside_brackets_are_kept(self):
        from Cores.Services.ai_note_links import LinkResolver,note_html
        for span in ("[[**bold**]]","[[_a_ _b_]]","[[*x* *y*]]","[[__init__]]","[[1](2)]]","[[a <b> & \"c\"]]"):
            with self.subTest(span=span):
                resolver=LinkResolver(True,[])
                content=resolver.resolve(note_html("# T\n\ntext "+span+" end","markdown"))
                self.assertEqual("<h1>T</h1>\n<p>text "+html.escape(span)+" end</p>",content)
                self.assertEqual([span[2:-2]],resolver.report()["not_links"])
    def test_code_elements_and_text_split_over_tags(self):
        for index,content in enumerate(("<pre>[[Target]]</pre>","<p><code>[[Target]]</code></p>","<p>[[<b>Target</b>]]</p>","<p>[<b>[Target]</b>]</p>","<p>grep <b>[[Target]]</b></p>","<p><b>grep</b> [[Target]]</p>","<p>s = <i>[[Target]]</i></p>","<p>arr<b></b>[[Target]]</p>","<p>local s =<br>[[Target]]</p>","<p>[[Target]]<b>+</b></p>",'<p><img alt="[[Target]]" src="x.png"></p>')):
            with self.subTest(content=content):
                made=call("notes_create",name=f"Split {index}",content=content)
                self.assertEqual(content,self.stored(made["id"]))
    def test_command_blocks_are_never_touched(self):
        command="if [[ -f {Wordlist} ]]; then grep [[:alpha:]]+ [[Target]]; fi; x=[[1,2],[3,4]]"
        block=call("notes_command_block_html",command=command,cmd_note_title="[[Target]]",category="[[Target]]",sub_category="s",description="[[Target]]")
        made=call("notes_create",name="Blocks",content="<p>x</p>"+block)
        self.assertEqual("<p>x</p>"+block,self.stored(made["id"]))
        self.assertEqual(command,ns._load_note_commands(ns._db_path(),note_id=made["id"])[0]["command"])
        shown=call("notes_get",note_id=made["id"])
        self.assertEqual("unchanged",call("notes_update",note_id=made["id"],name="Blocks",content=shown["content_html"])["action"])
        call("notes_append",note_id=made["id"],content=block)
        self.assertEqual("<p>x</p>"+block+block,self.stored(made["id"]))
    def test_an_operators_own_text_survives_get_update_and_append(self):
        contents=("<p>[[Target]] and [[Kerberoasting]] and [[ -f x ]] and grep [[:alpha:]]+</p>","<p>[[<b>Target</b>]] [<i>[Target]</i>]</p>","<p><code>[[Target]]</code> text</p><pre>[[Target]]</pre>",'<p>[[Target|see it]] &amp; [[id:1]]</p>','<p><a href="#">Target</a> <a href="/notes/1">x</a> <button data-note-id="1">Target</button></p>',"[[Target]]\n- a\n- [[Target]]\n# not a heading","<p>\x01\x02 [[Target]] \x03</p>","<p>[[ Target ]]</p><p>[[Target\n]]</p>")
        bridge=api.NotesAPI()
        for index,content in enumerate(contents):
            with self.subTest(content=content):
                note_id=bridge.save(None,f"Operator {index}","",content,[],"")["id"]
                before=self.stored(note_id)
                shown=call("notes_get",note_id=note_id)
                updated=call("notes_update",note_id=note_id,name=f"Operator {index}",content=shown["content_html"])
                self.assertEqual("unchanged",updated["action"],self.stored(note_id))
                self.assertEqual(before,self.stored(note_id))
                self.assertNotIn("linked",updated.get("links",{}))
                call("notes_append",note_id=note_id,content="<p>more [[Target]]</p>")
                self.assertTrue(self.stored(note_id).startswith(before),self.stored(note_id))
                if "[[Target]]" in re.sub(r"<[^<>]*>","",before):self.assertTrue(self.stored(note_id).endswith("<p>more [[Target]]</p>"))
    def test_kept_text_is_reported_and_an_id_still_links(self):
        note_id=api.NotesAPI().save(None,"Operator","","<p>[[Target]]</p>",[],"")["id"]
        updated=call("notes_update",note_id=note_id,name="Operator",content=f"<p>[[Target]] [[id:{self.ids['Target']}]] [[running]]</p>")
        self.assertEqual(["Target"],updated["links"]["kept_as_text"])
        self.assertEqual([self.ids["Target"],self.ids["running"]],self.linked_ids(note_id))
        self.assertIn("<p>[[Target]] <a ",self.stored(note_id))
    def test_the_same_rule_for_the_index_intro(self):
        made=call("notes_index_create",name="Idx",list_notes=["Target"],intro="Run grep [[:alpha:]]+ and x = [[Foo]]\nStart at [[Target]], then [[Later page]].")
        content=self.stored(made["id"])
        self.assertIn("<p>Run grep [[:alpha:]]+ and x = [[Foo]]</p>",content)
        self.assertEqual(["Later page"],made["links"]["unresolved"])
        self.assertEqual([":alpha:","Foo"],made["links"]["not_links"])
    def test_the_rule_is_in_the_tool_texts(self):
        from Cores.Services import ai_workspace_rules as rules
        text=rules.link_rule_text()
        for part in ("reads like a note name","[[:alpha:]]","[[1,2],[3,4]]","arr[[0]]","not_links","never turned into a link by notes_update or notes_append"):self.assertIn(part,text)
        tools={tool.name:tool.description for tool in chat._list_tools()}
        for name in ("notes_create","notes_update","notes_append"):self.assertIn("stays as written and is listed in not_links",tools[name])
    def test_name_rule(self):
        from Cores.Services.ai_note_links import looks_like_name
        for name in ("Kerberoasting","AS-REP roasting","web01 - 443 HTTPS","Index: AD","C# notes","A & B (draft)","10.10.11.5 Web","\u5b89\u5168"):self.assertTrue(looks_like_name(name),name)
        for name in ("","x","A",":alpha:","kerberoasting","1,2","A,B","$x == y","A  B"," A1","-Foo","TARGET_IP","System.String","Foo()","C:/Users","a/b","<b>X</b>","X"*121,"Note name","A (b","http://X Y"):self.assertFalse(looks_like_name(name),name)
class SettleTests(LinkCase):
    def levels(self,level,grant=False):
        ai.set_permission_levels({"notes_read":"allow","notes_add":"allow","notes_edit":level})
        if grant:ai.grant_session("notes_edit")
    def pending(self,name="Later",group="",content=""):
        token=ns._encode_note_link_data({"note_id":None,"note_name":"Kerberos"})
        return ns.save_note(ns._db_path(),None,name,group,content or f'<h2>Head</h2><p><a class="note-link-button" href="notelink:{token}">Kerberos</a></p>',None,"")[0]
    def test_other_notes_are_written_only_when_notes_edit_is_allow(self):
        for level,grant,settles in (("deny",False,False),("ask",False,False),("ask",True,False),("allow",False,True)):
            with self.subTest(level=level,grant=grant):
                for note in api.NotesAPI().list(True):api.NotesAPI().delete(note["id"])
                ai.revoke_session_grant()
                self.levels("allow")
                other=self.pending()
                before=ns.note_by_id(other)
                self.levels(level,grant)
                made=call("notes_create",name="Kerberos",content="<p>x</p>")
                self.assertEqual([],ai.pending_approvals())
                after=ns.note_by_id(other)
                if settles:
                    self.assertEqual([made["id"]],self.linked_ids(other))
                    self.assertEqual([{"id":other,"name":"Later"}],made["links"]["now_working_in"])
                else:
                    self.assertEqual(before,after)
                    self.assertNotIn("now_working_in",made.get("links",{}))
                self.assertIn(f'data-note-id="{made["id"]}"',api.NotesAPI().get(other)["content_html"])
                self.assertIn((other,made["id"]),{(edge["source"],edge["target"]) for edge in ns.note_link_graph()["edges"]})
    def test_the_index_tool_follows_the_same_rule(self):
        other=self.pending(content='<p><a href="notelink:'+ns._encode_note_link_data({"note_id":None,"note_name":"Idx"})+'">Idx</a></p>')
        before=self.stored(other)
        self.levels("deny")
        made=call("notes_index_create",name="Idx",list_notes=["Later"])
        self.assertEqual(before,self.stored(other))
        self.assertIn(f'data-note-id="{made["id"]}"',api.NotesAPI().get(other)["content_html"])
    def test_a_settled_note_keeps_its_date_history_and_folds(self):
        other=self.pending()
        self.assertTrue(api.NotesAPI().set_folds(other,[[2,"Head",0]]))
        before=ns.note_by_id(other)
        history=[(row["id"],ns._history_row(other,row["id"])) for row in ns.list_versions(other)]
        self.levels("allow")
        made=call("notes_create",name="Kerberos",content="<p>x</p>")
        after=ns.note_by_id(other)
        self.assertEqual([made["id"]],self.linked_ids(other))
        self.assertEqual({key:value for key,value in before.items() if key!="content"},{key:value for key,value in after.items() if key!="content"})
        self.assertIn('<h2 data-collapsed="1">Head</h2>',after["content"])
        self.assertEqual(history,[(row["id"],ns._history_row(other,row["id"])) for row in ns.list_versions(other)])
        ns.restore_version(other,history[0][0])
        self.assertEqual([made["id"]],self.linked_ids(other))
    def test_ai_futures_approvals(self):
        from Cores.Services.ai_futures import contracts,models,review
        from Cores.Services.ai_futures.adapters.notes import NotesAdapter
        context=contracts.ExportContext(export_id="export-test",dataset_key="dataset-test",source_keys=("db:Notes",),include_review=True,pseudonym_key=b"fake-test-pseudonym-key-0001")
        def record(note_id):return next(item for item in NotesAdapter().iter_records(context) if item.source["natural_key"]==str(note_id))
        store=review.ApprovalStore()
        def approve(note_id):
            item=record(note_id)
            store.decide("dataset-test",item.id,item.source["source_hash"],item.finalized().content_hash,models.REVIEW_APPROVED,source_key="db:Notes")
        def status(note_id):
            item=record(note_id)
            return store.status("dataset-test",item.id,item.source["source_hash"])
        other=self.pending();bystander=ns.save_note(ns._db_path(),None,"Bystander","","<p>x</p>",None,"")[0]
        approve(other);approve(bystander)
        self.levels("deny")
        first=call("notes_create",name="Kerberos",content="<p>x</p>")["id"]
        self.assertEqual([models.REVIEW_APPROVED]*2,[status(other),status(bystander)])
        api.NotesAPI().delete(first)
        self.levels("allow")
        call("notes_create",name="Kerberos",content="<p>x</p>")
        self.assertEqual([models.REVIEW_PENDING,models.REVIEW_APPROVED],[status(other),status(bystander)])
    def test_archived_notes_are_never_rewritten(self):
        other=self.pending()
        archive.archive("notes",[other],"manual")
        before=ns.note_by_id(other)
        self.levels("allow")
        made=call("notes_create",name="Kerberos",content="<p>x</p>")
        self.assertEqual(before,ns.note_by_id(other))
        self.assertNotIn("Later",str(made))
    def test_a_note_archived_in_between_is_not_rewritten(self):
        from Cores.Services import ai_note_links as links
        other=self.pending();made=ns.save_note(ns._db_path(),None,"Kerberos","","<p>x</p>",None,"")[0]
        original=ns._with_order
        for victim in (other,made):
            archive.unarchive("notes",[other,made])
            before=self.stored(other)
            def late(work,victim=victim):
                archive.archive("notes",[victim],"manual")
                return original(work)
            ns._with_order=late
            try:self.assertEqual([],links.settle_pending(made,"Kerberos"))
            finally:ns._with_order=original
            self.assertEqual(before,self.stored(other))
    def test_a_locked_app_settles_nothing_and_the_note_is_still_made(self):
        from Cores.Services import ai_note_links as links
        other=self.pending();made=ns.save_note(ns._db_path(),None,"Kerberos","","<p>x</p>",None,"")[0]
        before=self.stored(other)
        original=ns._load_notes
        def locking(*arguments,**keywords):
            rows=original(*arguments,**keywords)
            common_db.set_locked(True)
            return rows
        ns._load_notes=locking
        try:self.assertEqual([],links.settle_pending(made,"Kerberos"))
        finally:
            ns._load_notes=original
            common_db.set_locked(False)
        self.assertEqual(before,self.stored(other))
    def test_a_failed_settle_never_fails_the_create(self):
        self.pending();self.levels("allow")
        original=ns._with_order
        def broken(work):raise RuntimeError("database is busy")
        ns._with_order=broken
        try:made=call("notes_create",name="Kerberos",content="<p>x</p>")
        finally:ns._with_order=original
        self.assertNotIn("now_working_in",made.get("links",{}))
MARKDOWN="# Title\n\n- one\n- two\n\n**bold**"
MARKDOWN_HTML="<h1>Title</h1>\n<ul><li>one</li><li>two</li></ul>\n<p><b>bold</b></p>"
class StoredAndNewTests(LinkCase):
    def put(self,content):
        self.count=getattr(self,"count",0)+1
        return ns.save_note(ns._db_path(),None,f"Stored {self.count}","",content,None,"")[0]
    def update(self,note_id,content,content_format="auto"):return call("notes_update",note_id=note_id,name=ns.note_by_id(note_id)["note_name"],content=content,content_format=content_format)
    def shown(self,note_id):return call("notes_get",note_id=note_id)["content_html"]
    STORED=("","hello world","- a\n- b","# raw heading\n\n- x","<p>hello</p>","<h2>A</h2>\n\n- loose line","a &lt;b&gt; &amp; c\n- d")
    def test_markdown_replaces_any_stored_content(self):
        for stored in self.STORED:
            with self.subTest(stored=stored):
                note_id=self.put(stored)
                self.update(note_id,MARKDOWN)
                self.assertEqual(MARKDOWN_HTML,self.stored(note_id))
    def test_html_and_plain_text_replace_any_stored_content(self):
        for stored in self.STORED:
            for new in ("<p>new <b>x</b></p>","new plain text","two\nplain lines","<p>x</p>\n\n# not a heading"):
                with self.subTest(stored=stored,new=new):
                    note_id=self.put(stored)
                    self.update(note_id,new)
                    self.assertEqual(new,self.stored(note_id))
    def test_unchanged_content_stays_byte_for_byte(self):
        for stored in self.STORED[1:]+("- a\r\n- b\r\n","\n- a\n- b\n\n","1. x\n2. y\n> quote\n```\ncode\n```"):
            for change in (lambda text:text,lambda text:text.strip(),lambda text:text.replace("\r\n","\n")+"\n",html.unescape if "&lt;" in stored else str):
                with self.subTest(stored=stored):
                    note_id=self.put(stored)
                    self.update(note_id,change(self.shown(note_id)))
                    self.assertEqual(stored,self.stored(note_id))
    def test_stored_text_plus_markdown_converts_only_the_addition(self):
        for stored in self.STORED[1:]:
            with self.subTest(stored=stored):
                note_id=self.put(stored)
                self.update(note_id,self.shown(note_id)+"\n\n"+MARKDOWN)
                self.assertEqual(stored+MARKDOWN_HTML,self.stored(note_id).replace("\n\n"+MARKDOWN_HTML,MARKDOWN_HTML))
                note_id=self.put(stored)
                self.update(note_id,MARKDOWN+"\n\n"+self.shown(note_id))
                self.assertEqual(MARKDOWN_HTML+stored,self.stored(note_id))
    def test_stored_text_plus_plain_text_or_html(self):
        note_id=self.put("hello world");self.update(note_id,"hello world\nmore text")
        self.assertEqual("hello world\nmore text",self.stored(note_id))
        note_id=self.put("- a\n- b");self.update(note_id,"- a\n- b\n- c")
        self.assertEqual("- a\n- b\n- c",self.stored(note_id))
        note_id=self.put("- a\n- b");self.update(note_id,"- a\n- b\n- c\n\n## Next\n\n- d")
        self.assertEqual("- a\n- b\n- c\n\n<h2>Next</h2>\n<ul><li>d</li></ul>",self.stored(note_id))
        note_id=self.put("- a\n- b");self.update(note_id,"- a\n- b\n\n<p>html</p>")
        self.assertEqual("- a\n- b\n\n<p>html</p>",self.stored(note_id))
        note_id=self.put("<p>hello</p>");self.update(note_id,"<p>hello</p><p>more</p>")
        self.assertEqual("<p>hello</p><p>more</p>",self.stored(note_id))
    def test_a_stored_line_inside_new_markdown_is_not_taken_for_the_stored_note(self):
        for stored,new in (("hello","# T\n\n```\nhello\n```"),("hello","# T\n\n```\ncode\n\nhello"),("two","- one\n- two"),("one","- one\n- two")):
            with self.subTest(stored=stored,new=new):
                note_id=self.put(stored)
                self.update(note_id,new)
                self.assertEqual(ns._markdown_to_html(new),self.stored(note_id))
    def test_explicit_formats(self):
        note_id=self.put("hello world");self.update(note_id,"- a","html")
        self.assertEqual("- a",self.stored(note_id))
        self.update(note_id,"- a","markdown")
        self.assertEqual("<ul><li>a</li></ul>",self.stored(note_id))
        self.update(note_id,"plain *x*","markdown")
        self.assertEqual("<p>plain <i>x</i></p>",self.stored(note_id))
    def test_markdown_never_swallows_command_blocks_and_links(self):
        target=self.note("Target")
        block=call("notes_command_block_html",command="nmap {IPv4}",cmd_note_title="t",category="c",sub_category="s")
        note_id=call("notes_create",name="Page",content="<p>[[Target]]</p>"+block)["id"]
        before=self.stored(note_id)
        self.update(note_id,self.shown(note_id)+"\n\n"+MARKDOWN,"markdown")
        self.assertEqual(before+MARKDOWN_HTML,self.stored(note_id))
        shown=self.shown(note_id)
        self.assertIn("nothing was saved",error_of("notes_update",note_id=note_id,name="Page",content=shown.replace("<h1>Title</h1>","# Other"),content_format="markdown"))
        self.assertIn("nothing was saved",error_of("notes_create",name="Copy",content=shown,content_format="markdown"))
        self.assertIn("nothing was saved",error_of("notes_append",note_id=note_id,content=shown,content_format="markdown"))
        self.assertEqual([target],[found for found in self.opened(note_id)])
        self.assertEqual(1,len(ns._load_note_commands(ns._db_path(),note_id=note_id)))
        code=call("notes_create",name="Docs",content="# T\n\n`<a class=\"note-link\">`\n\n```\n<div class=\"cmd-card\">\n```",content_format="markdown")
        self.assertEqual(1,self.stored(code["id"]).count("<h1>"))
    def test_append_to_every_kind_of_note(self):
        for stored in self.STORED:
            for new,saved in ((MARKDOWN,MARKDOWN_HTML),("plain text","plain text"),("<p>x</p>","<p>x</p>"),("two\nlines","two\nlines")):
                with self.subTest(stored=stored,new=new):
                    note_id=self.put(stored)
                    call("notes_append",note_id=note_id,content=new)
                    joint="<br>" if stored and not stored.endswith(">") and not saved.startswith("<") else ""
                    self.assertEqual(stored+joint+saved,self.stored(note_id))
class CopiedLinkTests(LinkCase):
    def setUp(self):
        super().setUp()
        self.first=self.note("First target","Grp")
        self.index=call("notes_index_create",name="Idx",list_category="Grp",intro="hello")["id"]
        self.second=self.note("Second target","Grp")
    def get(self):return call("notes_get",note_id=self.index)
    def links(self):return re.findall(r'<a [^>]*note-link[^>]*>.*?</a>',self.get()["content_html"])
    def copy(self,link):
        got=self.get()
        call("notes_update",note_id=self.index,name="Idx",content=got["content_html"]+f"<p>See {link}</p>",group=got["group_name"])
        return self.stored(self.index).rsplit("</div>",1)[1]
    def test_a_link_copied_out_of_an_index_is_a_real_link(self):
        for link,note_id in zip(self.links(),(self.first,self.second)):
            with self.subTest(link=link):
                tail=self.copy(link)
                self.assertNotIn("data-note-id",tail)
                self.assertIn(note_id,[data["note_id"] for data in self.tokens(tail)])
    def test_a_copied_link_follows_rename_and_archive(self):
        self.copy(self.links()[1])
        self.assertIn("Idx",[row["note_name"] for row in api.NotesAPI().get(self.second)["linked"]])
        ns.save_note(ns._db_path(),self.second,"Second renamed","Grp","<p>b</p>",None,"")
        self.assertIn("Open note: Second renamed",self.get()["content_html"].rsplit("</div>",1)[1])
        archive.archive("notes",[self.second],"manual")
        shown=self.get()["content_html"]
        self.assertNotIn("Second renamed",shown)
        self.assertNotIn(f'data-note-id="{self.second}"',shown)
        before=self.stored(self.index).rsplit("</div>",1)[1]
        call("notes_update",note_id=self.index,name="Idx",content=shown,group="Grp")
        self.assertEqual([data["note_id"] for data in self.tokens(before)],[data["note_id"] for data in self.tokens(self.stored(self.index).rsplit("</div>",1)[1])])
    def test_append_turns_a_copied_link_into_a_real_one(self):
        call("notes_append",note_id=self.index,content="<p>"+self.links()[1]+"</p>")
        tail=self.stored(self.index).rsplit("</div>",1)[1]
        self.assertNotIn("data-note-id",tail)
        self.assertEqual([self.second],[data["note_id"] for data in self.tokens(tail)])
    def test_a_raw_link_an_older_version_stored_is_healed(self):
        raw=f'<p><a href="#" class="note-link" data-note-id="{self.second}" title="Open note: Second target">Second target</a></p>'
        for archived in (False,True):
            with self.subTest(archived=archived):
                note_id=ns.save_note(ns._db_path(),None,f"Raw {archived}","",raw,None,"")[0]
                if archived:archive.archive("notes",[self.second],"manual")
                shown=call("notes_get",note_id=note_id)["content_html"]
                call("notes_update",note_id=note_id,name=f"Raw {archived}",content=shown)
                self.assertNotIn("data-note-id",self.stored(note_id))
                self.assertEqual([self.second],self.linked_ids(note_id))
    def test_operator_markup_that_is_no_real_link_stays(self):
        content='<p><a href="#">Second target</a> <a href="/notes/1">x</a> <button data-note-id="1">Second target</button> <a href="https://example.com">[[Second target]]</a></p>'
        note_id=ns.save_note(ns._db_path(),None,"Operator markup","",content,None,"")[0]
        self.assertEqual("unchanged",call("notes_update",note_id=note_id,name="Operator markup",content=call("notes_get",note_id=note_id)["content_html"])["action"])
        self.assertEqual(content,self.stored(note_id))
    def test_a_note_archived_restored_or_deleted_between_get_and_update(self):
        page=call("notes_create",name="Page",content="<p>[[Second target|see]]</p>")["id"]
        before=self.stored(page)
        steps=((lambda:None,lambda:archive.archive("notes",[self.second],"manual")),(lambda:archive.archive("notes",[self.second],"manual"),lambda:archive.unarchive("notes",[self.second])),(lambda:None,lambda:api.NotesAPI().delete(self.second)))
        for number,(first,then) in enumerate(steps):
            with self.subTest(step=number):
                archive.unarchive("notes",[self.second]);first()
                shown=call("notes_get",note_id=page)["content_html"]
                then()
                result=call("notes_update",note_id=page,name="Page",content=shown)
                self.assertEqual([self.second],self.linked_ids(page),self.stored(page))
                self.assertIn(">see</a>",self.stored(page))
                self.assertNotIn("Second target",str(result.get("links",{})))
        self.assertEqual(before,self.stored(page))
    def test_links_that_look_the_same_keep_their_own_target(self):
        twin=self.note("Twin");archive.archive("notes",[twin],"manual")
        def link(data):return f'<a href="{ns._NOTE_LINK_ANCHOR}{ns._encode_note_link_data(data)}">Twin</a>'
        content="<p>"+link({"note_id":9999,"note_name":"Twin gone"})+" "+link({"note_id":twin,"note_name":"Twin"})+" "+link({"note_id":8888,"note_name":"Twin lost"})+"</p>"
        note_id=ns.save_note(ns._db_path(),None,"Twins","",content,None,"")[0]
        call("notes_update",note_id=note_id,name="Twins",content=call("notes_get",note_id=note_id)["content_html"])
        self.assertEqual(content,self.stored(note_id))
        def labelled(data):return f'<a href="{ns._NOTE_LINK_ANCHOR}{ns._encode_note_link_data(data)}">Gone</a>'
        content="<p>"+labelled({"note_id":9999,"note_name":"Gone"})+" "+labelled({"note_id":twin,"note_name":"Twin"})+"</p>"
        note_id=ns.save_note(ns._db_path(),None,"Same look","",content,None,"")[0]
        shown=call("notes_get",note_id=note_id)["content_html"]
        self.assertEqual(1,len(set(re.findall(r"<span.*?</span>",shown))))
        call("notes_update",note_id=note_id,name="Same look",content=shown)
        self.assertEqual(content,self.stored(note_id))
class ReportTests(LinkCase):
    def test_a_missing_note_is_reported_and_starts_to_work_when_it_is_made(self):
        index=call("notes_create",name="Index",content="<p>[[Kerberoasting]] and [[id:999]]</p>")
        self.assertEqual(["Kerberoasting","id:999"],index["links"]["unresolved"])
        self.assertEqual([],self.opened(index["id"]))
        self.assertIn("note-link-missing",call("notes_get",note_id=index["id"])["content_html"])
        self.assertIn("[[id:999]]",self.stored(index["id"]))
        made=call("notes_create",name="Kerberoasting",content="<p>x</p>")
        self.assertEqual([{"id":index["id"],"name":"Index"}],made["links"]["now_working_in"])
        self.assertEqual([made["id"]],self.opened(index["id"]))
        api.NotesAPI().save(made["id"],"Kerberoast (renamed)","","<p>x</p>",[],"")
        self.assertEqual([made["id"]],self.opened(index["id"]))
    def test_names_that_differ_only_in_case(self):
        upper=self.note("SSH");lower=self.note("ssh")
        exact=call("notes_create",name="Exact",content="<p>[[ssh]]</p>")
        self.assertEqual([lower],self.linked_ids(exact["id"]))
        made=call("notes_create",name="Unclear",content="<p>[[Ssh]]</p>")
        self.assertEqual([],self.linked_ids(made["id"]))
        self.assertIn("[[Ssh]]",self.stored(made["id"]))
        self.assertEqual("Ssh",made["links"]["ambiguous"][0]["name"])
        self.assertEqual({upper,lower},{match["id"] for match in made["links"]["ambiguous"][0]["matches"]})
    def test_nothing_is_dropped_without_a_word(self):
        self.note("Kerberoasting")
        made=call("notes_create",name="Odd",content='<p>[[<b>Kerberoasting</b>]]</p><p><a href="#">No such note</a></p><p><a href="https://example.com">[[Kerberoasting]] site</a></p>')
        self.assertEqual({"Kerberoasting","No such note"},set(made["links"]["not_links"]))
        self.assertIn("[[<b>Kerberoasting</b>]]",self.stored(made["id"]))
        self.assertIn("No such note",self.stored(made["id"]))
    def test_a_rename_keeps_the_links(self):
        target=self.note("Kerberoasting","AD")
        index=call("notes_create",name="Index",content="<p>[[Kerberoasting]]</p>")["id"]
        call("notes_update",note_id=target,name="Roasting service accounts",content="<p>x</p>",group="AD")
        self.assertEqual([target],self.opened(index))
        self.assertIn("Open note: Roasting service accounts",call("notes_get",note_id=index)["content_html"])
        self.save_from_editor(index)
        self.assertEqual(["Roasting service accounts"],[data["note_name"] for data in self.tokens(self.stored(index))])
    def test_get_then_update_keeps_links_index_and_command_blocks(self):
        target=self.note("Kerberoasting","AD")
        block=call("notes_command_block_html",command="nmap -p {Ports} {IPv4}",cmd_note_title="scan",category="Recon",sub_category="Ports",tags="recon")
        made=call("notes_create",name="Page",content="<p>[[Kerberoasting|roast]] [[Later]]</p>"+block+'<div class="note-index" data-rule="group:AD"></div>',group="Pages")["id"]
        before=self.stored(made)
        shown=call("notes_get",note_id=made)
        result=call("notes_update",note_id=made,name="Page",content=shown["content_html"],group=shown["group_name"])
        self.assertEqual("unchanged",result["action"],self.stored(made))
        self.assertEqual(before,self.stored(made))
        result=call("notes_update",note_id=made,name="Page",content="<h2>Changed</h2>"+shown["content_html"],group=shown["group_name"])
        self.assertEqual(1,result["command_count"])
        self.assertEqual("<h2>Changed</h2>"+before,self.stored(made))
        self.assertEqual([target,target],self.opened(made))
class SafetyTests(LinkCase):
    def test_links_carry_no_script_handler_or_outside_address(self):
        self.note("Kerberoasting")
        payloads=("[[javascript:alert(1)]]","[[https://evil.example/x]]","[[Kerberoasting|<img src=x onerror=alert(1)>]]","[[Kerberoasting|&lt;img src=x onerror=alert(1)&gt;]]",'[[Kerberoasting" onclick="alert(1)]]','<a href="notelink:x" onclick="alert(1)">[[Kerberoasting]]</a>','<a href="notelink:Kerberoasting" onclick="alert(1)" style="position:fixed">x</a>','<button data-note-id="1" onclick="alert(1)">x</button>','<a href="#" data-note-id="1&quot; onmouseover=&quot;alert(1)">x</a>','<img alt="[[Kerberoasting]]" src=x>','<img alt="[[Kerberoasting]] onerror=alert(1) ','<a href="javascript:alert(1)">[[Kerberoasting]]</a>')
        for index,payload in enumerate(payloads):
            with self.subTest(payload=payload):
                made=call("notes_create",name=f"Payload {index}",content="<p>start</p>"+payload)
                for text in (self.stored(made["id"]),call("notes_get",note_id=made["id"])["content_html"],api.NotesAPI().edit_content(made["id"])["content_html"]):
                    tags=[re.sub(r'(?:alt|title)="[^"]*"',"",tag) for tag in re.findall(r"<[a-zA-Z](?:[^<>\"']|\"[^\"]*\"|'[^']*')*>",text)]
                    for tag in tags:
                        self.assertNotRegex(tag,r"(?i)[\s\"']on[a-z]+\s*=")
                        self.assertNotIn("javascript:",tag.lower())
                        self.assertNotRegex(tag,r'href="https?:')
    def test_link_tokens_hold_only_id_and_name(self):
        self.note("Kerberoasting")
        made=call("notes_create",name="Index",content='<a href="notelink:Kerberoasting" style="color:red" data-evil="1" class="note-link-button app-shell">x</a>')
        self.assertRegex(self.stored(made["id"]),r'^<a class="note-link-button" href="notelink:[A-Za-z0-9_-]+">x</a>$')
    def test_hostile_markup_does_not_hang_the_resolver(self):
        from Cores.Services.ai_note_links import LinkResolver,mask_archived
        texts=("[["*60000,"[[a"*60000,"<a href=\"#\">"*30000,"<"*200000,"[[x"+"]"*100000,"<p "+"a"*200000,"[["+"a"*200000,"<button>"*20000+"[[x]]","<a href=\"#\">"+"<"*100000+"</a>")
        jobs=[lambda text=text:LinkResolver(True,[]).resolve(text) for text in texts]
        jobs.append(lambda:mask_archived('<a href="#" class="note-link" data-note-id="1" title="">'*20000,set()))
        for index,job in enumerate(jobs):
            finished=[]
            worker=threading.Thread(target=lambda:finished.append(job()),daemon=True)
            worker.start();worker.join(90)
            self.assertTrue(finished,index)
    def test_archived_notes_are_like_missing_notes(self):
        hidden=self.note("Secret merger");visible=self.note("Open note")
        bridge=api.NotesAPI()
        own=bridge.save(None,"Operator page","",'<p><a href="notelink:'+bridge.link_token(hidden,"Secret merger")+'">m and a</a></p>',[],"")["id"]
        archive.archive("notes",[hidden],"manual")
        made=call("notes_create",name="Probe",content=f"<p>[[Secret merger]] [[id:{hidden}]] [[Open note]]</p>")
        self.assertEqual(["Secret merger",f"id:{hidden}"],made["links"]["unresolved"])
        self.assertEqual([visible],[row["id"] for row in made["links"]["linked"]])
        for note_id in (made["id"],own):
            shown=call("notes_get",note_id=note_id)["content_html"]
            self.assertNotIn(f'data-note-id="{hidden}"',shown)
        self.assertNotIn("Secret merger",call("notes_get",note_id=own)["content_html"])
        self.assertIn(f'data-note-id="{hidden}"',bridge.get(own)["content_html"])
        before=self.stored(own)
        shown=call("notes_get",note_id=own)
        updated=call("notes_update",note_id=own,name="Operator page",content=shown["content_html"])
        self.assertNotIn("Secret merger",str(updated))
        self.assertEqual(before,self.stored(own))
        gone=self.note("Twin")
        archive.archive("notes",[gone],"manual")
        other=self.note("twin")
        self.assertEqual([other],self.linked_ids(call("notes_create",name="Twins",content="<p>[[TWIN]]</p>")["id"]))
        self.assertIn("None of these names",error_of("notes_index_create",name="X",list_notes=["Secret merger",str(hidden),hidden]))
        listed=call("notes_index_create",name="Y",list_notes=["Open note","Secret merger"])
        self.assertEqual([visible],[row["id"] for row in listed["index"]["notes"]])
        self.assertIn("No such note",error_of("notes_index_add",note_id=hidden,list_notes=["Open note"]))
    def test_a_locked_app_gives_nothing(self):
        made=self.note("Open note")
        common_db.set_locked(True)
        try:
            for name,arguments in (("notes_create",{"name":"x","content":"[[Open note]]"}),("notes_index_create",{"list_notes":["Open note"]}),("notes_index_add",{"note_id":made,"list_notes":["Open note"]})):
                self.assertIn("locked",error_of(name,**arguments))
        finally:common_db.set_locked(False)
class IndexToolTests(LinkCase):
    def listed(self,note_id):
        shown=call("notes_get",note_id=note_id)["content_html"]
        return re.findall(r'<li><a href="#" class="note-link" data-note-id="\d+" title="[^"]*">(.*?)</a></li>',shown)
    def test_index_of_a_category_covers_its_sub_categories_and_stays_current(self):
        self.note("Kerberoasting","Active Directory/Kerberos");self.note("Overview","Active Directory");self.note("XSS","Web")
        made=call("notes_index_create",list_category="active directory",intro="Start at [[Overview]].")
        self.assertEqual("Index: Active Directory",made["name"])
        self.assertEqual("Active Directory",ns.note_by_id(made["id"])["group_name"])
        self.assertEqual(["Kerberoasting","Overview"],self.listed(made["id"]))
        self.assertEqual({"listed":2,"rules":["group:Active Directory"]},{key:made["index"][key] for key in ("listed","rules")})
        self.assertEqual(["Overview"],[row["name"] for row in made["links"]["linked"]])
        self.note("DCSync","Active Directory/Domain dominance")
        self.assertEqual(["DCSync","Kerberoasting","Overview"],self.listed(made["id"]))
    def test_index_by_meaning_and_with_spaces_around_the_slash(self):
        api.NotesAPI().save(None,"Old spelling","Active Directory / Kerberos","<p>x</p>",[],"")
        made=call("notes_index_create",list_category="AD")
        self.assertEqual(["Old spelling"],self.listed(made["id"]))
    def test_index_of_a_tag_a_target_and_a_list(self):
        one=self.note("One","A",tags="web");two=self.note("Two","A",tags="Web");three=self.note("Three","B")
        self.assertEqual(["One","Two"],self.listed(call("notes_index_create",list_tag="#WEB")["id"]))
        ts.Store().upsert_target(None,"web01","not_used",{})
        target=ts.Store().targets[0]["id"]
        api.NotesAPI().set_targets(three,[target])
        self.assertEqual(["Three"],self.listed(call("notes_index_create",list_target="WEB01")["id"]))
        picked=call("notes_index_create",name="Mine",list_notes=[two,"one",{"id":three},"[[Two]]","id:"+str(one)])
        self.assertEqual(["Two","One","Three"],self.listed(picked["id"]))
        call("notes_update",note_id=one,name="One renamed",content="<p>x</p>",group="A")
        self.assertEqual(["Two","One renamed","Three"],self.listed(picked["id"]))
        api.NotesAPI().delete(two)
        self.assertEqual(["One renamed","Three"],self.listed(picked["id"]))
        self.save_from_editor(picked["id"])
        self.assertEqual(["One renamed","Three"],self.listed(picked["id"]))
    def test_index_reports_names_that_do_not_exist(self):
        first=self.note("One")
        made=call("notes_index_create",name="Plan",list_notes=["One","Later <note>"])
        self.assertEqual(["Later <note>"],made["links"]["unresolved"])
        self.assertIn("Later &lt;note&gt;</span>",call("notes_get",note_id=made["id"])["content_html"])
        later=self.note("Later <note>")
        self.assertEqual({first,later},set(self.opened(made["id"])))
        self.assertIn("None of these names",error_of("notes_index_create",name="Empty one",list_notes=["nope"]))
        self.assertNotIn("Empty one",[row["note_name"] for row in call("notes_list")])
    def test_a_note_named_like_a_number(self):
        year=self.note("2026")
        self.assertEqual([year],[row["id"] for row in call("notes_index_create",name="Y",list_notes=["2026"])["index"]["notes"]])
        self.assertEqual([year],[row["id"] for row in call("notes_index_create",name="Z",list_notes=[str(year)])["index"]["notes"]])
    def test_index_needs_a_known_source(self):
        self.note("One","A")
        self.assertIn("Say what the index lists",error_of("notes_index_create",name="x"))
        self.assertIn("no note category",error_of("notes_index_create",list_category="Nope"))
        self.assertIn("No note has the tag",error_of("notes_index_create",list_tag="nope"))
        self.assertIn("not in the active target profile",error_of("notes_index_create",list_target="nope"))
        ts.Store().upsert_target(None,"hidden01","not_used",{})
        archive.archive("targets",[ts.Store().targets[0]["id"]],"manual")
        self.assertIn("not in the active target profile",error_of("notes_index_create",list_target="hidden01"))
    def test_index_add_keeps_the_note(self):
        first=self.note("One","A");page=self.note("Page","B",content="<p>keep me</p>")
        made=call("notes_index_add",note_id=page,list_category="A",heading="All <notes>")
        self.assertEqual([first],[row["id"] for row in made["index"]["notes"]])
        self.assertTrue(self.stored(page).startswith('<p>keep me</p><h2>All &lt;notes&gt;</h2><div class="note-index" data-rule="group:A">'),self.stored(page))
    def test_intro_and_heading_are_plain_text(self):
        self.note("One","A")
        made=call("notes_index_create",name="Safe",list_category="A",intro="<script>x()</script><img src=x onerror=alert(1)>\nline two",category="A")
        content=self.stored(made["id"])
        self.assertNotIn("<script",content);self.assertNotIn("<img",content)
        self.assertIn("<p>line two</p>",content)
class PermissionTests(LinkCase):
    def test_the_tools_use_existing_permissions(self):
        self.assertEqual("notes_add",ai.permission_key("notes_index_create"))
        self.assertEqual("notes_edit",ai.permission_key("notes_index_add"))
    def test_add_denied_read_denied_and_edit_denied(self):
        page=self.note("One","A")
        ai.set_permission_levels({"notes_add":"deny"})
        self.assertIn("Notes > Add is set to Deny",error_of("notes_index_create",list_category="A"))
        call("notes_index_add",note_id=page,list_notes=["One"])
        ai.set_permission_levels({"notes_add":"allow","notes_edit":"deny"})
        self.assertIn("Notes > Edit is set to Deny",error_of("notes_index_add",note_id=page,list_category="A"))
        call("notes_index_create",list_category="A")
        ai.set_permission_levels({"notes_read":"deny"})
        self.assertIn("is set to Deny",error_of("notes_index_create",list_category="A"))
    def test_target_index_needs_targets_read(self):
        ts.Store().upsert_target(None,"web01","not_used",{})
        ai.set_permission_levels({"targets_read":"deny"})
        self.assertIn("Targets > Read is set to Deny",error_of("notes_index_create",list_target="web01"))
    def test_read_under_ask_asks_before_names_are_listed(self):
        self.note("One","A")
        ai.set_permission_levels({"notes_read":"ask","notes_add":"ask"})
        ai.grant_session("notes_add")
        seen=[];stop=threading.Event()
        def operator():
            while not stop.is_set():
                for approval in ai.pending_approvals():
                    seen.append(approval["tool"])
                    ai.resolve_approval(approval["id"],"deny")
                time.sleep(0.01)
        worker=threading.Thread(target=operator,daemon=True);worker.start()
        try:message=error_of("notes_index_create",list_category="A")
        finally:
            stop.set();worker.join(5)
        self.assertIn("did not approve Notes > Read",message)
        self.assertEqual(["notes_list"],seen)
    def test_matches_of_an_ambiguous_name_need_read(self):
        self.note("SSH");self.note("ssh")
        ai.set_permission_levels({"notes_read":"ask","notes_add":"ask"})
        ai.grant_session("notes_add")
        made=call("notes_create",name="Unclear",content="<p>[[Ssh]]</p>")
        self.assertEqual([{"name":"Ssh"}],made["links"]["ambiguous"])
class StyleTests(unittest.TestCase):
    def test_links_in_an_index_look_like_buttons(self):
        with open(os.path.join(ROOT,"UI","css","pages","note_links.css"),encoding="utf-8") as handle:css=handle.read()
        self.assertIn(".note-index-list a,.note-link-button{display:inline-flex",css)
        self.assertIn(":focus-visible",css)
        with open(os.path.join(ROOT,"UI","windows","main.html"),encoding="utf-8") as handle:main=handle.read()
        self.assertLess(main.index("css/pages/notes.css"),main.index("css/pages/note_links.css"))
if __name__=="__main__":unittest.main()
