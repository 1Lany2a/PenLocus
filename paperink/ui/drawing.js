'use strict';

// Paths are immutable local millimetres. Moving or copying a stroke only changes its offset.
let drawing=false,brush='pen',dashed=false,grid=true,spacing=5;
const shapeNames={pick:'选择',pen:'自由笔',eraser:'橡皮',polyline:'折线',line:'直线',rect:'矩形',ellipse:'椭圆',triangle:'三角形',arrow:'箭头',gcode:'导入绘迹'};
Object.assign(paths,{
 all:'M4 4h16v16H4Z M7 12l4 4 6-8',
 eraser:'M3 14 14 3l7 7-10 10H9ZM8 9l7 7M10 20h11',
 polyline:'M2 18 8 6l8 11 6-12',
 pen:'M3 18q4-16 6-8t5 1q3-6 4 0t4-1',
 line:'M4 20 20 4',rect:'M3 5h18v14H3Z',ellipse:'M2 12a10 8 0 1 0 20 0 10 8 0 1 0-20 0',
 triangle:'M12 3 22 20H2Z',arrow:'M4 20 20 4H10M20 4v10',
 grid:'M3 3h18v18H3zM9 3v18M15 3v18M3 9h18M3 15h18',
 hatch:'M3 3h18v18H3ZM3 10l7-7M3 17 17 3M6 21 21 6M13 21l8-8',
 dash:'M3 12h3m4 0h4m4 0h3',
 effect_left:'M4 10a8 8 0 1 1 2 8M4 4v6h6',
 effect_right:'M20 10a8 8 0 1 0-2 8m2-14v6h-6',
 effect_flip_x:'M12 2v20M3 19h6V5ZM21 19h-6V5Z',
 effect_flip_y:'M2 12h20M5 3v6h14ZM5 21v-6h14Z'
});
function drawingCount(items){
 let strokes=0,points=0,originals=0;
 for(const b of items)if(b.kind){
  strokes++;
  for(const path of b.solid_paths||[])originals+=path.length
  for(const path of b.paths)points+=path.length
 }
 return {strokes,points:Math.max(points,originals)}
}
function fitsPage(items){
 const {strokes,points}=drawingCount(items);
 if(strokes>5000||points>150000){warn('每页最多 5000 道绘迹、15 万个坐标点');return false}
 if(items.length-strokes>150){warn('每页最多 150 个书写区');return false}
 return true
}
function setDrawing(on){
 if(drag||mode!=='edit'||drawing===on)return;
 drawing=on;
 if(on)brush='pen';
 select(null);syncDrawingTools();view.focus({preventScroll:true})
}
function syncDrawingTools(){
 const bar=$('editModes');
 bar.hidden=mode!=='edit';
 [...bar.children].forEach((b,i)=>b.setAttribute('aria-pressed',String(!!i===drawing)));

 const show=drawing&&mode==='edit';
 $('gridTools').hidden=!show;
 $('toggleGrid').setAttribute('aria-pressed',String(grid));
 $('gridSize').textContent=spacing+' mm';
 const live=show&&grid;
 sheet.classList.toggle('gridded',live);
 if(live)sheet.style.setProperty('--grid-step',100*spacing/pw()+'% '+100*spacing/ph()+'%');
 root.dataset.drawing=String(show);
 view.dataset.selecting=String(show&&brush==='pick')
}
for(const [id,name,text] of [['textMode','type','文本'],['drawMode','edit','绘制']]){
 const button=btn('',()=>setDrawing(id==='drawMode'));button.id=id;
 button.append(icon(name),el('span','txt',text));$('editModes').append(button)
}

const gridSize=btn('',()=>{
 const field=dimension('网格间距',spacing,1,100,()=>{},'mm','gridSpacing');
 const d=dialog('辅助网格',col(field,row(btn('取消',()=>d.close()),btn('应用',()=>{
  field.control.onchange();spacing=+field.control.value;grid=true;syncDrawingTools();d.close()
 },true))))
});
gridSize.classList.add('quiet');gridSize.id='gridSize';
$('gridTools').append(ib('toggleGrid','grid','辅助网格',()=>{grid=!grid;syncDrawingTools()}),gridSize);
const closedShapes=['rect','ellipse','triangle'];
const pattern={dash_pitch:5,hatch_pitch:3,hatch_angle:45};
let filled=false;
function stepper(id,name,min,max,step,update){
 const input=el('input','');
 input.type='number';input.id=id;input.min=min;input.max=max;input.step=step;
 input.setAttribute('aria-label',name);
 function change(value){
  const next=round(clamp(value,min,max));
  input.value=next;
  if(+input.dataset.current===next)return;
  input.dataset.current=next;update(next)
 }
 input.onchange=()=>change(Number.isFinite(input.valueAsNumber)?input.valueAsNumber:+input.dataset.current);
 input.onkeydown=e=>{if(e.key==='Enter')input.blur()};
 function arrow(sign){
  const button=el('button','',icon('down'));
  button.type='button';button.setAttribute('aria-label',localeUI.english()?(sign>0?'Increase ':'Decrease ')+localeUI.translate(name):(sign>0?'增加':'减少')+name);
  button.onclick=()=>change(+input.dataset.current+sign*step);
  return button
 }
 const field=el('label','stepper',arrow(1),input,arrow(-1));
 field.dataset.stepper=id;
 field.addEventListener('wheel',e=>{
  if(!e.deltaY||field.inert||busy)return;
  e.preventDefault();change(+input.dataset.current-Math.sign(e.deltaY)*step)
 },{passive:false});
 return field
}
function syncStep(id,show,value){
 const input=$(id);
 input.closest('.stepper').inert=!show;
 input.dataset.current=value;input.value=value
}
function changePattern(key,value){
 const items=group();
 if(!items.length){pattern[key]=value;return}
 if(blocked(items)){syncDrawingPanel(items,cardMode||more.length);return}
 applyEffect(items,'pattern',false,{[key]:value})
}
function drawingPanel(c){
 const bar=el('div','drawPalette');bar.id='drawPalette';
 const tools=row();tools.classList.add('brushTools');
 for(const key of ['pick','pen','eraser']){
  const button=ib('brush-'+key,key,shapeNames[key],()=>{
   if(key!=='pick')select(null);
   brush=key;
   syncDrawingTools();syncDrawingPanel(group(),!!cardMode||!!more.length);view.focus({preventScroll:true})
  });
  button.append(el('span','',shapeNames[key]));tools.append(button)
 }
 const radius=stepper('rubberSize','橡皮半径',.1,50,.1,v=>eraserRadius=v);
 tools.append(radius);
 {
  const copy=ib('draw-copy','copy','复制笔迹',()=>copyBlocks());
  const del=ib('draw-trash','trash','删除笔迹',remove);
  const slot=el('div','actionSlot',copy,del);slot.id='singleActions';tools.append(slot)
 }
 for(const [key,name] of Object.entries(shapeNames)){
  if(['gcode','pick','pen','eraser'].includes(key))continue;
  const b=ib('brush-'+key,key,name,()=>{
   setCardMode(false);brush=key;select(null);syncDrawingTools();view.focus({preventScroll:true})
  });
  b.append(el('span','',name));bar.append(b)
 }
 const effects=el('div','drawPalette drawEffects');
 for(const [id,name] of [['left','左旋'],['right','右旋'],['flip_x','水平翻转'],['flip_y','垂直翻转']]){
  const button=ib('effect-'+id,'effect_'+id,name,()=>{
   const items=group();
   if(items.length&&!blocked(items))applyEffect(items,id)
  });
  button.append(el('span','',name));effects.append(button)
 }
 const patterns=el('div','drawPalette patterns');
 for(const [id,name] of [['dash','虚线'],['hatch','填充']]){
  const button=ib(id,id,name,()=>{
   const items=group(),dash=id==='dash';
   if(!items.length){
    if(dash)dashed=!dashed;else filled=!filled;
    syncDrawingPanel(items,cardMode);return
   }
   if(blocked(items))return;
   const on=items.every(b=>dash?b.dashed:b.hatch_pitch);
   const params=dash?{dash_pitch:pattern.dash_pitch}:{hatch_pitch:pattern.hatch_pitch,hatch_angle:pattern.hatch_angle};
   applyEffect(items,on?(dash?'solid':'clear_hatch'):id,false,on?{}:params)
  });
  button.append(el('span','',name));patterns.append(button);
  if(id==='dash')patterns.append(stepper('dashPitch','虚线周期',2.5,20,.5,v=>changePattern('dash_pitch',v)));
  else patterns.append(stepper('hatchPitch','填充间距',1,15,.5,v=>changePattern('hatch_pitch',v)),
                       stepper('hatchAngle','填充角度',0,180,5,v=>changePattern('hatch_angle',v)))
 }
 const panel=col(tools,rule(),el('strong','','形状'),bar,el('strong','','效果'),effects,patterns,rule());
 panel.id='drawingTools';c.append(panel)
}
function syncDrawingPanel(items,many){
 const radius=$('rubberSize').closest('label');
 syncStep('rubberSize',brush==='eraser'&&!items.length,eraserRadius);
 if(radius.inert)cursorRing.remove();
 const canEdit=items.length&&items.every(b=>b.kind);
 $('singleActions').inert=many||!canEdit;
 for(const b of $('content').querySelectorAll('[id^=brush-]'))
  b.setAttribute('aria-pressed',String(b.id==='brush-'+brush));
 for(const b of $('content').querySelectorAll('.drawEffects button'))
  b.disabled=!canEdit;
 const canFill=items.length?items.every(b=>closedShapes.includes(b.kind)):closedShapes.includes(brush);
 const dashOn=items.length?items.every(b=>b.dashed):dashed;
 const fillOn=canFill&&(items.length?items.every(b=>b.hatch_pitch):filled);
 $('hatch').inert=!canFill;
 $('dash').setAttribute('aria-pressed',String(dashOn));
 $('hatch').setAttribute('aria-pressed',String(fillOn));
 const values=items[0]||pattern;
 syncStep('dashPitch',dashOn,values.dash_pitch??5);
 syncStep('hatchPitch',fillOn,values.hatch_pitch??3);
 syncStep('hatchAngle',fillOn,values.hatch_angle??45)
}

async function applyEffect(items,effect,creating=false,parameters={}){
 if(busy||drag||mode!=='edit')return;
 busy=true;root.inert=true;
 try{
  const owner=page,version=source.version;
  const result=await requestNative('drawingEffect',{version:source.version,page:page+1,size:sizes[page],items,effect,parameters});
  if(page!==owner||source.version!==version)return;
  const changes=new Map(result.map(b=>[b.id,b]));
  const next=creating?[...pages[page],...result]:pages[page].map(b=>changes.get(b.id)||b);
  if(!fitsPage(next))return false;
  record(effect==='pattern'?'pattern:'+items.map(b=>b.id).join(',')+Object.keys(parameters):'');pages[page]=next;
  if(creating){select(null);animateNewCards(result)}
  else{inspect();paint();sync()}
  return true
 }catch(error){warn(error.message);return false}
 finally{busy=false;root.inert=false;if($('drawingTools'))syncDrawingPanel(group(),cardMode||more.length)}
}
function strokeItem(kind,lines){
 let x=Infinity,y=Infinity,right=-Infinity,bottom=-Infinity;
 for(const line of lines)for(const [u,v] of line){
  x=Math.min(x,u);y=Math.min(y,v);right=Math.max(right,u);bottom=Math.max(bottom,v)
 }
 const paths=lines.map(line=>line.map(([u,v])=>[round(u-x),round(v-y)]));
 return {kind,id:++seq,x,y,w:round(right-x),h:round(bottom-y),paths,dashed:false,locked:false}
}
// Average the piecewise linear path by distance, not by mouse event count.
// Distances are paper millimetres. The pixel term compensates for input quantization.
function smoothPen(points,mmPerPixel){
 if(points.length<3)return points;
 const radius=clamp(3.5*mmPerPixel,1.25,4);
 const maxShift=clamp(.78*mmPerPixel,.18,.85);
 const filtered=averagePen(points,radius,maxShift);
 return simplifyPen(filtered,clamp(.12*mmPerPixel,.035,.12))
}
function averagePen(points,radius,maxShift){
 const n=points.length;
 const distance=new Float64Array(n),areaX=new Float64Array(n),areaY=new Float64Array(n);
 for(let i=1;i<n;i++){
  const [x,y]=points[i],[a,b]=points[i-1],length=Math.hypot(x-a,y-b);
  distance[i]=distance[i-1]+length;
  areaX[i]=areaX[i-1]+length*(x+a)/2;
  areaY[i]=areaY[i-1]+length*(y+b)/2
 }
 // The two window edges move monotonically, so each segment is visited at most twice.
 function edge(){
  let i=0;
  return t=>{
   while(i<n-2&&distance[i+1]<=t)i++;
   const [x,y]=points[i],[a,b]=points[i+1],h=t-distance[i];
   const k=h*h/(2*(distance[i+1]-distance[i])||1);
   const f=h/(distance[i+1]-distance[i]||1);
   return [areaX[i]+h*x+k*(a-x),areaY[i]+h*y+k*(b-y),x+f*(a-x),y+f*(b-y)]
  }
 }
 const left=edge(),right=edge(),out=[points[0]];
 for(let i=1;i<n-1;i++){
  const s=distance[i],r=Math.min(radius,s,distance[n-1]-s);
  if(!r)continue;
  const [ax,ay,lx,ly]=left(s-r),[bx,by,rx,ry]=right(s+r),[x,y]=points[i];
  const dx=(bx-ax)/(2*r)-x,dy=(by-ay)/(2*r)-y;
  // Bound corner rounding even on a zoomed-out page.
  const turn=(x-lx)*(rx-x)+(y-ly)*(ry-y);
  const cap=turn<=0 ? .18 : maxShift;
  const weight=Math.min(1,Math.min(cap,r*.26)/(Math.hypot(dx,dy)||1));
  out.push([x+weight*dx,y+weight*dy])
 }
 out.push(points[n-1]);
 return out
}

// Bounded Douglas-Peucker passes remove redundant G1 moves without bridging a bend.
function simplifyPen(points,tolerance){
 const result=[points[0]],limit=tolerance*tolerance;
 for(let start=0;start<points.length-1;start+=256){
  const stack=[[start,Math.min(start+256,points.length-1)]];
  while(stack.length){
   const [lo,hi]=stack.pop(),[x,y]=points[lo],dx=points[hi][0]-x,dy=points[hi][1]-y;
   let worst=limit,split=0;
   for(let i=lo+1;i<hi;i++){
    const a=points[i][0]-x,b=points[i][1]-y;
    const t=clamp((a*dx+b*dy)/(dx*dx+dy*dy||1),0,1);
    const error=(a-t*dx)**2+(b-t*dy)**2;
    if(error>worst){worst=error;split=i}
   }
   if(split)stack.push([split,hi],[lo,split]);
   else result.push(points[hi])
  }
 }
 return result
}
function appendPoint(d,p){
 const last=d.points.at(-1);
 if(last[0]===p.x&&last[1]===p.y)return;
 if(d.points.length<150000)d.points.push([p.x,p.y]);else d.full=true
}
function shapeLines(d,p,constrain){
 const {x,y}=d.at;
 let dx=p.x-x,dy=p.y-y;
 const kind=d.brush;
 if(kind==='pen'||kind==='eraser'){
  appendPoint(d,p)
  return [kind==='pen'?smoothPen(d.points,d.mmPerPixel):d.points]
 }
 if(constrain){
  if(['line','arrow'].includes(kind)){
   if(Math.abs(dx)>Math.abs(dy))dy=0;else dx=0
  }else{
   const size=Math.min(Math.abs(dx),Math.abs(dy));dx=Math.sign(dx)*size;dy=Math.sign(dy)*size
  }
 }
 const u=x+dx,v=y+dy,a=[x,y],b=[u,v];
 if(kind==='rect')return [[a,[u,y],b,[x,v],a]];
 if(kind==='triangle')return [[[x+dx/2,y],b,[x,v],[x+dx/2,y]]];
 if(kind==='ellipse'){
  const steps=clamp(4*Math.ceil(Math.PI*Math.sqrt(Math.max(Math.abs(dx),Math.abs(dy))/.12)/4),24,384);
  return [Array.from({length:steps+1},(_,i)=>{
   const t=i*2*Math.PI/steps;
   return [x+dx*(1+Math.cos(t))/2,y+dy*(1+Math.sin(t))/2]
  })]
 }
 if(kind==='arrow'){
  const angle=Math.atan2(dy,dx),len=Math.min(5,Math.hypot(dx,dy)*.3);
  const wing=t=>[u-len*Math.cos(angle+t),v-len*Math.sin(angle+t)];
  return [[a,b],[wing(.5),b,wing(-.5)]]
 }
 return [[a,b]]
}
function cleanLine(line){
 const out=[];
 for(const [x,y] of line){
  const u=round(clamp(x,0,pw())),v=round(clamp(y,0,ph()));
  if(out.at(-1)?.[0]!==u||out.at(-1)?.[1]!==v)out.push([u,v])
 }
 return out
}
// Drawing edits replace path arrays. Panning, selection and positioning reuse them.
const drawingShapes=new WeakMap();
function localShape(lines){
 const cached=drawingShapes.get(lines);
 if(cached)return cached;
 let path='',dots='';
 for(const line of lines){
  if(line.length===1)dots+='<circle cx="'+line[0][0]+'" cy="'+line[0][1]+'" r=".135"/>';
  else path+='M'+line.join(' ')
 }
 const shape={path,dots};
 drawingShapes.set(lines,shape);
 return shape
}
function strokeSVG(b,active){
 const picked=active&&mode==='edit'&&chosen(b);
 const color=picked?'#2166c2':'#1d304c';
 const {path,dots}=localShape(b.paths);
 const shape='<path d="'+path+'" stroke="'+color+'" stroke-linejoin="round" stroke-linecap="round" stroke-width=".43" fill="none"/>';
 return '<g transform="translate('+b.x+' '+b.y+')" fill="'+color+'">'+shape+dots+
  (picked?'<rect x="-1" y="-1" width="'+(b.w+2)+'" height="'+(b.h+2)+'" fill="#387bdf12" stroke="'+color+'" stroke-dasharray="4 3" vector-effect="non-scaling-stroke"/>':'')+'</g>'
}
function hitStroke(p){
 const tolerance=6*pw()/sheet.getBoundingClientRect().width;
 let nearest=null,dist=tolerance;
 for(const b of pages[page]){
  if(!b.kind)continue;
  const x=p.x-b.x,y=p.y-b.y;
  if(x < -dist||y < -dist||x>b.w+dist||y>b.h+dist)continue;
  for(const line of b.paths)for(let i=0;i<line.length;i++){
   const [u,v]=line[i],[a,c]=line[i+1]||line[i],dx=a-u,dy=c-v;
   const t=clamp(((x-u)*dx+(y-v)*dy)/(dx*dx+dy*dy||1),0,1);
   const r=Math.hypot(x-u-dx*t,y-v-dy*t);
   if(r<=dist){dist=r;nearest=b}
  }
 }
 if(nearest||!selected)return nearest;
 // Allow dragging from the empty interior of an already selected shape.
 return group().find(b=>b.kind&&p.x>=b.x&&p.x<=b.x+b.w&&p.y>=b.y&&p.y<=b.y+b.h)
}
let poly=null,eraserRadius=2;
function finishPolyline(cancel=false){
 if(!poly)return;
 const {guide,points,owner,version}=poly;poly=null;guide.remove();syncHistory();
 if(!cancel&&points.length>1&&owner===page&&version===source.version)return commitStroke('polyline',[points])
}
function afterPolyline(action){
 const pending=finishPolyline();
 if(pending?.then)pending.then(ok=>{if(ok)action()});
 else if(pending!==false)action()
}
// A dashed polyline temporarily makes the root inert. Wait for a real click
// before committing so the initiating button still receives its action.
document.addEventListener('click',e=>{
 const button=e.target.closest('button');
 if(!poly||!button||sheet.contains(button)||button.closest('#history'))return;
 e.preventDefault();e.stopImmediatePropagation();
 afterPolyline(()=>{if(button.isConnected)button.click()})
},true);
document.addEventListener('pointerdown',e=>{
 if(!poly||e.button===0&&e.target.closest('button'))return;
 if(e.button===2||!sheet.contains(e.target)){
  finishPolyline();
  if(view.contains(e.target)){e.preventDefault();e.stopPropagation()}
 }
},true);
document.addEventListener('keydown',e=>{
 if(!poly)return;
 if(e.key==='Escape'||e.key==='Enter'){
  finishPolyline(e.key==='Escape');e.preventDefault();e.stopImmediatePropagation()
 }
},true);
const cursorRing=el('div','rubberRing');
sheet.addEventListener('pointerleave',()=>cursorRing.remove());
view.addEventListener('pointermove',e=>{
 if(!drawing||mode!=='edit'||selected||!sheet.contains(e.target)&&!drag){cursorRing.remove();return}
 const p=point(e);
 if(poly){
  if(!poly.guide.isConnected)sheet.append(poly.guide);
  poly.guide.querySelector('path').setAttribute('d','M'+poly.points.concat([[p.x,p.y]]).join(' '))
 }
 if(brush!=='eraser'){cursorRing.remove();return}
 if(!cursorRing.isConnected)sheet.append(cursorRing);
 rect(cursorRing,{x:p.x-eraserRadius,y:p.y-eraserRadius,w:2*eraserRadius,h:2*eraserRadius})
});
async function eraseAt(points){
 const items=pages[page].filter(b=>b.kind&&!b.locked);
 if(!items.length){if(pages[page].some(b=>b.kind))warn('绘迹已锁定，请先解锁');return}
 busy=true;root.inert=true;
 try{
  const result=await requestNative('eraseDrawings',{version:source.version,page:page+1,size:sizes[page],items,points,radius:eraserRadius});
  const changes=new Map(result.map(b=>[b.id,b]));
  const next=pages[page].map(b=>b.kind&&!b.locked?changes.get(b.id):b).filter(Boolean);
  if(!fitsPage(next)||JSON.stringify(next)===JSON.stringify(pages[page]))return;
  record();pages[page]=next;inspect();paint();sync()
 }catch(error){warn(error.message)}
 finally{busy=false;root.inert=false}
}
function drawDown(e,at,capture){
 tap=null;view.focus({preventScroll:true});
 if(!sheet.contains(e.target)){select(null);return}
 if(!cardMode&&selected&&!e.ctrlKey&&!e.shiftKey&&!e.metaKey&&['polyline','eraser'].includes(brush)&&!hitStroke(at))select(null);
 if(!cardMode&&!selected&&brush==='polyline'){
  if(!poly){
   const guide=el('div','inkLayer');guide.style.pointerEvents='none';sheet.append(guide);
   guide.innerHTML='<svg class="sheetSvg" viewBox="0 0 '+pw()+' '+ph()+'"><path fill="none" stroke="#1d304c" stroke-width=".43" '+(dashed?'stroke-dasharray="'+pattern.dash_pitch*.6+' '+pattern.dash_pitch*.4+'"':'')+'/></svg>';
   poly={guide,points:[],owner:page,version:source.version};syncHistory()
  }
  const last=poly.points.at(-1);
  if(!last||last[0]!==at.x||last[1]!==at.y)poly.points.push([at.x,at.y]);
  return
 }
 const b=hitStroke(at);
 if(cardMode){
  pickCardOnSheet(b,e,capture);
  return
 }
 if((e.ctrlKey||e.shiftKey||e.metaKey)&&b){extendSelection(b.id,e);return}
 if(brush==='pick'||(b&&chosen(b))){
  if(!b){select(null);capture('marquee');return}
  if(!chosen(b))select(b.id);
  capture('move',{id:b.id,before:snapshot(),original:group().map(b=>({...b}))});return
 }
 const clearing=!!selected;
 if(clearing)select(null);
 capture('draw',{points:[[at.x,at.y]],brush,clearing,mmPerPixel:pw()/sheet.getBoundingClientRect().width})
}
function drawMove(d,e){
 if(d.kind==='marquee'){
  if(!d.guide){d.guide=el('div','draft');sheet.append(d.guide)}
  rect(d.guide,draft(d,point(e)));return
 }
 if(!d.guide){
  d.guide=el('div','inkLayer');sheet.append(d.guide);
  d.guide.innerHTML='<svg class="sheetSvg" viewBox="0 0 '+pw()+' '+ph()+'"><path fill="none" stroke="#1d304c" stroke-width=".43" stroke-linejoin="round" stroke-linecap="round" '+(dashed?'stroke-dasharray="'+pattern.dash_pitch*.6+' '+pattern.dash_pitch*.4+'"':'')+'/></svg>'
 }
 if(d.brush==='eraser'){
  const pen=d.guide.querySelector('path');
  pen.setAttribute('stroke-width',2*eraserRadius);pen.setAttribute('stroke','#e8685955');pen.removeAttribute('stroke-dasharray')
 }
 if(d.brush==='pen'){
  // Collect all input but rebuild the preview only once per display frame.
  const bounds=sheet.getBoundingClientRect(),events=e.getCoalescedEvents?.();
  if(events?.length){
   for(const sample of events)appendPoint(d,point(sample,bounds))
  }else appendPoint(d,point(e,bounds));
  if(!d.frame)d.frame=requestAnimationFrame(()=>{
   d.frame=0;
   if(d.guide.isConnected)d.guide.querySelector('path').setAttribute('d','M'+cleanLine(smoothPen(d.points,d.mmPerPixel)).join(' '))
  });
  return
 }
 const lines=shapeLines(d,point(e),e.shiftKey);
 d.guide.querySelector('path').setAttribute('d',lines.map(l=>'M'+l.join(' ')).join(''))
}
function drawUp(d,e){
 d.guide?.remove();
 if(d.kind==='marquee'){
  const r=draft(d,point(e));
  const ids=pages[page].filter(b=>b.kind&&b.x>=r.x&&b.y>=r.y&&b.x+b.w<=r.x+r.w&&b.y+b.h<=r.y+r.h).map(b=>b.id);
  select(ids.shift()??null,ids);return
 }
 if(d.clearing&&!d.moved)return;
 const lines=shapeLines(d,point(e),e.shiftKey).map(cleanLine);
 if(d.full){warn('单笔超过 15 万点，请分段绘制');return}
 if(d.brush==='eraser')return eraseAt(lines[0]);
 if(d.brush!=='pen'&&lines[0].length<2)return;
 commitStroke(d.brush,lines)
}
function commitStroke(kind,lines){
 if(lines.some(line=>line.some(([x,y])=>x<0||y<0||x>pw()+.0005||y>ph()+.0005))){
  warn('绘迹超出纸张范围');return
 }
 const item=strokeItem(kind,lines);
 if(filled&&closedShapes.includes(kind)){
  return applyEffect([item],dashed?'hatch_dash':'hatch',true,pattern)
 }
 if(dashed)return applyEffect([item],'dash',true,{dash_pitch:pattern.dash_pitch})
 if(!fitsPage([...pages[page],item]))return false;
 record();pages[page].push(item);select(null);animateNewCards([item])
}

async function importGcode(){
 if(!source||drag||mode==='anchor')return;
 perform(async()=>{
  const strokes=await requestNative('importGcode',{version:source.version,page:page+1});
  if(!strokes)return;
  const items=strokes.map(line=>strokeItem('gcode',[line]));
  if(!fitsPage([...pages[page],...items]))return;
  const left=Math.min(...items.map(b=>b.x)),top=Math.min(...items.map(b=>b.y));
  const right=Math.max(...items.map(b=>b.x+b.w)),bottom=Math.max(...items.map(b=>b.y+b.h));
  const width=round(right-left),height=round(bottom-top);
  if(width>pw()+.0005||height>ph()+.0005)throw Error('轨迹尺寸为 '+width+' × '+height+' mm，超出当前纸张。请先增大纸张。');
  const anchor=anchors[page];
  const placed=anchor&&!anchor.suggested&&anchor.x+left>=0&&anchor.y+top>=0&&anchor.x+right<=pw()&&anchor.y+bottom<=ph();
  const initial=placed?anchor:{x:(pw()-width)/2-left,y:(ph()-height)/2-top};
  const preview=el('div','importPreview');
  preview.style.aspectRatio=pw()+' / '+ph();
  const x=dimension('文件零点 X',round(initial.x),round(-left),round(pw()-right),refresh);
  const y=dimension('文件零点 Y',round(initial.y),round(-top),round(ph()-bottom),refresh);
  function refresh(){
   const dx=+x.control.value,dy=+y.control.value;
   preview.innerHTML=svg(page,false,'<g transform="translate('+dx+' '+dy+')">'+items.map(b=>strokeSVG(b,false)).join('')+'</g>')
  }
  refresh();
  const ok=btn('添加到本页',()=>{
   x.control.onchange();y.control.onchange();
   for(const b of items){b.x=round(b.x+Number(x.control.value));b.y=round(b.y+Number(y.control.value))}
   d.close();discardPending();record();setCardMode(false);mode='edit';drawing=true;brush='pick';
   pages[page].push(...items);selected=pivot=items[0].id;more=items.slice(1).map(b=>b.id);
   render();animateNewCards(items);toast('已导入 '+items.length+' 道绘迹，可拖动调整位置')
  },true);
  const d=dialog('导入 G-code',col(row(ui.status(items.length+' 笔'),el('span','',width+' × '+height+' mm')),preview,
   el('span','pv-muted',(placed?'已对齐本页原点。':'轨迹已居中。')+'文件零点相对纸张左上角，X 向右、Y 向下。仅添加绘迹，原点不变。'),
   el('div','fields',x,y),row(btn('取消',()=>d.close()),ok)))
 })
}
