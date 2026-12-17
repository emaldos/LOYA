import argparse,datetime,os,subprocess,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import package_files
UNINSTALL_KEY="Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LOYA NG"
SHORTCUT_NAME="LOYA NG.lnk"
PUBLISHER="LOYA NG project"
SHORTCUT_SCRIPT="$shell=New-Object -ComObject WScript.Shell;$link=$shell.CreateShortcut($env:LOYA_LINK);$link.TargetPath=$env:LOYA_TARGET;$link.Arguments=$env:LOYA_ARGUMENTS;$link.WorkingDirectory=$env:LOYA_WORKDIR;$link.IconLocation=$env:LOYA_ICON;$link.Description='LOYA NG pentest notebook';$link.Save()"
def default_prefix():
    base=os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"),"AppData","Local")
    return os.path.join(base,"Programs",package_files.APP_NAME)
def default_start_menu():
    base=os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"),"AppData","Roaming")
    return os.path.join(base,"Microsoft","Windows","Start Menu","Programs")
def source_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def base_python():
    executable=getattr(sys,"_base_executable","") or sys.executable
    return executable if os.path.isfile(executable) else sys.executable
class WindowsRegistry:
    def __init__(self,key=UNINSTALL_KEY):
        self.key=key
    def write(self,values):
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,self.key,0,winreg.KEY_WRITE) as handle:
            for name,value in values.items():winreg.SetValueEx(handle,name,0,winreg.REG_DWORD if isinstance(value,int) else winreg.REG_SZ,value)
    def read(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,self.key) as handle:
                values={}
                index=0
                while True:
                    try:name,value,kind=winreg.EnumValue(handle,index)
                    except OSError:return values
                    values[name]=value
                    index+=1
        except FileNotFoundError:return None
    def delete(self):
        import winreg
        try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,self.key)
        except FileNotFoundError:return False
        return True
def create_shortcut(link_path,target,arguments,working_directory,icon):
    environment=dict(os.environ,LOYA_LINK=link_path,LOYA_TARGET=target,LOYA_ARGUMENTS=arguments,LOYA_WORKDIR=working_directory,LOYA_ICON=icon)
    result=subprocess.run(["powershell","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-Command",SHORTCUT_SCRIPT],env=environment,capture_output=True,text=True,timeout=60,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if result.returncode!=0 or not os.path.isfile(link_path):raise OSError("The Start menu shortcut could not be created: "+(result.stderr or result.stdout).strip())
def folder_size_kb(root,files):
    total=0
    for relative_path in files:
        try:total+=os.path.getsize(os.path.join(root,*relative_path.split("/")))
        except OSError:pass
    return total//1024
def uninstall_command(prefix,python,quiet=False):
    command='"%s" "%s" uninstall --prefix "%s"'%(python,os.path.join(prefix,"Install","windows_installer.py"),prefix)
    return command+" --quiet" if quiet else command
def install(prefix=None,start_menu=None,registry=None,shortcut=create_shortcut,source=None,python=None,make_shortcut=True):
    prefix=os.path.abspath(prefix or default_prefix())
    source=os.path.abspath(source or source_root())
    python=python or base_python()
    registry=registry or WindowsRegistry()
    start_menu=start_menu or default_start_menu()
    if os.path.normcase(source)==os.path.normcase(prefix) or package_files.inside(source,prefix):raise ValueError("Install from the unpacked release folder into another folder.")
    if os.path.isdir(prefix) and set(os.listdir(prefix))-set(package_files.USER_DATA) and not os.path.isfile(os.path.join(prefix,package_files.MANIFEST_NAME)):raise ValueError(prefix+" is not empty and holds no "+package_files.APP_NAME+" install. Pick an empty folder.")
    if package_files.app_running(prefix):raise RuntimeError(package_files.APP_NAME+" is running from "+prefix+". Close it first.")
    files=package_files.shipped_files(source)
    version=package_files.read_version(source)
    result=package_files.sync_tree(source,prefix,files,{"version":version,"platform":"windows","installed":datetime.datetime.now().isoformat(timespec="seconds")})
    link_path=""
    if make_shortcut:
        os.makedirs(start_menu,exist_ok=True)
        link_path=os.path.join(start_menu,SHORTCUT_NAME)
        shortcut(link_path,python,'"%s"'%os.path.join(prefix,"RunLOYA.py"),prefix,os.path.join(prefix,"Assets","logox.ico"))
    registry.write({"DisplayName":package_files.APP_NAME,"DisplayVersion":version,"Publisher":PUBLISHER,"InstallLocation":prefix,"DisplayIcon":os.path.join(prefix,"Assets","logox.ico"),"UninstallString":uninstall_command(prefix,python),"QuietUninstallString":uninstall_command(prefix,python,True),"InstallDate":datetime.date.today().strftime("%Y%m%d"),"EstimatedSize":folder_size_kb(prefix,files),"NoModify":1,"NoRepair":1,"ShortcutPath":link_path})
    result.update({"prefix":prefix,"version":version,"shortcut":link_path})
    return result
def uninstall(prefix=None,start_menu=None,registry=None,remove_data=False):
    prefix=os.path.abspath(prefix or default_prefix())
    registry=registry or WindowsRegistry()
    values=registry.read() or {}
    if package_files.app_running(prefix):raise RuntimeError(package_files.APP_NAME+" is running from "+prefix+". Close it first.")
    result=package_files.remove_installed(prefix,keep_user_data=not remove_data)
    links=[values.get("ShortcutPath") or "",os.path.join(start_menu or default_start_menu(),SHORTCUT_NAME)]
    result["shortcut_removed"]=False
    for link in links:
        if link and os.path.isfile(link):
            os.remove(link)
            result["shortcut_removed"]=True
    result["registry_removed"]=registry.delete()
    result["prefix"]=prefix
    return result
def ask_remove_data(prefix):
    if not sys.stdin or not sys.stdin.isatty():return False
    answer=input("Also delete your notes, settings, backups and logs in "+prefix+"? This cannot be undone. Type DELETE to delete them, or press Enter to keep them: ")
    return answer.strip()=="DELETE"
def main(argv=None):
    parser=argparse.ArgumentParser(prog="windows_installer.py",description="Install or remove "+package_files.APP_NAME+" for the current Windows user.")
    parser.add_argument("action",choices=("install","uninstall"))
    parser.add_argument("--prefix",default=None,help="Install folder (default %%LOCALAPPDATA%%\\Programs\\LOYA NG)")
    parser.add_argument("--no-shortcut",action="store_true",help="Do not add a Start menu shortcut")
    parser.add_argument("--remove-data",action="store_true",help="Uninstall: also delete Data, Backups and Logs")
    parser.add_argument("--keep-data",action="store_true",help="Uninstall: keep user data without asking")
    parser.add_argument("--quiet",action="store_true",help="Do not ask questions or wait for Enter")
    arguments=parser.parse_args(argv)
    try:
        if arguments.action=="install":
            result=install(arguments.prefix,make_shortcut=not arguments.no_shortcut)
            print("%s %s installed in %s (%d files copied)."%(package_files.APP_NAME,result["version"],result["prefix"],result["copied"]))
            if result["shortcut"]:print("Start menu: "+result["shortcut"])
            print("Your data stays in the Data folder there. Remove the app from Settings > Apps, or run this script with uninstall.")
        else:
            prefix=os.path.abspath(arguments.prefix or default_prefix())
            remove_data=arguments.remove_data or (not arguments.keep_data and not arguments.quiet and ask_remove_data(prefix))
            result=uninstall(prefix,remove_data=remove_data)
            print(package_files.APP_NAME+" was removed from "+prefix+".")
            if result.get("kept"):print("Kept your data: "+", ".join(result["kept"])+" in "+prefix)
        code=0
    except (OSError,ValueError,RuntimeError) as error:
        print("Error: %s"%error)
        code=1
    if arguments.action=="uninstall" and not arguments.quiet and sys.stdin and sys.stdin.isatty():input("Press Enter to close.")
    return code
if __name__=="__main__":raise SystemExit(main())
