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
        self.assertNotIn("links",made)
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
