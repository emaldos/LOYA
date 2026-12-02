import json,os,re,unittest
from unittest import mock
from _run_schedule_fixture import NOW,SECRET,ScheduleCase
from Cores.Services import run_scheduler as scheduler
from Cores.Services import run_schedules as schedules
from Cores.Services import terminal_service as terminal
from Cores.Services import targets_service as targets
def nmap_xml(ports):
    rows="".join('<port protocol="tcp" portid="%d"><state state="open" reason="syn-ack"/><service name="%s" product="%s" version="%s"/></port>'%(port,name,product,version) for port,name,product,version in ports)
    return '<?xml version="1.0"?><nmaprun scanner="nmap" args="nmap -sV -oX out.xml 192.0.2.10" start="1764756000" version="7.95"><scaninfo type="syn" protocol="tcp" numservices="1000" services="1-1000"/><host><status state="up" reason="echo-reply"/><address addr="192.0.2.10" addrtype="ipv4"/><ports>'+rows+'</ports></host><runstats><finished time="1764756060"/><hosts up="1" down="0" total="1"/></runstats></nmaprun>'
FIRST=nmap_xml([(22,"ssh","OpenSSH","8.9"),(443,"https","nginx","1.24")])
SECOND=nmap_xml([(22,"ssh","OpenSSH","9.6"),(80,"http","nginx","1.24")])
class RescanTests(ScheduleCase):
    def test_import_and_diff(self):
        first=scheduler.import_rescan(self.workspace,self.web,FIRST,"Nightly scan")
        self.assertEqual((first["new"],first["closed"],first["changed"]),(2,0,0))
        self.assertEqual(first["format"],"nmap_xml")
        second=scheduler.import_rescan(self.workspace,self.web,SECOND,"Nightly scan")
        self.assertEqual((second["new"],second["closed"],second["changed"]),(1,1,1))
        self.assertIn("+ 192.0.2.10 80/tcp http nginx 1.24",second["lines"])
        self.assertIn("- 192.0.2.10 443/tcp https nginx 1.24",second["lines"])
        self.assertTrue(any(line.startswith("~ 192.0.2.10 22/tcp") and line.endswith("ssh OpenSSH 9.6") for line in second["lines"]))
        row=targets.Store(self.workspace).get_target(self.web)
        stale=[entry for entry in row["profile"]["ports"] if entry.get("stale")]
        self.assertEqual([entry["port"] for entry in stale],[443])
        imports=row["profile"]["imports"]
        self.assertTrue(imports[-1]["label"].startswith("Scheduled: "))
    def test_port_diff_ignores_stale_and_closed(self):
        before=scheduler.port_map({"profile":{"ports":[{"port":22,"protocol":"tcp","status":"open","service":"ssh","host_address":"h"},{"port":23,"protocol":"tcp","status":"closed","host_address":"h"},{"port":25,"protocol":"tcp","status":"open","stale":True,"host_address":"h"}]}})
        self.assertEqual(list(before),[("h",22,"tcp")])
        self.assertEqual(scheduler.port_diff(before,before),{"new":0,"closed":0,"changed":0,"lines":[]})
    def test_scheduled_rescan_fills_the_output_file_and_imports_it(self):
        payload=self.payload(name="Rescan web",kind="rescan",command_id=self.scan,command_src="CommandsNotes",target_ids=[self.web],project_uid="")
        saved=self.approve(payload)
        scheduler.import_rescan(self.workspace,self.web,FIRST,"seed")
        row=schedules.raw(saved["id"])
        seen={}
        def start_batch(shell_id,items,max_concurrent=None,source="batch",project_uid=""):
            command=items[0]["command"]
            seen["command"]=command
            seen["stored"]=items[0]["stored_command"]
            seen["source"]=source
            path=re.search(r"-oX (\"[^\"]+\"|'[^']+'|\S+)",command).group(1).strip("\"'")
            seen["path"]=path
            with open(path,"w",encoding="utf-8") as handle:handle.write(SECOND)
            return {"job_keys":["bjob1"],"concurrency":1}
        with mock.patch.object(terminal,"start_batch",start_batch),mock.patch.object(terminal,"get_job",lambda key:{"state":"done","exit_code":0}):
            log_id=schedules.add_log(row["id"],schedules.iso(NOW),"running")
            result=scheduler.execute(row,NOW,log_id,False,NOW)
        self.assertEqual(result["state"],"done")
        self.assertEqual(seen["source"],"schedule")
        self.assertEqual(seen["stored"],"nmap -sV -oX {Output_File} {IPv4}")
        self.assertTrue(seen["command"].endswith("192.0.2.10"))
        self.assertFalse(os.path.exists(seen["path"]))
        self.assertFalse(os.path.exists(os.path.dirname(seen["path"])))
        entry=schedules.log(row["id"])[0]
        self.assertEqual(entry["state"],"done")
        self.assertEqual(entry["summary"]["diff"][0]["new"],1)
        self.assertIn("Ports: 1 new, 1 closed, 1 changed",entry["message"])
        notice=scheduler.notices()["notices"][0]
        self.assertIn("1 new, 1 closed, 1 changed",notice["message"])
        self.assertNotIn(SECRET,json.dumps(entry)+json.dumps(notice))
    def test_rescan_without_output_file_imports_stdout(self):
        from Cores import common_db
        from Cores.Services import commands_service as commands
        plain=commands._insert_cmd(common_db.db_path(),"Nmap stdout","Recon","Scan","nmap -sV -oX - {IPv4}","","")
        saved=self.approve(self.payload(name="Stdout scan",kind="rescan",command_id=plain,command_src="CommandsNotes",target_ids=[self.web]))
        row=schedules.raw(saved["id"])
        with mock.patch.object(terminal,"start_batch",lambda *arguments,**keywords:{"job_keys":["bjob2"]}),mock.patch.object(terminal,"get_job",lambda key:{"state":"done","exit_code":0}),mock.patch.object(terminal,"batch_output",lambda key,full=False:FIRST):
            result=scheduler.execute(row,NOW,schedules.add_log(row["id"],schedules.iso(NOW),"running"),False,NOW)
        self.assertEqual(result["state"],"done")
        self.assertEqual(result["results"][0]["diff"]["new"],2)
    def test_output_path_with_spaces_is_quoted_once(self):
        self.assertEqual(schedules.output_value("nmap -oX {Output_File} x","/tmp/a.xml"),"/tmp/a.xml")
        self.assertEqual(schedules.output_value('nmap -oX "{Output_File}" x',"/tmp/my scans/a.xml"),"/tmp/my scans/a.xml")
        quoted=schedules.output_value("nmap -oX {Output_File} x","/tmp/my scans/a.xml")
        self.assertIn(quoted,('"/tmp/my scans/a.xml"',"'/tmp/my scans/a.xml'"))
    def test_empty_output_fails_cleanly(self):
        saved=self.approve(self.payload(name="Empty",kind="rescan",command_id=self.scan,command_src="CommandsNotes",target_ids=[self.web]))
        row=schedules.raw(saved["id"])
        with mock.patch.object(terminal,"start_batch",lambda *arguments,**keywords:{"job_keys":["bjob3"]}),mock.patch.object(terminal,"get_job",lambda key:{"state":"failed","exit_code":1}),mock.patch.object(terminal,"batch_output",lambda key,full=False:""):
            result=scheduler.execute(row,NOW,schedules.add_log(row["id"],schedules.iso(NOW),"running"),False,NOW)
        self.assertEqual(result["state"],"failed")
        self.assertIn("no output",result["results"][0]["reason"])
if __name__=="__main__":unittest.main()
