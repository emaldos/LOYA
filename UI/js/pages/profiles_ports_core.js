const PP_BUILTIN_STATUSES=[{id:"open",label:"Open",builtin:true},{id:"filtered",label:"Filtered",builtin:true},{id:"closed",label:"Closed",builtin:true},{id:"unknown",label:"Unknown",builtin:true},{id:"open|filtered",label:"Open or filtered",builtin:true},{id:"closed|filtered",label:"Closed or filtered",builtin:true}]
const PP_PROTOCOLS=["tcp","udp","sctp"]
const PP_GROUPS=[{id:"web",label:"Web"},{id:"mail",label:"Mail"},{id:"remote",label:"Remote access"},{id:"directory",label:"Directory"},{id:"database",label:"Database"},{id:"file",label:"File sharing"},{id:"infra",label:"Infrastructure"},{id:"other",label:"Other"},{id:"mine",label:"Mine"}]
const PP_GROUP_SERVICES={web:/^(http|https|http-alt|https-alt|http-proxy|squid-http|quic|kibana|weblogic|webmin|http-rpc-epmap|rabbitmq-mgmt|elasticsearch)$/,mail:/^(smtp|smtps|submission|pop3|pop3s|imap|imaps|nntp)$/,remote:/^(ssh|telnet|ms-wbt-server|vnc|wsman|wsmans|winrm|pptp|openvpn|isakmp|ipsec-nat-t|socks|x11|rdp|citrix)/,directory:/^(ldap|ldaps|kerberos|kpasswd|globalcatldap|globalcatldapssl|msrpc|netbios-ns|netbios-dgm|netbios-ssn|microsoft-ds)$/,database:/^(mysql|ms-sql-s|ms-sql-m|oracle|postgresql|mongodb|redis|cassandra|memcache|etcd|elasticsearch-transport)$/,file:/^(ftp|ftp-data|tftp|nfs|rsync|afp|svn|smb)$/,infra:/^(domain|dhcps|dhcpc|ntp|snmp|snmptrap|bgp|syslog|printer|ipp|jetdirect|ipmi|rpcbind|mdns|upnp|sip|sips|rtsp|mqtt|amqp|kafka|epmd|docker|docker-tls|kubernetes-api|vmware-auth|irc)$/}
const PP_CUSTOM_SLOTS=6
function ppText(value){return value===undefined||value===null?"":String(value)}
function ppKey(port,protocol,hostId){return ppText(hostId)+"|"+Number(port)+"/"+ppText(protocol||"tcp").toLowerCase()}
function ppLabel(port){return port.port+"/"+(port.protocol||"tcp")}
function ppStatuses(list){
const seen=new Set(),out=[]
PP_BUILTIN_STATUSES.forEach((status)=>{seen.add(status.id);out.push(Object.assign({},status,(list||[]).find((item)=>item.id===status.id)||{},{builtin:true}))})
;(list||[]).forEach((status)=>{if(!status||seen.has(status.id))return;seen.add(status.id);out.push({id:status.id,label:status.label||status.id,builtin:false,in_use:!!status.in_use})})
return out
}
function ppStatusLabel(statuses,id){const found=(statuses||[]).find((status)=>status.id===id);return found?found.label:ppText(id)||"Unknown"}
function ppStatusClass(statuses,id){
const known=["open","filtered","closed","unknown"]
if(known.indexOf(id)>=0)return "pf-status-"+id
if(id==="open|filtered")return "pf-status-filtered"
if(id==="closed|filtered")return "pf-status-closed"
const custom=(statuses||[]).filter((status)=>!status.builtin)
const position=custom.findIndex((status)=>status.id===id)
return position<0?"pf-status-unknown":"pf-status-slot"+(position%PP_CUSTOM_SLOTS)
}
function ppStatusIdFrom(label){return ppText(label).toLowerCase().trim().replace(/\s+/g,"_").replace(/[^a-z0-9_|-]/g,"").slice(0,24)}
function ppStatusIdValid(id){return /^[a-z0-9_|-]{1,24}$/.test(ppText(id))}
function ppGroupOf(item){
if(item&&item.builtin===false)return "mine"
const service=ppText(item&&item.service).toLowerCase()
for(const group of Object.keys(PP_GROUP_SERVICES))if(PP_GROUP_SERVICES[group].test(service))return group
return "other"
}
function ppValidatePort(value){const text=ppText(value).trim();if(!/^\d{1,5}$/.test(text)||Number(text)>65535)return "Port must be 0 to 65535";return ""}
function ppParseQuick(value){
const items=[],invalid=[]
let rangeSize=0
const parts=ppText(value).split(/[,;\r\n]+/).map((part)=>part.trim()).filter(Boolean)
const one=(token,service)=>{
const match=/^(\d{1,5})(?:-(\d{1,5}))?(?:\/(tcp|udp|sctp))?$/i.exec(token)
if(!match)return false
const start=Number(match[1]),end=match[2]===undefined?start:Number(match[2]),protocol=(match[3]||"tcp").toLowerCase()
if(start>65535||end>65535||end<start)return false
if(end>start)rangeSize+=end-start+1
for(let port=start;port<=end;port++)items.push({port,protocol,service:end===start?ppText(service):""})
return true
}
parts.forEach((part)=>{
const tokens=part.split(/\s+/)
if(tokens.length===1){if(!one(tokens[0],""))invalid.push(part);return}
if(tokens.length>=2&&/^\d/.test(tokens[0])&&!/^\d/.test(tokens[1])&&tokens.slice(1).every((token)=>!/^\d/.test(token))){if(!one(tokens[0],tokens.slice(1).join(" ")))invalid.push(part);return}
tokens.forEach((token)=>{if(!one(token,""))invalid.push(token)})
})
const seen=new Set(),unique=[]
items.forEach((item)=>{const key=ppKey(item.port,item.protocol,"");if(seen.has(key))return;seen.add(key);unique.push(item)})
return {items:unique,invalid,rangeSize}
}
function ppKnownMap(known){const map=new Map();(known||[]).forEach((item)=>{const key=ppKey(item.port,item.protocol,"");if(!map.has(key)||item.builtin===false)map.set(key,item)});return map}
function ppServiceFor(known,port,protocol){const item=ppKnownMap(known).get(ppKey(port,protocol,""));return item?item.service:""}
function ppFilterKnown(known,filters){
const settings=filters||{},query=ppText(settings.query).toLowerCase().trim()
return Array.from(ppKnownMap(known).values()).filter((item)=>{
if(settings.protocol&&settings.protocol!=="all"&&item.protocol!==settings.protocol)return false
if(settings.group&&ppGroupOf(item)!==settings.group)return false
if(!query)return true
return String(item.port).indexOf(query)===0||ppLabel(item).indexOf(query)===0||ppText(item.service).toLowerCase().indexOf(query)>=0
}).sort((a,b)=>a.port-b.port||ppText(a.protocol).localeCompare(ppText(b.protocol)))
}
function ppForHost(ports,hostId){return hostId===null||hostId===undefined?(ports||[]).slice():(ports||[]).filter((port)=>ppText(port.host_id)===ppText(hostId))}
function ppFilterPorts(ports,filters){
const settings=filters||{},query=ppText(settings.query).toLowerCase().trim()
return (ports||[]).filter((port)=>{
if(settings.status&&port.status!==settings.status)return false
if(settings.hostId!==undefined&&settings.hostId!==null&&settings.hostId!=="*"&&ppText(port.host_id)!==ppText(settings.hostId))return false
if(!query)return true
return ppLabel(port).indexOf(query)===0||[port.service,port.product,port.version,port.host_address].some((value)=>ppText(value).toLowerCase().indexOf(query)>=0)
})
}
function ppSortPorts(ports,key,direction){
const sign=direction==="desc"?-1:1
const value=(port)=>key==="service"?ppText(port.service).toLowerCase():key==="status"?ppText(port.status):key==="product"?(ppText(port.product)+" "+ppText(port.version)).toLowerCase():key==="host"?ppText(port.host_address||port.host_id):key==="source"?ppText(port.source):key==="seen"?ppText(port.last_seen_at):port.port
return (ports||[]).slice().sort((a,b)=>{const x=value(a),y=value(b);const primary=x<y?-1:x>y?1:0;return primary*sign||(a.port-b.port)||ppText(a.protocol).localeCompare(ppText(b.protocol))})
}
function ppCountByStatus(ports){const counts={};(ports||[]).forEach((port)=>{counts[port.status]=(counts[port.status]||0)+1});return counts}
function ppCopyList(ports){return Array.from(new Set((ports||[]).map((port)=>Number(port.port)))).sort((a,b)=>a-b).join(",")}
function ppNowIso(){return new Date().toISOString().replace(/\.\d{3}Z$/,"+00:00")}
function ppNewId(){return typeof LoyaProfileValues!=="undefined"?LoyaProfileValues.newId("p"):"p_"+Math.random().toString(16).slice(2,14).padEnd(12,"0")}
function ppNewPort(item,options){
const at=ppNowIso(),settings=options||{}
return {id:ppNewId(),port:Number(item.port),protocol:ppText(item.protocol||"tcp").toLowerCase(),service:ppText(item.service).slice(0,120),product:ppText(item.product).slice(0,120),version:ppText(item.version).slice(0,300),status:item.status||settings.status||"open",host_id:ppText(settings.hostId),host_address:ppText(settings.hostAddress),source:"manual",seen_by:["manual"],added_at:at,last_seen_at:at,status_changed_at:at,import_id:"",note:"",manual_fields:["service","status"]}
}
function ppMarkManual(port,fieldName){const fields=(port.manual_fields||[]).slice();if(fields.indexOf(fieldName)<0)fields.push(fieldName);port.manual_fields=fields;return port}
function ppSetStatus(port,status){if(port.status===status)return port;port.status=status;port.status_changed_at=ppNowIso();return ppMarkManual(port,"status")}
function ppApplySelection(ports,selection,options){
const settings=options||{},hostId=ppText(settings.hostId)
const list=(ports||[]).map((port)=>Object.assign({},port))
const byKey=new Map(list.map((port,index)=>[ppKey(port.port,port.protocol,port.host_id),index]))
let added=0,updated=0
;(selection||[]).forEach((item)=>{
const index=byKey.get(ppKey(item.port,item.protocol,hostId))
if(index===undefined){list.push(ppNewPort(item,{status:item.status,hostId,hostAddress:settings.hostAddress}));byKey.set(ppKey(item.port,item.protocol,hostId),list.length-1);added++;return}
const port=list[index]
let changed=false
if(item.status&&item.status!==port.status){ppSetStatus(port,item.status);changed=true}
if(item.service!==undefined&&ppText(item.service)!==ppText(port.service)&&ppText(item.service)){port.service=ppText(item.service).slice(0,120);ppMarkManual(port,"service");changed=true}
if(changed)updated++
})
return {ports:list,added,updated}
}
function ppSelectionCounts(ports,selection,hostId){
const existing=new Map((ports||[]).filter((port)=>ppText(port.host_id)===ppText(hostId)).map((port)=>[ppKey(port.port,port.protocol,""),port]))
let added=0,updated=0
;(selection||[]).forEach((item)=>{const port=existing.get(ppKey(item.port,item.protocol,""));if(!port)added++;else if((item.status&&item.status!==port.status)||(ppText(item.service)&&ppText(item.service)!==ppText(port.service)))updated++})
return {added,updated}
}
function ppValidateCustom(item,selection){
const problem=ppValidatePort(item.port)
if(problem)return problem
if(PP_PROTOCOLS.indexOf(ppText(item.protocol))<0)return "Choose TCP, UDP or SCTP"
if(!ppText(item.service).trim())return "Enter a service name"
if(ppText(item.service).length>120)return "A service name is at most 120 characters"
if((selection||[]).some((chosen)=>Number(chosen.port)===Number(item.port)&&chosen.protocol===item.protocol))return item.port+"/"+item.protocol+" is already selected"
return ""
}
if(typeof module!=="undefined"&&module.exports)module.exports={ppKey,ppLabel,ppStatuses,ppStatusLabel,ppStatusClass,ppStatusIdFrom,ppStatusIdValid,ppGroupOf,ppValidatePort,ppParseQuick,ppKnownMap,ppServiceFor,ppFilterKnown,ppForHost,ppFilterPorts,ppSortPorts,ppCountByStatus,ppCopyList,ppNewPort,ppMarkManual,ppSetStatus,ppApplySelection,ppSelectionCounts,ppValidateCustom,PP_BUILTIN_STATUSES,PP_GROUPS,PP_PROTOCOLS}
