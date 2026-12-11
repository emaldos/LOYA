import os,re,sys,json,base64,shutil,zipfile,subprocess,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores.Services import notes_service as ns
from Cores.Bridge import api
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER=os.path.join(ROOT,"tests","js","notes_desktop.js")
HOSTILE='<img src=x onerror="alert(1)">'
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
class NotesDesktopTest(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        ns._SB_META_CACHE.clear();ns._SB_TEXT_CACHE.clear()
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._semantic_svc,"remove_note",api._semantic_svc.remove_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for mod,name,_ in self._stubs:setattr(mod,name,lambda *a,**k:0)
        self.api=api.NotesAPI()
        self.api._sidebar_targets=lambda:[]
    def tearDown(self):
        for mod,name,fn in self._stubs:setattr(mod,name,fn)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        ns._SB_META_CACHE.clear();ns._SB_TEXT_CACHE.clear()
        self.iso.stop()
    def _note(self,name,group="",tags=""):
        return self.api.save(None,name,group,"<p>body</p>",[],tags)["id"]
    def _stored(self):
        with open(os.path.join(self.dir,"settings.json"),encoding="utf-8") as handle:return json.load(handle)["note"]["sidebar"]
    def _tamper(self,values):
        path=os.path.join(self.dir,"settings.json")
        data={}
        if os.path.isfile(path):
            with open(path,encoding="utf-8") as handle:data=json.load(handle)
        data.setdefault("note",{}).setdefault("sidebar",{}).update(values)
        with open(path,"w",encoding="utf-8") as handle:json.dump(data,handle)
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
    def test_desktop_is_on_with_large_icons_by_default(self):
        prefs=self.api.sidebar_prefs()
        self.assertIs(prefs["desktop"],True)
        self.assertEqual(prefs["desktop_layout"],"icons")
        self.assertIs(self.api.sidebar()["prefs"]["desktop"],True)
        self.assertNotIn("desktop_chosen",prefs)
    def test_an_install_that_never_chose_gets_the_desktop(self):
        self._tamper({"desktop":False,"view":"tags"})
        prefs=self.api.sidebar_prefs()
        self.assertEqual((prefs["desktop"],prefs["view"]),(True,"tags"))
        for flag in ("yes",1,"true",None,[True]):
            self._tamper({"desktop":False,"desktop_chosen":flag})
            self.assertIs(self.api.sidebar_prefs()["desktop"],True,flag)
    def test_a_deliberate_off_stays_off(self):
        self.assertIs(self.api.set_sidebar_pref("desktop",False)["desktop"],False)
        self.assertEqual((self._stored()["desktop"],self._stored()["desktop_chosen"]),(False,True))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.assertIs(self.api.sidebar_prefs()["desktop"],False)
        self.assertIs(self.api.sidebar()["prefs"]["desktop"],False)
        self.api.set_sidebar_pref("density","compact")
        self.assertIs(self.api.sidebar_prefs()["desktop"],False)
        self.assertIs(self.api.set_sidebar_pref("desktop",True)["desktop"],True)
    def test_desktop_switch_needs_a_real_true(self):
        save=self.api.set_sidebar_pref
        self.assertIs(save("desktop",True)["desktop"],True)
        self.assertIs(self._stored()["desktop"],True)
        for value in ("yes",1,"true",None,[True],{"on":True},HOSTILE):
            self.assertIs(save("desktop",value)["desktop"],False,value)
        self.assertIs(self._stored()["desktop"],False)
        with self.assertRaises(ValueError):save("desktop_chosen",False)
    def test_desktop_layout_is_one_of_two(self):
        save=self.api.set_sidebar_pref
        self.assertEqual(save("desktop_layout","Details")["desktop_layout"],"details")
        self.assertEqual(self._stored()["desktop_layout"],"details")
        for value in (HOSTILE,"list","../details",7,None,["details"],{"layout":"details"}):
            self.assertEqual(save("desktop_layout",value)["desktop_layout"],"icons",value)
        self.assertEqual(self._stored()["desktop_layout"],"icons")
    def test_a_tampered_settings_file_is_read_as_defaults(self):
        self.api.set_sidebar_pref("desktop",True)
        path=os.path.join(self.dir,"settings.json")
        with open(path,encoding="utf-8") as handle:data=json.load(handle)
        data["note"]["sidebar"].update({"desktop":"0","desktop_layout":HOSTILE})
        with open(path,"w",encoding="utf-8") as handle:json.dump(data,handle)
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        prefs=self.api.sidebar_prefs()
        self.assertIs(prefs["desktop"],True)
        self.assertEqual(prefs["desktop_layout"],"icons")
    def test_desktop_prefs_keep_the_other_sidebar_prefs(self):
        self.api.set_sidebar_pref("nested",False);self.api.set_sidebar_pref("density","compact")
        self.api.set_sidebar_pref("desktop",True);self.api.set_sidebar_pref("desktop_layout","details")
        prefs=self.api.sidebar_prefs()
        self.assertEqual((prefs["nested"],prefs["density"],prefs["desktop"],prefs["desktop_layout"]),(False,"compact",True,"details"))
        with self.assertRaises(ValueError):self.api.set_sidebar_pref("desktop_path","C:/Windows")
    def test_sidebar_payload_has_what_the_desktop_draws(self):
        first=self._note("Kickoff","Clients/ACME","client, meeting");self._note(HOSTILE,HOSTILE,HOSTILE);self._note("Loose")
        self.api.create_group("Empty shelf")
        self.api.set_pinned(first,"Kickoff",True)
        data=self.api.sidebar()
        rows={row["note_name"]:row for row in data["notes"]}
        self.assertEqual(set(rows),{"Kickoff",HOSTILE,"Loose"})
        for key in ("id","note_name","group_name","tags","updated_ts","updated_label","pinned","archived"):self.assertIn(key,rows["Kickoff"])
        self.assertEqual((rows["Kickoff"]["group_name"],rows["Kickoff"]["pinned"],rows["Loose"]["group_name"]),("Clients/ACME",True,""))
        self.assertEqual(rows[HOSTILE]["group_name"],HOSTILE)
        self.assertIn("Empty shelf",data["groups"])
    def test_moving_a_note_to_a_folder_uses_the_validated_move(self):
        note=self._note("Kickoff","Clients/ACME")
        self.api.move_note(note,"Clients/Globex")
        self.assertEqual(self.api.get(note)["group_name"],"Clients/Globex")
        self.api.move_note(note,"")
        self.assertEqual(self.api.get(note)["group_name"],"")
        with self.assertRaises(ValueError):self.api.move_note(999999,"Clients")
    def test_deleting_a_folder_still_needs_the_plan_and_the_word(self):
        note=self._note("Kickoff","Clients/ACME")
        plan=self.api.delete_group_plan("Clients/ACME")
        self.assertEqual((plan["empty"],plan["notes"]),(False,1))
        for word,token in (("",plan["token"]),("confirm",plan["token"]),("CONFIRM","wrong")):
            with self.assertRaises(ValueError):self.api.delete_group("Clients/ACME",word,token)
        self.assertEqual(self.api.get(note)["group_name"],"Clients/ACME")
    def _row(self,note_id):
        return next(row for row in self.api.sidebar()["notes"] if row["id"]==note_id)
    def _command_note(self,name,group=""):
        card={"cid":"c0","cmd_note_title":"scan","category":"Recon","sub_category":"","description":"","tags":"","command":"nmap -sV {IP}"}
        return self.api.save(None,name,group,'<p>body</p><span class="cmd-card-marker" data-cid="c0"></span>',[card],"web")["id"]
    def test_rename_note_keeps_everything_but_the_name(self):
        note=self._command_note("Kickoff","Clients/ACME")
        before=ns.note_by_id(note)
        result=ns.rename_note(note,"  Kickoff   call ",before["updated_at"])
        after=ns.note_by_id(note)
        self.assertEqual((result["id"],result["note_name"],result["action"],result["updated_at"]),(note,"Kickoff call","update",after["updated_at"]))
        self.assertEqual((after["note_name"],after["group_name"],after["tags"],after["content"],after["created_at"]),("Kickoff call",before["group_name"],before["tags"],before["content"],before["created_at"]))
        self.assertEqual([row["note_name"] for row in self.api.sidebar()["notes"]],["Kickoff call"])
        self.assertEqual(self.api.get(note)["note_name"],"Kickoff call")
    def test_rename_note_carries_its_command_rows(self):
        note=self._command_note("Kickoff")
        dbp=ns._db_path()
        def rows():
            with ns._common_db.connection(dbp,timeout=5) as con:return [tuple(row) for row in con.execute("SELECT id,command,note_name FROM Commands WHERE note_id=? ORDER BY id",(note,)).fetchall()]
        before=rows()
        ns.rename_note(note,"Kickoff call")
        self.assertEqual(len(before),1)
        self.assertEqual(rows(),[(before[0][0],before[0][1],"Kickoff call")])
        self.assertEqual(len(ns._load_note_commands(dbp,note_id=note,note_name="Kickoff call")),1)
        self.assertEqual(self._row(note)["cmds"],1)
    def test_rename_note_keeps_pin_recent_order_and_links(self):
        first=self._note("Alpha","Recon");second=self._note("Beta","Recon");third=self._note("Gamma","Recon")
        token=self.api.link_token(second,"Beta")
        index=self.api.save(None,"Index","",f'<p>see <a href="notelink:{token}">Beta</a></p>',[],"")["id"]
        self.api.set_pinned(second,"Beta",True);self.api.touch_recent(second,"Beta")
        self.api.start_manual_order([first,second,third,index],["Recon"]);self.api.reorder_notes("Recon",[third,second,first])
        positions={row["id"]:row["position"] for row in self.api.sidebar()["notes"]}
        ns.rename_note(second,"Beta two")
        data=self.api.sidebar()
        self.assertEqual(data["pinned"],[second])
        self.assertIn(second,data["recent"])
        self.assertEqual({row["id"]:row["position"] for row in data["notes"]},positions)
        self.assertTrue(self._row(second)["pinned"])
        self.assertIn("Beta two",self.api.get(index)["content_html"])
        self.assertEqual([link["id"] for link in self.api.get(second)["linked"]],[index])
    def test_rename_note_adds_one_history_entry(self):
        note=self._note("Kickoff")
        before=len(self.api.versions(note))
        ns.rename_note(note,"Kickoff call")
        self.assertEqual(len(self.api.versions(note)),before+1)
        self.assertEqual(ns.rename_note(note,"Kickoff call")["action"],"unchanged")
        self.assertEqual(len(self.api.versions(note)),before+1)
    def test_rename_note_refuses_a_name_that_is_taken(self):
        first=self._note("Alpha");self._note("Beta")
        with self.assertRaises(ValueError) as caught:ns.rename_note(first,"Beta")
        self.assertIn("already exists",str(caught.exception))
        self.assertEqual(ns.note_by_id(first)["note_name"],"Alpha")
    def test_rename_note_refuses_bad_names(self):
        note=self._note("Alpha")
        for name in ("","   ","\t\n",None,7,["Beta"],{"name":"Beta"},"x"*301,"bad\x00name","bad\x1bname","bad\x7fname"):
            with self.assertRaises(ValueError,msg=repr(name)):ns.rename_note(note,name)
        self.assertEqual(ns.note_by_id(note)["note_name"],"Alpha")
        self.assertEqual(ns.rename_note(note,"x"*300)["note_name"],"x"*300)
    def test_rename_note_refuses_bad_ids(self):
        self._note("Alpha")
        for note_id in (None,True,False,"1",1.0,0,-1,999999,[1]):
            with self.assertRaises(ValueError,msg=repr(note_id)):ns.rename_note(note_id,"Beta")
        self.assertEqual([row["note_name"] for row in self.api.sidebar()["notes"]],["Alpha"])
    def test_rename_note_refuses_a_note_that_changed_meanwhile(self):
        note=self._note("Alpha")
        seen=ns.note_by_id(note)["updated_at"]
        with ns._common_db.connection(ns._db_path(),timeout=5) as con:con.execute("UPDATE Notes SET updated_at=? WHERE id=?",("2031-01-01T00:00:00+00:00",note))
        with self.assertRaises(ns.NoteChanged):ns.rename_note(note,"Beta",seen)
        self.assertEqual(ns.note_by_id(note)["note_name"],"Alpha")
        self.assertEqual(ns.rename_note(note,"Beta","2031-01-01T00:00:00+00:00")["note_name"],"Beta")
        self.assertEqual(ns.rename_note(note,"Gamma",{"not":"text"})["note_name"],"Gamma")
    def test_rename_note_is_all_or_nothing(self):
        note=self._command_note("Alpha")
        history=len(self.api.versions(note))
        original=ns._sync_commands
        def broken(*arguments,**keywords):raise RuntimeError("disk full")
        ns._sync_commands=broken
        try:
            with self.assertRaises(RuntimeError):ns.rename_note(note,"Beta")
        finally:ns._sync_commands=original
        self.assertEqual(ns.note_by_id(note)["note_name"],"Alpha")
        self.assertEqual(len(self.api.versions(note)),history)
        self.assertEqual(len(ns._load_note_commands(ns._db_path(),note_id=note,note_name="Alpha")),1)
    def test_rename_note_stores_a_hostile_name_as_plain_text(self):
        note=self._note("Alpha")
        self.assertEqual(ns.rename_note(note,HOSTILE)["note_name"],HOSTILE)
        self.assertEqual(self._row(note)["note_name"],HOSTILE)
    def test_rename_note_works_on_an_archived_note_without_reviving_it(self):
        note=self._note("Alpha")
        api._archive_svc.archive("notes",note)
        ns.rename_note(note,"Beta")
        self.assertTrue(ns.note_by_id(note)["archived"])
        self.assertEqual(ns.note_by_id(note)["note_name"],"Beta")
    def test_moving_a_folder_under_another_uses_the_validated_move(self):
        note=self._note("Kickoff","Clients/ACME");inner=self._note("VPN","Clients/ACME/Access");self._note("Contract","Archive")
        self.api.move_group("Clients/ACME","Archive")
        self.assertEqual((self.api.get(note)["group_name"],self.api.get(inner)["group_name"]),("Archive/ACME","Archive/ACME/Access"))
        for target in ("Archive/ACME","Archive/ACME/Access"):
            with self.assertRaises(ValueError):self.api.move_group("Archive/ACME",target)
        with self.assertRaises(ValueError):self.api.move_group("Archive/ACME","No such folder")
        self.api.move_group("Archive/ACME","")
        self.assertEqual(self.api.get(inner)["group_name"],"ACME/Access")
    def _attachment_note(self,name,group=""):
        made=ns.save_pending_attachment("shot.png","data:image/png;base64,"+base64.b64encode(PNG).decode("ascii"))
        html='<p>see</p><figure class="note-embed" data-attachment-id="%s"><img src="%s"></figure>'%(made["id"],made["url"])
        return self.api.save(None,name,group,html,[],"evidence")["id"],made["id"]
    def test_sidebar_rows_carry_a_word_count(self):
        note=self.api.save(None,"Words","",'<p>one two&nbsp;three</p><img src="a b c"><p>four</p>',[],"")["id"]
        self.assertEqual(self._row(note)["words"],4)
        self.assertEqual((ns.note_word_count(None),ns.note_word_count("<p></p>"),ns.note_word_count("a<br>b")),(0,0,2))
    def test_duplicate_note_copies_content_tags_and_group(self):
        note=self._command_note("Kickoff","Clients/ACME")
        result=ns.duplicate_note(note)
        copy=ns.note_by_id(result["id"]);source=ns.note_by_id(note)
        self.assertNotEqual(result["id"],note)
        self.assertEqual((result["note_name"],result["group_name"],result["source_id"]),("Kickoff (copy)","Clients/ACME",note))
        self.assertEqual((copy["note_name"],copy["group_name"],copy["tags"],copy["content"]),("Kickoff (copy)",source["group_name"],source["tags"],source["content"]))
        self.assertEqual(source["note_name"],"Kickoff")
        self.assertEqual((self._row(result["id"])["cmds"],self._row(note)["cmds"]),(1,1))
        self.assertEqual(len(ns._load_note_commands(ns._db_path(),note_id=result["id"],note_name="Kickoff (copy)")),1)
        self.assertEqual(ns.duplicate_note(note)["note_name"],"Kickoff (copy 2)")
        self.assertEqual(ns.duplicate_note(result["id"])["note_name"],"Kickoff (copy) (copy)")
    def test_duplicate_note_into_another_folder_or_the_top(self):
        note=self._note("Kickoff","Clients/ACME","client")
        moved=ns.duplicate_note(note,"  Clients/Globex ")
        top=ns.duplicate_note(note,"")
        self.assertEqual((moved["group_name"],top["group_name"]),("Clients/Globex",""))
        self.assertIn("Clients/Globex",self.api.sidebar()["groups"])
        self.assertEqual(ns.note_by_id(note)["group_name"],"Clients/ACME")
        self.assertEqual(ns.note_by_id(top["id"])["tags"],"client")
    def test_duplicate_note_gives_the_copy_its_own_attachment_files(self):
        note,attachment=self._attachment_note("Evidence")
        result=ns.duplicate_note(note)
        copy=ns.note_by_id(result["id"])["content"]
        new=re.findall(r'data-attachment-id="([^"]+)"',copy)
        self.assertEqual(len(new),1)
        self.assertNotEqual(new[0],attachment)
        self.assertNotIn(attachment,copy)
        self.assertRegex(new[0],r"^[0-9a-f]{16}$")
        old_file=os.path.join(ns._attachments_root(),str(note),attachment+".png");new_file=os.path.join(ns._attachments_root(),str(result["id"]),new[0]+".png")
        self.assertTrue(os.path.isfile(old_file));self.assertTrue(os.path.isfile(new_file))
        self.assertIn(ns._file_url(new_file),copy)
        self.assertEqual(os.listdir(ns._attachments_pending_dir()),[])
        with open(new_file,"rb") as handle:self.assertEqual(ns.attachment_bytes(handle.read()),PNG)
        self.api.delete(note);ns.purge_note_attachments(note)
        self.assertTrue(os.path.isfile(new_file))
        self.assertEqual(ns.attachment_view(new[0])["size"],len(PNG))
    def test_duplicate_note_ignores_attachment_ids_that_are_not_ids(self):
        note=self.api.save(None,"Odd","",'<p>x</p><figure class="note-embed" data-attachment-id="../../secrets"></figure><figure class="note-embed" data-attachment-id="deadbeefdeadbeef"></figure>',[],"")["id"]
        result=ns.duplicate_note(note)
        self.assertEqual(ns.note_by_id(result["id"])["content"],ns.note_by_id(note)["content"])
        self.assertEqual(os.listdir(ns._attachments_pending_dir()),[])
    def test_duplicate_note_refuses_bad_input(self):
        note=self._note("Alpha")
        for note_id in (None,True,"1",1.5,0,-3,999999,[note]):
            with self.assertRaises(ValueError,msg=repr(note_id)):ns.duplicate_note(note_id)
        for group in (7,["Recon"],{"g":1},"x"*301,"bad\x00group","__ungrouped__"):
            with self.assertRaises(ValueError,msg=repr(group)):ns.duplicate_note(note,group)
        self.assertEqual([row["note_name"] for row in self.api.sidebar()["notes"]],["Alpha"])
    def test_duplicate_note_keeps_a_long_name_inside_the_limit(self):
        note=self._note("x"*300)
        name=ns.duplicate_note(note)["note_name"]
        self.assertEqual((len(name),name.endswith(" (copy)")),(300,True))
    def test_duplicate_note_of_an_archived_note_is_a_live_note(self):
        note=self._note("Alpha")
        api._archive_svc.archive("notes",note)
        copy=ns.duplicate_note(note)
        self.assertFalse(ns.note_by_id(copy["id"])["archived"])
        self.assertTrue(ns.note_by_id(note)["archived"])
    def test_duplicate_group_copies_notes_and_sub_folders(self):
        first=self._note("Kickoff","Clients/ACME");inner=self._note("VPN","Clients/ACME/Access");self._note("Contract","Clients/Globex")
        hidden=self._note("Old","Clients/ACME");api._archive_svc.archive("notes",hidden)
        self.api.create_group("Clients/ACME/Empty")
        result=ns.duplicate_group("Clients/ACME","Clients")
        self.assertEqual((result["group"],result["notes"]),("Clients/ACME (copy)",2))
        groups={row["note_name"]:row["group_name"] for row in self.api.sidebar()["notes"]}
        self.assertEqual((groups["Kickoff (copy)"],groups["VPN (copy)"],groups["Kickoff"],groups["VPN"]),("Clients/ACME (copy)","Clients/ACME (copy)/Access","Clients/ACME","Clients/ACME/Access"))
        self.assertNotIn("Old (copy)",groups)
        self.assertIn("Clients/ACME (copy)/Empty",self.api.sidebar()["groups"])
        self.assertEqual(ns.duplicate_group("Clients/ACME","Clients")["group"],"Clients/ACME (copy 2)")
        self.assertEqual(ns.duplicate_group("Clients/ACME","")["group"],"ACME (copy)")
        self.assertEqual(ns.duplicate_group("Clients/ACME","Clients/ACME")["group"],"Clients/ACME/ACME (copy)")
        self.assertEqual({first,inner}&set(result["note_ids"]),set())
    def test_duplicate_group_keeps_every_copy_of_a_long_path_inside_the_limit(self):
        parent="P"*200;folder=parent+"/"+"F"*95
        self._note("Deep",folder);self._note("Deeper",folder+"/Sub")
        made=[ns.duplicate_group(folder,parent)["group"] for _ in range(3)]
        self.assertEqual(len(set(name.lower() for name in made)),3)
        groups={row["group_name"] for row in self.api.sidebar()["notes"]}
        self.assertTrue(all(len(name)<=ns.NOTE_NAME_MAX for name in groups),max(len(name) for name in groups))
        self.assertTrue(made[0].endswith(" (copy)") and made[1].endswith(" (copy 2)") and made[2].endswith(" (copy 3)"))
        self.assertTrue(all(name+"/Sub" in groups for name in made))
    def test_duplicate_group_refuses_when_the_parent_leaves_no_room(self):
        parent="P"*296;self.api.create_group(parent);self._note("Deep","Short")
        with self.assertRaises(ValueError):ns.duplicate_group("Short",parent)
        self.assertEqual(len(self.api.sidebar()["notes"]),1)
    def test_case_only_folder_rename_renames_the_folder(self):
        self._note("Kickoff","acme");self._note("VPN","acme/Access");self.api.create_group("empty")
        self.assertEqual(self.api.rename_group("acme","ACME"),1)
        self.assertEqual(self.api.rename_group("acme/Access","ACME/Access"),1)
        self.api.rename_group("empty","Empty")
        sidebar=self.api.sidebar()
        self.assertEqual(sorted(row["group_name"] for row in sidebar["notes"]),["ACME","ACME/Access"])
        self.assertIn("Empty",sidebar["groups"]);self.assertNotIn("empty",sidebar["groups"])
        self.assertEqual(self.api.rename_group("ACME","ACME"),0)
    def test_case_only_note_rename_renames_the_note(self):
        note=self._note("Alpha","acme")
        result=self.api.rename_note(note,"alpha")
        self.assertEqual(result["note_name"],"alpha")
        self.assertEqual([row["note_name"] for row in self.api.sidebar()["notes"]],["alpha"])
    def test_duplicate_group_refuses_bad_input(self):
        self._note("Kickoff","Clients/ACME")
        for group,parent in (("","" ),("__ungrouped__",""),("No such",""),("Clients/ACME","No such"),(None,""),("Clients/ACME",7),(["Clients/ACME"],""),("Clients/ACME","x"*301)):
            with self.assertRaises(ValueError,msg=repr((group,parent))):ns.duplicate_group(group,parent)
        self.api.set_sidebar_pref("nested",False)
        with self.assertRaises(ValueError):ns.duplicate_group("Clients/ACME","Clients/ACME")
        self.assertEqual(ns.duplicate_group("Clients/ACME","")["group"],"Clients/ACME (copy)")
        self.assertEqual(len(self.api.sidebar()["notes"]),2)
    def test_export_one_note_is_one_markdown_file(self):
        note=self.api.save(None,"Kick: off?","Clients/ACME",'<h2>Plan</h2><p>call <b>them</b></p><script>alert(1)</script>',[],"")["id"]
        plan=ns.export_selection_plan([note])
        self.assertEqual((plan["single"],plan["default"]),(True,"Kick_ off_.md"))
        out=os.path.join(self.dir,"one.md")
        result=ns.export_selection_write(out,plan)
        self.assertEqual(result,{"notes":1,"file":"one.md","single":True})
        with open(out,encoding="utf-8") as handle:text=handle.read()
        self.assertTrue(text.startswith("# Kick: off?\n\n_Group: Clients/ACME_\n\n"))
        self.assertIn("call them",text)
        for bad in ("<script","<b>","<h2>","alert(1)"):self.assertNotIn(bad,text)
    def test_export_matches_the_existing_markdown_export(self):
        note=self._command_note("Kickoff","Clients/ACME")
        whole=os.path.join(self.dir,"all.zip");part=os.path.join(self.dir,"part.zip")
        exporter=ns.NotesExport();exporter.export_markdown_zip(whole,exporter.load())
        other=self._note("Other","Clients/ACME")
        ns.export_selection_write(part,ns.export_selection_plan([note,other],None,"Clients/ACME"))
        with zipfile.ZipFile(whole) as archive:expected=archive.read("Kickoff.md")
        with zipfile.ZipFile(part) as archive:self.assertEqual(archive.read("Kickoff.md"),expected)
    def test_export_folders_keeps_the_structure_under_the_open_folder(self):
        self._note("Kickoff","Clients/ACME");self._note("VPN","Clients/ACME/Access");self._note("Contract","Clients/Globex");loose=self._note("Loose")
        hidden=self._note("Old","Clients/ACME");api._archive_svc.archive("notes",hidden)
        plan=ns.export_selection_plan([loose],["Clients/ACME","clients/acme"],"Clients")
        self.assertEqual((plan["single"],plan["default"]),(False,"notes.zip"))
        out=os.path.join(self.dir,"tree.zip")
        self.assertEqual(ns.export_selection_write(out,plan)["notes"],3)
        with zipfile.ZipFile(out) as archive:self.assertEqual(sorted(archive.namelist()),["ACME/Access/VPN.md","ACME/Kickoff.md","Loose.md"])
        self.assertEqual(ns.export_selection_plan(None,["Clients"],"")["default"],"Clients.zip")
        with zipfile.ZipFile(out,"w") as archive:pass
        ns.export_selection_write(out,ns.export_selection_plan(None,["Clients"],""))
        with zipfile.ZipFile(out) as archive:self.assertEqual(sorted(archive.namelist()),["Clients/ACME/Access/VPN.md","Clients/ACME/Kickoff.md","Clients/Globex/Contract.md"])
    def test_export_names_cannot_leave_the_archive(self):
        first=self._note("../../evil","../up/..\\side");second=self._note("CON","con/aux.txt");third=self._note("a:b","Same");fourth=self._note("a?b","same")
        out=os.path.join(self.dir,"safe.zip")
        ns.export_selection_write(out,ns.export_selection_plan([first,second,third,fourth]))
        with zipfile.ZipFile(out) as archive:names=archive.namelist()
        self.assertEqual(len(names),4);self.assertEqual(len({name.lower() for name in names}),4)
        for name in names:
            parts=name.split("/")
            self.assertFalse(name.startswith("/") or "\\" in name or ":" in name,name)
            for part in parts:
                self.assertNotIn(part,("","..","."),name)
                self.assertNotIn(part.split(".")[0].upper(),("CON","AUX","NUL","PRN"),name)
        self.assertEqual(ns._export_segment("  .. "),"untitled")
    def test_export_refuses_bad_requests(self):
        note=self._note("Alpha","Recon")
        for ids,groups,base in (([999999],None,""),(["1"],None,""),([True],None,""),("1",None,""),([note],"Recon",""),([note],[7],""),([note],[""],""),([note],["__ungrouped__"],""),([note],None,7),(None,None,""),([],[],""),(None,["Empty"],""),(list(range(1,5002)),None,"")):
            with self.assertRaises(ValueError,msg=repr((str(ids)[:30],groups,base))):ns.export_selection_plan(ids,groups,base)
        self.assertEqual(len(ns.export_selection_plan([note,note],["Recon"],"Nowhere")["rows"]),1)
    def test_the_look_switch_lives_on_the_left_only(self):
        with open(os.path.join(ROOT,"UI","pages","notes.html"),encoding="utf-8") as handle:page=handle.read()
        rail=page[page.index('id="notesDeskRail"'):page.index('id="notesSidebar"')]
        sidebar=page[page.index('id="notesSidebar"'):page.index('class="notes-viewer')]
        right=page[page.index('class="notes-viewer'):]
        for part in (rail,sidebar):
            self.assertEqual((part.count('data-look="desktop"'),part.count('data-look="classic"')),(1,1))
        self.assertNotIn("data-look",right)
        self.assertNotIn("notes-look-switch",right)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_desktop_logic_runner_passes(self):
        done=subprocess.run(["node",RUNNER],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
if __name__=="__main__":unittest.main()
