import json,os,re,sqlite3,unittest
from types import SimpleNamespace
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Bridge import api,mcp_app_tools
from Cores.Services import ai_chat_service,ai_element_rules,ai_service,commands_service,dashboard_service,flow_engine,notes_service,playbooks_service,report_service,reports_service,search_service,targets_service,terminal_service
from Cores.Services.ai_futures.adapters import commands as futures_commands
from Cores.Services.ai_futures.converters import technical
from Cores.Services.profiles import element_config
MARKED="awk '{!print}' {File} ; echo {=u} ${!arr} {{=IPv4}}"
SENT="awk '{print}' {File} ; echo {u} ${!arr} {{IPv4}}"
def replacer(values):return search_service.CommandReplacer(SimpleNamespace(map={key.lower():value for key,value in values.items()}))
class FillTests(unittest.TestCase):
    def test_marks_never_leave_with_or_without_a_live_target(self):
        self.assertEqual(SENT,replacer({}).apply(MARKED))
        self.assertEqual("awk '{print}' /tmp/x ; echo U ${!arr} {10.0.0.5}",replacer({"File":"/tmp/x","u":"U","IPv4":"10.0.0.5","print":"never"}).apply(MARKED))
        self.assertEqual(["File","IPv4","u"],replacer({}).missing(MARKED))
        self.assertEqual([],replacer({"file":"1","U":"2","ipv4":"3"}).missing(MARKED))
    def test_a_value_never_makes_or_removes_a_mark_or_an_element(self):
        for value in ("{!x}","{=x}","{Port}","}","{","{{","\"","$"):
            fill=replacer({"IPv4":value,"Port":"80","x":"never"})
            self.assertEqual("a "+value+" {x} 80",fill.apply("a {IPv4} {!x} {Port}"))
            self.assertEqual([],fill.missing("a {IPv4} {!x} {Port}"))
    def test_unsafe_values_cover_forced_and_skip_ignored(self):
        fill=replacer({"a":"1;id","b":"2;id","c":"3;id"})
        self.assertEqual(["a","c"],fill.unsafe_values("{a} {!b} {{=c}}"))
    def test_json_and_slash_names_are_filled(self):
        self.assertEqual('curl -d \'{"ip":"10.0.0.5"}\' 10.0.0.0/24',replacer({"IPv4":"10.0.0.5","IPv4/Subnet":"10.0.0.0/24"}).apply('curl -d \'{"ip":"{IPv4}"}\' {IPv4/Subnet}'))
    def test_chain_diagrams(self):
        text='echo {!x} {=y} {IPv4} ${last.stdout} ${!keep}'
        out,missing,_warnings=flow_engine.resolve_command(text,replacer({"IPv4":"${last.stdout}","x":"never"}),{"last":{"stdout":"OUT"}},None)
        self.assertEqual("echo {x} {y} ${last.stdout} OUT ",out)
        self.assertEqual(["y"],missing)
        out,missing,_warnings=flow_engine.resolve_command(text,None,keep_tokens=True)
        self.assertEqual("echo {x} {y} {IPv4} ${last.stdout} ${!keep}",out)
        self.assertEqual(["IPv4","y"],missing)
    def test_text_that_is_shown(self):
        token=notes_service._encode_cmd_data({"cmd_note_title":"T","category":"C","sub_category":"S","description":"","tags":"","command":MARKED})
        shown=notes_service._cmd_card_html(token)
        code=shown.split('<pre class="cmd-card-code">',1)[1].split("</pre>",1)[0]
        self.assertEqual(SENT,re.sub("<[^>]+>","",code).replace("&#x27;","'"))
        self.assertIn('<span class="cmd-card-ignored">{print}</span>',code)
        self.assertIn('<span class="cmd-card-forced">{u}</span>',code)
        self.assertEqual(MARKED,notes_service._decode_cmd_data(token)["command"])
        self.assertEqual(SENT,report_service._cmd_block(token)["command"])
        self.assertEqual("<pre>"+SENT+"</pre>",reports_service._cmd_pre(notes_service,re.match("(.*)",token)))
    def test_html_in_a_marked_command_stays_escaped(self):
        code=notes_service._cmd_code_html("<img src=x> {!a} <b> {=c}")
        self.assertEqual('&lt;img src=x&gt; <span class="cmd-card-ignored">{a}</span> &lt;b&gt; <span class="cmd-card-forced">{c}</span>',code)
    def test_ai_futures(self):
        fields={"command":MARKED,"cmd_note_title":"T"}
        self.assertEqual(SENT,futures_commands.command_attributes(fields)["command"])
        self.assertEqual(["File","u","IPv4"],futures_commands.placeholders(MARKED))
        self.assertEqual(["{File}","{u}","{IPv4}"],technical.placeholders(MARKED))
        self.assertEqual(["{Host.Name}"],technical.placeholders("ping {Host.Name} {a,b} {{x.y}}"))
        self.assertEqual(["Host.Name"],futures_commands.placeholders("ping {Host.Name}"))
    def test_the_ai_element_report(self):
        self.assertEqual(["File","u","IPv4"],ai_element_rules.elements_in_commands([MARKED]))
class StoredTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.commands=api.CommandsAPI()
    def tearDown(self):
        ai_service.revoke_session_grant()
        terminal_service.clear_ai_requests()
        self.iso.stop()
    def builtins(self):return set(element_config.visible_builtin_names())
    def keys(self):return set(targets_service.Store().ordered_keys())-self.builtins()
    def command_of(self,command_id):return next(row["command"] for row in self.commands.list() if row["id"]==command_id and row["src"]=="CommandsNotes")
    def target(self,values):
        store=targets_service.Store()
        for key in values:store.add_key(key,0)
        store=targets_service.Store();store.upsert_target(None,"box","not_used",values)
        store=targets_service.Store();store.set_live_target(store.targets[0]["id"])
        return store.targets[0]["id"]
    def test_storage_lists_and_exports_keep_the_marks(self):
        command_id=self.commands.create("T","C","S",MARKED,"","")["id"]
        self.assertEqual(MARKED,self.command_of(command_id))
        self.assertEqual(MARKED,next(row["command"] for row in api.SearchAPI().list() if row["id"]==command_id))
        export=commands_service.CommandsExport();path=os.path.join(self.dir,"commands.json")
        export.export_json(path,[row for row in export.load() if row["id"]==command_id] if hasattr(export,"load") else [])
        with open(path,encoding="utf-8") as handle:self.assertEqual([MARKED],[row["command"] for row in json.load(handle)])
        self.assertEqual([MARKED],[row["command"] for row in export.parse_json(path)])
        self.commands.update(command_id,"T2","C","S",MARKED,"","")
        self.assertEqual(MARKED,self.command_of(command_id))
    def test_set_elements_lists_elements_and_forced_ones_only(self):
        self.commands.create("T","C","S","echo {A} {!B} {=C} awk '{ if(x) {D} }' {{E}} @{upstream} %{http_code} {F.G} ${H} {\"i\":\"{I}\"}","","")
        self.assertEqual({"A","C","I"},self.keys())
    def test_nothing_that_exists_today_is_deleted(self):
        existing={name:{"priority":3,"manual":False} for name in ("IPv4","print","Host.Name","DC-IP","word","!old")}
        values_path,targets_path=targets_service._paths()
        os.makedirs(os.path.dirname(values_path),exist_ok=True)
        with open(values_path,"w",encoding="utf-8") as handle:json.dump(existing,handle)
        with open(targets_path,"w",encoding="utf-8") as handle:json.dump([{"id":"t","name":"box","status":"live","values":{name:"v" for name in existing}}],handle)
        self.commands.create("T","C","S","awk '{ if(x) {print} }' {!word} {Host.Name} {DC-IP}","","")
        store=targets_service.Store()
        self.assertEqual(set(existing)|self.builtins(),set(store.ordered_keys()))
        self.assertEqual({name:"v" for name in existing},store.targets[0]["values"])
        links=targets_service._command_links_map(common_db.db_path(),include_unlinked=True)
        self.assertEqual(1,links.get("host.name"));self.assertEqual(1,links.get("dc-ip"))
        self.assertNotIn("word",links);self.assertNotIn("print",links)
        self.assertFalse(store.remove_key("Host.Name")[0])
        audit=targets_service.audit_keys()
        self.assertEqual({"IPv4","print","word","!old"},{item["key"] for item in audit["unused"]}-(self.builtins()-{"IPv4"}))
        self.assertEqual([],audit["undefined"])
    def test_rename_renames_forced_ones_and_leaves_ignored_ones(self):
        command_id=self.commands.create("T","C","S","a {IPv4} {!IPv4} {{=IPv4}} {\"ip\":\"{IPv4}\"} {{IPv4}} ${IPv4}","","")["id"]
        token=notes_service._encode_cmd_data({"cmd_note_title":"T","category":"C","sub_category":"S","command":"b {IPv4} {!IPv4} {=IPv4}"})
        con=sqlite3.connect(common_db.db_path());con.execute("INSERT INTO Notes(note_name,content) VALUES('N',?)",(f'<p>{{IPv4}} {{!IPv4}} {{=IPv4}}</p><a href="cmd:edit:{token}"><img src="cmdcard:{token}"/></a>',));con.commit();con.close()
        store=targets_service.Store()
        self.assertTrue(store.rename_key("IPv4","IP")[0])
        self.assertEqual("a {IP} {!IPv4} {{=IP}} {\"ip\":\"{IP}\"} {{IPv4}} ${IPv4}",self.command_of(command_id))
        con=sqlite3.connect(common_db.db_path());content=con.execute("SELECT content FROM Notes WHERE note_name='N'").fetchone()[0];con.close()
        self.assertIn("<p>{IP} {!IPv4} {=IP}</p>",content)
        self.assertEqual("b {IP} {!IPv4} {=IP}",notes_service._decode_cmd_data(re.search(r"cmdcard:([\w-]+)",content).group(1))["command"])
        self.assertNotIn("IPv4",self.keys())
    def test_rename_and_merge_of_older_names_still_work(self):
        command_id=self.commands.create("T","C","S","ping {Host.Name} {Other}","","")["id"]
        store=targets_service.Store();store.add_key("Host.Name",0)
        self.assertTrue(store.rename_key("Host.Name","Host")[0])
        self.assertEqual("ping {Host} {Other}",self.command_of(command_id))
        self.assertTrue(targets_service.Store().bulk_rename(["Host","{Other}"],"Box")[0])
        self.assertEqual("ping {Box} {Box}",self.command_of(command_id))
    def test_a_rename_never_makes_an_element_plain(self):
        command_id=self.commands.create("T","C","S","git log @{Ref}","","")["id"]
        self.assertTrue(targets_service.Store().rename_key("Ref","push")[0])
        self.assertEqual("git log @{=push}",self.command_of(command_id))
        self.assertEqual({"push"},self.keys())
    def test_a_mark_is_never_taken_as_a_name(self):
        store=targets_service.Store()
        for name in ("{!x}","!x","{=x}","=x"):self.assertFalse(store.add_key(name,0)[0],name)
        self.assertEqual(set(),self.keys())
    def test_removing_an_element_is_refused_while_a_forced_one_uses_it(self):
        self.commands.create("T","C","S","echo {{=A}} {!B}","","")
        store=targets_service.Store();store.add_key("B",0)
        self.assertFalse(store.remove_key("A")[0])
        self.assertTrue(store.remove_key("B")[0])
    def test_the_elements_menu_does_not_offer_plain_names(self):
        self.commands.create("T","C","S","echo {A} {!B} {C.D} {{E}}","","")
        self.assertEqual(["A"],[row["key"] for row in commands_service.target_element_rows() if row["key"] not in self.builtins()])
    def test_dashboard(self):
        command_id=self.commands.create("T","C","S","echo {A} {!B} {{=C}}","","")["id"]
        self.target({"A":"1"})
        stats=dashboard_service.get_stats()
        self.assertEqual(["C"],[item["key"] for item in stats["missing_placeholders"]["missing"]])
        self.assertEqual(2,stats["missing_placeholders"]["used_keys"])
        api.SearchAPI().set_favorites([f"CommandsNotes:{command_id}"],False)
        row=dashboard_service.get_stats()["favorite_snippets"][0]
        self.assertEqual(("echo 1 {B} {{C}}",["C"]),(row["resolved"],row["missing"]))
    def test_the_palette_shows_the_command_without_marks(self):
        self.commands.create("Marked","C","S","echo {!B}","","")
        self.assertIn("echo {B}",[row["preview"] for row in search_service.global_search("Marked")])
    def call(self,name,**arguments):
        ok,result=ai_chat_service._call_tool(name,arguments)
        self.assertTrue(ok,result)
        return result
    def queued(self):return [row["command"] for row in terminal_service.list_ai_requests(True)]
    def test_an_ai_run_queues_approves_and_audits_the_text_without_marks(self):
        self.target({"A":"1","C":"2"})
        command_id=self.commands.create("T","C","S","echo {A} {!B} {{=C}}","","")["id"]
        ai_service.set_permission_levels({"quickrun_run":"allow","quickrun_read":"allow","terminal_read":"allow","terminal_run":"allow"})
        ai_service.set_terminal_approval_mode("ask")
        listed=next(row for row in self.call("quickrun_list",query="echo") if row["id"]==command_id)
        self.assertEqual(("echo {A} {!B} {{=C}}","echo 1 {B} {2}",[]),(listed["command"],listed["resolved"],listed["missing"]))
        self.call("quickrun_run",command_id=command_id,reason="r")
        self.assertEqual(["echo 1 {B} {2}"],self.queued())
        terminal_service.clear_ai_requests()
        self.call("terminal_run",command="echo {!B} {=C} ${!x}",reason="r")
        self.assertEqual(["echo {B} {C} ${!x}"],self.queued())
        from Cores.Services import security_service
        self.assertFalse([event for event in security_service.list_audit_events(200) if re.search(r"(?<!\$)\{[!=][A-Za-z]",str(event.get("detail")))])
    def test_a_missing_value_stops_an_ai_run_only_for_elements(self):
        self.target({"A":"{Nope} {=Nope}"})
        ai_service.set_permission_levels({"quickrun_run":"allow"})
        ai_service.set_terminal_approval_mode("ask")
        fine=self.commands.create("T","C","S","echo {A} {!B}","","")["id"]
        self.call("quickrun_run",command_id=fine,reason="r")
        self.assertEqual(["echo {Nope} {=Nope} {B}"],self.queued())
        blocked=self.commands.create("T2","C","S","echo {{=Gone}}","","")["id"]
        ok,result=ai_chat_service._call_tool("quickrun_run",{"command_id":blocked,"reason":"r"})
        self.assertFalse(ok)
        self.assertEqual(["echo {Nope} {=Nope} {B}"],self.queued())
    def test_an_ai_chain_sends_the_text_without_marks(self):
        self.target({"A":"1"})
        command_id=self.commands.create("T","C","S","echo {A} {!B}","","")["id"]
        chain=playbooks_service.create_playbook("Chain")
        playbooks_service.add_step(chain,command_id,"CommandsNotes")
        ai_service.set_permission_levels({"chains_run":"allow"})
        with mock.patch.object(terminal_service,"start_chain",side_effect=lambda shell,items,*rest:{"items":[item["command"] for item in items]}) as started:
            self.call("chains_run",chain_id=chain)
        self.assertEqual(["echo 1 {B}"],[item["command"] for item in started.call_args[0][1]])
READS_BRACES=re.compile(r"""\\\{[^"'/]{0,12}(?:\[|\\w|\\s|\(|\.)|(?:===?|!==?|\bin)\s*["']\{["']|(?:indexOf|lastIndexOf|find|split)\(\s*["']\{["']|charAt\([^)]*\)\s*===?\s*["']\{["']""")
ALLOWED={
    "Cores/elements.py":"the rule itself",
    "Cores/Services/profiles/importers/recon.py":"theHarvester prints People as Python dict text; it asks if a line of tool output starts with a dict, reads no command",
    "Cores/Services/projects/activity.py":"pairs a command run with its terminal job and skips {name} or masked parts while it compares the two texts; resolves nothing",
    "Cores/Services/profiles/importers/active_directory.py":"tells BloodHound JSON from other tool output, reads no command",
    "Cores/Services/profiles/importers/cloud.py":"tells ScoutSuite JSON from other tool output, reads no command",
    "Cores/Services/profiles/importers/har.py":"tells a HAR file from other JSON, reads no command",
    "Cores/Services/profiles/importers/mobsf.py":"tells a MobSF report from other JSON, reads no command",
    "Cores/Services/report_checker.py":"{{company}} fields of report templates left in a report",
    "UI/js/components/command-builder-data.js":"finds the {Element} tokens the builder itself put in a saved template; resolves through LoyaElements",
    "UI/js/pages/notes_glossary.js":"skips glossary words inside a {placeholder} of the note text; resolves nothing",
    "Cores/Services/history_chain.py":"history to chain: finds text already inside a placeholder, a ${value} or [redacted] so a typed value is never swapped inside it, and spots secret placeholders; resolves nothing",
    "UI/js/components/elements.js":"the rule itself",
    "Cores/Services/ai_futures/processors/restricted.py":"asks if a whole value is only a placeholder, reads no command",
    "Cores/Services/ext_connections_service.py":"finds JSON in the output of a program",
    "Cores/Services/flow_engine.py":"${name} values of a chain, another language than elements",
    "Cores/Services/flow_nodes.py":"${name} values in a calculation",
    "Cores/Services/flow_rules.py":"${name} values of a chain",
    "Cores/Services/hash_identify.py":"LDAP hash prefixes such as {SSHA}",
    "Cores/Services/reports_service.py":"{{company}} fields of report templates",
    "Cores/Services/report_export.py":"{{company}} fields of report templates",
    "Cores/Services/report_export_word_template.py":"{{client}} and {{#findings}} placeholders inside imported Word templates, not LOYA elements",
    "Cores/Services/terminal_service.py":"the fork bomb rule and whole-value checks of found credentials",
    "UI/js/components/flow-inspector.js":"reads the branches of a PowerShell script",
    "UI/js/components/flow-model.js":"fills the summary line of a node type from its own settings",
    "UI/js/components/flow-rules.js":"${name} values of a chain and the regular expression guard",
    "UI/js/components/terminal.js":"the fork bomb rule",
    "UI/js/pages/commands.js":"suggests a name while the user types after {",
    "UI/js/pages/reporting_core.js":"{{company}} fields of report templates",
    "Cores/Services/parsers/gobuster.py":"tells JSON output from text output, reads no command",
    "UI/js/components/scope-guard.js":"reads the JSON evaluation at the end of a scope check error, reads no command"}
GONE=("snipIterPlaceholders","miniIterPlaceholders","snipResolveCommand","notesPhIsCandidate","_iter_placeholders","_iter_brace_keys","_missing_placeholders(text","_placeholder_spans","PLACEHOLDER_PATTERN","_MISSING_RE")
class OneReaderTests(unittest.TestCase):
    def sources(self):
        for top,ending in (("Cores",".py"),("UI/js",".js")):
            for folder,_folders,files in os.walk(os.path.join(ROOT,*top.split("/"))):
                for name in files:
                    if not name.endswith(ending):continue
                    path=os.path.join(folder,name)
                    with open(path,encoding="utf-8") as handle:yield os.path.relpath(path,ROOT).replace(os.sep,"/"),handle.read()
    def test_no_other_file_reads_braces_in_a_command(self):
        found={path for path,text in self.sources() if any(READS_BRACES.search(line) for line in text.split("\n"))}
        self.assertEqual(set(),found-set(ALLOWED),"use LoyaElements or Cores/elements.py, or add the file with its reason")
        self.assertEqual(set(),set(ALLOWED)-found,"these reasons are not needed any more")
        self.assertTrue(all(ALLOWED.values()))
    def test_the_old_readers_are_gone(self):
        left=[(path,name) for path,text in self.sources() for name in GONE if name in text]
        self.assertEqual([],left)
if __name__=="__main__":unittest.main()
