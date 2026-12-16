const LoyaPrefs=(()=>{
"use strict"
const RETRY_MS=2000
const parseJson=(text,accept)=>{
try{
const value=JSON.parse(text)
return accept(value)?value:undefined
}catch(error){return undefined}
}
const isObject=value=>!!value&&typeof value==="object"&&!Array.isArray(value)
const legacyReaders={
"loya.pageTint":text=>text==="off"?false:text==="on"?true:undefined,
"loya.notes.glossary":text=>text==="off"?false:undefined,
"loya.palette.recent":text=>parseJson(text,Array.isArray),
"loya.intel.hardening":text=>parseJson(text,Array.isArray),
"loya.intel.utility":text=>text||undefined,
"loya.intel.utility.recipe":text=>parseJson(text,Array.isArray),
"loya.commandBuilder":text=>parseJson(text,isObject),
"loya.teamchat.drawerWidth":text=>{
const number=Math.round(Number(text))
return isFinite(number)&&number>0?number:undefined
}
}
const KEYS=Object.keys(legacyReaders)
const state={values:{},known:new Set(),withheld:new Set(),pending:{},sequence:{},writes:{},listeners:[],loading:null,loaded:false,retryAt:0}
const has=(object,key)=>Object.prototype.hasOwnProperty.call(object,key)
const copy=value=>value===undefined?undefined:JSON.parse(JSON.stringify(value))
const bridge=()=>typeof bridgeCall==="function"?bridgeCall:null
const storage=()=>{
try{return typeof localStorage!=="undefined"&&localStorage?localStorage:null}catch(error){return null}
}
const legacyValue=key=>{
const store=storage()
if(!store||!has(legacyReaders,key))return undefined
let text=null
try{text=store.getItem(key)}catch(error){return undefined}
return text===null||text===undefined?undefined:legacyReaders[key](String(text))
}
const legacyForget=key=>{
const store=storage()
if(!store)return
try{store.removeItem(key)}catch(error){return}
}
const notify=keys=>{
if(!keys.length)return
state.listeners.slice().forEach(listener=>{
try{listener(keys.slice())}catch(error){if(typeof console!=="undefined")console.error("preference listener failed",error)}
})
}
const remember=(key,value)=>{
if(value===null||value===undefined)delete state.values[key]
else state.values[key]=copy(value)
state.known.add(key)
state.withheld.delete(key)
}
const save=(key,value)=>{
const call=bridge()
if(!call)return Promise.resolve(undefined)
const number=(state.sequence[key]||0)+1
state.sequence[key]=number
state.pending[key]=(state.pending[key]||0)+1
const previous=state.writes[key]||Promise.resolve()
const write=previous.catch(()=>undefined).then(()=>call("prefs.set",[key,value===undefined?null:value])).then(result=>{
const stored=result&&has(result,"value")?result.value:null
if(state.sequence[key]===number)remember(key,stored)
legacyForget(key)
return stored
}).catch(()=>undefined).then(stored=>{
state.pending[key]-=1
if(state.writes[key]===write)delete state.writes[key]
return stored
})
state.writes[key]=write
return write
}
const apply=(result,keys)=>{
const values=result&&isObject(result.values)?result.values:{}
const withheld=new Set(result&&Array.isArray(result.withheld)?result.withheld:[])
const changed=[]
keys.forEach(key=>{
if(state.pending[key])return
if(withheld.has(key)){
state.withheld.add(key)
return
}
if(has(values,key)){
remember(key,values[key])
legacyForget(key)
changed.push(key)
return
}
const legacy=legacyValue(key)
remember(key,legacy)
if(legacy!==undefined){
changed.push(key)
save(key,legacy)
}
})
return changed
}
const load=keys=>{
const wanted=Array.isArray(keys)?keys.filter(key=>has(legacyReaders,key)):KEYS
if(state.loading)return state.loading
const call=bridge()
if(!call)return Promise.resolve(false)
state.retryAt=Date.now()+RETRY_MS
state.loading=Promise.resolve().then(()=>call("prefs.get",Array.isArray(keys)?[wanted]:[])).then(result=>{
state.loading=null
state.loaded=true
notify(apply(result,wanted))
return true
}).catch(()=>{
state.loading=null
return false
})
return state.loading
}
const retrySoon=key=>{
if(state.loading||Date.now()<state.retryAt)return
load(state.loaded?[key]:undefined)
}
const known=key=>state.known.has(key)
const get=(key,fallback)=>{
if(state.known.has(key))return has(state.values,key)?copy(state.values[key]):fallback
if(state.withheld.has(key)||!state.loaded)retrySoon(key)
const legacy=legacyValue(key)
return legacy===undefined?fallback:legacy
}
const set=(key,value)=>{
if(!has(legacyReaders,key))return Promise.resolve(undefined)
remember(key,value)
return save(key,value)
}
const subscribe=listener=>{
if(typeof listener==="function")state.listeners.push(listener)
return ()=>{state.listeners=state.listeners.filter(other=>other!==listener)}
}
const ready=()=>state.loading||Promise.resolve(state.loaded)
if(typeof window!=="undefined"&&typeof bridgeCall==="function")load()
return {KEYS,get,set,known,load,ready,subscribe}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaPrefs
