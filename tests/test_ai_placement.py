import os,re,unittest
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Bridge import api
from Cores.Bridge import mcp_server
from Cores.Services import ai_service as ai
from Cores.Services import ai_chat_service as chat
from Cores.Services import ai_element_rules as elements
from Cores.Services import ai_placement as placement
from Cores.Services import ai_workspace_rules as rules
from Cores.Services import archive_service as archive
from Cores.Services import ext_agents_service as ext
from Cores.Services import notes_service as ns
from Cores.Services import templates_service as templates
def call(tool_name,**arguments):
    ok,result=chat._call_tool(tool_name,arguments)
    if not ok:raise AssertionError(f"{tool_name} failed: {result}")
    return result
def error_of(tool_name,**arguments):
    ok,result=chat._call_tool(tool_name,arguments)
    if ok:raise AssertionError(f"{tool_name} should have failed: {result}")
    return str(result)
class PlacementCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.absolute=ns._abs
        ns._abs=lambda *parts:os.path.join(self.isolated.dir,*(parts[1:] if parts and parts[0]=="Data" else parts))
        ai.revoke_session_grant()
        placement._batches.clear()
        self.clock=1000.0
        self.now=placement._now
        placement._now=lambda:self.clock
    def tearDown(self):
        placement._now=self.now
        placement._batches.clear()
        ai.revoke_session_grant()
        ns._abs=self.absolute
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.isolated.stop()
    def group_of(self,note_id):return ns.note_by_id(note_id)["group_name"]
class MeaningTests(unittest.TestCase):
    def test_names_match_by_case_and_meaning(self):
        self.assertEqual("Active Directory",placement.match_name("AD",["Web","Active Directory"]))
        self.assertEqual("web",placement.match_name("Web Applications",["web"]))
        self.assertEqual("PrivEsc",placement.match_name("privilege escalation",["PrivEsc"]))
        self.assertEqual("Port scans",placement.match_name("port_scan",["Port scans"]))
        self.assertEqual("Windows",placement.match_name("win",["Windows"]))
        self.assertEqual("AD",placement.match_name("AD",["Active Directory","AD"]))
    def test_different_names_do_not_match(self):
        for wanted,existing in (("C","C++"),("C++","C#"),("DNS","DN"),("SMB","SSH"),("Linux","Windows"),("Web","Webhooks"),("Windows PrivEsc","Linux PrivEsc"),("資料","安全")):
            self.assertIsNone(placement.match_name(wanted,[existing]),wanted)
class NotePlacementTests(PlacementCase):
    def test_category_and_sub_category_make_one_group_path(self):
        made=call("notes_create",name="Kerberoasting",content="<p>x</p>",category="Active Directory",sub_category="Kerberos")
        self.assertEqual("Active Directory/Kerberos",self.group_of(made["id"]))
        self.assertEqual({"group":"Active Directory/Kerberos","category":"Active Directory","sub_category":"Kerberos","new_category":True},made["placement"])
        tree=[row["group_name"] for row in call("notes_groups")]
        self.assertIn("Active Directory/Kerberos",tree)
    def test_an_existing_category_is_reused_by_case_and_meaning(self):
        call("notes_create",name="First",content="<p>x</p>",category="Active Directory",sub_category="Kerberos attacks")
        second=call("notes_create",name="Second",content="<p>x</p>",category="AD",sub_category="kerberos attack")
        self.assertEqual("Active Directory/Kerberos attacks",self.group_of(second["id"]))
        self.assertFalse(second["placement"]["new_category"])
        self.assertEqual("AD/kerberos attack",second["placement"]["asked"])
        third=call("notes_create",name="Third",content="<p>x</p>",group="active directory / Delegation")
        self.assertEqual("Active Directory/Delegation",self.group_of(third["id"]))
    def test_an_existing_spelling_with_spaces_is_kept(self):
        api.NotesAPI().save(None,"Old","ACME / External","<p>x</p>",[],"")
        made=call("notes_create",name="New",content="<p>x</p>",category="acme",sub_category="external")
        self.assertEqual("ACME / External",self.group_of(made["id"]))
    def test_group_and_category_must_agree(self):
        self.assertIn("different places",error_of("notes_create",name="x",content="<p>x</p>",group="Web",category="AD"))
        self.assertIn("needs a category",error_of("notes_create",name="x",content="<p>x</p>",sub_category="Kerberos"))
        made=call("notes_create",name="x",content="<p>x</p>",group="AD/Kerberos",category="AD",sub_category="Kerberos")
        self.assertEqual("AD/Kerberos",self.group_of(made["id"]))
    def test_a_group_with_a_slash_stays_whole_when_nesting_is_off(self):
        ns.set_sidebar_pref("nested",False)
        made=call("notes_create",name="x",content="<p>x</p>",group="TCP / UDP")
        self.assertEqual("TCP / UDP",self.group_of(made["id"]))
    def test_a_note_without_a_category_says_so(self):
        made=call("notes_create",name="Loose",content="<p>x</p>")
        self.assertIn("No category was given",made["placement"]["note"])
    def test_archived_categories_are_not_revealed(self):
        hidden=call("notes_create",name="Old",content="<p>x</p>",category="Active Directory")["id"]
        archive.archive("notes",[hidden],"manual")
        made=call("notes_create",name="New",content="<p>x</p>",category="AD")
        self.assertEqual("AD",self.group_of(made["id"]))
        self.assertTrue(made["placement"]["new_category"])
    def test_move_and_update_use_the_same_placement(self):
        first=call("notes_create",name="One",content="<p>x</p>",category="Active Directory")["id"]
        other=call("notes_create",name="Two",content="<p>x</p>",category="Loose")["id"]
        moved=call("notes_move",note_id=other,category="ad",sub_category="Kerberos")
        self.assertEqual("Active Directory/Kerberos",self.group_of(other))
        self.assertEqual("Active Directory/Kerberos",moved["group"])
        call("notes_update",note_id=first,name="One",content="<p>y</p>",group="active directory")
        self.assertEqual("Active Directory",self.group_of(first))
        call("notes_move",note_id=other,group="")
        self.assertEqual("",self.group_of(other))
    def test_group_create_makes_sub_categories_and_names_similar_ones(self):
        self.assertEqual("Active Directory",call("notes_group_create",name="Active Directory")["group"])
        made=call("notes_group_create",name="Kerberos",parent="AD")
        self.assertEqual("Active Directory/Kerberos",made["group"])
        similar=call("notes_group_create",name="AD")
        self.assertEqual({"group":"AD","similar":"Active Directory"},{key:similar[key] for key in ("group","similar")})
        self.assertEqual("AD",self.group_of(call("notes_create",name="x",content="<p>x</p>",category="AD")["id"]))
class CommandPlacementTests(PlacementCase):
    def command(self,name,category,sub_category):return call("commands_create",note_name=name,category=category,sub_category=sub_category,command="nmap {IPv4}")
    def row(self,command_id):return next(row for row in call("commands_list") if row["id"]==command_id)
    def test_commands_reuse_category_and_sub_category(self):
        self.command("one","Active Directory","Kerberos")
        second=self.command("two","ad","kerberos")
        self.assertEqual(("Active Directory","Kerberos"),(self.row(second["id"])["category"],self.row(second["id"])["sub"]))
        self.assertEqual({"category":"Active Directory","sub_category":"Kerberos","new_category":False,"asked":"ad/kerberos"},second["placement"])
    def test_a_new_command_category_takes_the_spelling_of_the_note_category(self):
        call("notes_create",name="One",content="<p>x</p>",category="Active Directory")
        self.assertEqual("Active Directory",self.command("one","AD","Kerberos")["placement"]["category"])
    def test_note_names_are_not_used_without_notes_read(self):
        call("notes_create",name="One",content="<p>x</p>",category="Active Directory")
        ai.set_permission_levels({"notes_read":"deny"})
        self.assertEqual("AD",self.command("one","AD","Kerberos")["placement"]["category"])
    def test_a_path_in_the_category_is_split(self):
        self.assertEqual(("AD","Kerberos"),tuple(self.command("one","AD / Kerberos","")["placement"][key] for key in ("category","sub_category")))
    def test_archived_commands_do_not_give_away_their_category(self):
        made=self.command("one","Active Directory","Kerberos")
        archive.archive("commands",[{"id":made["id"],"src":"CommandsNotes"}],"manual")
        self.assertEqual("AD",self.command("two","AD","Kerberos")["placement"]["category"])
    def test_update_and_command_blocks_use_the_same_placement(self):
        first=self.command("one","Active Directory","Kerberos");second=self.command("two","Web","Fuzzing")
        call("commands_update",cmd_id=second["id"],note_name="two",category="AD",sub_category="kerberos",command="x {IPv4}")
        self.assertEqual("Active Directory",self.row(second["id"])["category"])
        block=call("notes_command_block_html",command="x {IPv4}",cmd_note_title="t",category="ad",sub_category="kerberos")
        data=ns._decode_cmd_data(re.search(r"cmdcard:([A-Za-z0-9_-]+)",block).group(1))
        self.assertEqual(("Active Directory","Kerberos"),(data["category"],data["sub_category"]))
        self.assertTrue(first)
    def test_a_command_block_takes_at_most_five_tags(self):
        five=call("notes_command_block_html",command="x",tags="a, b, c, d, e")
        self.assertIn("at most 5",error_of("notes_command_block_html",command="x",tags="a, b, c, d, e, f"))
        self.assertIn("at most 5",error_of("notes_command_block_html",command="x",tags=["a","b","c","d","e","f"]))
        self.assertEqual(1,call("notes_create",name="Five",content="<p>x</p>"+five)["command_count"])
        old=api.NotesAPI()
        block=ns._cmd_card_token_html({"cmd_note_title":"t","category":"c","sub_category":"s","tags":"a,b,c,d,e,f","command":"x"})
        self.assertIn("at most 5",error_of("notes_create",name="Six",content=block))
        self.assertIn("at most 5",error_of("notes_append",note_id=call("notes_create",name="Page",content="<p>x</p>")["id"],content=block))
        self.assertEqual([],[note for note in old.list() if note["note_name"]=="Six"])
    def test_an_old_block_with_more_tags_survives_get_and_update(self):
        block=ns._cmd_card_token_html({"cmd_note_title":"t","category":"c","sub_category":"s","tags":"a,b,c,d,e,f","command":"x"})
        note_id=ns.save_note(ns._db_path(),None,"Old","",block,None,"")[0]
        shown=call("notes_get",note_id=note_id)["content_html"]
        self.assertEqual(1,call("notes_update",note_id=note_id,name="Old",content="<h2>New</h2>"+shown)["command_count"])
        self.assertIn(block,ns.note_by_id(note_id)["content"])
    def test_one_tag_limit_for_the_editor_the_tools_and_the_rules(self):
        self.assertIs(ns.CMD_BLOCK_TAGS_MAX,rules.CMD_BLOCK_TAGS_MAX)
        limit=f"at most {ns.CMD_BLOCK_TAGS_MAX} tags"
        self.assertIn(limit,rules.workspace_text())
        self.assertIn(limit,{tool.name:tool.description for tool in chat._list_tools()}["notes_command_block_html"])
        self.assertIn(limit,templates.ai_notes_template())
        self.assertIn(limit,next(source["data"].decode("utf-8") for source in ext.bundled_skill_sources() if source["name"]=="loya-notes"))
        for path in ("Cores/Services/ai_workspace_rules.py","Cores/Bridge/mcp_note_tools.py"):
            with open(os.path.join(ROOT,*path.split("/")),encoding="utf-8") as handle:self.assertNotRegex(handle.read(),r"TAGS_MAX\s*=")
class BatchTests(PlacementCase):
    def note(self,name,category="",sub_category=""):return call("notes_create",name=name,content="<p>x</p>",category=category,sub_category=sub_category)
    def test_one_category_with_sub_categories_is_not_scattered(self):
        for name,sub in (("Kerberoasting","Kerberos"),("ACL abuse","ACL"),("Overview","")):
            self.assertNotIn("scattered",self.note(name,"Active Directory",sub)["placement"])
        made=call("commands_create",note_name="rubeus",category="AD",sub_category="Kerberos",command="Rubeus.exe {IPv4}")
        self.assertNotIn("scattered",made["placement"])
    def test_a_batch_over_several_categories_is_reported_until_it_is_fixed(self):
        self.note("Kerberoasting","Active Directory")
        second=self.note("NTLM relay","Relay attacks")
        self.assertEqual(["Active Directory","Relay attacks"],second["placement"]["scattered"]["categories"])
        self.assertEqual({"Kerberoasting","NTLM relay"},{item["name"] for item in second["placement"]["scattered"]["items"]})
        fixed=call("notes_move",note_id=second["id"],category="Active Directory",sub_category="Relay")
        self.assertNotIn("scattered",fixed["placement"])
        command=call("commands_create",note_name="responder",category="LLMNR",sub_category="General",command="responder -I {Interface}")
        self.assertEqual(["Active Directory","LLMNR"],command["placement"]["scattered"]["categories"])
        cleared=call("commands_update",cmd_id=command["id"],note_name="responder",category="Active Directory",sub_category="LLMNR",command="responder -I {Interface}")
        self.assertNotIn("scattered",cleared["placement"])
    def test_archived_items_are_left_out_of_the_batch_report(self):
        hidden=self.note("Secret merger","Mergers")
        archive.archive("notes",[hidden["id"]],"manual")
        self.note("Kerberoasting","Active Directory")
        report=self.note("NTLM relay","Relay attacks")["placement"]["scattered"]
        self.assertEqual(["Active Directory","Relay attacks"],report["categories"])
        self.assertNotIn("Secret merger",str(report))
    def test_a_note_without_a_category_counts_as_scattered(self):
        self.note("Kerberoasting","Active Directory")
        self.assertEqual(["Active Directory",placement.UNGROUPED],self.note("Loose")["placement"]["scattered"]["categories"])
    def test_a_new_request_and_an_old_batch_start_fresh(self):
        self.note("Kerberoasting","Active Directory")
        placement.start_batch()
        self.assertNotIn("scattered",self.note("XSS","Web")["placement"])
        self.clock+=placement.BATCH_SECONDS+1
        self.assertNotIn("scattered",self.note("Pivot","Pivoting")["placement"])
    def test_the_in_app_chat_starts_a_batch_per_message(self):
        self.note("Kerberoasting","Active Directory")
        with self.assertRaises(ValueError):chat.send_message("nope",[],"hello")
        self.assertTrue(placement._batches)
        original=chat.chat_openai_compatible
        providers=chat._ai_svc.get_providers
        chat.chat_openai_compatible=lambda *arguments,**keywords:[]
        chat._ai_svc.get_providers=lambda:{"ollama":{"enabled":True,"host":"localhost","port":1,"model":"fake"}}
        try:chat.send_message("ollama",[],"make notes about web")
        finally:
            chat.chat_openai_compatible=original
            chat._ai_svc.get_providers=providers
        self.assertFalse(placement._batches)
    def test_batches_of_two_clients_are_separate(self):
        self.note("Kerberoasting","Active Directory")
        token=ai.set_client({"id":"other","label":"Other","provider":"claude","session_id":"s1"})
        try:made=placement.record("note",99,"XSS",{"category":"Web"})
        finally:ai.reset_client(token)
        self.assertNotIn("scattered",made)
        self.assertEqual(2,len(placement._batches))
    def test_the_batch_memory_is_bounded(self):
        for number in range(placement.BATCH_MAX+20):placement.record("note",number,"n",{"category":"A"})
        self.assertEqual(placement.BATCH_MAX,len(placement._batches[""]))
        for number in range(placement.OWNERS_MAX+20):
            token=ai.set_client({"id":f"c{number}"})
            try:placement.record("note",1,"n",{"category":"A"})
            finally:ai.reset_client(token)
        self.assertEqual(placement.OWNERS_MAX,len(placement._batches))
class RuleTextTests(PlacementCase):
    def test_every_place_the_ai_reads_has_the_rules(self):
        server=mcp_server.build_server()
        for text in (server.instructions,chat.BASE_SYSTEM_PROMPT,ext.system_prompt("claude"),ext.system_prompt("codex"),ext.codex_stdin("x",None)):
            for rule in (rules.organize_rule_text(),rules.link_rule_text(),rules.workspace_text()):self.assertIn(rule,text)
        self.assertLess(server.instructions.index(mcp_server._framing.DATA_RULE),server.instructions.index(rules.organize_rule_text()))
        tools={tool.name:tool.description for tool in chat._list_tools()}
        for name in ("notes_create","notes_index_create","notes_group_create","commands_create"):self.assertIn(rules.ORGANIZE_SHORT,tools[name],name)
        for name in ("notes_create","notes_update","notes_append"):self.assertIn(rules.LINK_SHORT,tools[name],name)
        skills={source["name"]:source["data"].decode("utf-8") for source in ext.bundled_skill_sources()}
        for name in ("loya-basics","loya-notes"):
            self.assertIn(rules.organize_rule_markdown(),skills[name],name)
            self.assertIn(rules.link_rule_markdown(),skills[name],name)
        self.assertIn(rules.workspace_markdown(),skills["loya-basics"])
        for name,text in skills.items():
            for marker in (rules.ORGANIZE_MARKER,rules.LINK_MARKER,rules.WORKSPACE_MARKER):self.assertNotIn(marker,text,name)
    def test_the_note_prompt_and_the_templates_have_the_rules(self):
        for kind in ("notes","commands"):self.assertIn(rules.ORGANIZE_TEMPLATE,templates.ai_template_text(kind),kind)
        self.assertIn(rules.LINK_TEMPLATE,templates.ai_template_text("notes"))
        call("notes_create",name="x",content="<p>x</p>",category="Recon")
        self.assertIn("Existing note groups (Category/Sub Category): Recon.",templates.ai_template_text("notes"))
        ai.set_permission_levels({"notes_read":"deny"})
        self.assertNotIn("Existing note groups",templates.ai_template_text("notes"))
        self.assertEqual(templates.ai_notes_template(),templates._read_ai_template_file("notes"))
        self.assertEqual(templates.ai_commands_template(),templates._read_ai_template_file("commands"))
        import asyncio
        result=asyncio.run(chat._get_server().get_prompt("loya-note-from-output",{"output":"x"}))
        text="\n".join(str(getattr(message.content,"text","")) for message in result.messages)
        self.assertIn(rules.ORGANIZE_SHORT,text)
        self.assertIn(rules.LINK_SHORT,text)
    def test_the_shipped_template_archive_matches_the_templates(self):
        import zipfile
        with zipfile.ZipFile(os.path.join(ROOT,"AI Template","LOYA_AI_Templates.zip")) as bundle:
            for kind,name in (("notes","Notes_AI_Template.md"),("commands","Commands_AI_Template.md"),("targets","Targets_AI_Template.md"),("target_values","TargetValues_AI_Template.md")):
                self.assertEqual(templates._read_ai_template_file(kind),bundle.read(name).decode("utf-8").replace("\r\n","\n"),kind)
    def test_rule_texts_name_only_tools_that_exist_and_have_no_long_dashes(self):
        names={tool.name for tool in chat._list_tools()}
        skills=[source["data"].decode("utf-8") for source in ext.bundled_skill_sources()]
        texts=[rules.all_rules_text(),rules.ORGANIZE_SHORT,rules.LINK_SHORT,rules.ORGANIZE_TEMPLATE,rules.LINK_TEMPLATE]
        for text in texts:self.assertNotRegex(text,"[\u2013\u2014]")
        prefixes=("notes","commands","targets","reports","report","findings","evidence","parameter","quickrun","chains","chain","loot","cve","terminal","tags","recycle","app","audit","settings","dashboard","target")
        known=names|{"report_id","chain_id","chain_ids","command_id","run_id","chains_on_conflict","report_create","target_update","cve_id","notes_in_recycle_bin"}
        for text in texts+skills:
            for word in re.findall(r"`?\b([a-z]+(?:_[a-z0-9]+)+)\b",text):
                if word.split("_")[0] in prefixes:self.assertTrue(word in known,word)
    def test_the_element_rule_module_expands_every_marker(self):
        text=elements.expand_skill_text("\n".join((elements.SKILL_MARKER,rules.ORGANIZE_MARKER,rules.LINK_MARKER,rules.WORKSPACE_MARKER)))
        self.assertNotIn("<!--",text)
    def test_findings_take_cvss4_and_attack_techniques(self):
        report=call("reports_create",title="R")["id"]
        finding=call("findings_add",report_id=report,title="Brute force",cvss_vector="CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N",attack=["T1110.003"])
        self.assertEqual("critical",finding["severity"])
        self.assertEqual(["T1110.003"],[technique["id"] for technique in finding["attack"]])
    def test_the_archive_tool_tells_the_truth_about_notes_get(self):
        made=call("notes_create",name="x",content="<p>x</p>",category="A")["id"]
        call("notes_archive",note_ids=[made])
        self.assertIn("archived",error_of("notes_get",note_id=made))
        self.assertIn("refuses an archived note",{tool.name:tool.description for tool in chat._list_tools()}["notes_archived_list"])
    def test_permissions_did_not_widen(self):
        fresh={"notes_add":"allow","notes_read":"allow","notes_edit":"allow","notes_delete":"deny","commands_delete":"deny","targets_secrets":"deny","audit_read":"deny","terminal_run":"deny","chains_run":"deny","quickrun_edit":"ask"}
        self.assertEqual(fresh,{key:ai._DEFAULT_LEVELS[key] for key in fresh})
        self.assertEqual(144+2+3+3+15+18+2+14-3+1+1+1+3+2+11+1+1+3+1+5,len({tool for tools in ai.PERMISSION_TOOL_MAP.values() for tool in tools}))
        self.assertEqual(("allow","allow","allow","deny"),tuple(ai._DEFAULT_LEVELS[key] for key in ("projects_read","projects_add","projects_edit","projects_delete")))
        self.assertEqual(("deny","ask"),(ai._DEFAULT_LEVELS["teamchat_read"],ai.preset_levels("full")["teamchat_read"]))
class ToolRoundTests(PlacementCase):
    def test_the_in_app_ai_has_enough_rounds_for_a_set_of_notes_and_an_index(self):
        replies=[("notes_groups",{})]+[("notes_create",{"name":f"Part {number}","content":"<p>x</p>","category":"Topic","sub_category":f"Sub {number}"}) for number in range(1,9)]+[("notes_index_create",{"name":"Topic index","list_category":"Topic"})]
        sent=[]
        def fake_post(url,body,headers=None,timeout=120):
            sent.append(body)
            if len(sent)>len(replies):return {"choices":[{"message":{"content":"done"}}]}
            name,arguments=replies[len(sent)-1]
            import json
            return {"choices":[{"message":{"tool_calls":[{"id":f"t{len(sent)}","type":"function","function":{"name":name,"arguments":json.dumps(arguments)}}]}}]}
        original=chat._http_post_json
        chat._http_post_json=fake_post
        try:
            history=chat.chat_openai_compatible("http://localhost:1","fake",[{"role":"user","content":"make notes about Topic and an index"}])
            self.assertEqual("done",history[-1]["content"])
            index=next(note for note in ns._load_notes(ns._db_path()) if note["note_name"]=="Topic index")
            self.assertEqual("Topic",index["group_name"])
            self.assertEqual(8,len(re.findall("notelink:",index["content"])))
        finally:chat._http_post_json=original
class KnowledgeTests(PlacementCase):
    def test_the_texts_describe_the_2_0_1_app(self):
        text=rules.workspace_text()
        for part in ("Commands: one tab","Fill for live target","favorite","Manual order","Commands, Targets, Quick Space and Terminal","notes_group_delete","notes_groups_reorder","notes_reorder"):self.assertIn(part,text)
        for path,parts in (("UI/js/pages/commands.js",("Fill for live target",)),("UI/js/pages/notes_sidebar.js",("Manual order",)),("UI/windows/mini.html",("Commands","Targets","Quick Space","Terminal"))):
            with open(os.path.join(ROOT,*path.split("/")),encoding="utf-8") as handle:source=handle.read()
            for part in parts:self.assertIn(part,source,path)
    def test_an_ai_change_to_the_favorites_refreshes_the_commands_page(self):
        from Cores.Bridge import mcp_app_tools
        self.assertEqual("commands",mcp_app_tools._PAGE_FOR_KIND["quickrun"])
        with open(os.path.join(ROOT,"UI","windows","main.html"),encoding="utf-8") as handle:pages=set(re.findall(r'class="page(?: active)?" data-page="([a-z]+)"',handle.read()))
        for kind,page_name in mcp_app_tools._PAGE_FOR_KIND.items():self.assertIn(page_name,pages,kind)
class MergeTests(PlacementCase):
    def ids(self,group):
        rows=ns._with_order(lambda cur:ns._note_order.order_note_rows(ns._note_order.note_rows(cur,group)))
        return [row[0] for row in rows]
    def test_new_moved_and_indexed_notes_go_last_in_manual_order(self):
        first=call("notes_create",name="B",content="<p>x</p>",category="AD")["id"]
        second=call("notes_create",name="C",content="<p>x</p>",category="AD")["id"]
        other=call("notes_create",name="A0",content="<p>x</p>",category="Web")["id"]
        ns.start_manual_order([second,first],["AD","Web"])
        api.NotesAPI().reorder_notes("AD",[second,first])
        third=call("notes_create",name="A",content="<p>x</p>",category="ad")["id"]
        self.assertEqual([second,first,third],self.ids("AD"))
        api.NotesAPI().sidebar()
        call("notes_move",note_id=other,category="AD")
        index=call("notes_index_create",list_category="AD")["id"]
        self.assertEqual([second,first,third,other,index],self.ids("AD"))
        call("notes_update",note_id=second,name="C2",content="<p>y</p>",group="AD")
        self.assertEqual([second,first,third,other,index],self.ids("AD"))
    def test_folds_links_and_a_pending_link_work_together(self):
        page=call("notes_create",name="Page",content="<h2>[[Later]]</h2><p>text [[Later|go]]</p>",category="AD")["id"]
        bridge=api.NotesAPI()
        self.assertTrue(bridge.set_folds(page,[[2,"Later",0]]))
        self.assertIn('<h2 data-collapsed="1">',ns.note_by_id(page)["content"])
        later=call("notes_create",name="Later",content="<p>x</p>",category="AD")
        self.assertEqual([page],[row["id"] for row in later["links"]["now_working_in"]])
        content=ns.note_by_id(page)["content"]
        self.assertIn('<h2 data-collapsed="1"><a class="note-link-button"',content)
        self.assertEqual([later["id"]]*2,[ns._decode_note_link_data(token)["note_id"] for token in re.findall(r"notelink:([A-Za-z0-9_-]+)",content)])
        shown=call("notes_get",note_id=page)
        self.assertEqual("unchanged",call("notes_update",note_id=page,name="Page",content=shown["content_html"],group="AD")["action"])
        self.assertTrue(bridge.set_folds(page,[]))
        self.assertEqual(2,ns.note_by_id(page)["content"].count("note-link-button"))
if __name__=="__main__":unittest.main()
