import os,shutil,tempfile,unittest
import _isolate
from Cores import diagnostics
from Cores import gtk_messages
class Flags:
    LEVEL_ERROR=4
    LEVEL_CRITICAL=8
    LEVEL_WARNING=16
    LEVEL_MESSAGE=32
class Output:
    HANDLED=1
    UNHANDLED=0
class FakeGLib:
    LogLevelFlags=Flags
    LogWriterOutput=Output
    def __init__(self):
        self.writer=None
        self.default_calls=[]
    def log_set_writer_func(self,writer,user_data):self.writer=writer
    def log_writer_format_fields(self,level,fields,use_color):return "(loya:4242): "+fields["domain"]+"-"+{8:"CRITICAL",16:"WARNING",32:"Message"}[level]+" **: 10:00:00.000: "+fields["message"]
    def log_writer_default(self,level,fields,user_data):
        self.default_calls.append((level,fields["message"]))
        return Output.HANDLED
    def emit(self,level,domain,message):return self.writer(level,{"domain":domain,"message":message},None)
class WriterTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp(prefix="loya_gtk_",dir=os.environ.get("TEMP") or None)
        self.glib=FakeGLib()
        self.capture=gtk_messages.install(self.dir,diagnostics.scrub,self.glib,4242)
        self.path=os.path.join(self.dir,gtk_messages.FILE_NAME)
    def tearDown(self):shutil.rmtree(self.dir,True)
    def lines(self):
        with open(self.path,"r",encoding="utf-8") as handle:return handle.read().splitlines()
    def test_criticals_and_warnings_of_wanted_domains_are_written(self):
        self.glib.emit(8,"Gtk","gtk_widget_get_parent: assertion failed")
        self.glib.emit(16,"WebKit","web view warning")
        self.glib.emit(16,"GLib-GObject","signal not found")
        self.glib.emit(16,"Pango","font fallback")
        self.glib.emit(32,"Gtk","just a message")
        body=self.lines()
        self.assertTrue(body[0].startswith("=== pid 4242 "))
        self.assertEqual(len(body),4)
        self.assertIn("CRITICAL Gtk:",body[1])
        self.assertIn("WARNING WebKit:",body[2])
        self.assertIn("WARNING GLib-GObject:",body[3])
    def test_default_writer_is_always_chained(self):
        result=self.glib.emit(8,"Gtk","x")
        self.glib.emit(16,"Pango","y")
        self.glib.emit(32,"Gtk","z")
        self.assertEqual(result,Output.HANDLED)
        self.assertEqual([message for _level,message in self.glib.default_calls],["x","y","z"])
    def test_rate_limit_and_repeats(self):
        for index in range(gtk_messages.MAX_LINES_PER_RUN+20):self.glib.emit(16,"Gdk","warning number %d"%index)
        body=self.lines()
        self.assertEqual(sum(1 for line in body if "warning number" in line),gtk_messages.MAX_LINES_PER_RUN)
        self.assertEqual(sum(1 for line in body if "are not logged" in line),1)
    def test_repeated_lines_are_counted(self):
        for _index in range(5):self.glib.emit(8,"Gtk","same problem")
        self.glib.emit(8,"Gtk","another problem")
        body=self.lines()
        self.assertEqual(sum(1 for line in body if "same problem" in line),1)
        self.assertIn("(the line above repeated 4 more times)",body)
    def test_messages_are_scrubbed(self):
        home=os.path.expanduser("~")
        self.glib.emit(16,"WebKit","load failed for file://"+home+"/secret/report.html")
        text="\n".join(self.lines())
        self.assertNotIn(home,text)
        self.assertIn("file://~/secret/report.html",text.replace("\\","/"))
    def test_writer_failure_still_chains(self):
        broken=FakeGLib()
        broken.log_writer_format_fields=lambda *arguments:(_ for _ in ()).throw(RuntimeError("boom"))
        gtk_messages.install(self.dir,None,broken,1)
        self.assertEqual(broken.emit(8,"Gtk","x"),Output.HANDLED)
    def test_tail_for_pid_and_rotation(self):
        self.glib.emit(8,"Gtk","first run")
        second=gtk_messages.install(self.dir,None,FakeGLib(),5000)
        second.record("CRITICAL","Gdk","second run")
        self.assertEqual([line.split(" ",1)[1] for line in gtk_messages.tail_for_pid(self.path,4242)],["CRITICAL Gtk: (loya:4242): Gtk-CRITICAL **: 10:00:00.000: first run"])
        self.assertTrue(gtk_messages.tail_for_pid(self.path,5000)[0].endswith("second run"))
        self.assertEqual(gtk_messages.tail_for_pid(self.path,1),[])
        with open(self.path,"a",encoding="utf-8") as handle:handle.write("x"*(gtk_messages.ROTATE_BYTES+10))
        third=gtk_messages.Capture(self.path,None,6000)
        third.record("WARNING","Gtk","after rotation")
        self.assertTrue(os.path.isfile(self.path+".1"))
        self.assertEqual(len(gtk_messages.tail_for_pid(self.path,6000)),1)
    def test_domain_parsing(self):
        self.assertEqual(gtk_messages.domain_of("(a:1): GLib-GObject-WARNING **: x"),("GLib-GObject","WARNING"))
        self.assertEqual(gtk_messages.domain_of("(a:1): Gtk-CRITICAL **: x"),("Gtk","CRITICAL"))
        self.assertEqual(gtk_messages.domain_of("nothing here"),("",""))
        self.assertEqual(gtk_messages.level_name(FakeGLib(),24),"CRITICAL")
        self.assertEqual(gtk_messages.level_name(FakeGLib(),"bad"),"")
if __name__=="__main__":unittest.main()
