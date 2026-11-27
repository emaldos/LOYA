import os,sys,json,signal,subprocess
from datetime import datetime,timezone
_IS_WINDOWS=os.name=="nt"
USAGE="usage: job_runner.py --log PATH --result PATH -- COMMAND [ARGS...]"
def now_iso():
    return datetime.now(timezone.utc).isoformat()
def write_json(path,data):
    temporary=path+".tmp"
    descriptor=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(descriptor,"wb") as handle:
        handle.write(json.dumps(data).encode("utf-8"))
        handle.flush()
        try:os.fsync(handle.fileno())
        except OSError:pass
    os.replace(temporary,path)
def parse_arguments(arguments):
    if "--" not in arguments:raise ValueError(USAGE)
    split=arguments.index("--")
    options=arguments[:split]
    command=arguments[split+1:]
    if len(options)%2 or not command:raise ValueError(USAGE)
    named=dict(zip(options[0::2],options[1::2]))
    log_path=named.get("--log","")
    result_path=named.get("--result","")
    if not log_path or not result_path:raise ValueError(USAGE)
    return log_path,result_path,command
def exit_status(code):
    if code is None:return 1
    return code if code>=0 else 128-code
def run(log_path,result_path,command):
    stop_requested=[]
    if not _IS_WINDOWS:signal.signal(signal.SIGTERM,lambda signum,frame:stop_requested.append(signum))
    status={"runner_pid":os.getpid(),"started_at":now_iso(),"state":"running","exit_code":None}
    descriptor=os.open(log_path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(descriptor,"ab",buffering=0) as log:
        try:
            process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if _IS_WINDOWS else 0)
        except Exception as error:
            log.write(str(error).encode("utf-8",errors="replace"))
            write_json(result_path,dict(status,state="failed",error=str(error)[:300],ended_at=now_iso()))
            return 127
        status["child_pid"]=process.pid
        write_json(result_path,status)
        code=process.wait()
    write_json(result_path,dict(status,state="finished",exit_code=code,stopped=bool(stop_requested),ended_at=now_iso()))
    return exit_status(code)
def main(arguments=None):
    try:log_path,result_path,command=parse_arguments(list(sys.argv[1:] if arguments is None else arguments))
    except ValueError as error:
        sys.stderr.write(str(error)+"\n")
        return 2
    return run(log_path,result_path,command)
if __name__=="__main__":
    sys.exit(main())
