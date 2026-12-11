const MiniTabsCore=(()=>{
const MODES=["icons","active","full"]
const SLACK=10
function neededWidths(fullWidths,iconWidths,gap){
const count=Math.min(fullWidths.length,iconWidths.length)
const sum=(values)=>values.slice(0,count).reduce((total,value)=>total+(Number(value)||0),0)
const gaps=Math.max(0,count-1)*(Number(gap)||0)
const icons=sum(iconWidths)+gaps
const widestLabel=Math.max(0,...fullWidths.slice(0,count).map((width,index)=>(Number(width)||0)-(Number(iconWidths[index])||0)))
return {icons:Math.ceil(icons),active:Math.ceil(icons+widestLabel),full:Math.ceil(sum(fullWidths)+gaps)}
}
function modeFor(available,needed,previous,slack){
const room=Number(available)||0
const margin=slack===undefined?SLACK:Math.max(0,Number(slack)||0)
const current=MODES.indexOf(previous)
const fits=(mode)=>room>=needed[mode]+(current>=0&&MODES.indexOf(mode)>current?margin:0)
return fits("full")?"full":fits("active")?"active":"icons"
}
return {MODES,SLACK,neededWidths,modeFor}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=MiniTabsCore
