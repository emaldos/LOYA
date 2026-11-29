import json
import re
from Cores.Services import terminal_service as _terminal_svc
MINI_TERMINAL_METHODS=("options","sessions","create","session_name","output","run","press","finish","end","open_in_main")
_OPTION_KEYS=("platform","command_click_action","command_run_confirm","run_destination","confirm_multiline_paste")
_SOURCES=("terminal","command")
_JOB_KEY_RX=re.compile(r"j[a-z0-9]{1,24}\Z")
_COMMAND_MAX=64*1024
_JOB_MEMORY=500
_CONTROL_KEYS={"interrupt":"\x03","eof":"\x04","suspend":"\x1a"}
_FULL_SCREEN_MESSAGE="A full screen program runs here. Open it in the main window."
def _enter_key(shell_id,platform):
    if platform=="windows" and not str(shell_id).startswith("wsl:"):return "\r\n"
    return "\r" if shell_id=="pwsh" else "\n"
def _epilogues(job_key):
    return (
        ' ;$LoyaOk=$?;Write-Output "__LOYA_JOB__'+job_key+'|$(if($LoyaOk){0}elseif($LASTEXITCODE){$LASTEXITCODE}else{1})|$($PWD.Path)__END__"',
        "printf '__LOYA_JOB__%s|%s|%s__END__\\n' '"+job_key+"' \"$?\" \"$PWD\"",
    )
_POSIX_DROPPED_RX=re.compile(r"\s*(?:;\s*)?(?:#[^\n]*)?\Z")
def line_matches_command(command,line,job_key,shell_id):
    newline="\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else "\r" if line.endswith("\r") else ""
    text=line[:-len(newline)] if newline else ""
    if shell_id=="cmd":return newline=="\r\n" and text in _terminal_svc.cmd_job_lines(command,job_key)
    powershell,posix=_epilogues(job_key)
    if shell_id in ("powershell","pwsh"):return bool(newline) and text==command+powershell
    if newline!="\n":return False
    if text==command or command.endswith("\n"+text):return True
    if not text.endswith(posix):return False
    core=text[:-len(posix)].rstrip()
    core=core[:-1].rstrip() if core.endswith(";") else core
    tail=command[len(core):] if command.startswith(core) else None
    if tail is not None and _POSIX_DROPPED_RX.match(tail):return True
    return any(_POSIX_DROPPED_RX.match(rest[len(core):]) for rest in _line_tails(command) if rest.startswith(core))
def _line_tails(command):
    start=command.find("\n")
    while start>=0:
        yield command[start+1:]
        start=command.find("\n",start+1)
class MiniTerminalAPI:
    def __init__(self,window_api):
        self._window_api=window_api
        self._jobs={}
    def _name(self,sess):
        lookup=getattr(_terminal_svc,"session_name",None)
        name=lookup(sess.id) if callable(lookup) else {"label":sess.label}
        return {"label":str(name.get("label") or ""),"auto":bool(name.get("auto"))}
    def _info(self,session_id):
        sess=_terminal_svc.shared_session(session_id)
        name=self._name(sess)
        return {"session_id":sess.id,"shell_id":sess.shell_id,"label":name["label"],"auto":name["auto"],"cols":int(sess.cols or 0),"rows":int(sess.rows or 0),"raw":bool(sess.raw)}
    def _tell_main(self,function_name,*arguments):
        return self._window_api._run_in_main("typeof "+function_name+"==='function'&&"+function_name+"("+",".join(json.dumps(argument) for argument in arguments)+");0")
    def options(self):
        settings=_terminal_svc.get_settings()
        chosen={key:settings.get(key) for key in _OPTION_KEYS}
        chosen["shells"]=[{"id":shell["id"],"label":shell["label"]} for shell in _terminal_svc.list_shells()]
        return chosen
    def sessions(self):
        return _terminal_svc.shared_sessions()
    def create(self,shell_id=None,cols=0,rows=0):
        session_id=_terminal_svc.create_session(str(shell_id or ""),None,cols,rows)
        info=self._info(session_id)
        self._tell_main("termMiniAdopt",info)
        return info
    def session_name(self,session_id):
        return self._name(_terminal_svc.shared_session(session_id))
    def output(self,session_id,cursor=0):
        try:sess=_terminal_svc.shared_session(session_id)
        except ValueError:return {"text":"","cursor":0,"reset":False,"alive":False,"gone":True,"raw":False,"cols":0}
        alive=bool(sess.alive())
        result=sess.read_since(int(cursor or 0))
        if not alive:_terminal_svc.reap_running_jobs(session_id)
        result.update({"alive":alive,"gone":False,"raw":bool(sess.raw),"cols":int(sess.cols or 0)})
        return result
    def run(self,session_id,job_key,command,line,source="terminal"):
        key=str(job_key or "")
        command=str(command or "")
        line=str(line or "")
        if not _JOB_KEY_RX.match(key):raise ValueError("Unknown job key.")
        if not command.strip() or len(command)>_COMMAND_MAX:raise ValueError("Nothing to run.")
        info=self._info(session_id)
        if not line_matches_command(command,line,key,info["shell_id"]):raise ValueError("The line does not match the command.")
        if info["raw"]:raise ValueError(_FULL_SCREEN_MESSAGE)
        if not _terminal_svc.session_alive(session_id):raise ValueError("This session has ended.")
        _terminal_svc.start_job(key,session_id,command,source if source in _SOURCES else "terminal")
        while len(self._jobs)>=_JOB_MEMORY:self._jobs.pop(next(iter(self._jobs)))
        self._jobs[key]=session_id
        self._tell_main("termMiniJobStarted",info,{"job_key":key,"command":command})
        if not _terminal_svc.write_input(session_id,line):
            _terminal_svc.mark_job(key,"orphaned")
            raise ValueError("This session has ended.")
        return True
    def press(self,session_id,key):
        info=self._info(session_id)
        if info["raw"]:raise ValueError(_FULL_SCREEN_MESSAGE)
        if key=="enter":return bool(_terminal_svc.write_input(session_id,_enter_key(info["shell_id"],_terminal_svc.get_settings()["platform"])))
        if key not in _CONTROL_KEYS:raise ValueError("Unknown key.")
        if key!="interrupt":return bool(_terminal_svc.write_input(session_id,_CONTROL_KEYS[key]))
        self._tell_main("termMiniInterrupted",info)
        return bool(_terminal_svc.interrupt_session(session_id))
    def finish(self,job_key,exit_code=None,cwd="",bytes_out=0):
        if self._jobs.pop(str(job_key or ""),None) is None:raise ValueError("Unknown job key.")
        return bool(_terminal_svc.finish_job(job_key,exit_code,str(cwd or "")[:4000],max(0,int(bytes_out or 0))))
    def end(self,session_id):
        info=self._info(session_id)
        self._tell_main("termMiniEnded",info)
        return _terminal_svc.end_session(session_id)
    def open_in_main(self,session_id):
        info=self._info(session_id)
        if not self._window_api._show_main():return False
        return self._tell_main("termMiniReveal",info)
