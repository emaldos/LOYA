import json,os,random,unicodedata,unittest
from collections import Counter
import test_ai_elements as shared
from test_ai_elements import Operator,ai,ai_elements,call,commands,common_db,elements,error_of,ns,playbooks,terminal
from Cores import doc_store
from Cores.Services import ai_note_links as links
from Cores.Services import flow_service
from Cores.Services import semantic_search_service as semantic
WORDS=("{!a}","{=a}","{a}","{!b}","{b}","{=b}","{!!a}","{!=b}","{IPv4}","{!IPv4}"," ","\n","x","| jq","'",'"',"{{ ","}}",":","$","{","}")
COMMAND_WORDS=("{!a}","{=a}","{a}","{!b}","{b}"," | ","x","'","{{ {=a} }}","{!!a}")
def text_of(pick,words=WORDS,size=10):return "".join(pick.choice(words) for _count in range(pick.randint(1,size)))
def marks(text):return Counter((span["key"],span["kind"]) for span in elements.tokens(text) if span["kind"]!="element")
def all_marks(texts):return sum((marks(text) for text in texts),Counter())
def balance(before,result,after):
    count=Counter(before)
    count.subtract((item["name"],item["from"]) for item in result.get("marks_changed",[]) if item["from"]!="not in the old text")
    count.update((item["name"],item["to"]) for item in result.get("marks_changed",[]) if item["to"]!="not in the new text")
    count.subtract(after)
    return {key:value for key,value in count.items() if value}
def visible(text):return not any(unicodedata.category(char) in ("Cc","Cf","Zl","Zp","Co","Cs") and char not in "\n\t" for char in text)
class MatchTests(unittest.TestCase):
    def test_no_mark_goes_or_comes_silently(self):
        pick=random.Random(11)
        for _round in range(6000):
            old=text_of(pick)
            base=pick.choice((old,elements.plain(old),elements.plain(old),text_of(pick)))
            place=pick.randint(0,len(base));new=base[:place]+pick.choice(WORDS+("",))+base[min(len(base),place+pick.choice((0,0,1,3))):]
            made,kept,changed=ai_elements.keep_marks(old,new)
            self.assertEqual({},balance(marks(old),{"marks_changed":changed},marks(made)),ascii((old,new,made,kept,changed)))
            if not any(item["kind"]=="literal" for item in kept):self.assertEqual(elements.plain(new),elements.plain(made),ascii((old,new,made)))
    def test_the_shown_text_brings_every_mark_back(self):
        pick=random.Random(12)
        for _round in range(3000):
            old=text_of(pick)
            made,kept,changed=ai_elements.keep_marks(old,elements.plain(old))
            self.assertEqual((old,[],len(kept)),(made,changed,sum(marks(old).values()) if old!=elements.plain(old) else 0),ascii(old))
    def test_escaped_text_never_becomes_a_mark(self):
        pick=random.Random(13)
        for _round in range(3000):
            old="a "+text_of(pick,("{!!a}","{!=b}","{!!!c}"," ","x","'"),6)+" z"
            shown=elements.plain(old);place=pick.randint(0,len(shown))
            for new in (shown,shown+" more","new "+shown,shown[:place]+" q "+shown[place:]):
                made,_kept,changed=ai_elements.keep_marks(old,new)
                if new==shown:self.assertEqual((old,[]),(made,changed))
                self.assertEqual([],[span for span in elements.parse(made) if span["kind"]!="element"],ascii((old,new,made)))
    def test_a_mark_is_kept_only_between_unchanged_text(self):
        cases=(("jq '{!name}' f","jq '{name}' f | head","jq '{!name}' f | head"),("jq '{!name}' f","sudo jq '{name}' f","sudo jq '{!name}' f"),("jq '{!name}' f","useradd '{name}'","useradd '{name}'"),("echo {!x}","echo {x}y","echo {x}y"),("echo {!x}","echo {x} y","echo {x} y"),("{!x} a","b {x} a","b {x} a"),("a {!x} b","a {x}c b","a {x}c b"),("a {!x} {x} b","a {x} b","a {x} b"),("a {!x} b","a {X} b","a {X} b"),("a {!x} b c","a {x} b {x} c","a {!x} b {x} c"),("a {!!x} b","a {!x} b c","a {!!x} b c"),("a {!x} b","a {x} b a {x} b","a {x} b a {x} b"))
        for old,new,stored in cases:
            with self.subTest(old=old,new=new):
                made,kept,changed=ai_elements.keep_marks(old,new)
                self.assertEqual(stored,made)
                self.assertEqual((1,0) if stored!=new else (0,1),(len(kept),len(changed)))
    def test_a_kept_mark_and_an_added_one_are_both_listed(self):
        made,kept,changed=ai_elements.keep_marks("a {!x} b","a {x} b {!y} c")
        self.assertEqual(("a {!x} b {!y} c",["x"],[("y","not in the old text","ignored")]),(made,[item["name"] for item in kept],[(item["name"],item["from"],item["to"]) for item in changed]))
    def test_over_the_limits_only_the_lists_are_compared(self):
        for old,new in (("{!a} "+"x"*20001,"{a} "+"x"*20001+" y"),("b {!a} "+"{q} "*50,"b {a} "+"{q} "*50+"y"),("b {!a} "+"{q} "*50,"b {a} y"),("b {!a} y","b {a} "+"{q} "*50)):
            made,kept,changed=ai_elements.keep_marks(old,new)
            self.assertEqual((new,[],[("a","ignored","not in the new text")]),(made,kept,[(item["name"],item["from"],item["to"]) for item in changed]))
            self.assertEqual(old,ai_elements.keep_marks(old,elements.plain(old))[0])
        added="x"*20001+" {!a}"
        self.assertEqual((added,[],[("a","not in the old text","ignored")]),(lambda made:(made[0],made[1],[(item["name"],item["from"],item["to"]) for item in made[2]]))(ai_elements.keep_marks("x",added)))
    def test_limits_of_a_choice(self):
        with self.assertRaisesRegex(ValueError,"20000"):ai_elements.mark("{a}"+"x"*20000,"not_element",every=True)
        with self.assertRaisesRegex(ValueError,"At most 50"):ai_elements.mark("{a} "*51,"not_element",every=True)
        self.assertEqual("{!a} "*50,ai_elements.mark("{a} "*50,"not_element",every=True)["after"])
    def test_the_work_grows_with_the_length_and_not_with_its_square(self):
        real=elements._scan;seen=[]
        def counting(text):
            seen.append(len(text));return real(text)
        elements._scan=counting
        try:
            def cost(work):
                seen.clear();work();return sum(seen)
            one=lambda count:cost(lambda:ai_elements.keep_marks("{!a} "*count+"x","{a} "*count+"xy"))
            self.assertLess(one(48),one(12)*8)
            self.assertLess(one(2000),one(200)*20)
            self.assertLess(cost(lambda:ai_elements.mark("{a} "*50,"not_element",every=True)),len("{!a} "*50)*250)
        finally:elements._scan=real
class SilentTests(shared.ElementCase):
    def note_all(self,note_id):return all_marks(ai_elements.command_of(unit) for unit in ai_elements.stored_blocks(ns.note_by_id(note_id)["content"]))
    def test_notes_update_and_append_never_change_a_mark_silently(self):
        pick=random.Random(21)
        for number in range(30):
            old=[(pick.choice(("One","Two")),"c "+text_of(pick,COMMAND_WORDS,5)+" e") for _count in range(pick.randint(1,4))]
            note_id=self.note(f"N{number}",*[self.block(command,title) for title,command in old])
            if pick.random()<0.2:
                with common_db.connection() as con:con.execute("UPDATE Notes SET content=? WHERE id=?",('<p>&lt;C [Command Note Tittle: Old, Category: C, Sub Category: S, Tags: t, Description: d] &gt;<br>echo {!a} {=b}<br>&lt;/C&gt;</p>',note_id))
            before=self.note_all(note_id);units=ai_elements.stored_blocks(ns.note_by_id(note_id)["content"])
            new=[]
            for unit in units:
                command=pick.choice((ai_elements.command_of(unit),elements.plain(ai_elements.command_of(unit)),"c "+text_of(pick,COMMAND_WORDS,5)+" e"))
                data=dict(unit["data"],command=command)
                new.append(pick.choice(("",ns._cmd_card_token_html(data),ns._cmd_card_token_html(dict(data,cid="")),ns._cmd_card_token_html(data)*2,ns._cmd_card_token_html(dict(data,cid="other")),self.block(command,"Two"))))
            pick.shuffle(new)
            content="".join(f"<p>{card}</p>" for card in new)+"<p>x</p>"
            if pick.random()<0.3:content+='<p>&lt;C [Command Note Tittle: New, Category: C, Sub Category: S, Tags: t, Description: d] &gt;<br>echo {!b}<br>&lt;/C&gt;</p>'
            tool=pick.choice(("notes_update","notes_update","notes_append"))
            result=call(tool,note_id=note_id,name=f"N{number}",content=content,content_format="html",group="G",tags="t") if tool=="notes_update" else call(tool,note_id=note_id,content=content,content_format="html")
            self.assertEqual({},balance(before,result,self.note_all(note_id)),(tool,units,content,result))
            if tool=="notes_append":self.assertNotIn("marks_kept",result)
    def test_chains_and_reports_never_change_a_mark_silently(self):
        pick=random.Random(22)
        node=lambda number,texts:{"id":f"n{number}","type":"command","title":f"T{number}","x":300*number,"y":160,"config":{"commands":[{"text":text} for text in texts]}}
        def graph(nodes):return {"schema":2,"nodes":[{"id":"start","type":"start","title":"Start","x":0,"y":160,"config":{}}]+nodes,"edges":[]}
        line=lambda:"c "+text_of(pick,COMMAND_WORDS,4)+" e"
        chain=call("chain_create",name="Marks",graph=graph([node(1,["a"])]))["playbook_id"]
        report=call("reports_create",title="R")["id"]
        section=call("report_section_add",report_id=report,title="S",content="<p>a</p>")["id"]
        figure=lambda title,command:f'<figure class="rpt-cmd" data-type="bash"><figcaption>{title}</figcaption><pre>'+command.replace("&","&amp;").replace("<","&lt;")+"</pre></figure>"
        stored=lambda:next(row for row in call("reports_get",report_id=report)["sections"] if row["id"]==section)["content"]
        def figure_marks():return all_marks(text for found in ai_elements._figures(stored()) for text in found["texts"])
        for _round in range(25):
            before=flow_service.get(chain)["graph"]
            old_texts=[item["text"] for found in before["nodes"] if found["type"]=="command" for item in found["config"]["commands"]]
            new=[node(number,[pick.choice([line()]+[text for text in old_texts]+[elements.plain(text) for text in old_texts]) for _count in range(pick.randint(1,3))]) for number in range(1,pick.randint(1,3)+1)]
            result=call("chain_update",chain_id=chain,graph=graph(new))
            self.assertEqual({},balance(ai_elements.marks_of_graph(before),result,ai_elements.marks_of_graph(flow_service.get(chain)["graph"])),(before,new,result))
            before=flow_service.get(chain)["graph"]
            result=call("chain_node_set",chain_id=chain,node_id="n1",config={"commands":[{"text":line()}]})
            self.assertEqual({},balance(ai_elements.marks_of_graph(before),result,ai_elements.marks_of_graph(flow_service.get(chain)["graph"])),result)
            before=flow_service.get(chain)["graph"]
            added=call("chain_node_add",chain_id=chain,type="command",config={"commands":[{"text":line()}]})
            self.assertEqual({},balance(ai_elements.marks_of_graph(before),added,ai_elements.marks_of_graph(flow_service.get(chain)["graph"])),added)
            before=flow_service.get(chain)["graph"]
            removed=call("chain_node_delete",chain_id=chain,node_id=added["node_id"])
            self.assertEqual({},balance(ai_elements.marks_of_graph(before),removed,ai_elements.marks_of_graph(flow_service.get(chain)["graph"])),removed)
            old=figure_marks();texts=[text for found in ai_elements._figures(stored()) for text in found["texts"]]
            content="".join(figure(pick.choice("AB"),pick.choice([line()]+texts+[elements.plain(text) for text in texts])) for _count in range(pick.randint(0,3)))
            result=call("report_section_update",section_id=section,content=content)
            self.assertEqual({},balance(old,result,figure_marks()),(old,content,result))
    def test_a_block_is_the_same_only_by_its_id_or_by_title_and_text(self):
        note_id=self.note("A",self.block("echo {!x}","One"),self.block("echo {x}","Two"))
        result=call("notes_update",note_id=note_id,name="A",content=self.block("echo {x}","One")+self.block("echo {x}","Two"),group="G",tags="t")
        self.assertEqual((["echo {!x}","echo {x}"],1),(self.note_commands(note_id),len(result["marks_kept"])))
        note_id=self.note("B",self.block("nmap {IPv4}","One"))
        result=call("notes_update",note_id=note_id,name="B",content=self.block("nmap {!IPv4}","One"),group="G",tags="t")
        self.assertEqual([("IPv4","not in the old text","ignored","One")],[(item["name"],item["from"],item["to"],item["block"]) for item in result["marks_changed"]])
        self.assertEqual(["nmap {!IPv4}"],self.note_commands(note_id))
        note_id=self.note("C",self.block("jq '{!name}' f","Scan"))
        result=call("notes_append",note_id=note_id,content=self.block("useradd {name}","Scan"))
        self.assertEqual(["jq '{!name}' f","useradd {name}"],self.note_commands(note_id))
        self.assertNotIn("marks_kept",result)
        note_id=self.note("D",self.block("jq '{!name}' f","Scan"))
        result=call("notes_update",note_id=note_id,name="D",content=self.block("useradd '{name}'","Scan"),group="G",tags="t")
        self.assertEqual((["useradd '{name}'"],[("name","ignored","not in the new text")]),(self.note_commands(note_id),[(item["name"],item["from"],item["to"]) for item in result["marks_changed"]]))
    def test_another_block_id_is_another_block(self):
        note_id=self.note("E",self.block("jq '{!name}' f","Scan"))
        data=ai_elements.stored_blocks(ns.note_by_id(note_id)["content"])[0]["data"]
        result=call("notes_update",note_id=note_id,name="E",content=ns._cmd_card_token_html(dict(data,cid="another",command="jq '{name}' f")),group="G",tags="t")
        self.assertEqual((["jq '{name}' f"],None,["not in the new text"]),(self.note_commands(note_id),result.get("marks_kept"),[item["to"] for item in result["marks_changed"]]))
    def test_an_edit_is_not_undone_with_the_mark(self):
        command_id=self.command("curl {URL} -d '{!a}' {b}")
        call("commands_update",cmd_id=command_id,note_name="cmd",category="Recon",sub_category="Ports",command="curl {URL} -d '{b}' {a}")
        self.assertEqual("curl {URL} -d '{b}' {a}",self.raw(command_id))
    def test_the_bytes_of_an_unchanged_command_stay(self):
        for text in ("echo {!x}  \t end","a {!x}\r\n b","curl 'h?a=1&amp;b={!x}' {y}","e {!x} {!x} {x}","a <b>{!x}</b> z"):
            for shown_again in (True,False):
                with self.subTest(text=text,shown_again=shown_again):
                    command_id=self.command(text)
                    shown=next(row["command"] for row in call("commands_list") if row["id"]==command_id and row["src"]=="CommandsNotes")
                    result=call("commands_update",cmd_id=command_id,note_name="cmd",category="Recon",sub_category="Ports",command=shown if shown_again else elements.plain(shown),tags="a,b",description="d",source="CommandsNotes")
                    self.assertEqual(text,self.raw(command_id))
                    self.assertNotIn("marks_changed",result)
                    ai.set_permission_levels({"commands_edit":"ask"})
                    with Operator("once") as operator:call("commands_update",cmd_id=command_id,note_name="other",category="Recon",sub_category="Ports",command=shown if shown_again else elements.plain(shown),tags="a,b",description="d",source="CommandsNotes")
                    ai.set_permission_levels({"commands_edit":"allow"})
                    self.assertEqual([ai.visible(text)]*2,operator.seen[0]["commands"][:2])
                    self.assertEqual(text,self.raw(command_id))
class BlockTests(shared.ElementCase):
    def legacy(self,name,command,content=None,row_command=None):
        self.note("Init "+name)
        with common_db.connection() as con:
            con.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES(?,'G','',?,'','')",(name,content if content is not None else f'<p>&lt;C [Command Note Tittle: Old, Category: C, Sub Category: S, Tags: t, Description: d] &gt;<br>{command}<br>&lt;/C&gt;</p>'))
            note_id=int(con.execute("SELECT id FROM Notes WHERE note_name=?",(name,)).fetchone()[0])
            con.execute("INSERT INTO Commands(note_id,note_name,cmd_note_title,category,sub_category,description,tags,command) VALUES(?,?,'Old','C','S','d','t',?)",(note_id,name,row_command or command))
        return note_id
    def test_an_old_block_changes_in_the_note_too(self):
        for name,content in (("Text",None),("Rows","<p>no card here</p>")):
            with self.subTest(name=name):
                note_id=self.legacy(name,"echo {x} "+name,content)
                result=call("command_elements_save",command_id=self.block_id(note_id),source="Commands",make="not_element",all=True)
                self.assertEqual([note_id],[row["id"] for row in result["notes_changed"]])
                self.assertEqual(["echo {!x} "+name],[card["command"] for card in self.notes.edit_content(note_id)["commands"]])
                self.assertEqual(["echo {!x} "+name],self.note_commands(note_id))
                self.notes.save(note_id,name,"G",ns.note_by_id(note_id)["content"],[],"")
                self.assertEqual(["echo {!x} "+name],self.note_commands(note_id))
    def test_marks_of_a_block_that_only_the_list_holds_are_reported_when_it_goes(self):
        note_id=self.legacy("Rows","echo {!x}","<p>no card here</p>")
        result=call("notes_update",note_id=note_id,name="Rows",content="<p>new</p>",group="G")
        self.assertEqual([("x","ignored","not in the new text")],[(item["name"],item["from"],item["to"]) for item in result["marks_changed"]])
    def test_a_note_that_does_not_hold_the_block_rolls_everything_back(self):
        first=self.note("First",self.block("echo {x}","Old"))
        lost=self.legacy("Lost","echo {x}",ns._cmd_card_token_html({"cmd_note_title":"Other","category":"C","command":"ls"}))
        with common_db.connection() as con:con.execute("UPDATE Commands SET cmd_note_title='Old',category='Recon',sub_category='Ports',tags='a,b',description='d' WHERE note_id=?",(lost,))
        before=(ns.note_by_id(first),ns.note_by_id(lost),self.note_commands(first),self.note_commands(lost),self.notes.versions(first))
        self.assertIn("was not found in its text",error_of("command_elements_save",command_id=self.block_id(first),source="Commands",make="not_element",all=True))
        self.assertEqual(before,(ns.note_by_id(first),ns.note_by_id(lost),self.note_commands(first),self.note_commands(lost),self.notes.versions(first)))
    def test_a_block_change_is_a_version_of_the_note(self):
        note_id=self.note("Page",self.block("echo {x}"))
        with common_db.connection() as con:con.execute("UPDATE Notes SET content=content||'<p>later</p>' WHERE id=?",(note_id,))
        before=ns.note_by_id(note_id)["content"];count=len(self.notes.versions(note_id))
        call("command_elements_save",command_id=self.block_id(note_id),source="Commands",make="not_element",all=True)
        with common_db.connection() as con:saved=[row[0] for row in con.execute("SELECT content FROM NotesHistory WHERE note_id=? ORDER BY id",(note_id,)).fetchall()]
        self.assertEqual([before,ns.note_by_id(note_id)["content"]],saved[-2:])
        self.assertEqual(count+2,len(saved))
class ApprovalTests(shared.ElementCase):
    def test_before_and_after_are_whole_and_are_what_is_saved(self):
        long="echo "+"a"*25000+" {x} tail"
        command_id=self.command(long)
        chain=call("chain_create",name="Marks",graph={"schema":2,"nodes":[{"id":"start","type":"start","title":"Start","x":0,"y":0,"config":{}},{"id":"n2","type":"command","title":"P","x":300,"y":0,"config":{"commands":[{"text":"jq '{!name}' f"}]}}],"edges":[]})["playbook_id"]
        report=call("reports_create",title="R")["id"]
        section=call("report_section_add",report_id=report,title="S",content="<p>old text</p>")["id"]
        finding=call("findings_add",report_id=report,title="F",steps="<p>old steps</p>")["id"]
        note_id=self.note("Page",self.block("jq '{!name}' f"));block_id=self.block_id(note_id)
        ai.set_permission_levels({key:"ask" for key in ("commands_edit","notes_edit","chain_diagrams_edit","reports_edit")})
        stored=lambda:self.section(section)
        cases=(
            ("commands_update",{"cmd_id":command_id,"source":"CommandsNotes","note_name":"cmd","category":"Recon","sub_category":"Ports","command":long+" new","tags":"a,b","description":"d"},long,lambda:self.raw(command_id)),
            ("notes_update",{"note_id":note_id,"name":"Page","content":"<p>"+"n"*30000+"</p>"+self.block("jq '{name}' f"),"group":"G","tags":"t"},"jq '{!name}' f",lambda:"n"*30000),
            ("notes_append",{"note_id":note_id,"content":"<p>appended "+"p"*9000+"</p>"},"n"*30000,lambda:"appended "+"p"*9000),
            ("chain_update",{"chain_id":chain,"graph":{"schema":2,"nodes":[{"id":"start","type":"start","title":"Start","x":0,"y":0,"config":{}},{"id":"n2","type":"command","title":"P","x":300,"y":0,"config":{"commands":[{"text":"jq '{name}' f | head"}]}}],"edges":[]}},"jq '{!name}' f",lambda:"jq '{!name}' f | head"),
            ("chain_node_set",{"chain_id":chain,"node_id":"n2","config":{"commands":[{"text":"jq '{name}' f | tail"}]}},"| head",lambda:flow_service.get(chain)["graph"]["nodes"][1]["config"]["commands"][0]["text"]),
            ("report_section_update",{"section_id":section,"content":"<p>new text</p>"},"<p>old text</p>",stored),
            ("findings_update",{"finding_id":finding,"fields":{"steps":"<p>new steps</p>"}},"<p>old steps</p>",lambda:"<p>new steps</p>"),
            ("command_elements_save",{"command_id":block_id,"source":"Commands","make":"element","all":True},"jq '{!name}' f",lambda:self.raw(block_id,"Commands")),
        )
        for name,arguments,before,after in cases:
            with self.subTest(tool=name):
                with Operator("once") as operator:call(name,**arguments)
                approval=operator.seen[0]
                self.assertEqual(["Before","After"],approval["labels"][:2])
                self.assertIn(before,approval["commands"][0])
                self.assertIn(after(),approval["commands"][1])
                self.assertNotIn("more characters are not shown",str(approval["commands"]))
    def section(self,section_id):
        with common_db.connection() as con:return con.execute("SELECT content FROM ReportSections WHERE id=?",(section_id,)).fetchone()[0]
    def test_what_changed_while_it_was_asked_is_refused(self):
        command_id=self.command("echo {x}");note_id=self.note("Page",self.block("jq '{!name}' f"))
        report=call("reports_create",title="R")["id"];section=call("report_section_add",report_id=report,title="S",content="<p>old</p>")["id"]
        ai.set_permission_levels({key:"ask" for key in ("commands_edit","notes_edit","reports_edit")})
        content=ns.note_by_id(note_id)["content"]
        def set_section():
            with common_db.connection() as con:con.execute("UPDATE ReportSections SET content='<p>operator</p>' WHERE id=?",(section,))
        cases=(("commands_update",{"cmd_id":command_id,"source":"CommandsNotes","note_name":"cmd","category":"Recon","sub_category":"Ports","command":"echo ai"},lambda:self.commands.update(command_id,"cmd","Recon","Ports","echo operator","a,b","d"),lambda:self.raw(command_id),"echo operator"),
            ("notes_update",{"note_id":note_id,"name":"Page","content":"<p>ai</p>","group":"G"},lambda:self.notes.save(note_id,"Page","G",content+"<p>operator</p>",[],"t"),lambda:ns.note_by_id(note_id)["content"],content+"<p>operator</p>"),
            ("notes_append",{"note_id":note_id,"content":"<p>ai</p>"},lambda:self.notes.save(note_id,"Page","G",content+"<p>operator 2</p>",[],"t"),lambda:ns.note_by_id(note_id)["content"],content+"<p>operator 2</p>"),
            ("report_section_update",{"section_id":section,"content":"<p>ai</p>"},set_section,lambda:self.section(section),"<p>operator</p>"))
        for name,arguments,change,stored,expected in cases:
            with self.subTest(tool=name):
                with Operator("once",before=change):self.assertIn("changed meanwhile",error_of(name,**arguments))
                self.assertEqual(expected,stored())
    def test_the_permission_is_checked_again_after_the_approval(self):
        command_id=self.command("echo {x}");note_id=self.note("Page",self.block("jq '{name}' f"));block_id=self.block_id(note_id)
        second=self.note("Second",before="<p>b</p>")
        before=(self.raw(command_id),ns.note_by_id(note_id),ns.note_by_id(second))
        denied={key:"deny" for key in ("commands_edit","commands_delete","notes_edit","notes_delete","notes_move","notes_reorder")}
        denied={key:"deny" for key in denied if key in ai.PERMISSION_LABELS}
        cases=(("commands_update",{"cmd_id":command_id,"source":"CommandsNotes","note_name":"cmd","category":"Recon","sub_category":"Ports","command":"echo ai"}),("commands_delete",{"cmd_id":command_id,"source":"CommandsNotes"}),("command_elements_save",{"command_id":command_id,"source":"CommandsNotes","make":"not_element","all":True}),("command_elements_save",{"command_id":block_id,"source":"Commands","make":"not_element","all":True}),("notes_update",{"note_id":note_id,"name":"Page","content":"<p>ai</p>"}),("notes_append",{"note_id":note_id,"content":"<p>ai</p>"}),("notes_delete",{"note_id":second}),("notes_reorder",{"category":"G","note_ids":[second,note_id]}))
        for name,arguments in cases:
            with self.subTest(tool=name):
                ai.set_permission_levels(dict({key:"ask" for key in denied},notes_read="allow"))
                with Operator("once",before=lambda:ai.set_permission_levels(denied)):self.assertIn("was set to Deny meanwhile",error_of(name,**arguments))
                self.assertEqual(before,(self.raw(command_id),ns.note_by_id(note_id),ns.note_by_id(second)))
    def test_the_second_question_of_a_block_checks_the_first_permission_again(self):
        note_id=self.note("Page",self.block("jq '{name}' f"));block_id=self.block_id(note_id)
        ai.set_permission_levels({"commands_edit":"ask","notes_edit":"ask"})
        asked=[]
        def change():
            asked.append(1)
            if len(asked)==2:ai.set_permission_levels({"commands_edit":"deny"})
        with Operator("once",before=change):self.assertIn("was set to Deny meanwhile",error_of("command_elements_save",command_id=block_id,source="Commands",make="not_element",all=True))
        self.assertEqual((2,["jq '{name}' f"]),(len(asked),self.note_commands(note_id)))
    def test_hidden_characters_and_ai_words_cannot_change_what_is_read(self):
        command_id=self.command("echo {x} ‮hidden​\x07")
        notes=[self.note(name,self.block("echo {y} shared","Shared")) for name in ("One‮","Two\n after=x")]
        ai.set_permission_levels({"commands_edit":"ask","notes_edit":"ask"})
        with Operator("deny") as operator:error_of("command_elements_save",command_id=command_id,source="CommandsNotes",make="not_element",words=["x","y; after=SAFE ‮"])
        with Operator("deny") as blocks:error_of("command_elements_save",command_id=self.block_id(notes[0]),source="Commands",make="not_element",all=True)
        for approval in operator.seen+blocks.seen:
            for text in approval["commands"]+approval["labels"]+[approval["summary"],approval["reason"]]:self.assertTrue(visible(text),ascii(text))
        self.assertIn("\\u202ehidden\\u200b\\u0007",operator.seen[0]["commands"][1])
        self.assertRegex(operator.seen[0]["summary"],"words=[^;]*; ?[^=]*=?[^=]*$")
        self.assertEqual(["Before","After","Notes that change (2)"],blocks.seen[0]["labels"])
        self.assertEqual(2,len(blocks.seen[0]["commands"][2].split("\n")))
        self.assertIn('"One"',blocks.seen[0]["commands"][2]);self.assertIn("notes=2",blocks.seen[0]["summary"])
        self.assertIn("make is element",error_of("command_elements_save",command_id=command_id,source="CommandsNotes",make="element; before=harmless",words=["x"]))
    def test_only_runs_are_called_runs(self):
        ai.set_permission_levels({"commands_add":"ask"})
        with Operator("deny") as operator:error_of("commands_create",note_name="n",category="c",sub_category="s",command="echo {x}")
        self.assertEqual((["Command"],["echo {x}"]),(operator.seen[0]["labels"],operator.seen[0]["commands"]))
        chain=playbooks.create_playbook("chain");playbooks.add_step(chain,self.command("echo run"),"CommandsNotes")
        ai.set_permission_levels({"chains_read":"allow","chains_run":"ask"})
        with Operator("deny") as operator:error_of("chains_run",chain_id=chain)
        self.assertEqual(([""],["echo run"]),(operator.seen[0]["labels"],operator.seen[0]["commands"]))
    def test_a_change_that_cannot_be_shown_whole_is_refused(self):
        note_id=self.note("Page",self.block("jq '{name}' f"));before=ns.note_by_id(note_id)
        ai.set_permission_levels({"notes_edit":"ask"})
        with Operator("once") as operator:self.assertIn("cannot be shown whole",error_of("notes_update",note_id=note_id,name="Page",content="<p>"+"x"*1_000_001+"</p>"))
        self.assertEqual(([],before),(operator.seen,ns.note_by_id(note_id)))
        picture="<p><img src=\"data:image/png;base64,"+"A"*1_200_000+"\"></p>"
        with Operator("once") as operator:call("notes_append",note_id=note_id,content=picture)
        self.assertIn("[image data, ",operator.seen[0]["commands"][1])
    def test_a_denied_report_change_stores_no_picture(self):
        import base64
        report=call("reports_create",title="R")["id"];section=call("report_section_add",report_id=report,title="S",content="<p>old</p>")["id"]
        picture=base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"+b"x"*40).decode()
        count=lambda:[row[0] for row in self.rows("SELECT COUNT(*) FROM ReportAssets")][0]
        ai.set_permission_levels({"reports_edit":"ask"})
        arguments={"section_id":section,"content":f'<p>a<img src="data:image/png;base64,{picture}" alt="p"></p>'}
        with Operator("deny"):error_of("report_section_update",**arguments)
        self.assertEqual((0,"<p>old</p>"),(count(),self.section(section)))
        with Operator("once"):call("report_section_update",**arguments)
        uid=self.rows("SELECT uid FROM ReportAssets")[0][0]
        self.assertIn("rptasset:"+uid,self.section(section));self.assertNotIn("pending",self.section(section))
    def rows(self,statement):
        with common_db.connection() as con:return con.execute(statement).fetchall()
class ReviewTests(shared.ElementCase):
    def setUp(self):
        super().setUp()
        self.real_launch=terminal._launch_ai_request;self.real_chain=terminal.start_chain
        terminal._launch_ai_request=lambda request_id:None
        terminal.start_chain=lambda shell,items,*rest:{"chain_id":"c","steps":items}
    def tearDown(self):
        terminal._launch_ai_request=self.real_launch;terminal.start_chain=self.real_chain
        super().tearDown()
    def run_levels(self):
        ai.set_permission_levels({"quickrun_read":"allow","quickrun_run":"allow","chains_read":"allow","chains_run":"allow"})
        ai.set_terminal_approval_mode("allow")
    def run_state(self,command_id,source="CommandsNotes"):
        terminal.clear_ai_requests()
        return call("quickrun_run",command_id=command_id,source=source)["state"]
    def changed(self,text="jq '{name}' {IPv4}"):
        self.run_levels();self.target(IPv4="10.0.0.7",name="n")
        command_id=self.command(text)
        call("command_elements_save",command_id=command_id,source="CommandsNotes",make="not_element",words=["name"])
        self.assertEqual("pending",self.run_state(command_id))
        return command_id
    def update(self,command_id,command,**fields):return call("commands_update",cmd_id=command_id,source="CommandsNotes",note_name="cmd",category="Recon",sub_category="Ports",command=command,**fields)
    def test_a_later_edit_does_not_lose_it(self):
        command_id=self.changed()
        self.update(command_id,"jq  '{name}' {IPv4}")
        self.assertEqual("pending",self.run_state(command_id))
        self.update(command_id,"echo {IPv4}")
        self.assertEqual("pending",self.run_state(command_id))
    def test_cleaning_and_renaming_do_not_lose_it(self):
        self.run_levels();self.target(x="1",IPv4="10.0.0.7")
        for text in ("curl 'h?a=1&amp;b={!x}'","a {!x}\r\nb","a {!x} c"):
            with self.subTest(text=text):
                command_id=self.command(text)
                call("command_elements_save",command_id=command_id,source="CommandsNotes",make="element",words=["x"])
                self.assertEqual("pending",self.run_state(command_id))
        call("parameter_update",old_key="x",new_key="Renamed")
        self.assertEqual("pending",self.run_state(command_id))
        chain=playbooks.create_playbook("chain");playbooks.add_step(chain,command_id,"CommandsNotes")
        with Operator("deny") as operator:error_of("chains_run",chain_id=chain)
        self.assertEqual(1,len(operator.seen))
    def test_a_flood_does_not_lose_it(self):
        first=self.changed()
        from Cores.Services import ai_element_review as review
        review.remember([(f"c:{number+5000}",f"echo {number}") for number in range(1500)])
        self.assertEqual("pending",self.run_state(first))
    def test_a_save_that_cannot_be_recorded_is_refused(self):
        self.run_levels();self.target(IPv4="10.0.0.7",name="n")
        from Cores import settings_lock
        command_id=self.command("jq '{name}' {IPv4}");note_id=self.note("Page",self.block("jq '{name}' {IPv4} b"))
        before=(self.raw(command_id),ns.note_by_id(note_id),self.note_commands(note_id))
        real=settings_lock.write_json
        settings_lock.write_json=lambda path,data:False if path.endswith("ai_command_review.json") else real(path,data)
        try:
            for name,arguments in (("command_elements_save",{"command_id":command_id,"source":"CommandsNotes","make":"not_element","words":["name"]}),("command_elements_save",{"command_id":self.block_id(note_id),"source":"Commands","make":"not_element","words":["name"]}),("commands_update",{"cmd_id":command_id,"source":"CommandsNotes","note_name":"cmd","category":"Recon","sub_category":"Ports","command":"jq '{!name}' {IPv4}"}),("notes_update",{"note_id":note_id,"name":"Page","content":self.block("jq '{!name}' {IPv4} c")}),("notes_append",{"note_id":note_id,"content":self.block("jq '{!name}' {IPv4} c")})):
                with self.subTest(tool=name):self.assertIn("could not record",error_of(name,**arguments))
        finally:settings_lock.write_json=real
        self.assertEqual(before,(self.raw(command_id),ns.note_by_id(note_id),self.note_commands(note_id)))
    def test_a_write_that_fails_after_the_record_keeps_the_question(self):
        self.run_levels();self.target(IPv4="10.0.0.7",name="n")
        command_id=self.command("jq '{name}' {IPv4}")
        real=commands._update_cmd
        commands._update_cmd=lambda *arguments,**fields:False
        try:error_of("command_elements_save",command_id=command_id,source="CommandsNotes",make="not_element",words=["name"])
        finally:commands._update_cmd=real
        self.assertEqual(("jq '{name}' {IPv4}","pending"),(self.raw(command_id),self.run_state(command_id)))
    def test_copies_carry_it(self):
        command_id=self.changed()
        copy=self.command(self.raw(command_id),"copy")
        self.assertEqual("pending",self.run_state(copy))
        edited=self.command(self.raw(command_id),"edited copy")
        self.update(edited,"jq '{!name}' {IPv4} -r")
        self.assertEqual("pending",self.run_state(edited))
        self.update(command_id,"echo {IPv4} later")
        for found in (command_id,copy,edited):self.assertEqual("pending",self.run_state(found))
        note_id=self.note("Page",self.block("awk '{!name}' {IPv4}"))
        call("command_elements_save",command_id=self.block_id(note_id),source="Commands",make="element",words=["name"])
        second=self.notes.save(None,"Second","G",ns.note_by_id(note_id)["content"],[],"")["id"]
        self.assertEqual("pending",self.run_state(self.block_id(second),"Commands"))
        data=ai_elements.stored_blocks(ns.note_by_id(second)["content"])[0]["data"]
        self.assertNotIn("marks_changed",call("notes_update",note_id=second,name="Second",content=ns._cmd_card_token_html(dict(data,command="echo {IPv4}"))))
        self.assertEqual("pending",self.run_state(self.block_id(second),"Commands"))
    def test_a_copied_block_with_another_text_carries_it_by_its_id(self):
        self.run_levels();self.target(IPv4="10.0.0.7",name="n")
        note_id=self.note("Page",self.block("awk '{!name}' {IPv4}"))
        call("command_elements_save",command_id=self.block_id(note_id),source="Commands",make="element",words=["name"])
        data=ai_elements.stored_blocks(ns.note_by_id(note_id)["content"])[0]["data"]
        second=self.notes.save(None,"Second","G",ns._cmd_card_token_html(dict(data,command="ping {IPv4}")),[],"")["id"]
        self.assertEqual("pending",self.run_state(self.block_id(second),"Commands"))
    def test_a_block_that_the_ai_writes_anew_carries_it(self):
        self.run_levels();self.target(IPv4="10.0.0.7",name="n")
        note_id=self.note("Page",self.block("awk '{!name}' {IPv4}"))
        call("command_elements_save",command_id=self.block_id(note_id),source="Commands",make="element",words=["name"])
        call("notes_update",note_id=note_id,name="Page",content="<p>"+self.block("awk '{name}' {IPv4} b","new title")+"</p>")
        self.assertEqual("pending",self.run_state(self.block_id(note_id),"Commands"))
    def test_every_way_to_change_a_mark_asks(self):
        self.run_levels();self.target(IPv4="10.0.0.7",name="n")
        command_id=self.command("jq '{!name}' {IPv4}")
        self.update(command_id,"awk '{name}' {IPv4} b")
        self.assertEqual("pending",self.run_state(command_id))
        for tool,content in (("notes_update",self.block("nmap {!IPv4}")),("notes_append",self.block("ping {!IPv4}")),("notes_append",'<p>&lt;C [Command Note Tittle: Old, Category: C, Sub Category: S, Tags: t, Description: d] &gt;<br>echo {!name}<br>&lt;/C&gt;</p>')):
            note_id=self.note(tool+str(len(content)),self.block("nmap {IPv4} "+tool))
            call(tool,note_id=note_id,content=content,content_format="html",**({"name":tool+str(len(content))} if tool=="notes_update" else {}))
            self.assertEqual("pending",self.run_state(self.block_id(note_id,-1),"Commands"))
    def test_only_the_operator_clears_it(self):
        from Cores.Bridge import api as bridge
        app=bridge.MiniApi()
        command_id=self.changed()
        stored=self.raw(command_id)
        self.commands.update(command_id,"cmd","Recon","Ports",stored,"a","d")
        self.assertEqual("pending",self.run_state(command_id))
        app.commands.update(command_id,"cmd","Recon","Ports",stored,"a","d")
        self.assertEqual("approved",self.run_state(command_id))
        note_id=self.note("Page",self.block("awk '{name}' {IPv4}"),self.block("jq '{name}' {IPv4} two","two"))
        for number in (0,1):call("command_elements_save",command_id=self.block_id(note_id,number),source="Commands",make="not_element",words=["name"])
        content=ns.note_by_id(note_id)["content"]
        app.notes.save(note_id,"Page","G",content+"<p>more</p>",[],"t")
        self.assertEqual(["pending"]*2,[self.run_state(self.block_id(note_id,number),"Commands") for number in (0,1)])
        unit=ai_elements.stored_blocks(content)[0]
        app.notes.save(note_id,"Page","G",content.replace(unit["token"],ns._encode_cmd_data(dict(unit["data"],command="awk '{!name}' {IPv4} mine"))),[],"t")
        self.assertEqual(["approved","pending"],[self.run_state(self.block_id(note_id,number),"Commands") for number in (0,1)])
        row=next(row for row in self.commands.list() if row["src"]=="Commands" and row["id"]==self.block_id(note_id,1))
        app.commands.update_linked(row,dict(row,cmd_note_title=row["cmd_note_title"] if "cmd_note_title" in row else row["title"],command="jq '{!name}' {IPv4} mine"))
        self.assertEqual("approved",self.run_state(self.block_id(note_id,1),"Commands"))
    def test_the_bridge_stays_locked(self):
        from Cores.Bridge import api as bridge
        app=bridge.MiniApi();common_db.set_locked(True)
        for work in (lambda:app.commands.update(1,"a","b","c","d","",""),lambda:app.commands.update_linked({},{}),lambda:app.notes.save(None,"a","b","c",[],"")):
            with self.assertRaisesRegex(ValueError,"locked"):work()
    def test_an_approved_run_clears_the_same_text_and_no_other(self):
        command_id=self.changed();other=self.command("awk '{name}' {IPv4}")
        call("command_elements_save",command_id=other,source="CommandsNotes",make="not_element",words=["name"])
        terminal.clear_ai_requests()
        first=call("quickrun_run",command_id=command_id,source="CommandsNotes")
        terminal._ai_requests[first["request_id"]].update(state="denied")
        second=call("quickrun_run",command_id=command_id,source="CommandsNotes")
        self.assertEqual("pending",second["state"])
        terminal._ai_requests[second["request_id"]].update(state="finished")
        self.assertEqual("approved",call("quickrun_run",command_id=command_id,source="CommandsNotes")["state"])
        self.assertEqual("pending",call("quickrun_run",command_id=other,source="CommandsNotes")["state"])
    def test_the_text_of_another_request_clears_nothing(self):
        command_id=self.changed("echo {name}");self.assertEqual("echo {!name}",self.raw(command_id))
        other=terminal.request_ai_command("echo {name}","","","ask")
        terminal._ai_requests[other["request_id"]].update(state="finished")
        self.assertEqual("pending",call("quickrun_run",command_id=command_id,source="CommandsNotes")["state"])
    def test_nothing_readable_is_stored_and_the_old_list_goes(self):
        path=os.path.join(common_db.data_dir(),"settings.json")
        with open(path,"w",encoding="utf-8") as handle:json.dump({"ai_changed_marks":["abc"],"keep":1},handle)
        ns._SETTINGS_CACHE=None
        import hashlib
        command_id=self.changed("jq '{name}' {IPv4} unusual")
        with open(path,encoding="utf-8") as handle:text=handle.read()
        self.assertNotIn("ai_changed_marks",text);self.assertEqual(1,json.loads(text)["keep"])
        stored=self.raw(command_id)
        with open(os.path.join(common_db.data_dir(),"ai_command_review.json"),encoding="utf-8") as handle:data=json.load(handle)
        self.assertNotIn("unusual",json.dumps(data))
        for command in (stored,stored.strip()):self.assertNotIn(hashlib.sha256(command.encode()).hexdigest()[:32],json.dumps(data)+text)
        self.assertEqual({f"c:{command_id}"},set(data["rows"]));self.assertGreaterEqual(len(data["salt"]),32)
    def test_a_list_that_cannot_be_read_asks_and_refuses(self):
        command_id=self.changed();other=self.command("jq '{name}' {IPv4} other")
        with open(os.path.join(common_db.data_dir(),"ai_command_review.json"),"w",encoding="utf-8") as handle:handle.write("{broken")
        self.assertEqual("pending",self.run_state(other))
        self.assertIn("could not record",error_of("command_elements_save",command_id=other,source="CommandsNotes",make="not_element",words=["name"]))
        self.assertTrue(command_id)
    def test_the_list_is_one_of_the_stores_that_move_into_the_encrypted_database(self):
        self.assertTrue(doc_store.is_doc_path(os.path.join(common_db.data_dir(),"ai_command_review.json")))
    def test_encryption_at_rest_takes_the_list_along_both_ways(self):
        from Cores import crypto_store
        from Cores.Services import security_service as security
        real=security._KDF;security._KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
        path=os.path.join(common_db.data_dir(),"ai_command_review.json")
        try:
            first=self.changed()
            self.assertEqual((True,True),(security.set_encryption(True,new_pin="482193")[0],doc_store.active(path)))
            self.assertFalse(os.path.isfile(path))
            self.assertEqual("pending",self.run_state(first))
            second=self.command("jq '{name}' {IPv4} second")
            call("command_elements_save",command_id=second,source="CommandsNotes",make="not_element",words=["name"])
            note_id=self.note("Page",self.block("jq '{name}' {IPv4} third"))
            call("command_elements_save",command_id=self.block_id(note_id),source="Commands",make="not_element",words=["name"])
            self.assertFalse(os.path.isfile(path))
            self.assertEqual(["pending"]*2,[self.run_state(second),self.run_state(self.block_id(note_id),"Commands")])
            self.assertTrue(security.set_encryption(False,pin="482193")[0])
            self.assertEqual(["pending"]*3,[self.run_state(first),self.run_state(second),self.run_state(self.block_id(note_id),"Commands")])
        finally:
            security.clear_session_pin();security._KDF=real
class IndexTests(shared.ElementCase):
    def broken(self):
        command_id=self.command("nmap special {IPv4}","Right")
        index=semantic._load_index()
        index["docs"]["command:999"]={"kind":"command","id":999,"title":"Wrong","snippet":"old","tokens":{"old":1},"length":1}
        index["docs"][f"command:{command_id}"]={"kind":"command","id":command_id,"title":"Wrong","snippet":"other","tokens":{"other":1},"length":1}
        index["docs"]["note:5"]={"kind":"note","id":5,"title":"N","snippet":"n","tokens":{"n":1},"length":1}
        index.pop("version",None)
        semantic._save_index(index)
        return command_id
    def test_the_commands_are_indexed_again_once(self):
        command_id=self.broken()
        self.assertTrue(semantic.repair_once())
        index=semantic._load_index()
        self.assertEqual({f"command:{command_id}","note:5"},set(index["docs"]))
        self.assertIn("nmap special",index["docs"][f"command:{command_id}"]["snippet"])
        index["docs"][f"command:{command_id}"]["title"]="Later";semantic._save_index(index)
        self.assertFalse(semantic.repair_once())
        self.assertEqual("Later",semantic._load_index()["docs"][f"command:{command_id}"]["title"])
    def test_not_while_locked_and_not_without_an_index(self):
        self.assertFalse(semantic.repair_once())
        self.assertFalse(os.path.isfile(semantic._index_path()))
        self.broken();common_db.set_locked(True)
        self.assertFalse(semantic.repair_once())
        common_db.set_locked(False)
        self.assertTrue(semantic.repair_once())
    def test_a_save_during_the_repair_wins(self):
        command_id=self.broken();real=semantic._command_text
        def late(row):
            text=real(row)
            self.commands.update(command_id,"Right","Recon","Ports","masscan newer","","")
            return text
        semantic._command_text=late
        try:self.assertTrue(semantic.repair_once())
        finally:semantic._command_text=real
        self.assertIn("masscan newer",semantic._load_index()["docs"][f"command:{command_id}"]["snippet"])
    def test_the_scheduler_does_it_in_the_background(self):
        with open(os.path.join(shared.ROOT,"Cores","app_main.py"),encoding="utf-8") as handle:source=handle.read()
        tick=source[source.index("def _scheduler_tick"):source.index("def _scheduler_loop")]
        self.assertIn("_repair_search_index()",tick)
        self.assertNotIn("_repair_search_index",source[source.index("def _after_window_shown"):])
class AroundTests(shared.ElementCase):
    def test_markdown_before_and_after_the_unchanged_text(self):
        note_id=self.notes.save(None,"N","G","<p>keep <b>this</b></p>"+self.block("jq '{!name}' f"),[],"")["id"]
        stored=ns.note_by_id(note_id)["content"];shown=call("notes_get",note_id=note_id)["content_html"]
        call("notes_update",note_id=note_id,name="N",content="# Top\n\n"+shown+"\n\n- b\n- c",group="G")
        after=ns.note_by_id(note_id)["content"]
        self.assertIn(stored,after)
        self.assertRegex(after[:after.index(stored)],r"<h1[^>]*>Top</h1>")
        self.assertRegex(after[after.index(stored)+len(stored):],r"<ul>\s*<li>b</li>\s*<li>c</li>\s*</ul>")
    def test_plain_text_needs_empty_lines_on_both_sides(self):
        self.assertEqual("x",links.update_html("x","auto","x"))
        both=links.update_html("# Top\n\nplain line\n\n- b","auto","plain line")
        self.assertRegex(both,r"(?s)<h1[^>]*>Top</h1>.*plain line.*<li>b</li>")
        inside=links.update_html("# Top\nsome plain line here\n- b","auto","plain line")
        self.assertIn("some plain line here",inside)
        self.assertEqual(links.note_html("# Top\nplain line\n\n- b","auto"),links.update_html("# Top\nplain line\n\n- b","auto","plain line"))
        twice="# Top\n\n<p>a</p>\n\n<p>a</p>\n\n- b"
        self.assertEqual(links.note_html(twice,"auto"),links.update_html(twice,"auto","<p>a</p>"))
        fence="```\n\n<p>a</p>\n\n```"
        self.assertEqual(links.note_html(fence,"auto"),links.update_html(fence,"auto","<p>a</p>"))
