import subprocess,sys
from _isolate import ROOT
KILL_SECONDS=120
def run_child(code,*arguments,seconds=KILL_SECONDS):
    command=[sys.executable,"-c","import sys;sys.path[:0]=[sys.argv[1],sys.argv[1]+'/tests'];import _isolate\n"+code,ROOT]+[str(argument) for argument in arguments]
    try:done=subprocess.run(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=ROOT,timeout=seconds)
    except subprocess.TimeoutExpired:raise AssertionError("not finished after %d seconds: %r"%(seconds,arguments)) from None
    output=done.stdout.decode("utf-8","replace").strip()
    if done.returncode:raise AssertionError(output[-600:])
    return output
