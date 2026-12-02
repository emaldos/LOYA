import os,sys,json,signal,subprocess
from datetime import datetime,timezone
_IS_WINDOWS=os.name=="nt"
USAGE="usage: job_runner.py --log PATH --result PATH (--command-file PATH | -- COMMAND [ARGS...])"
class CommandFileError(ValueError):
    pass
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
def read_command_file(path):
    try:
        with open(path,"rb") as handle:command=json.loads(handle.read().decode("utf-8"))
    except (OSError,ValueError) as error:raise CommandFileError("The command file could not be read: "+str(error)[:200])
    finally:
        try:os.remove(path)
        except OSError:pass
    if not isinstance(command,list) or not command or not all(isinstance(part,str) for part in command):raise CommandFileError("The command file holds no command.")
    return command
def parse_arguments(arguments):
    split=arguments.index("--") if "--" in arguments else len(arguments)
    options=arguments[:split]
    command=arguments[split+1:]
    if len(options)%2:raise ValueError(USAGE)
    named=dict(zip(options[0::2],options[1::2]))
    log_path=named.get("--log","")
    result_path=named.get("--result","")
    command_file=named.get("--command-file","")
    if not log_path or not result_path:raise ValueError(USAGE)
    if command_file and split==len(arguments):return log_path,result_path,read_command_file(command_file)
    if command_file or not command:raise ValueError(USAGE)
    return log_path,result_path,command
def exit_status(code):
    if code is None:return 1
    return code if code>=0 else 128-code
def record_failure(log_path,result_path,message):
    try:
        descriptor=os.open(log_path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|getattr(os,"O_BINARY",0),0o600)
        with os.fdopen(descriptor,"ab") as log:log.write(message.encode("utf-8",errors="replace"))
        write_json(result_path,{"runner_pid":os.getpid(),"started_at":now_iso(),"state":"failed","exit_code":None,"error":message[:300],"ended_at":now_iso()})
    except OSError:pass
    return 127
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
    arguments=list(sys.argv[1:] if arguments is None else arguments)
    try:log_path,result_path,command=parse_arguments(arguments)
    except CommandFileError as error:
        named=dict(zip(arguments[0::2],arguments[1::2]))
        return record_failure(named.get("--log",""),named.get("--result",""),str(error))
    except ValueError as error:
        sys.stderr.write(str(error)+"\n")
        return 2
    return run(log_path,result_path,command)
if __name__=="__main__":
    sys.exit(main())
