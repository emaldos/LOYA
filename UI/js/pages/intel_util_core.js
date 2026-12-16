(()=>{
"use strict"
const textEncoder=new TextEncoder()
const strictUtf8Decoder=new TextDecoder("utf-8",{fatal:true})
const fileTimeEpochOffsetMilliseconds=11644473600000n
const maximumDateMilliseconds=8640000000000000
const encodeText=text=>textEncoder.encode(text)
const bytesToBinaryString=bytes=>{
let binaryString=""
for(let offset=0;offset<bytes.length;offset+=32768)binaryString+=String.fromCharCode(...bytes.subarray(offset,offset+32768))
return binaryString
}
const binaryStringToBytes=binaryString=>Uint8Array.from(binaryString,character=>character.charCodeAt(0))
const bytesToBase64=bytes=>btoa(bytesToBinaryString(bytes))
const base64ToBytes=input=>{
const cleaned=input.replace(/\s+/g,"")
if(!/^[A-Za-z0-9+/]*={0,2}$/.test(cleaned))throw new Error("This is not valid Base64. Allowed characters are A to Z, a to z, 0 to 9, + and / with optional = padding at the end.")
const unpadded=cleaned.replace(/=+$/,"")
if(unpadded.length%4===1)throw new Error("This is not valid Base64: the length is wrong, a character is probably missing or extra.")
try{
return binaryStringToBytes(atob(unpadded+"=".repeat((4-(unpadded.length%4))%4)))
}catch(error){
throw new Error("This is not valid Base64.")
}
}
const bytesToBase64Url=bytes=>bytesToBase64(bytes).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"")
const base64UrlToBytes=input=>{
const cleaned=input.replace(/\s+/g,"")
if(!/^[A-Za-z0-9_-]*={0,2}$/.test(cleaned))throw new Error("This is not valid Base64URL. Allowed characters are A to Z, a to z, 0 to 9, - and _.")
return base64ToBytes(cleaned.replace(/-/g,"+").replace(/_/g,"/"))
}
const bytesToHex=bytes=>Array.from(bytes,byte=>byte.toString(16).padStart(2,"0")).join("")
const hexToBytes=input=>{
const cleaned=input.replace(/0x|\\x/gi,"").replace(/[\s:,-]/g,"")
if(!/^[0-9a-f]*$/i.test(cleaned))throw new Error("This is not valid hex. Use the characters 0 to 9 and a to f, optionally separated by spaces or colons.")
if(cleaned.length%2!==0)throw new Error("Hex needs an even number of digits, two per byte.")
return Uint8Array.from(cleaned.match(/../g)||[],pair=>parseInt(pair,16))
}
const bytesToBinary=bytes=>Array.from(bytes,byte=>byte.toString(2).padStart(8,"0")).join(" ")
const binaryToBytes=input=>{
const cleaned=input.replace(/[\s,]/g,"")
if(!/^[01]*$/.test(cleaned))throw new Error("Binary may only contain 0 and 1, optionally separated by spaces.")
if(cleaned.length%8!==0)throw new Error("Binary needs groups of 8 bits per byte.")
return Uint8Array.from(cleaned.match(/.{8}/g)||[],group=>parseInt(group,2))
}
const bytesToText=bytes=>{
try{
return{text:strictUtf8Decoder.decode(bytes),notice:""}
}catch(error){
return{text:bytesToHex(bytes),notice:"The decoded bytes are not valid UTF-8 text, so they are shown as hex."}
}
}
const htmlEncodeMap={"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}
const codecNamedEntities={amp:"&",lt:"<",gt:">",quot:"\"",apos:"'",nbsp:"\u00a0",copy:"\u00a9",reg:"\u00ae",trade:"\u2122",hellip:"\u2026",laquo:"\u00ab",raquo:"\u00bb",lsquo:"\u2018",rsquo:"\u2019",ldquo:"\u201c",rdquo:"\u201d",euro:"\u20ac",pound:"\u00a3",yen:"\u00a5",cent:"\u00a2",sect:"\u00a7",deg:"\u00b0",plusmn:"\u00b1",times:"\u00d7",divide:"\u00f7",middot:"\u00b7",bull:"\u2022",para:"\u00b6",shy:"\u00ad"}
const encodeHtmlEntities=text=>text.replace(/[&<>"']/g,character=>htmlEncodeMap[character])
const decodeCodecHtmlEntities=text=>text.replace(/&(#x[0-9a-f]+|#[0-9]+|[a-z][a-z0-9]*);/gi,(match,entityBody)=>{
if(entityBody[0]==="#"){
const codePoint=entityBody[1]==="x"||entityBody[1]==="X"?parseInt(entityBody.slice(2),16):parseInt(entityBody.slice(1),10)
return codePoint>0&&codePoint<=0x10ffff&&!(codePoint>=0xd800&&codePoint<=0xdfff)?String.fromCodePoint(codePoint):match
}
return Object.hasOwn(codecNamedEntities,entityBody)?codecNamedEntities[entityBody]:match
})
const encodeUrl=text=>{
try{
return encodeURIComponent(text)
}catch(error){
throw new Error("The text contains an unpaired surrogate character and cannot be URL encoded.")
}
}
const decodeUrl=text=>{
try{
return decodeURIComponent(text)
}catch(error){
throw new Error("Malformed percent encoding: every % must be followed by two hex digits that form valid UTF-8.")
}
}
const codecs={
base64:{encode:text=>bytesToBase64(encodeText(text)),decode:text=>bytesToText(base64ToBytes(text))},
base64url:{encode:text=>bytesToBase64Url(encodeText(text)),decode:text=>bytesToText(base64UrlToBytes(text))},
url:{encode:encodeUrl,decode:text=>({text:decodeUrl(text),notice:""})},
html:{encode:encodeHtmlEntities,decode:text=>({text:decodeCodecHtmlEntities(text),notice:""})},
hex:{encode:text=>bytesToHex(encodeText(text)),decode:text=>bytesToText(hexToBytes(text))},
binary:{encode:text=>bytesToBinary(encodeText(text)),decode:text=>bytesToText(binaryToBytes(text))}
}
const runCodec=(format,direction,input)=>{
const codec=codecs[format]
if(!codec)throw new Error("Unknown format.")
return direction==="encode"?{text:codec.encode(input),notice:""}:codec.decode(input.trim())
}
const md5ShiftAmounts=[7,12,17,22,7,12,17,22,7,12,17,22,7,12,17,22,5,9,14,20,5,9,14,20,5,9,14,20,5,9,14,20,4,11,16,23,4,11,16,23,4,11,16,23,4,11,16,23,6,10,15,21,6,10,15,21,6,10,15,21,6,10,15,21]
const md5Constants=Array.from({length:64},(unused,index)=>Math.floor(Math.abs(Math.sin(index+1))*4294967296)>>>0)
const rotateLeft=(value,amount)=>(value<<amount)|(value>>>(32-amount))
const md5=bytes=>{
const messageLength=bytes.length
const paddedLength=(Math.floor((messageLength+8)/64)+1)*64
const padded=new Uint8Array(paddedLength)
padded.set(bytes)
padded[messageLength]=0x80
const paddedView=new DataView(padded.buffer)
paddedView.setUint32(paddedLength-8,(messageLength*8)>>>0,true)
paddedView.setUint32(paddedLength-4,Math.floor(messageLength/536870912),true)
let stateA=0x67452301
let stateB=0xefcdab89
let stateC=0x98badcfe
let stateD=0x10325476
const words=new Uint32Array(16)
for(let blockOffset=0;blockOffset<paddedLength;blockOffset+=64){
for(let wordIndex=0;wordIndex<16;wordIndex+=1)words[wordIndex]=paddedView.getUint32(blockOffset+wordIndex*4,true)
let roundA=stateA
let roundB=stateB
let roundC=stateC
let roundD=stateD
for(let step=0;step<64;step+=1){
let mixed
let wordIndex
if(step<16){
mixed=(roundB&roundC)|(~roundB&roundD)
wordIndex=step
}else if(step<32){
mixed=(roundD&roundB)|(~roundD&roundC)
wordIndex=(5*step+1)%16
}else if(step<48){
mixed=roundB^roundC^roundD
wordIndex=(3*step+5)%16
}else{
mixed=roundC^(roundB|~roundD)
wordIndex=(7*step)%16
}
mixed=(mixed+roundA+md5Constants[step]+words[wordIndex])>>>0
roundA=roundD
roundD=roundC
roundC=roundB
roundB=(roundB+rotateLeft(mixed,md5ShiftAmounts[step]))>>>0
}
stateA=(stateA+roundA)>>>0
stateB=(stateB+roundB)>>>0
stateC=(stateC+roundC)>>>0
stateD=(stateD+roundD)>>>0
}
const digest=new DataView(new ArrayBuffer(16))
;[stateA,stateB,stateC,stateD].forEach((state,index)=>digest.setUint32(index*4,state,true))
return bytesToHex(new Uint8Array(digest.buffer))
}
const shaAlgorithms=["SHA-1","SHA-256","SHA-384","SHA-512"]
const isSubtleCryptoAvailable=()=>Boolean(globalThis.crypto&&globalThis.crypto.subtle&&typeof globalThis.crypto.subtle.digest==="function")
const computeShaDigests=async bytes=>{
const digests=await Promise.all(shaAlgorithms.map(algorithm=>globalThis.crypto.subtle.digest(algorithm,bytes)))
return Object.fromEntries(shaAlgorithms.map((algorithm,index)=>[algorithm,bytesToHex(new Uint8Array(digests[index]))]))
}
const johnNote="No hashcat mode. Use John the Ripper with --format=crypt on a system that supports it."
const formatSignatures=[
{pattern:/^\$2[abxy]\$\d{2}\$[./A-Za-z0-9]{53}$/,name:"bcrypt",mode:3200},
{pattern:/^\$6\$(rounds=\d+\$)?[^$]+\$[./A-Za-z0-9]{86}$/,name:"sha512crypt ($6$, Linux shadow)",mode:1800},
{pattern:/^\$5\$(rounds=\d+\$)?[^$]+\$[./A-Za-z0-9]{43}$/,name:"sha256crypt ($5$)",mode:7400},
{pattern:/^\$1\$[^$]{0,8}\$[./A-Za-z0-9]{22}$/,name:"md5crypt ($1$, also Cisco IOS type 5)",mode:500},
{pattern:/^\$apr1\$[^$]{0,8}\$[./A-Za-z0-9]{22}$/,name:"Apache apr1 MD5 (htpasswd)",mode:1600},
{pattern:/^\$y\$[^$]+\$[^$]*\$[./A-Za-z0-9]+$/,name:"yescrypt ($y$, default in current Debian, Ubuntu, Kali and Fedora)",note:johnNote},
{pattern:/^\$gy\$/,name:"gost-yescrypt ($gy$)",note:johnNote},
{pattern:/^\$7\$/,name:"scrypt ($7$ crypt format)",note:johnNote},
{pattern:/^\$sha1\$\d+\$/,name:"sha1crypt (NetBSD $sha1$)",mode:15100},
{pattern:/^\$argon2(id|i|d)\$/,name:"Argon2",note:"Memory hard and slow to crack by design. Supported by John the Ripper and recent hashcat releases."},
{pattern:/^\$krb5tgs\$23\$/i,name:"Kerberos 5 TGS-REP etype 23 (RC4, Kerberoasting)",mode:13100},
{pattern:/^\$krb5tgs\$17\$/i,name:"Kerberos 5 TGS-REP etype 17 (AES128)",mode:19600},
{pattern:/^\$krb5tgs\$18\$/i,name:"Kerberos 5 TGS-REP etype 18 (AES256)",mode:19700},
{pattern:/^\$krb5asrep\$23\$/i,name:"Kerberos 5 AS-REP etype 23 (RC4, AS-REP roasting)",mode:18200},
{pattern:/^\$krb5asrep\$(17|18)\$/i,name:"Kerberos 5 AS-REP with AES",note:"Supported by recent hashcat releases and John the Ripper."},
{pattern:/^\$krb5pa\$23\$/i,name:"Kerberos 5 AS-REQ pre-auth etype 23",mode:7500},
{pattern:/^\$krb5pa\$17\$/i,name:"Kerberos 5 AS-REQ pre-auth etype 17 (AES128)",mode:19800},
{pattern:/^\$krb5pa\$18\$/i,name:"Kerberos 5 AS-REQ pre-auth etype 18 (AES256)",mode:19900},
{pattern:/^[^:\s]+::[^:]*:[0-9a-f]{16}:[0-9a-f]{32}:[0-9a-f]+$/i,name:"NetNTLMv2 (Responder or ntlmrelayx capture)",mode:5600},
{pattern:/^[^:\s]+::[^:]*:[0-9a-f]{48}:[0-9a-f]{48}:[0-9a-f]{16}$/i,name:"NetNTLMv1",mode:5500},
{pattern:/^\$DCC2\$\d+#[^#]+#[0-9a-f]{32}$/i,name:"Domain Cached Credentials 2 (DCC2, MS Cache v2)",mode:2100},
{pattern:/^[^:]*:\d+:[0-9a-f]{32}:[0-9a-f]{32}:::?$/i,name:"pwdump or secretsdump line (user:RID:LM:NT)",mode:1000,note:"Crack the fourth field, the NT hash, as NTLM. An LM field of aad3b435b51404eeaad3b435b51404ee means no LM hash is stored."},
{pattern:/^\$[PH]\$[./A-Za-z0-9]{31}$/,name:"phpass (WordPress, phpBB3, Joomla)",mode:400},
{pattern:/^\$S\$[./A-Za-z0-9]{52}$/,name:"Drupal 7",mode:7900},
{pattern:/^pbkdf2_sha256\$\d+\$/,name:"Django PBKDF2-SHA256",mode:10000},
{pattern:/^\{SSHA\}/i,name:"LDAP SSHA (salted SHA-1)",mode:111},
{pattern:/^\{SHA\}/i,name:"LDAP SHA-1 (Base64)",mode:101},
{pattern:/^\*[0-9a-f]{40}$/i,name:"MySQL 4.1 and later",mode:300},
{pattern:/^\$8\$/,name:"Cisco IOS type 8 (PBKDF2-SHA256)",mode:9200},
{pattern:/^\$9\$/,name:"Cisco IOS type 9 (scrypt)",mode:9300},
{pattern:/^\$ml\$/,name:"macOS 10.8 and later (PBKDF2-SHA512)",mode:7100},
{pattern:/^\$BLAKE2\$[0-9a-f]{128}$/i,name:"BLAKE2b-512",mode:600}
]
const hexCandidatesByLength={
8:[{name:"CRC32",mode:11500,note:"hashcat expects hash:salt, for example c762de4a:00000000."},{name:"Adler-32"}],
16:[{name:"MySQL 3.23 (old PASSWORD function)",mode:200},{name:"Half MD5",mode:5100}],
32:[{name:"MD5",mode:0},{name:"NTLM",mode:1000},{name:"MD4",mode:900},{name:"LM",mode:3000,note:"Usually uppercase in dumps."},{name:"Domain Cached Credentials (DCC, MS Cache)",mode:1100,note:"hashcat expects hash:username."}],
40:[{name:"SHA-1",mode:100},{name:"RIPEMD-160",mode:6000},{name:"MySQL 4.1 and later without the leading *",mode:300}],
56:[{name:"SHA-224",mode:1300},{name:"SHA3-224",mode:17300}],
64:[{name:"SHA-256",mode:1400},{name:"SHA3-256",mode:17400},{name:"Keccak-256",mode:17800},{name:"GOST R 34.11-2012 (Streebog) 256 bit",mode:11700},{name:"BLAKE2s-256"}],
96:[{name:"SHA-384",mode:10800},{name:"SHA3-384",mode:17500}],
128:[{name:"SHA-512",mode:1700},{name:"SHA3-512",mode:17600},{name:"Keccak-512",mode:18000},{name:"Whirlpool",mode:6100},{name:"BLAKE2b-512",mode:600,note:"hashcat expects a $BLAKE2$ prefix."}]
}
const saltedCandidatesByLength={
32:[{name:"md5($pass.$salt)",mode:10},{name:"md5($salt.$pass)",mode:20},{name:"Domain Cached Credentials (hash:username)",mode:1100}],
40:[{name:"sha1($pass.$salt)",mode:110},{name:"sha1($salt.$pass)",mode:120}],
64:[{name:"sha256($pass.$salt)",mode:1410},{name:"sha256($salt.$pass)",mode:1420}],
128:[{name:"sha512($pass.$salt)",mode:1710},{name:"sha512($salt.$pass)",mode:1720}]
}
const rawDigestNamesByLength={16:"MD5, NTLM or MD4",20:"SHA-1",28:"SHA-224",32:"SHA-256",48:"SHA-384",64:"SHA-512"}
const describeCharacterSet=text=>{
if(/^[0-9a-f]+$/.test(text))return"lowercase hex"
if(/^[0-9A-F]+$/.test(text))return"uppercase hex"
if(/^[0-9a-f]+$/i.test(text))return"mixed case hex"
if(/^[A-Za-z0-9+/]+={0,2}$/.test(text))return"Base64 characters"
if(/^[./A-Za-z0-9]+$/.test(text))return"crypt Base64 characters"
return"mixed characters"
}
const identifyHash=input=>{
const hash=input.trim()
if(!hash)return{summary:"",candidates:[]}
const summary="Length "+hash.length+" characters, "+describeCharacterSet(hash)+"."
const signatureMatches=formatSignatures.filter(signature=>signature.pattern.test(hash)).map(({name,mode,note})=>({name,mode,note}))
if(signatureMatches.length)return{summary,candidates:signatureMatches}
if(/^[0-9a-f]+$/i.test(hash)){
const candidates=hexCandidatesByLength[hash.length]||[]
if(candidates.length)return{summary,candidates}
return{summary,candidates:[],problem:"No common hash type has "+hash.length+" hex characters. Check that the whole hash was copied."}
}
const saltedMatch=hash.match(/^([0-9a-f]+):(.+)$/i)
if(saltedMatch&&saltedCandidatesByLength[saltedMatch[1].length])return{summary,candidates:saltedCandidatesByLength[saltedMatch[1].length].map(candidate=>({...candidate,note:"Salted format hash:salt. Many other salted variants exist, check where the hash came from."}))}
if(/^[A-Za-z0-9+/]+={0,2}$/.test(hash)&&hash.length%4===0){
const decodedLength=base64ToBytes(hash).length
if(rawDigestNamesByLength[decodedLength])return{summary,candidates:[{name:"Base64 encoded "+decodedLength+" byte digest ("+rawDigestNamesByLength[decodedLength]+")",note:"Decode it to hex with the Encode and Decode tool, then identify the hex value."}]}
}
if(hash.startsWith("$"))return{summary,candidates:[],problem:"Unknown $"+(hash.split("$")[1]||"")+"$ crypt format. Check the hashcat example hashes page for the prefix."}
return{summary,candidates:[],problem:"No known hash format matches. Remove extra spaces, quotes or user names around the hash and try again."}
}
const formatUtc=date=>date.toISOString().replace("T"," ").replace(/\.000Z$/,"Z").replace(/Z$/," UTC")
const formatLocal=date=>date.toLocaleString(undefined,{year:"numeric",month:"short",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false,timeZoneName:"short"})
const relativeTimeFormatter=new Intl.RelativeTimeFormat("en",{numeric:"auto"})
const relativeUnits=[["year",31536000],["month",2592000],["day",86400],["hour",3600],["minute",60],["second",1]]
const formatRelative=(milliseconds,nowMilliseconds)=>{
const differenceSeconds=(milliseconds-nowMilliseconds)/1000
if(Math.abs(differenceSeconds)<1)return"now"
const[unit,unitSeconds]=relativeUnits.find(([unused,seconds])=>Math.abs(differenceSeconds)>=seconds)||relativeUnits[relativeUnits.length-1]
return relativeTimeFormatter.format(Math.round(differenceSeconds/unitSeconds),unit)
}
const isRepresentableDate=milliseconds=>Number.isFinite(milliseconds)&&Math.abs(milliseconds)<=maximumDateMilliseconds
const decodeJwtSegment=(segment,segmentName)=>{
let text
try{
text=strictUtf8Decoder.decode(base64UrlToBytes(segment))
}catch(error){
throw new Error("The "+segmentName+" is not valid Base64URL encoded UTF-8.")
}
try{
return JSON.parse(text)
}catch(error){
throw new Error("The "+segmentName+" decodes to text that is not valid JSON.")
}
}
const jwtTimeClaims=[["exp","Expires (exp)"],["nbf","Not before (nbf)"],["iat","Issued at (iat)"],["auth_time","Authenticated (auth_time)"]]
const decodeJwt=(input,nowMilliseconds=Date.now())=>{
const token=input.trim().replace(/^Bearer\s+/i,"").replace(/\s+/g,"")
const parts=token.split(".")
if(parts.length===5)throw new Error("This token has five parts, so it is an encrypted JWE. Its payload cannot be read without the decryption key.")
if(parts.length!==3)throw new Error("A JWT has three parts separated by dots: header.payload.signature. This input has "+parts.length+".")
const header=decodeJwtSegment(parts[0],"header")
const payload=decodeJwtSegment(parts[1],"payload")
if(!header||typeof header!=="object"||Array.isArray(header))throw new Error("The header must be a JSON object.")
const rows=[["Algorithm",String(header.alg??"not set")],["Type",String(header.typ??"not set")]]
if(header.kid!==undefined)rows.push(["Key ID",String(header.kid)])
const warnings=[]
if(String(header.alg).toLowerCase()==="none")warnings.push("The algorithm is none: this token is unsigned and must never be accepted.")
const isObjectPayload=payload&&typeof payload==="object"&&!Array.isArray(payload)
let status="No exp claim, the token does not expire by itself."
let statusKind="warning"
if(isObjectPayload){
jwtTimeClaims.forEach(([claimName,label])=>{
if(payload[claimName]===undefined)return
const claimMilliseconds=Number(payload[claimName])*1000
if(typeof payload[claimName]!=="number"||!isRepresentableDate(claimMilliseconds)){
rows.push([label,"Invalid value "+JSON.stringify(payload[claimName])+", expected seconds since the Unix epoch"])
return
}
rows.push([label,formatUtc(new Date(claimMilliseconds))+" ("+formatRelative(claimMilliseconds,nowMilliseconds)+")"])
})
if(typeof payload.exp==="number"){
const isExpired=payload.exp*1000<=nowMilliseconds
status=isExpired?"Expired "+formatRelative(payload.exp*1000,nowMilliseconds)+".":"Not expired. Expires "+formatRelative(payload.exp*1000,nowMilliseconds)+"."
statusKind=isExpired?"error":"success"
}
if(typeof payload.nbf==="number"&&payload.nbf*1000>nowMilliseconds){
status+=" Not valid yet: nbf is "+formatRelative(payload.nbf*1000,nowMilliseconds)+"."
statusKind="error"
}
["iss","sub","aud"].forEach(claimName=>{
if(payload[claimName]!==undefined)rows.push([{iss:"Issuer (iss)",sub:"Subject (sub)",aud:"Audience (aud)"}[claimName],Array.isArray(payload[claimName])?payload[claimName].join(", "):String(payload[claimName])])
})
}else{
status="The payload is valid JSON but not an object, so there are no claims to check."
}
let signatureLength=0
try{
signatureLength=base64UrlToBytes(parts[2]).length
}catch(error){
warnings.push("The signature is not valid Base64URL.")
}
rows.push(["Signature",parts[2]?signatureLength+" bytes, NOT verified":"Empty, the token is unsigned"])
rows.push(["Status",status])
return{header,payload,rows,status,statusKind,warnings}
}
const parseIpv4=text=>{
const match=text.trim().match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/)
if(!match)return null
const octets=match.slice(1).map(Number)
if(octets.some(octet=>octet>255))return null
return octets.reduce((value,octet)=>value*256+octet,0)
}
const formatIpv4=value=>[24,16,8,0].map(shift=>(value>>>shift)&255).join(".")
const prefixToMask=prefix=>(prefix===0?0:(0xffffffff<<(32-prefix))>>>0)
const maskToPrefix=mask=>{
let prefix=0
while(prefix<32&&((mask>>>(31-prefix))&1)===1)prefix+=1
return prefixToMask(prefix)===mask?prefix:-1
}
const parseMask=text=>{
const cleaned=text.trim().replace(/^\//,"")
if(/^\d{1,2}$/.test(cleaned)){
const prefix=Number(cleaned)
if(prefix>32)throw new Error("The prefix length must be between 0 and 32.")
return{prefix,notice:""}
}
const mask=parseIpv4(cleaned)
if(mask===null)throw new Error("\""+text.trim()+"\" is not a valid netmask or prefix. Use 255.255.255.0 or 24.")
const prefix=maskToPrefix(mask)
if(prefix>=0)return{prefix,notice:""}
const wildcardPrefix=maskToPrefix((~mask)>>>0)
if(wildcardPrefix>=0)return{prefix:wildcardPrefix,notice:"This looks like a wildcard mask, so it was read as netmask "+formatIpv4(prefixToMask(wildcardPrefix))+"."}
throw new Error("The netmask "+text.trim()+" is not contiguous. A valid netmask is a run of 1 bits followed by 0 bits.")
}
const addressRanges=[
["255.255.255.255",32,"Limited broadcast"],
["0.0.0.0",8,"This network (RFC 1122), not routable"],
["10.0.0.0",8,"Private (RFC 1918)"],
["100.64.0.0",10,"Carrier grade NAT shared space (RFC 6598)"],
["127.0.0.0",8,"Loopback (RFC 1122)"],
["169.254.0.0",16,"Link local (RFC 3927)"],
["172.16.0.0",12,"Private (RFC 1918)"],
["192.0.0.0",24,"IETF protocol assignments (RFC 6890)"],
["192.0.2.0",24,"Documentation TEST-NET-1 (RFC 5737)"],
["192.168.0.0",16,"Private (RFC 1918)"],
["198.18.0.0",15,"Benchmarking (RFC 2544)"],
["198.51.100.0",24,"Documentation TEST-NET-2 (RFC 5737)"],
["203.0.113.0",24,"Documentation TEST-NET-3 (RFC 5737)"],
["224.0.0.0",4,"Multicast (RFC 5771)"],
["240.0.0.0",4,"Reserved for future use (RFC 1112)"]
].map(([network,prefix,label])=>({network:parseIpv4(network),mask:prefixToMask(prefix),label}))
const classifyIpv4=address=>(addressRanges.find(range=>((address&range.mask)>>>0)===range.network)||{label:"Public, globally routable"}).label
const parseSubnetInput=(addressText,maskText)=>{
const addressInput=addressText.trim()
const maskInput=maskText.trim()
if(!addressInput)throw new Error("Enter an IPv4 address such as 10.10.10.0/24.")
const pieces=addressInput.match(/^([^\s/]+)\s*(?:\/\s*(\S+)|\s+(\S+))?$/)
if(!pieces)throw new Error("Use CIDR notation such as 10.10.10.0/24, or an address followed by a netmask.")
const address=parseIpv4(pieces[1])
if(address===null)throw new Error("\""+pieces[1]+"\" is not a valid IPv4 address. Use four numbers from 0 to 255 separated by dots.")
const embeddedMask=pieces[2]||pieces[3]||""
if(embeddedMask&&maskInput)throw new Error("Give the prefix in one place only: either in the address field or in the netmask field.")
const maskSource=embeddedMask||maskInput
if(!maskSource)throw new Error("Add a prefix such as /24 or a netmask such as 255.255.255.0.")
return{address,...parseMask(maskSource)}
}
const calculateSubnet=(address,prefix)=>{
const mask=prefixToMask(prefix)
const wildcard=(~mask)>>>0
const network=(address&mask)>>>0
const broadcast=(network|wildcard)>>>0
const totalAddresses=2**(32-prefix)
let firstHost=network+1
let lastHost=broadcast-1
let usableHosts=totalAddresses-2
if(prefix===32){
firstHost=network
lastHost=network
usableHosts=1
}else if(prefix===31){
firstHost=network
lastHost=broadcast
usableHosts=2
}
return{address,prefix,mask,wildcard,network,broadcast,totalAddresses,firstHost,lastHost,usableHosts,addressType:classifyIpv4(address)}
}
const toBinaryOctets=value=>[24,16,8,0].map(shift=>((value>>>shift)&255).toString(2).padStart(8,"0")).join(".")
const describeSubnet=subnet=>{
const rows=[
["Address",formatIpv4(subnet.address)],
["CIDR",formatIpv4(subnet.network)+"/"+subnet.prefix],
["Network",formatIpv4(subnet.network)],
["Broadcast",subnet.prefix>=31?"None ("+(subnet.prefix===31?"point to point link, RFC 3021":"single host")+")":formatIpv4(subnet.broadcast)],
["First host",formatIpv4(subnet.firstHost)],
["Last host",formatIpv4(subnet.lastHost)],
["Usable hosts",subnet.usableHosts.toLocaleString("en-US")],
["Total addresses",subnet.totalAddresses.toLocaleString("en-US")],
["Netmask",formatIpv4(subnet.mask)],
["Wildcard mask",formatIpv4(subnet.wildcard)],
["Netmask in binary",toBinaryOctets(subnet.mask)],
["Address type",subnet.addressType]
]
return rows
}
const describeDate=(milliseconds,nowMilliseconds=Date.now(),exactFileTime=null)=>{
if(!isRepresentableDate(milliseconds))throw new Error("This timestamp is outside the range a date can represent (about 275,000 years either side of 1970).")
const date=new Date(milliseconds)
const fileTime=exactFileTime??(BigInt(Math.round(milliseconds))+fileTimeEpochOffsetMilliseconds)*10000n
const unixSeconds=milliseconds/1000
return[
["Unix seconds",Number.isInteger(unixSeconds)?String(unixSeconds):unixSeconds.toFixed(3)],
["Unix milliseconds",String(Math.round(milliseconds))],
["Windows FILETIME",fileTime>=0n?fileTime.toString():"Not representable, the date is before 1601"],
["FILETIME hex",fileTime>=0n?"0x"+fileTime.toString(16).toUpperCase().padStart(16,"0"):"Not representable"],
["ISO 8601 (UTC)",date.toISOString()],
["UTC",formatUtc(date)],
["Local time",formatLocal(date)],
["Relative",formatRelative(milliseconds,nowMilliseconds)]
]
}
const parseTimestamp=(valueText,type)=>{
const cleaned=valueText.trim().replace(/[\s_,]/g,"")
if(!cleaned)throw new Error("Enter a timestamp, or press Now.")
const isHex=/^0x[0-9a-f]+$/i.test(cleaned)
const isNumber=/^-?\d+(\.\d+)?$/.test(cleaned)
if(!isHex&&!isNumber)throw new Error("A timestamp is a number such as 1795703400. FILETIME values may also be written as hex starting with 0x.")
let resolvedType=type
if(type==="auto"){
const magnitude=isHex?Infinity:Math.abs(Number(cleaned))
resolvedType=magnitude>=1e16?"filetime":magnitude>=1e11?"milliseconds":"seconds"
}
if(isHex&&resolvedType!=="filetime")throw new Error("Hex input is only supported for Windows FILETIME.")
if(resolvedType==="filetime"){
if(!isHex&&!/^\d+$/.test(cleaned))throw new Error("A FILETIME is a whole, positive number of 100 nanosecond intervals.")
const fileTime=BigInt(cleaned)
return{milliseconds:Number(fileTime/10000n-fileTimeEpochOffsetMilliseconds),fileTime,resolvedType}
}
const numericValue=Number(cleaned)
return{milliseconds:resolvedType==="seconds"?Math.round(numericValue*1000):Math.round(numericValue),fileTime:null,resolvedType}
}
const timestampTypeLabels={seconds:"Unix seconds",milliseconds:"Unix milliseconds",filetime:"Windows FILETIME"}
const parseDateText=(text,zone)=>{
const match=text.trim().match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?)?\s*(Z|UTC|GMT|[+-]\d{2}:?\d{2})?$/i)
if(!match)throw new Error("Use ISO 8601 such as 2026-11-26, 2026-11-26 14:30 or 2026-11-26T14:30:00+02:00.")
const[year,month,day,hour,minute,second]=match.slice(1,7).map(part=>Number(part||0))
const millisecond=Number((match[7]||"").slice(0,3).padEnd(3,"0"))
const zoneText=match[8]||""
const isLeapYear=year%4===0&&(year%100!==0||year%400===0)
const daysInMonths=[31,isLeapYear?29:28,31,30,31,30,31,31,30,31,30,31]
if(month<1||month>12||day<1||day>daysInMonths[month-1]||hour>23||minute>59||second>59)throw new Error("That date or time does not exist. Check the month, day and time values.")
const date=new Date(0)
if(!zoneText&&zone==="local"){
date.setFullYear(year,month-1,day)
date.setHours(hour,minute,second,millisecond)
return date.getTime()
}
date.setUTCFullYear(year,month-1,day)
date.setUTCHours(hour,minute,second,millisecond)
const offsetMatch=zoneText.match(/^([+-])(\d{2}):?(\d{2})$/)
if(!offsetMatch)return date.getTime()
if(Number(offsetMatch[2])>23||Number(offsetMatch[3])>59)throw new Error("The time zone offset is not valid.")
const offsetMinutes=(offsetMatch[1]==="-"?-1:1)*(Number(offsetMatch[2])*60+Number(offsetMatch[3]))
return date.getTime()-offsetMinutes*60000
}
const looseUtf8Decoder=new TextDecoder("utf-8")
const decodeTextStrict=bytes=>{
try{
return strictUtf8Decoder.decode(bytes)
}catch(error){
return null
}
}
const decodeTextLoose=bytes=>looseUtf8Decoder.decode(bytes)
const isReadableText=text=>text.length>0&&!/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\ufffd]/.test(text)
const describeBytes=bytes=>{
const text=decodeTextStrict(bytes)
if(text!==null&&(text.length===0||isReadableText(text)))return{text,isBinary:false}
return{text:Array.from(bytes.subarray(0,4096),byte=>byte.toString(16).padStart(2,"0")).join(" ")+(bytes.length>4096?" ...":""),isBinary:true}
}
const requireText=bytes=>{
const text=decodeTextStrict(bytes)
if(text===null)throw new Error("The data at this step is binary, not text, so this operation cannot read it.")
return text
}
const decodeBase64Flexible=text=>{
const cleaned=text.replace(/\s+/g,"").replace(/-/g,"+").replace(/_/g,"/").replace(/=+$/,"")
if(!/^[A-Za-z0-9+/]*$/.test(cleaned)||cleaned.length%4===1)throw new Error("This is not valid Base64. Allowed characters are A to Z, a to z, 0 to 9, + and / (or - and _) with optional = padding.")
return binaryStringToBytes(atob(cleaned+"=".repeat((4-(cleaned.length%4))%4)))
}
const base32Alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
const encodeBase32=bytes=>{
let output=""
let buffer=0
let bitCount=0
for(const byte of bytes){
buffer=(buffer<<8)|byte
bitCount+=8
while(bitCount>=5){
output+=base32Alphabet[(buffer>>>(bitCount-5))&31]
bitCount-=5
}
buffer&=(1<<bitCount)-1
}
if(bitCount>0)output+=base32Alphabet[(buffer<<(5-bitCount))&31]
return output+"=".repeat((8-(output.length%8))%8)
}
const decodeBase32=text=>{
const cleaned=text.replace(/\s+/g,"").replace(/=+$/,"").toUpperCase()
if(!/^[A-Z2-7]*$/.test(cleaned)||[1,3,6].includes(cleaned.length%8))throw new Error("This is not valid Base32. Allowed characters are A to Z and 2 to 7 with optional = padding.")
const output=[]
let buffer=0
let bitCount=0
for(const character of cleaned){
buffer=(buffer<<5)|base32Alphabet.indexOf(character)
bitCount+=5
if(bitCount>=8){
output.push((buffer>>>(bitCount-8))&255)
bitCount-=8
}
buffer&=(1<<bitCount)-1
}
return Uint8Array.from(output)
}
const decodeHexFlexible=text=>{
const cleaned=text.replace(/0x|\\x/gi,"").replace(/[\s:,-]/g,"")
if(!/^[0-9a-fA-F]*$/.test(cleaned))throw new Error("This is not valid hex. Allowed characters are 0 to 9 and a to f.")
if(cleaned.length%2===1)throw new Error("This is not valid hex: there is an odd number of digits, one is probably missing.")
return Uint8Array.from(cleaned.match(/../g)||[],pair=>parseInt(pair,16))
}
const isHexDigitCode=code=>(code>=48&&code<=57)||(code>=65&&code<=70)||(code>=97&&code<=102)
const decodeUrlBytes=bytes=>{
const output=[]
for(let index=0;index<bytes.length;index+=1){
if(bytes[index]===37&&index+2<bytes.length&&isHexDigitCode(bytes[index+1])&&isHexDigitCode(bytes[index+2])){
output.push(parseInt(String.fromCharCode(bytes[index+1],bytes[index+2]),16))
index+=2
}else output.push(bytes[index])
}
return Uint8Array.from(output)
}
const htmlNamedEntities={amp:"&",lt:"<",gt:">",quot:"\"",apos:"'",nbsp:"\u00a0",copy:"\u00a9",reg:"\u00ae",trade:"\u2122",hellip:"\u2026",euro:"\u20ac",pound:"\u00a3",yen:"\u00a5",cent:"\u00a2",sect:"\u00a7",deg:"\u00b0",laquo:"\u00ab",raquo:"\u00bb",middot:"\u00b7",bull:"\u2022",tab:"\t",newline:"\n",colon:":",semi:";",comma:",",period:".",sol:"/",bsol:"\\",lpar:"(",rpar:")",lsqb:"[",rsqb:"]",lbrace:"{",rbrace:"}",equals:"=",plus:"+",num:"#",dollar:"$",percnt:"%",excl:"!",quest:"?",commat:"@",lowbar:"_",grave:"`",verbar:"|",ast:"*",hyphen:"-"}
const decodeHtmlEntities=text=>text.replace(/&(?:#(\d{1,7})|#[xX]([0-9a-fA-F]{1,6})|([A-Za-z]{2,8}));?/g,(whole,decimal,hexadecimal,name)=>{
if(name)return Object.hasOwn(htmlNamedEntities,name)?htmlNamedEntities[name]:Object.hasOwn(htmlNamedEntities,name.toLowerCase())&&whole.endsWith(";")?htmlNamedEntities[name.toLowerCase()]:whole
const codePoint=decimal?Number(decimal):parseInt(hexadecimal,16)
return codePoint>0&&codePoint<=0x10ffff&&!(codePoint>=0xd800&&codePoint<=0xdfff)?String.fromCodePoint(codePoint):whole
})
const applyRot13=text=>text.replace(/[A-Za-z]/g,letter=>{
const base=letter<="Z"?65:97
return String.fromCharCode(((letter.charCodeAt(0)-base+13)%26)+base)
})
const reverseText=text=>Array.from(text).reverse().join("")
const maximumInflatedBytes=8*1024*1024
const inflateBytes=async bytes=>{
if(typeof DecompressionStream!=="function")throw new Error("This browser has no DecompressionStream, so compressed data cannot be unpacked here.")
if(bytes.length===0)throw new Error("There is nothing to unpack.")
const isGzip=bytes[0]===0x1f&&bytes[1]===0x8b
const isZlib=(bytes[0]&0x0f)===8&&((bytes[0]<<8)|bytes[1])%31===0
const format=isGzip?"gzip":isZlib?"deflate":"deflate-raw"
const chunks=[]
let total=0
try{
const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream(format)).getReader()
for(;;){
const{done,value}=await reader.read()
if(done)break
total+=value.length
if(total>maximumInflatedBytes){
await reader.cancel()
throw new RangeError("limit")
}
chunks.push(value)
}
}catch(error){
if(error instanceof RangeError&&error.message==="limit")throw new Error("The unpacked data is larger than 8 MB, so it was stopped to protect the browser.")
throw new Error("This is not valid gzip, zlib or raw deflate data. Decode it to bytes first, for example with Base64 decode.")
}
const output=new Uint8Array(total)
let offset=0
for(const chunk of chunks){
output.set(chunk,offset)
offset+=chunk.length
}
return output
}
const textOperation=transform=>bytes=>encodeText(transform(requireText(bytes)))
const recipeOperations=[
{identifier:"base64-decode",label:"Base64 decode",run:bytes=>decodeBase64Flexible(decodeTextLoose(bytes))},
{identifier:"base64-encode",label:"Base64 encode",run:bytes=>encodeText(btoa(bytesToBinaryString(bytes)))},
{identifier:"base32-decode",label:"Base32 decode",run:bytes=>decodeBase32(decodeTextLoose(bytes))},
{identifier:"base32-encode",label:"Base32 encode",run:bytes=>encodeText(encodeBase32(bytes))},
{identifier:"hex-decode",label:"Hex decode",run:bytes=>decodeHexFlexible(decodeTextLoose(bytes))},
{identifier:"hex-encode",label:"Hex encode",run:bytes=>encodeText(bytesToHex(bytes))},
{identifier:"url-decode",label:"URL decode",run:decodeUrlBytes},
{identifier:"url-encode",label:"URL encode",run:bytes=>encodeText(Array.from(bytes,byte=>(/[A-Za-z0-9_.~-]/.test(String.fromCharCode(byte))?String.fromCharCode(byte):"%"+byte.toString(16).toUpperCase().padStart(2,"0"))).join(""))},
{identifier:"html-decode",label:"HTML entities decode",run:textOperation(decodeHtmlEntities)},
{identifier:"html-encode",label:"HTML entities encode",run:textOperation(encodeHtmlEntities)},
{identifier:"rot13",label:"ROT13",run:textOperation(applyRot13)},
{identifier:"reverse",label:"Reverse",run:bytes=>(decodeTextStrict(bytes)===null?Uint8Array.from(bytes).reverse():encodeText(reverseText(decodeTextStrict(bytes))))},
{identifier:"gunzip",label:"Gunzip (gzip, zlib, deflate)",run:inflateBytes},
{identifier:"json-pretty",label:"JSON pretty print",run:textOperation(text=>{
try{
return JSON.stringify(JSON.parse(text),null,2)
}catch(error){
throw new Error("This is not valid JSON: "+error.message)
}
})}
]
const recipeOperationsByIdentifier=Object.fromEntries(recipeOperations.map(operation=>[operation.identifier,operation]))
const runRecipe=async(inputText,operationIdentifiers)=>{
const results=[]
let bytes=encodeText(inputText)
let hasFailed=false
for(const identifier of operationIdentifiers){
const operation=recipeOperationsByIdentifier[identifier]
if(!operation){
hasFailed=true
results.push({identifier,label:identifier,error:"Unknown operation."})
continue
}
if(hasFailed){
results.push({identifier,label:operation.label,isSkipped:true})
continue
}
try{
bytes=await operation.run(bytes)
results.push({identifier,label:operation.label,bytes,...describeBytes(bytes)})
}catch(error){
hasFailed=true
results.push({identifier,label:operation.label,error:error.message})
}
}
return{results,finalBytes:hasFailed?null:bytes}
}
const commonEnglishWords=new Set(["the","and","that","this","with","from","have","your","flag","http","https","password","user","admin","hello","secret","key","for","you","not","are","was","www","com","login","token","is","to","of","in"])
const countCommonWords=text=>(text.toLowerCase().match(/[a-z]+/g)||[]).filter(word=>commonEnglishWords.has(word)).length
const hashNamesByHexLength={32:"MD5 or NTLM",40:"SHA-1",56:"SHA-224",64:"SHA-256",96:"SHA-384",128:"SHA-512"}
const tryDecode=decode=>{
try{
return decode()
}catch(error){
return null
}
}
const isMostlyReadable=bytes=>{
const text=bytes===null?null:decodeTextStrict(bytes)
return text!==null&&isReadableText(text)
}
const detectEncodings=bytes=>{
const hints=[]
if(bytes.length>=2&&bytes[0]===0x1f&&bytes[1]===0x8b)hints.push({identifier:"gunzip",confidence:95,reason:"Starts with the gzip magic bytes 1f 8b."})
const text=decodeTextStrict(bytes)
if(text===null||!isReadableText(text)){
if(bytes.length>=2&&bytes[0]===0x78&&((bytes[0]<<8)|bytes[1])%31===0)hints.push({identifier:"gunzip",confidence:80,reason:"Starts with a zlib header."})
return hints
}
const trimmed=text.trim()
if(!trimmed)return hints
const compact=trimmed.replace(/\s+/g,"")
if(/^eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*$/.test(compact))hints.push({identifier:null,confidence:99,reason:"Looks like a JSON Web Token. Use the JWT Decoder on this page to read it."})
if(/^[[{]/.test(trimmed)){
const parsed=tryDecode(()=>JSON.stringify(JSON.parse(trimmed),null,2))
if(parsed!==null&&parsed!==trimmed)hints.push({identifier:"json-pretty",confidence:90,reason:"Parses as JSON."})
}
const hexDigits=trimmed.replace(/0x|\\x/gi,"").replace(/[\s:,]/g,"")
const isHex=hexDigits.length>=8&&hexDigits.length%2===0&&/^[0-9a-fA-F]+$/.test(hexDigits)
if(isHex){
const decoded=decodeHexFlexible(trimmed)
const hashName=hexDigits===trimmed?hashNamesByHexLength[hexDigits.length]:undefined
if(isMostlyReadable(decoded))hints.push({identifier:"hex-decode",confidence:92,reason:"Only hex digits, and they decode to readable text."})
else hints.push({identifier:"hex-decode",confidence:hashName?30:60,reason:hashName?"Only hex digits, but "+hexDigits.length+" of them is the length of a "+hashName+" hash, which cannot be decoded. Try the Hash Identifier.":"Only hex digits. They decode to binary data."})
}
const unpadded=compact.replace(/=+$/,"")
if(!isHex&&unpadded.length>=8&&unpadded.length%4!==1&&/^[A-Za-z0-9+/]+={0,2}$|^[A-Za-z0-9_-]+={0,2}$/.test(compact)){
const decoded=tryDecode(()=>decodeBase64Flexible(compact))
const hasPadding=compact.endsWith("=")
const isMixed=/[a-z]/.test(compact)&&/[A-Z]/.test(compact)&&/[0-9+/_-]/.test(compact)
if(decoded!==null&&decoded[0]===0x1f&&decoded[1]===0x8b)hints.push({identifier:"base64-decode",confidence:93,reason:"Base64 that decodes to gzip data. Add Base64 decode, then Gunzip."})
else if(isMostlyReadable(decoded))hints.push({identifier:"base64-decode",confidence:hasPadding||isMixed?90:70,reason:"Base64 alphabet, and it decodes to readable text."})
else if(decoded!==null&&(hasPadding||(isMixed&&compact.length%4===0&&compact.length>=16)))hints.push({identifier:"base64-decode",confidence:55,reason:"Base64 alphabet. It decodes to binary data."})
}
if(compact.length>=8&&/^[A-Z2-7]+=*$/.test(compact)&&(compact.length%8===0||compact.endsWith("="))){
const decoded=tryDecode(()=>decodeBase32(compact))
if(isMostlyReadable(decoded))hints.push({identifier:"base32-decode",confidence:88,reason:"Base32 alphabet (A to Z, 2 to 7), and it decodes to readable text."})
else if(decoded!==null&&compact.endsWith("="))hints.push({identifier:"base32-decode",confidence:50,reason:"Base32 alphabet with padding. It decodes to binary data."})
}
if(/%[0-9a-fA-F]{2}/.test(trimmed))hints.push({identifier:"url-decode",confidence:isMostlyReadable(decodeUrlBytes(encodeText(trimmed)))?85:40,reason:"Contains percent escapes such as "+trimmed.match(/%[0-9a-fA-F]{2}/)[0]+"."})
const entity=trimmed.match(/&(?:#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z]{2,8});/)
if(entity&&decodeHtmlEntities(trimmed)!==trimmed)hints.push({identifier:"html-decode",confidence:85,reason:"Contains HTML entities such as "+entity[0]+"."})
const plainWordCount=countCommonWords(trimmed)
const rotatedWordCount=countCommonWords(applyRot13(trimmed))
if(rotatedWordCount>plainWordCount)hints.push({identifier:"rot13",confidence:60+Math.min(30,rotatedWordCount*10),reason:"ROT13 turns this into text with common English words."})
const reversed=reverseText(trimmed)
const isReversedLink=/^(?:https?(?::\/\/|%3a)|eyJ)/i.test(reversed)
if(isReversedLink||/^={1,2}[A-Za-z0-9+/]{6,}$/.test(compact)||countCommonWords(reversed)>Math.max(plainWordCount,rotatedWordCount))hints.push({identifier:"reverse",confidence:isReversedLink?90:65,reason:isReversedLink?"Backwards it starts like a URL or token.":"Reads more naturally backwards."})
return hints.sort((first,second)=>second.confidence-first.confidence)
}
const regexPresets=[
{identifier:"ipv4",label:"IPv4 address",pattern:"\\b(?:(?:25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)\\.){3}(?:25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)\\b",flags:"g",sample:"Failed login from 203.0.113.45 port 51122\nAccepted password for root from 198.51.100.7\nNot an address: 999.1.1.1 or 10.0.0"},
{identifier:"email",label:"Email address",pattern:"\\b[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\\.)+[A-Za-z]{2,}\\b",flags:"g",sample:"From: billing@example.com\nReply-To: Support Team <help.desk+urgent@mail.example.org>\nnot-an-email@localhost"},
{identifier:"url",label:"URL (http and https)",pattern:"\\bhttps?:\\/\\/[^\\s<>\"')\\]]+",flags:"gi",sample:"GET https://example.com/login?next=%2Fadmin HTTP/1.1\nReferer: http://198.51.100.20:8080/payload.bin\nSee (https://example.org/a_b) for details"},
{identifier:"md5",label:"MD5 hash (32 hex)",pattern:"\\b[a-fA-F0-9]{32}\\b",flags:"g",sample:"5f4dcc3b5aa765d61d8327deb882cf99  password.txt\nd41d8cd98f00b204e9800998ecf8427e  empty.bin"},
{identifier:"sha1",label:"SHA-1 hash (40 hex)",pattern:"\\b[a-fA-F0-9]{40}\\b",flags:"g",sample:"da39a3ee5e6b4b0d3255bfef95601890afd80709  empty.bin\n5baa61e4c9b93f3f0682250b6cf8331b7ee68fd8  password.txt"},
{identifier:"sha256",label:"SHA-256 hash (64 hex)",pattern:"\\b[a-fA-F0-9]{64}\\b",flags:"g",sample:"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  empty.bin"},
{identifier:"hashes",label:"MD5, SHA-1, SHA-256 or SHA-512 hash",pattern:"\\b(?:[a-fA-F0-9]{128}|[a-fA-F0-9]{64}|[a-fA-F0-9]{40}|[a-fA-F0-9]{32})\\b",flags:"g",sample:"md5 5f4dcc3b5aa765d61d8327deb882cf99\nsha1 5baa61e4c9b93f3f0682250b6cf8331b7ee68fd8\nsha256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
{identifier:"aws",label:"AWS access key ID",pattern:"\\b(AKIA|ASIA)[A-Z0-9]{16}\\b",flags:"g",sample:"aws_access_key_id = AKIAIOSFODNN7EXAMPLE\ntemporary key ASIAIOSFODNN7EXAMPLE from STS\nnot a key: AKIA1234"},
{identifier:"jwt",label:"JSON Web Token",pattern:"\\b(eyJ[A-Za-z0-9_-]{5,})\\.(eyJ[A-Za-z0-9_-]{5,})\\.([A-Za-z0-9_-]*)",flags:"g",sample:"Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"},
{identifier:"card",label:"Credit card like number",pattern:"\\b\\d(?:[ -]?\\d){12,18}\\b",flags:"g",sample:"Test card 4111 1111 1111 1111 exp 12/30\nAmex 3782-822463-10005\nOrder number 1234567890123456"},
{identifier:"cve",label:"CVE identifier",pattern:"\\bCVE-(\\d{4})-(\\d{4,7})\\b",flags:"gi",sample:"Patched CVE-2021-44228 (Log4Shell) and cve-2017-0144 this week."},
{identifier:"mac",label:"MAC address",pattern:"\\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\\b",flags:"g",sample:"ether 00:1A:2B:3C:4D:5E brd ff:ff:ff:ff:ff:ff\nPhysical Address: 00-1a-2b-3c-4d-5f"},
{identifier:"private-key",label:"Private key header",pattern:"-----BEGIN (?:(RSA|EC|DSA|OPENSSH|ENCRYPTED) )?PRIVATE KEY-----",flags:"g",sample:"-----BEGIN OPENSSH "+"PRIVATE KEY-----\n-----BEGIN "+"PRIVATE KEY-----\n-----BEGIN PUBLIC KEY-----"}
]
const passesLuhn=text=>{
const digits=text.replace(/\D/g,"")
if(digits.length<12)return false
let sum=0
for(let index=0;index<digits.length;index+=1){
let digit=Number(digits[digits.length-1-index])
if(index%2===1){
digit*=2
if(digit>9)digit-=9
}
sum+=digit
}
return sum%10===0
}
const findRegexMatches=(pattern,flags,text,limit=1000,timeBudgetMilliseconds=1500)=>{
if(!/^[dgimsuvy]*$/.test(flags))throw new Error("Unknown flag. The valid flags are d, g, i, m, s, u, v and y.")
if(new Set(flags).size!==flags.length)throw new Error("Each flag can be used only once.")
let expression
try{
expression=new RegExp(pattern,flags)
}catch(error){
throw new Error(error.message.replace(/^Invalid regular expression: /,"Invalid pattern: "))
}
const matches=[]
const isRepeating=expression.global||expression.sticky
const startedAt=Date.now()
let isTruncated=false
let hasTimedOut=false
for(;;){
const match=expression.exec(text)
if(match===null)break
matches.push({index:match.index,end:match.index+match[0].length,text:match[0],groups:match.slice(1),namedGroups:match.groups?{...match.groups}:null})
if(!isRepeating)break
if(match[0]==="")expression.lastIndex+=expression.unicode&&text.codePointAt(expression.lastIndex)>0xffff?2:1
if(expression.lastIndex>text.length)break
if(matches.length>=limit){
isTruncated=true
break
}
if(Date.now()-startedAt>timeBudgetMilliseconds){
hasTimedOut=true
break
}
}
const groupCount=new RegExp(pattern+"|",flags).exec("").length-1
return{matches,isTruncated,hasTimedOut,isRepeating,groupCount}
}
const buildHighlightSegments=(text,matches)=>{
const segments=[]
let cursor=0
let matchNumber=0
for(const match of matches){
matchNumber+=1
if(match.end===match.index||match.index<cursor)continue
if(match.index>cursor)segments.push({text:text.slice(cursor,match.index),matchNumber:0})
segments.push({text:text.slice(match.index,match.end),matchNumber})
cursor=match.end
}
if(cursor<text.length)segments.push({text:text.slice(cursor),matchNumber:0})
return segments
}
const parseIpv6=text=>{
let source=text.trim().toLowerCase()
if(!source.includes(":")||/[^0-9a-f:.]/.test(source))return null
const embedded=source.match(/^(.*:)(\d{1,3}(?:\.\d{1,3}){3})$/)
if(embedded){
const lowBits=parseIpv4(embedded[2])
if(lowBits===null)return null
source=embedded[1]+Math.floor(lowBits/65536).toString(16)+":"+(lowBits%65536).toString(16)
}
const halves=source.split("::")
if(halves.length>2)return null
const head=halves[0]?halves[0].split(":"):[]
const tail=halves.length===2&&halves[1]?halves[1].split(":"):[]
const missing=8-head.length-tail.length
if(halves.length===1?missing!==0:missing<1)return null
const groups=[...head,...Array(halves.length===2?missing:0).fill("0"),...tail]
if(groups.some(group=>!/^[0-9a-f]{1,4}$/.test(group)))return null
return groups.reduce((value,group)=>(value<<16n)|BigInt(parseInt(group,16)),0n)
}
const formatIpv6=value=>{
const groups=[]
for(let shift=112n;shift>=0n;shift-=16n)groups.push(Number((value>>shift)&0xffffn))
let bestStart=-1
let bestLength=0
for(let index=0;index<8;index+=1){
let length=0
while(index+length<8&&groups[index+length]===0)length+=1
if(length>bestLength&&length>=2){
bestStart=index
bestLength=length
}
index+=length
}
const toText=part=>part.map(group=>group.toString(16)).join(":")
if(bestStart<0)return toText(groups)
return toText(groups.slice(0,bestStart))+"::"+toText(groups.slice(bestStart+bestLength))
}
const parseAddress=text=>{
const trimmed=text.trim()
const ipv4=parseIpv4(trimmed)
if(ipv4!==null)return{version:4,bits:32,value:BigInt(ipv4)}
const ipv6=parseIpv6(trimmed)
if(ipv6!==null)return{version:6,bits:128,value:ipv6}
return null
}
const formatAddress=(value,version)=>(version===4?formatIpv4(Number(value)):formatIpv6(value))
const formatBlock=block=>formatAddress(block.start,block.version)+"/"+block.prefix
const parseNetwork=text=>{
const trimmed=text.trim()
if(!trimmed)throw new Error("Enter a network such as 10.10.10.0/24.")
const rangeMatch=trimmed.match(/^(\S+?)\s*-\s*(\S+)$/)
if(rangeMatch&&!trimmed.includes("/")){
const first=parseAddress(rangeMatch[1])
if(first===null)throw new Error("\""+rangeMatch[1]+"\" is not a valid IP address.")
let last=parseAddress(rangeMatch[2])
if(last===null&&first.version===4&&/^\d{1,3}$/.test(rangeMatch[2])&&Number(rangeMatch[2])<=255)last={version:4,bits:32,value:(first.value&0xffffff00n)|BigInt(rangeMatch[2])}
if(last===null)throw new Error("\""+rangeMatch[2]+"\" is not a valid IP address.")
if(last.version!==first.version)throw new Error("Both ends of a range must be the same IP version.")
if(last.value<first.value)throw new Error("The range "+trimmed+" ends before it starts.")
return{version:first.version,bits:first.bits,start:first.value,end:last.value,prefix:null,isNormalized:false}
}
const pieces=trimmed.split("/")
if(pieces.length>2)throw new Error("\""+trimmed+"\" is not a valid CIDR. Use one slash, such as 10.10.10.0/24.")
const address=parseAddress(pieces[0])
if(address===null)throw new Error("\""+pieces[0].trim()+"\" is not a valid IP address.")
let prefix=address.bits
if(pieces.length===2){
const prefixText=pieces[1].trim()
const maskValue=address.version===4&&prefixText.includes(".")?parseIpv4(prefixText):null
if(maskValue!==null){
prefix=maskToPrefix(maskValue)
if(prefix<0)throw new Error("The netmask "+prefixText+" is not contiguous.")
}else{
if(!/^\d{1,3}$/.test(prefixText)||Number(prefixText)>address.bits)throw new Error("The prefix length in \""+trimmed+"\" must be between 0 and "+address.bits+".")
prefix=Number(prefixText)
}
}
const size=1n<<BigInt(address.bits-prefix)
const start=(address.value/size)*size
return{version:address.version,bits:address.bits,start,end:start+size-1n,prefix,isNormalized:start!==address.value}
}
const formatNetwork=network=>(network.prefix===null?formatAddress(network.start,network.version)+" - "+formatAddress(network.end,network.version):formatBlock(network))
const formatCount=value=>value.toLocaleString("en-US")
const expandNetwork=(text,limit=4096,hostsOnly=false)=>{
const network=parseNetwork(text)
let first=network.start
let last=network.end
const canTrim=hostsOnly&&network.version===4&&network.prefix!==null&&network.prefix<=30
if(canTrim){
first+=1n
last-=1n
}
const total=last-first+1n
const count=total>BigInt(limit)?limit:Number(total)
const addresses=[]
for(let offset=0;offset<count;offset+=1)addresses.push(formatAddress(first+BigInt(offset),network.version))
return{network,total,addresses,isTruncated:total>BigInt(limit),isTrimmed:canTrim}
}
const splitEntries=text=>text.split(/[\n,;]+/).map(entry=>entry.trim()).filter(Boolean)
const checkContainment=(addressText,networksText)=>{
const address=parseAddress(addressText)
if(address===null)throw new Error(addressText.trim()?"\""+addressText.trim()+"\" is not a valid IPv4 or IPv6 address.":"Enter an IP address to check.")
const entries=splitEntries(networksText)
if(!entries.length)throw new Error("Enter at least one network such as 10.0.0.0/8.")
const rows=entries.map(entry=>{
try{
const network=parseNetwork(entry)
if(network.version!==address.version)return{entry,status:"mismatch",detail:"IPv"+network.version+" network, the address is IPv"+address.version}
const isInside=address.value>=network.start&&address.value<=network.end
return{entry,status:isInside?"inside":"outside",detail:(isInside?"Inside ":"Outside ")+formatNetwork(network)+" ("+formatAddress(network.start,network.version)+" to "+formatAddress(network.end,network.version)+")"}
}catch(error){
return{entry,status:"error",detail:error.message}
}
})
return{address:formatAddress(address.value,address.version),version:address.version,rows,insideCount:rows.filter(row=>row.status==="inside").length}
}
const rangeToBlocks=(start,end,version,bits)=>{
const blocks=[]
let cursor=start
while(cursor<=end){
let size=cursor===0n?1n<<BigInt(bits):cursor&-cursor
while(size>end-cursor+1n)size>>=1n
blocks.push({version,start:cursor,prefix:bits-(size.toString(2).length-1)})
cursor+=size
}
return blocks
}
const summarizeNetworks=text=>{
const entries=splitEntries(text)
const errors=[]
const ranges=[]
for(const entry of entries){
try{
ranges.push(parseNetwork(entry))
}catch(error){
errors.push(entry+": "+error.message)
}
}
const blocks=[]
let addressCount=0n
for(const version of[4,6]){
const sorted=ranges.filter(range=>range.version===version).sort((first,second)=>(first.start<second.start?-1:first.start>second.start?1:0))
const merged=[]
for(const range of sorted){
const previous=merged[merged.length-1]
if(previous&&range.start<=previous.end+1n){
if(range.end>previous.end)previous.end=range.end
}else merged.push({start:range.start,end:range.end})
}
for(const range of merged){
addressCount+=range.end-range.start+1n
blocks.push(...rangeToBlocks(range.start,range.end,version,version===4?32:128))
}
}
return{inputCount:ranges.length,blocks:blocks.map(formatBlock),addressCount,errors}
}
const commonPasswords=new Set("123456 password 123456789 12345678 12345 qwerty 1234567 111111 1234567890 123123 abc123 1234 password1 iloveyou 1q2w3e4r 000000 qwerty123 zaq12wsx dragon sunshine princess letmein 654321 monkey 1qaz2wsx 123321 qwertyuiop superman asdfghjkl football baseball welcome admin login master hello freedom whatever qazwsx trustno1 jordan23 harley password123 robert matthew jordan daniel andrew michael shadow ashley bailey passw0rd charlie donald flower loveme zxcvbnm 666666 7777777 888888 555555 121212 112233 123qwe 1q2w3e 1234qwer qwe123 admin123 root toor changeme secret letmein1 welcome1 welcome123 summer winter spring autumn monday friday mustang jennifer hunter soccer hockey killer george thomas pepper ginger buster tigger batman starwars computer internet michelle jessica amanda nicole chelsea liverpool arsenal ranger cookie banana cheese coffee chocolate purple orange silver golden diamond hello123 test test123 guest default pass temp user administrator access qwerty1 abcd1234 a1b2c3 aa123456 iloveyou1 lovely angel babygirl jesus ninja azerty 147258369 159753 987654321 123654 0987654321 1111111 11111111 00000000 999999 696969 222222 333333 444444 qweasd asdasd zxcvbn samsung google apple pokemon naruto minecraft matrix phoenix thunder maverick merlin cowboy eagle falcon tiger dolphin maggie sophie daisy lucky happy peanut snoopy password12 password2 pass123 pass1234 mypassword security letmein123 opensesame qwerty12345 1qazxsw2 q1w2e3r4 q1w2e3r4t5 123456a a123456 123abc abc12345 passpass asdf asdf1234 asdfgh zxcv 12341234 11223344 123123123 102030 131313 232323 789456 789456123 456789 147258 159357 753951 love family friends forever cheater nothing michael1 jordan1 superman1 batman1 master1 dragon1 monkey1 shadow1 sunshine1 princess1 football1 baseball1 welcome2 summer1 winter1 spring1 company office manager service support backup server database oracle cisco letmeinnow p4ssword".split(" "))
const characterClasses=[["lowercase letters",/[a-z]/,26],["uppercase letters",/[A-Z]/,26],["digits",/[0-9]/,10],["symbols",/[\x20-\x2f\x3a-\x40\x5b-\x60\x7b-\x7e]/,33],["other characters",/[^\x20-\x7e]/,100]]
const sequenceRows=[["abcdefghijklmnopqrstuvwxyz",3],["0123456789",3],["1234567890",3],["qwertyuiop",4],["asdfghjkl",4],["zxcvbnm",4],["1qaz2wsx3edc4rfv5tgb6yhn7ujm",4],["qazwsxedcrfvtgb",4],["!@#$%^&*()",4]].flatMap(([row,minimumLength])=>[[row,minimumLength],[reverseText(row),minimumLength]])
const longestSequenceAt=(lowerText,start)=>{
let best=0
for(const[row,minimumLength]of sequenceRows){
const rowIndex=row.indexOf(lowerText[start])
if(rowIndex<0)continue
let length=1
while(start+length<lowerText.length&&rowIndex+length<row.length&&lowerText[start+length]===row[rowIndex+length])length+=1
if(length>=minimumLength&&length>best)best=length
}
return best
}
const measurePool=text=>characterClasses.filter(([,pattern])=>pattern.test(text))
const estimatePatternBits=(text,bitsPerCharacter)=>{
const lowerText=text.toLowerCase()
const counts={sequences:0,repeats:0,years:0,longestSequence:0,longestRepeat:0}
let bits=0
let index=0
while(index<text.length){
let repeatLength=1
while(index+repeatLength<text.length&&text[index+repeatLength]===text[index])repeatLength+=1
const sequenceLength=longestSequenceAt(lowerText,index)
const hasYear=/^(?:19|20)\d\d/.test(text.slice(index,index+4))
if(repeatLength>=3&&repeatLength>=sequenceLength){
bits+=bitsPerCharacter+Math.log2(repeatLength)
counts.repeats+=1
counts.longestRepeat=Math.max(counts.longestRepeat,repeatLength)
index+=repeatLength
}else if(sequenceLength>0&&(sequenceLength>=4||!hasYear)){
bits+=bitsPerCharacter+1+Math.log2(sequenceLength)
counts.sequences+=1
counts.longestSequence=Math.max(counts.longestSequence,sequenceLength)
index+=sequenceLength
}else if(hasYear){
bits+=Math.min(4*bitsPerCharacter,Math.log2(130))
counts.years+=1
index+=4
}else{
bits+=bitsPerCharacter
index+=1
}
}
return{bits,counts}
}
const findRepeatedBlockLength=text=>{
for(let size=2;size<=text.length/2;size+=1){
if(text.length%size===0&&text.slice(0,size).repeat(text.length/size)===text)return size
}
return 0
}
const leetSubstitutions={"0":"o","3":"e","4":"a","5":"s","7":"t","8":"b","@":"a","$":"s","!":"i","+":"t"}
const undoLeet=(text,replacementForOne)=>Array.from(text,character=>(character==="1"?replacementForOne:leetSubstitutions[character]||character)).join("")
const matchCommonPassword=lowerText=>{
const variantsOf=text=>[text,undoLeet(text,"l"),undoLeet(text,"i")]
const exactIndex=variantsOf(lowerText).findIndex(variant=>commonPasswords.has(variant))
if(exactIndex>=0)return{kind:"exact",usesLeet:exactIndex>0,affix:""}
const core=lowerText.replace(/^[^a-z]+|[^a-z]+$/g,"")
if(core.length>=4&&core!==lowerText){
const coreIndex=variantsOf(core).findIndex(variant=>commonPasswords.has(variant))
if(coreIndex>=0)return{kind:"core",usesLeet:coreIndex>0,affix:lowerText.replace(core,"")}
}
return null
}
const guessRates=[["Online login, rate limited (100 guesses an hour)",100/3600],["Online login, no rate limit (100 guesses a second)",100],["Stolen hash, slow such as bcrypt or Argon2 (10,000 guesses a second)",1e4],["Stolen hash, fast such as MD5 or NTLM (100 billion guesses a second)",1e11]]
const formatDuration=seconds=>{
if(seconds<1)return"less than a second"
const units=[["minute",60],["hour",3600],["day",86400],["month",2629800],["year",31557600]]
let label="second"
let amount=seconds
for(const[unitLabel,unitSeconds]of units){
if(seconds>=unitSeconds){
label=unitLabel
amount=seconds/unitSeconds
}
}
if(label==="year"&&amount>=1e12)return"more than a trillion years"
if(label==="year"&&amount>=1000){
const scales=[["billion",1e9],["million",1e6],["thousand",1e3]]
const[scaleLabel,scaleSize]=scales.find(([,size])=>amount>=size)
return Math.round(amount/scaleSize)+" "+scaleLabel+" years"
}
const rounded=Math.max(1,Math.round(amount))
return rounded+" "+label+(rounded===1?"":"s")
}
const strengthRatings=[[28,"Very weak"],[40,"Weak"],[60,"Fair"],[80,"Strong"],[Infinity,"Very strong"]]
const analyzePassword=password=>{
if(!password)return null
const characters=Array.from(password)
const pool=measurePool(password)
const poolSize=pool.reduce((sum,[,,size])=>sum+size,0)
const bitsPerCharacter=Math.log2(poolSize)
const naiveBits=characters.length*bitsPerCharacter
const patterns=estimatePatternBits(password,bitsPerCharacter)
const findings=[]
let estimatedBits=Math.min(naiveBits,patterns.bits)
const blockLength=findRepeatedBlockLength(password)
if(blockLength>0&&new Set(password).size>1){
estimatedBits=Math.min(estimatedBits,estimatePatternBits(password.slice(0,blockLength),bitsPerCharacter).bits+Math.log2(password.length/blockLength))
findings.push({kind:"bad",text:"The same block of "+blockLength+" characters is repeated "+password.length/blockLength+" times. Repeating a short password adds almost nothing."})
}
if(patterns.counts.repeats>0)findings.push({kind:"bad",text:"Contains a run of "+patterns.counts.longestRepeat+" identical characters."})
if(patterns.counts.sequences>0)findings.push({kind:"bad",text:"Contains a keyboard walk or sequence "+patterns.counts.longestSequence+" characters long, such as qwerty, asdf, abc or 1234. Cracking rules try these early."})
if(patterns.counts.years>0)findings.push({kind:"bad",text:"Contains a year. Dates and years are among the first things added to a guess."})
const lowerText=password.toLowerCase()
const commonMatch=matchCommonPassword(lowerText)
if(commonMatch){
const variationBits=(password!==lowerText?1:0)+(commonMatch.usesLeet?1:0)
const affixBits=commonMatch.affix?estimatePatternBits(commonMatch.affix,Math.log2(measurePool(commonMatch.affix).reduce((sum,[,,size])=>sum+size,0))).bits:0
estimatedBits=Math.min(estimatedBits,Math.log2(commonPasswords.size)+variationBits+affixBits)
findings.unshift({kind:"bad",text:commonMatch.kind==="exact"?"This is one of the most common passwords"+(commonMatch.usesLeet?" with letters swapped for look alike symbols":"")+". It is in every wordlist and is tried first.":"This is a very common password with extra characters added to the start or end"+(commonMatch.usesLeet?" and letters swapped for look alike symbols":"")+". Wordlist rules do exactly this."})
}
if(characters.length<12)findings.push({kind:"bad",text:"Shorter than 12 characters. Length matters more than anything else: aim for 16 or more, or a passphrase of 4 to 6 random words."})
if(pool.length===1&&characters.length<20)findings.push({kind:"info",text:"Uses only "+pool[0][0]+". That is fine for a long random passphrase, but a short password needs more variety."})
if(!findings.some(finding=>finding.kind==="bad"))findings.push({kind:"good",text:"No common password, keyboard walk, repeat or year was found. This check cannot see reuse or names and dates that are personal to you."})
estimatedBits=Math.max(0,estimatedBits)
const level=strengthRatings.findIndex(([limit])=>estimatedBits<limit)
const crackTimes=guessRates.map(([label,guessesPerSecond])=>[label,formatDuration(2**(estimatedBits-1)/guessesPerSecond)])
return{length:characters.length,classes:pool.map(([label])=>label),poolSize,naiveBits,estimatedBits,level,rating:strengthRatings[level][1],isCommon:Boolean(commonMatch),findings,crackTimes}
}
const defangSchemes={http:"hxxp",https:"hxxps",ftp:"fxp",sftp:"sfxp"}
const refangSchemes={hxxp:"http",hxxps:"https",fxp:"ftp",sfxp:"sftp"}
const defangDots=text=>text.replace(/\./g,"[.]")
const indicatorPattern=/\b[A-Za-z][A-Za-z0-9+.-]*:\/\/[^\s<>"'`]+|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+|(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.]*\w)(?::\d{1,5})?|(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])|(?<![\w.@-])(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,24}(?![\w-])(?:[/:][^\s<>"'`]*)?/g
const defangIndicator=(token,bracketScheme)=>{
const trailing=token.match(/[.,;:!?)\]}>]+$/)
const body=trailing?token.slice(0,trailing.index):token
const suffix=trailing?trailing[0]:""
const url=body.match(/^([A-Za-z][A-Za-z0-9+.-]*)(:\/\/)([^/?#]*)(.*)$/)
if(url){
const scheme=defangSchemes[url[1].toLowerCase()]||url[1]
const separator=bracketScheme||!defangSchemes[url[1].toLowerCase()]?"[://]":"://"
return scheme+separator+defangDots(url[3]).replace(/@/g,"[@]")+url[4]+suffix
}
if(body.includes("@")){
const atIndex=body.lastIndexOf("@")
return body.slice(0,atIndex)+"[@]"+defangDots(body.slice(atIndex+1))+suffix
}
if(!body.includes(".")&&body.includes(":"))return parseIpv6(body)===null?token:body.replace(/:/g,"[:]")+suffix
const pathIndex=body.search(/[/:]/)
if(pathIndex<0)return defangDots(body)+suffix
return defangDots(body.slice(0,pathIndex))+body.slice(pathIndex)+suffix
}
const defangText=(text,bracketScheme=false)=>text.replace(indicatorPattern,token=>defangIndicator(token,bracketScheme))
const refangText=text=>text.replace(/\b(s?fxp|hxxps?)(?=\[?:\/\/)/gi,scheme=>refangSchemes[scheme.toLowerCase()]).replace(/\[:\/\/\]/g,"://").replace(/\[:\]/g,":").replace(/\[\/\]/g,"/").replace(/[[({]\s*(?:\.|dot)\s*[\])}]/gi,".").replace(/[[({]\s*(?:@|at)\s*[\])}]/gi,"@").replace(/\\\./g,".")
const countIndicators=text=>(text.match(indicatorPattern)||[]).filter(token=>defangIndicator(token,false)!==token).length
const regexMatchLimit=1000
const regexTimeBudgetMilliseconds=1500
const regexWorkerSource="\"use strict\"\nconst findRegexMatches="+findRegexMatches.toString()+"\nself.onmessage=event=>{const request=event.data\ntry{self.postMessage({identifier:request.identifier,result:findRegexMatches(request.pattern,request.flags,request.text,request.limit,request.timeBudgetMilliseconds)})}catch(error){self.postMessage({identifier:request.identifier,error:error.message})}}"
const IntelUtilCore={encodeText,bytesToBinaryString,binaryStringToBytes,bytesToBase64,base64ToBytes,bytesToBase64Url,base64UrlToBytes,bytesToHex,hexToBytes,bytesToBinary,binaryToBytes,bytesToText,encodeHtmlEntities,decodeCodecHtmlEntities,decodeHtmlEntities,encodeUrl,decodeUrl,codecs,runCodec,md5,shaAlgorithms,isSubtleCryptoAvailable,computeShaDigests,identifyHash,formatUtc,formatLocal,formatRelative,decodeJwt,parseIpv4,formatIpv4,prefixToMask,maskToPrefix,parseMask,classifyIpv4,parseSubnetInput,calculateSubnet,describeSubnet,describeDate,parseTimestamp,timestampTypeLabels,parseDateText,fileTimeEpochOffsetMilliseconds,decodeTextStrict,describeBytes,encodeBase32,decodeBase32,decodeBase64Flexible,decodeHexFlexible,decodeUrlBytes,applyRot13,reverseText,inflateBytes,recipeOperations,recipeOperationsByIdentifier,runRecipe,detectEncodings,regexPresets,passesLuhn,findRegexMatches,buildHighlightSegments,parseIpv6,formatIpv6,parseAddress,formatAddress,parseNetwork,formatNetwork,formatCount,expandNetwork,checkContainment,summarizeNetworks,analyzePassword,formatDuration,defangText,refangText,countIndicators,regexMatchLimit,regexTimeBudgetMilliseconds,regexWorkerSource}
globalThis.IntelUtilCore=IntelUtilCore
if(typeof module!=="undefined"&&module.exports)module.exports=IntelUtilCore
})()
