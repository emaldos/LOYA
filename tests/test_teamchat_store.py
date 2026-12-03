import os,sqlite3,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
from Cores import common_db
from Cores.Services.teamchat import messages,outbox,store
class LazyTableTests(TeamChatCase):
    def test_tables_are_created_lazily_in_the_encrypted_database(self):
        database=store.Database()
        tables=database.run(lambda cur:{row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")})
        self.assertTrue(set(store.TABLE_NAMES)<=tables)
        with self.assertRaises(sqlite3.DatabaseError):
            con=sqlite3.connect(common_db.db_path())
            try:con.execute("SELECT * FROM TeamChatSettings").fetchall()
            finally:con.close()
    def test_self_heal_recreates_a_dropped_table(self):
        database=store.Database()
        database.run(lambda cur:cur.execute("DROP TABLE TeamChatOutbox"))
        self.assertEqual([],database.run(store.outbox_rows,"tc_x"))
    def test_step_sql_matches_common_db_once_merged(self):
        steps=dict(common_db.LAZY_TABLE_STEPS)
        merged=[sql for statements in steps.values() for sql in statements if isinstance(sql,str) and "TeamChat" in sql]
        if merged:self.assertEqual(list(store.TABLES),merged)
        self.assertEqual(13,len(store.TABLES))
    def test_duplicate_message_uid_is_dropped(self):
        database=store.Database()
        uid=messages.new_uid()
        first=database.run(store.insert_message,uid,"rm_a","tc_a","text","one","","","now","received")
        second=database.run(store.insert_message,uid,"rm_a","tc_a","text","two","","","now","received")
        self.assertTrue(first);self.assertFalse(second)
        self.assertEqual("one",database.run(store.message,uid)["body"])
    def test_retention_prune_removes_old_messages_shares_and_files(self):
        database=store.Database()
        old=messages.new_uid();fresh=messages.new_uid()
        def seed(cur):
            store.insert_message(cur,old,"rm_a","tc_a","file","x","","","t","received")
            store.insert_message(cur,fresh,"rm_a","tc_a","text","y","","","t","received")
            cur.execute("UPDATE TeamChatMessages SET received_at=? WHERE uid=?",(store.before(200),old))
            store.insert_file(cur,old,old,"in","x.bin",3,"0"*64,"",3,1,1,"done")
            store.put_chunk(cur,old,0,b"abc")
            store.put_receipt(cur,old,"tc_b")
        database.run(seed)
        removed=database.run(store.prune,90*24)
        self.assertEqual(1,removed["messages"]);self.assertEqual(1,removed["files"])
        self.assertIsNone(database.run(store.message,old))
        self.assertIsNotNone(database.run(store.message,fresh))
        self.assertEqual(0,database.run(store.stored_file_bytes))
        self.assertEqual({"messages":0,"shares":0,"files":0},database.run(store.prune,0))
    def test_outbox_expiry_marks_the_message_failed(self):
        database=store.Database()
        uid=messages.new_uid()
        def seed(cur):
            store.insert_message(cur,uid,"rm_a","tc_me","text","x","","","t","queued")
            store.outbox_add(cur,"tc_b",messages.FRAME["MSG"],uid,b"{}",7)
            cur.execute("UPDATE TeamChatOutbox SET expires_at=?",(store.before(1),))
        database.run(seed)
        self.assertEqual([uid],database.run(outbox.expire))
        self.assertEqual("failed",database.run(store.message,uid)["state"])
        self.assertEqual([],database.run(store.outbox_rows,"tc_b"))
    def test_outbox_cap_and_offline_queue_switch(self):
        database=store.Database()
        def seed(cur):store.upsert_peer(cur,{"device_id":"tc_b","public_key":"k","spki_sha256":"a"*64,"cert_pem":"c"})
        database.run(seed)
        queued,dropped=database.run(outbox.enqueue,["tc_b","tc_unknown"],messages.FRAME["MSG"],messages.new_uid(),{"a":1},set(),True)
        self.assertEqual(["tc_b"],queued);self.assertEqual(["tc_unknown"],dropped)
        queued,dropped=database.run(outbox.enqueue,["tc_b"],messages.FRAME["MSG"],messages.new_uid(),{"a":1},set(),False)
        self.assertEqual([],queued);self.assertEqual(["tc_b"],dropped)
    def test_storage_worker_runs_off_the_caller_thread(self):
        import asyncio,threading
        worker=store.StorageWorker(store.Database())
        worker.start()
        try:
            async def call():return await worker.call(lambda cur:(threading.current_thread().name,cur.execute("SELECT 1").fetchone()[0]))
            name,value=asyncio.run(call())
        finally:worker.stop()
        self.assertEqual("loya-teamchat-store",name);self.assertEqual(1,value)
class PlainDatabaseTests(TeamChatCase):
    encrypted=False
    def test_refuses_without_encryption_at_rest(self):
        with self.assertRaises(store.EncryptionRequired):store.Database().run(store.settings)
        chat=self.chat()
        with self.assertRaises(ValueError):chat.enable({"confirm":True})
        self.assertEqual([],chat.rooms())
if __name__=="__main__":unittest.main()
