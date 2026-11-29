import os,random,re,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,elements
from Cores.Services import note_merge
from Cores.Services import notes_service as ns
from Cores.Bridge import api
from Cores.Services import targets_service as ts
FIRST="<h1>A</h1><p>first</p>"
SECOND="<h1>A</h1><p>second, newer</p>"
class NotesDraftsCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for module,name,_ in self._stubs:setattr(module,name,lambda *a,**k:0)
        self.api=api.NotesAPI()
        self.note_id=self.api.save(None,"N","G",FIRST,[],"t")["id"]
        self.base={"rev":self.api.edit_content(self.note_id).get("text_rev"),"saved_at":""}
    def tearDown(self):
        for module,name,original in self._stubs:setattr(module,name,original)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def _content(self):return ns.note_by_id(self.note_id)["content"]
class NotesDraftsTest(NotesDraftsCase):
    def _draft_save(self,base):return self.api.save(self.note_id,"N","G","<h1>A</h1><p>draft text</p>",[],"t","",base)
    def test_a_draft_of_the_stored_text_is_saved_without_a_question(self):
        self.assertEqual(self.api.draft_state(self.note_id,self.base)["state"],"same")
        self.assertEqual(self._draft_save(self.base)["action"],"update")
        self.assertIn("draft text",self._content())
    def test_a_draft_that_is_older_than_the_note_is_never_written_silently(self):
        self.api.save(self.note_id,"N","G",SECOND,[],"t")
        state=self.api.draft_state(self.note_id,self.base)
        self.assertEqual(state["state"],"newer")
        self.assertTrue(state["updated_label"])
        answer=self._draft_save(self.base)
        self.assertEqual((answer["action"],answer["id"],answer["rev"]),("newer",self.note_id,state["rev"]))
        self.assertIn("second, newer",self._content())
        self.assertEqual(self._draft_save({"rev":answer["rev"]})["action"],"update")
        self.assertIn("draft text",self._content())
    def test_the_check_is_part_of_the_write(self):
        original=ns.note_changed_since
        def newer_after_the_check(*args):
            found=original(*args)
            ns.save_note(ns._db_path(),self.note_id,"N","G",SECOND,None,"t")
            return found
        ns.note_changed_since=newer_after_the_check
        try:
            with self.assertRaises(ns.NoteNewer):self._draft_save(self.base)
        finally:ns.note_changed_since=original
        self.assertIn("second, newer",self._content())
    def test_a_new_name_group_or_tag_counts_as_a_change_but_a_fold_does_not(self):
        head=ns._fold_headings(self._content())[0]
        folded=ns.apply_folds(self._content(),[[*head["key"],head["nth"]]])
        self.assertNotEqual(folded,self._content())
        ns.save_note(ns._db_path(),self.note_id,"N","G",folded,None,"t",ns.note_fold_rev(self._content()))
        self.assertEqual(self._content(),folded)
        self.assertEqual(self.api.draft_state(self.note_id,self.base)["state"],"same")
        for name,group,tags in (("N2","G","t"),("N","G2","t"),("N","G","t,u")):
            ns.save_note(ns._db_path(),self.note_id,name,group,FIRST,None,tags)
            self.assertEqual(self.api.draft_state(self.note_id,self.base)["state"],"newer",(name,group,tags))
    def test_a_2_0_0_draft_is_compared_by_its_time(self):
        updated=ns.note_by_id(self.note_id)["updated_at"]
        later=str(int(updated[:4])+1)+updated[4:]
        earlier=str(int(updated[:4])-1)+updated[4:]
        self.assertEqual(self.api.draft_state(self.note_id,{"rev":"","saved_at":later})["state"],"same")
        self.assertEqual(self.api.draft_state(self.note_id,{"rev":"","saved_at":earlier})["state"],"newer")
        for base in (None,{},{"rev":5,"saved_at":7},{"saved_at":"junk"},"x"):
            self.assertEqual(self.api.draft_state(self.note_id,base)["state"],"newer",base)
        self.assertEqual(self._draft_save({"saved_at":earlier})["action"],"newer")
        self.assertEqual(self._draft_save({"saved_at":later})["action"],"update")
    def test_a_deleted_note_is_named_missing(self):
        self.api.delete(self.note_id)
        self.assertEqual(self.api.draft_state(self.note_id,self.base)["state"],"missing")
    def test_a_save_answers_with_the_text_it_stored(self):
        answer=self._draft_save(None)
        self.assertEqual(answer["text_rev"],self.api.edit_content(self.note_id)["text_rev"])
        self.assertEqual(self.api.draft_state(self.note_id,{"rev":answer["text_rev"]})["state"],"same")
    def test_a_2_0_0_file_opens_and_a_2_0_1_file_keeps_its_current_draft_there(self):
        ns.save_draft({"note_id":self.note_id,"orig_name":"N","name":"N","group":"G","tags":"","html":"<p>old</p>","cmd_cards":[]})
        self.assertEqual(self.api.draft_get()["html"],"<p>old</p>")
        ns.save_draft({"note_id":None,"name":"B","html":"<p>b</p>","cmd_cards":[],"run":"x:1","seq":4,"base_rev":"r","kept":[{"note_id":7,"name":"A","html":"<p>a</p>"}]})
        raw=ns._read_json(ns._draft_recovery_path())
        shown=raw if isinstance(raw,dict) and (ns._norm(raw.get("name","")) or ns._norm(raw.get("html","")) or raw.get("cmd_cards")) else None
        self.assertEqual((shown["name"],shown["html"]),("B","<p>b</p>"))
    def test_a_draft_that_was_not_written_is_an_error(self):
        original=ns._write_json
        ns._write_json=lambda *a,**k:False
        try:
            with self.assertRaises(ValueError):self.api.draft_save({"name":"x","html":"y"})
        finally:ns._write_json=original
        self.assertTrue(self.api.draft_save({"name":"x","html":"y"}))
        self.assertTrue(self.api.draft_clear())
        self.assertIsNone(self.api.draft_get())
class NotesMergeTest(NotesDraftsCase):
    CARD={"cid":"c1","cmd_note_title":"t","category":"c","sub_category":"s","description":"","tags":"","command":"nmap {IPv4} {x}"}
    def _open(self,content):
        self.api.save(self.note_id,"N","G",content,[],"t")
        return self.api.edit_content(self.note_id)
    def _store(self,content):ns.save_note(ns._db_path(),self.note_id,"N","G",content,None,"t")
    def _save(self,opened,content,name="N",group="G",tags="t"):return self.api.save(self.note_id,name,group,content,[],tags,opened["fold_rev"],opened.get("base"))
    def _card(self,**changes):return ns._cmd_card_token_html(dict(self.CARD,**changes))
    def test_a_normal_edit_is_not_written_over_a_text_that_changed(self):
        opened=self._open(FIRST)
        self._store(SECOND)
        answer=self._save(opened,FIRST+"<p>mine</p>")
        self.assertEqual((answer["action"],answer.get("copy_name")),("newer","N (my version)"))
        self.assertIn("second, newer",self._content())
        self.assertEqual(self.api.save(self.note_id,"N","G",FIRST+"<p>mine</p>",[],"t","",{"rev":answer["rev"]})["action"],"update")
        self.assertIn("mine",self._content())
    def test_replace_keeps_the_replaced_text_in_the_versions(self):
        opened=self._open(FIRST)
        with common_db.connection(ns._db_path(),timeout=5) as con:con.execute("UPDATE Notes SET content=? WHERE id=?",(SECOND,self.note_id))
        answer=self._save(opened,FIRST+"<p>mine</p>")
        self.assertEqual(answer["action"],"newer")
        self.api.save(self.note_id,"N","G",FIRST+"<p>mine</p>",[],"t","",{"rev":answer["rev"]})
        with common_db.connection(ns._db_path(),timeout=5) as con:texts=[row[0] for row in con.execute("SELECT content FROM NotesHistory WHERE note_id=? ORDER BY id",(self.note_id,))]
        self.assertIn(SECOND,texts)
        self.assertIn("mine",texts[-1])
    def test_keep_both_finds_a_free_name(self):
        self.assertEqual(ns.copy_name("N"),"N (my version)")
        self.api.save(None,"n (MY version)","G",FIRST,[],"t")
        self.assertEqual(ns.copy_name("N"),"N (my version 2)")
    def test_nothing_is_asked_when_nothing_changed_or_only_folds(self):
        opened=self._open(FIRST)
        head=ns._fold_headings(self._content())[0]
        self._store(ns.apply_folds(self._content(),[[*head["key"],head["nth"]]]))
        self.assertEqual(self._save(opened,FIRST+"<p>mine</p>")["action"],"update")
        self.assertIn("mine",self._content())
    def test_a_note_that_was_moved_or_renamed_meanwhile_keeps_both_changes(self):
        opened=self._open(FIRST)
        ns.save_note(ns._db_path(),self.note_id,"New name","Other",FIRST,None,"t,u")
        self.assertEqual(self._save(opened,FIRST+"<p>mine</p>")["action"],"update")
        row=ns.note_row(ns._db_path(),self.note_id)
        self.assertEqual(row[:3],("New name","Other","t,u"))
        self.assertIn("mine",row[3])
    def test_a_name_both_changed_asks(self):
        opened=self._open(FIRST)
        ns.save_note(ns._db_path(),self.note_id,"Theirs","G",FIRST,None,"t")
        self.assertEqual(self._save(opened,FIRST+"<p>mine</p>",name="Mine")["action"],"newer")
        self.assertEqual(ns.note_row(ns._db_path(),self.note_id)[0],"Theirs")
    def test_a_link_that_was_settled_or_renamed_does_not_ask(self):
        other=self.api.save(None,"Linked","G",FIRST,[],"")["id"]
        link=lambda data:f'<p><a href="notelink:{ns._encode_note_link_data(data)}">Linked</a></p>'
        opened=self._open(FIRST+link({"note_id":other,"note_name":"Linked"}))
        ns.save_note(ns._db_path(),other,"Renamed","G",FIRST,None,"")
        self._store(FIRST+link({"note_id":other,"note_name":"Renamed"}))
        self.assertEqual(self._save(opened,opened["content_html"]+"<p>mine</p>")["action"],"update")
        self.assertIn("mine",self._content())
    def test_a_pending_link_that_was_settled_does_not_ask(self):
        from Cores.Services import ai_note_links as links
        pending=f'<p><a href="notelink:{ns._encode_note_link_data({"note_name":"Later"})}">Later</a></p>'
        self._store(FIRST+pending)
        opened=self.api.edit_content(self.note_id)
        later=self.api.save(None,"Later","G",FIRST,[],"")["id"]
        links.settle_pending(later,"Later")
        self.assertNotEqual(self._content(),FIRST+pending)
        self.assertEqual(self._save(opened,opened["content_html"]+"<p>mine</p>")["action"],"update")
    def test_marks_the_ai_put_in_a_block_stay(self):
        opened=self._open(FIRST+self._card())
        self._store(FIRST+self._card(command="nmap {IPv4} {!x}"))
        self.assertEqual(self._save(opened,"<p>mine</p>"+FIRST+self._card())["action"],"update")
        self.assertIn("mine",self._content())
        self.assertEqual([card["command"] for card in ns.extract_editor_cmd_cards(self._content())],["nmap {IPv4} {!x}"])
    def test_a_block_whose_text_changed_or_that_both_changed_asks(self):
        for theirs,mine in (("nmap -A {IPv4} {x}","nmap {IPv4} {x}"),("nmap {IPv4} {!x}","nmap -sV {IPv4} {x}"),("nmap {IPv4} {!x}",None)):
            opened=self._open(FIRST+self._card())
            self._store(FIRST+self._card(command=theirs))
            before=self._content()
            self.assertEqual(self._save(opened,FIRST+"<p>mine</p>"+(self._card(command=mine) if mine else ""))["action"],"newer",(theirs,mine))
            self.assertEqual(self._content(),before)
    def _asks_and_keeps(self,opened,mine):
        before=self._content()
        self.assertEqual(self._save(opened,mine)["action"],"newer")
        self.assertEqual(self._content(),before)
    def test_an_element_that_was_renamed_asks(self):
        opened=self._open(FIRST+"<p>use {IPv4} here</p>"+self._card())
        ts._rename_placeholders_db(ns._db_path(),["IPv4"],"Host")
        self.assertIn("{Host}",self._content())
        self._asks_and_keeps(opened,FIRST+"<p>use {IPv4} here and {IPv4} there</p>"+self._card())
    def test_names_the_ai_replaced_are_never_replaced_in_what_the_operator_typed(self):
        opened=self._open("<p>Host {IPv4}</p>"+self._card(command="nmap {IPv4}"))
        self._store("<p>Host {DC_IP}</p>"+self._card(command="nmap {DC_IP}"))
        typed="<p>Host {IPv4}</p>"+self._card(command="nmap {IPv4}")+self._card(cid="c2",cmd_note_title="Mine",command="rm -rf /srv/{IPv4}")
        self._asks_and_keeps(opened,typed)
        answer=self._save(opened,typed)
        self.assertEqual(self.api.save(self.note_id,"N","G",typed,[],"t","",{"rev":answer["rev"]})["action"],"update")
        self.assertEqual([card["command"] for card in ns.extract_editor_cmd_cards(self._content())],["nmap {IPv4}","rm -rf /srv/{IPv4}"])
        versions=[ns._history_row(self.note_id,row["id"])[0] for row in ns.list_versions(self.note_id)]
        self.assertTrue(any("{DC_IP}" in text for text in versions))
    def test_a_name_that_became_one_that_was_there_asks(self):
        opened=self._open("<p>{A1} and {B1}</p>")
        self._store("<p>{B1} and {B1}</p>")
        self._asks_and_keeps(opened,"<p>{A1} and {B1}</p><p>{A1} is different</p>")
    def test_a_copy_the_operator_made_of_a_marked_block_asks(self):
        opened=self._open(FIRST+self._card())
        self._store(FIRST+self._card(command="nmap {IPv4} {!x}"))
        self._asks_and_keeps(opened,FIRST+self._card()+self._card())
    def test_text_that_looks_like_a_block_or_a_link_is_text(self):
        marked=dict(self.CARD,command="nmap {IPv4} {!x}")
        for kind,encode in (("cmdcard:",ns._encode_cmd_data),("cmd:edit:",ns._encode_cmd_data)):
            old,new=kind+encode(self.CARD),kind+encode(marked)
            opened=self._open("<p>"+old+"</p>"+self._card())
            self._store("<p>"+new+"</p>"+self._card())
            self._asks_and_keeps(opened,"<p>"+old+" mine</p>"+self._card())
            opened=self._open(FIRST+self._card())
            self._store(FIRST+self._card(command="nmap {IPv4} {!x}"))
            self.assertEqual(self._save(opened,"<p>"+old+"</p>"+self._card())["action"],"update")
            self.assertIn("<p>"+old+"</p>",self._content())
        other=self.api.save(None,"Linked","G",FIRST,[],"")["id"]
        token=lambda name:"notelink:"+ns._encode_note_link_data({"note_id":other,"note_name":name})
        opened=self._open("<p>"+token("Linked")+"</p>")
        self._store("<p>"+token("Other text")+"</p>")
        self._asks_and_keeps(opened,"<p>mine</p>")
    def test_a_rename_together_with_another_change_asks(self):
        opened=self._open(FIRST+"<p>use {IPv4} here</p>")
        self._store(SECOND+"<p>use {Host} here</p>")
        self.assertEqual(self._save(opened,FIRST+"<p>use {IPv4} here</p><p>mine</p>")["action"],"newer")
    def test_the_next_save_of_the_same_edit_does_not_take_the_merge_back(self):
        opened=self._open(FIRST+self._card())
        self._store(FIRST+self._card(command="nmap {IPv4} {!x}"))
        answer=self._save(opened,FIRST+"<p>one</p>"+self._card())
        again=self._save(dict(opened,base=answer["base"]),FIRST+"<p>one two</p>"+self._card())
        self.assertEqual(again["action"],"update")
        self.assertIn("one two",self._content())
        self.assertEqual([card["command"] for card in ns.extract_editor_cmd_cards(self._content())],["nmap {IPv4} {!x}"])
    def test_a_write_between_the_merge_and_the_save_is_not_lost(self):
        opened=self._open(FIRST+self._card())
        self._store(FIRST+self._card(command="nmap {IPv4} {!x}"))
        original=api._note_merge.merge
        def written_meanwhile(*args):
            merged=original(*args)
            self._store(SECOND)
            return merged
        api._note_merge.merge=written_meanwhile
        try:
            with self.assertRaises(ns.NoteChanged):self._save(opened,FIRST+"<p>mine</p>"+self._card())
        finally:api._note_merge.merge=original
        self.assertIn("second, newer",self._content())
    def test_damaged_bases_ask(self):
        self._open(FIRST);self._store(SECOND)
        for base in ({},{"rev":"x"},{"rev":"x","name":"N","group":"G","tags":"t","content":None},{"rev":5}):
            self.assertEqual(self.api.save(self.note_id,"N","G",FIRST,[],"t","",base)["action"],"newer",base)
class NotesMergePropertyTest(unittest.TestCase):
    NAMES=("IPv4","DC_IP","A1","B1","x")
    WORDS=("ping {%s}","host {%s} and {%s}","plain words","{!%s} text","&lt;b&gt; {%s}","cmdcard:abc","rm -rf /srv/{%s}")
    COMMANDS=("nmap {%s}","rm -rf /srv/{%s}","echo {!%s} {%s}","curl {{%s}} {=%s}","awk '{print}'")
    def _fill(self,pick):
        text=pick.choice(self.WORDS)
        return text%tuple(pick.choice(self.NAMES) for _ in range(text.count("%s")))
    def _block(self,pick,cid):
        command=pick.choice(self.COMMANDS)
        return {"kind":"card","cid":cid,"title":pick.choice(("T","U")),"command":command%tuple(pick.choice(self.NAMES) for _ in range(command.count("%s")))}
    def _part(self,pick,cid):return self._block(pick,cid) if pick.random()<0.4 else {"kind":"p" if pick.random()<0.8 else "h1","text":self._fill(pick),"folded":False}
    def _html(self,parts):
        out=[]
        for part in parts:
            if part["kind"]=="card":out.append("<p>"+ns._cmd_card_token_html({"cid":part["cid"],"cmd_note_title":part["title"],"category":"c","sub_category":"s","description":"","tags":"","command":part["command"]})+"</p>")
            else:out.append("<"+part["kind"]+(' data-collapsed="1"' if part["folded"] and part["kind"]=="h1" else "")+">"+part["text"]+"</"+part["kind"]+">")
        return "".join(out)
    def _remark(self,pick,command):
        spans=[span for span in elements.parse(command)]
        return elements.toggle(command,pick.choice(spans)["start"]) if spans else command
    def _changed(self,pick,parts,prefix,typing):
        parts=[dict(part) for part in parts]
        how=pick.choice(("rename","swap","marks","fold","text","add","remove","none","marks","command"))
        if how in ("rename","swap"):
            old,new=pick.sample(self.NAMES,2)
            swap=lambda text:text.replace("{"+old+"}","{"+new+"}")
            for part in parts:
                key="command" if part["kind"]=="card" else "text"
                part[key]=swap(part[key])
        elif how in ("marks","command"):
            for part in parts:
                if part["kind"]=="card" and pick.random()<0.7:part["command"]=self._remark(pick,part["command"]) if how=="marks" else part["command"]+" -v"
        elif how=="fold":
            for part in parts:
                if part["kind"]=="h1":part["folded"]=True
        elif how=="text":
            for part in parts[:1]:part["title" if part["kind"]=="card" else "text"]=self._fill(pick)
        elif how=="remove" and parts:parts.pop(pick.randrange(len(parts)))
        if how=="add" or typing and pick.random()<0.7:parts.insert(pick.randrange(len(parts)+1),self._part(pick,prefix+str(pick.randrange(9))))
        return parts
    def _read(self,content):
        content=ns.apply_folds(content,[])
        cards=[ns._decode_cmd_data(token) for token in re.findall(r'<img[^>]*src="cmdcard:([A-Za-z0-9_-]+)',content)]
        return re.sub(r'(<a href="cmd:edit:|<img src="cmdcard:)[A-Za-z0-9_-]+',r"\1",content),cards
    def test_a_merge_is_exactly_what_the_operator_sent(self):
        pick=random.Random(20261130)
        merged=0;marked=0
        with mock.patch.object(ns,"_load_notes",return_value=[]):
            for _round in range(6000):
                base=[self._part(pick,"c"+str(index)) for index in range(pick.randrange(1,5))]
                stored,mine=self._changed(pick,base,"s",False),self._changed(pick,base,"m",True)
                base_html,stored_html,mine_html=self._html(base),self._html(stored),self._html(mine)
                result=note_merge.merge({"name":"N","group":"G","tags":"t","content":base_html},("N","G","t",stored_html),("N","G","t",mine_html),None)
                if result is None:continue
                merged+=1
                (text,cards),(sent_text,sent_cards)=self._read(result[3]),self._read(mine_html)
                detail=(base_html,stored_html,mine_html,result[3])
                self.assertEqual(result[:3],("N","G","t"))
                self.assertEqual(text,sent_text,detail)
                self.assertEqual(len(cards),len(sent_cards),detail)
                untouched={part["cid"]:part["command"] for part in base if part["kind"]=="card"}
                for card,sent in zip(cards,sent_cards):
                    self.assertEqual({key:value for key,value in card.items() if key!="command"},{key:value for key,value in sent.items() if key!="command"},detail)
                    if card["command"]==sent["command"]:continue
                    marked+=1
                    self.assertEqual(untouched.get(sent["cid"]),sent["command"],detail)
                    self.assertEqual(elements.plain(card["command"]),elements.plain(sent["command"]),detail)
                base_text,base_cards=self._read(base_html);stored_text,stored_cards=self._read(stored_html)
                if stored_html!=mine_html:
                    self.assertEqual(stored_text,base_text,detail)
                    self.assertEqual([elements.plain(card["command"]) for card in stored_cards],[elements.plain(card["command"]) for card in base_cards],detail)
        self.assertGreater(merged,500)
        self.assertGreater(marked,50)
if __name__=="__main__":unittest.main()
