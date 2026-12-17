import os,subprocess,sys,tempfile,unittest
from _isolate import ROOT
REGISTRATION_CHECK="""
import signal,sys,tempfile
sys.path.insert(0,sys.argv[1])
from Cores import diagnostics
def caught():
    with open("/proc/self/status") as status:mask=int(next(line for line in status if line.startswith("SigCgt:")).split()[1],16)
    return bool(mask>>(signal.SIGUSR1-1)&1)
before=caught()
with tempfile.TemporaryFile() as crash_file:
    diagnostics.install_signal_logging(crash_file=crash_file)
    print("unchanged" if caught()==before else "taken")
"""
LIVE_GC="""
import sys,tempfile,gi
gi.require_version("JavaScriptCore","4.1")
from gi.repository import JavaScriptCore
sys.path.insert(0,sys.argv[1])
from Cores import diagnostics
context=JavaScriptCore.Context()
context.evaluate("1",-1)
with tempfile.TemporaryFile() as crash_file:
    diagnostics.install_signal_logging(crash_file=crash_file)
    for index in range(int(sys.argv[2])):context.evaluate("var items=[];for(let i=0;i<20000;i++)items.push({x:i,s:'v'+i});items.length",-1)
print("finished")
"""
def javascriptcore_available():
    if not sys.platform.startswith("linux"):return False
    probe=subprocess.run([sys.executable,"-c","import gi;gi.require_version('JavaScriptCore','4.1');from gi.repository import JavaScriptCore"],capture_output=True,timeout=60)
    return probe.returncode==0
@unittest.skipUnless(os.path.isfile("/proc/self/status"),"Linux /proc signal masks")
class JavaScriptCoreSignalTests(unittest.TestCase):
    def test_stack_dump_leaves_the_webkit_gc_signal_alone(self):
        result=subprocess.run([sys.executable,"-c",REGISTRATION_CHECK,ROOT],capture_output=True,text=True,timeout=120)
        self.assertEqual("unchanged",result.stdout.strip().splitlines()[-1] if result.stdout.strip() else result.stderr)
    @unittest.skipUnless(javascriptcore_available(),"JavaScriptCore GObject bindings")
    def test_garbage_collection_does_not_hang_after_signal_logging(self):
        try:result=subprocess.run([sys.executable,"-c",LIVE_GC,ROOT,"1500"],capture_output=True,text=True,timeout=120)
        except subprocess.TimeoutExpired:self.fail("JavaScriptCore garbage collection hung: a handler on its thread suspend signal (SIGUSR1) swallowed the signal")
        self.assertIn("finished",result.stdout,result.stderr[-2000:])
if __name__=="__main__":unittest.main()
