'use strict';

// Native dialogs own all paths. The bridge exchanges only data and document revisions.
let options={}, busy=false, changed=false;
const inkCache=new Map();
const serialize=()=>JSON.stringify({pages,anchors,options});
const payload=()=>({version:source.version,page:page+1,pages,anchors,options});

async function requestNative(op,state){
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
function controlWindow(action){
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
 if(changed!==dirty){
  changed=dirty;
  requestNative('dirty',dirty).catch(()=>toast('未能更新关闭提示，请及时保存'))
 }
 return dirty?'未保存':''
}
function report(error){
 const d=dialog('未完成操作',col(el('span','',error.message),btn('知道了',()=>d.close(),true)))
}
async function perform(action){
 if(busy)return;
 busy=true;
 root.inert=true;
 try{await action()}
 catch(error){report(error)}
 finally{root.inert=false;busy=false}
}
function loadDocument(op){
 if(source&&serialize()!==saved){
  const d=dialog('替换当前文档？',col('未保存的更改会丢失。',row(btn('取消',()=>d.close()),btn('替换',()=>{d.close();openDocument(op)},true))));
  return
 }
 openDocument(op)
}
function openDocument(op){
 return perform(async()=>{
  const data=await requestNative(op,{});
  if(!data)return;
  source={version:data.version,images:new Map(),blank:data.blank};
  sizes=data.sizes;pages=data.pages;anchors=data.anchors;page=data.first;
  options=data.options;fonts=data.fonts;seq=data.nextId-1;
  selected=pivot=copy=anchor=priorSelection=null;
  more=[];undo=[];redo=[];lastKey='';mode='edit';inkOnly=false;
  panX=panY=zoom=0;view.scrollLeft=view.scrollTop=0;
  $('fileName').textContent=data.name;
  saved=serialize();inkCache.clear();waiting.clear();render()
 })
}
function save(){
 if(!source||mode==='anchor')return;
 perform(async()=>{
  const snapshot=serialize(),name=await requestNative('save',payload());
  if(name){saved=snapshot;sync();toast('工程已保存 · '+name)}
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
function currentInk(b){
 const item=inkCache.get(b.id);
 return item?.key===JSON.stringify(b)?item:null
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
 const ctx=source;
 const blocks=structuredClone((pages[i]||[]).filter(b=>b.text&&!currentInk(b)));
 computing=true;
 try{
  if(!blocks.length)return;
  const results=await requestNative('layout',{page:i+1,version:ctx.version,blocks});
  if(ctx!==source)return;
  blocks.forEach((b,n)=>{
   const key=JSON.stringify(b);
   if(key!==JSON.stringify(pages[i].find(x=>x.id===b.id)))return;
   inkCache.set(b.id,{...results[n],key,x:b.x,y:b.y})
  });
  if(i===page){
   if(mode==='preview'&&pages[i].some(b=>layout(b).overflow)){mode='edit';ready();return}
   if(!drag){paint();sync();if(mode==='edit'&&!selected)inspect()}
  }else mini(i)
 }catch(error){
  if(ctx!==source)return;
  for(const b of blocks)inkCache.set(b.id,{key:JSON.stringify(b),error:error.message,overflow:true});
  if(i===page){paint();sync();toast(error.message)}
 }finally{
  computing=false;
  if(waiting.size&&!layoutTimer)layoutTimer=setTimeout(typeset,25)
 }
}
function layout(b){
 const current=currentInk(b);
 if(current?.lines)return {lines:current.lines,overflow:current.overflow||!!current.missing.length};
 const h=b.size;
 return {lines:[{a:0,z:b.text.length,chars:[],w:0,h,top:0,x:b.x+.5,y:b.y+h+.5}],overflow:!!current?.error}
}
function problemText(b){
 const data=b&&currentInk(b);
 if(data?.error)return data.error;
 if(data?.missing.length)return '字体缺字 · '+data.missing.slice(0,15).join(' ');
 return '文字超出区域，请扩大选框或减小字体'
}
function drawInk(b){
 const ink=currentInk(b)||(mode==='edit'&&b.text?inkCache.get(b.id):null);
 if(!ink?.path&&!ink?.dots?.length)return '';
 const dots=ink.dots.map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r=".135" stroke="none"/>').join('');
 return '<g transform="translate('+(b.x-ink.x)+' '+(b.y-ink.y)+')"><path d="'+ink.path+'" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width=".43"/>'+dots+'</g>'
}

$('importBtn').onclick=()=>loadDocument('import');
$('projectBtn').onclick=()=>loadDocument('open');
$('save').onclick=save;
$('files').onclick=()=>{
 const d=dialog('文件',col(
  choice('folder','打开工程','读取 .plx 和配套底稿',()=>{d.close();loadDocument('open')}),
  choice('doc','空白 A4','创建新的空白底稿',()=>{d.close();loadDocument('blank')}),
  choice('roll','新建填写层','保留底稿，清空书写区和原点',()=>{
   d.close();
   const confirm=dialog('清空填写层？',col('将清除全部页面的书写区和原点。',row(btn('取消',()=>confirm.close()),btn('清除',()=>{
    confirm.close();record();pages=pages.map(()=>[]);anchors=pages.map(()=>null);
    mode='edit';more=[];pivot=selected=copy=null;render()
   },true))))
  }),
  choice('keys','快捷键','查看画布与编辑操作',()=>{d.close();help()})
 ))
};
$('export').onclick=()=>{
 if(!ready())return;
 if(!pages[page].some(b=>b.text.trim())){toast('本页还没有笔迹');return}
 const d=dialog('导出第 '+(page+1)+' 页',col(
  choice('doc','墨迹 PDF','仅保存新增笔迹，不包含底稿',()=>{
   d.close();perform(async()=>{const name=await requestNative('pdf',payload());if(name)toast('已导出 · '+name)})
  }),
  choice('code','G-code 校对','确认原点，回放笔迹并保存 GRBL 指令',()=>{d.close();startAnchor(true)})
 ))
};
function review(){
 const back=el('input',''),dot=el('input','');
 back.type=dot.type='checkbox';
 back.checked=options.return_to_start;dot.checked=options.dot_dwell_ms!==null;
 const z=dimension('落笔 Z',options.pen_down_mm,.01,12,()=>{},'mm','penDown');
 const duration=dimension('停留时间',options.dot_dwell_ms??50,10,5000,()=>{},'ms','dwell');
 duration.hidden=!dot.checked;dot.onchange=()=>duration.hidden=!dot.checked;
 const check=el('label','check',dot,'单点停留');check.id='dotCheck';
 const a=anchors[page];
 const d=dialog('G-code 校对',col(
  row('第 '+(page+1)+' 页',ui.status('仅生成文件')),
  ui.well(row('书写原点',el('strong','',a.x+' , '+a.y+' mm'))),
  z,el('label','check',back,'完成后抬笔回到起点'),check,duration,
  el('span','pv-muted','抬笔 Z0，向右为 X 正向、向下为 Y 正向。请核实机器行程和笔轴设置。'),
  row(btn('重新标定',()=>{d.close();startAnchor(true)}),btn('生成并校对',()=>{
   options={pen_down_mm:$('penDown').valueAsNumber,return_to_start:back.checked,dot_dwell_ms:dot.checked?$('dwell').valueAsNumber:null};
   d.close();sync();perform(async()=>{
    const result=await requestNative('review',payload());
    showReview(result)
   })
  },true))
 ))
}
function showReview(result){
 const d=dialog('虚拟回放通过',col(
  ui.well(row('第 '+(page+1)+' 页',result.strokes+' 笔 · '+result.points+' 点'),
   row('进给速度',result.feed+' mm/min'),row('落笔 Z',options.pen_down_mm+' mm'),
   row('单点笔画',result.dots+' 笔'),row('终点 XY',result.end.join(' , ')+' mm')),
  el('span','pv-muted','已逐笔核对指令。未连接设备，未测量实际行程或笔压。'),
  row(btn('返回设置',()=>{d.close();review()}),btn('保存 G-code',()=>{
   d.close();perform(async()=>{
    const name=await requestNative('gcode',payload());
    if(name)toast('已保存 · '+name+' · 未发送至设备')
   })
  },true))
 ))
}
root.addEventListener('dragover',e=>e.preventDefault());
root.addEventListener('drop',e=>e.preventDefault());
window.addEventListener('pywebviewready',()=>openDocument('blank'),{once:true});
