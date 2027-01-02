'use strict';

// Native dialogs own all paths. The bridge exchanges only data and document revisions.
let frames={},paperBoxes={},options={}, busy=false, changed=false;
const inkCache=new Map();
const serialize=()=>JSON.stringify({pages:committedPages(),anchors,sizes,frames,options});
const payload=()=>({version:source.version,nextId:seq+1,page:page+1,pages:committedPages(),anchors,sizes,frames,options});

const fontRevision=()=>[settings.autoFallback,settings.fallbackLimit,fonts.length].join();
function refreshFontLayouts(){
 inkCache.clear();paint();sync();
 pages.forEach((_,i)=>scheduleLayout(i))
}
async function requestNative(op,state){
 if(op==='layout'||state?.pages)state={...state,fontPolicy:{auto:settings.autoFallback,limit:settings.fallbackLimit}};
 const answer=await window.pywebview.api.request(op,state);
 if(answer.error)throw new Error(answer.error);
 return answer.data
}

function setMaximized(on){
 root.classList.toggle('maximized',on);
 const b=$('winMax');
 b.replaceChildren(icon(on?'restore':'maximize'));
 b.setAttribute('aria-pressed',String(on))
}
async function controlWindow(action){
 if(action==='close')await panelWrite;
 return requestNative('window',action).catch(()=>toast('无法调整窗口'))
}
$('windowControls').append(
 ib('winMin','minimize','最小化',()=>controlWindow('minimize')),
 ib('winMax','maximize','最大化',()=>controlWindow('toggle')),
 ib('winClose','close','关闭',()=>controlWindow('close'))
);
document.querySelector('.top').ondblclick=e=>{
 if(!e.target.closest('button,#windowControls'))controlWindow('toggle')
};

// Frameless WebView2 has no native resize handles. Keep the opposite edge fixed.
for(const edge of ['n','s','e','w','ne','nw','se','sw']){
 const handle=el('div','windowEdge '+edge);
 root.append(handle);
 handle.onpointerdown=e=>{
  if(e.button!==0||root.classList.contains('maximized'))return;
  e.preventDefault();
  const w=innerWidth,h=innerHeight;
  let pending=null,sending=false;
  handle.setPointerCapture(e.pointerId);
  handle.onpointermove=async next=>{
   const dx=next.screenX-e.screenX,dy=next.screenY-e.screenY;
   pending={edge,width:w+(edge.includes('e')?dx:edge.includes('w')?-dx:0),
                 height:h+(edge.includes('s')?dy:edge.includes('n')?-dy:0)};
   if(sending)return;
   sending=true;
   while(pending){
    const size=pending;pending=null;
    await controlWindow(size)
   }
   sending=false
  };
  handle.onlostpointercapture=()=>handle.onpointermove=null
 }
}
function dirtyLabel(){
 const dirty=serialize()!==saved;
 pair.classList.toggle('dirty',dirty);
 if(!dirty)pair.classList.remove('swap');
 if(changed!==dirty){
  changed=dirty;
  requestNative('dirty',dirty).catch(()=>toast('未能更新关闭提示，请及时保存'))
 }
 return dirty?'未保存':''
}
function report(error){
 warn(error.message,Array.from(root.querySelectorAll('dialog[open]')).at(-1))
}
async function perform(action){
 if(busy)return;
 busy=true;
 root.inert=true;
 try{await action()}
 catch(error){report(error)}
 finally{root.inert=false;busy=false}
}
function loadDocument(op,args={}){
 if(source&&serialize()!==saved){
  const d=dialog('替换当前文档？',col('未保存的更改会丢失。',row(btn('取消',()=>d.close()),btn('替换',()=>{d.close();openDocument(op,args)},true))));
  return
 }
 openDocument(op,args)
}
function openDocument(op,args={}){
 return perform(async()=>{
  const data=await requestNative(op,args);
  if(!data)return;
  finishPolyline(true);
  drawing=false;grid=settings.grid;spacing=settings.spacing;
  setCardMode(false);textDefaults=newTextDefaults();cardLimit=100;lastProblem="";$('canvasWarning').classList.remove('visible');
  pendingBox=null;previousPaper?.remove();previousPaper=null;
  source={version:data.version,images:new Map(),blank:data.blank,fontErrors:data.fontErrors};
  frames=data.frames||{};paperBoxes=data.paperBoxes||{};sizes=data.sizes;pages=data.pages;anchors=data.anchors;page=data.first;
  options=data.options;
  if(op!=='open')applyExportDefaults();
  fonts=data.fonts;seq=data.nextId-1;
  selected=pivot=copy=anchor=priorSelection=null;
  more=[];undo=[];redo=[];lastKey='';mode='edit';inkOnly=false;
  panX=panY=zoom=0;view.scrollLeft=view.scrollTop=0;
  $('fileName').textContent=data.project||data.name;
  $('savePair').classList.remove('swap','over');
  $('savePair').classList.toggle('named',!!data.project);
  saved=serialize();inkCache.clear();waiting.clear();routeCache.clear();
  for(const b of pages[page]){
   const ink=data.initialInk?.[b.id];
   if(ink)inkCache.set(b.id,{...ink,x:b.x,y:b.y})
  }
  render()
 })
}
function saveWarningNote(warnings){
 if(!Array.isArray(warnings)||!warnings.length)return '';
 const items=warnings.map(w=>{
  const type=w.file_type==='pdf'?'PDF':w.file_type==='plx'?'PLX':'文件';
  const name=String(w.target||'').split(/[\\/]/).pop()||'文件';
  return type+': '+name
 });
 return ' · '+warnings.length+' 条暂存清理警告（'+items.join(', ')+'）'
}
function save(saveAs=false){
 if(pendingBox)select(null);
 if(!source||mode==='anchor')return;
 perform(async()=>{
  const snapshot=serialize(),result=await requestNative('save',{...payload(),saveAs,returnFallbacks:true});
  if(!result)return;
  $('fileName').textContent=result.name;
  $('savePair').classList.add('named');
  if(serialize()===snapshot){
   for(const items of pages)for(const b of items){
    if(!b.kind)rememberFallbacks(b,result.fallbacks[b.id])
   }
   saved=serialize()
  }else saved=snapshot;
  sync();
  const base=result.migratedCompanion
    ?'工程已保存 · '+result.name+' · 已将旧配套 PDF '+result.migratedCompanion+' 另存为 '+result.companion+'（原底稿保留）'
    :'工程已保存 · '+result.name+(result.companion?' · '+result.companion:'');
  toast(base+saveWarningNote(result.warnings))
 })
}

async function raster(ctx,i,small){
 const key=(small?'t':'p')+i;
 const image=await requestNative('render',{version:ctx.version,page:i+1,small});
 if(ctx!==source)return;
 ctx.images.set(key,image);
 const full=[...ctx.images.keys()].filter(k=>k[0]==='p'&&k!=='p'+page);
 if(full.length>3)ctx.images.delete(full[0])
}
const thumbnails=new IntersectionObserver(entries=>{
 const ctx=source;
 if(!ctx)return;
 for(const e of entries){
  if(!e.isIntersecting||!e.target.isConnected)continue;
  const i=+e.target.dataset.page;
  thumbnails.unobserve(e.target);
  if(i!==page&&!ctx.blank&&!ctx.images.has('t'+i)&&!ctx.images.has('p'+i))
   raster(ctx,i,true).then(()=>{if(ctx===source)mini(i)}).catch(()=>{});
  scheduleLayout(i)
 }
},{root:$('pages'),rootMargin:'100px'});
function watchPages(col){
 thumbnails.disconnect();
 [...col.children].forEach((node,i)=>{node.dataset.page=i;thumbnails.observe(node)})
}

// Keep geometry outside undo history and discard late results after every edit.
const waiting=new Set();
let layoutTimer,computing=false;
function inkKey(geometry){
 return JSON.stringify([fontRevision(),geometry])
}
function rememberFallbacks(block,chain){
 if(!chain||(!chain.length&&!block.fallbacks?.length))return;
 const cached=currentInk(block);
 block.fallbacks=chain.slice();
 if(cached)cached.key=inkKey(block)
}
function currentInk(b){
 if(b.kind)return null;
 const item=inkCache.get(b.id);
 return item?.key===inkKey(b)?item:null
}
function scheduleLayout(i=page){
 if(!source||!pages[i]?.some(b=>b.text&&!currentInk(b)))return;
 waiting.add(i);
 if(!computing&&!layoutTimer)layoutTimer=setTimeout(typeset,35)
}
async function typeset(){
 layoutTimer=null;
 if(computing||!waiting.size)return;
 const i=waiting.has(page)?page:waiting.values().next().value;
 waiting.delete(i);
 const ctx=source,size=sizes[i],policy=fontRevision();
 const blocks=structuredClone((pages[i]||[]).filter(b=>b.text&&!currentInk(b)));
 computing=true;
 try{
  if(!blocks.length)return;
  const menuIds=i===page?group().map(b=>b.id):[];
  const results=await requestNative('layout',{page:i+1,version:ctx.version,size,blocks,menuIds});
  if(ctx!==source||size!==sizes[i]||policy!==fontRevision())return;
  blocks.forEach((b,n)=>{
   const key=inkKey(b),live=pages[i].find(x=>x.id===b.id);
   if(!live||key!==inkKey(live))return;
   inkCache.set(b.id,{...results[n],deferred:!menuIds.includes(b.id),key,x:b.x,y:b.y});
   const skipped=results[n].skippedFonts||[];
   const seen=ctx.skippedFonts??=new Set();
   const fresh=skipped.filter(index=>!seen.has(index));
   if(fresh.length){
    fresh.forEach(index=>seen.add(index));
    toast('已跳过不可用的候选字体 · '+fresh.map(index=>fonts[index]).slice(0,3).join('、'))
   }
  });
  if(i===page){
   if(mode==='preview'&&pages[i].some(b=>layout(b).overflow)){mode='edit';ready();return}
   if(!drag){
    paint();sync();
    if(mode==='edit'&&!drawing){
     for(const item of blocks){
      const card=$('content').querySelector('[data-block="'+item.id+'"]');
      const live=pages[i].find(b=>b.id===item.id);
      if(card&&live)card.dataset.state=layout(live).overflow?'pending':'normal'
     }
    }
    if(mode==='anchor'&&anchor)drawLens(anchor,$('lens'))
   }
  }else mini(i)
 }catch(error){
  if(ctx!==source||size!==sizes[i]||policy!==fontRevision())return;
  for(const b of blocks)inkCache.set(b.id,{key:inkKey(b),error:error.message,overflow:true});
  if(i===page){paint();sync();warn(error.message)}
 }finally{
  computing=false;
  if(waiting.size&&!layoutTimer)layoutTimer=setTimeout(typeset,25)
 }
}
function layout(b,current=currentInk(b)){
 if(b.kind)return {overflow:false};
 if(current?.lines)return {lines:current.lines,overflow:current.overflow||!!current.missing.length};
 const h=b.size;
 return {lines:[{a:0,z:b.text.length,chars:[],w:0,h,top:0,x:b.x+.5,y:b.y+h+.5}],overflow:!!current?.error}
}
function missingLocation(b,pos){
 const before=b.text.slice(0,pos).split('\n');
 return fonts[b.runs?.[pos]?.font??b.font]+' · 第 '+before.length+' 段第 '+(Array.from(before.at(-1)).length+1)+' 字'
}
const hiddenGlyph=c=>/[\p{C}\p{Z}\p{M}]/u.test(c);
const glyphCode=c=>'U+'+c.codePointAt(0).toString(16).toUpperCase().padStart(4,'0');
function problemText(b){
 const data=b&&currentInk(b);
 if(data?.error)return data.error;
 if(data?.missing.length){
  const used=data.fallbacks.length;
  const reason=used>=settings.fallbackLimit?'补充字体已达上限':
   !settings.autoFallback&&data.menus.length>used?'已关闭自动补充，请手动选择补充字体':'暂无可用的补充字体';
  let pos;
  for(const line of data.lines){
   pos=line.chars.find(c=>c.missing)?.i;
   if(pos!==undefined)break
  }
  const first=pos===undefined?data.missing[0]:String.fromCodePoint(b.text.codePointAt(pos));
  const show=c=>hiddenGlyph(c)?glyphCode(c):c;
  const chars=[first,...data.missing.filter(c=>c!==first)];
  const label=chars.slice(0,15).map(show).join(' ')+(chars.length>15?' …':'');
  if(pos===undefined)return reason+' · 缺字 · '+label;
  return reason+' · 缺字 · '+label+' · '+missingLocation(b,pos)
 }
 return '文字超出区域，请扩大选框或减小字体'
}
function drawInk(b,ink=currentInk(b)||(mode==='edit'&&b.text?inkCache.get(b.id):null)){
 if(!ink?.path&&!ink?.dots?.length)return '';
 const dots=ink.dots.map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r=".135" stroke="none"/>').join('');
 return '<g transform="translate('+(b.x-ink.x)+' '+(b.y-ink.y)+')"><path d="'+ink.path+'" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width=".43"/>'+dots+'</g>'
}

const measure=$('save').cloneNode(true);
measure.removeAttribute('id');measure.classList.add('saveMeasure');measure.inert=true;
$('savePair').append(measure);
$('saveAs').onpointerenter=()=>$('savePair').classList.add('swap');
const pair=$('savePair');
pair.onpointerenter=()=>pair.classList.add('over');
pair.onpointerleave=()=>pair.classList.remove('over','swap');
$('save').onpointerenter=()=>pair.classList.remove('swap');
$('save').onclick=()=>save();
$('saveAs').onclick=()=>save(true);

function sampleDrawing(data){
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
 svg.setAttribute('viewBox','-.4 -.7 '+(data.width+.8)+' 8.6');
 svg.setAttribute('preserveAspectRatio','xMinYMid meet');
 svg.setAttribute('aria-hidden','true');
 const path=document.createElementNS(ns,'path');
 path.setAttribute('d',data.path);
 path.setAttribute('stroke-width',data.outline?'.16':'.34');
 svg.append(path);
 for(const [x,y] of data.dots){
  const dot=document.createElementNS(ns,'circle');
  dot.setAttribute('cx',x);dot.setAttribute('cy',y);dot.setAttribute('r','.17');svg.append(dot)
 }
 return svg
}

$('libraryBtn').onclick=()=>{
 if(!source||busy)return;
 closeFontList();
 const edit=mode==='edit'&&!!selectedItem()&&!group().some(b=>b.kind),locked=group().some(b=>b.locked);
 const current=edit?common('font'):null;
 let index=current,revision=0,delay;
 const trial=el('input','pv-input'),list=el('div','fontGrid'),count=el('small','pv-muted');
 trial.id='sampleText';const search=el('input','pv-input');
 search.id='fontSearch';search.autofocus=true;search.type='search';search.placeholder='搜索字体名称';
 search.setAttribute('aria-label','搜索字体名称');
 search.oninput=()=>{
  const query=search.value.trim().toLowerCase();
  let total=0;
  [...list.children].forEach((card,i)=>{
   card.hidden=!fonts[i].toLowerCase().includes(query);
   if(!card.hidden)total++
  });
  list.scrollTop=0;
  count.textContent=total?total+' 款':'未找到匹配字体';
  apply.disabled=index===null||locked||index===current||list.children[index]?.hidden||list.children[index]?.disabled
 };
 trial.type='search';trial.placeholder='输入文字，对比各款字体';trial.maxLength=16;
 trial.setAttribute('aria-label','预览文字');
 const add=btn('导入字体',importFace);add.prepend(icon('plus'));add.id='importFont';
 const apply=btn(scoped()?'应用到选中文字':'应用到书写区',()=>{
  if(index===null||!edit||locked)return;
  // Closing restores focus to the editor and can collapse its text selection.
  format({font:index});d.close()
 },true);
 apply.id='useFont';apply.hidden=!edit;
 const close=btn(edit?'取消':'完成',()=>d.close(),!edit);
 const info=el('span','pv-muted clip');info.setAttribute('role','status');
 const d=dialog('字体库',el('div','libraryBody',
  row(search,add),list,trial,row(info,el('div','line',close,apply))
 ));
 d.classList.add('fontLibrary');
 d.querySelector('h2').append(count);
 const note='TTF、OTF 沿轮廓书写，可能出现空心字。单线书写请选笔画字体。';
 function selectFace(i){
  index=i;
  [...list.children].forEach((card,j)=>card.setAttribute('aria-pressed',String(i===j)));
  apply.disabled=i===null||locked||!!list.children[i]?.disabled||i===current;
  info.textContent=locked&&edit?'选区已锁定，解锁后可应用字体。':note
 }
 function card(name,i){
  const title=el('strong','clip',name),meta=el('small','pv-muted');
  const area=el('div','fontExample pv-muted','正在加载…');
  const item=btn('',()=>selectFace(i));
  item.className='pv-card fontCard';
  item.setAttribute('aria-label',name);
  item.append(row(title,meta),area);
  return item
 }
 async function refresh(token){
  const text=trial.value,order=Array.from(list.children,(_,i)=>i);
  // Update visible cards first when comparing samples far down the list.
  const top=list.getBoundingClientRect().top;
  const distances=order.map(i=>Math.abs(list.children[i].getBoundingClientRect().top-top));
  if(index!==null)distances[index]=-1;
  order.sort((a,b)=>distances[a]-distances[b]);
  for(const i of order){
   if(!d.open||token!==revision)return;
   const item=list.children[i],area=item.lastElementChild,meta=item.querySelector('small');
   try{
    const data=await requestNative('fontSample',{version:source.version,page:page+1,font:i,text});
    if(!d.open||token!==revision)return;
    const any=data.path||data.dots.length;
    area.replaceChildren(any?sampleDrawing(data):'没有匹配的字形');
    area.removeAttribute('aria-busy');
    meta.textContent=data.missing?'缺字 · '+data.missing:data.count.toLocaleString()+' 字';
    meta.classList.toggle('missing',!!data.missing);
    if(!reducedMotion.matches)area.animate([{opacity:.2},{opacity:1}],{duration:180})
   }catch(error){
    if(!d.open||token!==revision)return;
    area.removeAttribute('aria-busy');
    area.textContent='无法预览，请检查字体文件';item.disabled=true;
    if(index===i)apply.disabled=true
   }
  }
 }
 function show(i){
  clearTimeout(delay);
  search.value='';count.textContent=fonts.length+' 款';
  list.replaceChildren(...fonts.map(card));selectFace(i);
  if(i!==null)list.children[i].scrollIntoView({block:'nearest'});
  refresh(++revision)
 }
 async function importFace(){
  add.disabled=true;
  try{
   const result=await requestNative('importFont',{version:source.version,page:page+1});
   if(!result)return;
   fonts=result;refreshFontLayouts();
   if(!d.open)return;
   show(fonts.length-1);
   info.textContent='已导入 '+fonts.at(-1)
  }catch(error){if(d.open)warn(error.message,d)}
  finally{add.disabled=false}
 }
 trial.oninput=e=>{
  clearTimeout(delay);
  const token=++revision;
  delay=setTimeout(()=>{
   for(const area of list.querySelectorAll('.fontExample'))area.setAttribute('aria-busy','true');
   refresh(token)
  },160)
 };
 trial.oncompositionend=()=>trial.oninput();
 d.onclose=()=>{clearTimeout(delay);revision++};
 show(index);
 if(source.fontErrors)warn(source.fontErrors+' 个本地字体文件无法读取，已跳过',d)
};
$('files').onclick=()=>{
 const d=dialog('文件',col(
  choice('doc','导入 PDF','选择 PDF 作为新底稿',()=>{d.close();loadDocument('import')}),
  choice('folder','打开工程','读取 .plx 和配套底稿',()=>{d.close();loadDocument('open')}),
  choice('add','新建工程','选择纸张大小并替换当前工程',()=>{d.close();paperDialog(true)}),
  choice('down','导出','选择页面与文件格式',()=>{d.close();$('export').click()}),
  choice('roll','清除所有笔迹','保留工程、底稿和原点，可撤销',()=>{
   d.close();finishPolyline(true);select(null);record();
   pages=pages.map(()=>[]);inkCache.clear();
   mode='edit';more=[];pivot=selected=copy=null;render()
  }),
  el('div','saveCards',
   choice('save','保存','保存当前工程',()=>{d.close();save()}),
   choice('saveAs','另存为','保存为新工程',()=>{d.close();save(true)}))
 ))
};
let exportNumbers=[];
const confirmedOrigin=i=>anchors[i]&&!anchors[i].suggested;
async function nextOrigin(number=exportNumbers.find(n=>!confirmedOrigin(n-1))){
 if(!number){review();return}
 await go(number-1);
 if(page===number-1)startAnchor(true)
}
$('export').onclick=async()=>{
 if(poly&&await finishPolyline()===false)return;
 if(pendingBox)select(null);
 const list=ui.well(),count=el('strong',''),preview=el('div','exportPeek');
 list.classList.add('exportList');
 const chosen=new Set([page]);
 const all=ib('exportAll','all','全选',()=>{
  if(chosen.size===pages.length)chosen.clear();
  else pages.forEach((_,i)=>chosen.add(i));
  refresh()
 });
 let observer;
 const cards=pages.map((_,i)=>{
  const status=confirmedOrigin(i)?'已标定':anchors[i]?'待确认':'未标定';
  const card=ui.card({
   title:'第 '+(i+1)+' 页',
   preview:round(pw(i))+' × '+round(ph(i))+' mm · '+pageItemCounts(i),
   onOpen:()=>{if(chosen.has(i))chosen.delete(i);else chosen.add(i);refresh()}
  });
  card.classList.add('exportPage');
  card.querySelector('.pv-card-title').append(ui.status(status));
  card.onmouseenter=()=>{
   preview.dataset.page=i;preview.style.aspectRatio=pw(i)+' / '+ph(i);
   preview.classList.add('show');scheduleLayout(i);
   const update=()=>{if(d.open&&preview.dataset.page===String(i))preview.innerHTML=svg(i)};
   update();
   if(!source.blank&&!source.images.has('t'+i)&&!source.images.has('p'+i))
    raster(source,i,true).then(update).catch(()=>{});
   observer?.disconnect();observer=new MutationObserver(update);
   observer.observe($('pages').children[i].firstElementChild,{childList:true});
   card.onmouseleave=()=>{observer.disconnect();preview.classList.remove('show');delete preview.dataset.page}
  };
  list.append(card);return card
 });
 function selectedNumbers(){return cards.flatMap((b,i)=>chosen.has(i)?[i+1]:[])}
 function refresh(){
  const numbers=selectedNumbers();
  count.textContent='已选 '+numbers.length+' / '+pages.length+' 页';
  const full=numbers.length===pages.length;
  label(all,full?'取消全选':'全选');all.setAttribute('aria-pressed',String(full));
  cards.forEach((card,i)=>card.setAttribute('aria-pressed',String(chosen.has(i))));
 }
 function requirePages(){
  if(chosen.size)return true;
  warn('请先选择要导出的页面',d);
  return false
 }
 function savePdf(op){
  if(!requirePages())return;
  d.close();perform(async()=>{
   const name=await requestNative(op,{...payload(),numbers:selectedNumbers()});
   if(name)toast('已导出 · '+name)
  })
 }
 const actions=col(
  choice('doc','导出 PDF（仅笔迹）','逐页保存，不含底稿',()=>savePdf('inkPages')),
  choice('doc','导出 PDF','底稿和笔迹静态输出，不保留交互字段及批注对象',()=>{
   if(!requirePages())return;
   if(selectedNumbers().length===1)return savePdf('fullPages');
   const format=dialog('导出 PDF',col(
    choice('doc','合并保存','按页码顺序保存为一个 PDF',()=>{format.close();savePdf('mergedPdf')}),
    choice('doc','分开保存','每页保存为一个 PDF',()=>{format.close();savePdf('fullPages')})
   ))
  }),
  choice('code','导出 G-code','确认原点，校对后逐页保存',()=>{
   if(!requirePages())return;
   exportNumbers=selectedNumbers();
   const empty=exportNumbers.filter(n=>!pages[n-1].some(b=>b.kind||b.text.trim()));
   if(empty.length){report(new Error('以下页面没有笔迹，无法生成 G-code · '+empty.join(', ')));return}
   d.close();nextOrigin()
  })
 );
 const d=dialog('导出',el('div','exportGrid',list,actions));
 const header=d.querySelector('.pv-heading');
 count.className='exportCount pv-muted';
 header.querySelector('h2').after(count,all);
 d.append(preview);
 d.addEventListener('close',()=>observer?.disconnect());
 d.classList.add('exportDialog');refresh();
 cards[page].scrollIntoView({block:'nearest'})
};
function applyExportDefaults(){
 options.return_to_start=settings.back;
 options.dot_dwell_ms=settings.dwell?(options.dot_dwell_ms??50):null;
 if(settings.snake)options.serpentine=true;else delete options.serpentine
}
function review(useDefaults=true){
 const preset=useDefaults&&settings.exportDefaults;
 const back=el('input',''),dot=el('input',''),snake=el('input','');
 back.type=dot.type=snake.type='checkbox';
 snake.id='serpentine';snake.checked=preset?settings.snake:!!options.serpentine;
 back.checked=preset?settings.back:options.return_to_start;dot.checked=preset?settings.dwell:options.dot_dwell_ms!==null;
 const z=dimension('落笔 Z',options.pen_down_mm,.01,12,()=>{},'mm','penDown');
 const zHint=el('span','pv-muted');
 function updateZHint(){
  const input=z.control,n=input.valueAsNumber;
  zHint.textContent=Number.isFinite(n)&&!input.validity.rangeUnderflow&&!input.validity.rangeOverflow
   ? `请将笔尖悬停在书写原点正上方 ${round(n)} mm 处，再在上位机中将 Z 轴工作坐标清零。`
   : `请输入 ${input.min} 至 ${input.max} mm 之间的落笔 Z 值。`
 }
 z.append(zHint);
 z.control.addEventListener('input',updateZHint);
 z.control.addEventListener('change',updateZHint);
 updateZHint();
 const duration=dimension('停留时间',options.dot_dwell_ms??50,10,5000,()=>{},'ms','dwell');
 duration.hidden=!dot.checked;dot.onchange=()=>duration.hidden=!dot.checked;
 const check=el('label','check',dot,'单点停留');check.id='dotCheck';
 const origins=el('div','exportList',...exportNumbers.map(n=>{
  const a=anchors[n-1];
  return ui.well(row('第 '+n+' 页',el('strong','',a.x+' , '+a.y+' mm'),btn('重新标定',()=>{d.close();nextOrigin(n)})))
 }));
 const d=dialog('G-code 校对',col(
  row('书写原点',ui.status('仅生成文件')),origins,
  z,el('label','check',snake,'弓形书写（逐行交替方向）'),
  el('label','check',back,'完成后抬笔回到起点'),check,duration,
  el('span','pv-muted','抬笔 Z0，向右为 X 正向、向下为 Y 正向。请核实机器行程和笔轴设置。'),
  el('div','reviewSubmit',btn('生成并校对',()=>{
   options={pen_down_mm:$('penDown').valueAsNumber,return_to_start:back.checked,dot_dwell_ms:dot.checked?$('dwell').valueAsNumber:null};
   if(snake.checked)options.serpentine=true;
   d.close();sync();perform(async()=>{
    const result=await requestNative('batchReview',{...payload(),numbers:exportNumbers});
    showReview(result)
   })
  },true))
 ))
}
function showReview(reports){
 const d=dialog('虚拟回放通过',col(
  el('div','exportList',...reports.map(result=>ui.well(row('第 '+result.page+' 页',result.strokes+' 笔 · '+result.points+' 点'),
   row('书写顺序',options.serpentine?'弓形书写':'常规书写'),row('进给速度',result.feed+' mm/min'),row('落笔 Z',options.pen_down_mm+' mm'),
   row('单点笔画',result.dots+' 笔'),row('终点 XY',result.end.join(' , ')+' mm')))),
  el('span','pv-muted','已逐笔核对指令。未连接设备，未测量实际行程或笔压。'),
  row(btn('返回设置',()=>{d.close();review(false)}),btn('保存 G-code',()=>{
   d.close();perform(async()=>{
    const name=await requestNative('batchGcode',{...payload(),numbers:exportNumbers});
    if(name)toast('已保存 · '+name+' · 未发送至设备')
   })
  },true))
 ))
}
root.addEventListener('dragover',e=>e.preventDefault());
root.addEventListener('drop',e=>e.preventDefault());
window.addEventListener('pywebviewready',initializeWorkspace,{once:true});
