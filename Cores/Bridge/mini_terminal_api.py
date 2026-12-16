import json
import re
from Cores.Services import terminal_service as _terminal_svc
MINI_TERMINAL_METHODS=("options","sessions","create","session_name","output","run","press","finish","settle","end","open_in_main")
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
_JS_SPACE="\t\n\x0b\x0c\r   "+"".join(map(chr,range(0x2000,0x200b)))+"    　﻿"
_POSIX_WORD_BREAKS=_JS_SPACE+";&|()<>"
_POSIX_PLAIN_RX=re.compile(r"[\\\n'\"`$()#]")
_POSIX_IN_RX={"'":re.compile(r"'"),"\"":re.compile(r"[\\\"]"),"`":re.compile(r"[\\`]"),"$'":re.compile(r"[\\']")}
def _posix_line_state(text):
    quote="";depth=0;comment=-1;i=0;size=len(text)
    while i<size:
        found=(_POSIX_IN_RX[quote] if quote else _POSIX_PLAIN_RX).search(text,i)
        if not found:break
        i=found.start()
        char=text[i]
        if quote:
            if char=="\\":
                i+=2
                continue
            quote=""
        elif char=="\\":
            if i+1>=size:return True,comment
            i+=2
            continue
        elif char=="\n":comment=-1
        elif char in "'\"`":quote=char
        elif char=="$":
            if text[i+1:i+2]=="'":
                quote="$'"
                i+=1
        elif char=="(":depth+=1
        elif char==")":depth-=1 if depth else 0
        elif i==0 or text[i-1] in _POSIX_WORD_BREAKS:
            end=text.find("\n",i)
            if end<0:
                comment=i
                break
            i=end
            continue
        i+=1
    return bool(quote) or depth>0,comment
def _posix_job_line(command,epilogue):
    opened,comment=_posix_line_state(command)
    if opened:return command
    line=(command[:comment] if comment>=0 else command).rstrip(" \t")
    if line.endswith(";") and line[-2:-1] not in ("\\","&",";"):line=line[:-1]
    bare=line.rstrip(_JS_SPACE)
    alone=not bare or "\n" in line[len(bare):]
    background=line.endswith("&") and line[-2:-1] not in ("\\","&","|",">")
    return line+(" " if alone or background else " ;")+epilogue
def _powershell_here_string_opener(line):
    quote=None
    index=0
    while index<len(line):
        character=line[index]
        if quote:
            if quote=='"' and character=="`":
                index+=2
                continue
            if character!=quote:
                index+=1
                continue
            if line[index+1:index+2]==quote:
                index+=2
                continue
            quote=None
            index+=1
            continue
        if character=="`":
            index+=2
            continue
        if character=="#":return None
        if character=="@" and line[index+1:index+2] in ("'",'"') and not line[index+2:].strip(" \t"):return line[index+1]
        if character in ("'",'"'):quote=character
        index+=1
    return None
def _powershell_open(command):
    closer=None
    for line in command.replace("\r\n","\n").replace("\r","\n").split("\n"):
        if closer:
            if not line.startswith(closer):continue
            closer=None
        opener=_powershell_here_string_opener(line)
        if opener:closer=opener+"@"
    return closer is not None
def _powershell_line_matches(command,line,epilogues):
    if line in (command+epilogue+newline for epilogue in epilogues for newline in ("\r\n","\r")):return True
    if "\n" in command and line in (command.replace("\r\n","\n").replace("\n","\r")+epilogue+"\r" for epilogue in epilogues):return True
    still_open=_powershell_open(command)
    for newline in ("\r\n","\r"):
        if not line.endswith(newline):continue
        body=line[:-len(newline)]
        segments=[body] if still_open else [body[:-len(epilogue)] for epilogue in epilogues if epilogue and body.endswith(epilogue)]
        for segment in segments:
            if "\n" in segment or "\r" in segment:continue
            if command==segment or command.endswith("\n"+segment):return True
    return False
def line_matches_command(command,line,job_key,shell_id):
    if shell_id=="cmd":return line.endswith("\r\n") and line[:-2] in _terminal_svc.cmd_job_lines(command,job_key)
    powershell,posix=_epilogues(job_key)
    if shell_id in ("powershell","pwsh"):return _powershell_line_matches(command,line,(powershell,_terminal_svc.pwsh_short_epilogue(job_key)))
    if not line.endswith("\n"):return False
    text=line[:-1]
    full=_posix_job_line(command,posix)
    start=len(full)-len(text)
    return text==full or (0<start<=len(command) and command[start-1]=="\n" and full.endswith(text))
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
        info={"session_id":sess.id,"shell_id":sess.shell_id,"label":name["label"],"auto":name["auto"],"cols":int(sess.cols or 0),"rows":int(sess.rows or 0),"raw":bool(sess.raw)}
        fields=getattr(_terminal_svc,"session_project_fields",None)
        if callable(fields):info.update(fields(sess))
        return info
    def _tell_main(self,function_name,*arguments):
        return self._window_api._run_in_main("typeof "+function_name+"==='function'&&"+function_name+"("+",".join(json.dumps(argument) for argument in arguments)+");0")
    def options(self):
        settings=_terminal_svc.get_settings()
        chosen={key:settings.get(key) for key in _OPTION_KEYS}
        chosen["command_run_confirm"]=chosen["snippet_run_confirm"]=_terminal_svc.stricter_confirm(settings.get("command_run_confirm"),settings.get("snippet_run_confirm"))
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
    def run(self,session_id,job_key,command,line,source="terminal",stored_command=""):
        key=str(job_key or "")
        command=str(command or "")
        line=str(line or "")
        if not _JOB_KEY_RX.match(key):raise ValueError("Unknown job key.")
        if not command.strip() or len(command)>_COMMAND_MAX:raise ValueError("Nothing to run.")
        info=self._info(session_id)
        if not line_matches_command(command,line,key,info["shell_id"]):raise ValueError("The line does not match the command.")
        if info["raw"]:raise ValueError(_FULL_SCREEN_MESSAGE)
        if not _terminal_svc.session_alive(session_id):raise ValueError("This session has ended.")
        _terminal_svc.start_job(key,session_id,command,source if source in _SOURCES else "terminal",str(stored_command or "")[:_COMMAND_MAX])
        while len(self._jobs)>=_JOB_MEMORY:self._jobs.pop(next(iter(self._jobs)))
        self._jobs[key]=session_id
        self._tell_main("termMiniJobStarted",info,{"job_key":key,"command":command})
        if not _terminal_svc.write_input(session_id,_terminal_svc.history_hidden_line(info["shell_id"],command,line)):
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
    def settle(self,session_id,job_key):
        sess=_terminal_svc.shared_session(session_id)
        if str(job_key or "") not in self._jobs:raise ValueError("Unknown job key.")
        job=_terminal_svc.settle_job(sess.id,job_key)
        return None if not job else {"state":job["state"],"exit_code":job["exit_code"],"cwd":job["cwd"] or ""}
    def end(self,session_id):
        info=self._info(session_id)
        self._tell_main("termMiniEnded",info)
        return _terminal_svc.end_session(session_id)
    def open_in_main(self,session_id):
        info=self._info(session_id)
        if not self._window_api._show_main():return False
        return self._tell_main("termMiniReveal",info)
