import getpass,json,os,socket,sys,time
TESTS=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0,TESTS)
import _isolate
from Cores.Services import terminal_service
def record(steps_path,out_path):
    spec=json.load(open(steps_path,encoding="utf-8"))
    isolated=_isolate.IsolatedData()
    isolated.start()
    events=[]
    try:
        session=terminal_service.TerminalSession(spec["shell"],None,spec.get("cwd") or os.environ.get("SystemRoot","C:\\Windows"),None,(int(spec["cols"]),30),prefer_conpty=True)
        if session.backend!="conpty":raise SystemExit("no pseudoconsole on this machine")
        def pump(seconds):
            end=time.time()+seconds
            while time.time()<end:
                time.sleep(0.05)
                text=session.read()
                if text:events.append({"out":text})
        pump(float(spec.get("start_wait",6)))
        for step in spec["steps"]:
            if "control" in step:
                events.append({"control":step["control"]})
                session.write(step["control"])
            else:
                events.append({"submit":step["submit"],"jobId":step["jobId"],"sent":step["sent"]})
                session.write(step["sent"])
            pump(float(step.get("wait",2)))
        session.close()
    finally:
        isolated.stop()
    swaps=[(getpass.getuser(),"tester"),(socket.gethostname(),"winbox")]
    for event in events:
        if "out" in event:
            for old,new in swaps:event["out"]=event["out"].replace(old,new)
    json.dump({"shell":spec["shell"],"cols":spec["cols"],"backend":"conpty","events":events},open(out_path,"w",encoding="utf-8",newline="\n"),indent=0,ensure_ascii=True)
if __name__=="__main__":
    record(sys.argv[1],sys.argv[2])
