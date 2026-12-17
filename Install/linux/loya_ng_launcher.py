#!/usr/bin/python3
import os,subprocess,sys
sys.dont_write_bytecode=True
PACKAGE_ROOT=os.environ.get("LOYA_PACKAGE_ROOT") or "/opt/loya-ng"
sys.path.insert(0,os.path.join(PACKAGE_ROOT,"Install"))
import package_files
def user_root():
    base=os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"),".local","share")
    return os.path.join(base,"loya-ng")
def needs_sync(package,target):
    installed=package_files.read_json(os.path.join(target,package_files.MANIFEST_NAME))
    if not installed.get("files"):return True
    if installed.get("stamp")==package.get("stamp"):return False
    return package_files.version_tuple(package_files.read_version(target))<=package_files.version_tuple(package.get("version"))
def notify(message):
    try:subprocess.Popen(["notify-send","--app-name="+package_files.APP_NAME,package_files.APP_NAME,message],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except OSError:pass
def prepare(package_root=PACKAGE_ROOT,target=None):
    target=target or user_root()
    package=package_files.read_json(os.path.join(package_root,package_files.PACKAGE_NAME))
    if not package.get("files"):raise RuntimeError("The "+package_files.APP_NAME+" files in "+package_root+" are incomplete. Reinstall the loya-ng package.")
    if not needs_sync(package,target):return {"synced":False,"target":target}
    if package_files.app_running(target):
        print(package_files.APP_NAME+" is running, the update from the package is applied at the next start.",file=sys.stderr)
        return {"synced":False,"target":target}
    first=not os.path.isdir(os.path.join(target,".venv_linux"))
    result=package_files.sync_tree(package_root,target,package["files"],{"version":package.get("version",""),"stamp":package.get("stamp",""),"platform":"deb","source":package_root})
    result.update({"synced":True,"target":target,"first":first})
    return result
def main(argv):
    try:result=prepare()
    except (OSError,RuntimeError) as error:
        print("Error: %s"%error,file=sys.stderr)
        return 1
    if result.get("first"):notify("Setting up for the first start. This can take a few minutes.")
    os.chdir(result["target"])
    os.execv(sys.executable,[sys.executable,os.path.join(result["target"],"RunLOYA.py")]+list(argv))
if __name__=="__main__":raise SystemExit(main(sys.argv[1:]))
