// Title-bar live-target badge: picks the live target, masks secret-looking values, escapes names.
const B=require("../../UI/js/components/live-target-badge.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
check("picks the live target",B.liveBadgePick([{id:"a",status:"Not Used"},{id:"b",status:"live"}]).id==="b")
check("status match is case-insensitive",B.liveBadgePick([{id:"c",status:"LIVE"}]).id==="c")
check("no live target means null",B.liveBadgePick([{id:"a",status:"not_used"}])===null&&B.liveBadgePick([])===null&&B.liveBadgePick(null)===null)
for(const k of ["Password","api_key","NTLM_Hash","Session_Cookie","Token","Private_Key","OTP"])check("secret key masked: "+k,B.liveBadgeIsSecret(k))
for(const k of ["IPv4","Domain","URL","Port","Username","Wordlist"])check("normal key shown: "+k,!B.liveBadgeIsSecret(k))
check("names are escaped",B.liveBadgeEsc('<img src=x onerror="a()">')==="&lt;img src=x onerror=&quot;a()&quot;&gt;")
// Search in the details card: keys and plain values match, secret values never do (only their key name).
const V=[["IPv4","10.0.0.5"],["Domain","acme.local"],["Password","Summer2026!"],["Username","bob"]]
check("filter: empty query keeps all, with original indexes",JSON.stringify(B.liveBadgeFilter(V,"").map(x=>x.i))==="[0,1,2,3]")
check("filter: matches a key",B.liveBadgeFilter(V,"ipv").map(x=>x.pair[0]).join()==="IPv4")
check("filter: matches a plain value, case-insensitive",B.liveBadgeFilter(V,"ACME").map(x=>x.pair[0]).join()==="Domain")
check("filter: secret value is not searchable",B.liveBadgeFilter(V,"summer").length===0)
check("filter: secret key name is searchable",B.liveBadgeFilter(V,"pass").map(x=>x.i).join()==="2")
check("filter: keeps the original index for copy/reveal",B.liveBadgeFilter(V,"bob")[0].i===3)
// Native tooltip: GTK leaves it over the open card, so the badge has no title while the card is open.
{
const attrs={},cls=new Set(["hidden"])
const btn={dataset:{},title:"",getAttribute:(k)=>k==="title"?btn.title:attrs[k],setAttribute:(k,v)=>{if(k==="title")btn.title=v;else attrs[k]=v},removeAttribute:(k)=>{if(k==="title")btn.title="";else delete attrs[k]},classList:{toggle:(c,on)=>on?cls.add(c):cls.delete(c)}}
const name={textContent:""}
global.document={getElementById:(id)=>id==="titlebarLive"?btn:id==="titlebarLiveName"?name:null,removeEventListener(){}}
B.liveBadge.target={name:"web01"};B.liveBadge.profile="ACME"
B.liveBadgeRender()
check("closed badge has its tooltip",btn.title==="Live: web01 (workspace ACME) - click for details")
attrs["aria-expanded"]="true";btn.removeAttribute("title")
B.liveBadge.target={name:"web02"}
B.liveBadgeRender()
check("refresh while the card is open does not bring the tooltip back",btn.title===""&&name.textContent==="web02")
B.liveBadgeClose()
check("closing the card restores the current tooltip",btn.title==="Live: web02 (workspace ACME) - click for details"&&attrs["aria-expanded"]==="false")
check("kind labels",B.liveBadgeKindLabel("web_application")==="Web application"&&B.liveBadgeKindLabel("HOST")==="Host"&&B.liveBadgeKindLabel("")==="")
check("ambiguous elements keep their written name and count",JSON.stringify(B.liveBadgeAmbiguous({ipv4:3,domain:1,ports:2},["IPv4","Ports"],[]))==='[{"name":"IPv4","count":3},{"name":"Ports","count":2}]')
check("ambiguous name falls back to the value key, then the lower name",JSON.stringify(B.liveBadgeAmbiguous({url:2,tenant:4},[],[["URL","https://a"]]))==='[{"name":"URL","count":2},{"name":"tenant","count":4}]')
check("no choices means nothing to choose",B.liveBadgeAmbiguous(null,[],[]).length===0&&B.liveBadgeAmbiguous({ipv4:1},["IPv4"],[]).length===0)
check("a row with several values shows the count",B.liveBadgeRowHtml("IPv4","10.0.0.5",0,3).includes('<span class="pf-val-live-count">3 values</span>')&&!B.liveBadgeRowHtml("IPv4","10.0.0.5",0,1).includes("pf-val-live-count"))
check("kind icons with a fallback",B.liveBadgeKindIcon("host")==="server"&&B.liveBadgeKindIcon("WEB_APPLICATION")==="app-window"&&B.liveBadgeKindIcon("weird")==="target")
const NOW=Date.parse("2026-12-02T12:00:00+00:00")
check("ago: minutes, hours, days and bad input",B.liveBadgeAgo("2026-12-02T11:59:40+00:00",NOW)==="just now"&&B.liveBadgeAgo("2026-12-02T11:15:00+00:00",NOW)==="45m ago"&&B.liveBadgeAgo("2026-12-02T07:00:00+00:00",NOW)==="5h ago"&&B.liveBadgeAgo("2026-11-29T12:00:00+00:00",NOW)==="3d ago"&&B.liveBadgeAgo("",NOW)===""&&B.liveBadgeAgo("nonsense",NOW)==="")
const FACTS=B.liveBadgeFacts({values:{IPv4:"10.0.0.5",Domain:"acme.local"},profile:{ports:[{status:"open"},{status:"closed"},{status:"open"}],records:{}},last_used_at:"2026-12-02T11:00:00+00:00"},NOW)
check("facts: address, domain, open ports, last used",JSON.stringify(FACTS.map((fact)=>[fact.label,fact.value,fact.empty]))==='[["Address","10.0.0.5",false],["Domain","acme.local",false],["Open ports","2 of 3",false],["Last used","1h ago",false]]')
const BARE=B.liveBadgeFacts({values:{},profile:{}},NOW)
check("facts: an empty profile says None yet and never shows a secret",BARE.length===4&&BARE.every((fact)=>fact.empty&&fact.value==="None yet"))
check("facts: at most four, hosts shown when there are some",B.liveBadgeFacts({values:{IPv6:"fe80::1"},profile:{ports:[],records:{hosts:[{},{}]}}},NOW).map((fact)=>fact.label).join()==="Address,Domain,Open ports,Hosts")
check("env: export lines, quotes escaped, secrets left out",B.liveBadgeEnv([["IPv4","10.0.0.5"],["Password","Summer2026!"],["Share name","it's"],["API_Key","abc"]])===["export IPV4='10.0.0.5'","export SHARE_NAME='it'"+String.fromCharCode(92)+"''s'"].join(String.fromCharCode(10)))
check("env: names are safe shell names",B.liveBadgeEnvName("dc-ip")==="DC_IP"&&B.liveBadgeEnvName("9lives")==="_9LIVES"&&B.liveBadgeEnvName("{}")==="")
check("env: nothing to copy gives an empty text",B.liveBadgeEnv([["Password","x"]])===""&&B.liveBadgeEnv(null)==="")
check("notice text: one element, several, none",B.liveBadgeNoticeText([{name:"Password",count:2}])==="{Password} has 2 values"&&B.liveBadgeNoticeText([{name:"a",count:2},{name:"b",count:3}])==="2 elements have several values"&&B.liveBadgeNoticeText([])==="")
check("a secret row is masked and has a reveal button, a plain row has none",B.liveBadgeRowHtml("Password","Summer2026!",0,0).includes("masked")&&!B.liveBadgeRowHtml("Password","Summer2026!",0,0).includes("Summer2026!")&&B.liveBadgeRowHtml("Password","x",0,0).includes('data-act="reveal"')&&!B.liveBadgeRowHtml("IPv4","10.0.0.5",0,0).includes('data-act="reveal"'))
check("rows carry no native title",!/ title=/.test(B.liveBadgeRowHtml("IPv4","10.0.0.5",0,3)))
B.liveBadge.target=null
B.liveBadgeRender()
check("no live profile: the pill stays, idle, with its own text",!cls.has("hidden")&&cls.has("is-idle")&&name.textContent==="No live profile"&&btn.dataset.tip==="No profile is live - click to choose one")
B.liveBadge.target={name:"web03"}
B.liveBadgeRender()
check("live again: the idle look goes",!cls.has("is-idle")&&name.textContent==="web03")
const src=require("fs").readFileSync(require("path").join(__dirname,"..","..","UI","js","components","live-target-badge.js"),"utf8")
check("opening the card drops the title",/setAttribute\("aria-expanded","true"\)\nbtn\.removeAttribute\("title"\)/.test(src))
delete global.document
}
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
