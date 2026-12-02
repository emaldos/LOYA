import html,json,os,re,sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores import command_text,common_db,elements
from Cores.Bridge import api
from Cores.Services.ai_futures.converters import technical
from Cores.Services.profiles import element_config
from Cores.Services import ai_chat_service,ai_service,commands_service,dashboard_service,flow_engine,flow_schema,flow_service,notes_service,playbooks_service,report_export,report_service,reports_service,search_service,targets_service,terminal_service
STORED="curl 'q={!!lucene}x' {!=it} {!ig} {IPv4}"
SENT="curl 'q={!lucene}x' {=it} {ig} {IPv4}"
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.commands=api.CommandsAPI()
        ai_service.set_terminal_approval_mode("ask")
    def tearDown(self):
        ai_service.revoke_session_grant()
        terminal_service.clear_ai_requests()
        self.iso.stop()
    def made(self,command,title="T"):
        self.commands.create(title,"C","S",command,"","")
        con=sqlite3.connect(common_db.db_path())
        try:return con.execute("SELECT MAX(id) FROM CommandsNotes").fetchone()[0]
        finally:con.close()
    def row(self,command_id,src="CommandsNotes"):return next(row for row in self.commands.list() if row["id"]==command_id and row["src"]==src)
    def stored(self,command_id,table="CommandsNotes"):
        con=sqlite3.connect(common_db.db_path())
        try:return con.execute(f"SELECT command FROM {table} WHERE id=?",(command_id,)).fetchone()[0]
        finally:con.close()
    def target(self,values):
        store=targets_service.Store()
        for key in values:store.add_key(key,0)
        store=targets_service.Store();store.upsert_target(None,"box","not_used",values)
        store=targets_service.Store();store.set_live_target(store.targets[0]["id"])
    def call(self,name,**arguments):
        ok,result=ai_chat_service._call_tool(name,arguments)
        self.assertTrue(ok,result)
        return result
    def queued(self):return [row["command"] for row in terminal_service.list_ai_requests(True)]
    def note_block(self,command,name="N"):
        self.commands.list()
        token=notes_service._encode_cmd_data({"cmd_note_title":"T","category":"C","sub_category":"S","command":command})
        con=sqlite3.connect(common_db.db_path());note_id=con.execute("INSERT INTO Notes(note_name,content) VALUES(?,?)",(name,f'<a href="cmd:edit:{token}"><img src="cmdcard:{token}"/></a>')).lastrowid
        con.execute("INSERT INTO Commands(note_id,note_name,cmd_note_title,category,sub_category,description,tags,command) VALUES(?,?,'T','C','S','','',?)",(note_id,name,command));con.commit()
        command_id=con.execute("SELECT id FROM Commands WHERE note_id=?",(note_id,)).fetchone()[0];con.close()
        return note_id,command_id
    def block_command(self,note_id):
        con=sqlite3.connect(common_db.db_path());content=con.execute("SELECT content FROM Notes WHERE id=?",(note_id,)).fetchone()[0];con.close()
        return notes_service._decode_cmd_data(re.search(r"cmdcard:([\w-]+)",content).group(1))["command"]
class LiteralTests(Base):
    def test_it_is_sent_shown_and_exported_with_one_mark_less(self):
        self.target({"IPv4":"10.0.0.5","it":"never","lucene":"never"})
        filled=SENT.replace("{IPv4}","10.0.0.5")
        self.assertEqual(filled,search_service.CommandReplacer(search_service.LiveTargetContext()).apply(STORED))
        self.assertEqual(filled,flow_engine.resolve_command(STORED,search_service.CommandReplacer(search_service.LiveTargetContext()),keep_tokens=True)[0])
        token=notes_service._encode_cmd_data({"cmd_note_title":"T","category":"C","sub_category":"S","command":STORED})
        code=notes_service._cmd_card_html(token).split('<pre class="cmd-card-code">',1)[1].split("</pre>",1)[0]
        self.assertEqual(SENT,html.unescape(re.sub("<[^>]+>","",code)))
        self.assertIn('<span class="cmd-card-literal">{!lucene}</span>',code)
        self.assertEqual(SENT,report_service._cmd_block(token)["command"])
        figure='<figure class="rpt-cmd"><figcaption>T</figcaption><pre>'+html.escape(STORED,quote=False)+"</pre></figure>"
        self.assertIn(html.escape(SENT,quote=False),reports_service.shown_rich(figure))
        self.assertNotIn("{!lucene} (",reports_service._described(figure))
        self.assertEqual(set(element_config.visible_builtin_names()),set(targets_service.Store().ordered_keys())-{"it","lucene"})
        command_id=self.made(STORED)
        self.assertEqual(STORED,self.row(command_id)["command"])
        api.SearchAPI().set_favorites([f"CommandsNotes:{command_id}"],False)
        row=dashboard_service.get_stats()["favorite_snippets"][0]
        self.assertEqual((filled,[]),(row["resolved"],row["missing"]))
    def test_a_rename_leaves_it(self):
        command_id=self.made("{!!IPv4} {!=IPv4} {IPv4} {=IPv4}")
        self.assertTrue(targets_service.Store().rename_key("IPv4","IP")[0])
        self.assertEqual("{!!IPv4} {!=IPv4} {IP} {=IP}",self.stored(command_id))
    def test_the_ai_run_sends_it_once_through_the_rule(self):
        self.target({"IPv4":"10.0.0.5"})
        command_id=self.made(STORED)
        ai_service.set_permission_levels({"quickrun_run":"allow","quickrun_read":"allow","terminal_read":"allow","terminal_run":"allow","chains_run":"allow"})
        self.call("quickrun_run",command_id=command_id,reason="r")
        self.assertEqual([SENT.replace("{IPv4}","10.0.0.5")],self.queued())
        terminal_service.clear_ai_requests()
        out=self.call("terminal_run",command="echo {!!x} {!=y} {!z}",reason="r")
        self.assertEqual(["echo {!x} {=y} {z}"],self.queued())
        self.assertIn("{!!word}",str(out))
        terminal_service.clear_ai_requests()
        self.assertNotIn("marks_removed",str(self.call("terminal_run",command="echo {x}",reason="r")))
        chain=playbooks_service.create_playbook("Chain")
        playbooks_service.add_step(chain,command_id,"CommandsNotes")
        with mock.patch.object(terminal_service,"start_chain",side_effect=lambda shell,items,*rest:{"items":[]}) as started:self.call("chains_run",chain_id=chain)
        self.assertEqual([SENT.replace("{IPv4}","10.0.0.5")],[item["command"] for item in started.call_args[0][1]])
    def test_a_drawn_card_is_text_already_and_is_not_read_again(self):
        token=notes_service._encode_cmd_data({"cmd_note_title":"T","category":"C","sub_category":"S","command":STORED})
        blocks=report_export.parse_rich(notes_service._cmd_card_html(token))
        self.assertEqual([SENT],[block["text"] for block in blocks if block.get("t")=="cmd"])
class LookalikeTests(Base):
    TEXT="Looks like an element but is sent as text: { IPv4 }. Use Element in the command to fill it."
    def test_the_rule(self):
        with open(os.path.join(ROOT,"tests","fixtures","element_cases.json"),encoding="utf-8") as handle:cases=json.load(handle)["lookalikes"]
        self.assertGreater(len(cases),10)
        for case in cases:self.assertEqual(case["found"],elements.lookalikes(case["text"],case["names"]),case)
        self.assertEqual([],elements.lookalikes(None,["x"]))
        self.assertEqual([],elements.lookalikes("{ IPv4 }",[]))
        self.assertEqual([],elements.lookalikes("{ IPv4 }",None))
        self.assertEqual("",elements.lookalike_text([]))
        self.assertEqual(self.TEXT,elements.lookalike_text(["{ IPv4 }"]))
    def test_every_run_by_the_ai_says_it_and_is_not_stopped(self):
        self.target({"IPv4":"10.0.0.5","Password":"s3cret-value"})
        command_id=self.made("nmap { IPv4 } {IPv4} { Nope }")
        ai_service.set_permission_levels({"quickrun_run":"allow","quickrun_read":"allow","terminal_read":"allow","terminal_run":"allow","chains_run":"allow"})
        row=next(row for row in self.call("quickrun_list",query="nmap") if row["id"]==command_id)
        self.assertEqual(self.TEXT,row["looks_like_elements"])
        self.assertIn(self.TEXT,str(self.call("quickrun_run",command_id=command_id,reason="r")))
        self.assertIn(self.TEXT,str(self.call("terminal_run",command="nmap { IPv4 }",reason="r")))
        self.assertEqual(sorted(["nmap { IPv4 } 10.0.0.5 { Nope }","nmap { IPv4 }"]),sorted(self.queued()))
        self.assertNotIn("looks_like",str(self.call("terminal_run",command="nmap {{ IPv4 }} { Nope }",reason="r")))
        chain=playbooks_service.create_playbook("Chain")
        playbooks_service.add_step(chain,command_id,"CommandsNotes")
        with mock.patch.object(terminal_service,"start_chain",side_effect=lambda shell,items,*rest:{"chain_id":"c"}):out=self.call("chains_run",chain_id=chain)
        self.assertIn(self.TEXT,str(out))
    def test_the_app_gets_the_names_and_they_stay_fresh(self):
        search=api.SearchAPI()
        self.assertEqual([],search.live_target()["names"])
        self.target({"IPv4":"1"})
        builtins=set(element_config.visible_builtin_names())
        self.assertEqual(builtins,set(search.live_target()["names"]))
        targets_service.Store().add_key("RHOST",0)
        self.assertEqual(builtins|{"RHOST"},set(search.live_target()["names"]))
    def test_the_dashboard_row_lists_them(self):
        self.target({"IPv4":"1"})
        command_id=self.made("nmap { IPv4 }")
        api.SearchAPI().set_favorites([f"CommandsNotes:{command_id}"],False)
        self.assertEqual(["{ IPv4 }"],dashboard_service.get_stats()["favorite_snippets"][0]["lookalikes"])
    def test_chain_diagrams_warn_in_the_check_and_in_the_plan_and_do_not_block(self):
        self.target({"IPv4":"1"})
        graph=flow_schema.new_graph()
        graph["nodes"].append({"id":"n2","type":"command","title":"Scan","x":300,"y":160,"config":{"commands":[{"text":"nmap { IPv4 } { Nope } ${IPv4} {{IPv4}}"},{"text":"ping {IPv4}"}]}})
        graph["edges"].append({"id":"e1","from":"n1","port":"out","to":"n2"})
        check=flow_service.validate(graph)
        self.assertEqual([(self.TEXT,"n2")],[(issue["message"],issue["node"]) for issue in check["warnings"] if issue["code"]=="looks_like_element"])
        self.assertTrue(check["ok"],check["errors"])
        self.assertIn(self.TEXT,str(flow_service.ai_validate(graph)["warnings"]))
        chain=playbooks_service.create_playbook("Chain")
        flow_service.save(chain,graph)
        plan=flow_service.plan(chain)
        self.assertEqual([["{ IPv4 }"],[]],[command["lookalikes"] for command in plan["commands"]])
        self.assertEqual("",plan["blocked"])
        info=flow_service.ai_run_info(chain)
        self.assertEqual(["{ IPv4 }"],info["lookalikes"])
class EntityTests(Base):
    def test_open_and_save_keeps_a_standalone_command_byte_for_byte(self):
        for number,text in enumerate(("echo &lt;x&gt; &amp;","curl \"http://h/?a=1&lt=2&copy=3\"","  nmap {IPv4}  ","a\r\nb","a b")):
            with self.subTest(text=text):
                command_id=self.made(text,f"T{number}")
                row=self.row(command_id)
                self.commands.update(command_id,"New title","C","S",row["command"],"","")
                self.assertEqual(text,self.stored(command_id))
                self.assertEqual("New title",self.row(command_id)["note_name"])
                self.assertEqual(row["command"],self.row(command_id)["command"])
                self.commands.update(command_id,"New title","C","S",row["command"]+" -v","","")
                self.assertEqual(row["command"]+" -v",self.stored(command_id))
    def test_saving_a_changed_text_is_never_undone(self):
        command_id=self.made("echo &lt;x&gt;")
        self.commands.update(command_id,"T","C","S","echo &amp;lt;x&amp;gt;","","")
        self.assertEqual("echo &amp;lt;x&amp;gt;",self.stored(command_id))
        self.assertEqual("echo &lt;x&gt;",self.row(command_id)["command"])
        self.commands.update(command_id,"T","C","S","echo plain","","")
        self.assertEqual("echo plain",self.stored(command_id))
    def test_a_block_with_entities_is_saved_in_its_note_and_stays_byte_for_byte(self):
        self.commands.list()
        note_id,command_id=self.note_block("echo &lt;x&gt;")
        row=self.row(command_id,"Commands")
        self.assertTrue(self.commands.update_linked(row,dict(row,cmd_note_title="New",sub_category=row["sub"])))
        self.assertEqual("echo &lt;x&gt;",self.stored(command_id,"Commands"))
        self.assertEqual("echo &lt;x&gt;",self.block_command(note_id))
        row=self.row(command_id,"Commands")
        self.assertEqual("New",row["cmd_note_title"])
        self.assertTrue(self.commands.update_linked(row,dict(row,command=row["command"]+" -v",sub_category=row["sub"])))
        self.assertEqual(("echo <x> -v","echo <x> -v"),(self.stored(command_id,"Commands"),self.block_command(note_id)))
    def test_a_rename_follows_the_rule_and_leaves_the_rest_byte_for_byte(self):
        for stored,renamed in (
            ("curl \"http://{IPv4}/?a=1&lt=2&copy={Port}\" {{Port}} {!Port} {!!Port} awk '{ {Port} }' {=Port}","curl \"http://{IPv4}/?a=1&lt=2&copy={RPort}\" {{Port}} {!Port} {!!Port} awk '{ {Port} }' {=RPort}"),
            ("a &amp;&amp; echo {Port} &notit; {Port}","a &amp;&amp; echo {RPort} &notit; {RPort}"),
            ("&semi;{Port}&semi; &#123;Port&#125; &#x7b;&#x7B;Port}}","&semi;{RPort}&semi; {RPort} &#x7b;&#x7B;Port}}"),
            ("<p>{Port} {{Port}}</p> &amp;","<p>{RPort} {{RPort}}</p> &amp;")):
            with self.subTest(stored=stored):self.assertEqual(renamed,targets_service._replace_placeholders(stored,["Port"],"RPort"))
        command_id=self.made("echo &amp; {Port} {{Port}}")
        self.assertTrue(targets_service.Store().rename_key("Port","RPort")[0])
        self.assertEqual("echo &amp; {RPort} {{Port}}",self.stored(command_id))
    def test_rich_text_of_an_old_version_is_still_renamed_as_markup(self):
        self.assertEqual("<p style=\"x\">nmap&nbsp;{IP}</p>",targets_service._replace_placeholders("<p style=\"x\">nmap&nbsp;{IPv4}</p>",["IPv4"],"IP"))
URL="curl \"http://{IPv4}/?a=1&lt=2&copy=3&reg=4&para=5&sect=6&not=7&amp=8&#64=9&notit;\" {{X}}"
class WholeEntityTests(Base):
    def filled(self):return URL.replace("{IPv4}","10.0.0.5")
    def test_only_a_whole_entity_is_decoded(self):
        for stored,shown in ((URL,URL),("&copy;&lt;&gt;&amp;&#64;&#x40;&quot;&nbsp;x","©<>&@@\" x"),("&lt&lt;&amp;lt=","&lt<&lt="),("&notit; &nosuch; &; &#; &#x; &a b;","&notit; &nosuch; &; &#; &#x; &a b;"),("&&amp;& &amp","&&& &amp"),("",""),(None,""),("&amp;copy;","&copy;")):
            with self.subTest(stored=stored):
                self.assertEqual(shown,command_text.decode(stored))
                text,places=command_text.decode_with_places(stored or "")
                self.assertEqual((shown,len(shown)+1,len(stored or "")),(text,len(places),places[-1]))
    def test_the_readers_show_the_stored_text(self):
        self.target({"IPv4":"10.0.0.5"})
        command_id=self.made(URL)
        _note_id,block_id=self.note_block(URL)
        self.assertEqual((URL,URL),(self.stored(command_id),self.stored(block_id,"Commands")))
        for rows in (self.commands.list(),api.SearchAPI().list()):self.assertEqual([URL,URL],[row["command"] for row in rows])
        self.assertEqual(self.filled(),search_service.CommandReplacer(search_service.LiveTargetContext()).apply(self.row(command_id)["command"]))
        api.SearchAPI().set_favorites([f"CommandsNotes:{command_id}",f"Commands:{block_id}"],False)
        self.assertEqual([(URL,self.filled())]*2,[(row["command"],row["resolved"]) for row in dashboard_service.get_stats()["favorite_snippets"]])
        previews=[row["preview"] for row in search_service.global_search("curl") if row["kind"]=="command"]
        self.assertEqual([URL,URL],previews)
        self.assertEqual([URL,URL],[targets_service._clean_cmd_text(text) for text in (self.stored(command_id),self.stored(block_id,"Commands"))])
        self.assertEqual(["{IPv4}"],technical.placeholders(URL))
        self.assertEqual([URL],[row["command"] for row in commands_service.CommandsExport().load()])
    def test_what_the_ai_and_the_chains_run_is_the_stored_text(self):
        self.target({"IPv4":"10.0.0.5"})
        command_id=self.made(URL)
        ai_service.set_permission_levels({"quickrun_run":"allow","quickrun_read":"allow","chains_run":"allow"})
        listed=next(row for row in self.call("quickrun_list",query="curl") if row["id"]==command_id)
        self.assertEqual((URL,self.filled()),(listed["command"],listed["resolved"]))
        self.call("quickrun_run",command_id=command_id,reason="r")
        self.assertEqual([self.filled()],self.queued())
        _note_id,block_id=self.note_block(URL)
        chain=playbooks_service.create_playbook("Chain")
        playbooks_service.add_step(chain,command_id,"CommandsNotes");playbooks_service.add_step(chain,block_id,"Commands")
        with mock.patch.object(terminal_service,"start_chain",side_effect=lambda shell,items,*rest:{"chain_id":"c"}) as started:self.call("chains_run",chain_id=chain)
        self.assertEqual([self.filled()]*2,[item["command"] for item in started.call_args[0][1]])
        self.assertEqual([self.filled()]*2,[command["resolved"] for command in flow_service.plan(chain)["commands"]])
    def test_notes_and_reports_show_the_stored_text(self):
        note_id,_block_id=self.note_block(URL)
        con=sqlite3.connect(common_db.db_path());content=con.execute("SELECT content FROM Notes WHERE id=?",(note_id,)).fetchone()[0];con.close()
        token=re.search(r"cmdcard:([\w-]+)",content).group(1)
        self.assertEqual(URL,report_service._cmd_block(token)["command"])
        self.assertEqual(URL,html.unescape(re.sub("<[^>]+>","",notes_service._cmd_card_html(token).split('<pre class="cmd-card-code">',1)[1].split("</pre>",1)[0])))
        self.assertIn(html.escape(URL,quote=False),reports_service.note_content(note_id)["html"])
        figure=reports_service._rich('<figure class="rpt-cmd"><figcaption>T</figcaption><pre>'+html.escape(URL,quote=False)+"</pre></figure>")
        self.assertEqual(figure,reports_service._rich(figure))
        self.assertIn(html.escape(URL,quote=False),reports_service.shown_rich(figure))
        for markup in (figure,reports_service.shown_rich(figure)):self.assertEqual([URL],[block["text"] for block in report_export.parse_rich(markup) if block.get("t")=="cmd"])
        loose='<figure class="rpt-cmd"><pre>a&copy=1&lt=2 &lt; {!x}</pre></figure>'
        self.assertEqual('<figure class="rpt-cmd"><pre>a&amp;copy=1&amp;lt=2 &lt; {x}</pre></figure>',reports_service.shown_rich(loose))
    def test_a_rename_keeps_the_rest_byte_for_byte(self):
        command_id=self.made(URL)
        note_id,block_id=self.note_block(URL)
        self.assertEqual({"IPv4"},set(targets_service._used_keys_from_text(URL)))
        targets_service.Store().add_key("IPv4",0)
        self.assertTrue(targets_service.Store().rename_key("IPv4","IP")[0])
        renamed=URL.replace("{IPv4}","{IP}")
        self.assertEqual((renamed,renamed,renamed),(self.stored(command_id),self.stored(block_id,"Commands"),self.block_command(note_id)))
    def test_an_edit_keeps_the_rest_of_the_text(self):
        command_id=self.made(URL)
        row=self.row(command_id)
        self.commands.update(command_id,"T","C","S",row["command"]+" -v","","")
        self.assertEqual(URL+" -v",self.stored(command_id))
        note_id,block_id=self.note_block(URL)
        row=self.row(block_id,"Commands")
        self.assertTrue(self.commands.update_linked(row,dict(row,command=row["command"]+" -v",sub_category=row["sub"])))
        self.assertEqual((URL+" -v",URL+" -v"),(self.stored(block_id,"Commands"),self.block_command(note_id)))
    def test_a_row_that_2_0_0_stored_decoded_still_belongs_to_its_block(self):
        raw="echo a=1&lt=2";old="echo a=1<=2"
        note_id,block_id=self.note_block(raw,"One");other_note,other_id=self.note_block(raw,"Two")
        con=sqlite3.connect(common_db.db_path());con.execute("UPDATE Commands SET command=? WHERE id=?",(old,block_id));con.commit();con.close()
        row=self.row(block_id,"Commands")
        self.assertEqual(old,row["command"])
        for found_for in (row,self.row(other_id,"Commands")):self.assertEqual({block_id,other_id},{found["id"] for found in commands_service._linked_command_rows(common_db.db_path(),found_for)})
        self.assertTrue(self.commands.update_linked(row,dict(row,cmd_note_title="New",sub_category=row["sub"])))
        self.assertEqual((old,raw,raw,raw),(self.stored(block_id,"Commands"),self.stored(other_id,"Commands"),self.block_command(note_id),self.block_command(other_note)))
        self.assertEqual({"New"},{found["cmd_note_title"] for found in self.commands.list()})
        row=self.row(block_id,"Commands")
        self.assertTrue(self.commands.update_linked(row,dict(row,command="echo new",sub_category=row["sub"])))
        self.assertEqual({"echo new"},{self.stored(block_id,"Commands"),self.stored(other_id,"Commands"),self.block_command(note_id),self.block_command(other_note)})
    def test_a_block_with_an_escaped_entity_is_still_found(self):
        note_id,block_id=self.note_block("echo &amp;lt;x&amp;gt; &amp;copy=1")
        row=self.row(block_id,"Commands")
        self.assertEqual("echo &lt;x&gt; &copy=1",row["command"])
        self.assertTrue(self.commands.update_linked(row,dict(row,command=row["command"]+" -v",sub_category=row["sub"])))
        self.assertEqual("echo &lt;x&gt; &copy=1 -v",self.block_command(note_id))
    def test_a_command_of_the_original_app_keeps_its_text(self):
        content="<p>&lt;C [title: Old]&gt; curl http://h/?a=1&lt=2&amp;copy=3 &lt;/C&gt;</p>"
        upgraded=notes_service.upgrade_legacy_content(content,"O")
        self.assertEqual("curl http://h/?a=1&lt=2&copy=3",notes_service._decode_cmd_data(re.search(r"cmdcard:([\w-]+)",upgraded).group(1))["command"].strip())
        self.assertEqual(["curl http://h/?a=1&lt=2&copy=3"],[found["command"] for found in commands_service._parse_cmd_blocks(command_text.decode(content))])
    def test_two_imported_commands_compare_as_they_are_stored(self):
        self.made(URL)
        export=commands_service.CommandsExport()
        plan=export.build_plan(export.rows([{"note_name":"T","category":"C","sub_category":"S","command":URL}]),export.load())
        self.assertEqual((0,1),(len(plan["new"]),len(plan["dups"])))
    def test_the_services_have_no_second_decoder(self):
        for name in ("search_service","targets_service"):
            with open(os.path.join(ROOT,"Cores","Services",name+".py"),encoding="utf-8") as handle:self.assertNotIn("html.unescape",handle.read())
if __name__=="__main__":unittest.main()
