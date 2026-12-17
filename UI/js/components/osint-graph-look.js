const OGK_FRAME_SCALE=6
const OGK_SPIN_TIME=80
const OGK_SPIN_STEP=0.022
const OGK_SPIN_NODES=160
const OGK_PHOTO_SIZES=[64,128,256,512]
const OGK_PHOTOS_MAX=220
const OGK_GLOWS_MAX=64
const OGK_TICKS=9
const ogk={glows:new Map(),photos:new Map(),turn:0,spinTimer:0,spun:0,titleBoxes:[],titles:new Map()}
function ogkGlow(color){
let sprite=ogk.glows.get(color)
if(sprite)return sprite
if(typeof document==="undefined")return null
if(ogk.glows.size>=OGK_GLOWS_MAX)ogk.glows.clear()
sprite=document.createElement("canvas")
sprite.width=96;sprite.height=96
const context2d=sprite.getContext("2d")
if(!context2d)return null
context2d.fillStyle=color
;[[48,0.05],[40,0.07],[33,0.1],[27,0.14],[22,0.2]].forEach((step)=>{context2d.globalAlpha=step[1];context2d.beginPath();context2d.arc(48,48,step[0],0,Math.PI*2);context2d.fill()})
ogk.glows.set(color,sprite)
return sprite
}
function ogkPhoto(id,image,wanted){
const size=OGK_PHOTO_SIZES.find((step)=>step>=wanted)||OGK_PHOTO_SIZES[OGK_PHOTO_SIZES.length-1]
const key=id+"|"+size
const held=ogk.photos.get(key)
if(held&&held.image===image)return held.canvas
if(ogk.photos.size>=OGK_PHOTOS_MAX)ogk.photos.clear()
const canvas=document.createElement("canvas")
canvas.width=size;canvas.height=size
const context2d=canvas.getContext("2d")
if(!context2d)return null
const wide=image.naturalWidth||image.width||1,tall=image.naturalHeight||image.height||1,side=Math.min(wide,tall)
context2d.beginPath()
context2d.arc(size/2,size/2,size/2,0,Math.PI*2)
context2d.clip()
context2d.imageSmoothingQuality="high"
context2d.drawImage(image,(wide-side)/2,(tall-side)/2,side,side,0,0,size,size)
ogk.photos.set(key,{image,canvas})
return canvas
}
function ogkRing(reach){return Math.max(1.6,reach*0.11)}
function ogkLift(node){
if(!node||node.cluster)return 0
const reach=ogcReach(node)
return node.tier===1?ogkRing(reach)+22:node.tier===2?ogkRing(reach)+9:4
}
function ogkSpins(){return typeof oglMotion==="function"&&oglMotion()&&!(typeof ogs!=="undefined"&&ogs.webkit)}
function ogkDrawNode(context2d,node,reach,color,alpha,scale,detail){
const colors=ogv.colors,tier=node.tier||3,faded=alpha<0.5,ink=faded?colors.dim:color,size=reach*scale,line=ogkRing(reach)
if(!faded&&size>=7){const sprite=ogkGlow(ink);if(sprite){context2d.globalAlpha=alpha*(tier===1?0.95:0.7);const spread=reach*(tier===1?2.5:2.3);context2d.drawImage(sprite,-spread,-spread,spread*2,spread*2)}}
context2d.globalAlpha=alpha
context2d.beginPath()
context2d.arc(0,0,reach,0,Math.PI*2)
context2d.fillStyle=colors.background
context2d.fill()
context2d.fillStyle=ink
context2d.globalAlpha=alpha*(node.root?0.2:0.13)
context2d.fill()
context2d.globalAlpha=alpha
const image=detail&&(detail.thumbs||tier<=2)&&size>=7&&typeof ogsThumbFor==="function"?ogsThumbFor(node):null
const photo=image?ogkPhoto(node.id,image,size*2*ogv.size.ratio):null
if(photo){const inner=reach-line*0.4;context2d.drawImage(photo,-inner,-inner,inner*2,inner*2)}
else{
const wide=reach*(tier===3?1.12:1.02)
const tint=ogvTinted(node.type,ink)
if(tint)context2d.drawImage(tint,-wide/2,-wide/2,wide,wide)
else{const glyph=ogvGlyph(node.type);if(glyph){context2d.save();context2d.scale(wide/24,wide/24);context2d.translate(-12,-12);context2d.strokeStyle=ink;context2d.lineWidth=2;context2d.stroke(glyph);context2d.restore()}}
}
context2d.strokeStyle=ink
context2d.beginPath()
context2d.arc(0,0,reach,0,Math.PI*2)
if(!faded){context2d.globalAlpha=alpha*0.22;context2d.lineWidth=line*2.8;context2d.stroke()}
context2d.globalAlpha=alpha
context2d.lineWidth=line
if(node.confidence==="low")context2d.setLineDash([line*2.2,line*1.6])
context2d.stroke()
context2d.setLineDash([])
const ringed=!faded&&detail&&size>=8&&typeof ogsDrawRing==="function"&&ogsDrawRing(context2d,node,reach+line+0.7,alpha)
context2d.strokeStyle=ink
if(!ringed){context2d.beginPath();context2d.arc(0,0,reach+line+3.5,0,Math.PI*2);context2d.globalAlpha=alpha*0.36;context2d.lineWidth=1;context2d.stroke()}
if(!faded&&tier<=2&&size>=10){
const turn=oocSpin(node.id)+(ogkSpins()?ogk.turn:0)
context2d.beginPath()
context2d.arc(0,0,reach+line+7.5,turn,turn+2.2)
context2d.globalAlpha=alpha*0.82
context2d.lineWidth=1.7
context2d.setLineDash([reach*0.22,reach*0.15])
context2d.stroke()
context2d.setLineDash([])
ogk.spun++
}
if(!faded&&tier===1&&size>=16){
const near=reach+line+11.5,far=near+5
context2d.beginPath()
for(let index=0;index<OGK_TICKS;index++){const turn=-2.75+index*0.17;context2d.moveTo(Math.cos(turn)*near,Math.sin(turn)*near);context2d.lineTo(Math.cos(turn)*(index%4===0?far+2.5:far),Math.sin(turn)*(index%4===0?far+2.5:far))}
context2d.globalAlpha=alpha*0.7
context2d.lineWidth=1.2
context2d.stroke()
context2d.beginPath()
context2d.arc(0,0,reach+line+20,0,Math.PI*2)
context2d.globalAlpha=alpha*0.4
context2d.lineWidth=1.2
context2d.setLineDash([1.3,5.2])
context2d.stroke()
context2d.setLineDash([])
}
context2d.globalAlpha=alpha
if(size>=(photo||tier<=2?9:12)){
const offset=reach*0.72,badge=Math.max(5.2,reach*0.3)
context2d.beginPath()
context2d.arc(offset,offset,badge,0,Math.PI*2)
context2d.fillStyle=colors.background
context2d.fill()
context2d.strokeStyle=ink
context2d.lineWidth=Math.max(1,line*0.5)
context2d.stroke()
const tint=ogvTinted(node.type,ink)
if(tint)context2d.drawImage(tint,offset-badge*0.62,offset-badge*0.62,badge*1.24,badge*1.24)
}
context2d.globalAlpha=alpha
}
function ogkDrawFold(context2d,node,reach,color,alpha,scale){
const colors=ogv.colors,faded=alpha<0.5,ink=faded?colors.dim:color
context2d.globalAlpha=alpha
context2d.beginPath()
context2d.arc(0,0,reach,0,Math.PI*2)
context2d.fillStyle=colors.background
context2d.fill()
context2d.fillStyle=ink
context2d.globalAlpha=alpha*0.2
context2d.fill()
context2d.globalAlpha=alpha
context2d.strokeStyle=ink
context2d.lineWidth=1.5
context2d.setLineDash([3.2,2.6])
context2d.stroke()
context2d.setLineDash([])
if(reach*scale<7)return
context2d.font="700 "+Math.round(reach*0.74)+"px "+(ogv.mono||ogv.font)
context2d.textAlign="center"
context2d.textBaseline="middle"
context2d.fillStyle=colors.text
context2d.fillText("+"+node.count,0,0.5)
if(reach*scale<11)return
context2d.font="600 "+Math.round(Math.max(8,10/Math.max(0.8,scale)))+"px "+ogv.font
context2d.textBaseline="top"
context2d.fillStyle=ink
context2d.fillText(String(node.text||"").replace(/^\+\d+\s+/,"")||oscType(node.type).plural.toLowerCase(),0,reach+4)
}
function ogkTitled(node){
if(!node||node.cluster||!(node.tier<=2))return false
if(typeof ogs!=="undefined"&&ogs.carded&&ogs.carded.has(node.id))return false
return ogv.view.scale>=(node.tier===1?0.2:0.42)
}
function ogkTitleOf(node){
const scale=ogv.view.scale,hero=node.tier===1,grow=Math.max(0.72,Math.min(1.15,scale))
const titleSize=Math.round((hero?15:12)*grow*10)/10,subSize=Math.round((hero?9.5:9)*Math.max(0.9,grow)*10)/10
const given=typeof oglSubOf==="function"?oglSubOf(node):""
const subText=scale>=(hero?0.5:0.8)?(given||(hero?oscType(node.type).label:"")):""
const title=HostGraphLayout.labelText(node.text,hero?32:22)
const sub=subText?oocSpaced(HostGraphLayout.labelText(subText,hero?30:24)):""
const point=ogcToScreen(ogv.view,ogv.positions[node.id])
const top=point[1]+(ogcReach(node)+ogkLift(node))*scale+5
const width=Math.max(title.length*titleSize*0.62,sub?subText.length*subSize*0.9:0)+16
const height=titleSize*1.25+(sub?subSize*1.5:0)
return {id:node.id,hero,title,sub,titleSize,subSize,x:point[0],top,box:{left:point[0]-width/2,top,right:point[0]+width/2,bottom:top+height,owner:node.id,label:true}}
}
function ogkTitles(drawn){
const out=[]
drawn.forEach((node)=>{if(ogkTitled(node)&&ogv.positions[node.id])out.push(ogkTitleOf(node))})
return out
}
function ogkTitleObstacles(drawn){
const shapes=[]
ogkTitles(drawn).forEach((title)=>{
const tall=title.box.bottom-title.box.top,half=tall/2
for(let x=title.box.left+half;x<title.box.right+half;x+=tall)shapes.push({id:"title:"+title.id+":"+shapes.length,x:Math.min(x,title.box.right-half),y:title.box.top+half,radius:half})
})
return shapes
}
function ogkDrawTitles(context2d,drawn,strength){
const colors=ogv.colors
const titles=ogkTitles(drawn)
ogk.titleBoxes=titles.map((title)=>title.box)
context2d.textAlign="center"
context2d.textBaseline="top"
context2d.lineJoin="round"
context2d.strokeStyle=colors.background
titles.forEach((title)=>{
const node=ogv.byId.get(title.id)
const alpha=strength(title.id),faded=alpha<0.5
context2d.globalAlpha=Math.max(0.2,alpha)
context2d.font=(title.hero?"700 ":"600 ")+title.titleSize+"px "+ogv.font
context2d.lineWidth=3.5
context2d.strokeText(title.title,title.x,title.top)
context2d.fillStyle=faded?colors.dim:colors.text
context2d.fillText(title.title,title.x,title.top)
if(!title.sub)return
context2d.font="600 "+title.subSize+"px "+(ogv.mono||"monospace")
context2d.lineWidth=3
const line=title.top+title.titleSize*1.25
context2d.strokeText(title.sub,title.x,line)
context2d.fillStyle=faded?colors.dim:colors[node.type]||colors.other
context2d.fillText(title.sub,title.x,line)
})
context2d.globalAlpha=1
}
function ogkDrawGroup(context2d,group,color,hot,quiet,scale){
const left=group.x-group.halfWidth,top=group.y-group.halfHeight,wide=group.halfWidth*2,tall=group.halfHeight*2
const thin=1/Math.min(1,Math.max(0.3,scale)),arm=Math.min(22*thin,group.halfWidth*0.5,group.halfHeight*0.5)
ogvRoundRect(context2d,left,top,wide,tall,12)
context2d.fillStyle=color
context2d.globalAlpha=(hot?0.085:0.035)*(quiet<1?0.7:1)
context2d.fill()
context2d.strokeStyle=color
context2d.globalAlpha=(hot?0.3:0.1)*quiet
context2d.lineWidth=thin
context2d.stroke()
context2d.beginPath()
;[[left,top,1,1],[left+wide,top,-1,1],[left,top+tall,1,-1],[left+wide,top+tall,-1,-1]].forEach((corner)=>{context2d.moveTo(corner[0]+corner[2]*arm,corner[1]);context2d.lineTo(corner[0],corner[1]);context2d.lineTo(corner[0],corner[1]+corner[3]*arm)})
context2d.globalAlpha=(hot?0.95:0.7)*quiet
context2d.lineWidth=1.8*thin
context2d.stroke()
}
function ogkDrawGroupTab(context2d,group,point,hot,quiet,room){
const colors=ogv.colors,color=colors[group.type]||colors.other
const label=oocSpaced(group.label)
context2d.font="700 9.5px "+ogv.font
const labelWidth=context2d.measureText(label).width
if(labelWidth+16>room&&!hot)return null
const count=labelWidth+52>room&&!hot?"":String(group.count)+(group.folded?" folded":hot&&group.foldable?" fold":"")
context2d.font="700 10px "+(ogv.mono||"monospace")
const countWidth=count?context2d.measureText(count).width+12:0
const width=labelWidth+18+countWidth,left=point[0]+8,top=point[1]-21
context2d.globalAlpha=(hot?1:0.94)*(quiet<1?0.6:1)
ogvRoundRect(context2d,left,top,width,18,5)
context2d.fillStyle=colors.background
context2d.fill()
context2d.fillStyle=color
context2d.globalAlpha*=0.16
context2d.fill()
context2d.globalAlpha=(hot?1:0.8)*(quiet<1?0.6:1)
context2d.strokeStyle=color
context2d.lineWidth=1
context2d.stroke()
context2d.textBaseline="middle"
context2d.textAlign="left"
context2d.font="700 9.5px "+ogv.font
context2d.fillStyle=color
context2d.fillText(label,left+8,top+9.5)
if(count){context2d.font="700 10px "+(ogv.mono||"monospace");context2d.fillStyle=colors.text;context2d.fillText(count,left+14+labelWidth,top+9.5)}
context2d.textBaseline="alphabetic"
return {left,top,right:left+width,bottom:top+18}
}
function ogkDrawBackdrop(context2d,scale,quiet){
const layout=typeof ogo!=="undefined"?ogo.layout:null
if(!layout||!layout.rings.length)return false
const point=ogv.positions[layout.centre]
if(!point)return true
const colors=ogv.colors,plain=typeof ogl!=="undefined"&&ogl.plain
const thin=1/Math.min(1,Math.max(0.3,scale))
context2d.save()
context2d.translate(point[0],point[1])
context2d.strokeStyle=colors.glow||colors.accent
context2d.lineWidth=thin
if(!plain){
const middle=layout.rings.length>1?Math.floor(layout.rings.length/2):-1
const circle=(radius,alpha,dash)=>{context2d.globalAlpha=alpha*quiet;context2d.setLineDash(dash?[6*thin,8*thin]:[]);context2d.beginPath();context2d.arc(0,0,radius,0,Math.PI*2);context2d.stroke()}
circle(layout.rings[0].radius*0.5,0.11,false)
layout.rings.slice(0,8).forEach((ring,position)=>{
const alpha=Math.max(0.08,0.27-position*0.04)
circle(ring.radius,alpha,position===middle)
if(ring.outer>ring.radius+1)circle(ring.outer,alpha*0.6,position===middle)
})
}
if(layout.sectors.length>1){
const near=layout.rings[0].radius*0.62,far=layout.outer+16
context2d.setLineDash([2*thin,7*thin])
context2d.globalAlpha=0.11*quiet
context2d.strokeStyle=colors.dim
context2d.beginPath()
layout.sectors.forEach((sector)=>{context2d.moveTo(Math.cos(sector.from)*near,Math.sin(sector.from)*near);context2d.lineTo(Math.cos(sector.from)*far,Math.sin(sector.from)*far)})
context2d.stroke()
}
context2d.restore()
return true
}
function ogkDrawSectors(context2d,quiet){
const layout=typeof ogo!=="undefined"?ogo.layout:null
if(!layout||layout.sectors.length<2||ogv.view.scale<0.16)return
const centre=ogv.positions[layout.centre]
if(!centre)return
const colors=ogv.colors,radius=layout.outer+48
context2d.textAlign="center"
context2d.textBaseline="middle"
context2d.lineJoin="round"
layout.sectors.forEach((sector)=>{
if(!sector.type)return
const turn=(sector.from+sector.to)/2
const point=ogcToScreen(ogv.view,[centre[0]+Math.cos(turn)*radius,centre[1]+Math.sin(turn)*radius])
if(point[0]<-60||point[1]<-20||point[0]>ogv.size.width+60||point[1]>ogv.size.height+20)return
const label=oocSpaced(oscType(sector.type).plural)+"  "+sector.count
context2d.font="700 9.5px "+ogv.font
context2d.globalAlpha=0.9*(quiet<1?0.5:1)
context2d.lineWidth=3
context2d.strokeStyle=colors.background
context2d.strokeText(label,point[0],point[1])
context2d.fillStyle=colors[sector.type]||colors.other
context2d.fillText(label,point[0],point[1])
})
context2d.globalAlpha=1
}
function ogkDrawPills(context2d,list,special,litEdges){
const view=ogv.view,colors=ogv.colors,positions=ogv.positions
const obstacles=ogk.titleBoxes.slice()
const size=ogvFontSize()
Object.keys(ogv.labels).forEach((id)=>{
const label=ogv.labels[id],spot=positions[id]
if(!spot)return
const point=ogcToScreen(view,spot),wide=label.text.length*size*0.56
const left=label.anchor==="start"?point[0]+label.x:label.anchor==="end"?point[0]+label.x-wide:point[0]+label.x-wide/2
obstacles.push({left,top:point[1]+label.y-size,right:left+wide,bottom:point[1]+label.y+size*0.3,owner:id,label:true})
})
;(ogv.drawnNow||[]).forEach((node)=>{const spot=positions[node.id];if(!spot)return;const point=ogcToScreen(view,spot),reach=(ogcReach(node)+ogkLift(node)*0.5)*view.scale;obstacles.push({left:point[0]-reach,top:point[1]-reach,right:point[0]+reach,bottom:point[1]+reach,owner:node.id,label:false})})
context2d.font="600 10px "+ogv.font
context2d.textAlign="center"
context2d.textBaseline="middle"
const items=[],texts={}
list.forEach((edge)=>{
if(!positions[edge.source]||!positions[edge.target])return
const from=ogcToScreen(view,positions[edge.source]),to=ogcToScreen(view,positions[edge.target])
const length=Math.hypot(to[0]-from[0],to[1]-from[1])
const text=HostGraphLayout.labelText(edge.origin==="cluster"&&edge.count>1?edge.count+" links":edge.label,24)
const width=context2d.measureText(text).width+16
const forced=special.indexOf(edge)>=0
if(!forced&&length<width+40)return
const control=ogcControl(from,to,ogv.bends[edge.id]||0,22*view.scale)
texts[edge.id]={text,width,edge,forced}
items.push({id:edge.id,source:edge.source,target:edge.target,width,height:17,forced,priority:forced?0:litEdges.indexOf(edge)>=0?1:2+(edge.origin==="structural"?2:edge.origin==="derived"?1:0),spots:OOC_PILL_SHARES.map((share)=>oocCurvePoint(from,control,to,share))})
})
const placed=oocPills(items,obstacles)
items.forEach((item)=>{
const spot=placed[item.id],info=texts[item.id]
if(!spot||spot.hidden)return
const ink=typeof oglEdgeInk==="function"?oglEdgeInk(info.edge):colors.edge
context2d.globalAlpha=0.94
context2d.fillStyle=colors.background
ogvRoundRect(context2d,spot.x-info.width/2,spot.y-8.5,info.width,17,8.5)
context2d.fill()
context2d.strokeStyle=ink
context2d.lineWidth=1
context2d.globalAlpha=info.forced?1:0.85
context2d.stroke()
context2d.globalAlpha=1
context2d.fillStyle=colors.text
context2d.fillText(info.text,spot.x,spot.y+0.5)
})
}
function ogkFrameStart(){ogk.spun=0}
function ogkSpinSoon(){
if(ogk.spinTimer||!ogk.spun||ogk.spun>OGK_SPIN_NODES||!ogkSpins())return
ogk.spinTimer=setTimeout(()=>{ogk.spinTimer=0;ogk.turn=(ogk.turn+OGK_SPIN_STEP)%(Math.PI*2);ogvQueue()},OGK_SPIN_TIME)
}
function ogkReset(){ogk.glows=new Map();ogk.photos=new Map();ogk.titleBoxes=[]}
const LoyaOsintLook={state:ogk,drawNode:ogkDrawNode,reset:ogkReset}
if(typeof window!=="undefined")window.LoyaOsintLook=LoyaOsintLook
