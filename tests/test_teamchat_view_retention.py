import os,sys,unittest
from datetime import datetime,timedelta,timezone
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
from Cores import common_db
from Cores.Services.teamchat import messages,server,store
def seed_message(chat,uid,age_hours,moment):
    def write(cur):
        store.insert_message(cur,uid,"rm_a","tc_a","text","body","","","t","received")
        cur.execute("UPDATE TeamChatMessages SET received_at=? WHERE uid=?",((moment-timedelta(hours=age_hours)).isoformat(),uid))
    chat.db(write)
def message_exists(chat,uid):return chat.db(store.message,uid) is not None
class ViewModeSettingTests(TeamChatCase):
    def test_default_is_sidebar(self):
        chat=self.chat()
        settings=chat.settings_get()
        self.assertEqual("sidebar",settings["view_mode"])
        self.assertEqual(["sidebar","tab"],settings["view_modes"])
    def test_round_trip(self):
        chat=self.chat()
        self.assertEqual("tab",chat.settings_set({"view_mode":"tab"})["view_mode"])
        self.assertEqual("tab",chat.settings_get()["view_mode"])
        self.assertEqual("sidebar",chat.settings_set({"view_mode":"sidebar"})["view_mode"])
    def test_invalid_value_is_refused(self):
        chat=self.chat()
        chat.settings_set({"view_mode":"tab"})
        for bad in ("window","",None,1,"TAB","<script>"):
            with self.assertRaises(ValueError):chat.settings_set({"view_mode":bad})
        self.assertEqual("tab",chat.settings_get()["view_mode"])
    def test_stored_junk_reads_back_as_the_default(self):
        chat=self.chat()
        chat.db(store.put_setting,"view_mode","floating")
        self.assertEqual("sidebar",chat.settings_get()["view_mode"])
class RetentionSettingTests(TeamChatCase):
    def test_default_is_ninety_days_and_on(self):
        settings=self.chat().settings_get()
        self.assertEqual(90*24,settings["retention_hours"])
        self.assertEqual("days",settings["retention_unit"])
        self.assertEqual(3650*24,settings["retention_hours_max"])
        self.assertNotIn("retention_days",settings)
    def test_old_retention_days_is_migrated(self):
        chat=self.chat()
        chat.db(store.put_setting,"retention_days","30")
        self.assertEqual((720,"days"),(chat.settings_get()["retention_hours"],chat.settings_get()["retention_unit"]))
        chat.db(store.put_setting,"retention_days","0")
        self.assertEqual(0,chat.settings_get()["retention_hours"])
        chat.settings_set({"retention_hours":48,"retention_unit":"hours"})
        self.assertEqual("",chat.db(lambda cur:(cur.execute("SELECT value FROM TeamChatSettings WHERE key='retention_days'").fetchone() or [""])[0]))
        self.assertEqual((48,"hours"),(chat.settings_get()["retention_hours"],chat.settings_get()["retention_unit"]))
    def test_range_checks(self):
        chat=self.chat()
        for good,unit in ((1,"hours"),(3650*24,"days"),(24,"days"),("72","hours")):
            self.assertEqual(int(good),chat.settings_set({"retention_hours":good,"retention_unit":unit})["retention_hours"])
        for bad in (-1,3650*24+1,"abc",1.5,True,None,"",[]):
            with self.assertRaises(ValueError):chat.settings_set({"retention_hours":bad,"retention_unit":"hours"})
        with self.assertRaises(ValueError):chat.settings_set({"retention_hours":30,"retention_unit":"days"})
        with self.assertRaises(ValueError):chat.settings_set({"retention_unit":"weeks"})
        self.assertEqual(72,chat.settings_get()["retention_hours"])
    def test_zero_turns_it_off(self):
        chat=self.chat()
        moment=datetime.now(timezone.utc)
        seed_message(chat,messages.new_uid(),24*5000,moment)
        self.assertEqual(0,chat.settings_set({"retention_hours":0,"retention_unit":"days"})["retention_hours"])
        self.assertEqual(1,chat.db(lambda cur:cur.execute("SELECT COUNT(*) FROM TeamChatMessages").fetchone()[0]))
        self.assertEqual({"messages":0,"shares":0,"files":0},chat.prune_history())
class RetentionPruneTests(TeamChatCase):
    def test_hour_pruning_with_a_fake_clock(self):
        chat=self.chat()
        chat.settings_set({"retention_hours":2,"retention_unit":"hours"})
        moment=datetime.now(timezone.utc)
        old=messages.new_uid();fresh=messages.new_uid()
        seed_message(chat,old,3,moment);seed_message(chat,fresh,1,moment)
        self.assertEqual(1,chat.prune_history(moment)["messages"])
        self.assertFalse(message_exists(chat,old));self.assertTrue(message_exists(chat,fresh))
        self.assertEqual(0,chat.prune_history(moment+timedelta(minutes=30))["messages"])
        self.assertEqual(1,chat.prune_history(moment+timedelta(hours=1,minutes=1))["messages"])
        self.assertFalse(message_exists(chat,fresh))
    def test_files_receipts_and_chunks_go_with_their_message_and_the_outbox_stays(self):
        chat=self.chat()
        moment=datetime.now(timezone.utc)
        uid=messages.new_uid()
        def seed(cur):
            store.insert_message(cur,uid,"rm_a","tc_a","file","x","","","t","received")
            cur.execute("UPDATE TeamChatMessages SET received_at=? WHERE uid=?",((moment-timedelta(hours=5)).isoformat(),uid))
            store.insert_file(cur,uid,uid,"in","x.bin",3,"0"*64,"",3,1,1,"done")
            store.put_chunk(cur,uid,0,b"abc")
            store.put_receipt(cur,uid,"tc_b")
            store.outbox_add(cur,"tc_b",messages.FRAME["MSG"],uid,b"{}",7)
        chat.db(seed)
        chat.db(store.put_setting,"retention_hours","4")
        removed=chat.prune_history(moment)
        self.assertEqual((1,1),(removed["messages"],removed["files"]))
        self.assertEqual(0,chat.db(store.stored_file_bytes))
        self.assertEqual(0,chat.db(lambda cur:cur.execute("SELECT COUNT(*) FROM TeamChatReceipts").fetchone()[0]))
        self.assertEqual(1,len(chat.db(store.outbox_rows,"tc_b")))
    def test_prune_right_after_save(self):
        chat=self.chat()
        moment=datetime.now(timezone.utc)
        old=messages.new_uid()
        seed_message(chat,old,30,moment)
        chat.settings_set({"retention_hours":24,"retention_unit":"days"})
        self.assertFalse(message_exists(chat,old))
    def test_prune_while_chat_is_off(self):
        chat=self.chat()
        moment=datetime.now(timezone.utc)
        old=messages.new_uid()
        seed_message(chat,old,24*91,moment)
        self.assertFalse(chat.settings_get()["enabled"])
        self.assertFalse(chat.start_if_enabled())
        self.assertFalse(message_exists(chat,old))
        self.assertFalse(chat.running())
    def test_nothing_happens_while_the_database_is_locked(self):
        chat=self.chat()
        common_db.set_locked(True)
        try:self.assertEqual({"messages":0,"shares":0,"files":0},chat.prune_history())
        finally:common_db.set_locked(False)
    def test_runtime_prunes_every_hour(self):
        self.assertEqual(3600,messages.limit("PRUNE_EVERY_SECONDS"))
        with open(server.__file__,encoding="utf-8") as source:self.assertIn("retention_hours(self.settings)",source.read())
    def test_store_prune_takes_hours(self):
        chat=self.chat()
        moment=datetime.now(timezone.utc)
        uid=messages.new_uid()
        seed_message(chat,uid,25,moment)
        self.assertEqual(0,chat.db(store.prune,26,moment)["messages"])
        self.assertEqual(1,chat.db(store.prune,24,moment)["messages"])
        self.assertEqual(0,store.retention_hours({"retention_hours":"-5"}))
        self.assertEqual(2160,store.retention_hours({"retention_hours":"junk"}))
        self.assertEqual(3650*24,store.migrated_retention_hours("99999"))
if __name__=="__main__":unittest.main()
