const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const V=require(path.join(ROOT,"UI","js","components","profile-values.js"))
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
const fixturePath=path.join(ROOT,"tests","fixtures","profile_value_cases.json")
if(fs.existsSync(fixturePath)){
const raw=JSON.parse(fs.readFileSync(fixturePath,"utf8"))
const cases=Array.isArray(raw)?raw:(raw.cases||[])
check("fixture: has cases",cases.length>0)
cases.forEach((item,index)=>{
const result=V.normalize(item.type,item.input,item.field||item)
const label="fixture "+index+" "+item.type+" "+JSON.stringify(item.input)
check(label+" ok",result.ok===!!item.ok,{got:result,want:item})
if(item.ok&&item.value!==undefined&&item.value!==null)eq(label+" value",result.value,item.value)
if(!item.ok)check(label+" has a reason",!!result.error,result)
})
}else console.log("  note  tests/fixtures/profile_value_cases.json not found, own cases only")
const own=[
["ipv4_list","10.0.0.1",true,"10.0.0.1"],["ipv4_list"," 10.0.0.1 ",true,"10.0.0.1"],["ipv4_list","010.0.0.1",false],["ipv4_list","1.2.3",false],["ipv4_list","256.1.1.1",false],["ipv4_list","1..2.3",false],["ipv4_list","0.0.0.0",true,"0.0.0.0"],["ipv4_list","2001:db8::1",false],
["ipv6_list","2001:DB8::1",true,"2001:db8::1"],["ipv6_list","2001:0db8:0000:0000:0000:0000:0000:0001",true,"2001:db8::1"],["ipv6_list","::",true,"::"],["ipv6_list","::1",true,"::1"],["ipv6_list","1::",true,"1::"],["ipv6_list","2001:db8:0:0:1:0:0:1",true,"2001:db8::1:0:0:1"],["ipv6_list","2001:db8:0:1:1:1:1:1",true,"2001:db8:0:1:1:1:1:1"],["ipv6_list","::ffff:1.2.3.4",true,"::ffff:1.2.3.4"],["ipv6_list","::1.2.3.4",true,"::102:304"],["ipv6_list","64:ff9b::1.2.3.4",true,"64:ff9b::102:304"],["ipv6_list","1:2:3:4:5:6:7::",true,"1:2:3:4:5:6:7:0"],["ipv6_list","::2:3:4:5:6:7:8",true,"0:2:3:4:5:6:7:8"],["ipv6_list","1:0:0:2:0:0:0:3",true,"1:0:0:2::3"],["ipv6_list","::ffff:0102:0304",true,"::ffff:1.2.3.4"],["ipv6_list","1:2:3:4:5:6:1.2.3.4",true,"1:2:3:4:5:6:102:304"],["ipv6_list","fe80::1%eth0",false],["ipv6_list","2001:db8::zz",false],["ipv6_list","1::2::3",false],["ipv6_list","12345::",false],["ipv6_list","1:2:3:4::5:6:7:8",false],
["ip_list","10.0.0.9",true,"10.0.0.9"],["ip_list","FE80::A",true,"fe80::a"],
["cidr_list","10.0.5.7/24",true,"10.0.5.0/24"],["cidr_list","10.0.5.0/24",true,"10.0.5.0/24"],["cidr_list","2001:DB8::1/64",true,"2001:db8::/64"],["cidr_list","10.0.0.0/255.255.255.0",true,"10.0.0.0/24"],["cidr_list","10.0.0.0/0.0.0.255",true,"10.0.0.0/24"],["cidr_list","10.0.0.0/33",false],["cidr_list","::/0",true,"::/0"],["cidr_list","10.0.0.0/024",true,"10.0.0.0/24"],["cidr_list","10.0.0.1",false],["cidr_list","fd00::/129",false],["cidr_list","1.2.3.4/32",true,"1.2.3.4/32"],
["hostname_list","DC01.",true,"dc01"],["hostname_list","web_01.corp.local",true,"web_01.corp.local"],["hostname_list","bad host",false],["hostname_list","a".repeat(64)+".x",false],
["domain_list","Acme.Example",true,"acme.example"],["domain_list","*.acme.test",true,"*.acme.test"],["domain_list","dc01",false],["domain_list","a.*.test",false],["domain_list","bücher.example",true,"xn--bcher-kva.example"],
["url_list","HTTPS://Example.COM:8443/Path?q=1",true,"https://example.com:8443/Path?q=1"],["url_list","example.com",false],["url_list","javascript://x",false],["url_list","https://",false],["url_list","https://a b.test",false],["url","ldaps://DC01.corp.local",true,"ldaps://dc01.corp.local"],
["email_list","A.B@ACME.Example",true,"A.B@acme.example"],["email_list","no-at-sign",false],["email_list","a@b",false],
["phone_list","+1  (555) 123-4567 x12",true,"+1 (555) 123-4567 x12"],["phone_list","12",false],["phone_list","call me",false],
["mac_list","AA-BB-CC-DD-EE-FF",true,"aa:bb:cc:dd:ee:ff"],["mac_list","aabb.ccdd.eeff",true,"aa:bb:cc:dd:ee:ff"],["mac_list","aa:bb-cc:dd:ee:ff",false],
["date","2024-02-29",true,"2024-02-29"],["date","2026-02-29",false],["date","2026-13-01",false],["date","02/03/2026",false],
["number","+12",false],["number","-0",true,0],["number","007",true,7],["number","-1",false],["number","1.5",false],["number",42,true,42],
["text","  a\nb  ",true,"a b"],["text","   ",false],["textarea","line one\nline two  \n",true,"line one\nline two"],
["list","  Acme Trading ",true,"Acme Trading"],["list","",false]
]
own.forEach(([type,input,good,value])=>{
const result=V.normalize(type,input)
check("own "+type+" "+JSON.stringify(input)+" ok",result.ok===good,result)
if(good)eq("own "+type+" "+JSON.stringify(input)+" value",result.value,value)
else check("own "+type+" "+JSON.stringify(input)+" reason",!!result.error,result)
})
eq("ipv4 error names the part",V.normalize("ipv4_list","10.300.0.1").error,"300 is above 255 in the second part")
eq("ipv4 error for an IPv6 value",V.normalize("ipv4_list","2001:db8::1").error,"This is an IPv6 address, the field takes IPv4")
eq("cidr warns about host bits",V.normalize("cidr_list","10.0.5.7/24").warning,"Host bits cleared, saved as 10.0.5.0/24")
eq("cidr refuses a bare address with a hint",V.normalize("cidr_list","10.0.0.1").error,"This is a single address, use the address field")
check("cidr v4 only field refuses v6",!V.normalize("cidr_list","fd00::/64",{version:4}).ok)
check("cidr v6 only field refuses v4",!V.normalize("cidr_list","10.0.0.0/8",{version:6}).ok)
eq("prefix range message",V.normalize("cidr_list","10.0.0.0/40").error,"Prefix must be 0 to 32")
eq("select matches without case",V.normalize("select","high",{options:["Low","High"]}).value,"High")
check("select refuses an unknown option",!V.normalize("select","Huge",{options:["Low","High"]}).ok)
eq("multi select keeps option text and drops repeats",V.normalize("multi_select",["vpn","RDP","VPN"],{options:["VPN","RDP","SSH"]}).value,["VPN","RDP"])
check("record ref checks the known ids",!V.normalize("record_ref","r_0123456789ab",{record_ids:["r_aaaaaaaaaaaa"]}).ok&&V.normalize("record_ref","r_aaaaaaaaaaaa",{record_ids:new Set(["r_aaaaaaaaaaaa"])}).ok&&!V.normalize("record_ref","host-1").ok)
eq("text max from the field",V.normalize("text","abcdef",{max:5}).ok,false)
eq("list item max from the field",V.normalize("list","x".repeat(33),{max:32}).ok,false)
eq("number range from the field",[V.normalize("number","4096",{min:0,max:4095}).ok,V.normalize("number","4095",{min:0,max:4095}).ok],[false,true])
eq("format sha256 lowercases",V.normalize("text","AB".repeat(32),{format:"sha256"}).value,"ab".repeat(32))
eq("multi select item",V.normalize("multi_select","vpn",{options:["VPN","RDP"]}).value,"VPN")
eq("element values",[V.normalizeElement("port","8000-8010").value,V.normalizeElement("port","0").ok,V.normalizeElement("interface","tun0").value,V.normalizeElement("ipv4","10.0.0.1").value,V.normalizeElement("secret","\nhunter2\n").value,V.normalizeElement("path","/usr/share/wordlists/rockyou.txt").ok],["8000-8010",false,"tun0","10.0.0.1","hunter2",true])
eq("format asn",V.normalize("list","as13335",{format:"asn"}).value,"AS13335")
eq("format dns record",V.normalize("list","mx 10 mail.acme.test",{format:"dns_record"}).value,"MX 10 mail.acme.test")
check("format dns record refuses unknown types",!V.normalize("list","ZZ value",{format:"dns_record"}).ok)
check("format sha256 allows colons",V.normalize("text","AB:".repeat(31)+"AB",{format:"sha256"}).ok)
check("pattern from the field",!V.normalize("list","abc",{pattern:"^\\d+$"}).ok)
eq("dedupe: list casefold",V.dedupeKey("list","Acme"),"acme")
eq("dedupe: phone digits only",V.dedupeKey("phone_list","+1 (555) 123"),"1555123")
eq("dedupe: email lowercase",V.dedupeKey("email_list","A@b.test"),"a@b.test")
eq("dedupe: ipv6 canonical stays",V.dedupeKey("ipv6_list","2001:db8::1"),"2001:db8::1")
eq("split: typed lists on newline comma semicolon and spaces",V.splitBulk("ipv4_list","10.0.0.1, 10.0.0.2;10.0.0.3\n10.0.0.4 10.0.0.5"),["10.0.0.1","10.0.0.2","10.0.0.3","10.0.0.4","10.0.0.5"])
eq("split: plain list on newline only",V.splitBulk("list","Acme, Inc\nBeta; Ltd"),["Acme, Inc","Beta; Ltd"])
eq("split: phone keeps inner spaces",V.splitBulk("phone_list","+1 555 1234, +44 20 7946 0000"),["+1 555 1234","+44 20 7946 0000"])
eq("split: csv uses the first column",V.splitBulk("email_list","email,name\n\"a@x.test\",A\nb@x.test,B",{csv:true}),["email","a@x.test","b@x.test"])
const bulk=V.parseBulk("ipv4_list","10.0.0.1, 10.0.0.1;10.0.0.2 bad 10.0.0.3",[{value:"10.0.0.2"}])
eq("parse: valid",bulk.valid.map((item)=>item.value),["10.0.0.1","10.0.0.3"])
eq("parse: duplicates with reason",bulk.duplicates.map((item)=>[item.value,item.reason]),[["10.0.0.1","input"],["10.0.0.2","field"]])
eq("parse: invalid with line",bulk.invalid.map((item)=>[item.line,item.input]),[[4,"bad"]])
eq("parse: total",bulk.total,5)
eq("parse: csv header skipped when it does not validate",V.parseBulk("email_list","email\na@x.test",[],null,{csv:true}).valid.map((item)=>item.value),["a@x.test"])
eq("parse: lowercase option",V.parseBulk("list","Acme\nACME",[],null,{lowercase:true}).valid.map((item)=>item.value),["acme"])
const capped=V.parseBulk("list","a\nb\nc",[{value:"x"}],{max_items:2})
eq("parse: item cap counts the field",[capped.valid.length,capped.invalid.length],[1,2])
const many=[]
for(let index=0;index<1000;index++)many.push("10.0."+Math.floor(index/250)+"."+(index%250+1))
const thousand=V.parseBulk("ipv4_list",many.join("\n"),[])
eq("parse: 1000 addresses",[thousand.valid.length,thousand.invalid.length,thousand.duplicates.length],[1000,0,0])
eq("entry shape",Object.keys(V.newEntry("10.0.0.1","nmap")).sort(),["added_at","id","import_id","last_seen_at","note","seen_by","source","value"])
check("entry id format",/^v_[0-9a-f]{12}$/.test(V.newEntry("x").id))
check("ids are random",V.newId("r")!==V.newId("r"))
check("iso time is UTC with offset",/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$/.test(V.nowIso()))
const touched=V.touchEntry({id:"v_1",value:"a",source:"nmap",seen_by:["nmap"]},"b","manual")
eq("touch keeps id and records the new source",[touched.id,touched.value,touched.source,touched.seen_by],["v_1","b","manual",["manual","nmap"]])
eq("source labels",[V.sourceInfo({source:"manual"}).cls,V.sourceInfo({source:"nmap"}).label,V.sourceInfo({source:"osint"}).cls,V.sourceInfo({source:"import"}).cls,V.sourceInfo({source:"chain"}).label,V.sourceInfo({source:"nmap",seen_by:["masscan","nmap"]}).label],["pf-src-manual","nmap","pf-src-osint","pf-src-import","Command","2 sources"])
check("imported flag",V.isImported({source:"nmap",seen_by:["nmap"]})&&!V.isImported({source:"manual"})&&!V.isImported({source:"nmap",seen_by:["manual","nmap"]}))
eq("chip tags",[V.chipTag("ipv4_list","10.0.0.1"),V.chipTag("ip_list","::1"),V.chipTag("cidr_list","10.0.5.0/24"),V.chipTag("cidr_list","10.10.0.0/16"),V.chipTag("cidr_list","fd00::/64")],["v4","v6","/24 . 254 hosts","/16 . 65 534 hosts","/64"])
eq("count format",[V.formatCount(1004),V.formatCount(999),V.plural(1,"value"),V.plural(1248,"value")],["1 004","999","1 value","1 248 values"])
eq("escape",V.escape("<a href=\"x\">&'"),"&lt;a href=&quot;x&quot;&gt;&amp;&#39;")
const big=[]
for(let index=0;index<2600;index++)big.push("host"+index+".acme.test")
let progressCalls=0
V.parseBulkAsync("domain_list",big.join("\n"),[],null,{},()=>{progressCalls++}).then((result)=>{
eq("async: big input parses in slices",[result.valid.length,result.total],[2600,2600])
check("async: progress reported per slice",progressCalls>=5,progressCalls)
const source=fs.readFileSync(path.join(ROOT,"UI","js","components","profile-values.js"),"utf8")
check("style: no blank lines",!/\n\s*\n/.test(source))
check("style: no em or en dash",!/[–—]/.test(source))
check("style: no line comments",!/^\s*\/\//m.test(source))
eq("bulk entries carry their import id",V.newEntry("10.0.0.1","list_import",{import_id:"i_0123456789ab"}).import_id,"i_0123456789ab")
check("bulk add stamps one import id and reports it to the editor",/onAdd:\(values,source\)=>\{const from=source\|\|settings\.source\|\|"manual",importId=newId\("i"\),added=values\.map\(\(value\)=>newEntry\(value,from,\{import_id:importId\}\)\);commit\(list\.concat\(added\),\{added,bulk:\{id:importId/.test(fs.readFileSync(path.join(ROOT,"UI","js","components","profile-values.js"),"utf8")))
check("a new import id matches the server pattern",/^i_[0-9a-f]{12}$/.test(V.newId("i")))
console.log((failed?"FAIL":"PASS")+" profile_values: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
