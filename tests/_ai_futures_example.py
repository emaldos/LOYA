import json,os,shutil,sys,tempfile
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from test_ai_futures_generation import FakeHttp,PROVIDER,pair,preference,reply
from Cores import common_db,doc_store
from Cores.Services import ai_chat_service,report_ai
from Cores.Services.ai_futures import generation,jobs,models,registry,service
EXAMPLE_FOLDER=os.path.join(ROOT,"Docs","examples","ai-futures-example")
DATASET_NAME="Example lab"
DATASET_VERSION="1.0.0"
PACKAGE_NAME="example-lab-v1.0.0"
EXAMPLE_PROVIDER=dict(PROVIDER,provider="Example API",model="example-model")
FAKE_PASSWORD="FakeExamplePass-test-01"
FAKE_CLIENT="Example Client Corp"
FAKE_TARGET="fake-host01.example.test"
FAKE_ADDRESS="192.0.2.10"
UNCLEAR_TOKEN="Zq8vR2mK9pLw4ZtB8nYc3TfXhJ6sWd5Ng7Qe"
FORBIDDEN_VALUES=(FAKE_PASSWORD,FAKE_CLIENT,FAKE_TARGET,FAKE_ADDRESS,UNCLEAR_TOKEN,"sess-example","/home/example")
SOURCES=["db:Notes","db:Commands","db:FindingLibrary","db:Reports","db:ReportSections","db:ReportFindings","db:ReportEvidence","db:Playbooks","db:PlaybookSteps","db:CveRecords","doc:target_values.json"]
SMB_NOTE="<h2>What does SMB signing protect against?</h2><p>Without required signing an attacker on the network can relay NTLM authentication to the host. This maps to T1557.001.</p><h2>How to check it</h2><pre><code>nmap --script smb2-security-mode -p445 {IPv4}</code></pre><p>Lab note: password="+FAKE_PASSWORD+" was seen on the example share.</p><p>Next read [[Example SPN scan]].</p>"
UNCLEAR_NOTE="<p>The example share listed "+UNCLEAR_TOKEN+" next to the backup job.</p>"
SPN_NOTE="<p>List accounts that have a service principal name before a roasting test in the example lab.</p>"
FINDING_DATA={"cwe":"CWE-294","owasp":"A07:2021","description":"<p>The example host accepts SMB sessions without required message signing.</p>","impact":"<p>An attacker on the same network can relay NTLM authentication to the host.</p>","likelihood":"medium","remediation":"<p>Require SMB signing on every example host through group policy.</p>","evidence":[{"evidence_uid":"ev-example-1","asset_uid":"","caption":"Example nmap output"}],"tags":["smb","example"],"cves":[{"id":"CVE-2099-0001"}],"affected":[{"name":FAKE_TARGET,"value":FAKE_ADDRESS}]}
LIBRARY_DATA={"cwe":"CWE-294","owasp":"A07:2021","description":"<p>SMB message signing is enabled but not required.</p>","impact":"<p>NTLM relay against the host becomes possible.</p>","remediation":"<p>Set the policy that requires SMB signing.</p>","tags":["smb"]}
CVE_DATA={"id":"CVE-2099-0001","title":"Fake example issue in Example Server","description":"A fake example vulnerability in Example Server used only for the documentation package.","cvss":{"v31":{"version":"3.1","vector":"CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N","score":7.5,"severity":"high"}},"cwes":[{"id":"CWE-294","name":"Authentication Bypass by Capture-replay"}],"references":[{"url":"https://example.com/advisories/fake-example-1"}],"affected":[{"vendor":"Example","product":"Example Server"}]}
def seed_example(data_dir):
    with common_db.connection() as connection:
        common_db.ensure_schema(connection)
        cursor=connection.cursor()
        cursor.executemany("INSERT INTO Notes(id,note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",[(1,"Example SMB signing check","Example/SMB","smb, example",SMB_NOTE,"2026-01-02T10:00:00Z","2026-01-03T09:00:00Z"),(2,"Example SPN scan","Example/Kerberos","kerberos, example",SPN_NOTE,"2026-01-02T10:00:00Z",None),(3,"Example note with an unclear token","Example/Misc","example",UNCLEAR_NOTE,"2026-01-02T10:00:00Z",None)])
        cursor.execute("INSERT INTO Commands(id,note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,command_type,noise_level) VALUES(1,1,'Example SMB signing check','Check signing','Example','SMB','Check whether SMB signing is required on a host','smb','nmap --script smb2-security-mode -p445 {IPv4}','tool','normal')")
        cursor.execute("INSERT INTO FindingLibrary(uid,title,category,severity,cvss_vector,cvss_score,data) VALUES('lib-example-1','Example SMB signing not required','Network','medium','CVSS:4.0/AV:A/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:N/SC:N/SI:N/SA:N',7.1,?)",(json.dumps(LIBRARY_DATA),))
        cursor.execute("INSERT INTO FindingLibrary(uid,title,category,severity,data) VALUES('lib-example-2','Example draft template the reviewer rejected','Network','low',?)",(json.dumps({"description":"<p>An unfinished example template.</p>"}),))
        cursor.execute("INSERT INTO Reports(id,uid,title,status,template_id,profile_id,meta,branding,options,created_at,updated_at) VALUES(1,'rpt-example','Example lab report','draft','internal_network','default',?,'{}','{}','2026-01-04','2026-01-05')",(json.dumps({"client":FAKE_CLIENT,"report_type":"Internal Network Penetration Test","methodology":"PTES"}),))
        cursor.execute("INSERT INTO ReportSections(report_id,uid,kind,title,content,position,hidden,options) VALUES(1,'sec-example-1','executive_summary','Summary','<p>The example lab test found one medium issue in SMB configuration.</p>',0,0,'{}')")
        cursor.execute("INSERT INTO ReportFindings(id,report_id,uid,position,title,severity,cvss_vector,cvss_score,status,data,created_at,updated_at) VALUES(1,1,'f-example-1',0,'SMB signing not required','medium','CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:N',8.1,'open',?,'2026-01-04','2026-01-05')",(json.dumps(FINDING_DATA),))
        cursor.execute("INSERT INTO ReportEvidence(uid,kind,title,source,session_id,profile_id,target,command,exit_code,cwd,started_at,ended_at,content,meta,created_at) VALUES('ev-example-1','command','Example SMB scan','terminal','sess-example','default',?,'nmap --script smb2-security-mode -p445 {IPv4}',0,'/home/example','2026-01-04T10:00:00Z','2026-01-04T10:01:00Z','445/tcp open microsoft-ds\nMessage signing enabled but not required',?,'2026-01-04T10:02:00Z')",(FAKE_TARGET,json.dumps({"notes":"Signing is not required on the example host.","tags":["smb"]})))
        cursor.execute("INSERT INTO Playbooks(id,name,caller,created_at,updated_at) VALUES(1,'Example SMB check chain','example-smb','2026-01-04','2026-01-04')")
        cursor.execute("INSERT INTO PlaybookSteps(playbook_id,command_id,command_src,position) VALUES(1,1,'Commands',0)")
        cursor.execute("INSERT INTO CveRecords(cve_id,data,published,modified,severity,score,kev,epss,search,source,fetched_at) VALUES('CVE-2099-0001',?,'2099-01-01','2099-01-02','high',7.5,0,0.01,'fake example','nvd','2026-01-01')",(json.dumps(CVE_DATA),))
    doc_store.write_json(os.path.join(data_dir,"target_values.json"),{"IPv4":{"priority":1}})
def example_settings(output_folder):return {"dataset_name":DATASET_NAME,"dataset_version":DATASET_VERSION,"sources":list(SOURCES),"include_review":True,"profiles":["complete"],"output":{"mode":"folder","folder":output_folder}}
def approve_everything(settings):
    for key in SOURCES:
        if registry.decision(key).classification==registry.ELIGIBLE and not registry.decision(key).parent:service.approve_source(settings,key)
    queue=service.review_queue(settings,limit=200)
    if queue["items"]:service.decide(settings,[item["id"] for item in queue["items"]],models.REVIEW_APPROVED)
    service.decide(settings,[models.stable_id("finding_template","db:FindingLibrary","lib-example-2")],models.REVIEW_REJECTED)
def make_drafts(settings):
    parent=models.stable_id("note","db:Notes","1")
    created=[]
    for kind,text in (("sft",reply(pair("R1","Why should SMB signing be required?","Without required signing an attacker on the network can relay NTLM authentication to the host."))),("dpo",reply(preference("R1","What should be checked on port 445 of an example host?","Check whether SMB signing is required, because a host that only enables it allows NTLM relay.","Nothing, SMB on port 445 is always safe.")))):
        fake=FakeHttp(text)
        with mock.patch.object(report_ai,"resolve_provider",lambda probe=True:dict(EXAMPLE_PROVIDER)),mock.patch.object(ai_chat_service,"_http_post_json",fake):
            shown=generation.preview(settings,[parent],kind,1)
            result=generation.run(settings,[parent],kind,1,shown["digest"],True)
        created+=[item["id"] for item in result["drafts"]]
    service.decide(settings,created,models.REVIEW_APPROVED)
    return created
def build(output_folder):
    isolated=IsolatedData(engine="sqlite");data_dir=isolated.start()
    network=mock.patch.object(ai_chat_service,"_open",side_effect=AssertionError("the example never reaches the network"));network.start()
    try:
        common_db.set_locked(False)
        seed_example(data_dir)
        settings=example_settings(output_folder)
        approve_everything(settings)
        make_drafts(settings)
        return service.export(settings)
    finally:
        network.stop()
        generation.forget_drafts();service.forget_session_keys();jobs.MANAGER.jobs.clear()
        isolated.stop()
def package_files(package_root):
    out=[]
    for folder,_folders,names in os.walk(package_root):
        for name in names:out.append(os.path.relpath(os.path.join(folder,name),package_root).replace(os.sep,"/"))
    return sorted(out)
def regenerate():
    output=tempfile.mkdtemp(prefix="loya_example_build_")
    try:
        result=build(output)
        target=os.path.join(EXAMPLE_FOLDER,PACKAGE_NAME)
        shutil.rmtree(target,ignore_errors=True)
        os.makedirs(EXAMPLE_FOLDER,exist_ok=True)
        shutil.copytree(result["path"],target)
        return target,result
    finally:shutil.rmtree(output,ignore_errors=True)
if __name__=="__main__":
    path,summary=regenerate()
    print(path)
    print(json.dumps({name:summary[name] for name in ("counts","files","splits","validation")},indent=1))
