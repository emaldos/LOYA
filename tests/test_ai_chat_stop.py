import json,threading,time,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import ai_service as ai
from Cores.Services import ai_chat_service as chat
from Cores.Services import notes_service as ns
def openai_call(name,arguments,call_id="t1"):
    return {"id":call_id,"type":"function","function":{"name":name,"arguments":json.dumps(arguments)}}
class StopCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        ai.revoke_session_grant()
        self.saved={name:getattr(chat,name) for name in ("_http_post_json","_http_post_sse_lines","_call_tool")}
        self.providers=ai.get_providers
        ai.get_providers=lambda:{"ollama":{"enabled":True,"host":"localhost","port":1,"model":"fake"},"api":{"enabled":True,"api_key":"k","provider_kind":"anthropic","base_url":"http://localhost:1","model":"fake"}}
        self.rounds=0
    def tearDown(self):
        for name,value in self.saved.items():setattr(chat,name,value)
        ai.get_providers=self.providers
        common_db.set_locked(False)
        ai.revoke_session_grant()
        for approval in ai.pending_approvals():ai.resolve_approval(approval["id"],"deny")
        end=time.monotonic()+10
        while ai._cancelled_calls and time.monotonic()<end:time.sleep(0.02)
        left=set(ai._cancelled_calls)
        self.isolated.stop()
        self.assertEqual(set(),left,"a stopped stream kept its id after it ended")
    def sse(self,reply):
        def lines(url,body,headers=None,timeout=120):
            self.rounds+=1
            for payload in reply(self.rounds):yield "data: "+json.dumps(payload)
        chat._http_post_sse_lines=lines
    def endless(self,name="notes_list",arguments=None):
        self.sse(lambda number:[{"choices":[{"delta":{"tool_calls":[dict(openai_call(name,arguments or {},f"t{number}"),index=0)]}}]}])
    def wait(self,condition,seconds=20):
        end=time.time()+seconds
        while time.time()<end and not condition():time.sleep(0.01)
        self.assertTrue(condition())
    def stream_thread(self,before):
        return [thread for thread in threading.enumerate() if thread not in before and thread.is_alive()]
class StopTests(StopCase):
    def test_stop_ends_the_message_between_two_rounds(self):
        entered=threading.Event();release=threading.Event();called=[]
        def slow_tool(name,arguments):
            called.append(name);entered.set();release.wait(20)
            return True,[]
        chat._call_tool=slow_tool
        self.endless()
        before=set(threading.enumerate())
        stream=chat.start_stream("ollama",[],"go")
        self.assertTrue(entered.wait(20))
        workers=self.stream_thread(before)
        chat.abort_stream(stream)
        release.set()
        for worker in workers:worker.join(20)
        self.assertFalse([worker for worker in workers if worker.is_alive()])
        self.assertEqual((1,["notes_list"]),(self.rounds,called))
        self.assertNotIn(stream,chat._streams)
    def test_stop_skips_the_other_tool_calls_of_the_same_round(self):
        entered=threading.Event();release=threading.Event();called=[]
        def slow_tool(name,arguments):
            called.append(name);entered.set();release.wait(20)
            return True,[]
        chat._call_tool=slow_tool
        self.sse(lambda number:[{"choices":[{"delta":{"tool_calls":[dict(openai_call("notes_list",{},"a"),index=0),dict(openai_call("notes_create",{"name":"x","content":"<p>x</p>"},"b"),index=1)]}}]}])
        before=set(threading.enumerate())
        stream=chat.start_stream("ollama",[],"go")
        self.assertTrue(entered.wait(20))
        workers=self.stream_thread(before)
        chat.abort_stream(stream);release.set()
        for worker in workers:worker.join(20)
        self.assertEqual(["notes_list"],called)
    def test_stop_ends_a_reply_that_is_still_being_written(self):
        started=threading.Event();release=threading.Event();sent=[]
        class Response:
            def __enter__(self):return self
            def __exit__(self,*error):sent.append("closed")
            def __iter__(self):
                for number in range(1000):
                    sent.append(number)
                    yield ("data: "+json.dumps({"choices":[{"delta":{"content":"word "}}]})+"\n").encode("utf-8")
                    started.set();release.wait(20)
        original=chat._open
        chat._open=lambda request,timeout:Response()
        try:
            before=set(threading.enumerate())
            stream=chat.start_stream("ollama",[],"go")
            self.assertTrue(started.wait(20))
            workers=self.stream_thread(before)
            chat.abort_stream(stream);release.set()
            for worker in workers:worker.join(20)
        finally:chat._open=original
        self.assertLess(len(sent),10)
        self.wait(lambda:"closed" in sent)
    def test_stop_denies_the_approval_the_message_waits_for(self):
        ai.set_permission_levels({"notes_add":"ask"})
        self.endless("notes_create",{"name":"x","content":"<p>x</p>"})
        before=set(threading.enumerate())
        stream=chat.start_stream("ollama",[],"go")
        self.wait(lambda:ai.pending_approvals())
        workers=self.stream_thread(before)
        chat.abort_stream(stream)
        for worker in workers:worker.join(20)
        self.assertEqual([],ai.pending_approvals())
        self.assertEqual(1,self.rounds)
        self.assertEqual([],ns._load_notes(ns._db_path()))
        self.assertEqual(set(),ai._cancelled_calls)
    def test_stop_of_one_message_leaves_another_alone(self):
        ai.set_permission_levels({"notes_add":"ask"})
        self.endless("notes_create",{"name":"x","content":"<p>x</p>"})
        first=chat.start_stream("ollama",[],"go")
        self.wait(lambda:len(ai.pending_approvals())==1)
        kept=ai.pending_approvals()[0]["id"]
        second=chat.start_stream("ollama",[],"go")
        self.wait(lambda:len(ai.pending_approvals())==2)
        chat.abort_stream(second)
        self.wait(lambda:[approval["id"] for approval in ai.pending_approvals()]==[kept])
        chat.abort_stream(first)
        self.wait(lambda:not ai.pending_approvals())
    def test_a_lock_ends_the_message(self):
        def locking_tool(name,arguments):
            common_db.set_locked(True)
            return True,[]
        chat._call_tool=locking_tool
        self.endless()
        stream=chat.start_stream("ollama",[],"go")
        self.wait(lambda:chat._streams[stream]["done"])
        result=chat.poll_stream(stream)
        self.assertIn("locked",result["error"])
        self.assertEqual(1,self.rounds)
    def test_stopping_twice_or_after_the_end_is_harmless(self):
        self.sse(lambda number:[{"choices":[{"delta":{"content":"done"}}]}])
        stream=chat.start_stream("ollama",[],"go")
        self.wait(lambda:chat._streams[stream]["done"])
        self.assertTrue(chat.abort_stream(stream));self.assertTrue(chat.abort_stream(stream));self.assertTrue(chat.abort_stream("nope"))
        self.assertEqual(set(),ai._cancelled_calls)
class RepeatTests(StopCase):
    def chat_with(self,replies):
        self.sent=0
        def post(url,body,headers=None,timeout=120):
            self.sent+=1
            calls=replies[min(self.sent,len(replies))-1]
            return {"choices":[{"message":{"content":calls}}]} if isinstance(calls,str) else {"choices":[{"message":{"tool_calls":[openai_call(name,arguments,f"t{self.sent}.{index}") for index,(name,arguments) in enumerate(calls)]}}]}
        chat._http_post_json=post
        return chat.chat_openai_compatible("http://localhost:1","fake",[{"role":"user","content":"go"}])
    def test_the_same_failing_call_is_not_run_again(self):
        history=self.chat_with([[("notes_get",{"note_id":99})]])
        self.assertEqual(2,self.sent)
        self.assertIn("repeated a call that had just failed, notes_get",history[-1]["content"])
        self.assertEqual(chat.NOT_RUN,[turn for turn in history if turn["role"]=="tool"][-1]["content"])
    def test_a_denied_call_is_not_asked_twice(self):
        ai.set_permission_levels({"notes_delete":"deny"})
        history=self.chat_with([[("notes_delete",{"note_id":1})]])
        self.assertEqual(2,self.sent)
        self.assertIn("set to Deny",history[-1]["content"])
    def test_a_retry_after_something_else_worked_is_allowed_once(self):
        history=self.chat_with([[("notes_get",{"note_id":99})],[("notes_list",{})],[("notes_get",{"note_id":99})],[("notes_list",{})],[("notes_get",{"note_id":99})]])
        self.assertEqual(3,self.sent)
        self.assertIn("failed again with the same error",history[-1]["content"])
    def test_a_retry_that_works_goes_on(self):
        history=self.chat_with([[("notes_get",{"note_id":1})],[("notes_create",{"name":"x","content":"<p>x</p>"})],[("notes_get",{"note_id":1})],"done"])
        self.assertEqual("done",history[-1]["content"])
    def test_different_failing_calls_go_on(self):
        history=self.chat_with([[("notes_get",{"note_id":number})] for number in range(90,95)]+["done"])
        self.assertEqual("done",history[-1]["content"])
    def test_every_tool_call_keeps_a_result_when_the_loop_stops(self):
        history=self.chat_with([[("notes_get",{"note_id":99}),("notes_get",{"note_id":99}),("notes_list",{})]])
        self.assertEqual(1,self.sent)
        asked=[call["id"] for turn in history if turn.get("tool_calls") for call in turn["tool_calls"]]
        self.assertEqual(asked,[turn["tool_call_id"] for turn in history if turn["role"]=="tool"])
        self.assertEqual([chat.NOT_RUN]*2,[turn["content"] for turn in history if turn["role"]=="tool"][1:])
    def test_the_anthropic_loop_stops_too(self):
        self.sent=0
        def post(url,body,headers=None,timeout=120):
            self.sent+=1
            return {"content":[{"type":"tool_use","id":f"u{self.sent}","name":"notes_get","input":{"note_id":99}}],"stop_reason":"tool_use"}
        chat._http_post_json=post
        history=chat.chat_anthropic("http://localhost:1","fake",[{"role":"user","content":"go"}],"k")
        self.assertEqual(2,self.sent)
        self.assertIn("repeated a call that had just failed",history[-1]["content"])
    def test_the_round_limit_still_holds(self):
        history=self.chat_with([[("notes_list",{})]])
        self.assertEqual(16,chat.MAX_TOOL_ITERS)
        self.assertEqual(16,self.sent)
        self.assertEqual("(stopped after too many tool calls)",history[-1]["content"])
if __name__=="__main__":unittest.main()
