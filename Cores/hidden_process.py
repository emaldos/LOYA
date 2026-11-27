import os,sys
CREATE_NO_WINDOW=0x08000000
CREATE_NEW_PROCESS_GROUP=0x00000200
def hidden_process_flags(new_group=False):
    if os.name!="nt":return 0
    return (CREATE_NO_WINDOW|CREATE_NEW_PROCESS_GROUP) if new_group else CREATE_NO_WINDOW
def console_python(python_exe=""):
    interpreter=os.path.abspath(python_exe or sys.executable)
    if os.name=="nt" and os.path.basename(interpreter).lower()=="pythonw.exe":
        console=os.path.join(os.path.dirname(interpreter),"python.exe")
        if os.path.isfile(console):return console
    return interpreter
