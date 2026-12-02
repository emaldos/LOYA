import argparse,getpass,hashlib,os,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(0,ROOT)
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from Cores.Update import release_signature
PASSPHRASE_VARIABLE="LOYA_SIGNING_PASSPHRASE"
def read_passphrase(confirm=False):
    value=os.environ.get(PASSPHRASE_VARIABLE)
    if value is not None:return value.encode("utf-8")
    first=getpass.getpass("Signing key passphrase: ")
    if confirm and getpass.getpass("Type the passphrase again: ")!=first:raise ValueError("The passphrases do not match.")
    return first.encode("utf-8")
def create_key_pair(private_key_path,passphrase):
    if not passphrase:raise ValueError("A passphrase is required to protect the private key.")
    if os.path.normcase(os.path.realpath(private_key_path)).startswith(os.path.normcase(os.path.realpath(ROOT))+os.sep):raise ValueError("Keep the private key outside the LOYA NG folder, so it can never be committed or packaged.")
    if os.path.exists(private_key_path):raise FileExistsError(f"{private_key_path} already exists, nothing was written.")
    key=Ed25519PrivateKey.generate()
    pem=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(passphrase))
    folder=os.path.dirname(os.path.abspath(private_key_path))
    if folder:os.makedirs(folder,mode=0o700,exist_ok=True)
    descriptor=os.open(private_key_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(descriptor,"wb") as handle:handle.write(pem)
    return release_signature.public_key_text(key.public_key())
def load_private_key(private_key_path,passphrase=None):
    with open(private_key_path,"rb") as handle:data=handle.read()
    encrypted=b"ENCRYPTED" in data
    if encrypted and passphrase is None:passphrase=read_passphrase()
    key=serialization.load_pem_private_key(data,password=passphrase if encrypted else None)
    if not isinstance(key,Ed25519PrivateKey):raise ValueError("The key file does not hold an Ed25519 private key.")
    return key
def file_sha256(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""):digest.update(chunk)
    return digest.hexdigest()
def sign_package(package_path,private_key_path,passphrase=None,embedded_keys=None):
    key=load_private_key(private_key_path,passphrase)
    public=release_signature.public_key_text(key.public_key())
    keys=tuple(release_signature.RELEASE_PUBLIC_KEYS if embedded_keys is None else embedded_keys)
    if public not in keys:raise ValueError("This private key does not belong to a public key in RELEASE_PUBLIC_KEYS of Cores/Update/release_signature.py, so the app would refuse the release. Nothing was signed. Public key of this private key: "+public)
    asset_name=os.path.basename(package_path)
    sha256=file_sha256(package_path)
    text=release_signature.format_signature(key.sign(release_signature.signed_message(asset_name,sha256)))
    release_signature.verify_signature(asset_name,sha256,text,keys=keys)
    path=release_signature.signature_path(package_path)
    with open(path,"w",encoding="ascii",newline="\n") as handle:handle.write(text)
    return path
def verify_package(package_path,keys=None):
    with open(release_signature.signature_path(package_path),"r",encoding="ascii") as handle:text=handle.read(release_signature.SIGNATURE_MAX_BYTES)
    return release_signature.verify_signature(os.path.basename(package_path),file_sha256(package_path),text,keys=keys)
def main(arguments=None):
    parser=argparse.ArgumentParser(description="Ed25519 signatures for LOYA NG release packages.")
    commands=parser.add_subparsers(dest="command",required=True)
    keygen=commands.add_parser("keygen",help="create a new signing key pair")
    keygen.add_argument("--private-key",required=True,help="where to write the passphrase protected private key (keep it outside the repository)")
    sign=commands.add_parser("sign",help="write <package>.sig next to a release package")
    sign.add_argument("package")
    sign.add_argument("--private-key",required=True)
    verify=commands.add_parser("verify",help="check <package>.sig against the public keys in the app")
    verify.add_argument("package")
    options=parser.parse_args(arguments)
    try:
        if options.command=="keygen":
            public=create_key_pair(options.private_key,read_passphrase(confirm=True))
            print("Private key written to "+options.private_key)
            print("Public key (put it in RELEASE_PUBLIC_KEYS of Cores/Update/release_signature.py):")
            print(public)
        elif options.command=="sign":print("Signature written to "+sign_package(options.package,options.private_key))
        else:
            verify_package(options.package)
            print("Signature OK: "+os.path.basename(options.package))
    except (OSError,ValueError,release_signature.SignatureError) as error:
        print("Error: "+str(error),file=sys.stderr)
        return 1
    return 0
if __name__=="__main__":
    sys.exit(main())
