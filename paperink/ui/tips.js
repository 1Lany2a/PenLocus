const buttonNotes={
 winMin:['最小化','将域笔收起到任务栏，保留当前工程和编辑状态。'],
 winClose:['关闭窗口','退出域笔，若工程有未保存的修改会先提示你确认。','Alt + F4'],
 '保存 G-code':['保存 G-code','再次校验笔迹和出码参数，将本页指令写入新文件，不发送至设备。'],
 '返回设置':['返回设置','修改落笔高度、回程或单点停留设置，再次生成校对。'],
 '单点停留':['单点停留','遇到只有一个点的笔画时让笔尖停留指定毫秒数。'],
 importBtn:['导入 PDF','选择本地 PDF 作为新底稿，从空白填写层开始编辑。','Ctrl + O'],
 libraryBtn:['字体库','查看所有字体的实际书写轨迹，输入样字对比或从本机导入新字体。'],
 importFont:['导入字体','将 TTF、OTF、域笔笔画 JSON、JSON.GZ 或 graphics.txt 添加到本机字体库。'],
 useFont:['应用字体','将选中的字体应用到当前文字或书写区，保留原有字号和间距。'],
 projectBtn:['打开工程','打开 .plx 工程并校验配套的 PDF 底稿，恢复文字、笔迹及标定。','Ctrl + Shift + O'],
 files:['文件','打开文件菜单，管理填写层、新建空白页或查看快捷键。'],
 save:['保存工程','将书写区、原点和出码设置另存为 .plx 工程，保留配套的 PDF。','Ctrl + S'],
 export:['导出','将本页笔迹另存为 PDF，或进入 G-code 校对。'],
 undo:['撤销','恢复到上一次编辑前的状态，包括刚删除的书写区。','Ctrl + Z'],
 redo:['重做','重新执行刚刚撤销的编辑操作。','Ctrl + Y'],
 toggleRail:['页面缩略图','显示或收起左侧页面列表，点击缩略图可直接跳页。'],
 side:['属性面板','显示或收起右侧面板，查看本页书写区或调整所选内容。'],
 '锁定书写区':['锁定书写区','保护所选书写区的文字、排版、位置和尺寸，解锁后才能修改或删除。'],
 '解锁书写区':['解锁书写区','解除所选书写区的保护，恢复编辑、移动和删除操作。'],
 '纸张预设':['纸张预设','选择常见纸张规格，或在下方按毫米输入实测宽高。'],
 swapPaper:['交换宽高','互换纸张的宽度和高度，切换横向与纵向。'],
 minus:['缩小','以画布中心为基准缩小页面，查看更多纸面内容。'],
 plus:['放大','以画布中心为基准放大页面，检查文字位置和笔迹细节。'],
 zoom:['恢复 100%','将页面缩放恢复到 100% 并置于画布中央。'],
 fit:['适合窗口','自动调整缩放比例并居中显示整张纸。','Ctrl + 0'],
 prev:['上一页','切换到上一页，保留本页已编辑的内容。','Page Up'],
 next:['下一页','切换到下一页，保留本页已编辑的内容。','Page Down'],
 '编辑文字':['编辑文字','在右击位置放置光标，直接修改纸面上的文字。','双击'],
 '复制书写区':['复制书写区','复制选区和排版，按 Ctrl + V 或在纸面空白处右键粘贴后才会新增书写区。','Ctrl + C'],
 '创建副本':['创建副本','立即在本页创建并选中副本，保留之前复制的内容。','Ctrl + D'],
 '粘贴书写区':['粘贴书写区','在右击位置粘贴复制的书写区，并保留各区之间的相对位置。','Ctrl + V'],
 '删除书写区':['删除书写区','从本页移除选中的书写区及其文字，可按 Ctrl + Z 撤销。','Delete'],
 '换一组笔迹':['换一组笔迹','按当前强度重新生成所选书写区的手写变化，保留文字和位置。'],
 '叠加预览':['叠加预览','将手写笔迹叠在 PDF 底稿上，检查填写位置是否对齐。'],
 '纯墨迹':['纯墨迹','隐藏原始底稿，只看本页新增笔迹和原点参考标记。'],
 '打开工程':['打开工程','选择已保存的工程文件，按提示加载与它匹配的 PDF。'],
 '新建填写层':['新建填写层','保留当前底稿，清空所有页面的书写区和标定记录。'],
 '空白底稿':['空白底稿','选择纸张预设或输入实际宽高，创建一页空白底稿。'],
 '快捷键':['快捷键','查看画布操作、书写区选择和编辑命令对应的快捷键。'],
 '墨迹 PDF':['墨迹 PDF','将本页实际书写轨迹保存为新的 PDF，底稿和原点标记不会导出。'],
 'G-code 校对':['G-code 校对','核对纸张原点和出码参数，通过虚拟回放检查指令后另存文件。'],
 '选择 PDF':['选择 PDF','选择保存工程时使用的原始 PDF，校验通过后再恢复填写位置。'],
 '开始查看':['开始查看','关闭提示并查看工程副本，原工程文件保持不变。'],
 '知道了':['关闭提示','返回当前工作台，可以重新选择文件。'],
 '替换':['替换当前文档','放弃尚未保存的修改，切换到刚选择的文档或填写层。'],
 '清除':['确认清除','移除本页保存的原点，其他页面的标定保持不变。'],
 '重新标定':['重新标定','返回纸面重新选择和微调本页的书写原点。'],
 '生成并校对':['生成并校对','生成本页 GRBL 指令，在内存中回放并逐笔核对。'],
 originReset:['清除本页原点','打开确认框，选择是否移除当前页面保存的原点。'],
 font:['字体','悬停预览字体，点击应用到选中文字，未选中文字时应用到整个书写区。'],
 fmtReset:['清除字符格式','恢复书写区的基础字体和字号，将所选内容的字间距重置为零。'],
 '微调步长':['微调步长','设置每次点击方向按钮或按方向键时原点移动的距离。'],
 '位置与尺寸':['位置与尺寸','展开或收起精确设置，按毫米调整书写区的坐标、宽度和高度。'],
 '随机笔迹':['随机笔迹','让每个字的字形和笔画产生自然变化，用强度调节变化幅度。'],
 '随机涂改':['随机涂改','随机写下并划掉一两个字，在右侧重写，会占用额外空间。'],
 '换一组涂改':['换一组涂改','重新选择涂改的位置和手划轨迹，保留正文和随机笔迹。'],
 simulationSettings:['手写模拟参数','分别调整字形和笔画变化、连续涂改概率、划线位置与重写间隔。'],
 '应用参数':['应用参数','将改动应用到所选书写区，保留各自未修改的设置。'],
 '弓形书写':['弓形书写','第一行从左向右写，下一行从右向左逐字写，保留每个字的笔顺。'],
 '写后回程':['写后回程','选择书写完成后是否抬笔返回起点。']
};
function describeControl(t){
 const id=t.id,dlg=t.closest('dialog'),title=dlg?.getAttribute('aria-label')||'';
 const text=t.dataset.action||t.textContent.trim();
 if(id==='winMax')return root.classList.contains('maximized')?['还原窗口','恢复最大化之前的窗口大小和位置。']:['最大化','将域笔扩展到当前屏幕的可用区域，保留任务栏。'];
 if(text==='清除'&&title==='清空填写层？')return ['清空填写层','移除所有页面的书写区和原点，可通过撤销恢复。'];
 if(t.matches('.pv-close'))return ['关闭','关闭“'+title+'”窗口，返回上一步。','Esc'];
 if(t.matches('.thumbnail')){
  const n=Number(t.lastElementChild.textContent);
  return ['第 '+n+' 页','切换到第 '+n+' 页，查看该页的 '+(pages[n-1]?.length||0)+' 个书写区。']
 }
 if(id==='multiSelect')return cardMode?['退出多选','取消卡片选择并返回本页书写区列表。']:['多选书写区','勾选多张卡片，一次锁定、解锁或删除选中的书写区。'];
 if(id==='paperBtn')return ['更改纸张大小',mode==='edit'?'按实物设置本页宽高，书写区保持原来的毫米位置。':'返回编辑模式后可设置当前页的纸张宽高。'];
 if(id==='applyPaper')return text==='新建'?['新建空白底稿','按指定宽高新建一页空白底稿。']:['应用纸张大小','更新本页尺寸并清除本页原点，请重新核对位置。'];
 if(text==='取消'&&dlg?.querySelector('#paperWidth'))return ['取消','关闭纸张设置，保留当前底稿和尺寸。'];
 if(id==='lockBlock'&&pendingBox)return ['锁定书写区','输入文字后即可锁定这个书写区。'];
 if(t.matches('button[data-block][aria-pressed]'))return ['多选书写区','点击勾选或取消勾选该卡片，点击空白处退出多选。'];
 if(t.matches('button[data-block][aria-label]'))return ['已锁定','查看这个书写区的属性，解锁后才能编辑或删除。'];
 if(t.matches('.fontCard'))return [t.getAttribute('aria-label'),'选择这款字体进行对比，预览不会更改正文。'];
 if(title==='字体库'&&text==='完成')return ['完成','关闭字体库，已导入的字体可在书写属性中使用。'];
 if(title==='字体库'&&text==='取消')return ['取消','保留已导入的字体，关闭字体库并保持原来的排版。'];
 if(t.matches('button.pv-card:not(.choice)'))return ['选择书写区','选中对应的书写区，在属性面板中编辑文字、排版和位置。'];
 if(t.matches('summary'))return buttonNotes['位置与尺寸'];
 if(id==='paperPreset')return buttonNotes['纸张预设'];
 if(title==='手写模拟参数'&&text==='取消')return ['取消','保留当前笔迹和涂改设置，关闭参数面板。'];
 if(t.matches('.switch'))return buttonNotes[t.querySelector('input').getAttribute('aria-label')];
 if(t.matches('.check')&&t.querySelector('#serpentine'))return buttonNotes['弓形书写'];
 if(t.matches('.check'))return buttonNotes[t.id==='dotCheck'?'单点停留':'写后回程'];
 if(t.matches('select')&&id!=='font')return buttonNotes[t.getAttribute('aria-label')];
 if(id==='theme')return ['切换主题','切换为'+(root.dataset.theme==='dark'?'浅色':'深色')+'界面，保持纸张和导出效果不变。'];
 if(id==='preview'&&mode==='anchor')return ['预览','退出标定后可进入只读预览，检查笔迹和底稿是否对齐。'];
 if(id==='preview')return mode==='preview'?['返回编辑','退出只读预览，继续移动书写区或编辑文字。','Esc']:['预览','进入只读预览，翻页查看底稿与新增笔迹的叠加效果。'];
 if(id==='originBtn')return mode==='anchor'?['退出标定','放弃这次尚未确认的坐标调整，返回之前的视图。','Esc']:['原点标定','选择或微调本页的书写原点，让笔迹与纸上的填写位置对齐。','Ctrl + K'];
 if(id==='originConfirm'){
  if(!anchor)return [text,'请先在纸面上选择书写原点，再确认本页坐标。'];
  return [text,viaExport?'记录本页原点，进入落笔高度和回程设置校对。':'将所选位置设为本页书写原点，保存工程时会一起记录坐标。']
 }
 if(/^nudge[0-3]$/.test(id)){
  const dir=['左','上','下','右'][+id.slice(-1)];
  return ['向'+dir+'微调',anchor?'将原点向'+dir+'移动 '+step+' 毫米，便于对准底稿细节。':'先选择书写原点，再向'+dir+'微调原点。']
 }
 if(id==='sizeUp'||id==='sizeDown'){
  const up=id==='sizeUp';
  return [up?'增大字体':'减小字体','将'+(scoped()?'选中文字':'所选书写区')+'的字体大小'+(up?'增加':'减小')+' 0.5 毫米。']
 }
 if(/^align[0-2]$/.test(id)){
  const a=['左对齐','居中','右对齐'][+id.slice(-1)];
  return [a,'将'+(scoped()?'选中文字所在的段落':'所选书写区的各行文字')+'在书写区内'+a+'。']
 }
 if(id==='copyBlock')return buttonNotes['复制书写区'];
 if(id==='delete')return buttonNotes['删除书写区'];
 if(text==='取消')return ['取消',!dlg?'放弃本次标定调整，保留原来的书写原点。':title.includes('清除')?'保留本页的标定记录，返回原点设置。':title.includes('底稿')?'停止打开这份工程，继续查看当前文档。':'保留当前文档和未保存的修改，取消这次替换。'];
 const note=buttonNotes[id]||buttonNotes[text];
 if(!note)return null;
 if(t.disabled){
  if((id==='undo'||id==='redo')&&mode!=='edit')return [note[0],'返回编辑模式后，可'+note[0]+'书写区的编辑操作。',note[2]];
  if(id==='undo'||id==='redo')return [note[0],'当前没有可'+note[0]+'的编辑记录，'+(id==='undo'?'编辑后可用它恢复上一步。':'撤销后可用它重新应用修改。'),note[2]];
  if(mode==='anchor')return [note[0],'退出标定后，'+note[1],note[2]];
  if(id==='prev'||id==='next')return [note[0],id==='prev'?'当前已是第一页，无法再向前翻页。':'当前已是最后一页，无法再向后翻页。',note[2]]
 }
 return note
}

const hintSelector='button,summary,.switch,.check,select';
function mountButtonHelp(){
 const tip=el('div','pv-tip');tip.id='actionTip';tip.setAttribute('role','tooltip');tip.setAttribute('popover','manual');tip.hidden=true;
 let current=null,job=0;
 const hide=()=>{
  clearTimeout(job);current=null;
  if(tip.matches(':popover-open'))tip.hidePopover();
  tip.hidden=true
 };
 function show(t){
  if(!t.isConnected||!t.getClientRects().length||drag)return hide();
  const note=describeControl(t);if(!note)return hide();
  const [name,body,key]=note;
  tip.replaceChildren(row(el('strong','',name),key?el('span','hintKey',key):el('span','')),el('div','hintBody',body));
  const host=t.closest('dialog')||root;
  if(tip.parentNode!==host)host.append(tip);
  tip.hidden=false;tip.style.left='0px';tip.style.top='0px';tip.showPopover();
  const r=t.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
  let x=r.left+(r.width-w)/2,y=r.bottom+8;
  if(t.closest('#context')||t.matches('.thumbnail')){
   if(r.right+w+14<=innerWidth){x=r.right+12;y=r.top}
   else if(r.left-w-14>=0){x=r.left-w-12;y=r.top}
  }
  if(y+h+8>innerHeight)y=r.top-h-8;
  tip.style.left=clamp(x,8,innerWidth-w-8)+'px';
  tip.style.top=clamp(y,8,innerHeight-h-8)+'px'
 }
 function enter(e){
  const t=e.target.closest(hintSelector);
  if(!t||e.buttons||e.pointerType==='touch'||e.type==='focusin'&&!e.target.matches(':focus-visible'))return;
  if(t===current||e.type==='focusin'&&t.matches('#paperPreset,.pv-close'))return;
  hide();current=t;
  job=setTimeout(()=>show(t),e.type==='focusin'?420:320)
 }
 function leave(e){if(current&&!current.contains(e.relatedTarget))hide()}
 function annotate(t){
  const note=describeControl(t);if(!note)return;
  const [name,desc,key]=note;
  t.dataset.pvTip=desc;
  const a=t.matches('label')?t.querySelector('input'):t;
  if(!a)return;
  a.setAttribute('aria-description',desc+(key?' '+key:''));
  if(t.matches('button')&&!t.matches('.thumbnail,.choice,.pv-card'))t.setAttribute('aria-label',name)
 }
 function scan(node){
  if(node.nodeType!==1||tip.contains(node))return;
  if(node.matches(hintSelector))annotate(node);
  node.querySelectorAll(hintSelector).forEach(annotate)
 }
 scan(root);
 new MutationObserver(list=>{
  for(const change of list){
   if(change.type==='attributes'&&change.target.matches(hintSelector))annotate(change.target);
   for(const n of change.addedNodes)scan(n)
  }
  if(current&&(!current.isConnected||!current.getClientRects().length))hide()
 }).observe(root,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','aria-pressed','data-set']});
 root.addEventListener('pointerover',enter,true);
 root.addEventListener('focusin',enter,true);
 root.addEventListener('pointerout',leave,true);
 root.addEventListener('focusout',leave,true);
 for(const k of ['pointerdown','keydown','click','scroll','close','change'])root.addEventListener(k,hide,true);
 window.addEventListener('blur',hide);window.addEventListener('resize',hide)
}
mountButtonHelp();
