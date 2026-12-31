'use strict';

const commands={
 import:['导入 PDF','Ctrl+O',()=>loadDocument('import')],
 open:['打开工程','Ctrl+Shift+O',()=>loadDocument('open')],
 blank:['新建工程','Ctrl+N',()=>paperDialog(true)],
 saveAs:['另存为','Ctrl+Shift+S',()=>save(true)],
 save:['保存工程','Ctrl+S',()=>save()],
 preview:['预览 / 返回编辑','Ctrl+P',switchPreview],
 export:['导出','Ctrl+E',()=>$('export').click()],
 origin:['原点标定','Ctrl+K',()=>startAnchor()],
 fit:['适合窗口','Ctrl+0',()=>smoothZoom(0)],
 duplicate:['创建副本','Ctrl+D',()=>duplicate()],
 mode:['切换文本 / 绘制','Ctrl+M',()=>setDrawing(!drawing)]
};
const defaultKeys=Object.fromEntries(Object.entries(commands).map(([k,v])=>[k,v[1]]));
const validKey=k=>typeof k==='string'&&/^Ctrl\+(Shift\+)?[A-Z0-9]$/.test(k)&&!/[ACVXYZ]$/.test(k);
let settings={fitInk:true,autoFallback:true,fallbackLimit:3,language:'zh-CN',snake:false,back:false,dwell:false,exportDefaults:false,paper:[210,297],grid:true,spacing:5,keys:{...defaultKeys},guided:false,hints:true};
let panelWrite=Promise.resolve();
function rememberPanels(){
 const state={rail:railOpen,side:sideOpen};
 panelWrite=panelWrite.then(()=>requestNative('panels',state)).catch(()=>toast('未能记录面板状态'))
}
async function initializeWorkspace(){
 try{
  const data=await requestNative('preferences',{}),p=data.settings,panels=data.panels;
  if(p.language==='en')settings.language='en';
  localeUI.set(settings.language);
  if(typeof panels.rail==='boolean')railOpen=panels.rail;
  if(typeof panels.side==='boolean')sideOpen=panels.side;
  for(const k of ['fitInk','autoFallback','grid','guided','hints','snake','back','dwell','exportDefaults'])if(typeof p[k]==='boolean')settings[k]=p[k];
  if(Number.isInteger(p.fallbackLimit)&&p.fallbackLimit>=1&&p.fallbackLimit<=8)settings.fallbackLimit=p.fallbackLimit;
  if(Array.isArray(p.paper)&&p.paper.length===2&&p.paper.every(v=>Number.isFinite(v)&&v>=6&&v<=2000))settings.paper=p.paper;
  if(Number.isFinite(p.spacing)&&p.spacing>=1&&p.spacing<=100)settings.spacing=p.spacing;
  const keys=Object.keys(commands);
  if(p.keys&&!p.keys.saveAs){
   const used=Object.values(p.keys);
   p.keys.saveAs=[defaultKeys.saveAs,...Array.from('BFGHIJLQRUW',k=>'Ctrl+Shift+'+k)].find(k=>!used.includes(k))
  }
  if(keys.every(k=>validKey(p.keys?.[k]))&&new Set(keys.map(k=>p.keys[k])).size===keys.length)
   settings.keys=Object.fromEntries(keys.map(k=>[k,p.keys[k]]))
 }catch{toast('未能读取偏好，已使用默认设置')}
 rememberPanels();
 await openDocument('blank',{size:settings.paper});
 if(source&&!settings.guided)startTour()
}
function runShortcut(e){
 if(!e.ctrlKey||e.altKey||e.metaKey||!source)return false;
 const key='Ctrl+'+(e.shiftKey?'Shift+':'')+(e.code?.startsWith('Digit')?e.code.slice(-1):e.key.toUpperCase());
 const id=Object.keys(commands).find(name=>settings.keys[name]===key);
 if(!id)return false;
 if(['duplicate','mode','fit'].includes(id)&&e.target.matches('input,textarea,select'))return false;
 e.preventDefault();
 if(!e.repeat&&mode!=='anchor')afterPolyline(commands[id][2]);
 return true
}
function keySettings(draft){
 const list=col();
 const restore=btn('恢复默认',()=>{keys={...defaultKeys};show()});
 let keys={...draft.keys};
 const done=btn('确定',()=>{draft.keys=keys;d.close()},true);
 const d=dialog('快捷键',col(el('small','pv-muted','点击组合键后按下 Ctrl 或 Ctrl + Shift 加字母或数字。'),list,
  rule(),...[
   ['撤销 / 重做','Ctrl+Z / Ctrl+Y'],['复制 / 粘贴','Ctrl+C / Ctrl+V'],['连续 / 逐个选择','Shift / Ctrl + 单击'],
   ['微移 0.5 / 5 mm','方向键 / Shift + 方向键'],['平移 / 缩放','右键拖动 / 滚轮'],['翻页','PgUp / PgDn'],['取消 / 返回','Esc']
  ].map(([title,k])=>row(title,el('kbd','',k))),row(restore,done)));
 function show(){
  list.replaceChildren(...Object.entries(commands).map(([id,[title]])=>{
   const input=el('input','pv-input shortcutKey');
   input.readOnly=true;input.value=keys[id];input.setAttribute('aria-label',title);
   input.onkeydown=e=>{
    if(['Escape','Tab','Control','Shift'].includes(e.key))return;
    e.preventDefault();
    const key='Ctrl+'+(e.shiftKey?'Shift+':'')+(e.code?.startsWith('Digit')?e.code.slice(-1):e.key.toUpperCase());
    if(!e.ctrlKey||e.metaKey||e.altKey||!validKey(key)){warn('请选择其他组合，保留系统编辑快捷键。',d);return}
    if(Object.keys(keys).some(k=>k!==id&&keys[k]===key)){warn('这个组合键已被占用',d);return}
    keys[id]=input.value=key
   };
   return row(title,input)
  }))
 }
 show()
}
function settingSection(name,...rows){
 return el('section','settingSection',el('h3','',name),el('div','settingRows',...rows))
}
function settingLink(title,value,action){
 const button=btn('',action);
 button.className='line settingLink';button.dataset.action=title;
 button.append(el('span','',title),el('small','pv-muted',value),icon('right'));
 return button
}
$('settingsBtn').onclick=()=>{
 const draft=structuredClone(settings);
 const paper=settingLink('默认纸张大小',paperLabel(...draft.paper),()=>{
  const update=size=>{draft.paper=size;paper.querySelector('small').textContent=paperLabel(...size)};
  paperDialog(true,update,draft.paper)
 });
 const size=dimension('默认网格间距',draft.spacing,1,100,v=>draft.spacing=v);
 const language=optionPicker('uiLanguage','界面语言',[['zh-CN','简体中文'],['en','English']],draft.language,v=>draft.language=v);
 const exports=[['snake','弓形书写'],['back','完成后抬笔回到起点'],['dwell','单点停留']];
 const d=dialog('设置',el('div','settingsGroups',
  settingSection('界面与操作',
   row('界面语言',language),
   row('悬停显示功能提示',toggle('功能提示',draft.hints,v=>draft.hints=v)),
   settingLink('快捷键','自定义',()=>keySettings(draft))),
  settingSection('纸张与绘制',paper,
   row('笔迹随纸张等比缩放',toggle('笔迹随纸张等比缩放',draft.fitInk,v=>draft.fitInk=v)),
   row('绘制时默认显示网格',toggle('默认显示网格',draft.grid,v=>draft.grid=v)),size),
  settingSection('字体补充',
   row('自动补充缺字',toggle('自动补充缺字',draft.autoFallback,v=>{
    draft.autoFallback=v;
    if(!v)warn('已关闭自动补充，请手动选择补充字体',d);
    else d.querySelector('.dialogWarning')?.classList.remove('visible')
   })),
   row('补充上限',optionPicker('fallbackLimit','补充上限',Array.from({length:8},(_,i)=>[i+1,String(i+1)]),
    draft.fallbackLimit,v=>draft.fallbackLimit=+v))),
  settingSection('G-code 导出默认值',...exports.map(([key,name])=>
   row(name,toggle(name,draft[key],v=>{draft[key]=v;draft.exportDefaults=true}))))
 ));
 d.classList.add('settingsDialog');
 d.append(el('footer','line between settingsFooter',
  btn('重播新手指导',()=>apply(true)),btn('保存设置',()=>apply(false),true)));
 async function apply(tour){
  if(d.inert)return;
  size.control.onchange();
  d.inert=true;
  try{
   await requestNative('settings',draft);
   if(draft.grid!==settings.grid)grid=draft.grid;
   if(draft.spacing!==settings.spacing)spacing=draft.spacing;
   const switched=settings.language!==draft.language;
   const reflow=settings.autoFallback!==draft.autoFallback||settings.fallbackLimit!==draft.fallbackLimit;
   settings=draft;d.close();
   if(reflow)refreshFontLayouts();
   if(switched){
    localeUI.set(settings.language);
    requestAnimationFrame(()=>{syncDrawingTools();sync();window.dispatchEvent(new Event('resize'))})
   }else syncDrawingTools();
   if(tour)startTour();else toast('设置已保存')
  }catch(error){d.inert=false;warn(error.message,d)}
 }
};

// A transparent modal traps focus. Only the area outside the moving cutout is shaded.
function startTour(){
 if($('tour')||!source)return;
 const fromPreview=mode==='preview';
 if(fromPreview)switchPreview();
 const wasDrawing=drawing,wasGrid=grid,oldScroll=$('content').scrollTop;
 function demonstrate(on){
  const next=on||wasDrawing,showGrid=on||wasGrid;
  if(drawing===next&&grid===showGrid)return;
  drawing=next;grid=showGrid;
  syncDrawingTools();inspect();paint();sync()
 }
 const steps=[
  ['files','从文件开始','导入 PDF、打开或新建工程，保存和导出笔迹。'],
  ['libraryBtn','字体库','输入样字对比实际笔迹，也可以导入本机字体。'],
  ['settingsBtn','设置','调整默认纸张、快捷键和绘制网格，随时从这里重播指导。'],
  ['rail','页面','点击缩略图切换页面。每页都有自己的纸张尺寸和书写原点。'],
  ['viewport','在纸上操作','文本模式下左键拖出书写区，双击编辑，拖边缘调整大小。右键拖动平移，滚轮缩放。'],
  ['originBtn','标定书写原点','在底稿上选一个容易找到的点。机器笔尖对准纸上同一点后，所有笔迹就有了定位依据。'],
  ['paperBtn','纸张大小','按实际纸张设置宽高。更改尺寸后请重新标定原点。'],
  ['editModes','文本和绘迹','笔迹包括文本和绘迹，两者可以叠加。绘制模式下左键画线，右键单击选中，用右上角网格辅助定位。'],
  ['drawPalette','绘制工具','左键画一笔，右键单击选中，再右击可打开菜单。拖动已选绘迹可整体移动，选择工具可框选多笔。'],
  ['gridTools','辅助网格','点击网格图标显示或隐藏辅助线，点击间距可调整疏密。预览和导出时会隐藏网格。'],
  ['inspect','笔迹与属性','文本模式可先设置字体再拉出书写区。绘制模式可选择形状和效果。开启多选后，单击底稿或卡片即可增减选择。'],
  ['scale','缩放和面板','缩放、恢复实际大小或让整张纸适合窗口。工具栏两端可收起侧栏。'],
  ['history','撤销和重做','文本和绘迹共用编辑历史。撤销后可以重做。'],
  ['theme','主题','切换深浅主题，下次启动会保留选择。'],
  ['save','保存工程','将文本、绘迹和标定保存为 .plx，和配套 PDF 一起保管。'],
  ['preview','预览','隐藏选框和网格，检查叠加效果或单独查看笔迹。'],
  ['export','导出','导出笔迹 PDF 或校对 G-code。写字机先写文本再写绘迹，生成的文件需要导入上位机。']
 ];
 let index=0,frame;
 const d=el('dialog',''),hole=el('div','tourHole'),head=el('strong',''),body=el('div',''),count=el('small','pv-muted');
 d.id='tour';d.setAttribute('aria-label','新手指导');
 const prev=btn('上一步',()=>show(index-1)),next=btn('下一步',()=>show(index+1),true);
 const card=el('div','pv-panel tourCard',row(head,count),body,row(btn('跳过',()=>d.close()),el('div','line',prev,next)));
 card.setAttribute('aria-live','polite');
 d.append(hole,card);root.append(d);d.showModal();
 function placeStep(){
  const target=$(steps[index][0]);if(!target)return;
  const rect=target.getBoundingClientRect();
  const x=Math.max(4,rect.left-5),y=Math.max(4,rect.top-5),w=rect.width+10,h=rect.height+10;
  Object.assign(hole.style,{left:x+'px',top:y+'px',width:w+'px',height:h+'px'});
  const cw=card.offsetWidth,ch=card.offsetHeight;
  let left=x+(w-cw)/2,top=y+h+14;
  if(top+ch>innerHeight-10){
   if(y>ch+24)top=y-ch-14;
   else{left=x>cw+24?x-cw-14:x+w+14;top=y+(h-ch)/2}
  }
  card.style.left=clamp(left,10,innerWidth-cw-10)+'px';
  card.style.top=clamp(top,10,innerHeight-ch-10)+'px'
 }
 function show(i){
  if(i>=steps.length){d.close();return}
  index=Math.max(0,i);
  const [id,name,description]=steps[index];
  $('rail').hidden=id!=='rail'&&!railOpen;
  $('inspect').hidden=!['inspect','drawPalette'].includes(id)&&(!sideOpen||innerWidth<=740);
  demonstrate(id==='drawPalette'||id==='gridTools');
  if(id==='drawPalette')$('content').scrollTop=0;
  head.textContent=name;body.textContent=description;count.textContent=(index+1)+' / '+steps.length;
  prev.disabled=!index;next.textContent=index===steps.length-1?'完成':'下一步';
  placeStep();clearTimeout(frame);frame=setTimeout(placeStep,270);
  if(!reducedMotion.matches)body.animate([{opacity:.1},{opacity:1}],fadeTiming);
  next.focus({preventScroll:true})
 }
 d.onkeydown=e=>{
  if(e.key==='ArrowRight')show(index+1);
  if(e.key==='ArrowLeft')show(index-1)
 };
 window.addEventListener('resize',placeStep);
 d.onclose=()=>{
  clearTimeout(frame);window.removeEventListener('resize',placeStep);
  $('rail').hidden=!railOpen;$('inspect').hidden=!sideOpen;d.remove();fit();
  demonstrate(false);$('content').scrollTop=oldScroll;
  if(fromPreview)switchPreview();
  if(!settings.guided){
   settings.guided=true;
   requestNative('settings',settings).catch(()=>toast('未能记录指导状态'))
  }
 };
 show(0)
}
