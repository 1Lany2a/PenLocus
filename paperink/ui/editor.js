'use strict';
const $=id=>document.getElementById(id), ui=window.PersonalVisual, root=$('desk'), view=$('viewport'), sheet=$('sheet');
const paths={
 type:"M4 8V4h16v4M12 4v16M8 20h8",
 settings:"M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M7 4h4v4H7zM13 10h4v4h-4zM7 16h4v4H7z",
 lock:"M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3",
 unlock:"M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0M12 14v3",
 multi:"M3 5l2 2 4-4M12 5h9M3 12l2 2 4-4M12 12h9M3 19l2 2 4-4M12 19h9",
 bow:"M4 5h13a3.5 3.5 0 0 1 0 7H7a3.5 3.5 0 0 0 0 7h13m-3-3 3 3-3 3",
 paper:"M4 2h16v20H4zM8 16l8-8m-5 0h5v5m-8-2v5h5",
 minimize:"M4 12H20",maximize:"M4 4H20V20H4Z",restore:"M4 8H16V20H4Z M8 8V4H20V16H16",
 down:"M6 9l6 6 6-6",left:"M15 5l-7 7 7 7",right:"M9 5l7 7-7 7",
 saveAs:"M4 3h12l4 4v4M12 21H3V3h1M8 3v6h7V3M7 21v-8h5M18 13v8m-4-4h8",
 save:"M4 3h13l4 4v14H3V3zM8 3v6h8V3M7 21v-8h10v8",
 undo:"M9 5l-6 6 6 6M3 11h11c5 0 7 3 7 8",redo:"M15 5l6 6-6 6M21 11H10c-5 0-7 3-7 8",
 moon:"M21 13A9 9 0 1111 3a7.5 7.5 0 0010 10Z",
 sun:"M17 12a5 5 0 11-10 0 5 5 0 0110 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.6 1.6m12.8 12.8L20 20M4 20l1.6-1.6M18.4 5.6L20 4",
 eye:"M2 12Q12 -4 22 12Q12 28 2 12ZM15 12a3 3 0 11-6 0 3 3 0 016 0",
 edit:"M4 20l1-5L17 3l4 4-12 12zM14 6l4 4M13 20h8",
 rail:"M3 4h18v16H3zM9 4v16",side:"M3 4h18v16H3zM15 4v16",
 pick:"M4 3l16 10-7 1-3 7z",add:"M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M8 12h8M12 8v8",
 hand:"M6 13V6a1.6 1.6 0 013.2 0v5-7a1.6 1.6 0 013.2 0v7-6a1.6 1.6 0 013.2 0v7-4a1.6 1.6 0 013.2 0v7q0 7-7 7-4 0-6-3l-4-6q0-3 2.5-1L6 14z",
 minus:"M5 12h14",plus:"M5 12h14M12 5v14",fit:"M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5M8 7h8v10H8z",
 trash:"M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7",copy:"M8 8h12v13H8zM4 16H3V3h12v1",
 start:"M3 5h18M3 10h11M3 15h18M3 20h12",center:"M3 5h18M6 10h12M3 15h18M6 20h12",end:"M3 5h18M10 10h11M3 15h18M9 20h12",
 roll:"M4 10a8 8 0 0114-3l2 3m0-6v6h-6M20 14A8 8 0 016 17l-2-3m0 6v-6h6",
 doc:"M5 3h9l5 5v13H5zM14 3v6h5M8 13h8m-8 4h5",
 code:"M7 6l-5 6 5 6M17 6l5 6-5 6M14 3l-4 18",
 folder:"M3 19V5h7l2 3h9v11zM4 11h16",keys:"M2 5h20v14H2zM6 9h1m4 0h1m4 0h1M6 12h1m4 0h1m4 0h1M8 15h8",close:"M5 5l14 14M5 19L19 5",
 targetDone:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 1v4m0 14v4M1 12h4m14 0h4M7.8 12l3 3 5.8-6",
 target:"M20 12a8 8 0 11-16 0 8 8 0 0116 0M12 1v6m0 10v6M1 12h6m10 0h6"
};
function el(tag,cls,...children){let e=document.createElement(tag);e.className=cls;e.append(...children);return e}
function row(...c){return el('div','line between',...c)}
function col(...c){return el('div','block',...c)}
function icon(name){let t=document.createElementNS('http://www.w3.org/2000/svg','svg');t.setAttribute('viewBox','0 0 24 24');t.setAttribute('class','ico');t.setAttribute('aria-hidden','true');let p=document.createElementNS(t.namespaceURI,'path');p.setAttribute('d',paths[name]);t.append(p);return t}
document.querySelectorAll('[data-icon]').forEach(e=>e.replaceWith(icon(e.dataset.icon)));
function label(b,text){b.setAttribute('aria-label',text);b.dataset.pvTip=text;return b}
function ib(id,name,tip,action){const b=label(ui.button(icon(name),action),tip);b.className+=' pv-icon-button quiet';if(id)b.id=id;return b}
function btn(text,action,primary=false){let b=ui.button(text,action);if(primary)b.classList.add('solid');return b}
function choice(i,title,subtitle,action){
 let b=ui.button('',action);b.className='pv-card choice';b.dataset.action=title;b.append(icon(i),el('span','',el('strong','',title),el('small','',subtitle)),icon('right'));return b
}
function dialog(title,body){
 const d=ui.dialog(title,body);root.append(d);
 d.addEventListener('close',()=>{
  d.inert=true;
  for(const n of d.querySelectorAll('[id]'))n.removeAttribute('id');
  if(reducedMotion.matches)d.remove();else setTimeout(()=>d.remove(),260)
 });
 d.showModal();return d
}
let timer;
const warningTimers=new WeakMap();
function warn(text,dialog=null){
 let node=$('canvasWarning');
 if(dialog){
  node=dialog.querySelector('.dialogWarning');
  if(!node){
   node=el('div','dialogWarning');node.setAttribute('role','alert');node.popover='manual';
   dialog.append(node)
  }
  if(!node.matches(':popover-open'))node.showPopover();
  const box=view.getBoundingClientRect();
  node.style.top=box.top+16+'px';
  node.style.left=box.left+box.width/2+'px';
  node.style.maxWidth=Math.max(200,box.width-32)+'px'
 }
 clearTimeout(warningTimers.get(node));
 node.textContent=text;node.classList.add('visible');
 warningTimers.set(node,setTimeout(()=>node.classList.remove('visible'),2700))
}
function toast(text){clearTimeout(timer);$('toast').textContent=text;$('toast').hidden=false;timer=setTimeout(()=>$('toast').hidden=true,2300)}
const rule=()=>el('hr','rule'), clamp=(n,a,b)=>Math.max(a,Math.min(b,n)),round=n=>Math.round(n*1000)/1000;
let fonts=[],seq=0;
const newTextDefaults=()=>({text:'',size:6.5,gap:0,line:14,align:'start',font:0,random:true,power:50,seed:37,simulation:{vertical:50,variant_rate:50}});
let textDefaults=newTextDefaults();
function make(text,x,y,w,h,size=textDefaults.size){
 return {...structuredClone(textDefaults),id:++seq,text,x,y,w,h,size}
}
let pages=[[]],page=0,selected=null,mode='edit',tool='pick',zoom=0,inkOnly=false;
let anchors=[null],anchor=null,returnMode='edit',undo=[],redo=[],saved=JSON.stringify({pages,anchors}),lastKey='',lastTime=0,copy=null,drag=null,space=false;
const selectedItem=()=>pages[page].find(b=>b.id===selected);
function snapshot(){return {drawing,frames:{...frames},paperBoxes:{...paperBoxes},sizes:structuredClone(sizes),pages:pages.map(list=>list.map(b=>b.kind?{...b}:structuredClone(b))),anchors:structuredClone(anchors),page,selected,pivot,more:[...more]}}
// A new box is provisional until the first non-whitespace input.
let pendingBox=null;
function committedPages(){
 if(!pendingBox)return pages;
 return pages.map(items=>items.filter(b=>b.id!==pendingBox.id))
}
function discardPending(){
 if(!pendingBox)return;
 const {id,index}=pendingBox;
 pendingBox=null;
 pages[index]=pages[index].filter(b=>b.id!==id);
 if(selected===id){selected=pivot=null;more=[];stopEdit()}
 inkCache.delete(id)
}
function record(key='',before=snapshot()){
 if(pendingBox)return;
 let now=performance.now();
 if(!key||key!==lastKey||now-lastTime>700){undo.push(before);if(undo.length>90)undo.shift()}
 redo=[];lastKey=key;lastTime=now;
}
function syncHistory(){
 $('undo').disabled=mode!=='edit'||(!poly&&!undo.length);
 $('redo').disabled=mode!=='edit'||(!poly&&!redo.length)
}
function travel(back){
 if(poly){finishPolyline(true);return}
 if(pendingBox){select(null);return}
 if(mode!=='edit')return;
 const from=back?undo:redo,to=back?redo:undo;if(!from.length)return;
 to.push(snapshot());let state=from.pop();pages=state.pages;frames=state.frames;paperBoxes=state.paperBoxes;anchors=state.anchors;drawing=state.drawing;setCardMode(false);
 if(JSON.stringify(sizes)!==JSON.stringify(state.sizes)){sizes=state.sizes;resetPageView()}
 page=state.page;selected=state.selected;more=state.more;pivot=state.pivot;lastKey='';tool='pick';render()
}
function update(data,key=''){
 let b=selectedItem();if(mode!=='edit'||!b||Object.keys(data).every(k=>data[k]===b[k]))return;
 if(blocked())return;
 record(key?b.id+':'+key:'');Object.assign(b,data);paint();sync()
}

let pivot=selected,more=[],editID=null,range=null,panX=0,panY=0,selectionSource=null;
let cachedMore,cachedIds;
function chosen(b){
 if(cachedMore!==more){cachedMore=more;cachedIds=new Set(more)}
 return b.id===selected||cachedIds.has(b.id)
}
const group=()=>pages[page].filter(chosen);
let cardMode=false,cardLimit=100;
function blocked(items=group()){
 if(!items.some(b=>b.locked))return false;
 warn(items.length>1?'选区包含已锁定的笔迹，请先解锁或取消勾选':'笔迹已锁定，请先解锁');
 return true
}
function toggleLock(){
 const items=group();
 if(mode!=='edit'||!items.length||pendingBox||drag||busy)return;
 const lock=!items.every(b=>b.locked);
 const chains=new Map();
 const pending=[];
 if(lock)for(const item of items){
  if(item.kind||!item.text||item.locked)continue;
  const ink=currentInk(item);
  if(ink?.fallbacks)chains.set(item,ink.fallbacks);
  else pending.push(item)
 }
 function commit(){
  record();stopEdit();
  for(const item of items){
   if(chains.has(item))item.fallbacks=chains.get(item).slice();
   // Explicit unlock and re-lock use the current draft, even before the first save.
   if(!item.kind&&!!item.locked!==lock&&(item.simulation?.correct||item.simulation?.draft_version))
    item.simulation={...item.simulation,draft_version:3};
   if(!lock)delete item.layoutVersion;
   item.locked=lock
  }
  inspect();paint();sync()
 }
 if(!pending.length)return commit();
 // Resolve the exact edit before recording a single, undoable lock operation.
 const ctx=source,index=page,keys=items.map(inkKey);
 return perform(async()=>{
  const results=await requestNative('layout',{version:ctx.version,page:index+1,size:sizes[index],blocks:structuredClone(pending)});
  const live=group();
  if(source!==ctx||index!==page||mode!=='edit'||live.length!==items.length||
     items.some((item,i)=>item!==live[i]||inkKey(item)!==keys[i]))return;
  pending.forEach((item,i)=>chains.set(item,results[i].fallbacks));
  commit()
 })
}
function lockButton(){
 const locked=!!selected&&group().every(b=>b.locked);
 const button=ib('lockBlock',locked?'unlock':'lock',locked?'解锁笔迹':'锁定笔迹',toggleLock);
 button.dataset.action=button.getAttribute('aria-label');
 button.setAttribute('aria-pressed',String(locked));
 button.disabled=!!pendingBox||!selected;
 return button
}
const styleKeys=['font','size','gap'];
const freshStyle={font:0,size:6.5,gap:0};
const defaults=b=>Object.fromEntries(styleKeys.map(k=>[k,b[k]??freshStyle[k]]));
function style(b,i){return {...defaults(b),...b.runs?.[i]}}
function para(b,i){return {line:b.line,align:b.align,...b.paras?.[i?b.text.lastIndexOf('\n',i-1)+1:0]}}
const scoped=()=>range&&range.id===selected&&range.a<range.b&&more.length===0;
const span=b=>scoped()?[range.a,range.b]:[0,b.text.length];
function paragraphIndices(b){
 const [a,z]=span(b),pts=[0];
 for(let i=0;i<b.text.length;i++)if(b.text[i]==='\n')pts.push(i+1);
 return pts.filter((p,j)=>!scoped()||(p<z&&(pts[j+1]??Infinity)>a))
}
function common(k){
 if(!selected&&!drawing)return textDefaults[k];
 let vals=new Set();
 for(const b of group()){
  if(k==='align'||k==='line')for(let i of paragraphIndices(b))vals.add(para(b,i)[k]);
  else{
   let [a,z]=span(b);
   for(let i=a;i<z;i++)if(b.text[i]!=='\n')vals.add(style(b,i)[k]);
   if(!b.text)vals.add(defaults(b)[k])
  }
 }
 return vals.size===1?[...vals][0]:null
}
function format(data,historyKey=''){
 if(mode!=='edit'||drawing)return;
 if(!selected){Object.assign(textDefaults,data);syncControls();return}
 if(blocked())return;
 record(historyKey);
 applyFormat(group(),data);
 paint();sync();
 if(editID&&document.activeElement?.tagName==='BUTTON')inline.focus({preventScroll:true})
}
function applyFormat(blocks,data){
 for(const b of blocks){
  const [a,z]=span(b);
  for(const [k,v] of Object.entries(data)){
   let p=k==='align'||k==='line',map=p?(b.paras??={}):(b.runs??={});
   if(scoped()){
    const apply=i=>{(map[i]??={})[k]=v};
    if(p)paragraphIndices(b).forEach(apply);
    else for(let i=a;i<z;i++)if(b.text[i]!=='\n')apply(i)
   }else{
    b[k]=v;
    for(const i of Object.keys(map)){delete map[i][k];if(!Object.keys(map[i]).length)delete map[i]}
   }
  }
 }
}
function changeText(b,source){
 const before=b.text,after=source.value;
 if(before===after)return;
 if(blocked([b])){source.value=before;return}
 let a=0,z=0;
 const caret=source.selectionEnd;
 while(a<Math.min(before.length,after.length,caret)&&before[a]===after[a])a++;
 while(z<Math.min(before.length,after.length)-a&&before.at(-1-z)===after.at(-1-z))z++;
 if(pendingBox?.id===b.id&&after.trim()){
  const beforeBox=pendingBox.before;
  pendingBox=null;
  $('content').refreshSelection?.();
  record(b.id+':text',beforeBox)
 }else record(b.id+':text');
 let diff=after.length-before.length;
 const runs={},paras={};
 const inherited=b.runs?.[scoped()?a:(a&&before[a-1]!=='\n'?a-1:a)];
 for(let i=0;i<after.length;i++){
  const v=i<a?b.runs?.[i]:i>=after.length-z?b.runs?.[i-diff]:inherited;
  if(v)runs[i]={...v}
 }
 for(let i=0;i<=after.length;i++)if(!i||after[i-1]==='\n'){
  const old=i<=a?i:i>=after.length-z?i-diff:a;
  let val=para(b,old);
  if(val.line!==b.line||val.align!==b.align)paras[i]=val
 }
 Object.assign(b,{text:after,runs,paras});
 const other=source===inline?$('text'):inline;
 if(other&&other.value!==after)other.value=after;
 readSelection(source);paint();sync()
}
function batch(data,key=''){
 if(mode!=='edit'||drawing)return;
 if(!selected){
  Object.assign(textDefaults,typeof data==='function'?data(textDefaults):data);
  return
 }
 if(blocked())return;
 record(key?selected+':'+key:'');
 for(const b of group())Object.assign(b,typeof data==='function'?data(b):data);
 paint();sync()
}
function add(b){
 if(pages[page].filter(b=>!b.kind).length>=150){toast('每页最多 150 个书写区');return}
 if(pendingBox)discardPending();
 pendingBox={id:b.id,index:page,before:snapshot()};
 pages[page].push(b);select(b.id);beginEdit(b,0)
}
function copyBlocks(items=group()){
 if(pendingBox){toast('输入文字后即可复制书写区');return}
 copy=structuredClone(items);toast('已复制 '+items.length+' 项 · Ctrl V 粘贴')
}
function duplicate(items=group(),at=null){
 if(pendingBox){if(items===copy)select(null);else return}
 if(!items?.length||mode!=='edit')return;
 if(!fitsPage([...pages[page],...items]))return;
 let x=Math.min(...items.map(b=>b.x)),y=Math.min(...items.map(b=>b.y));
 if(Math.max(...items.map(b=>b.x+b.w))-x>pw()+.001||Math.max(...items.map(b=>b.y+b.h))-y>ph()+.001){
  toast('选区比目标页面大，请调整纸张大小');return
 }
 let pasted=structuredClone(items).map(({layoutVersion,...b})=>({...b,id:++seq,locked:false}));
 record();shiftBlocks(pasted,pasted,at?at.x-x:4,at?at.y-y:7);
 pages[page].push(...pasted);select(pasted[0].id,pasted.slice(1).map(b=>b.id));animateNewCards(pasted)
}
function remove(){
 if(pendingBox){select(null);return}
 if(!selectedItem()||mode!=='edit')return;
 if(blocked())return;
 record();pages[page]=pages[page].filter(b=>!chosen(b));select(null);toast('已删除笔迹 · 可撤销')
}
function shiftBlocks(items,original,dx,dy){
 dx=clamp(dx,-Math.min(...original.map(b=>b.x)),pw()-Math.max(...original.map(b=>b.x+b.w)));
 dy=clamp(dy,-Math.min(...original.map(b=>b.y)),ph()-Math.max(...original.map(b=>b.y+b.h)));
 items.forEach((b,i)=>{b.x=round(original[i].x+dx);b.y=round(original[i].y+dy)})
}

function xOf(line,n){return line.x+(line.chars.find(c=>c.i>=n)?.x??line.w)}
function lineAt(lines,i){return lines.findLast(l=>i>=l.a)||lines[0]}
function nearest(line,x){
 for(let c of line.chars)if(x<line.x+c.x+c.w/2)return c.i;
 return line.z
}
function cursorAt(b,p){
 let {lines}=layout(b);
 let l=lines.reduce((best,l)=>Math.abs(l.y-l.h/2-p.y)<Math.abs(best.y-best.h/2-p.y)?l:best);
 return nearest(l,p.x)
}
function missingMarker(b,line,cell){
 const char=String.fromCodePoint(b.text.codePointAt(cell.i));
 const code=hiddenGlyph(char)?0x25a1:char.codePointAt(0);
 const x=line.x+cell.x,h=Math.min(line.h,cell.w),y=line.y-h;
 // Only numeric references enter SVG markup, even for missing XML punctuation.
 return '<g class="missingGlyph" data-box="'+b.id+'" data-pos="'+cell.i+'">'+
  '<rect x="'+x+'" y="'+y+'" width="'+cell.w+'" height="'+h+'" rx="'+h*.14+'" fill="#ffdedb" stroke="#bb4039" stroke-width=".18"/>'+
  '<text x="'+(x+cell.w/2)+'" y="'+(y+h*.81)+'" font-size="'+h*.82+'" text-anchor="middle" fill="#a32321">&#'+code+';</text></g>'
}
function ink(b,active=false){
 if(b.kind)return strokeSVG(b,active);
 const trial=active&&mode==='edit'?fontTrial.get(b):undefined;
 let {lines,overflow}=layout(b,trial),out='',bg='',isActive=active&&b.id===selected&&mode==='edit';
 for(const l of lines){
  if(l.top+l.h>b.h+.01)continue;
  if(isActive&&scoped()&&range.a<l.z&&range.b>l.a){
   let x=xOf(l,range.a),end=xOf(l,range.b);
   bg+='<rect x="'+x+'" y="'+(l.y-l.h)+'" width="'+Math.max(.4,end-x)+'" height="'+(l.h+1.2)+'" fill="#aacdf7" opacity=".8"/>'
  }
  if(active&&mode==='edit'&&overflow){
   for(const cell of l.chars)if(cell.missing)bg+=missingMarker(b,l,cell)
  }
 }
 out=drawInk(b,trial);
 if(isActive&&editID===b.id&&!scoped()&&!overflow){
  let n=range?.a??0,l=lineAt(lines,n);
  out+='<path class="caret" d="M'+xOf(l,n)+' '+(l.y-l.h)+'v'+(l.h+1)+'" stroke-width=".55"/>'
 }
 return bg+'<g fill="#1d304c" stroke="#1d304c">'+out+'</g>'
}
function svg(p,pure=false,extra='',region='0 0 '+pw(p)+' '+ph(p),lens=false,active=false){
 const boxes=mode==='anchor'&&(active||lens)?pages[p].filter(b=>!b.kind).map(b=>
  '<rect class="anchorBox" x="'+b.x+'" y="'+b.y+'" width="'+b.w+'" height="'+b.h+'"/>').join(''):'';
 return '<svg class="sheetSvg" viewBox="'+region+'" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'+(pure?'':backdrop(p,active||lens))+boxes+pages[p].map(b=>ink(b,active)).join('')+extra+'</svg>'
}

function mark(a){
 return a?'<g transform="translate('+a.x+' '+a.y+')" fill="none" stroke="#bc4e27" stroke-width=".4"><circle r="3.4"/><path d="M-6 0H6M0 -6V6"/></g>':''
}
function rect(e,b){
 Object.assign(e.style,{left:b.x*100/pw()+'%',top:b.y*100/ph()+'%',width:b.w*100/pw()+'%',height:b.h*100/ph()+'%'})
}

// Keep the decoded PDF image mounted across edits and preview changes.
const paperImage=el('img','paperImage'),inkLayer=el('div','inkLayer');
paperImage.alt='';
sheet.append(paperImage,inkLayer);
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
const fadeTiming={duration:250,easing:'cubic-bezier(.3,0,.2,1)'};
let shownPaper=null,previousPaper=null;
function holdPaper(){
 if(reducedMotion.matches)return;
 if(previousPaper&&!previousPaper.dataset.fading)return;
 previousPaper?.remove();
 const old=el('div','outgoingPage',paperImage.cloneNode());
 const ink=inkLayer.querySelector('.sheetSvg');
 if(ink)old.append(ink.cloneNode(true));
 const layer=el('div','previousPaper',old);
 layer.inert=true;
 previousPaper=layer;
 sheet.append(layer);
 // An opaque theme-colored layer separates the two pages, even on cache hits.
 layer.outgoing=old.animate([{opacity:1},{opacity:0}],{
  duration:165,easing:'ease-in',fill:'forwards'
 }).finished
}
function releasePaper(){
 const layer=previousPaper,ctx=source,i=page;
 if(!layer||layer.dataset.fading||view.dataset.wait==='true'||layer.loading===i)return;
 layer.loading=i;
 const ready=shownPaper?paperImage.decode():Promise.resolve();
 Promise.all([layer.outgoing,ready.catch(()=>{})]).then(()=>{
  if(previousPaper!==layer||layer.loading!==i)return;
  const done=()=>{layer.remove();if(previousPaper===layer)previousPaper=null};
  if(reducedMotion.matches||source!==ctx||page!==i)return done();
  layer.dataset.fading='true';
  layer.animate([{opacity:1},{opacity:0}],{duration:205,delay:35,easing:'ease-out'}).finished.then(done,done)
 })
}
function paint(){ensurePaper();scheduleLayout();
 const url=source?.images.get('p'+page);
 const [x,y,w,h]=paperBox(page);
 Object.assign(paperImage.style,{left:x/pw()*100+'%',top:y/ph()*100+'%',width:w/pw()*100+'%',height:h/ph()*100+'%'});
 if(url!==shownPaper){
  shownPaper=url;
  if(url)paperImage.src=url;else paperImage.removeAttribute('src')
 }
 releasePaper();
 inkLayer.innerHTML=svg(page,true,mode==='anchor'?mark(anchor):mode==='edit'&&anchors[page]?mark(anchors[page]):'',undefined,false,true);

 if(mode==='edit'&&!drawing)for(let b of pages[page]){
   if(b.kind)continue;
   let hit=el('div','hit'+(chosen(b)?' chosen':'')+(layout(b).overflow?' bad':'')+(b.id===editID?' typing':''));
   hit.dataset.id=b.id;rect(hit,b);
   if(b.locked){
    hit.classList.add('locked');hit.append(icon('lock'));inkLayer.append(hit);continue
   }
   if(cardMode){inkLayer.append(hit);continue}
   for(let k of ['n','e','s','w']){
    let edge=el('i','edge '+k);edge.dataset.dir=k;hit.append(edge)
   }
   for(let k of ['nw','n','ne','e','se','s','sw','w']){
    let h=el('i','handle');h.dataset.dir=k;
    h.style.left=k.includes('w')?'0':k.includes('e')?'100%':'50%';
    h.style.top=k.includes('n')?'0':k.includes('s')?'100%':'50%';h.style.cursor=k+'-resize';hit.append(h)
   }
   inkLayer.append(hit)
 }
 locateInput()
}
function place(){
 let w=sheet.offsetWidth,h=sheet.offsetHeight;
 panX=clamp(panX,Math.min(0,56-(w+view.clientWidth)/2),Math.max(0,(w+view.clientWidth)/2-56));
 panY=clamp(panY,Math.min(0,56-(h+view.clientHeight)/2),Math.max(0,(h+view.clientHeight)/2-56));
 sheet.style.left='calc(50% + '+panX+'px)';sheet.style.top='calc(50% + '+panY+'px)';locateInput();originCue()
}

function movePageFrame(){
 const col=$('pages'),miniature=col.children[page]?.firstElementChild;
 if(!miniature?.offsetWidth)return;
 const box=miniature.getBoundingClientRect(),bounds=col.getBoundingClientRect();
 col.style.setProperty('--frame-x',box.left-bounds.left-col.clientLeft+col.scrollLeft+'px');
 col.style.setProperty('--frame-y',box.top-bounds.top-col.clientTop+col.scrollTop+'px');
 col.style.setProperty('--frame-w',box.width+'px');
 col.style.setProperty('--frame-h',box.height+'px')
}
new ResizeObserver(movePageFrame).observe($('pages'));
function pagesView(){
 const col=$('pages');col.replaceChildren();
 pages.forEach((blocks,i)=>{
  let b=ui.button('',()=>go(i));b.className='thumbnail';b.setAttribute('aria-label','第 '+(i+1)+' 页');b.setAttribute('aria-current',String(i===page));
  b.append(el('span','mini'),el('span','pageno',String(i+1)));col.append(b);mini(i)
 });
 watchPages(col);
 movePageFrame();
 col.children[page]?.scrollIntoView({block:'nearest',behavior:reducedMotion.matches?'instant':'smooth'})
}
function mini(i){
 let button=$('pages').children[i];if(!button)return;
 button.firstElementChild.style.aspectRatio=pw(i)+' / '+ph(i);button.firstElementChild.innerHTML=svg(i);
 let num=button.lastChild;num.textContent=i+1;
 if(anchors[i])button.firstElementChild.append(el('span','originDot',icon('target')));
 if(pages[i].length){let dot=el('i','');if(pages[i].some(b=>layout(b).overflow))dot.style.background='var(--error)';num.append(dot)}
}
function fit(){
 let pad=parseInt(getComputedStyle(view).padding)*2;
 let ratio=zoom?zoom*96/25.4:Math.min((view.clientHeight-pad)/ph(),(view.clientWidth-pad)/pw());
 ratio=Math.max(.18,ratio);
 sheet.style.width=pw()*ratio+'px';sheet.style.height=ph()*ratio+'px';$('zoom').textContent=Math.round(ratio*25.4/96*100)+'%';
 place()
}
let zoomFrame=0,zoomTarget=0;
function stopZoom(){
 cancelAnimationFrame(zoomFrame);zoomFrame=0
}
function smoothZoom(factor){
 const start=sheet.getBoundingClientRect().width*25.4/96/pw();
 const fromX=panX,fromY=panY,begin=performance.now();
 const pad=parseInt(getComputedStyle(view).padding)*2;
 const auto=Math.max(.18,Math.min((view.clientHeight-pad)/ph(),(view.clientWidth-pad)/pw()))*25.4/96;
 const target=factor?clamp((zoomFrame?zoomTarget:start)*factor,.25,3.5):factor===0?auto:1;
 stopZoom();zoomTarget=target;
 const ratio=factor?target/start:0;
 function step(now){
  const t=reducedMotion.matches?1:clamp((now-begin)/240,0,1),v=1-(1-t)**3;
  zoom=t===1&&factor===0?0:start+(target-start)*v;
  panX=fromX*(1+(ratio-1)*v);panY=fromY*(1+(ratio-1)*v);
  fit();
  zoomFrame=t<1?requestAnimationFrame(step):0
 }
 step(begin)
}
view.addEventListener('pointerdown',stopZoom,true);
function magnify(delta,event){
 stopZoom();
 let r=sheet.getBoundingClientRect(),v=view.getBoundingClientRect();
 let x=event?event.clientX:v.left+v.width/2,y=event?event.clientY:v.top+v.height/2;
 let rx=(x-r.left)/r.width,ry=(y-r.top)/r.height;
 zoom=clamp((zoom||r.width*25.4/96/pw())*delta,.25,3.5);fit();
 let end=sheet.getBoundingClientRect();panX+=x-end.left-rx*end.width;panY+=y-end.top-ry*end.height;place()
}
new ResizeObserver(fit).observe(view);
view.addEventListener('wheel',e=>{e.preventDefault();if(!drag&&e.deltaY){hideMenu();magnify(Math.exp(-clamp(e.deltaY*(e.deltaMode?30:1),-150,150)*.0016),e)}},{passive:false});
const inline=el('textarea','');inline.id='inline';inline.spellcheck=false;inline.tabIndex=-1;
inline.maxLength=20000;inline.setAttribute('aria-label','纸面文字编辑');root.append(inline);
function locateInput(){
 if(!editID||!selectedItem())return;
 let n=range?.a??0,l=lineAt(layout(selectedItem()).lines,n),r=sheet.getBoundingClientRect();
 inline.style.left=clamp(r.left+xOf(l,n)*r.width/pw(),0,innerWidth-1)+'px';
 inline.style.top=clamp(r.top+l.y*r.height/ph(),0,innerHeight-2)+'px'
}
function readSelection(source){
 if(!selectedItem()||source!==document.activeElement||mode!=='edit')return;
 if(source===inline&&editID!==selected)return;
 selectionSource=source;
 range={id:selected,a:source.selectionStart,b:source.selectionEnd};
 paint();syncControls()
}
function watch(source){
 source.addEventListener('selectionchange',()=>readSelection(source));
 source.onselect=source.onkeyup=source.onmouseup=()=>readSelection(source);
 source.oninput=()=>{let b=selectedItem();if(b&&mode==='edit')changeText(b,source)};
 source.onfocus=()=>{if(source!==inline){editID=null;inline.hidden=true}readSelection(source)}
}
watch(inline);inline.hidden=true;
function markRange(a,z=a){
 inline.setSelectionRange(Math.min(a,z),Math.max(a,z),a>z?'backward':'forward');readSelection(inline)
}
function beginEdit(b,n=b.text?.length){
 if(b.kind||drawing)return;
 if(blocked([b]))return;
 if(cardMode||more.length||selected!==b.id)select(b.id);
 editID=b.id;inline.hidden=false;inline.value=b.text;
 inline.focus({preventScroll:true});markRange(n);sync()
}
function stopEdit(){
 editID=null;range=null;selectionSource=null;inline.hidden=true;
}
inline.onkeydown=e=>{
 if(e.isComposing||e.ctrlKey||e.metaKey||!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;
 e.preventDefault();
 let back=inline.selectionDirection==='backward',n=back?inline.selectionStart:inline.selectionEnd;
 let lines=layout(selectedItem()).lines,l=lineAt(lines,n),j=lines.indexOf(l);
 let target=e.key==='Home'?l.a:e.key==='End'?l.z:nearest(lines[clamp(j+(e.key==='ArrowUp'?-1:1),0,lines.length-1)],xOf(l,n));
 markRange(e.shiftKey?(back?inline.selectionEnd:inline.selectionStart):target,target)
};
function syncControls(){
 if(mode!=='edit')return;
 let b=selectedItem()||textDefaults,active=!drawing;
 // Inherit only the box's primary face, never a range style or a fallback.
 if(selected&&active&&!more.length&&!b.kind)textDefaults.font=b.font;
 for(const c of document.querySelectorAll('#formatTools button')){
  if(c.tagName!=='BUTTON')continue;
  c.disabled=!active;
  if(c.dataset.key)c.setAttribute('aria-pressed',String(active&&(c.dataset.key==='align'?common('align')===c.dataset.val:common(c.dataset.key)===true)))
 }
 const bar=$('formatTools');
 if(bar){
  const activeId=bar.querySelector('[aria-pressed=true]')?.id||'';
  if(activeId!==bar.dataset.activeId){
   bar.dataset.activeId=activeId;
   positionIndicator(bar)
  }
 }
 if(!$('font'))return;
 syncFontChain(b);
 for(let k of ['font','size','gap','line']){
  const c=$(k);if(!c)continue;
  if(k==='font'){
   const value=common(k);
   c.value=value??'';
   c.firstElementChild.textContent=fonts[value]??'混合';
   continue
  }
  if(c===document.activeElement)continue;
  const v=common(k);c.value=v==null?'':round(v);c.placeholder='混合'
 }
 if($('length'))$('length').textContent=scoped()?'已选 '+Array.from(b.text.slice(range.a,range.b)).length+' 字':Array.from(b.text.replace(/\s/g,'')).length+' 字';
 $('info').textContent=more.length?'已选 '+(more.length+1)+' 项':editID?'编辑文字':pageItemCounts(page)
}
function formatBar(m){
 m.className='format';
 for(const [id,delta,title] of [['sizeUp',.5,'增大字体'],['sizeDown',-.5,'减小字体']]){
  const bt=ib(id,'edit',title+' · 0.5 mm',()=>{
   const val=common('size')??style(selectedItem(),scoped()?range.a:0).size;
   format({size:round(clamp(val+delta,.001,2000))})
  });
  bt.replaceChildren(el('span','aa','A',el('sup','',delta>0?'+':'−')));m.append(bt)
 }
 m.append(el('i','sep'));
 ['start','center','end'].forEach((a,i)=>{
  const bt=ib('align'+i,a,['左对齐','居中','右对齐'][i],()=>format({align:a}));bt.dataset.key='align';bt.dataset.val=a;m.append(bt)
 });
 m.append(el('i','sep'),ib('fmtReset','roll','清除字符格式',()=>format({...freshStyle,size:(selectedItem()||textDefaults).size,font:(selectedItem()||textDefaults).font})))
}

function dimension(name,value,min,max,change,unit='mm',id=''){
 const input=el('input','pv-input');input.type='number';input.value=round(value);input.step=unit==='ms'?1:id==='penDown'?.01:.1;input.min=min;input.max=max;
 if(id) input.id=id;
 input.onchange=()=>{let n=input.valueAsNumber;if(!Number.isFinite(n)){input.value=round(value);return}value=round(clamp(n,min,max));if(unit==='ms')value=Math.round(value);input.value=value;change(value)};
 input.onkeydown=e=>{if(e.key==='Enter')input.blur()};
 return el('label','stack',name,el('div','dim',input,el('span','',unit)))
}
function toggle(title,on,fn){
 const input=el('input','');input.type='checkbox';input.checked=on;input.setAttribute('aria-label',title);input.onchange=()=>fn(input.checked);
 return el('label','switch',input,el('i',''))
}
const foldObserver=new ResizeObserver(entries=>{
 for(const {target:d} of entries){
  if(!d.open||!d.isConnected)continue;
  const panel=$('content'),bottom=d.getBoundingClientRect().bottom-panel.getBoundingClientRect().bottom;
  if(bottom>0)panel.scrollTop+=bottom+8
 }
});
function fold(title,...children){
 const d=el('details','pv-fold',el('summary','',title),...children);
 foldObserver.observe(d);
 return d
}

// Trial layouts are isolated from the document, undo history and export cache.
const fontTrial=new Map(),fontList=el('div','');
fontList.id='fontList';fontList.hidden=true; fontList.tabIndex=-1;
fontList.setAttribute('role','listbox');fontList.setAttribute('aria-label','字体');
root.append(fontList);
let trialTimer,trialVersion=0,trialIndex=-1,trialRequest=null;
function clearFontTrial(restore=true){
 clearTimeout(trialTimer);trialVersion++;trialIndex=-1;
 fontList.removeAttribute('aria-activedescendant');
 fontList.querySelector('.trial')?.classList.remove('trial');
 if(restore&&fontTrial.size){fontTrial.clear();redrawFontTrial()}
}
function redrawFontTrial(){
 // Keep the hit targets intact when dismissing the list with a canvas click.
 if(mode==='edit'&&inkLayer.firstElementChild)
  inkLayer.firstElementChild.outerHTML=svg(page,true,mark(anchors[page]),undefined,false,true)
}
function tryFont(index){
 if(index===trialIndex||fontList.hidden||fontList.inert)return;
 const unchanged=index===common('font');
 clearFontTrial(unchanged);
 trialIndex=index;
 const item=fontList.children[index];
 item.classList.add('trial');fontList.setAttribute('aria-activedescendant',item.id);
 if(unchanged)return;
 previewFontChange(blocks=>applyFormat(blocks,{font:index}))
}
function previewFontChange(apply){
 const version=trialVersion,ctx=source,i=page,policy=fontRevision();
 const originals=group().filter(b=>b.text.trim()),keys=originals.map(inkKey);
 if(!originals.length)return;
 const current=()=>version===trialVersion&&source===ctx&&i===page&&policy===fontRevision()&&
  originals.every((b,n)=>group().includes(b)&&inkKey(b)===keys[n]);
 trialTimer=setTimeout(async()=>{
  // The desktop layout worker is serial. Skip obsolete hovers before queuing more work.
  if(trialRequest)await trialRequest.catch(()=>{});
  if(!current())return;
  const blocks=structuredClone(originals);
  apply(blocks);
  try{
   trialRequest=requestNative('layout',{version:source.version,page:page+1,size:sizes[page],blocks});
   const results=await trialRequest;
   if(!current())return;
   originals.forEach((b,i)=>fontTrial.set(b,{...results[i],x:b.x,y:b.y}));
   redrawFontTrial()
  }catch(error){
   if(version===trialVersion){clearFontTrial();toast('无法预览该字体')}
  }finally{trialRequest=null}
 },65)
}
function closeFontList(){
 if(fontList.hidden||fontList.inert)return;
 revealOptions(fontList,false,()=>fontList.hidden=true);
 $('font')?.setAttribute('aria-expanded','false');
 clearFontTrial()
}
function chooseFont(index){
 closeFontList();
 $('font')?.focus({preventScroll:true});
 if(index!==common('font'))format({font:index})
}
function toggleFontList(){
 if(!fontList.hidden&&!fontList.inert){closeFontList();return}
 const trigger=$('font'),value=common('font');
 fontList.replaceChildren(...fonts.map((name,i)=>{
  const item=el('div','',name);
  item.id='fontOption'+i;item.setAttribute('role','option');
  item.setAttribute('aria-selected',String(i===value));
  item.onpointerenter=()=>tryFont(i);
  item.onclick=()=>chooseFont(i);
  return item
 }));
 openOptions(trigger,fontList,value??0)
}
function optionPicker(id,title,entries,value,change,listId=id+'Options',preview=null){
 const trigger=btn('',toggle);
 trigger.className='pv-select';trigger.id=id;
 trigger.append(el('span','clip'),icon('down'));
 trigger.setAttribute('aria-label',title);
 trigger.setAttribute('aria-haspopup','listbox');trigger.setAttribute('aria-expanded','false');
 trigger.setAttribute('aria-controls',listId);
 const list=el('div','optionMenu');list.id=listId;list.popover='manual';list.tabIndex=-1;
 list.setAttribute('role','listbox');list.setAttribute('aria-label',title);
 let active=0,events;
 function highlight(i){
  active=clamp(i,0,entries.length-1);
  list.querySelector('.trial')?.classList.remove('trial');
  const item=list.children[active];item.classList.add('trial');
  list.setAttribute('aria-activedescendant',item.id);
  preview?.(entries[active][0])
 }
 if(preview)list.onpointerleave=()=>clearFontTrial();
 function close(focus=false){
  if(preview)clearFontTrial();
  events?.abort();
  trigger.setAttribute('aria-expanded','false');
  revealOptions(list,false,()=>{
   if(list.matches(':popover-open'))list.hidePopover();
   list.remove()
  });
  if(focus)trigger.focus({preventScroll:true})
 }
 function toggle(){
  if(list.isConnected&&!list.inert){close();return}
  const host=trigger.closest('dialog')||root;
  if(!list.isConnected)host.append(list);
  active=entries.findIndex(([key])=>String(key)===trigger.value);
  list.querySelector('.trial')?.classList.remove('trial');
  list.setAttribute('aria-activedescendant',list.children[active].id);
  openOptions(trigger,list,active);
  events=new AbortController();
  const opts={capture:true,signal:events.signal};
  const outside=e=>{if(!list.contains(e.target)&&!trigger.contains(e.target))close()};
  document.addEventListener('pointerdown',outside,opts);
  document.addEventListener('scroll',outside,opts);
  host.addEventListener('close',()=>close(),opts);
  window.addEventListener('resize',()=>close(),opts)
 }
 function choose(i){
  close(true);trigger.value=String(entries[i][0]);trigger.onchange()
 }
 entries.forEach(([,name],i)=>{
  const item=el('div','',name);
  item.id=listId+'-'+i;item.setAttribute('role','option');
  item.onpointerenter=()=>highlight(i);
  item.onpointerleave=()=>item.classList.remove('trial');
  item.onclick=()=>choose(i);list.append(item)
 });
 list.onkeydown=e=>{
  if(e.key==='Tab'){close(true);return}
  e.preventDefault();e.stopPropagation();
  if(e.key==='Escape'){close(true);return}
  if(e.key==='Enter'||e.key===' '){choose(active);return}
  if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;
  highlight(e.key==='Home'?0:e.key==='End'?entries.length-1:active+(e.key==='ArrowUp'?-1:1));
  list.children[active].scrollIntoView({block:'nearest'})
 };
 trigger.setChoice=key=>{
  trigger.value=String(key);
  entries.forEach(([v,name],i)=>{
   const selected=String(v)===trigger.value;
   if(selected)trigger.firstElementChild.textContent=name;
   list.children[i].setAttribute('aria-selected',String(selected))
  })
 };
 trigger.onchange=()=>{trigger.setChoice(trigger.value);change(trigger.value)};
 trigger.setChoice(value);
 return trigger
}
// Animate the reveal edge without scaling text or changing list layout.
function revealOptions(list,opening,done){
 const previous=list.reveal;
 const start=previous?getComputedStyle(list).clipPath:opening?'inset(0 0 100% 0)':'inset(0)';
 previous?.cancel();
 list.reveal=null;
 list.inert=!opening;
 if(reducedMotion.matches){done?.();return}
 const motion=list.animate([{clipPath:start},{clipPath:opening?'inset(0)':'inset(0 0 100% 0)'}],
  {duration:opening?190:155,easing:getComputedStyle(root).getPropertyValue('--pv-ease').trim()||'ease-out'});
 list.reveal=motion;
 motion.onfinish=()=>{
  if(list.reveal!==motion)return;
  list.reveal=null;done?.()
 }
}
function openOptions(trigger,list,index){
 const rect=trigger.getBoundingClientRect();
 const menuWidth=trigger.closest('.fontChain')?trigger.closest('.fontChain').clientWidth:rect.width;
 const below=innerHeight-rect.bottom,above=rect.top,up=below<240&&above>below;
 Object.assign(list.style,{left:Math.min(rect.left,innerWidth-menuWidth-10)+'px',width:menuWidth+'px',
  maxHeight:Math.min(330,Math.max(50,(up?above:below)-14))+'px',
  top:up?'auto':rect.bottom+4+'px',bottom:up?innerHeight-rect.top+4+'px':'auto'});
 trigger.setAttribute('aria-expanded','true');
 if(list.popover){if(!list.matches(':popover-open'))list.showPopover()}
 else list.hidden=false;
 revealOptions(list,true);
 list.focus({preventScroll:true});
 list.children[index]?.scrollIntoView({block:'nearest'})
}
fontList.onpointerleave=()=>clearFontTrial();
fontList.onpointerdown=e=>e.preventDefault();
fontList.onkeydown=e=>{
 const key=e.key;
 e.stopPropagation();
 if(key==='Tab'){closeFontList();$('font')?.focus({preventScroll:true});return}
 e.preventDefault();
 if(key==='Escape'){closeFontList();$('font')?.focus({preventScroll:true});return}
 if(key==='Enter'||key===' '){if(trialIndex>=0)chooseFont(trialIndex);return}
 if(!['Home','End','ArrowUp','ArrowDown'].includes(key))return;
 const i=trialIndex<0?common('font')??0:trialIndex;
 const next=key==='Home'?0:key==='End'?fonts.length-1:clamp(i+(key==='ArrowDown'?1:-1),0,fonts.length-1);
 tryFont(next);fontList.children[next]?.scrollIntoView({block:'nearest'})
};
document.addEventListener('pointerdown',e=>{
 if(!fontList.hidden&&!fontList.contains(e.target)&&!$('font')?.contains(e.target))closeFontList()
},true);
window.addEventListener('blur',closeFontList);
window.addEventListener('resize',closeFontList);
$('content').addEventListener('scroll',closeFontList);

function slider(name,id,value,change,min=0,max=100,step=1,unit='%'){
 const input=el('input','');input.type='range';input.id=id;input.min=min;input.max=max;
 input.step=step;input.value=value;input.setAttribute('aria-label',name);
 const output=el('output','',value+unit);output.htmlFor=id;
 const caption=el('label','pv-muted',name);caption.htmlFor=id;
 input.oninput=()=>{output.value=input.value+unit;change(+input.value)};
 input.setAttribute('aria-description','滚轮向上增大，向下减小，每格 '+step+unit+'。');
 input.addEventListener('wheel',event=>{
  if(!event.deltaY||event.ctrlKey||event.metaKey||busy||input.disabled||input.closest('[inert]'))return;
  event.preventDefault();
  const before=input.value;
  if(event.deltaY<0)input.stepUp();else input.stepDown();
  if(input.value!==before)input.dispatchEvent(new Event('input',{bubbles:true}))
 },{passive:false});
 return row(caption,input,output)
}
function parameterSlider(name,id,value,change,min=0,max=100,step=1,unit='%'){
 const number=el('input','pv-input');
 number.inputMode=step<1?'decimal':'numeric';
 number.setAttribute('aria-label',name);
 const line=slider(name,id,value,v=>{number.value=v;change(v)},min,max,step,unit);
 const range=line.querySelector('input');
 number.value=range.value;
 line.classList.add('parameterRow');
 line.lastChild.replaceWith(el('div','dim parameterValue',number,el('span','',unit.trim())));
 const format=step<1?/^\d{1,3}(?:\.\d?)?$/:/^\d{1,3}$/;
 function allowed(text){return text===''||(format.test(text)&&Number(text)<=max)}
 number.onbeforeinput=e=>{
  if(e.data==null||!e.inputType.startsWith('insert'))return;
  const next=number.value.slice(0,number.selectionStart)+e.data+number.value.slice(number.selectionEnd);
  if(!allowed(next))e.preventDefault()
 };
 number.oninput=()=>{
  if(!allowed(number.value)){number.value=range.value;return}
  if(number.value!==''&&+number.value>=min){range.value=number.value;change(+range.value)}
 };
 number.onblur=()=>{number.value=range.value};
 number.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();number.blur()}};
 return line
}
function simulationSettings(b){
 if(blocked())return;
 const settings=b.simulation||{},changes={},strengths=b.strengths?.slice()||Array(5).fill(b.power);
 const changed=new Set();
 const ink=['字高变化','字宽变化','倾斜角度','笔画偏移','笔画弯曲'].map((name,i)=>
  parameterSlider(name,'variation'+i,strengths[i],v=>{strengths[i]=v;changed.add(i)}));
 const d=dialog('手写模拟参数',col(
  el('strong','','随机笔迹'),...ink,
  parameterSlider('上下浮动','verticalShift',settings.vertical??0,v=>changes.vertical=v),
  rule(),el('strong','','随机涂改'),
  parameterSlider('涂改概率','correctionRate',settings.rate??5,v=>changes.rate=v,0,100,.1),
  parameterSlider('划线浓度','correctionDensity',settings.strength??50,v=>changes.strength=v),
  parameterSlider('双字涂改占比','pairChance',settings.pair??30,v=>changes.pair=v),
  parameterSlider('双字调换概率','swapChance',settings.swap??30,v=>changes.swap=v),
  parameterSlider('划线位置','strikeHeight',settings.height??50,v=>changes.height=v,25,75),
  parameterSlider('重写间隔','rewriteGap',settings.gap??.6,v=>changes.gap=v,0,5,.1,' mm'),
  row(btn('取消',()=>d.close()),btn('应用参数',()=>{
   d.close();
   if(!changed.size&&!Object.keys(changes).length)return;
   batch(item=>{
    const data={};
    if(changed.size){
     data.strengths=item.strengths?.slice()||Array(5).fill(item.power);
     for(const i of changed)data.strengths[i]=strengths[i];
     data.power=round(data.strengths.reduce((a,b)=>a+b,0)/5)
    }
    if(Object.keys(changes).length)data.simulation={...item.simulation,...changes};
    return data
   });
   inspect();sync()
  },true))
 ));
 d.classList.add('simulationDialog')
}
function simulationPanel(b){
 const settings=b.simulation||{};
 const adjust=(key,value,history='')=>batch(item=>({simulation:{...item.simulation,[key]:value}}),history);
 const freshSeed=()=>Math.floor(Math.random()*2147483648);
 function section(title,enabled,change,reroll,...controls){
  const body=el('div','simulationSliders',col(...controls));
  body.inert=!enabled;
  const roll=ib('','roll',title==='随机笔迹'?'换一组笔迹':'换一组涂改',reroll);
  roll.dataset.action=roll.getAttribute('aria-label');roll.disabled=!enabled;
  const sw=toggle(title,enabled,on=>{
   change(on);body.inert=!on;roll.disabled=!on
  });
  return el('div','simulationSection',row(el('span','',title),el('div','line',roll,sw)),body)
 }
 const panel=col(
  row(el('strong','','手写模拟'),ib('simulationSettings','settings','手写模拟参数',()=>simulationSettings(b))),
  el('div','variantControl',parameterSlider('单字多形频率','variantRate',settings.variant_rate??0,v=>adjust('variant_rate',v,'variants'))),
  section('随机笔迹',b.random,on=>batch({random:on}),()=>batch({seed:freshSeed()}),
   slider('强度','inkPower',b.power,v=>batch(item=>({power:v,strengths:undefined,simulation:{...item.simulation,vertical:v}}),'power'))),
  section('随机涂改',!!settings.correct,on=>adjust('correct',on),()=>adjust('seed',freshSeed()),
   slider('强度','strikePower',settings.strength??50,v=>batch(item=>({
    simulation:{...item.simulation,strength:v,rate:v/10}
   }),'strength')))
 );
 panel.querySelector('.variantControl').hidden=true;
 panel.classList.add('simulation');return panel
}
// Keep the outgoing field in flow until the rest of the tools slide back.
function slideBody(tools,old){
 const current=$('text')?.parentElement;
 if(reducedMotion.matches||!!old===!!current)return;
 const field=current||old;
 if(!field)return;
 if(!current){
  field.inert=true;
  for(const node of field.querySelectorAll('[id]')){
   node.dataset.copy=node.id;node.removeAttribute('id')
  }
  tools.prepend(field)
 }
 const height=field.offsetHeight,gap=parseFloat(getComputedStyle(tools).rowGap)||0;
 const frames=[{height:'0px',marginBottom:-gap+'px',transform:'translateY(-14px)',clipPath:'inset(0 0 100% 0)'},
               {height:height+'px',marginBottom:'0px',transform:'translateY(0)',clipPath:'inset(0 0 0 0)'}];
 const motion=field.animate(current?frames:frames.reverse(),{duration:215,easing:'cubic-bezier(.2,.72,.26,1)',id:'slideBody'});
 if(!current)motion.finished.then(()=>field.remove(),()=>field.remove())
}
function syncFontChain(block){
 const chain=$('font').parentElement,items=selected?group():[block];
 if(!chain.classList.contains('fontChain'))return;
 const data=items.map(b=>b.text?currentInk(b):{fallbacks:[],menus:[]});
 // Keep the current controls mounted while a later keystroke is being laid out.
 if(data.some(entry=>!entry))return;
 // Resolve alternative faces only for the active selection.
 for(const [i,entry] of data.entries()){
  if(!entry.deferred)continue;
  entry.deferred=false;
  const b=items[i],ctx=source;
  requestNative('layout',{page:page+1,version:ctx.version,size:sizes[page],blocks:[b]}).then(([full])=>{
   if(ctx!==source||currentInk(b)!==entry)return;
   entry.menus=full.menus;
   syncControls()
  }).catch(e=>{if(ctx===source)warn(e.message)})
 }
 const control=$('variantRate')?.closest('.variantControl');
 if(control){
  const cache=source.variantFonts??=new Map();
  for(const b of items){
   if(b.text||cache.has(b.font))continue;
   const index=b.font,ctx=source;
   cache.set(index,false);
   requestNative('fontVariants',{version:ctx.version,page:page+1,font:index}).then(multi=>{
    cache.set(index,multi);
    if(ctx===source&&multi)syncControls()
   }).catch(()=>cache.delete(index))
  }
  control.hidden=!data.some((entry,i)=>entry.multi||(!items[i].text&&cache.get(items[i].font)))
 }
 // The most complete chain is the editing template for the selection.
 const depth=it=>(it.fallbacks?.length||0)+(it.menus?.length||0);
 const plan=data.reduce((best,it)=>depth(it)>depth(best)?it:best,{});
 const {fallbacks=[],menus=[]}=plan;
 const signature=JSON.stringify([settings.autoFallback,fallbacks,menus]);
 if(chain.dataset.plan===signature)return;
 chain.dataset.plan=signature;
 const old=[...chain.children].filter(n=>!n.inert),rects=old.map(n=>n.getBoundingClientRect());
 chain.getAnimations({subtree:true}).filter(a=>a.id==='fontMotion').forEach(a=>a.cancel());
 chain.querySelectorAll('[inert]').forEach(n=>n.remove());
 const oldHeight=chain.offsetHeight;
 for(const node of old.slice(1))node.remove();
 menus.forEach((indices,slot)=>{
  const entries=indices.map(i=>[i,fonts[i]]);
  if(fallbacks[slot]===undefined)entries.unshift([-1,'选择补充字体']);
  else entries.push([-1,settings.autoFallback?'自动':'移除补充字体']);
  const choice=value=>{
   if(value<0)return fallbacks.slice(0,slot);
   const next=fallbacks.slice();
   next[slot]=value;
   return [...new Set(next)]
  };
  const current=fallbacks[slot]??-1;
  const picker=optionPicker('fallback'+slot,'补充字体',entries,current,value=>{
   if(+value<0&&current<0)return;
   const next=choice(+value);
   if(group().some(b=>JSON.stringify(b.fallbacks||[])!==JSON.stringify(next)))
    batch(()=>({fallbacks:next.slice()}))
  },'fallback'+slot+'Options',value=>{
   const unchanged=value===current&&group().length===1;
   clearFontTrial(unchanged);
   if(!unchanged)previewFontChange(blocks=>{
    for(const block of blocks)block.fallbacks=choice(value)
   })
  });
  picker.classList.add('fallbackPicker');
  picker.disabled=items.some(b=>b.locked);
  chain.append(picker)
 });
 // Six tracks allow a final row of one, two or three equal-width pickers.
 const count=chain.children.length;
 for(const [i,node] of [...chain.children].entries()){
  const rowSize=Math.min(3,count-Math.floor(i/3)*3);
  node.style.gridColumn='span '+6/rowSize
 }
 if(reducedMotion.matches||old.length===count)return;
 const motion={id:'fontMotion',duration:210,easing:'cubic-bezier(.2,.72,.26,1)'};
 const bounds=chain.getBoundingClientRect();
 if(oldHeight!==chain.offsetHeight)chain.animate([{height:oldHeight+'px'},{height:chain.offsetHeight+'px'}],motion);
 for(const [i,node] of [...chain.children].entries()){
  const r=node.getBoundingClientRect(),prev=rects[i];
  if(prev)node.animate([{width:prev.width+'px'},{width:r.width+'px'}],motion);
  else node.animate([{opacity:0,transform:'translateX(55%)'},{opacity:1,transform:'none'}],motion)
 }
 for(let i=chain.children.length;i<old.length;i++){
  const node=old[i],r=rects[i];
  node.inert=true;node.removeAttribute('id');node.removeAttribute('aria-controls');
  Object.assign(node.style,{position:'absolute',gridColumn:'auto',left:r.left-bounds.left+'px',top:r.top-bounds.top+'px',width:r.width+'px'});
  chain.append(node);
  node.animate([{opacity:1,transform:'none'},{opacity:0,transform:'translateX(65%)'}],motion).onfinish=()=>node.remove()
 }
}
function showEditor(c,b,single){
 if(single){
  const text=el('textarea','pv-input'),count=el('span','pv-muted');
  text.value=b.text;text.id='text';text.rows=3;text.maxLength=20000;text.spellcheck=false;
  text.placeholder='输入要补写的文字';watch(text);count.id='length';
  c.append(el('label','stack',row('正文',count),text))
 }
 const ft=btn('',toggleFontList);
 ft.id='font';ft.className='pv-select';ft.append(el('span','clip',fonts[b.font]),icon('down'));
 ft.setAttribute('aria-haspopup','listbox');ft.setAttribute('aria-expanded','false');
 ft.setAttribute('aria-controls','fontList');
 let fields=el('div','fields');
 function coords(){
  fields.replaceChildren(...[['X', 'x',0,pw()-b.w],['Y','y',0,ph()-b.h],['宽度','w',4,pw()-b.x],['高度','h',5,ph()-b.y]].map(([label,k,min,max])=>dimension(label,b[k],min,max,v=>{update({[k]:v});coords()},'mm','field'+k)))
 }

 function metric(title,k,min,max){
  const apply=value=>{
   const item=selectedItem()||textDefaults;
   if(mode!=='edit'||busy||value===common(k))return;
   format({[k]:value},['metric',selected,...more,k,...span(item)].join(':'))
  };
  const field=dimension(title,b[k]??0,min,max,apply,'mm',k);
  const input=field.querySelector('input');
  const increment=k==='gap' ? 0.1 : 0.5;
  input.step=increment;
  input.setAttribute('aria-description','滚轮向上增大，向下减小，每格 '+increment+' 毫米。');
  input.oninput=()=>{
   const value=input.valueAsNumber;
   if(value>=min&&value<=max)apply(round(value))
  };
  field.querySelector('.dim').addEventListener('wheel',event=>{
   if(!event.deltaY||event.ctrlKey||event.metaKey)return;
   event.preventDefault();
   const item=selectedItem()||textDefaults;
   if(mode!=='edit'||busy)return;
   const i=scoped()?range.a:0;
   const base=common(k)??(k==='line'?para(item,i):style(item,i))[k];
   const next=round(clamp(base-Math.sign(event.deltaY)*increment,min,max));
   if(next===base)return;
   input.value=next;
   apply(next)
  },{passive:false});
  return field
 }
 const bar=el('div','');bar.id='formatTools';formatBar(bar);
 c.append(el('div','fontField',el('label','','字体'),el('div','fontChain',ft)),
  el('div','fields metrics',metric('字体大小','size',.001,2000),metric('字间距','gap',0,2000),metric('行距','line',.001,2000)),bar,
  rule(),simulationPanel(b));
 if(single){coords();c.append(rule(),fold('位置与尺寸',fields))}
 if(group().some(o=>o.locked)){
  c.classList.add('readOnly');
  for(const node of c.querySelectorAll('textarea,input,button')){
   node.setAttribute('aria-disabled','true');
   if(node.matches('textarea,input[type=number],.parameterValue input'))node.readOnly=true;
   else if(node.type==='checkbox')node.disabled=true
  }
 }
}


// Keep disclosure and text copying available, and explain attempted changes.
function guardControls(e){
 if(!e.target.closest('.textTools.readOnly'))return;
 if(e.type==='wheel'&&!e.target.closest('.metrics .dim,input[type=range]'))return;
 if(!e.target.closest('button,textarea,input,.dim,.switch'))return;
 if(e.type==='keydown'){
  if(['Tab','Escape','Control','Shift','Alt','Meta'].includes(e.key))return;
  if((e.ctrlKey||e.metaKey)&&['a','c','s','z','y','k','o'].includes(e.key.toLowerCase()))return;
  if(e.target.matches('textarea')&&e.key.startsWith('Arrow'))return
 }
 if(e.type==='pointerdown'&&!e.target.matches('input[type=range]'))return;
 if(e.type==='click'&&e.target.matches('textarea'))return;
 e.preventDefault();e.stopImmediatePropagation();blocked()
}
for(const event of ['pointerdown','click','keydown','wheel','beforeinput','paste','cut'])
 $('content').addEventListener(event,guardControls,{capture:true,passive:false});

const indicatorObserver=new ResizeObserver(entries=>{
 for(const {target} of entries)positionIndicator(target)
});
function positionIndicator(bar){
 const active=bar.querySelector('[aria-pressed=true]');
 if(!active||!active.offsetWidth){bar.removeAttribute('data-indicator');return}
 const box=active.getBoundingClientRect(),parent=bar.getBoundingClientRect(),style=getComputedStyle(bar);
 bar.style.setProperty('--indicator-x',box.left-parent.left-parseFloat(style.borderLeftWidth)+'px');
 bar.style.setProperty('--indicator-y',box.top-parent.top-parseFloat(style.borderTopWidth)+'px');
 bar.style.setProperty('--indicator-w',box.width+'px');
 bar.style.setProperty('--indicator-h',box.height+'px');
 bar.dataset.indicator='on'
}

// Fade the old controls over the live panel without moving either layout.
function fadeProperties(content){
 const panel=content.parentElement;
 root.querySelector('.previousProperties')?.remove();
 content.getAnimations().find(a=>a.id==='propertiesIn')?.cancel();
 if(reducedMotion.matches||!panel.offsetHeight||panel.hidden)return;
 const old=panel.cloneNode(true),box=panel.getBoundingClientRect();
 old.inert=true;
 // Only crossfade the body. The header owns its own transitions.
 old.style.clipPath='inset('+panel.querySelector('.pv-heading').offsetHeight+'px 0 0)';
 old.querySelector('#actions').replaceChildren();
 old.classList.add('previousProperties');
 for(const node of [old,...old.querySelectorAll('[id]')]){
  node.dataset.copy=node.id;node.removeAttribute('id')
 }
 Object.assign(old.style,{top:box.top+'px',left:box.left+'px',width:box.width+'px',height:box.height+'px'});
 root.append(old);
 old.querySelector('.content').scrollTop=content.scrollTop;
 const remove=()=>old.remove();
 old.animate([{opacity:1},{opacity:0}],{duration:145,easing:'ease-in'}).finished.then(remove,remove);
 content.animate([{opacity:0},{opacity:1}],{
  id:'propertiesIn',duration:190,delay:115,fill:'backwards',easing:'ease-out'
 })
}
function selectPageItems(items){
 const [lead,...others]=items.map(item=>item.id);
 select(lead??null,others,lead??null,items.length>0)
}
// Keep the header mounted. Only the scope and selection change between lists.
function panelActions(host){
 if(host.panelActions)return host.panelActions;
 const lock=lockButton();
 const copyButton=ib('multiCopy','copy','复制笔迹',()=>copyBlocks());
 const del=ib('delete','trash','删除笔迹',remove);
 const all=ib('selectAllStrokes','all','全选',()=>{
  const {ordered}=bar.scope;
  if(ordered.every(chosen))select(null,[],null,true);
  else selectPageItems(ordered)
 });
 const multi=ib('multiSelect','multi','多选笔迹',()=>{
  if(cardMode||more.length){select(null);return}
  select(selected,[],selected,true)
 });
 const bar=el('div','panelActions',lock,copyButton,del,all,multi);
 host.panelActions=bar;
 bar.update=(items,many)=>{
  const {ordered,drawOnly}=bar.scope;
  const locked=items.length>0&&items.every(item=>item.locked);
  const complete=many&&ordered.length>0&&ordered.every(chosen);
  const singleText=!drawOnly&&!many&&items.length===1;
  bar.dataset.state=many?'batch':drawOnly?'drawing':singleText?'text':'empty';
  multi.disabled=!!pendingBox||!ordered.length;
  multi.setAttribute('aria-pressed',String(many));
  lock.inert=!many&&!drawOnly&&!singleText;
  lock.disabled=!!pendingBox||!items.length;
  if(lock.getAttribute('aria-pressed')!==String(locked)){
   lock.replaceChildren(icon(locked?'unlock':'lock'));
   lock.dataset.action=locked?'解锁笔迹':'锁定笔迹';
   label(lock,lock.dataset.action);
   lock.setAttribute('aria-pressed',String(locked))
  }
  all.inert=!many;
  copyButton.inert=del.inert=!many&&!singleText;
  all.setAttribute('aria-pressed',String(complete));
  all.setAttribute('aria-label',complete?'取消全选':'全选');
  copyButton.disabled=!!pendingBox||!items.length;
  del.disabled=!items.length
 };
 return bar
}
// Animate only insertions. Reopening a project or changing selection must not replay it.
function animateNewCards(items){
 if(reducedMotion.matches||$('inspect').hidden)return;
 const added=new Set(items.filter(item=>item.kind).map(item=>item.id));
 if(!added.size)return;
 const panel=$('content'),bounds=panel.getBoundingClientRect();
 let index=0;
 for(const card of panel.querySelectorAll('[data-block]')){
  if(!added.has(+card.dataset.block))continue;
  const box=card.getBoundingClientRect();
  if(box.bottom<=bounds.top||box.top>=bounds.bottom)continue;
  card.animate([{opacity:0,translate:'0 8px'},{opacity:1,translate:'0 0'}],
   {id:'newDrawingCard',duration:210,delay:Math.min(index++,5)*28,fill:'backwards',easing:'cubic-bezier(.2,.8,.2,1)'})
 }
}
function inspect(selectionOnly=false){
 closeFontList();
 if(mode==='preview')return;
 const c=$('content'),act=$('actions'),drawOnly=drawing;
 const identity=[mode,page,drawing].join('/');
 const same=c.dataset.identity===identity;
 if(selectionOnly&&same&&c.refreshSelection&&c.listSize===pages[page].length){
  c.refreshSelection();return
 }
 const previousBody=same?$('text')?.parentElement:null;
 const keepTools=drawing&&mode==='edit'&&c.querySelector(':scope > #drawingTools');
 const scroll=same||keepTools?c.scrollTop:0;
 if(c.dataset.identity&&!same&&!keepTools)fadeProperties(c);
 c.dataset.identity=identity;
 c.refreshSelection=null;
 if($('formatTools'))indicatorObserver.unobserve($('formatTools'));
 foldObserver.disconnect();

 if(keepTools){
  while(keepTools.nextSibling)keepTools.nextSibling.remove()
 }else c.replaceChildren();
 if(mode==='anchor'){act.replaceChildren();anchorPane();return}
 $('title').textContent=drawing?'编辑绘迹':'编辑文本';
 if(drawing&&!keepTools)drawingPanel(c);
 const tools=drawing?null:el('div','textTools');
 if(tools)c.append(tools);
 const ordered=readingOrder().filter(item=>!!item.kind===drawOnly);
 const cards=ui.well();
 const actions=panelActions(act);
 actions.scope={ordered,drawOnly};
 if(actions.parentNode!==act)act.replaceChildren(actions);
 function refreshSelection(){
  const many=!!cardMode||more.length>0,items=group();
  actions.update(items,many);
  if(drawing)syncDrawingPanel(items,many);
  else{
   const single=!many&&items.length===1;
   const key=[selected,many,items.some(b=>b.locked)].join('/');
   if(tools.dataset.selection!==key){
    if($('formatTools'))indicatorObserver.unobserve($('formatTools'));
    foldObserver.disconnect();
    const outgoing=tools.dataset.selection?$('text')?.parentElement:previousBody;
    tools.replaceChildren();tools.classList.remove('readOnly');
    showEditor(tools,selectedItem()||textDefaults,single);
    indicatorObserver.observe($('formatTools'));
    tools.dataset.selection=key;
    if(single)c.scrollTop=0;
    if(same)slideBody(tools,outgoing)
   }
  }
  for(const card of cards.querySelectorAll('[data-block]')){
   const id=Number(card.dataset.block),on=chosen({id});
   if(many)card.setAttribute('aria-pressed',String(on));else card.removeAttribute('aria-pressed');
   if(!many&&on)card.setAttribute('aria-current','true');else card.removeAttribute('aria-current')
  }
 }
 c.listSize=pages[page].length;c.refreshSelection=refreshSelection;
 function showCards(start){
  const end=start?start+100:cardLimit;
  const items=ordered.slice(start,end).map(item=>{
   const card=ui.card({title:item.kind?(item.dashed?'虚线 · ':'')+shapeNames[item.kind]+' #'+item.id:item.text.trim().slice(0,24)||'空白书写区',
    preview:round(item.w)+' × '+round(item.h)+' mm',state:layout(item).overflow?'pending':'normal',
    onOpen:e=>{
     if(cardMode||e.shiftKey||e.ctrlKey||e.metaKey){
      extendSelection(item.id,e,true);
      card.focus({preventScroll:true})
     }else{
      if(item.kind)brush='pick';
      select(item.id);syncDrawingTools();
      sheet.querySelector('.chosen')?.scrollIntoView({block:'nearest',inline:'nearest'})
     }
    }});
   card.dataset.block=item.id;
   if(!item.kind&&item.text.trim())card.querySelector('.pv-party').dataset.verbatim='';
   card.oncontextmenu=e=>{
    e.preventDefault();
    if(!chosen(item))select(item.id);
    contextAt(e,item)
   };
   if(item.locked){card.firstChild.append(icon('lock'));card.setAttribute('aria-label',card.textContent+'，已锁定')}
   return card
  });
  cards.append(...items);
  if(end<ordered.length){
   const load=btn('显示更多笔迹',()=>{load.remove();cardLimit=end+100;showCards(end);refreshSelection()});
   cards.append(load)
  }
 }
 if(ordered.length){
  if(c.dataset.listPage!==String(page)){cardLimit=100;c.dataset.listPage=page}
  showCards(0);c.append(cards)
 }
 else c.append(el('span','pv-muted',drawing?'左键绘制，右键选中，右键拖动画布。':'在纸上拖动，画出第一个书写区。'));
 refreshSelection();c.scrollTop=pendingBox?0:scroll
}
document.addEventListener('pointerdown',e=>{
 if(!cardMode||e.button!==0||e.target.closest('button,.hit,input,dialog,#context,.textTools,#fontList,#drawingTools'))return;
 if(!view.contains(e.target))select(null)
},true);
let lastProblem='';
function syncProblem(){
 const items=mode==='edit'?group().filter(b=>b.text):[];
 if(items.some(b=>!currentInk(b)))return;
 const bad=items.find(b=>layout(b).overflow);
 // Reaching the limit is informational when every glyph is covered.
 const target=bad||items.find(b=>currentInk(b).fallbacks?.length===settings.fallbackLimit);
 const message=bad?problemText(bad):'补充字体已达上限';
 const key=target?target.id+':'+message:'';
 if(key&&key!==lastProblem)warn(message);
 if(!key&&lastProblem&&localeUI.original($('canvasWarning'))===lastProblem.slice(lastProblem.indexOf(':')+1))
  $('canvasWarning').classList.remove('visible');
 lastProblem=key
}
function sync(){
 if(!drawing&&mode==='edit'&&selected){
  for(const item of group()){
   const card=$('content').querySelector('[data-block="'+item.id+'"]');
   if(!card)continue;
   const title=card.querySelector('.pv-party'),name=item.text.trim().slice(0,24);
   title.toggleAttribute('data-verbatim',!!name);
   if(title.textContent!==(name||'空白书写区'))title.textContent=name||'空白书写区';
   const dimensions=card.querySelector('.pv-preview'),size=round(item.w)+' × '+round(item.h)+' mm';
   if(dimensions.textContent!==size)dimensions.textContent=size;
   card.dataset.state=layout(item).overflow?'pending':'normal'
  }
 }
 syncHistory();
 $('dirty').textContent=dirtyLabel();
 $('info').textContent=mode==='anchor'?(anchor?'已选书写原点':'请选择书写原点'):mode==='preview'?previewStatus():more.length?'已选 '+(more.length+1)+' 项':pageItemCounts(page);
 let b=selectedItem();
 syncProblem();
 if(b){
  for(let k of ['x','y','w','h'])if($('field'+k)&&document.activeElement!==$('field'+k))$('field'+k).value=round(b[k])
 }
 syncControls();mini(page)
}
function setTool(t){
 tool='pick';view.dataset.tool=space?'hand':mode==='anchor'?'anchor':mode==='preview'?'hand':'pick';sync()
}
function pageItemCounts(i){
 let texts=0,drawings=0;
 for(const b of pages[i]){
  if(b.kind)drawings++;
  else if(b.text.trim())texts++
 }
 return '文本 '+texts+' · 绘迹 '+drawings
}
function previewStatus(){
 return inkOnly==='route'?'浅色抬笔 · 深色落笔':'只读预览'
}
const routeCache=new Map();
let pathRevision=0,routeSnake=null;
function routeSerpentine(){
 return routeSnake??(settings.exportDefaults?settings.snake:!!options.serpentine)
}
const routeLayer=el('div','inkLayer routeLayer');
routeLayer.hidden=true;sheet.append(routeLayer);
async function showRoute(enabled){
 const version=++pathRevision;
 routeLayer.hidden=true;
 if(!enabled)return;
 const data=payload(),origin=anchors[page];
 data.options={...options,serpentine:routeSerpentine()};
 if(settings.exportDefaults)data.options.return_to_start=settings.back;
 try{
  // Only send this page. Keep both ordered views, invalidated by any geometry or policy change.
  data.pages=data.pages.map((items,i)=>i===page?items:[]);
  const key=JSON.stringify([fontRevision(),data]);
  const cached=routeCache.get(key);
  if(cached){routeLayer.replaceChildren(cached);routeLayer.hidden=false;return}
  const lines=await requestNative('pathPreview',data);
  if(version!==pathRevision||mode!=='preview')return;
  const up=[],down=[],dots=[];
  let last=origin?[origin.x,origin.y]:null;
  function travelTo(p){
   if(last&&(p[0]!==last[0]||p[1]!==last[1]))up.push('M'+last+'L'+p)
  }
  for(const line of lines){
   travelTo(line[0]);
   if(line.length===1)dots.push('M'+line[0]+'h0');
   else down.push('M'+line.join(' '));
   last=line.at(-1)
  }
  if(origin&&data.options.return_to_start)travelTo([origin.x,origin.y]);
  routeLayer.innerHTML='<svg class="sheetSvg" viewBox="0 0 '+pw()+' '+ph()+'" fill="none" stroke-linejoin="round" stroke-linecap="round">'+
   '<path stroke="#aabdd1" stroke-width=".32" d="'+up.join('')+'"/>'+
   '<path stroke="#172d49" stroke-width=".43" d="'+down.join('')+dots.join('')+'"/></svg>';
  routeCache.set(key,routeLayer.firstElementChild);
  if(routeCache.size>2)routeCache.delete(routeCache.keys().next().value);
  routeLayer.hidden=false
 }catch(error){
  if(version===pathRevision){setPreviewLayer(false);warn(error.message)}
 }
}
function setPreviewLayer(pure){
 inkOnly=pure;
 if($('routeSnake'))$('routeSnake').hidden=pure!=='route';
 root.dataset.layer=pure?'ink':'paper';
 const bar=$('modes');
 Array.from(bar.children).forEach((button,i)=>button.setAttribute('aria-pressed',String(i===(pure==='route'?2:Number(pure)))));
 $('info').textContent=previewStatus();
 showRoute(pure==='route');
 if(!pure)ensurePaper()
}
function render(){stopZoom();stopEdit();hideMenu();tap=null;
 const previous=root.dataset.mode;
 if(previous!==mode)$('canvasWarning').classList.remove('visible');
 root.dataset.layer=mode==='preview'&&inkOnly?'ink':'paper';
 root.dataset.mode=mode;$('toggleRail').hidden=mode==='anchor';
 let preview=mode==='preview',align=mode==='anchor',m=$('modes');m.className='group';
 const pr=$('preview');pr.replaceChildren(icon(preview?'edit':'eye'),el('span','txt',preview?'编辑':'预览'));label(pr,preview?'编辑 · Esc':'预览');pr.disabled=align;
 $('export').disabled=align;$('files').disabled=align;$('save').disabled=$('saveAs').disabled=align;$('side').hidden=preview||align;
 if(preview){
  if(!m.childElementCount)m.append(btn('叠加预览',()=>setPreviewLayer(false)),btn('纯笔迹',()=>setPreviewLayer(true)),btn('书写路径',()=>setPreviewLayer('route')));
  setPreviewLayer(inkOnly)
 }else{routeSnake=null;showRoute(false);m.replaceChildren();m.removeAttribute('data-indicator')}
 originTools($('originTools'),align);
 $('libraryBtn').disabled=$('settingsBtn').disabled=align;
 syncDrawingTools();
 $('count').textContent=pages.length;$('total').textContent=' / '+pages.length;
 document.querySelector('.paperSize').textContent=paperLabel(pw(),ph());
 modeStyle.textContent='@page{size:'+pw()+'mm '+ph()+'mm;margin:0}@media print{#desk #print{width:'+pw()+'mm;height:'+ph()+'mm}}';
 $('page').value=page+1;$('page').disabled=align;$('toggleRail').disabled=align;
 $('prev').disabled=align||page===0;$('next').disabled=align||page===pages.length-1;
 $('rail').hidden=align||!railOpen;$('inspect').hidden=preview||(!align&&!sideOpen);
 pagesView();inspect();paint();setTool(tool);fit();
 if(previous&&previous!==mode&&!reducedMotion.matches)
  $('leftTools').animate([{opacity:.7},{opacity:1}],fadeTiming);
}
let railOpen=innerWidth>940,sideOpen=innerWidth>740,priorSelection=null;

function readingOrder(){
 const list=pages[page].filter(b=>!b.kind).sort((a,b)=>a.y-b.y||a.x-b.x||a.id-b.id);
 const rows=[];
 for(const b of list){
  let row=rows.at(-1);
  if(!row||b.y-row[0].y>2){row=[];rows.push(row)}
  row.push(b)
 }
 return rows.flatMap(r=>r.sort((a,b)=>a.x-b.x||a.y-b.y||a.id-b.id)).concat(pages[page].filter(b=>b.kind))
}
function extendSelection(id,e,cards=false){
 if(pendingBox){select(id===pendingBox.id?null:id);return}
 const order=readingOrder().filter(b=>!!b.kind===drawing).map(o=>o.id),ids=new Set(group().map(o=>o.id));
 const ctrl=e.ctrlKey||e.metaKey;
 let base=order.includes(pivot)?pivot:order.includes(selected)?selected:id;
 if(e.shiftKey){
  const a=order.indexOf(base),z=order.indexOf(id);
  if(!ctrl)ids.clear();
  for(let i=Math.min(a,z);i<=Math.max(a,z);i++)ids.add(order[i])
 }else{
  if(ids.has(id))ids.delete(id);else ids.add(id);
  base=id
 }
 const lead=ids.has(id)?id:ids.has(selected)?selected:([...ids].at(-1)??null);
 ids.delete(lead);select(lead,[...ids],base,cards);tap=null;if(!cards)view.focus({preventScroll:true})
}
let previousBrush=null;
function setCardMode(on){
 if(on===cardMode)return;
 cardMode=on;
 if(on&&drawing){previousBrush=brush;brush='pick'}
 else if(!on&&previousBrush!==null){brush=previousBrush;previousBrush=null}
 syncDrawingTools()
}
function select(id,others=[],base=id,cards=false){
 setCardMode(cards);
 if(pendingBox&&pendingBox.id!==id)discardPending();
 pivot=base;stopEdit();more=others;lastKey="";
 selected=id;
 view.dataset.overSelection='false';
 if(id&&!cards){
  const hasDrawing=group().some(b=>b.kind);
  if(hasDrawing!==drawing){drawing=hasDrawing;if(drawing)brush='pick';syncDrawingTools()}
 }
 if(id&&innerWidth>740&&sideOpen){sideOpen=true;$('inspect').hidden=false}
 inspect(true);paint();sync()
}
async function go(i){
 if(busy||drag)return;
 if(mode==='preview'&&pages[i]?.some(b=>layout(b).overflow)){$('page').value=page+1;toast('请先返回编辑，检查本页排版或缺字');return}
 if(mode==='anchor'||i<0||i>=pages.length||!Number.isInteger(i)){$('page').value=page+1;return}
 if(i!==page&&poly){
  const committing=finishPolyline();
  if(await committing===false)return
 }
 if(i!==page){setCardMode(false);discardPending();holdPaper();pivot=null;more=[];panX=panY=0;page=i;selected=null;tool='pick';lastKey='';priorSelection=null;view.scrollTop=view.scrollLeft=0}
 render()
}
function ready(){
 if(pendingBox)select(null);
 if(pages[page].some(b=>!b.kind&&b.text.trim()&&!currentInk(b))){toast('正在排版，请稍后再试');return false}
 let bad=pages[page].find(b=>layout(b).overflow);
 if(bad){more=[];mode='edit';drawing=false;pivot=selected=bad.id;sideOpen=true;rememberPanels();setCardMode(false);render();warn(problemText(bad));return false}
 return true
}
function switchPreview(){
 if(mode==='anchor')return;
 if(cardMode)select(null);
 if(mode==='preview'){mode='edit';selected=priorSelection;tool='pick'}
 else{if(!ready())return;priorSelection=selected;mode='preview';inkOnly=false}
 render()
}
$('preview').onclick=switchPreview;
$('history').append(ib('undo','undo','撤销 · Ctrl Z',()=>travel(true)),ib('redo','redo','重做 · Ctrl Y',()=>travel(false)));
const lightIcon=$('appLogo').src;
function applyTheme(dark){
 root.dataset.theme=dark?'dark':'light';
 $('appIcon').href=$('appLogo').src=dark?$('appLogo').dataset.dark:lightIcon;
 $('theme').replaceChildren(icon(dark?'sun':'moon'))
}
let themeWrite=Promise.resolve();
$('preferences').append(ib('theme','moon','切换深浅主题',()=>{
 applyTheme(root.dataset.theme==='light');
 const theme=root.dataset.theme;
 themeWrite=themeWrite.then(()=>requestNative('theme',theme)).catch(()=>toast('主题偏好未能保存'))
}));
applyTheme(root.dataset.theme==='dark');
$('leftTools').prepend(ib('toggleRail','rail','显示或隐藏页面',()=>{railOpen=!railOpen;$('rail').hidden=!railOpen;if(railOpen&&innerWidth<=740){sideOpen=false;$('inspect').hidden=true}rememberPanels();fit()}),el('i','sep'));
$('rightTools').append(el('i','sep'),ib('side','side','显示或隐藏属性',()=>{sideOpen=!sideOpen;$('inspect').hidden=!sideOpen;if(innerWidth<=740){railOpen=false;$('rail').hidden=true}rememberPanels();fit()}));
const z=btn('100%',()=>smoothZoom());z.id='zoom';z.classList.add('quiet');label(z,'实际大小 · 100%');
$('scale').append(ib('minus','minus','缩小',()=>smoothZoom(.85)),z,ib('plus','plus','放大',()=>smoothZoom(1.18)),ib('fit','fit','适合窗口 · Ctrl 0',()=>smoothZoom(0)));
$('pager').prepend(ib('prev','left','上一页 · Page Up',()=>go(page-1)));$('pager').append(ib('next','right','下一页 · Page Down',()=>go(page+1)));
$('page').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};$('page').onblur=e=>{if(+e.target.value!==page+1)go(+e.target.value-1)};


function point(e,r=sheet.getBoundingClientRect()){
 return {x:round(clamp((e.clientX-r.left)*pw()/r.width,0,pw())),y:round(clamp((e.clientY-r.top)*ph()/r.height,0,ph()))}
}
function movedBox(d,pos){
 let {x,y,w,h}=d.box,dx=pos.x-d.at.x,dy=pos.y-d.at.y,k=d.dir;
 if(!k)return {x:round(clamp(x+dx,0,pw()-w)),y:round(clamp(y+dy,0,ph()-h)),w,h};
 let left=k.includes('w')?clamp(x+dx,0,x+w-4):x,top=k.includes('n')?clamp(y+dy,0,y+h-5):y;
 return {x:round(left),y:round(top),w:round((k.includes('e')?clamp(x+w+dx,x+4,pw()):x+w)-left),h:round((k.includes('s')?clamp(y+h+dy,y+5,ph()):y+h)-top)}
}
function draft(d,p){return {x:Math.min(d.at.x,p.x),y:Math.min(d.at.y,p.y),w:round(Math.abs(d.at.x-p.x)),h:round(Math.abs(d.at.y-p.y))}}

const menu=el('div','');menu.id='context';menu.hidden=true;menu.setAttribute('role','menu');root.append(menu);
function hideMenu(){menu.hidden=true}
document.addEventListener('pointerdown',e=>{if(!menu.contains(e.target))hideMenu()},true);
function contextAt(e,b){
 menu.replaceChildren();
 function option(name,glyph,shortcut,fn){
  let bt=btn(name,()=>{hideMenu();view.focus({preventScroll:true});fn()});bt.classList.add('quiet');bt.setAttribute('role','menuitem');bt.dataset.action=name;
  bt.prepend(icon(glyph));bt.append(el('small','',shortcut));menu.append(bt)
 }
 if(b){
  if(!b.kind&&!more.length)option('编辑文字','edit','双击',()=>beginEdit(b,cursorAt(b,point(e))));
  if(!pendingBox){
   const locked=group().every(o=>o.locked);
   option(locked?'解锁笔迹':'锁定笔迹',locked?'unlock':'lock','',toggleLock)
  }
  option('复制笔迹','copy','Ctrl C',()=>copyBlocks());
  option('创建副本','add',settings.keys.duplicate,()=>duplicate());
  menu.append(rule());option('删除笔迹','trash','Delete',remove);
 }else if(copy){
  const p=point(e);option('粘贴笔迹','copy','Ctrl V',()=>duplicate(copy,p))
 }else return;
 menu.hidden=false;menu.style.left=clamp(e.clientX,4,innerWidth-menu.offsetWidth-4)+'px';menu.style.top=clamp(e.clientY,4,innerHeight-menu.offsetHeight-4)+'px';
 menu.firstChild.focus({preventScroll:true})
}
menu.onkeydown=e=>{
 if(e.key==='ArrowUp'||e.key==='ArrowDown'){
  e.preventDefault();e.stopPropagation();let a=[...menu.querySelectorAll('button')];
  a[(a.indexOf(e.target)+(e.key==='ArrowUp'?-1:1)+a.length)%a.length].focus()
 }
};
// A click toggles membership. A drag on a checked item moves the whole set.
function pickCardOnSheet(item,event,capture){
 if(!item){select(null);return}
 if(chosen(item)&&!event.shiftKey){
  capture('move',{id:item.id,toggleOnClick:true,before:snapshot(),original:group().map(b=>({...b}))})
 }else extendSelection(item.id,event,true)
}
let tap=null;
view.oncontextmenu=e=>e.preventDefault();
view.addEventListener('pointerdown',e=>{
 if(drag||e.button>2||view.dataset.wait!=='false')return;
 e.preventDefault();
 const hit=e.target.closest('.hit'),id=hit?+hit.dataset.id:null,b=pages[page].find(i=>i.id===id);
 let at=point(e),dir=e.target.dataset.dir;
 let pan=space||mode==='preview'||e.button===1||e.button===2&&(!hit||mode==='anchor');
 if(!pan&&mode==='anchor'){if(sheet.contains(e.target)){view.focus({preventScroll:true});setOrigin(at.x,at.y)}return}
 if(!pan&&hit&&e.button===2){
  if(!chosen(b))select(id);contextAt(e,b);tap=null;return
 }
 function capture(kind,extra={}){
  drag={kind,at,x:e.clientX,y:e.clientY,px:panX,py:panY,pointer:e.pointerId,moved:false,...extra};
  view.setPointerCapture(e.pointerId)
 }
 if(mode==='edit'&&!drawing&&cardMode&&!pan){
  tap=null;view.focus({preventScroll:true});
  pickCardOnSheet(b,e,capture);
  return
 }
 if(drawing&&mode==='edit'&&!space&&e.button===2){
  capture('pan',{strokePick:sheet.contains(e.target)});return
 }
 if(drawing&&mode==='edit'&&!pan){
  drawDown(e,at,capture);return
 }
 if(pan){tap=null;capture('pan',{paste:e.button===2&&mode==='edit'&&sheet.contains(e.target)});return}
 if((e.shiftKey||e.ctrlKey||e.metaKey)&&b){extendSelection(id,e);return}
 if(hit&&!dir&&editID===id){
  let n=cursorAt(b,at);inline.focus({preventScroll:true});markRange(n);capture('text',{n});return
 }
 if(hit&&!dir&&tap?.id===id&&performance.now()-tap.time<480&&Math.hypot(e.clientX-tap.x,e.clientY-tap.y)<6){
  tap=null;beginEdit(b,cursorAt(b,at));return
 }
 tap=null;view.focus({preventScroll:true});
 if(!hit){
  let inside=sheet.contains(e.target);
  select(null);if(inside)capture('new');return
 }
 if(!chosen(b)||dir||editID||range)select(id);
 capture('move',{id,dir,box:{...b},before:snapshot(),original:structuredClone(group())})
});
view.onpointermove=e=>{
 let d=drag;
 if(!d&&drawing&&mode==='edit'){
  const b=selected&&sheet.contains(e.target)&&hitStroke(point(e));
  view.dataset.overSelection=String(!!b&&chosen(b));
 }
 if(!d||d.pointer!==e.pointerId)return;
 let dx=e.clientX-d.x,dy=e.clientY-d.y;
 if(!d.moved&&Math.hypot(dx,dy)<3){
  if(d.brush==='pen')drawMove(d,e);
  return
 }
 d.moved=true;
 if(d.kind==='pan'){view.classList.add('panning');panX=d.px+dx;panY=d.py+dy;place();return}
 if(d.kind==='draw'||d.kind==='marquee'){drawMove(d,e);return}
 if(d.kind==='text'){markRange(d.n,cursorAt(selectedItem(),point(e)));return}
 if(d.kind==='move'){
   if(d.blocked)return;
   if(blocked()){d.blocked=true;return}
   let q=point(e);
   if(d.dir)Object.assign(selectedItem(),movedBox(d,q));
   else shiftBlocks(group(),d.original,q.x-d.at.x,q.y-d.at.y);
   paint();sync()
 }else {if(!d.guide){d.guide=el('div','draft');sheet.append(d.guide)}rect(d.guide,draft(d,point(e)))}
};
view.onpointerup=e=>{
 let d=drag;if(!d||d.pointer!==e.pointerId)return;drag=null;
 view.classList.remove('panning');
 if(view.hasPointerCapture(e.pointerId))view.releasePointerCapture(e.pointerId);
 if(d.kind==='pan'){
  if(!d.moved&&d.strokePick){
   const b=hitStroke(d.at);
   if(b&&(e.ctrlKey||e.metaKey||e.shiftKey))extendSelection(b.id,e,cardMode);
   else if(b&&chosen(b))contextAt(e,b);
   else{select(b?.id??null);if(!b&&copy)contextAt(e,null)}
  }else if(!d.moved&&d.paste)contextAt(e,null);
  return
 }
 if(d.kind==='draw'||d.kind==='marquee'){drawUp(d,e);return}
 if(d.kind==='new'){
  d.guide?.remove();if(!d.moved)return;
  let b=draft(d,point(e));
  if(b.w<4||b.h<5){toast('书写区至少需要 4 × 5 mm');return}
  add(make('',b.x,b.y,b.w,b.h,Math.min(textDefaults.size,b.h-1)));return
 }
 if(d.kind==='move'){
  if(d.blocked)return;
  if(d.moved){record('',d.before);inspect();sync()}
  else if(d.toggleOnClick)extendSelection(d.id,e,true);
  else if(!d.dir&&!drawing){if(more.length)select(d.id);tap={id:d.id,time:performance.now(),x:e.clientX,y:e.clientY}}
 }
};
function cancelDrag(){
 if(!drag)return;
 drag.guide?.remove();
 if(drag.kind==='move')pages=drag.before.pages;
 if(drag.kind==='pan'){panX=drag.px;panY=drag.py;place()}
 if(view.hasPointerCapture(drag.pointer))view.releasePointerCapture(drag.pointer);
 view.classList.remove('panning');drag=null;paint();inspect();sync()
}
view.onpointercancel=cancelDrag;

document.addEventListener('keydown',e=>{
 let k=e.key.toLowerCase(),ctrl=e.ctrlKey||e.metaKey;
 if(busy||document.querySelector('dialog[open]')||e.isComposing)return;
 if(drag){if(k==='escape')cancelDrag();return}
 if(runShortcut(e))return;
 if(mode==='anchor'&&anchor&&k.startsWith('arrow')&&!e.target.matches('input,select')){
  e.preventDefault();nudgeOrigin(k==='arrowleft'?-1:k==='arrowright'?1:0,k==='arrowup'?-1:k==='arrowdown'?1:0);return
 }
 if(!menu.hidden){if(k==='escape'){hideMenu();view.focus();return}if(k!=='enter'&&k!=='tab')hideMenu()}
 if(ctrl&&['y','z'].includes(k)&&e.target.matches('textarea')){
   e.preventDefault();const wasInline=editID,id=selected,pos=e.target.selectionStart;
   travel(k==='z'&&!e.shiftKey);
   if(id===selected&&selectedItem()&&!more.length){
    if(wasInline)beginEdit(selectedItem(),Math.min(pos,selectedItem().text.length));
    else{$('text').focus();$('text').setSelectionRange(pos,pos)}
   }
   return
 }
 if(k==='escape'){
  if(pendingBox){select(null);view.focus({preventScroll:true});return}
  if(editID||scoped()){select(selected);view.focus({preventScroll:true});return}
  if(mode==='anchor')exitAnchor();else if(mode==='preview')switchPreview();else{document.activeElement?.blur();select(null);setTool('pick');if(innerWidth<=740){sideOpen=false;$('inspect').hidden=true;rememberPanels()}}return
 }
 if(e.target.matches('input,textarea,select,summary'))return;
 if(ctrl&&k==='a'&&!e.shiftKey&&!e.altKey&&!e.target.isContentEditable){
  e.preventDefault();
  if(mode==='edit'&&!e.repeat)afterPolyline(()=>{
   discardPending();
   selectPageItems(readingOrder().filter(item=>!!item.kind===drawing))
  });
  return
 }
 if(k==='pageup'||k==='pagedown'){e.preventDefault();if(mode!=='anchor')go(page+(k==='pageup'?-1:1));return}
 if(mode!=='edit')return;
 let b=selectedItem();
 if(ctrl){
  if(k==='z'||k==='y'){e.preventDefault();travel(k==='z'&&!e.shiftKey)}
  if(k==='c'&&b){e.preventDefault();copyBlocks()}
  if(k==='v'&&copy){e.preventDefault();duplicate(copy)}
  return
 }
 if(k===' '&&!e.target.closest('button')){e.preventDefault();space=true;view.dataset.tool='hand'}

 if(b?.locked&&!e.target.closest('button')&&(k==='enter'||k==='backspace'||k.length===1&&k!==' ')){
  e.preventDefault();blocked();return
 }
 if(k==='delete'&&b){e.preventDefault();remove()}
 if(k.startsWith('arrow')&&b){
  e.preventDefault();if(blocked())return;let delta=e.shiftKey?5:.5;
  record(selected+':nudge');shiftBlocks(group(),group(),k==='arrowleft'?-delta:k==='arrowright'?delta:0,k==='arrowup'?-delta:k==='arrowdown'?delta:0);paint();sync()
 }
});
function endPan(){if(space){space=false;setTool(tool)}}
window.addEventListener('keyup',e=>{if(e.key===' ')endPan()});
window.addEventListener('blur',()=>{cancelDrag();endPan()});
for(let bp of [740,940])matchMedia('(max-width:'+bp+'px)').onchange=()=>{if(source)render()};

let viaExport=false,step=.1;
function startAnchor(exporting=false){
 if(mode==='anchor')return;
 if(cardMode)select(null);
 discardPending();viaExport=exporting;returnMode=mode;mode='anchor';
 anchor=anchors[page]?{...anchors[page]}:null;
 render();view.focus({preventScroll:true})
}
function exitAnchor(){
 mode=returnMode;anchor=null;viaExport=false;render()
}
function setOrigin(x,y){
 anchor={x:clamp(Math.round(x*100)/100,0,pw()),y:clamp(Math.round(y*100)/100,0,ph())};
 paint();refreshOrigin()
}
function nudgeOrigin(dx,dy){
 if(anchor)setOrigin(anchor.x+step*dx,anchor.y+step*dy)
}
function readOriginInputs(){
 const x=$('originX').valueAsNumber,y=$('originY').valueAsNumber;
 if(!Number.isFinite(x)||!Number.isFinite(y)||x<0||y<0||x>pw()||y>ph()){
  $('originNote').textContent='X 范围 0–'+round(pw())+'，Y 范围 0–'+round(ph())+' mm';
  $('originConfirm').disabled=true;return false
 }
 if(!anchor||x!==anchor.x||y!==anchor.y)setOrigin(x,y);
 return true
}
function refreshOrigin(){updateOriginLabel();
 const a=anchor,lens=$('lens');
 $('originConfirm').disabled=!a;
 $('originNote').textContent=a?'点击放大图微调书写原点。下方坐标从纸张左上角量起，书写前请将笔尖对准纸上同一位置。':'在底稿上选择一个易辨认的位置作为书写原点，例如表格线的交点。系统以该点为 (0, 0)，计算每一笔的相对位置，让文字与纸上的填写区域对齐。';
 $('info').textContent=a?'已选书写原点':'等待选点';
 for(const k of ['X','Y']){
  const c=$('origin'+k);c.disabled=!a;c.value=a?+a[k.toLowerCase()].toFixed(6):''
 }
 for(const b of $('nudge').children)b.disabled=!a;
 lens.classList.toggle('blank',!a);
 if(!a){lens.replaceChildren(icon('target'),el('span','','点击纸面选择书写原点'));return}
 drawLens(a,lens)
}
function drawLens(a,lens){
 const area=[a.x-17.5,a.y-10,35,20].join(' ');
 lens.innerHTML=svg(page,false,mark(a),area,true);
 lens.append(el('span','lensScale','局部放大'))
}
function anchorPane(){
 $('title').textContent='原点标定';$('actions').append(ui.status('第 '+(page+1)+' 页'));
 let lens=el('div','originLens');lens.id='lens';
 lens.onclick=e=>{
  if(!anchor)return;
  const inv=lens.querySelector('svg').getScreenCTM().inverse();
  const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(inv);
  if(Math.abs(p.x-anchor.x)<=17.5&&Math.abs(p.y-anchor.y)<=10)setOrigin(p.x,p.y)
 };
 function axis(k,max){
  const input=el('input','pv-input');input.type='number';input.id='origin'+k;input.min=0;input.max=max;input.step=.01;input.placeholder='—';
  input.onchange=readOriginInputs;
  input.oninput=()=>{$('originConfirm').disabled=!$('originX').value||!$('originY').value};
  input.onkeydown=e=>{if(e.key==='Enter')input.blur()};
  return el('label','stack',k,el('div','dim',input,el('span','','mm')))
 }
 const note=el('div','');note.id='originNote';
 const nudge=el('div','originNudge');nudge.id='nudge';
 for(const [i,[x,y,t]] of [[-1,0,'左'],[0,-1,'上'],[0,1,'下'],[1,0,'右']].entries()){
  const b=ib('nudge'+i,'right','向'+t+'微调',()=>nudgeOrigin(x,y));
  b.classList.remove('quiet');b.firstElementChild.style.transform='rotate('+[180,-90,90,0][i]+'deg)';nudge.append(b)
 }
 nudge.append(optionPicker('originStep','微调步长',[.01,.1,.5,1].map(v=>[v,v+' mm']),step,v=>step=+v));
 const confirm=btn(viaExport?(exportNumbers.some(n=>n!==page+1&&!confirmedOrigin(n-1))?'确认并继续':'确认并校对'):'确认原点',()=>{
  if(!anchor||!readOriginInputs())return;
  let reviewNext=viaExport;if(anchors[page]?.suggested||JSON.stringify(anchors[page])!==JSON.stringify(anchor))record();anchors[page]={x:anchor.x,y:anchor.y};exitAnchor();
  if(reviewNext)nextOrigin();else toast('已标定第 '+(page+1)+' 页原点')
 },true);confirm.id='originConfirm';
 let reset=btn('清除本页原点',()=>{
  let d=dialog('清除第 '+(page+1)+' 页原点？',row(btn('取消',()=>d.close()),btn('清除',()=>{d.close();record();anchors[page]=null;anchor=null;render()},true)))
 });reset.id='originReset';reset.classList.add('quiet');reset.hidden=!anchors[page];
 $('content').append(lens,note,el('div','fields originFields',axis('X',pw()),axis('Y',ph())),nudge,rule(),confirm,btn('取消',exitAnchor),reset);
 refreshOrigin()
}

const presets=[
 ['A3',297,420],['A4',210,297],['A5',148,210],['A6',105,148],
 ['B4',250,353],['B5',176,250],['B5 (JIS)',182,257],['B6',125,176],
 ['Letter',215.9,279.4],['Legal',215.9,355.6]
];
function paperPreset(w,h){
 return presets.find(([,x,y])=>x===round(Math.min(w,h))&&y===round(Math.max(w,h)))
}
function paperLabel(w,h){
 const preset=paperPreset(w,h);
 return (preset?preset[0]+' · ':'')+round(w)+' × '+round(h)+' mm'
}
function resetPageView(){
 inkCache.clear();zoom=panX=panY=0;view.scrollLeft=view.scrollTop=0
}
function paperDialog(create=false,onDefault=null,initial=settings.paper){
 if(drag||!create&&mode!=='edit')return;
 if(pendingBox||cardMode)select(null);
 const width=el('input','pv-input'),height=el('input','pv-input');
 let message='',warnLater;
 const note=el('span','pv-muted');
 const ok=btn(onDefault?'确定':create?'新建':'应用',apply,true);
 ok.id='applyPaper';
 function field(name,input,id){
  input.id=id;input.type='number';input.min=6;input.max=2000;input.step='any';
  input.oninput=()=>syncSize(true);
  return el('label','stack',name,el('div','dim',input,el('span','','mm')))
 }
 const choices=[['自定义'],...presets];
 const selectSize=optionPicker('paperPreset','纸张预设',
  choices.map(([name,w,h],i)=>[name,i?name+' · '+w+' × '+h+' mm':name]),'自定义',name=>{
   const [,w,h]=choices.find(([key])=>key===name);
   if(!w){syncSize();width.focus();width.select();return}
   setSize(...(width.valueAsNumber>height.valueAsNumber?[h,w]:[w,h]))
  },'paperOptions');
 const flip=ib('swapPaper','roll','交换宽高',()=>setSize(height.value,width.value));
 const fields=el('div','fields paperFields',field('宽度',width,'paperWidth'),flip,field('高度',height,'paperHeight'));
 selectSize.autofocus=true;
 const d=dialog(onDefault?'默认纸张大小':create?'新建工程':'更改纸张大小',col(el('label','stack','纸张预设',selectSize),
  fields,note,row(btn('取消',()=>d.close()),ok)));
 d.addEventListener('close',()=>clearTimeout(warnLater));
 function setSize(w,h){width.value=w;height.value=h;syncSize()}
 function syncSize(typing=false){
  const w=width.valueAsNumber,h=height.valueAsNumber;
  const preset=paperPreset(w,h)||choices[0];
  selectSize.setChoice(preset[0]);
  message='';
  if(![w,h].every(n=>n>=6&&n<=2000))message='宽度和高度须在 6–2000 mm 之间。';
  else if(!create&&!settings.fitInk&&pages[page].some(b=>b.x+b.w>round(w)+.001||b.y+b.h>round(h)+.001))
   message='新纸张放不下本页的笔迹，请先调整位置或增大纸张。';
  clearTimeout(warnLater);
  if(message){
   if(typing)warnLater=setTimeout(()=>{if(d.open)warn(message,d)},480);
   else warn(message,d)
  }else d.querySelector('.dialogWarning')?.classList.remove('visible');
  ok.disabled=!create&&round(w)===round(pw())&&round(h)===round(ph());
  note.hidden=create;
  if(!create)note.textContent='仅更改第 '+(page+1)+' 页。'+(source.blank?'':settings.fitInk?'底稿与笔迹同步缩放。':'底稿会按新宽高铺满纸张，请核对实物比例。')+
   (settings.fitInk?'笔迹等比居中，锁定区也会缩放。':'笔迹位置和字号保持不变。')+(anchors[page]?'更改后需重新标定原点。':'')
 }
 function apply(){
  syncSize();if(message||ok.disabled)return;
  const size=[round(width.valueAsNumber),round(height.valueAsNumber)];
  d.close();
  if(onDefault){onDefault(size);return}
  if(create){openDocument('blank',{size});return}
  perform(async()=>{
   const result=await requestNative('fitPage',{...payload(),target:size,fit:settings.fitInk});
   record();
   if(result.frame){frames[page+1]=result.frame;paperBoxes[page+1]=result.box}
   else{delete frames[page+1];delete paperBoxes[page+1]}
   pages[page]=result.blocks;
   sizes[page]=size;anchors[page]=null;resetPageView();render()
  })
 }
 d.onkeydown=e=>{
  if(e.key==='Enter'&&e.target.matches('input')){e.preventDefault();apply()}
 };
 if(create)setSize(...initial);else setSize(round(pw()),round(ph()))
}
function originTools(m,align){
 const b=ib('originBtn','target','原点标定',()=>mode==='anchor'?exitAnchor():startAnchor(false));
 b.setAttribute('aria-pressed',String(align));
 const paper=ib('paperBtn','paper','更改纸张大小',()=>paperDialog());
 paper.disabled=mode!=='edit';
 m.replaceChildren(b,paper);
 if(mode==='preview'){
  const snake=ib('routeSnake','bow','弓形',()=>{
   routeSnake=!routeSerpentine();
   snake.setAttribute('aria-pressed',String(routeSnake));
   showRoute(true)
  });
  snake.hidden=inkOnly!=='route';
  snake.setAttribute('aria-pressed',String(routeSerpentine()));
  m.append(snake)
 }
 updateOriginLabel()
}
function updateOriginLabel(){
 const a=mode==='anchor'?anchor:anchors[page],b=$('originBtn');
 if(!b)return;
 const calibrated=!!a&&!a.suggested&&mode!=='anchor';
 if(b.dataset.set!==String(calibrated)){
  b.dataset.set=String(calibrated);
  b.replaceChildren(icon(calibrated?'targetDone':'target'))
 }
 const desc=a?(a.suggested?'待确认 · ':'')+'X '+a.x.toFixed(2)+' · Y '+a.y.toFixed(2)+' mm':'未标定';
 $('originPos').textContent='原点 '+desc;
 b.dataset.pvTip=mode==='anchor'?'退出标定 · Esc':desc+' · Ctrl K';
 b.setAttribute('aria-label','原点标定，'+desc);
 originCue()
}
function originCue(){
 const a=mode==='anchor'?anchor:anchors[page],cue=$('originCue');
 if(!cue)return;
 cue.hidden=true;if(!a)return;
 const rect=sheet.getBoundingClientRect(),v=view.getBoundingClientRect();
 const x=rect.left+a.x*rect.width/pw()-v.left,y=rect.top+a.y*rect.height/ph()-v.top;
 if(x>=4&&y>=4&&x<v.width-4&&y<v.height-4)return;
 cue.hidden=false;
 const cx=clamp(x,38,v.width-38),cy=clamp(y,22,v.height-22);
 cue.style.left=(cx-cue.offsetWidth/2)+'px';cue.style.top=(cy-cue.offsetHeight/2)+'px';
 cue.firstElementChild.style.transform='rotate('+Math.atan2(y-cy,x-cx)+'rad)'
}


let sizes=[[210,297]],source=null,modeStyle=el('style','');
document.head.append(modeStyle);
const pw=(p=page)=>sizes[p][0],ph=(p=page)=>sizes[p][1];
const cue=el('span','',icon('right'),'原点');cue.id='originCue';cue.hidden=true;view.append(cue);
function paperBox(i){
 return paperBoxes[i+1]||[0,0,pw(i),ph(i)]
}
function backdrop(i,full){
 if(!source||source.blank)return '';
 const url=source.images.get((full?'p':'t')+i)||source.images.get('p'+i);
 const [x,y,w,h]=paperBox(i);
 return url?'<image href="'+url+'" x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" preserveAspectRatio="none"/>':''
}
function ensurePaper(){
 const ctx=source,i=page;
 const show=ctx&&!ctx.blank&&!(mode==='preview'&&inkOnly);
 const need=show&&!ctx.images.has('p'+i);
 view.dataset.wait=String(!!need);
 if(!need||ctx.rendering===i)return;
 ctx.rendering=i;
 raster(ctx,i,false).then(()=>{
  if(ctx===source&&i===page){mini(i);paint();if(mode==='anchor'&&anchor)drawLens(anchor,$('lens'))}
 }).catch(()=>{
  if(ctx===source&&page===i){view.dataset.wait='error';releasePaper();toast('当前页无法渲染，请更换底稿')}
 }).finally(()=>{if(ctx.rendering===i)ctx.rendering=null})
}
