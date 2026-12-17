const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const C=require(path.join(ROOT,"UI","js","pages","osint_core.js"))
const G=require(path.join(ROOT,"UI","js","components","osint-graph-core.js"))
const S=require(path.join(ROOT,"UI","js","components","osint-graph-studio-core.js"))
const O=require(path.join(ROOT,"UI","js","components","osint-graph-organize-core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const node=(id,type,extra)=>Object.assign({id,type:type||"person",text:id,label:id,degree:0},extra||{})
const edge=(id,source,target,relation,extra)=>Object.assign({id,source,target,relation:relation||"related_to",label:(relation||"related_to").replace(/_/g," "),origin:"stored",confidence:"unrated"},extra||{})
const order=C.OSC_TYPES.map((type)=>type.id)
const degrees=(nodes,edges)=>{const count={};edges.forEach((item)=>{count[item.source]=(count[item.source]||0)+1;count[item.target]=(count[item.target]||0)+1});nodes.forEach((item)=>{item.degree=count[item.id]||0});return nodes}
const company=()=>{
const nodes=[node("org","organization",{root:true}),node("ann"),node("bob"),node("cy"),node("d1","domain"),node("d2","domain"),node("d3","domain"),node("h1","host"),node("h2","host"),node("m1","email"),node("m2","email"),node("m3","email"),node("a1","account"),node("doc","document"),node("lone","text")]
const edges=[edge("s1","ann","org","works_for",{origin:"structural"}),edge("s2","bob","org","works_for",{origin:"structural"}),edge("s3","cy","org","works_for",{origin:"structural"}),edge("s4","org","d1","owns_domain",{origin:"structural"}),edge("s5","org","d2","owns_domain",{origin:"structural"}),edge("s6","org","d3","owns_domain",{origin:"structural"}),edge("s7","org","m3","has_email",{origin:"structural"}),edge("e1","ann","m1","has_email"),edge("e2","ann","m2","has_email"),edge("e3","ann","m3","has_email"),edge("e4","ann","a1","has_account"),edge("e5","d1","h1","resolves_to"),edge("e6","d1","h2","resolves_to"),edge("e7","bob","doc","authored"),edge("e8","bob","ann","related_to")]
return {nodes:degrees(nodes,edges),edges}
}
const distance=(positions,first,second)=>Math.hypot(positions[first][0]-positions[second][0],positions[first][1]-positions[second][1])
const world=company()
const layout=O.oocRadial(world.nodes,world.edges,{root:"org",order})
eq("layout: every item gets a place and the target sits in the middle",[Object.keys(layout.positions).length,layout.positions.org,layout.centre],[world.nodes.length,[0,0],"org"])
eq("layout: the same graph gives the same places, whatever the order of the input",[O.oocRadial(world.nodes,world.edges,{root:"org",order}).positions,O.oocRadial(world.nodes.slice().reverse(),world.edges.slice().reverse(),{root:"org",order}).positions],[layout.positions,layout.positions])
check("layout: ring 1 holds the items linked to the target, ring 2 their links, each ring further out",["ann","bob","cy","d1","d2","d3"].every((id)=>layout.depths[id]===1)&&["m1","m2","a1","h1","h2","doc"].every((id)=>layout.depths[id]===2)&&layout.rings.length===2&&layout.rings[1].radius>layout.rings[0].outer+60&&["ann","d1"].every((id)=>Math.abs(distance(layout.positions,id,"org")-layout.rings[0].radius)<1))
eq("layout: an item of the target that also hangs on a stronger neighbour sits next to that neighbour",[layout.parents.m3,layout.depths.m3],["ann",2])
check("layout: related items stay close, a child is nearer to its parent than to another branch",distance(layout.positions,"m1","ann")<distance(layout.positions,"m1","d1")&&distance(layout.positions,"h1","d1")<distance(layout.positions,"h1","ann"))
eq("layout: the first ring is cut into sectors by type, in the order of the app, with the size of each branch",layout.sectors.map((sector)=>sector.type+":"+sector.count+":"+sector.members.length),["person:8:3","domain:5:3",":1:1"])
check("layout: sectors do not interleave and cover the ring once",layout.sectors.every((sector,position)=>sector.to>sector.from&&(position===0||Math.abs(sector.from-layout.sectors[position-1].to)<1e-9))&&Math.abs(layout.sectors[layout.sectors.length-1].to-layout.sectors[0].from-Math.PI*2)<1e-9)
check("layout: an item with no link still gets a place on the first ring, after the linked ones",layout.depths.lone===1&&layout.sectors[layout.sectors.length-1].members.join()==="lone")
eq("layout: no two items overlap",O.oocOverlaps(layout.positions,world.nodes,{pad:40}),[])
const crowd=(()=>{
const nodes=[node("r","organization",{root:true})],edges=[]
for(let index=0;index<2000;index++){
nodes.push(node("n"+index,["person","email","domain","host"][index%4],{radius:index%97===0?36:14}))
edges.push(edge("e"+index,index<40?"r":"n"+(index%40),"n"+index,"related_to",{origin:index<40?"structural":"stored"}))
if(index%7===0&&index>50)edges.push(edge("x"+index,"n"+index,"n"+((index*13)%2000)))
}
return {nodes:degrees(nodes,edges),edges}
})()
const wide=O.oocRadial(crowd.nodes,crowd.edges,{root:"r",order})
check("layout: 2001 items with big and small ones are all placed without an overlap",Object.keys(wide.positions).length===2001&&O.oocOverlaps(wide.positions,crowd.nodes,{pad:30}).length===0)
check("layout: a crowded ring grows into rows, it does not push the radius out of sight",wide.rings[1].rows>1&&wide.outer<8000,JSON.stringify(wide.rings))
eq("layout: the busy graph is steady too",O.oocRadial(crowd.nodes,crowd.edges,{root:"r",order}).positions,wide.positions)
const chain=(()=>{const nodes=[],edges=[];for(let index=0;index<900;index++){nodes.push(node("c"+index));if(index)edges.push(edge("l"+index,"c"+(index-1),"c"+index))}return {nodes:degrees(nodes,edges),edges}})()
check("layout: a chain of 900 items is placed without a stack overflow",Object.keys(O.oocRadial(chain.nodes,chain.edges,{}).positions).length===900)
eq("layout: without a target the most connected item is the centre, an empty graph gives nothing",[O.oocRadial([node("a"),node("b"),node("c")],[edge("1","a","b"),edge("2","b","c")],{}).centre,O.oocRadial([],[],{}).positions],["b",{}])
const centred=O.oocRadial(world.nodes,world.edges,{root:"org",centre:"ann",order})
eq("layout: another centre takes the middle and its own links the first ring",[centred.positions.ann,centred.depths.org,centred.depths.m1,centred.depths.d1],[[0,0],1,1,2])
const pinned=O.oocWithPins(layout,{ann:[900,-40],ghost:[1,1],bob:["x",2]})
eq("pins: a pinned item keeps its own place, the rest keep the layout, bad pins are ignored",[pinned.positions.ann,pinned.positions.bob,pinned.positions.ghost,layout.positions.ann[0]!==900],[[900,-40],layout.positions.bob,undefined,true])
const inner=O.oocRadial(world.nodes.filter((item)=>["ann","m1","m2","a1","org"].indexOf(item.id)>=0),world.edges.filter((item)=>["e1","e2","e4","s1"].indexOf(item.id)>=0),{root:"org",centre:"ann",order})
const halo=O.oocHalo(inner,layout.positions)
check("focus layout: the focused item is the centre, its set sits on its rings and everything else is kept outside them",halo.positions.ann.join()==="0,0"&&["m1","m2","a1","org"].every((id)=>Math.hypot(halo.positions[id][0],halo.positions[id][1])<=inner.outer)&&["bob","d1","h1","doc"].every((id)=>Math.hypot(halo.positions[id][0],halo.positions[id][1])>inner.outer+100)&&Object.keys(halo.positions).length===world.nodes.length)
const leafy=(()=>{
const nodes=[node("org","organization",{root:true}),node("ann"),node("bob"),node("solo","email"),node("pair1","phone"),node("pair2","phone")],edges=[edge("s1","ann","org","works_for",{origin:"structural"}),edge("s2","bob","org","works_for",{origin:"structural"}),edge("b1","bob","solo","has_email"),edge("p1","pair1","pair2","same_as"),edge("k1","ann","bob","related_to")]
for(let index=0;index<15;index++){nodes.push(node("mail"+index,"email",{review:index===3}));edges.push(edge("m"+index,"ann","mail"+index,"has_email",{category:"identity"}));if(index<4)edges.push(edge("ms"+index,"mail"+index,"org","has_email",{origin:"structural"}))}
for(let index=0;index<3;index++){nodes.push(node("acc"+index,"account"));edges.push(edge("a"+index,"ann","acc"+index,"has_account"))}
for(let index=0;index<5;index++){nodes.push(node("dom"+index,"domain"));edges.push(edge("d"+index,"org","dom"+index,"owns_domain",{origin:"structural"}))}
return {nodes,edges}
})()
const plural=(type)=>C.oscType(type).plural
const folded=O.oocLeafFold(leafy.nodes,leafy.edges,{root:"org",plural})
const mailBadge=folded.badges.find((item)=>item.type==="email")
eq("fold: items with one link fold into a badge on their parent, by kind, with the count in the name",[folded.badges.map((item)=>item.text+"@"+item.parent).sort(),folded.count,mailBadge.count,mailBadge.members.length,mailBadge.cluster&&mailBadge.fold&&mailBadge.review],[["+15 emails@ann","+3 accounts@ann"],18,15,15,true])
check("fold: the folded items leave the view and one counted link joins the badge to its parent",folded.nodes.length===leafy.nodes.length-18+2&&!folded.nodes.some((item)=>/^mail|^acc/.test(item.id))&&folded.edges.filter((item)=>item.fold).map((item)=>item.source+">"+item.count).sort().join()==="ann>15,ann>3"&&!folded.edges.some((item)=>/^mail|^acc/.test(item.source)||/^mail|^acc/.test(item.target)))
check("fold: a lone single link, a pair that only knows each other and the items of the target itself stay as they are",["solo","pair1","pair2","dom0","dom4","bob"].every((id)=>folded.nodes.some((item)=>item.id===id))&&folded.edges.some((item)=>item.id==="p1"))
eq("fold: a search hit or a selected item opens its whole group, the other groups stay folded",(()=>{const result=O.oocLeafFold(leafy.nodes,leafy.edges,{root:"org",plural,keep:new Set(["mail7"])});return [result.badges.map((item)=>item.text),result.nodes.filter((item)=>/^mail/.test(item.id)).length,result.count]})(),[["+3 accounts"],15,3])
eq("fold: a badge that was clicked open stays open, a higher minimum folds less, nothing to fold changes nothing",[O.oocLeafFold(leafy.nodes,leafy.edges,{root:"org",plural,open:new Set([mailBadge.id])}).count,O.oocLeafFold(leafy.nodes,leafy.edges,{root:"org",plural,min:4}).badges.length,O.oocLeafFold([node("a"),node("b")],[edge("1","a","b")],{}).nodes.length,folded.possible.length],[3,1,2,2])
const foldedLayout=O.oocRadial(degrees(folded.nodes,folded.edges),folded.edges,{root:"org",order,radius:G.ogcRadius})
check("organize: the folded view is what gets a place, badges next to their parent, folded items none",foldedLayout.positions[mailBadge.id]&&!foldedLayout.positions.mail3&&foldedLayout.parents[mailBadge.id]==="ann"&&O.oocOverlaps(foldedLayout.positions,folded.nodes,{radius:G.ogcRadius,pad:30}).length===0)
const groups={a1:"A",a2:"A",a3:"A",b1:"B",b2:"B",b3:"B",c1:"C",r:""}
const bundleEdges=[edge("1","a1","b1","has_email"),edge("2","a2","b2","has_email"),edge("3","b3","a3","related_to"),edge("4","a1","b2","has_email"),edge("5","a1","c1"),edge("6","a2","c1"),edge("7","a1","a2"),edge("8","r","b1","works_for",{origin:"structural"}),edge("9","a3","b3","x",{origin:"cluster",count:9}),edge("10","r","a1")]
const bundles=O.oocBundles(bundleEdges,(id)=>groups[id],{root:"r"})
eq("bundles: four or more links between the same two groups become one band with a count, fewer stay single",[bundles.bands.map((band)=>band.first+"-"+band.second+":"+band.count),Array.from(bundles.banded.keys()).sort(),bundles.count,bundles.bands[0].relations],[["A-B:4"],["1","2","3","4"],4,{has_email:3,related_to:1}])
eq("bundles: links of the target, links inside one group and already folded links are never bundled",["5","7","8","9","10"].map((id)=>bundles.banded.has(id)),[false,false,false,false,false])
const line=O.oocBandLine(bundles.bands[0],{a1:[0,0],a2:[0,20],a3:[0,40],b1:[100,0],b2:[100,20],b3:[100,40]})
eq("bundles: the band runs between the middles of its ends and grows with the count",[line.from.map(Math.round),line.to.map(Math.round),line.width>2.5&&line.width<=10.5,O.oocBandLine(bundles.bands[0],{})],[[0,15],[100,20],true,null])
eq("bundles: the hover text names both sides and counts each kind of link",O.oocBandText(bundles.bands[0],{A:"People",B:"Emails"},(relation)=>relation.replace(/_/g," ")),"4 links between People and Emails: has email 3, related to 1")
const branch=O.oocBranches(layout.parents,layout.depths,"org")
eq("bundles: without group boxes the group of an item is its branch of the target, single items have none",[branch.m1,branch.ann,branch.h2,branch.d1,branch.cy,branch.lone,branch.org],["ann","ann","d1","d1","","",undefined])
const reach=O.oocFocus(world.edges,"ann",1,"org")
eq("focus: one hop is the item and its direct neighbours",Array.from(reach.keys()).sort(),["a1","ann","bob","m1","m2","m3","org"])
const reachTwo=O.oocFocus(world.edges,"ann",2,"org")
check("focus: two hops add the neighbours of the neighbours, but never the whole graph through the target",reachTwo.get("doc")===2&&!reachTwo.has("d1")&&!reachTwo.has("cy")&&reachTwo.size===8)
eq("focus: from the target itself the links of the target count, more than two hops are capped",[O.oocFocus(world.edges,"org",1,"org").has("d1"),O.oocFocus(world.edges,"ann",9,"org").size,O.oocFocus(world.edges,"",1,"org").size],[true,8,0])
eq("focus: F goes one hop, two hops, then back to everything, another item starts again",[O.oocFocusNext(null,"ann"),O.oocFocusNext({id:"ann",hops:1},"ann"),O.oocFocusNext({id:"ann",hops:2},"ann"),O.oocFocusNext({id:"ann",hops:2},"bob"),O.oocFocusNext(null,"")],[{id:"ann",hops:1},{id:"ann",hops:2},null,{id:"bob",hops:1},null])
const fades=[0.1,0.3,0.36,0.41,0.47,0.52,1].map(O.oocFade)
check("zoom detail: small items are gone when zoomed out, fully there when zoomed in, and fade in between without a jump",fades[0]===0&&fades[1]===0&&fades[5]===1&&fades[6]===1&&fades.every((value,position)=>position===0||(value>=fades[position-1]&&value-fades[position-1]<0.45))&&fades[3]>0.3&&fades[3]<0.7,JSON.stringify(fades))
eq("zoom detail: the target, folded groups, hubs and the larger tiers always stay",[O.oocSmall(node("a","email",{degree:1}),3),O.oocSmall(node("a","email",{degree:5}),3),O.oocSmall(node("a","person",{degree:1,tier:2}),3),O.oocSmall(node("a","organization",{root:true}),3),O.oocSmall(node("a","email",{cluster:true}),3),O.oocHubDegree(world.nodes),O.oocHubDegree(Array.from({length:400},(_,index)=>node("n"+index,"email",{degree:index%9})))],[true,false,false,false,false,3,7])
eq("guard: above 150 links folding, bundling and zoom detail switch on by themselves",[O.oocGuard(150,{}),O.oocGuard(151,{}),O.oocGuard(40,null)],[{busy:false,fold:false,bundle:false,lod:false},{busy:true,fold:true,bundle:true,lod:true},{busy:false,fold:false,bundle:false,lod:false}])
eq("guard: a switch set by hand wins over the guard, in both directions",[O.oocGuard(900,{fold:false,bundle:false,lod:false}),O.oocGuard(10,{fold:true,bundle:null,lod:null}),O.oocGuard(300,{fold:null,bundle:false,lod:null},500)],[{busy:true,fold:false,bundle:false,lod:false},{busy:false,fold:true,bundle:false,lod:false},{busy:false,fold:false,bundle:false,lod:false}])
eq("guard: the status line says what was done",[O.oocCrowdText({busy:true,folded:167,bundled:31,tidy:true}),O.oocCrowdText({busy:true,folded:1,bundled:0,tidy:true}),O.oocCrowdText({busy:true,folded:0,bundled:0,tidy:false}),O.oocCrowdText({busy:true,folded:0,bundled:0,tidy:true}),O.oocCrowdText({busy:false,folded:9,bundled:9})],["Busy graph: folded 167 items, bundled 31 links","Busy graph: folded 1 item","Busy graph: everything shown","Busy graph: small items appear as you zoom in",""])
const cast=[node("org","organization",{root:true,degree:9}),node("boss","person",{degree:5}),node("face","person",{degree:1}),node("plain","person",{degree:1}),node("hub","domain",{degree:6}),node("pic","image",{degree:1}),node("mail","email",{degree:1}),node("grp","email",{cluster:true,count:9})]
const tiers=O.oocTiers(cast,{photo:(item)=>item.id==="face"||item.id==="pic"})
eq("tiers: the target, well linked people and people with a photo are heroes, hubs and photos medium, the rest small",["org","boss","face","plain","hub","pic","mail","grp"].map((id)=>tiers.get(id)),[1,1,1,2,2,2,3,undefined])
eq("tiers: the focused item becomes a hero, the heroes are capped so a big graph keeps a few",[O.oocTiers(cast,{focus:"mail"}).get("mail"),Array.from(O.oocTiers(Array.from({length:300},(_,index)=>node("p"+index,"person",{degree:6})),{}).values()).filter((tier)=>tier===1).length],[1,12])
cast.forEach((item)=>{item.tier=tiers.get(item.id)||3})
check("tiers: a hero is about 2.5 to 3 times a small item, a medium one in between, a node without a tier keeps its old size",(()=>{const small=G.ogcRadius(cast[6]),hero=G.ogcRadius(cast[1]),medium=G.ogcRadius(cast[4]);return hero/small>=2.5&&hero/small<=3.1&&medium>small&&medium<hero&&G.ogcRadius(cast[0])>hero&&G.ogcRadius(node("x","organization",{root:true}))===G.OGC_ROOT_RADIUS&&G.ogcRadius(node("f","email",{cluster:true,fold:true,count:15}))<G.ogcRadius(node("c","email",{cluster:true,count:15}))})())
eq("tiers: the room an item needs grows with its size",[O.oocFoot(13),O.oocFoot(22),O.oocFoot(36)],[54,66,80])
const boxesOverlap=(first,second)=>first.left<second.right&&first.right>second.left&&first.top<second.bottom&&first.bottom>second.top
const pillAt=(spot,width)=>({left:spot.x-width/2,top:spot.y-8.5,right:spot.x+width/2,bottom:spot.y+8.5})
const spotsOn=(y)=>O.OOC_PILL_SHARES.map((share)=>O.oocCurvePoint([0,y],[200,y],[400,y],share))
const pillItems=[{id:"p1",source:"a",target:"b",width:60,height:17,priority:2,spots:spotsOn(0)},{id:"p2",source:"a",target:"c",width:60,height:17,priority:2,spots:spotsOn(4)},{id:"p3",source:"a",target:"d",width:60,height:17,priority:3,spots:[[200,2]]},{id:"p4",source:"x",target:"y",width:60,height:17,priority:0,forced:true,spots:[[100,60]]}]
const title={left:60,top:40,right:140,bottom:80,owner:"z",label:true}
const pills=O.oocPills(pillItems,[title])
check("pills: two labels on the same spot do not overlap, the second slides along its curve",!pills.p1.hidden&&!pills.p2.hidden&&pills.p1.x===200&&pills.p2.x!==200&&!boxesOverlap(pillAt(pills.p1,60),pillAt(pills.p2,60)))
eq("pills: a label with no free spot is hidden, the hovered one is always shown",[pills.p3,pills.p4],[{hidden:true},{x:100,y:60}])
check("pills: a label never covers the title of a node, not even of its own ends",(()=>{const result=O.oocPills([{id:"q",source:"n",target:"m",width:50,height:17,priority:1,spots:[[100,50],[100,120]]}],[{left:60,top:40,right:140,bottom:80,owner:"n",label:true}]);return result.q.y===120})())
check("pills: 40 labels on crossing links end up with no overlap at all",(()=>{const items=Array.from({length:40},(_,index)=>({id:"k"+index,source:"s"+index,target:"t"+index,width:64,height:17,priority:2,spots:O.OOC_PILL_SHARES.map((share)=>O.oocCurvePoint([0,index*6],[150,90],[300,240-index*6],share))}));const result=O.oocPills(items,[]);const shown=items.filter((item)=>!result[item.id].hidden).map((item)=>pillAt(result[item.id],64));return shown.length>=4&&shown.length<40&&shown.every((box,position)=>shown.every((other,index)=>index===position||!boxesOverlap(box,other)))})())
const click=(target,extra)=>O.oocClick(Object.assign({target},extra||{}))
eq("click: one click lights an item up, a double click or Shift click opens its card, Ctrl click picks",[click("node"),click("node",{double:true}),click("node",{shift:true}),click("node",{ctrl:true}),click("node",{ctrl:true,double:true})],["highlight","open","open","pick","none"])
eq("click: links follow the same rule, empty space clears, a double click on empty space zooms",[click("edge"),click("edge",{double:true}),click("edge",{shift:true}),click("empty"),click("empty",{double:true}),click("band"),click("band",{double:true})],["link-highlight","link-open","link-open","clear","zoom","band","none"])
eq("click: folded badges unfold, groups open, path picking keeps its meaning",[click("node",{fold:true,cluster:true}),click("node",{cluster:true}),click("node",{cluster:true,double:true}),click("node",{pathArmed:true}),click("node",{pathOn:true,shift:true}),click("node",{pathOn:true}),click("group")],["unfold","group","none","path-set","path-set","highlight","group"])
eq("keys: Enter shows the summary, Shift and Enter the card",[O.oocKey({key:"Enter"}),O.oocKey({key:"Enter",shift:true}),O.oocKey({key:"Enter",cluster:true,fold:true}),O.oocKey({key:"a"})],["highlight","open","unfold","none"])
eq("summary: the description wins, then the note, long text is cut",[O.oocSummary({description:"  Runs the lab  network. ",note:"x",kind:"Person"}),O.oocSummary({note:"Seen at the gate"}),O.oocSummary({description:"a".repeat(400)}).length],["Runs the lab network.","Seen at the gate",220])
eq("summary: without one it is written from the facts and the links",[O.oocSummary({kind:"Person",sub:"Head of Security",facts:["High confidence","needs review"],links:7,near:["a","b","c","d","e"]}),O.oocSummary({kind:"Email",links:0}),O.oocSummary({kind:"Host",links:1,near:["vpn"]})],["Person, Head of Security. High confidence. needs review. 7 links in this view: a, b, c and 2 more.","Email. No links in this view yet.","Host. 1 link in this view: vpn."])
eq("summary: a link reads as A relation B",[O.oocLinkTitle("Mara","has email","m@x"),O.oocLinkTitle("","","b")],["Mara has email m@x","Hidden item related to b"])
const screen={width:800,height:500},box={width:268,height:110}
const sides=[[400,250],[700,250],[790,20],[5,490],[400,480]].map((point)=>O.oocPopSide(point,screen,box,30))
check("popover: it sits beside the item on the side with room and never leaves the stage",sides[0].side==="right"&&sides[1].side==="left"&&sides.every((spot)=>spot.left>=8&&spot.top>=8&&spot.left+box.width<=screen.width-8&&spot.top+box.height<=screen.height-8),JSON.stringify(sides))
const before=O.oocArrangement({b:[10.04,5],a:[1,2],bad:["x",1]},{a:[1,2]})
const after=O.oocArrangement({a:[0,0],b:[200,0]},{})
const entry=O.oocOrganizeEntry(before,after,{scope:"all",count:2})
eq("history: one entry holds every place before and after, with the pins and the not pinned state",[entry,S.ogsEntryLabel(entry)],[{kind:"organize",label:"auto organize",scope:"all",count:2,before:{positions:{a:[1,2],b:[10,5]},pins:{a:[1,2]}},after:{positions:{a:[0,0],b:[200,0]},pins:{}}},"auto organize"])
eq("history: nothing moved means no entry",[O.oocOrganizeEntry(before,O.oocArrangement({a:[1,2],b:[10.04,5]},{a:[1,2]})),O.oocOrganizeEntry(null,after)],[null,null])
check("history: undo gives back exactly the places of before, redo the organized ones, also after several rounds and mixed with other steps",(()=>{
const history=S.ogsHistory()
const state={pins:{ann:[900,-40],m1:[5,5]}}
const places=()=>O.oocWithPins(O.oocRadial(world.nodes,world.edges,{root:"org",order}),state.pins).positions
const organize=()=>{const was=O.oocArrangement(places(),state.pins);state.pins={};const made=O.oocOrganizeEntry(was,O.oocArrangement(places(),state.pins),{scope:"all"});if(made)history.push(made);return made}
const apply=(item,forward)=>{if(item.kind==="organize")state.pins=JSON.parse(JSON.stringify((forward?item.after:item.before).pins));else state.pins[item.id]=forward?item.to:item.from}
const undo=()=>{const item=history.takeUndo();apply(item,false);history.putUndone(item)}
const redo=()=>{const item=history.takeRedo();apply(item,true);history.putDone(item)}
const messy=O.oocArrangement(places(),state.pins)
const first=organize()
const tidy=O.oocArrangement(places(),state.pins)
if(!first||O.oocSame(messy,tidy)||!O.oocSame(first.before,messy)||!O.oocSame(first.after,tidy))return false
undo()
if(!O.oocSame(O.oocArrangement(places(),state.pins),messy)||!history.canRedo()||history.canUndo())return false
redo()
if(!O.oocSame(O.oocArrangement(places(),state.pins),tidy)||organize()!==null)return false
history.push({kind:"move",id:"bob",from:undefined,to:[-300,300]});state.pins.bob=[-300,300]
const moved=O.oocArrangement(places(),state.pins)
organize()
if(history.size()!==3||!O.oocSame(O.oocArrangement(places(),state.pins),tidy))return false
undo()
if(!O.oocSame(O.oocArrangement(places(),state.pins),moved))return false
undo();delete state.pins.bob;undo()
if(!O.oocSame(O.oocArrangement(places(),state.pins),messy))return false
redo();redo();redo()
return O.oocSame(O.oocArrangement(places(),state.pins),tidy)&&!history.canRedo()
})())
eq("text: the status line and the toast",[O.oocOrganizeText(35),O.oocOrganizeText(1),O.oocOrganizeText(35,"This profile is archived"),O.oocOrganizeText(0)],["Organized 35 items. Ctrl+Z to undo.","Organized 1 item. Ctrl+Z to undo.","Organized 35 items. Not saved: This profile is archived.","Nothing to organize"])
const sources={core:read("UI","js","components","osint-graph-organize-core.js"),organize:read("UI","js","components","osint-graph-organize.js"),look:read("UI","js","components","osint-graph-look.js"),graph:read("UI","js","components","osint-graph.js"),studio:read("UI","js","components","osint-graph-studio.js"),layers:read("UI","js","components","osint-graph-layers.js"),planes:read("UI","js","components","osint-graph-planes.js"),view:read("UI","js","pages","osint_view.js"),detail:read("UI","js","pages","osint_detail.js"),css:read("UI","css","pages","osint_studio2.css"),html:read("UI","windows","main.html")}
check("wiring: the three scripts load after the layers, the core first",(()=>{const spot=(name)=>sources.html.indexOf('<script src="../js/components/'+name+'"></script>');return spot("osint-graph-layers.js")>0&&spot("osint-graph-organize-core.js")>spot("osint-graph-layers.js")&&spot("osint-graph-organize.js")>spot("osint-graph-organize-core.js")&&spot("osint-graph-look.js")>spot("osint-graph-organize.js")})())
check("wiring: Auto organize is a visible button with icon and label, in Tools, in the Graph menu and on Shift+O",/dom\.organize=osvButton\("osl-view oso-organize","Organize","oso-organize"/.test(sources.organize)&&/dom\.switch\.insertBefore\(dom\.organize/.test(sources.organize)&&/ogvToolButton\("organize","Auto organize","oso-organize"/.test(sources.organize)&&/\{id:"organize",label:"Auto organize",icon:"oso-organize",hint:"Shift\+O"\}/.test(sources.organize)&&/concat\(typeof ogoMenuItems==="function"\?ogoMenuItems\(\):\[\]\)/.test(sources.studio)&&/\(key==="o"\|\|key==="O"\)&&event\.shiftKey&&typeof ogoOrganize==="function"/.test(sources.graph))
check("wiring: Shift+O does not take a key the graph already used",!/key==="o"/.test(sources.studio+sources.layers+sources.planes)&&(sources.graph.match(/key==="o"/g)||[]).length===1)
check("wiring: organize records one history entry, the studio undoes and redoes it without a reload",/ogs\.history\.push\(entry\)/.test(sources.organize)&&(sources.organize.match(/history\.push/g)||[]).length===1&&/if\(entry\.kind==="organize"\)return ogoApply\(entry,false\)/.test(sources.studio)&&/if\(entry\.kind==="organize"\)return ogoApply\(entry,true\)/.test(sources.studio)&&/entry\.kind!=="move"&&entry\.kind!=="organize"&&entry\.kind!=="frame"/.test(sources.studio))
check("wiring: the tween is the one of the layout, so Motion: Reduce gets none, and the pins go through the usual save",/const animate=moved&&known&&!ogvReducedMotion\(\)/.test(sources.graph)&&/ogvLayout\(\)\nogvFit\(false,false\)/.test(sources.organize)&&/if\(scope==="all"&&!reason\)ogvSavePinsSoon\(\)/.test(sources.organize)&&/if\(ogvReducedMotion\(\)\)\{ogv\.move=null/.test(sources.organize))
check("gates: an archived profile or a layout that is not stored is never saved, and the message says why",/if\(typeof ogoSaveReason==="function"&&ogoSaveReason\(\)\)return Promise\.resolve\(false\)/.test(sources.graph)&&/if\(!ogv\.graph\.storable\)return "this layout is kept for this session only"/.test(sources.organize)&&/oscManageReason\(access\)/.test(sources.organize)&&/oocOrganizeText\(count,reason\)/.test(sources.organize)&&/showToast\(text,reason\?"warning":"success"\)/.test(sources.organize))
check("view states: folding, bundling, zoom detail, focus and group boxes never write history",(()=>{const body=(name)=>{const start=sources.organize.indexOf("function "+name+"(");return sources.organize.slice(start,sources.organize.indexOf("\nfunction ",start+10))};return ["ogoTool","ogoSetFocus","ogoUnfold","ogoCrowdToggle","ogoFold"].every((name)=>body(name).length>40&&!/history/.test(body(name)))})())
check("wiring: the default layout is the rings around the target, pins on top, a focused layer and a focused item use it too",/const layout=\(typeof ogoLayoutFor==="function"\?ogoLayoutFor\(\):null\)\|\|\(typeof oglLayoutFor==="function"\?oglLayoutFor\(\):null\)\|\|ogcGroupLayout\(/.test(sources.graph)&&/return scope==="all"\?oocWithPins\(layout,ogv\.pins\):layout/.test(sources.organize)&&/if\(ogo\.boxes&&scope==="all"\)return null/.test(sources.organize)&&/oocHalo\(inner,/.test(sources.organize))
check("wiring: folding runs before the type groups and the layout, a search hit and the selection are kept open",/const tidy=typeof ogoFold==="function"\?ogoFold\(layered\):layered\nconst fold=ogcFoldTypes\(tidy\.nodes,ogv\.fold\)/.test(sources.graph)&&/if\(matches\)matches\.forEach\(\(id\)=>keep\.add\(id\)\)/.test(sources.organize)&&/if\(ogv\.selected\)keep\.add\(ogv\.selected\)/.test(sources.organize))
check("wiring: F focuses when an item is selected and fits otherwise, Esc leaves, the Details card has the button",/if\(key==="f"\|\|key==="F"\)\{take\(\);if\(!\(typeof ogoFocusKey==="function"&&ogoFocusKey\(\)\)\)ogvFit\(true\);return\}/.test(sources.graph)&&/if\(typeof ogoEscape==="function"&&osvState\.mode==="graph"&&ogoEscape\(\)\)return true/.test(sources.view)&&/action\("focus","Focus","oso-focus"/.test(sources.detail)&&/if\(id==="focus"&&typeof ogoFocusCycle==="function"\)ogoFocusCycle\(ref\)/.test(sources.detail))
check("wiring: a click lights up and shows the summary, a double click or Shift click opens the card, also on links and in 3D",/else if\(action==="open"\)\{ogoClear\(\);ogvSelect\(id,true\)\}/.test(sources.graph)&&/else if\(action==="highlight"\)\{ogoClear\(\);ogvSelect\(id,false\);ogoPopOpen\("node",id\)\}/.test(sources.graph)&&/if\(hit\.node\)\{if\(typeof ogoNodeAction==="function"\)ogvActivateNode\(hit\.node\.id,event\)/.test(sources.graph)&&/ogoEdgeClick\(drag\.edge,event\)/.test(sources.graph)&&/select\(drag\.hit\.node,true,\{open:event\.shiftKey===true\}\)/.test(sources.planes)&&/svg\.addEventListener\("dblclick",onDouble\)/.test(sources.planes)&&/!\(info&&info\.open\)/.test(sources.layers))
check("wiring: the help text and the screen reader label tell the new clicks",/Click an item to light up its links and read a summary\. Double click or Shift click opens the full card\./.test(sources.graph)&&/Enter shows a summary, Shift and Enter opens the details/.test(sources.organize))
check("look: the rotation of the dashed arc stops under Motion: Reduce and on WebKitGTK, photos and glows are cached bitmaps",/function ogkSpins\(\)\{return typeof oglMotion==="function"&&oglMotion\(\)&&!\(typeof ogs!=="undefined"&&ogs\.webkit\)\}/.test(sources.look)&&/ogkSpins\(\)\?ogk\.turn:0/.test(sources.look)&&/ogk\.photos\.set\(key,\{image,canvas\}\)/.test(sources.look)&&/ogk\.glows\.set\(color,sprite\)/.test(sources.look)&&!/shadowBlur|createRadialGradient/.test(sources.look))
check("look: every node gets the frame, tiers add the arc, the ticks and the dotted ring, zoomed out it is the plain dot",/const framed=typeof ogkDrawNode==="function"&&reach\*scale>=OGK_FRAME_SCALE/.test(sources.graph)&&/if\(!faded&&tier<=2&&size>=10\)/.test(sources.look)&&/if\(!faded&&tier===1&&size>=16\)/.test(sources.look))
const icons=Array.from(new Set(Array.from((sources.organize+sources.studio+sources.detail).matchAll(/"(oso-[a-z-]+)"/g)).map((match)=>match[1]).filter((name)=>/^oso-(organize|focus|fold|bundle|detail|boxes)$/.test(name))))
check("icons: every new icon has a class and a plain local file",icons.length===6&&icons.every((name)=>read("UI","css","pages","osint.css").indexOf(".icon-"+name+"{")>=0)&&["organize","focus","fold","bundle","zoom-detail","boxes"].every((name)=>/^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor"/.test(read("Assets","icons","osint",name+".svg"))&&!/<script|href|style=/.test(read("Assets","icons","osint",name+".svg"))))
check("demo images: local 512 pixel PNG files, drawn for the demo",["person-1","person-2","person-3","person-4","person-5","person-6","org-northwind","office-hq","branch-office","server-room"].every((name)=>{const file=path.join(ROOT,"Assets","demo","osint",name+".png");if(!fs.existsSync(file))return false;const data=fs.readFileSync(file);return data.readUInt32BE(0)===0x89504e47&&data.readUInt32BE(16)===512&&data.readUInt32BE(20)===512}))
check("style: the new files keep the house rules",[sources.core,sources.organize,sources.look].every((text)=>!/\n\n/.test(text)&&!/\r/.test(text)&&!/[–—]/.test(text)&&!/^\s*\/\//m.test(text)&&!/https?:\/\//.test(text)&&!/innerHTML|\.style\.(?!setProperty)/.test(text)))
console.log("osint organize: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
