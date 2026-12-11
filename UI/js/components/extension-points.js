const LOYA_EXTENSION_POINTS=["projects.tabs","projects.actions","targets.profile_views","targets.workspace_views","settings.cards","chains.toolbar","chains.row_actions"]
const LOYA_EXTENSION_ALIASES={"targets.data_views":"targets.profile_views"}
const LoyaExtensions=(()=>{
const registry=new Map()
function resolve(point){return Object.prototype.hasOwnProperty.call(LOYA_EXTENSION_ALIASES,point)?LOYA_EXTENSION_ALIASES[point]:point}
function known(point){return LOYA_EXTENSION_POINTS.indexOf(point)>=0}
function register(point,spec){
point=resolve(point)
if(!known(point))throw new Error("Unknown extension point: "+point)
if(!spec||typeof spec!=="object"||!spec.id)throw new Error("An extension needs an id")
const list=registry.get(point)||[]
const kept=list.filter((item)=>item.id!==spec.id)
kept.push(Object.assign({order:100},spec))
registry.set(point,kept)
return spec.id
}
function unregister(point,id){
point=resolve(point)
const list=registry.get(point)||[]
registry.set(point,list.filter((item)=>item.id!==id))
}
function list(point){
return (registry.get(resolve(point))||[]).slice().sort((first,second)=>(Number(first.order)||0)-(Number(second.order)||0)||String(first.id).localeCompare(String(second.id)))
}
function mount(point,container,context){
const cleanups=[]
list(point).forEach((spec)=>{
if(typeof spec.mount!=="function")return
try{
const cleanup=spec.mount(container,context)
if(typeof cleanup==="function")cleanups.push(cleanup)
}catch(error){
if(typeof console!=="undefined")console.warn("Extension "+point+"/"+spec.id+" failed",error)
}
})
return ()=>cleanups.forEach((cleanup)=>{try{cleanup()}catch(_){}})
}
function run(point,id,context){
const spec=list(point).find((item)=>item.id===id)
if(!spec||typeof spec.run!=="function")return null
try{return spec.run(context)}catch(error){if(typeof console!=="undefined")console.warn("Extension "+point+"/"+id+" failed",error);return null}
}
return {points:LOYA_EXTENSION_POINTS.slice(),aliases:Object.assign({},LOYA_EXTENSION_ALIASES),register,unregister,list,mount,run}
})()
if(typeof window!=="undefined")window.LoyaExtensions=LoyaExtensions
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaExtensions,LOYA_EXTENSION_POINTS,LOYA_EXTENSION_ALIASES}
