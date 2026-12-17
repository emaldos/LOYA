import argparse,os,shutil,subprocess,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,"Install"))
import package_files
PACKAGE="loya-ng"
INSTALL_ROOT="opt/loya-ng"
MAINTAINER="LOYA NG maintainers <179928710+emaldos@users.noreply.github.com>"
HOMEPAGE="https://github.com/emaldos/LOYA"
DEPENDS="python3 (>= 3.10), python3-venv, python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-webkit2-4.1 | gir1.2-webkit2-4.0"
RECOMMENDS="libnotify-bin, xdg-utils"
DESCRIPTION="Local pentest notebook\n LOYA NG keeps notes, commands, targets, findings and reports for a\n penetration test on this computer, with an encrypted database.\n The program lives in /opt/loya-ng. Every user gets a private copy in\n ~/.local/share/loya-ng on the first start, with the data beside it."
def control_text(version,installed_kb):
    fields=[("Package",PACKAGE),("Version",version),("Section","utils"),("Priority","optional"),("Architecture","all"),("Maintainer",MAINTAINER),("Installed-Size",str(installed_kb)),("Depends",DEPENDS),("Recommends",RECOMMENDS),("Homepage",HOMEPAGE),("Description",DESCRIPTION)]
    return "".join("%s: %s\n"%field for field in fields)
def copy_file(source,target,mode):
    os.makedirs(os.path.dirname(target),exist_ok=True)
    shutil.copyfile(source,target)
    os.chmod(target,mode)
def tree_size_kb(folder):
    total=0
    for current,directories,files in os.walk(folder):
        if os.path.relpath(current,folder).split(os.sep)[0]=="DEBIAN":continue
        total+=sum(os.path.getsize(os.path.join(current,name)) for name in files)
    return max(1,(total+1023)//1024)
def stage(source,staging,version=None):
    version=version or package_files.read_version(source)
    if not version:raise ValueError("No version in Cores/Update/CurrentVersion.info under "+source)
    if os.path.exists(staging):package_files.remove_all(staging)
    files=package_files.shipped_files(source)
    app_root=os.path.join(staging,*INSTALL_ROOT.split("/"))
    for relative_path in files:copy_file(os.path.join(source,*relative_path.split("/")),os.path.join(app_root,*relative_path.split("/")),0o644)
    stamp=version+"-"+package_files.files_stamp(source,files)[:16]
    package_files.write_json(os.path.join(app_root,package_files.PACKAGE_NAME),{"version":version,"stamp":stamp,"files":files})
    os.chmod(os.path.join(app_root,package_files.PACKAGE_NAME),0o644)
    linux=os.path.join(source,"Install","linux")
    copy_file(os.path.join(linux,"loya_ng_launcher.py"),os.path.join(staging,"usr","bin",PACKAGE),0o755)
    copy_file(os.path.join(linux,"loya-ng.desktop"),os.path.join(staging,"usr","share","applications","loya-ng.desktop"),0o644)
    copy_file(os.path.join(source,"Assets","logox_256.png"),os.path.join(staging,"usr","share","icons","hicolor","256x256","apps","loya-ng.png"),0o644)
    copy_file(os.path.join(source,"LICENSE"),os.path.join(staging,"usr","share","doc",PACKAGE,"copyright"),0o644)
    for current,directories,names in os.walk(staging):os.chmod(current,0o755)
    debian=os.path.join(staging,"DEBIAN")
    os.makedirs(debian,exist_ok=True)
    os.chmod(debian,0o755)
    for script in ("postinst","postrm"):copy_file(os.path.join(linux,script),os.path.join(debian,script),0o755)
    with open(os.path.join(debian,"control"),"w",encoding="utf-8",newline="\n") as handle:handle.write(control_text(version,tree_size_kb(staging)))
    os.chmod(os.path.join(debian,"control"),0o644)
    return {"version":version,"stamp":stamp,"files":len(files),"staging":staging}
def build(source,output,version=None,work=None):
    if not shutil.which("dpkg-deb"):raise RuntimeError("dpkg-deb was not found. Build the .deb on Debian, Ubuntu or Kali.")
    os.makedirs(output,exist_ok=True)
    staging=work or os.path.join(output,PACKAGE+"-staging")
    info=stage(source,staging,version)
    target=os.path.join(output,"%s_%s_all.deb"%(PACKAGE,info["version"]))
    result=subprocess.run(["dpkg-deb","--root-owner-group","-Zxz","--build",staging,target],capture_output=True,text=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if result.returncode!=0:raise RuntimeError("dpkg-deb failed: "+(result.stderr or result.stdout).strip())
    package_files.remove_all(staging)
    info.update({"deb":target,"size":os.path.getsize(target)})
    return info
def main(argv=None):
    parser=argparse.ArgumentParser(description="Build the LOYA NG .deb package (Debian, Ubuntu, Kali).")
    parser.add_argument("--source",default=ROOT,help="LOYA NG folder to package (default: this checkout)")
    parser.add_argument("--output",default=os.path.join(ROOT,"dist"),help="Folder for the .deb (default: dist)")
    parser.add_argument("--version",default=None,help="Package version (default: Cores/Update/CurrentVersion.info)")
    arguments=parser.parse_args(argv)
    try:info=build(os.path.abspath(arguments.source),os.path.abspath(arguments.output),arguments.version)
    except (OSError,RuntimeError,ValueError) as error:
        print("Error: %s"%error)
        return 1
    print("Built %s (%d files, %.1f MB)"%(info["deb"],info["files"],info["size"]/1048576))
    return 0
if __name__=="__main__":raise SystemExit(main())
