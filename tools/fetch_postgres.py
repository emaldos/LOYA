#!/usr/bin/env python3
import argparse,hashlib,os,shutil,sys,tempfile,urllib.request,zipfile
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(0,ROOT)
from Cores import pg_runtime
DOWNLOAD_SECONDS=120
BLOCK=1<<20
class FetchError(RuntimeError):pass
def windows_pin(path=None):
    pin=pg_runtime.platform_pin(path,platform_name="windows")
    for key in ("url","jar_sha256","archive","archive_sha256","version"):
        if not pin.get(key):raise FetchError("Requirements.json postgres_server.windows has no "+key)
    return pin
def sha256_file(path):
    return pg_runtime.sha256_file(path)
def verify_file(path,expected_sha256,label):
    actual=sha256_file(path)
    if actual!=expected_sha256:raise FetchError(label+" SHA-256 is "+actual+", the pinned value is "+expected_sha256)
    return actual
def download(url,destination,expected_sha256,expected_size=0,opener=None):
    if not url.startswith("https://"):raise FetchError("refusing a download that is not https: "+url)
    opener=opener or urllib.request.urlopen
    folder=os.path.dirname(os.path.abspath(destination))
    os.makedirs(folder,exist_ok=True)
    descriptor,temporary=tempfile.mkstemp(prefix=".download-",dir=folder)
    digest=hashlib.sha256()
    size=0
    try:
        with os.fdopen(descriptor,"wb") as handle,opener(urllib.request.Request(url,headers={"User-Agent":"loya-fetch-postgres"}),timeout=DOWNLOAD_SECONDS) as response:
            for block in iter(lambda:response.read(BLOCK),b""):
                size+=len(block)
                if expected_size and size>expected_size:raise FetchError("the download is larger than the pinned "+str(expected_size)+" bytes")
                digest.update(block)
                handle.write(block)
        if digest.hexdigest()!=expected_sha256:raise FetchError("the downloaded jar SHA-256 is "+digest.hexdigest()+", the pinned value is "+expected_sha256)
        os.replace(temporary,destination)
    except BaseException:
        try:os.remove(temporary)
        except OSError:pass
        raise
    return destination
def archive_from_jar(jar_path,pin,destination):
    verify_file(jar_path,pin["jar_sha256"],"the jar "+os.path.basename(jar_path))
    with zipfile.ZipFile(jar_path) as jar:
        try:info=jar.getinfo(pin["archive"])
        except KeyError:raise FetchError("the jar has no "+pin["archive"])
        if pin.get("archive_size") and info.file_size!=int(pin["archive_size"]):raise FetchError("the archive in the jar is "+str(info.file_size)+" bytes, the pinned size is "+str(pin["archive_size"]))
        folder=os.path.dirname(os.path.abspath(destination))
        os.makedirs(folder,exist_ok=True)
        descriptor,temporary=tempfile.mkstemp(prefix=".archive-",dir=folder)
        try:
            with os.fdopen(descriptor,"wb") as handle,jar.open(info) as source:shutil.copyfileobj(source,handle,BLOCK)
            verify_file(temporary,pin["archive_sha256"],"the archive "+pin["archive"])
            os.replace(temporary,destination)
        except BaseException:
            try:os.remove(temporary)
            except OSError:pass
            raise
    return destination
def obtain_jar(pin,jar_path="",cache_folder="",opener=None):
    if jar_path:
        verify_file(jar_path,pin["jar_sha256"],"the jar "+os.path.basename(jar_path))
        return jar_path
    cache_folder=cache_folder or os.path.join(pg_runtime.runtime_root(),"downloads")
    cached=os.path.join(cache_folder,os.path.basename(pin["url"]))
    if os.path.isfile(cached) and sha256_file(cached)==pin["jar_sha256"]:return cached
    print("downloading "+pin["url"])
    return download(pin["url"],cached,pin["jar_sha256"],int(pin.get("jar_size") or 0),opener=opener)
def stage(pin,jar_path,assets_folder=None):
    destination=os.path.join(assets_folder or pg_runtime.assets_root(),pin["archive"])
    if os.path.isfile(destination) and sha256_file(destination)==pin["archive_sha256"]:return destination
    return archive_from_jar(jar_path,pin,destination)
def install(pin,archive_path,runtime_folder=None):
    folder=pg_runtime.unpack_binaries(archive_path,pin["archive_sha256"],runtime_folder or pg_runtime.runtime_root(),pg_runtime.unpacked_folder_name(pin),pin.get("version",""))
    return folder
def folder_size(folder):
    total=0
    for current,_,file_names in os.walk(folder):
        for file_name in file_names:total+=os.path.getsize(os.path.join(current,file_name))
    return total
def package_prefix(names):
    tops={name.split("/",1)[0] for name in names if name}
    return (next(iter(tops))+"/") if len(tops)==1 and not any("/" not in name for name in names) else ""
def add_to_package(package,archive_path,pin):
    verify_file(archive_path,pin["archive_sha256"],"the staged archive")
    with zipfile.ZipFile(package) as existing:names=existing.namelist()
    entry=package_prefix(names)+"Assets/pg/"+pin["archive"]
    if entry in names:raise FetchError(package+" already holds "+entry)
    with zipfile.ZipFile(package,"a",zipfile.ZIP_STORED) as archive:archive.write(archive_path,entry)
    return entry
def megabytes(size):
    return "%.1f MB"%(size/1048576.0)
def main(argv=None,opener=None):
    parser=argparse.ArgumentParser(description="Get the pinned Zonky PostgreSQL build for Windows from Maven Central, check its SHA-256 and unpack it into Runtime/pg (developer checkout) or stage it into Assets/pg (release build). Linux uses the distribution PostgreSQL server (sudo apt install postgresql) and needs nothing from here.")
    parser.add_argument("--jar",default="",help="use this already downloaded jar instead of downloading it (still SHA-256 checked)")
    parser.add_argument("--cache",default="",help="where the downloaded jar is kept (default Runtime/pg/downloads)")
    parser.add_argument("--stage",action="store_true",help="put the checked archive into Assets/pg for a release build")
    parser.add_argument("--no-install",action="store_true",help="do not unpack into Runtime/pg")
    parser.add_argument("--add-to-package",default="",metavar="ZIP",help="add the staged archive to this release zip as Assets/pg/<archive>")
    parser.add_argument("--assets",default="",help=argparse.SUPPRESS)
    parser.add_argument("--runtime",default="",help=argparse.SUPPRESS)
    arguments=parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        pin=windows_pin()
        install_wanted=not arguments.no_install and os.name=="nt"
        if not install_wanted and not arguments.stage and not arguments.add_to_package:
            print("Linux uses the distribution PostgreSQL server: sudo apt install postgresql. Nothing to fetch (use --stage to stage the Windows build for a release).")
            return 0
        if arguments.add_to_package:arguments.stage=True
        jar=obtain_jar(pin,arguments.jar,arguments.cache,opener)
        print("jar ok: %s (%s, sha256 %s)"%(jar,megabytes(os.path.getsize(jar)),pin["jar_sha256"]))
        work=tempfile.mkdtemp(prefix="loya_fetch_postgres_")
        try:
            archive=stage(pin,jar,arguments.assets or None) if arguments.stage else archive_from_jar(jar,pin,os.path.join(work,pin["archive"]))
            print("archive ok: %s (%s, sha256 %s)"%(archive,megabytes(os.path.getsize(archive)),pin["archive_sha256"]))
            if install_wanted:
                folder=install(pin,archive,arguments.runtime or None)
                print("unpacked: %s (%s)"%(folder,megabytes(folder_size(folder))))
            if arguments.add_to_package:print("added to %s as %s"%(arguments.add_to_package,add_to_package(arguments.add_to_package,archive,pin)))
        finally:
            shutil.rmtree(work,ignore_errors=True)
    except (FetchError,pg_runtime.RuntimeUnavailable,OSError,zipfile.BadZipFile) as error:
        print("fetch_postgres: "+str(error))
        return 1
    return 0
if __name__=="__main__":
    sys.exit(main())
