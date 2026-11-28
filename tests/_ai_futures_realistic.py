import hashlib,json,os
from test_ai_futures_adapters import CLIENT_NAME,FORBIDDEN,PROFILE_NAME,seed
from test_ai_futures_export import EXTRA_FORBIDDEN
from Cores import common_db,doc_store
from Cores.Services import cve_index
REAL_PROFILE_ID=hashlib.sha256(b"fake-client-profile-test").hexdigest()[:16]
IMPORTED_PROFILE_ID="fake-acme-bank-profile"
PROFILE_TARGETS=((REAL_PROFILE_ID,"tgt-fake-0101","fake-portal.example.com","198.51.100.21"),(IMPORTED_PROFILE_ID,"tgt-fake-0202","fake-vpn.example.org","198.51.100.22"))
FAKE_CREDENTIALS=("FakeSprayPass-test-2026","fake-example-api-token-7731aa","FakeDbPass-example-42")
SERVICES=(("smb",445,"SMB signing"),("ldap",389,"LDAP anonymous bind"),("http",80,"HTTP security headers"),("mssql",1433,"MSSQL default instance"),("rdp",3389,"RDP network level authentication"),("ssh",22,"SSH weak algorithms"))
LEAK_VALUES=FORBIDDEN+EXTRA_FORBIDDEN+FAKE_CREDENTIALS+(PROFILE_NAME,CLIENT_NAME,REAL_PROFILE_ID,IMPORTED_PROFILE_ID,"Profiles/p1/","ai_sessions/s1")+tuple(value for item in PROFILE_TARGETS for value in item[1:])
FIRST_NOTE=100
def note_name(number):return f"Fake lab note {number}"
def note_html(number):
    service,port,topic=SERVICES[number%len(SERVICES)]
    parts=[f"<h2>{topic} check {number}</h2>",f"<p>The {service} service on port {port} of the lab host answered with banner Example {service} build {number}. Compare the version with CVE-2024-1234 and T1046 before the next step.</p>","<table><tr><th>Port</th><th>Service</th><th>State</th></tr><tr><td>"+str(port)+"</td><td>"+service+"</td><td>open</td></tr></table>",f"<pre><code>nmap -sV -p {port} --script {service}-* {{IPv4}}</code></pre>",f"<p>Next: [[{note_name(number+1)}]] and the group index.</p>"]
    if number%7==0:parts.append(f"<p>The lab spray worked with password: {FAKE_CREDENTIALS[0]}</p>")
    if number%11==0:parts.append(f"<p>Lab config line api_key={FAKE_CREDENTIALS[1]}</p>")
    if number%13==0:parts.append("<p>Do not run <script>alert(1)</script> or <img src=x onerror=alert(2)> here.</p>")
    return "".join(parts)
def command_text(number):
    service,port,_topic=SERVICES[number%len(SERVICES)]
    if number%9==0:return f"mysql -h {{IPv4}} -u root --password={FAKE_CREDENTIALS[2]}"
    return f"crackmapexec {service} {{IPv4}} -u {{User}} -p {{Password}} --port {port}"
def cve_payload(cve_id,number):
    return {"id":cve_id,"title":f"Fake test issue {number} in Example Server","description":f"A fake test vulnerability {number} in Example Server lets a remote user read files.","cvss":{"v31":{"version":"3.1","vector":"CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N","score":7.5,"severity":"high"},"v40":None,"v2":None},"cwes":[{"id":"CWE-22","name":"Path Traversal"}],"references":[{"url":"https://example.com/advisory/"+str(number),"tags":["vendor"]}],"affected":[{"vendor":"Example","product":"Server","versions":"before 3."+str(number%9)}],"sources":["NVD"]}
def finding_payload(number,cve_id):
    service,port,topic=SERVICES[number%len(SERVICES)]
    return {"cwe":"CWE-22","owasp":"A01:2021","description":f"<p>The {service} service on port {port} allows {topic.lower()} weaknesses (finding {number}).</p>","impact":f"<p>An attacker on the network can read data through finding {number}.</p>","likelihood":"medium","steps":"<ol><li>Connect to the service.</li><li>Send the request.</li></ol>","remediation":f"<p>Update Example Server and restrict access to port {port}.</p>","tags":["lab",service],"cves":[{"id":cve_id,"score":7.5,"epss":0.12}],"attack":["T1046"]}
def seed_realistic(data_dir,notes=36,cves=24,findings=18,evidence=12,index_cves=40):
    seed(data_dir)
    write=lambda relative,value:doc_store.write_json(os.path.join(data_dir,*relative.split("/")),value)
    write("profiles.json",[{"id":"default","name":"Default","active":True},{"id":"p1","name":PROFILE_NAME,"active":False}]+[{"id":profile_id,"name":"Fake profile "+str(position),"active":False} for position,(profile_id,_target,_name,_value) in enumerate(PROFILE_TARGETS)])
    for profile_id,target_id,name,value in PROFILE_TARGETS:
        write("Profiles/"+profile_id+"/target_values.json",{"IPv4":{"priority":1},"Domain":{"priority":2},"User":{"priority":3}})
        write("Profiles/"+profile_id+"/Targets.json",[{"id":target_id,"name":name,"values":{"IPv4":value,"Domain":name},"services":[{"port":443,"proto":"tcp","service":"https","version":"nginx 1.24"},{"port":22,"proto":"tcp","service":"ssh","version":"OpenSSH 9.6"}]}])
    cve_ids=[f"CVE-2025-{10000+number}" for number in range(cves)]
    with common_db.connection() as connection:
        common_db.ensure_schema(connection)
        cursor=connection.cursor()
        cursor.executemany("INSERT INTO Notes(id,note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",[(FIRST_NOTE+number,note_name(FIRST_NOTE+number),"Lab/"+SERVICES[number%len(SERVICES)][0].upper(),"lab, "+SERVICES[number%len(SERVICES)][0],note_html(FIRST_NOTE+number),"2026-02-01T10:00:00Z","2026-02-02T10:00:00Z") for number in range(notes)])
        cursor.executemany("INSERT INTO Commands(note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,command_type,noise_level) VALUES(?,?,?,?,?,?,?,?,?,?)",[(FIRST_NOTE+number,note_name(FIRST_NOTE+number),"Check "+SERVICES[number%len(SERVICES)][0],"Lab",SERVICES[number%len(SERVICES)][0].upper(),"Check "+SERVICES[number%len(SERVICES)][2]+" on the lab host","lab",command_text(number),"tool","normal") for number in range(notes)])
        cursor.executemany("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(?,?,?)",[(FIRST_NOTE+position,profile_id,target_id) for position,(profile_id,target_id,_name,_value) in enumerate(PROFILE_TARGETS)])
        cursor.executemany("INSERT INTO CveRecords(cve_id,data,published,modified,severity,score,kev,epss,search,source,fetched_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",[(cve_id,json.dumps(cve_payload(cve_id,number)),"2025-03-01","2025-03-02","high",7.5,0,0.12,"example server","nvd","2026-02-01") for number,cve_id in enumerate(cve_ids)])
        cursor.execute("INSERT INTO Reports(uid,title,status,template_id,profile_id,meta,branding,options,created_at,updated_at) VALUES('rpt-lab','Fake lab assessment','draft','internal_network',?,?,'{}','{}','2026-02-01','2026-02-02')",(REAL_PROFILE_ID,json.dumps({"client":CLIENT_NAME,"report_type":"Internal Network Penetration Test"})))
        report_id=cursor.lastrowid
        cursor.executemany("INSERT INTO ReportFindings(report_id,uid,position,title,severity,cvss_vector,cvss_score,status,data,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",[(report_id,f"flab{number}",number,f"Fake lab finding {number}: {SERVICES[number%len(SERVICES)][2]}","high","CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N",7.5,"open",json.dumps(finding_payload(number,cve_ids[number%len(cve_ids)] if cve_ids else "CVE-2024-1234")),"2026-02-01","2026-02-02") for number in range(findings)])
        cursor.executemany("INSERT INTO ReportEvidence(uid,kind,title,source,command,exit_code,started_at,ended_at,content,meta,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",[(f"evlab{number}","command",f"Fake lab scan {number}","terminal",f"nmap -sV -p {SERVICES[number%len(SERVICES)][1]} {{IPv4}}",0,"2026-02-01T10:00:00Z","2026-02-01T10:01:00Z",f"PORT STATE SERVICE\n{SERVICES[number%len(SERVICES)][1]}/tcp open {SERVICES[number%len(SERVICES)][0]}\nService banner Example build {number}",json.dumps({"notes":f"The {SERVICES[number%len(SERVICES)][0]} port is open.","tags":["lab"]}),"2026-02-01T10:02:00Z") for number in range(evidence)])
    connection=cve_index._connect(cve_index.index_path())
    try:
        cve_index.insert_rows(connection,[{"id":cve_index.id_to_int(f"CVE-2024-{20000+number}"),"pub":20240101+number%28,"mod":0,"state":0,"sev":3,"score":75,"ver":31,"vec":"AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N","cwe":"22","kev":0,"title":f"Fake indexed issue {number} in Example Server","vp":"Example Server"} for number in range(index_cves)])
        connection.commit()
    finally:connection.close()
