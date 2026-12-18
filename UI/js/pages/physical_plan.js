const PhysicalPlan=(()=>{
const core=typeof PhysicalCore!=="undefined"?PhysicalCore:require("./physical_core.js").PhysicalCore
const MODEL_WALL=1.15
const LABEL_SCALE=20
const NAME_SCALE=46
const ICON_SCALE=9
function num(value){return Math.round(value*10)/10}
function pointsText(points){return points.map((point)=>num(point.x)+","+num(point.y)).join(" ")}
function esc(text){return core.escapeXml(text)}
function pill(x,y,text,className){
const label=String(text).slice(0,48),width=Math.max(22,label.length*6.4+14)
return '<g class="phm-pill '+(className||"")+'"><rect x="'+num(x-width/2)+'" y="'+num(y-9)+'" width="'+num(width)+'" height="18" rx="9"/><text x="'+num(x)+'" y="'+num(y+3.5)+'" text-anchor="middle">'+esc(label)+"</text></g>"
}
function glyph(scene,name,x,y,size,className){return '<use class="phm-glyph '+(className||"")+'" href="#'+core.symbolId(scene.prefix,core.iconName(name)||"item")+'" x="'+num(x-size/2)+'" y="'+num(y-size/2)+'" width="'+num(size)+'" height="'+num(size)+'"/>'}
function itemClass(scene,item,extra){return "phm-item phm-k-"+item.kind+" phm-c-"+core.colorName(item)+(scene.selected.has(item.uid)?" is-selected":"")+(item.source==="ai"?" is-ai":"")+(scene.hover===item.uid?" is-hover":"")+(extra?" "+extra:"")}
function open(scene,item,extra){return '<g class="'+itemClass(scene,item,extra)+'" data-uid="'+esc(item.uid)+'">'}
function projector(scene){return (x,y,z)=>core.viewProject(scene.camera,x,y,z||0)}
function bracket(corner,alongX,alongY,reach){return "M"+num(corner.x+(alongX.x-corner.x)*reach)+" "+num(corner.y+(alongX.y-corner.y)*reach)+"L"+num(corner.x)+" "+num(corner.y)+"L"+num(corner.x+(alongY.x-corner.x)*reach)+" "+num(corner.y+(alongY.y-corner.y)*reach)}
function floorMarkup(scene,project){
const width=core.finite(scene.floor.width_m,30),depth=core.finite(scene.floor.depth_m,18),model=scene.camera.mode==="model"
const corners=[project(0,0),project(width,0),project(width,depth),project(0,depth)]
const shaped=core.floorHasOutline(scene.floor),outline=core.floorOutline(scene.floor),shape=shaped?outline.map((point)=>project(point.x,point.y)):corners
const clip=shaped?' clip-path="url(#'+scene.prefix+'-shape)"':""
let out=""
if(shaped)out+='<clipPath id="'+scene.prefix+'-shape"><polygon points="'+pointsText(shape)+'"/></clipPath><polygon class="phm-floor-bounds" points="'+pointsText(corners)+'"/>'
if(model)out+='<polygon class="phm-slab" points="'+pointsText(outline.map((point)=>project(point.x,point.y,-0.45)))+'"/>'
out+='<polygon class="phm-floor" points="'+pointsText(shape)+'"/>'
if(scene.backdrop&&!model)out+='<image class="phm-backdrop"'+clip+' href="'+esc(scene.backdrop)+'" x="'+num(corners[0].x)+'" y="'+num(corners[0].y)+'" width="'+num(corners[1].x-corners[0].x)+'" height="'+num(corners[3].y-corners[0].y)+'" preserveAspectRatio="none"/>'
const minor=[],major=[]
const fine=scene.camera.scale>=ICON_SCALE
let ruler=""
for(let x=1;x<width;x++){if(x%5&&!fine)continue;const first=project(x,0),second=project(x,depth);(x%5?minor:major).push("M"+num(first.x)+" "+num(first.y)+"L"+num(second.x)+" "+num(second.y));if(!(x%5)&&!model)ruler+='<text class="phm-ruler" x="'+num(first.x)+'" y="'+num(first.y-8)+'" text-anchor="middle">'+x+"</text>"}
for(let y=1;y<depth;y++){if(y%5&&!fine)continue;const first=project(0,y),second=project(width,y);(y%5?minor:major).push("M"+num(first.x)+" "+num(first.y)+"L"+num(second.x)+" "+num(second.y));if(!(y%5)&&!model)ruler+='<text class="phm-ruler" x="'+num(first.x-8)+'" y="'+num(first.y+3)+'" text-anchor="end">'+y+"</text>"}
if(minor.length)out+='<path class="phm-grid"'+clip+' d="'+minor.join("")+'"/>'
if(major.length)out+='<path class="phm-grid phm-grid-major"'+clip+' d="'+major.join("")+'"/>'
out+='<polygon class="phm-floor-edge" points="'+pointsText(shape)+'"/>'
const outer=[project(-0.8,-0.8),project(width+0.8,-0.8),project(width+0.8,depth+0.8),project(-0.8,depth+0.8)]
out+='<path class="phm-bracket" d="'+bracket(outer[0],outer[1],outer[3],0.06)+bracket(outer[1],outer[0],outer[2],0.06)+bracket(outer[2],outer[3],outer[1],0.06)+bracket(outer[3],outer[2],outer[0],0.06)+'"/>'
const mark=project(0,depth+0.8)
out+=ruler+'<text class="phm-floor-size" x="'+num(mark.x+2)+'" y="'+num(mark.y+16)+'">'+esc(width+" x "+depth+" m")+"</text>"
return out
}
function areaMarkup(scene,project,item){
const corners=core.boxCorners(item).map((corner)=>project(corner.x,corner.y)),center=project(item.x+item.w/2,item.y+item.h/2)
const name=String(core.itemData(item).name||"")
let out=open(scene,item)+'<polygon class="phm-area" points="'+pointsText(corners)+'"/>'
if(item.kind==="zone")out+='<path class="phm-bracket phm-zone-mark" d="'+bracket(corners[0],corners[1],corners[3],0.12)+bracket(corners[2],corners[3],corners[1],0.12)+'"/>'
const tag=corners.reduce((best,point)=>point.x+point.y<best.x+best.y?point:best,corners[0])
if(name&&scene.camera.scale>=6)out+=item.kind==="zone"?'<text class="phm-area-name" x="'+num(center.x)+'" y="'+num(center.y+4)+'" text-anchor="middle">'+esc(name.slice(0,40))+"</text>":'<text class="phm-area-name" x="'+num(tag.x+9)+'" y="'+num(tag.y+17)+'">'+esc(name.slice(0,40))+"</text>"
if(scene.selected.has(item.uid))out+='<text class="phm-area-size" x="'+num(center.x)+'" y="'+num(center.y+20)+'" text-anchor="middle">'+esc(item.w+" x "+item.h+" m")+"</text>"
return out+"</g>"
}
function shade(first,second,yaw){
const angle=Math.atan2(second.y-first.y,second.x-first.x)+yaw
return Math.abs(Math.cos(angle))>0.7?"is-lit1":"is-lit2"
}
function prism(scene,project,corners,low,high,className,top){
const sides=[]
for(let index=0;index<corners.length;index++){
const here=corners[index],next=corners[(index+1)%corners.length]
const quad=[project(here.x,here.y,low),project(next.x,next.y,low),project(next.x,next.y,high),project(here.x,here.y,high)]
sides.push({depth:(quad[0].depth+quad[1].depth)/2,markup:'<polygon class="phm-face '+className+" "+shade(here,next,scene.camera.yaw)+'" points="'+pointsText(quad)+'"/>'})
}
sides.sort((first,second)=>first.depth-second.depth)
let out=sides.slice(Math.max(0,sides.length-Math.ceil(sides.length/2)-1)).map((side)=>side.markup).join("")
if(top!==false)out+='<polygon class="phm-face phm-face-top '+className+'" points="'+pointsText(corners.map((corner)=>project(corner.x,corner.y,high)))+'"/>'
return out
}
function wallsMarkup(scene,project,drawables){
const pieces=core.wallPieces(scene.items),model=scene.camera.mode==="model"
const solid=[],windows=[],doors=[]
pieces.forEach((piece)=>{
if(model){
const corners=core.segmentCorners(piece.x1,piece.y1,piece.x2,piece.y2,core.WALL_THICKNESS),centre=project((piece.x1+piece.x2)/2,(piece.y1+piece.y2)/2)
if(piece.kind==="solid")drawables.push({depth:centre.depth,markup:'<g class="phm-wall3">'+prism(scene,project,corners,0,MODEL_WALL,"phm-face-wall")+"</g>"})
else if(piece.kind==="window")drawables.push({depth:centre.depth,markup:'<g class="phm-wall3">'+prism(scene,project,corners,0,MODEL_WALL*0.45,"phm-face-wall")+'<polygon class="phm-face phm-face-glass" points="'+pointsText([project(piece.x1,piece.y1,MODEL_WALL*0.45),project(piece.x2,piece.y2,MODEL_WALL*0.45),project(piece.x2,piece.y2,MODEL_WALL),project(piece.x1,piece.y1,MODEL_WALL)])+'"/></g>'})
else{const first=project(piece.x1,piece.y1),second=project(piece.x2,piece.y2);doors.push("M"+num(first.x)+" "+num(first.y)+"L"+num(second.x)+" "+num(second.y))}
return
}
const first=project(piece.x1,piece.y1),second=project(piece.x2,piece.y2),line="M"+num(first.x)+" "+num(first.y)+"L"+num(second.x)+" "+num(second.y)
if(piece.kind==="solid")solid.push(line)
else if(piece.kind==="window")windows.push(line)
})
if(!model)scene.items.forEach((item)=>{if(item.kind==="door"){const path=doorPath(scene,project,item);if(path)doors.push(path)}})
let out=""
if(solid.length)out+='<path class="phm-wall-glow" d="'+solid.join("")+'"/><path class="phm-wall" d="'+solid.join("")+'"/>'
if(windows.length)out+='<path class="phm-window-base" d="'+windows.join("")+'"/><path class="phm-window" d="'+windows.join("")+'"/>'
if(doors.length)out+='<path class="phm-door'+(model?" phm-door-flat":"")+'" d="'+doors.join("")+'"/>'
return out
}
function doorPath(scene,project,item){
const leaf=core.doorLeaf(item,scene.items)
if(!leaf||leaf.style==="none"||(!leaf.hosted&&!leaf.chosen))return ""
const hinge=project(leaf.hinge.x,leaf.hinge.y),free=project(leaf.free.x,leaf.free.y)
if(leaf.style==="sliding"){
const alongX=(leaf.free.x-leaf.hinge.x)/2,alongY=(leaf.free.y-leaf.hinge.y)/2,baseX=leaf.hinge.x+leaf.normal.x*0.14,baseY=leaf.hinge.y+leaf.normal.y*0.14
const from=project(baseX-alongX,baseY-alongY),to=project(baseX+alongX,baseY+alongY)
return "M"+num(from.x)+" "+num(from.y)+"L"+num(to.x)+" "+num(to.y)
}
const tip=project(leaf.tip.x,leaf.tip.y),reach=Math.hypot(free.x-hinge.x,free.y-hinge.y)
const clockwise=(tip.x-hinge.x)*(free.y-hinge.y)-(tip.y-hinge.y)*(free.x-hinge.x)>0?1:0
return "M"+num(hinge.x)+" "+num(hinge.y)+"L"+num(tip.x)+" "+num(tip.y)+"A"+num(reach)+" "+num(reach)+" 0 0 "+clockwise+" "+num(free.x)+" "+num(free.y)
}
function shapeMarkup(scene,project){
const edit=scene.outline
if(!edit)return ""
const spots=(edit.points||[]).map((point)=>project(point.x,point.y))
let out=""
if(edit.drawing){
if(spots.length>1)out+='<polyline class="phm-shape-draft" points="'+pointsText(spots)+'"/>'
if(edit.cursor&&spots.length){
const last=spots[spots.length-1],at=project(edit.cursor.x,edit.cursor.y),from=edit.points[edit.points.length-1]
out+='<line class="phm-shape-draft phm-shape-next" x1="'+num(last.x)+'" y1="'+num(last.y)+'" x2="'+num(at.x)+'" y2="'+num(at.y)+'"/>'+pill((last.x+at.x)/2,(last.y+at.y)/2-14,core.lengthText(Math.hypot(edit.cursor.x-from.x,edit.cursor.y-from.y)),"phm-pill-measure")
}
spots.forEach((spot,index)=>{out+='<circle class="phm-shape-point'+(index===0&&spots.length>=3?" is-close":"")+'" cx="'+num(spot.x)+'" cy="'+num(spot.y)+'" r="'+(index===0?6:4)+'"/>'})
return out
}
if(spots.length<3)return ""
out+='<polygon class="phm-shape-edit" points="'+pointsText(spots)+'"/>'
spots.forEach((spot,index)=>{const next=spots[(index+1)%spots.length];out+='<circle class="phm-shape-add" data-outline-edge="'+index+'" cx="'+num((spot.x+next.x)/2)+'" cy="'+num((spot.y+next.y)/2)+'" r="4.5"><title>Add a corner here</title></circle>'})
spots.forEach((spot,index)=>{out+='<rect class="phm-handle phm-shape-corner'+(edit.active===index?" is-on":"")+'" data-outline-vertex="'+index+'" x="'+num(spot.x-5)+'" y="'+num(spot.y-5)+'" width="10" height="10" rx="2"><title>Corner '+(index+1)+'</title></rect>'})
return out
}
function lineMarkup(scene,project,item,attached){
const first=project(item.x,item.y),second=project(item.u,item.v)
const coordinates='x1="'+num(first.x)+'" y1="'+num(first.y)+'" x2="'+num(second.x)+'" y2="'+num(second.y)+'"'
let out=open(scene,item)
if(item.kind==="measure"){
const dx=second.x-first.x,dy=second.y-first.y,length=Math.hypot(dx,dy)||1,nx=-dy/length*5,ny=dx/length*5
out+='<line class="phm-measure" '+coordinates+'/><path class="phm-measure-tick" d="M'+num(first.x-nx)+" "+num(first.y-ny)+"L"+num(first.x+nx)+" "+num(first.y+ny)+"M"+num(second.x-nx)+" "+num(second.y-ny)+"L"+num(second.x+nx)+" "+num(second.y+ny)+'"/>'+pill((first.x+second.x)/2,(first.y+second.y)/2,core.lengthText(core.segmentLength(item)),"phm-pill-measure")
}else if(!attached&&(item.kind==="door"||item.kind==="window"))out+='<line class="phm-loose phm-loose-'+item.kind+'" '+coordinates+"/>"
if(scene.selected.has(item.uid))out+='<line class="phm-line-selected" '+coordinates+"/>"
return out+'<line class="phm-hit" '+coordinates+"/></g>"
}
function statusDot(scene,item,x,y){
const status=core.itemStatus(item,core.kindSpec(scene.kinds,item))
return '<circle class="phm-status is-'+status+'" cx="'+num(x)+'" cy="'+num(y)+'" r="4"><title>'+(status==="finding"?"Linked finding":status==="missing"?"Data missing":"All expected data known")+"</title></circle>"
}
function boxMarkup(scene,project,item,drawables){
const spec=core.kindSpec(scene.kinds,item),icon=spec?spec.icon:core.KIND_ICONS[item.kind],centre=core.itemCenter(item),model=scene.camera.mode==="model"
const corners=core.boxCorners(item)
const size=core.clamp(Math.min(item.w,item.h)*scene.camera.scale*0.72,9,22)
const name=String(core.itemData(item).name||"")
const dotted=item.kind==="device"||item.kind==="entry"
let out=open(scene,item)
if(model){
let top=0
core.itemBlocks(item).forEach((block)=>{top=Math.max(top,block.high);out+=prism(scene,project,block.corners,block.low,block.high,"phm-face-"+block.tone)})
const head=project(centre.x,centre.y,top+0.35)
if(scene.lod<2&&(item.kind!=="furniture"||scene.selected.has(item.uid)))out+='<circle class="phm-badge" cx="'+num(head.x)+'" cy="'+num(head.y)+'" r="10"/>'+glyph(scene,icon,head.x,head.y,13)+(dotted?statusDot(scene,item,head.x+8,head.y-8):"")
if(scene.selected.has(item.uid))out+='<polygon class="phm-outline" points="'+pointsText(corners.map((corner)=>project(corner.x,corner.y,0)))+'"/>'
out+="</g>"
drawables.push({depth:project(centre.x,centre.y).depth,markup:out})
return ""
}
const flat=corners.map((corner)=>project(corner.x,corner.y)),middle=project(centre.x,centre.y)
out+='<polygon class="phm-box" points="'+pointsText(flat)+'"/>'
if(scene.lod<2&&scene.camera.scale>=ICON_SCALE)out+=glyph(scene,icon,middle.x,middle.y,size)
if(dotted&&scene.lod<2){const corner=flat.reduce((best,point)=>point.x-point.y>best.x-best.y?point:best,flat[0]);out+=statusDot(scene,item,corner.x,corner.y)}
if(name&&(scene.selected.has(item.uid)||scene.hover===item.uid||(scene.lod<1&&scene.camera.scale>=NAME_SCALE&&item.kind!=="furniture"))){const low=Math.max.apply(null,flat.map((point)=>point.y));out+='<text class="phm-box-name" x="'+num(middle.x)+'" y="'+num(low+13)+'" text-anchor="middle">'+esc(name.slice(0,28))+"</text>"}
return out+"</g>"
}
function cameraMarkup(scene,project,item,segments,drawables){
const model=scene.camera.mode==="model",cone=core.cameraCone(item,segments,scene.lod>1?8:0)
const spec=core.kindSpec(scene.kinds,item)
const shape=(cone.full?cone.points:[cone.origin].concat(cone.points)).map((point)=>project(point.x,point.y))
const base=project(item.x,item.y),head=model?project(item.x,item.y,2.4):base
const angle=core.finite(item.rotation,0)*Math.PI/180,tip=model?project(item.x+Math.cos(angle)*0.6,item.y+Math.sin(angle)*0.6,2.4):project(item.x+Math.cos(angle)*0.01,item.y+Math.sin(angle)*0.01)
const dx=tip.x-head.x,dy=tip.y-head.y,length=Math.hypot(dx,dy)||1
const out=open(scene,item)+'<polygon class="phm-cone" points="'+pointsText(shape)+'"/>'
let top=""
if(model)top+='<line class="phm-stem" x1="'+num(base.x)+'" y1="'+num(base.y)+'" x2="'+num(head.x)+'" y2="'+num(head.y)+'"/>'
top+='<path class="phm-camera-aim" d="M'+num(head.x+dx/length*11)+" "+num(head.y+dy/length*11)+"L"+num(head.x+dx/length*19)+" "+num(head.y+dy/length*19)+'"/><circle class="phm-node" cx="'+num(head.x)+'" cy="'+num(head.y)+'" r="11"/>'+glyph(scene,spec?spec.icon:"camera",head.x,head.y,13)+statusDot(scene,item,head.x+8,head.y-8)
const name=String(core.itemData(item).name||"")
if(name&&(scene.selected.has(item.uid)||scene.hover===item.uid))top+=pill(head.x,head.y-22,name,"phm-pill-name")
if(model){drawables.push({depth:base.depth+0.01,markup:open(scene,item)+top+"</g>"});return out+"</g>"}
return out+top+"</g>"
}
function pinMarkup(scene,project,item){
const model=scene.camera.mode==="model",base=project(item.x,item.y),tip=model?project(item.x,item.y,1.5):base
const centreX=tip.x,centreY=tip.y-25,photo=scene.thumbs?scene.thumbs.get(item.uid):""
const name=String(core.itemData(item).name||"")
let out=open(scene,item)
out+='<ellipse class="phm-ripple" cx="'+num(base.x)+'" cy="'+num(base.y)+'" rx="9" ry="'+(model?4:9)+'"/><ellipse class="phm-pin-base" cx="'+num(base.x)+'" cy="'+num(base.y)+'" rx="3.5" ry="'+(model?1.8:3.5)+'"/>'
if(model)out+='<line class="phm-stem" x1="'+num(base.x)+'" y1="'+num(base.y)+'" x2="'+num(tip.x)+'" y2="'+num(tip.y)+'"/>'
out+='<path class="phm-pin-body" d="M'+num(tip.x)+" "+num(tip.y)+"L"+num(centreX-9)+" "+num(centreY+11.5)+"A14.5 14.5 0 1 1 "+num(centreX+9)+" "+num(centreY+11.5)+'Z"/>'
if(photo&&scene.lod<2)out+='<image class="phm-pin-photo" href="'+esc(photo)+'" x="'+num(centreX-11.5)+'" y="'+num(centreY-11.5)+'" width="23" height="23" preserveAspectRatio="xMidYMid slice" clip-path="url(#'+scene.prefix+'-round)"/><circle class="phm-pin-ring" cx="'+num(centreX)+'" cy="'+num(centreY)+'" r="11.5"/>'
else if(item.kind==="note")out+='<circle class="phm-pin-face" cx="'+num(centreX)+'" cy="'+num(centreY)+'" r="11.5"/>'+glyph(scene,"note",centreX,centreY,13)
else out+='<circle class="phm-pin-face" cx="'+num(centreX)+'" cy="'+num(centreY)+'" r="11.5"/><text class="phm-pin-code" x="'+num(centreX)+'" y="'+num(centreY+3.6)+'" text-anchor="middle">'+esc(core.pinCode(item))+"</text>"
if(item.kind==="pin"&&core.itemStatus(item,core.kindSpec(scene.kinds,item))!=="known")out+=statusDot(scene,item,centreX+11,centreY-10)
if(name&&(scene.selected.has(item.uid)||scene.hover===item.uid||(scene.lod<1&&scene.camera.scale>=LABEL_SCALE)))out+=pill(centreX,centreY-25,name,"phm-pill-name")
return {depth:base.depth+0.02,markup:out+"</g>"}
}
function labelMarkup(scene,project,item){
const spot=project(item.x,item.y),text=String(core.itemData(item).name||"Label").slice(0,60)
return open(scene,item)+'<text class="phm-label-text" x="'+num(spot.x)+'" y="'+num(spot.y+4)+'" text-anchor="middle">'+esc(text)+'</text><rect class="phm-hit-box" x="'+num(spot.x-text.length*3.8-6)+'" y="'+num(spot.y-10)+'" width="'+num(text.length*7.6+12)+'" height="20" rx="4"/></g>'
}
function selectionMarkup(scene,project){
let out=""
scene.items.forEach((item)=>{
if(!scene.selected.has(item.uid))return
if(core.AREA_KINDS.indexOf(item.kind)>=0||(core.BOX_KINDS.indexOf(item.kind)>=0&&scene.camera.mode!=="model"))out+='<polygon class="phm-outline" points="'+pointsText(core.boxCorners(item).map((corner)=>project(corner.x,corner.y)))+'"/>'
if(!scene.handles||scene.selected.size!==1)return
core.handlePoints(item).forEach((handle)=>{
const spot=project(handle.x,handle.y)
out+=handle.id==="rotate"?'<circle class="phm-handle phm-handle-rotate" data-handle="rotate" cx="'+num(spot.x)+'" cy="'+num(spot.y)+'" r="6"><title>Rotate</title></circle>':'<rect class="phm-handle" data-handle="'+handle.id+'" x="'+num(spot.x-5)+'" y="'+num(spot.y-5)+'" width="10" height="10" rx="2"><title>Resize</title></rect>'
})
})
return out
}
function previewMarkup(scene,project){
const preview=scene.preview
if(!preview)return ""
if(preview.shape==="box"){
const corners=[project(preview.x,preview.y),project(preview.x+preview.w,preview.y),project(preview.x+preview.w,preview.y+preview.h),project(preview.x,preview.y+preview.h)],centre=project(preview.x+preview.w/2,preview.y+preview.h/2)
return '<polygon class="phm-preview phm-preview-'+esc(preview.kind)+'" points="'+pointsText(corners)+'"/>'+(preview.label?pill(centre.x,centre.y,preview.label,"phm-pill-measure"):"")
}
if(preview.shape==="line"){
const first=project(preview.x,preview.y),second=project(preview.u,preview.v)
return '<line class="phm-preview phm-preview-'+esc(preview.kind)+'" x1="'+num(first.x)+'" y1="'+num(first.y)+'" x2="'+num(second.x)+'" y2="'+num(second.y)+'"/><circle class="phm-preview-end" cx="'+num(first.x)+'" cy="'+num(first.y)+'" r="3.5"/><circle class="phm-preview-end" cx="'+num(second.x)+'" cy="'+num(second.y)+'" r="3.5"/>'+(preview.label?pill((first.x+second.x)/2,(first.y+second.y)/2-14,preview.label,"phm-pill-measure"):"")
}
if(preview.shape==="point"){const spot=project(preview.x,preview.y);return '<circle class="phm-preview-drop" cx="'+num(spot.x)+'" cy="'+num(spot.y)+'" r="12"/>'+(preview.label?pill(spot.x,spot.y-24,preview.label,"phm-pill-measure"):"")}
if(preview.shape==="marquee")return '<rect class="phm-marquee" x="'+num(Math.min(preview.x1,preview.x2))+'" y="'+num(Math.min(preview.y1,preview.y2))+'" width="'+num(Math.abs(preview.x2-preview.x1))+'" height="'+num(Math.abs(preview.y2-preview.y1))+'"/>'
return ""
}
function youMarkup(scene,project){
if(!scene.you)return ""
const spot=project(scene.you.x,scene.you.y),ahead=project(scene.you.x+Math.cos(scene.you.yaw)*1.2,scene.you.y+Math.sin(scene.you.yaw)*1.2)
return '<g class="phm-you"><line x1="'+num(spot.x)+'" y1="'+num(spot.y)+'" x2="'+num(ahead.x)+'" y2="'+num(ahead.y)+'"/><circle cx="'+num(spot.x)+'" cy="'+num(spot.y)+'" r="5"/></g>'
}
function lodOf(items,scale){const count=(items||[]).length;return count>1200||scale<5?2:count>400||scale<10?1:0}
function render(input){
const scene=Object.assign({selected:new Set(),kinds:[],items:[],prefix:"phm",hover:"",handles:true},input)
scene.lod=scene.lod===undefined?lodOf(scene.items,scene.camera.scale):scene.lod
const project=projector(scene),model=scene.camera.mode==="model"
const ordered=core.sortForPaint(scene.items)
const segments=core.opaqueSegments(scene.items)
const bases=core.baseSegments(scene.items)
const drawables=[]
let flat="",lines="",boxes="",labels=""
ordered.forEach((item)=>{
if(core.AREA_KINDS.indexOf(item.kind)>=0)flat+=areaMarkup(scene,project,item)
else if(core.LINE_KINDS.indexOf(item.kind)>=0){const centre=core.itemCenter(item);const attached=(item.kind==="door"||item.kind==="window")&&bases.some((segment)=>segment.uid!==item.uid&&core.distanceToSegment(centre,segment.x1,segment.y1,segment.x2,segment.y2).distance<=0.35);lines+=lineMarkup(scene,project,item,attached)}
else if(core.BOX_KINDS.indexOf(item.kind)>=0)boxes+=boxMarkup(scene,project,item,drawables)
else if(item.kind==="camera")flat+=cameraMarkup(scene,project,item,segments,drawables)
else if(item.kind==="label")labels+=labelMarkup(scene,project,item)
else if(item.kind==="pin"||item.kind==="note")drawables.push(pinMarkup(scene,project,item))
})
const walls=wallsMarkup(scene,project,drawables)
if(model)drawables.sort((first,second)=>first.depth-second.depth)
const raised=drawables.map((entry)=>entry.markup).join("")
return floorMarkup(scene,project)+flat+walls+lines+boxes+raised+labels+youMarkup(scene,project)+selectionMarkup(scene,project)+shapeMarkup(scene,project)+previewMarkup(scene,project)
}
function defs(prefix){return core.symbolsMarkup(prefix)+'<clipPath id="'+prefix+'-round" clipPathUnits="objectBoundingBox"><circle cx="0.5" cy="0.5" r="0.5"/></clipPath><pattern id="'+prefix+'-dots" width="28" height="28" patternUnits="userSpaceOnUse"><circle class="phm-dot" cx="1.5" cy="1.5" r="1.1"/></pattern>'}
function radar(input){
const floor=input.floor,items=input.items||[],size=input.size||150
const width=core.finite(floor.width_m,30),depth=core.finite(floor.depth_m,18),scale=Math.min(size/width,size/depth),left=(size-width*scale)/2,top=(size-depth*scale)/2
const at=(x,y)=>num(left+x*scale)+" "+num(top+y*scale)
let out=core.floorHasOutline(floor)?'<polygon class="phm-radar-floor" points="'+core.floorOutline(floor).map((point)=>at(point.x,point.y).replace(" ",",")).join(" ")+'"/>':'<rect class="phm-radar-floor" x="'+num(left)+'" y="'+num(top)+'" width="'+num(width*scale)+'" height="'+num(depth*scale)+'"/>'
items.forEach((item)=>{if(core.AREA_KINDS.indexOf(item.kind)>=0)out+='<rect class="phm-radar-area phm-c-'+core.colorName(item)+'" x="'+num(left+item.x*scale)+'" y="'+num(top+item.y*scale)+'" width="'+num(item.w*scale)+'" height="'+num(item.h*scale)+'"/>'})
const walls=core.solidSegments(items).map((piece)=>"M"+at(piece.x1,piece.y1)+"L"+at(piece.x2,piece.y2)).join("")
if(walls)out+='<path class="phm-radar-wall" d="'+walls+'"/>'
items.forEach((item)=>{if(item.kind==="pin")out+='<circle class="phm-radar-pin phm-c-'+core.colorName(item)+'" cx="'+num(left+item.x*scale)+'" cy="'+num(top+item.y*scale)+'" r="2.4"/>'})
if(input.you){
const yaw=input.you.yaw,x=left+input.you.x*scale,y=top+input.you.y*scale,reach=22,spread=0.55
out+='<path class="phm-radar-view" d="M'+num(x)+" "+num(y)+"L"+num(x+Math.cos(yaw-spread)*reach)+" "+num(y+Math.sin(yaw-spread)*reach)+"A"+reach+" "+reach+" 0 0 1 "+num(x+Math.cos(yaw+spread)*reach)+" "+num(y+Math.sin(yaw+spread)*reach)+'Z"/><circle class="phm-radar-you" cx="'+num(x)+'" cy="'+num(y)+'" r="3.4"/>'
}
return {markup:out,scale,left,top,size}
}
function radarPoint(layout,x,y){return {x:(x-layout.left)/layout.scale,y:(y-layout.top)/layout.scale}}
return {MODEL_WALL,render,defs,radar,radarPoint,lodOf,pill}
})()
if(typeof window!=="undefined")window.PhysicalPlan=PhysicalPlan
if(typeof module!=="undefined"&&module.exports)module.exports={PhysicalPlan}
