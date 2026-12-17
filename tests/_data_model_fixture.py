import json,os
from Cores import common_db,db_driver
FIXTURE_DIR=os.path.join(os.path.dirname(os.path.abspath(__file__)),"fixtures","data_model")
VERSIONS=("3.0.1","3.1.0")
LEGACY_NOTE="<p>Recon steps</p>&lt;C [Category: Recon, Description: service scan, Tags: nmap]&gt;nmap -sV {IP}&lt;/C&gt;"
QT_NOTE="<!DOCTYPE HTML PUBLIC><html><head><style>p{margin:0}</style></head><body><p>Qt body text</p></body></html>"
MODERN_NOTE="<p>Modern note</p>"
OLD_TARGETS=[{"id":"t1","name":"Box one","status":"live","values":{"IP":"10.0.0.5","Port":"445"},"created":"2026-01-01T00:00:00+00:00","updated":"2026-01-02T00:00:00+00:00"},{"id":"t2","name":"Box two","status":"not_used","values":{"IP":"10.0.0.6"},"created":"2026-01-01T00:00:00+00:00","updated":"2026-01-02T00:00:00+00:00"}]
OLD_VALUES=["IP","Port"]
def load(version):
    with open(os.path.join(FIXTURE_DIR,"schema_v"+version.replace(".","_")+".json"),"r",encoding="utf-8") as handle:return json.load(handle)
def _write_json(data_dir,name,value):
    path=os.path.join(data_dir,name)
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path,"w",encoding="utf-8") as handle:json.dump(value,handle,indent=2)
def build(version,data_dir,legacy=True):
    fixture=load(version)
    con=db_driver.connect(common_db.db_path())
    try:
        for sql in fixture["schema"]:con.execute(sql)
        con.executemany("INSERT INTO SchemaMigrations(version,applied_at) VALUES(?,'2026-12-01T00:00:00+00:00')",[(step,) for step in fixture["migrations"]])
        con.execute(f"PRAGMA user_version={int(fixture['user_version'])}")
        now="2026-12-01T00:00:00+00:00"
        notes=[("Modern",MODERN_NOTE)]
        if legacy:notes+=[("Legacy commands",LEGACY_NOTE),("Qt export",QT_NOTE)]
        con.executemany("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES(?,'','',?,?,?)",[(name,content,now,now) for name,content in notes])
        con.execute("INSERT INTO Reports(uid,title,status,meta,branding,options,created_at,updated_at) VALUES('r1','Report','draft','{}','{}','{}',?,?)",(now,now))
        con.execute("INSERT INTO ReportSections(report_id,uid,kind,title,content,position) VALUES(1,'s1','custom','Scope','<p>x</p>',0)")
        con.execute("INSERT INTO Playbooks(name,created_at,updated_at) VALUES('Chain',?,?)",(now,now))
        con.execute("INSERT INTO CommandsNotes(note_name,category,sub_category,command,created_at,updated_at) VALUES('Scan','Recon','Ports','nmap {IP}',?,?)",(now,now))
        con.execute("INSERT INTO PlaybookSteps(playbook_id,command_id,command_src,position) VALUES(1,1,'CommandsNotes',0)")
        con.commit()
    finally:con.close()
    _write_json(data_dir,"profiles.json",[{"id":"default","name":"Default","created_at":"2026-01-01T00:00:00+00:00","active":True}])
    _write_json(data_dir,"settings.json",{"appearance":{"mode":"dark"}})
    if legacy:
        _write_json(data_dir,"Targes.json",OLD_TARGETS)
        _write_json(data_dir,"target_values.json",OLD_VALUES)
    else:
        _write_json(data_dir,"Targets.json",[])
        _write_json(data_dir,"target_values.json",{})
    return fixture
def notes(con):return {row[0]:row[1] for row in con.execute("SELECT note_name,content FROM Notes")}
