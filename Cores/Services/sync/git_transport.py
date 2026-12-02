import os,re,shutil,subprocess
from Cores import hidden_process as _hidden_process
TIMEOUT_SECONDS=180
OUTPUT_MAX=2000
_CREDENTIAL_RX=re.compile(r"(://)[^/\s:@]+(?::[^/\s@]*)?@")
class GitError(ValueError):pass
def git_path():return shutil.which("git")
def available():return bool(git_path())
def scrub(text):return _CREDENTIAL_RX.sub(r"\1***@",str(text or ""))[-OUTPUT_MAX:].strip()
def _environment():
    environment=dict(os.environ)
    environment.update({"GIT_TERMINAL_PROMPT":"0","GCM_INTERACTIVE":"never","GIT_ASKPASS":"","SSH_ASKPASS":"","GIT_SSH_COMMAND":environment.get("GIT_SSH_COMMAND") or "ssh -o BatchMode=yes","LC_ALL":"C"})
    return environment
def run(arguments,cwd,timeout=TIMEOUT_SECONDS):
    executable=git_path()
    if not executable:raise GitError("Git is not installed or not on the PATH.")
    try:result=subprocess.run([executable]+list(arguments),cwd=cwd,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=timeout,env=_environment(),stdin=subprocess.DEVNULL,creationflags=_hidden_process.hidden_process_flags())
    except subprocess.TimeoutExpired:raise GitError("Git did not answer in time.") from None
    except OSError as error:raise GitError(f"Git could not start ({error.strerror or error}).") from None
    return result.returncode,scrub(result.stdout),scrub(result.stderr)
def _ok(arguments,cwd,message):
    code,out,err=run(arguments,cwd)
    if code!=0:raise GitError(f"{message}: {err or out or 'git failed'}")
    return out
def working_copy_root(folder):
    if not os.path.isdir(str(folder or "")):raise GitError("The sync folder does not exist.")
    code,out,_err=run(["rev-parse","--show-toplevel"],folder)
    if code!=0 or not out:raise GitError("The sync folder is not inside a git working copy. Clone your team repository first, then pick that folder.")
    return os.path.realpath(out.splitlines()[-1].strip())
def is_working_copy(folder):
    try:return bool(working_copy_root(folder))
    except GitError:return False
def _upstream(root):
    code,out,_err=run(["rev-parse","--abbrev-ref","--symbolic-full-name","@{u}"],root)
    return out.strip() if code==0 else ""
def _remotes(root):
    code,out,_err=run(["remote"],root)
    return [line.strip() for line in out.splitlines() if line.strip()] if code==0 else []
def _has_commits(root):return run(["rev-parse","--verify","HEAD"],root)[0]==0
def pull(root):
    if not _upstream(root):return {"pulled":False,"message":"No upstream branch yet, nothing to pull."}
    code,out,err=run(["pull","--ff-only","--no-rebase"],root)
    if code!=0:raise GitError("The git copy cannot fast forward. Run git pull --rebase in the sync folder, then Sync now again. "+(err or out))
    return {"pulled":True,"message":out[-200:]}
def _identity_arguments(root,label):
    name=run(["config","user.name"],root)[1].strip()
    email=run(["config","user.email"],root)[1].strip()
    out=[]
    if not name:out+=["-c","user.name="+(re.sub(r"[^\w .-]","",str(label or ""))[:60].strip() or "LOYA NG")]
    if not email:out+=["-c","user.email=loya-sync@localhost"]
    return out
def publish(root,relative_dir,message,label=""):
    _ok(["add","--all","--",relative_dir.replace(os.sep,"/")],root,"git add failed")
    code,_out,_err=run(["diff","--cached","--quiet","--",relative_dir.replace(os.sep,"/")],root)
    if code==0:return {"committed":False,"pushed":False,"message":"Nothing new to commit."}
    _ok(_identity_arguments(root,label)+["commit","-m",str(message)[:200],"--",relative_dir.replace(os.sep,"/")],root,"git commit failed")
    upstream=_upstream(root)
    if upstream:
        code,out,err=run(["push"],root)
    else:
        remotes=_remotes(root)
        if not remotes:return {"committed":True,"pushed":False,"message":"Committed. The git copy has no remote, so nothing was pushed."}
        code,out,err=run(["push","-u","origin" if "origin" in remotes else remotes[0],"HEAD"],root)
    if code!=0:raise GitError("Committed, but the push was refused. Sync now again to pull the others' changes first. "+(err or out))
    return {"committed":True,"pushed":True,"message":(err or out)[-200:]}
