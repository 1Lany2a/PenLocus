// Keep control hints in sync with each feature and its English text in locale.js.
const buttonNotes={
 winMin:['最小化','将域笔收起到任务栏，保留当前工程和编辑状态。'],
 winClose:['关闭窗口','退出域笔，若工程有未保存的修改会先提示你确认。','Alt + F4'],
 '保存 G-code':['保存 G-code','再次校验笔迹和出码参数，将所选页的指令逐页保存，不发送至设备。'],
 '返回设置':['返回设置','修改落笔高度、回程或单点停留设置，再次生成校对。'],
 '单点停留':['单点停留','遇到只有一个点的笔画时让笔尖停留指定毫秒数。'],
 importBtn:['导入 PDF','选择本地 PDF 作为新底稿，从空白填写层开始编辑。','Ctrl + O'],
 libraryBtn:['字体库','查看所有字体的实际书写轨迹，输入样字对比或从本机导入新字体。'],
 importFont:['导入字体','将 TTF、OTF、域笔笔画 JSON、JSON.GZ 或 graphics.txt 添加到本机字体库。'],
 useFont:['应用字体','将选中的字体应用到当前文字或书写区，保留原有字号和间距。'],
 projectBtn:['打开工程','打开 .plx 工程并校验配套的 PDF 底稿，恢复文本、绘迹及标定。','Ctrl + Shift + O'],
 files:['文件','导入 PDF、打开或新建工程，保存和导出笔迹。'],
 settingsBtn:['设置','自定义快捷键、默认纸张、网格和提示，也可重播新手指导。'],
 '默认纸张大小':['默认纸张大小','选择启动时和新建空白底稿时默认使用的纸张。'],
 '保存设置':['保存设置','在本机保存偏好，当前底稿尺寸保持不变。'],
 '默认显示网格':['默认显示网格','指定打开底稿后首次进入绘制模式时是否显示网格。'],
 '功能提示':['功能提示','鼠标停在按钮上时显示功能说明。'],
 '重播新手指导':['重播新手指导','保存偏好并重新介绍各个面板和常用操作。'],
 '恢复默认':['恢复默认','恢复出厂快捷键，点击确定并保存设置后生效。'],
 '确定':['确定','确认当前选项，返回设置面板。'],
 '应用':['应用','更新当前网格间距并显示网格。'],
 '导入 G-code':['导入 G-code','按毫米读取 G0 和 G1 直线轨迹，有 Z 时仅保留正 Z 落笔部分。'],
 '添加到本页':['添加到本页','按预览位置添加独立绘迹，不执行原始指令，可整体撤销。'],
 textMode:['文本模式','左键拖出书写区，双击编辑文本，拖动边缘调整大小。'],
 drawMode:['绘制模式','使用右侧工具画线或绘制图形，文本和绘迹可叠加。'],
 toggleGrid:['辅助网格','显示或隐藏半透明辅助线，网格不会导出。'],
 gridSize:['网格间距','按毫米调整当前网格的疏密，间距越小网格越密。'],
 dash:['虚线','切换所选绘迹的虚实，未选中时设置下一笔的线型。空隙处抬笔。'],
 'effect-left':['左旋','将选中的绘迹绕共同中心逆时针旋转 90°。'],
 'effect-right':['右旋','将选中的绘迹绕共同中心顺时针旋转 90°。'],
 'effect-flip_x':['水平翻转','以选区中央的竖线为轴，左右翻转所选绘迹。'],
 'effect-flip_y':['垂直翻转','以选区中央的横线为轴，上下翻转所选绘迹。'],
 '锁定笔迹':['锁定笔迹','防止编辑、移动或删除所选笔迹，同时保留当前匹配的补充字体。'],
 '解锁笔迹':['解锁笔迹','解除选中笔迹的保护，恢复编辑、移动和删除操作。'],
 '复制笔迹':['复制笔迹','复制所选笔迹，使用 Ctrl + V 粘贴。','Ctrl + C'],
 '粘贴笔迹':['粘贴笔迹','在当前鼠标位置粘贴之前复制的笔迹。','Ctrl + V'],
 '删除笔迹':['删除笔迹','删除所选未锁定的笔迹，可以撤销。','Delete'],
 '显示更多笔迹':['显示更多笔迹','继续显示这一页的后续笔迹。'],
 save:['保存工程','保存到当前工程，首次保存时选择位置。'],
 saveAs:['另存为','保存为新工程，并切换到新文件。'],
 '保存':['保存工程','保存到当前工程，首次保存时选择位置。'],
 '另存为':['另存为','保存为新工程，并切换到新文件。'],
 '导出':['导出','选择页面与文件格式'],
 '笔迹随纸张等比缩放':['笔迹随纸张等比缩放','按比例调整位置、字号、间距和绘迹，居中保留留白。'],
 '清除所有笔迹':['清除所有笔迹','清空所有页的文本与绘迹，包括锁定项。保留底稿和原点，可撤销。'],
 '新建工程':['新建工程','替换当前工程，未保存的更改将丢失。'],
 export:['导出','选择页面，导出笔迹、含底稿的 PDF 或逐页校对 G-code。'],
 undo:['撤销','恢复到上一次编辑前的状态，包括刚删除的书写区。','Ctrl + Z'],
 redo:['重做','重新执行刚刚撤销的编辑操作。','Ctrl + Y'],
 toggleRail:['页面缩略图','显示或收起左侧页面列表，点击缩略图可直接跳页。'],
 side:['属性面板','显示或收起当前模式的编辑工具和卡片列表。'],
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
 '书写路径':['书写路径','浅色为抬笔空移，深色为落笔书写。标定后可查看起点空移。'],
 '纯笔迹':['纯笔迹','隐藏原始底稿，只看本页新增笔迹和原点参考标记。'],
 '打开工程':['打开工程','选择已保存的工程文件，按提示加载与它匹配的 PDF。'],
 '新建填写层':['新建填写层','保留当前底稿，清空全部文本、绘迹和标定记录。'],
 '空白底稿':['空白底稿','选择纸张预设或输入实际宽高，创建一页空白底稿。'],
 '快捷键':['快捷键','为常用操作设置组合键并查看画布和编辑操作。'],
 '笔迹 PDF':['笔迹 PDF','将本页实际书写轨迹保存为新的 PDF，底稿和原点标记不会导出。'],
 'G-code 校对':['G-code 校对','核对纸张原点和出码参数，通过虚拟回放检查指令后另存文件。'],
 '选择 PDF':['选择 PDF','选择保存工程时使用的原始 PDF，校验通过后再恢复填写位置。'],
 '开始查看':['开始查看','关闭提示并查看工程副本，原工程文件保持不变。'],
 '知道了':['关闭提示','返回当前工作台，可以重新选择文件。'],
 '替换':['替换当前文档','放弃尚未保存的修改，切换到刚选择的文档或填写层。'],
 '清除':['确认清除','移除本页保存的原点，其他页面的标定保持不变。'],
 '重新标定':['重新标定','返回纸面重新选择和微调本页的书写原点。'],
 '生成并校对':['生成并校对','生成本页 GRBL 指令，在内存中回放并逐笔核对。'],
 originReset:['清除本页原点','打开确认框，选择是否移除当前页面保存的原点。'],
 font:['主字体','新书写区沿用上一书写区的主字体。右侧字体仅补齐缺字。'],
 fmtReset:['清除字符格式','恢复书写区的基础字体和字号，将所选内容的字间距重置为零。'],
 '微调步长':['微调步长','设置每次点击方向按钮或按方向键时原点移动的距离。'],
 '位置与尺寸':['位置与尺寸','展开或收起精确设置，按毫米调整书写区的坐标、宽度和高度。'],
 '随机笔迹':['随机笔迹','强度同时调节字高、字宽、倾斜、笔画偏移、弯曲和上下浮动。'],
 '随机涂改':['随机涂改','单字可半写或写成形近字。双字可写错一个字或调换顺序，划掉后按原文重写。'],
 '换一组涂改':['换一组涂改','重新选择涂改的位置和手划轨迹，保留正文和随机笔迹。'],
 simulationSettings:['手写模拟参数','分别调整字形和笔画变化、连续涂改概率、划线位置与重写间隔。'],
 '应用参数':['应用参数','将改动应用到所选书写区，保留各自未修改的设置。'],
 '弓形书写':['弓形书写','第一行从左向右写，下一行从右向左逐字写，保留每个字的笔顺。'],
 '写后回程':['写后回程','选择书写完成后是否抬笔返回起点。']
};
function describeControl(t){
 if(t.matches('.missingGlyph')){
  const b=pages[page].find(item=>item.id===Number(t.dataset.box));
  const pos=Number(t.dataset.pos);
  if(!b||pos>=b.text.length)return;
  const c=String.fromCodePoint(b.text.codePointAt(pos));
  const title=(localeUI.english()?'Missing glyph':'缺字')+' · '+(hiddenGlyph(c)?'':c+' ')+glyphCode(c);
  return [title,localeUI.translate(missingLocation(b,pos))]
 }
 let note=controlNote(t);
 if(!note)return;
 if(localeUI.english()){
  const name=localeUI.translate(note[0]),desc=localeUI.translate(note[1]);
  const title=t.matches('.fontCard')?note[0]:/[一-龥]/.test(name)?'PenLocus':name;
  note=[title,/[一-龥]/.test(desc)?(t.disabled?'Unavailable in the current mode.':title):desc,note[2]]
 }
 if(t.matches('#font,.fallbackPicker')&&fonts[t.value])note=[note[0]+' · '+fonts[t.value],note[1]];
 const id=({originBtn:'origin',importBtn:'import',projectBtn:'open',textMode:'mode',drawMode:'mode',
  '导入 PDF':'import','打开工程':'open','创建副本':'duplicate','新建工程':'blank','保存':'save','另存为':'saveAs','导出':'export'})[t.id||t.dataset.action]||t.id;
 if(Object.hasOwn(settings.keys,id)&&!t.disabled&&mode!=='anchor'&&!(id==='preview'&&mode==='preview'))
  return [note[0],note[1],settings.keys[id].replaceAll('+',' + ')];
 return note
}
function controlNote(t){
 const step=t.closest('.stepper')?.dataset.stepper;
 if(step)return {
  rubberSize:['橡皮半径','滚轮或上下按钮调节半径，范围 0.1–50 mm。'],
  dashPitch:['虚线周期','每段虚线与空隙的总长，范围 2.5–20 mm。数值越小越密。'],
  hatchPitch:['填充间距','相邻填充线的距离，范围 1–15 mm。数值越小越密。'],
  hatchAngle:['填充角度','相对纸面水平线逆时针旋转，范围 0–180°。']
 }[step];
 if(t.id==='hatch')return ['填充','沿闭合形状内部绘制平行线，可与虚线叠加。'];
 const id=t.id,dlg=t.closest('dialog'),title=localeUI.original(dlg,'aria-label');
 const text=t.dataset.action||(t.matches('.switch')?localeUI.original(t.querySelector('input'),'aria-label'):localeUI.original(t));
 if(t.matches('.line:has(> #strikePower)'))return ['强度','同步调节涂改概率（0–10%）和划线浓度（0–100%），不改变双字占比或调换概率。'];
 if(t.matches('.parameterRow:has(#correctionRate)'))return ['涂改概率','控制正文中涂改位置的比例。再次拖动侧栏强度会重设此值。'];
 if(t.matches('.parameterRow:has(#correctionDensity)'))return ['划线浓度','调节划线的起伏和往返次数。设为零时不涂改。'];
 if(t.matches('.parameterRow:has(#pairChance)'))return ['双字涂改占比','一次涂改选择两个字的概率，其余为单字。空间不足时改为单字。'];
 if(t.matches('.parameterRow:has(#swapChance)'))return ['双字调换概率','仅在双字涂改中生效。先把相邻两字写反，再划掉重写。相同的字不调换。'];
 if(t.matches('.variantControl'))return ['单字多形频率','调节同一个字使用其他字形的概率，只有提供多种字形的字体才生效。'];
 if(t.matches('.parameterRow:has(#verticalShift)'))return ['上下浮动','随机改变每个字的上下位置，设为 0% 可关闭浮动。'];
 if(t.matches('#fontList [role=option]'))return ['预览字体','悬停试写，点击应用到选中文字或整个书写区。'];
 if(t.matches('#fallbackLimitOptions [role=option]'))return ['补充上限','限制每个书写区新增匹配的补充字体总数，不含主字体。已保存或指定的字体会保留。'];
 if(t.matches('[id^=fallback][role=option]')){
  if(text==='自动')return [text,'从这里开始重新自动匹配补充字体，保留左侧选择。'];
  if(text==='移除补充字体')return [text,'移除此项及右侧的补充字体，保留左侧选择。'];
  return ['选择补充字体','悬停预览补充字形，点击应用，关闭列表恢复原样。']
 }
 if(t.matches('.fallbackPicker'))return ['补充字体','从左到右补齐缺字，已能显示的字符保持原字体。'];
 if(id==='fallbackLimit')return ['补充上限','限制每个书写区新增匹配的补充字体总数，不含主字体。已保存或指定的字体会保留。'];
 if(text==='自动补充缺字')return [text,'优先选用能补齐更多缺字的字体，关闭后可手动选择。'];
 if(id==='exportAll')return t.getAttribute('aria-pressed')==='true'?['取消全选','取消所有页面的导出选择。']:['全选','选中全部页面，按页码顺序导出。'];
 if(t.matches('.exportPage'))return ['选择导出页','点击选中或取消本页，可同时选择多页。'];
 if(text==='导出 PDF（仅笔迹）')return [text,'每个选中页单独保存为 PDF，只包含新增文本和绘迹。'];
 if(text==='导出 PDF')return [text,'可合并或逐页保存。表单与批注只保留可见外观，不可继续编辑。'];
 if(text==='导出 G-code')return [text,'逐页确认未标定的原点，校对后每页保存一个 G-code 文件。'];
 if(id==='selectAllStrokes')return t.getAttribute('aria-pressed')==='true'?['取消全选','清空全部勾选，保持多选模式。']:['全选','选中当前列表的全部笔迹，包括尚未展开的卡片。','Ctrl + A'];
 if(id==='brush-eraser')return ['橡皮','单击或拖动擦除未锁定的绘迹，在右侧滚动调节半径。'];
 if(id==='brush-polyline')return ['折线','左键逐点连接，右键或点击纸外结束，Esc 取消。'];
 if(id.startsWith('brush-')){
  const key=id.slice(6),name=shapeNames[key];
  return [name,key==='pick'?'单击选中，拖框多选，拖动所选绘迹可移动。':key==='pen'?'按住左键连续绘制，松开后保存为一道独立绘迹。':'左键拖动绘制'+name+'，按住 Shift 可约束比例或方向。']
 }
 if(id==='draw-copy'||id==='multiCopy')return buttonNotes['复制笔迹'];
 if(id==='draw-trash')return buttonNotes['删除笔迹'];
 if(text==='导入 PDF')return buttonNotes.importBtn;
 if(id==='applyPaper'&&title==='默认纸张大小')return buttonNotes['确定'];
 if(id==='winMax')return root.classList.contains('maximized')?['还原窗口','恢复最大化之前的窗口大小和位置。']:['最大化','将域笔扩展到当前屏幕的可用区域，保留任务栏。'];
 if(text==='清除'&&title==='清空填写层？')return ['清空填写层','移除所有页面的笔迹和原点，可通过撤销恢复。'];
 if(t.matches('.pv-close'))return ['关闭','关闭“'+title+'”窗口，返回上一步。','Esc'];
 if(t.matches('.thumbnail')){
  const n=Number(t.lastElementChild.textContent);
  return ['第 '+n+' 页','切换到第 '+n+' 页，查看该页的 '+(pages[n-1]?.length||0)+' 项笔迹。']
 }
 if(id==='multiSelect')return cardMode||more.length?['退出多选','清空选择并退出多选，绘制模式会恢复之前的工具。']:['多选笔迹','单击笔迹或卡片进行多选。按 Ctrl+A 全选本页书写区或绘迹。'];
 if(id==='routeSnake')return ['弓形','切换逐行交替方向的书写路径预览，保留单字笔顺。不会修改 G-code 导出设置。'];
 if(id==='paperBtn')return ['更改纸张大小',mode==='edit'?(settings.fitInk?'按比例调整位置、字号、间距和绘迹，居中保留留白。':'按实物设置本页宽高，书写区保持原来的毫米位置。'):'返回编辑模式后可设置当前页的纸张宽高。'];
 if(id==='applyPaper')return text==='新建'?buttonNotes['新建工程']:['应用纸张大小','更新本页尺寸并清除本页原点，请重新核对位置。'];
 if(text==='取消'&&dlg?.querySelector('#paperWidth'))return ['取消','关闭纸张设置，保留当前底稿和尺寸。'];
 if(id==='lockBlock'&&pendingBox)return ['锁定书写区','输入文字后即可锁定这个书写区。'];
 if(t.matches('button[data-block]')){
  if(cardMode)return ['多选笔迹','点击勾选或取消勾选这道笔迹，点击空白处退出多选。'];
  if(pages[page]?.find(b=>b.id===+t.dataset.block)?.kind)return ['选择绘迹','切换到绘制模式并选中这道绘迹，可复制、锁定或移动。']
 }
 if(t.matches('button[data-block][aria-label]'))return ['已锁定','查看这个书写区的属性，解锁后才能编辑或删除。'];
 if(t.matches('.fontCard'))return [t.getAttribute('aria-label'),'选择这款字体进行对比，预览不会更改正文。'];
 if(title==='字体库'&&text==='完成')return ['完成','关闭字体库，已导入的字体可在编辑文本时使用。'];
 if(title==='字体库'&&text==='取消')return ['取消','保留已导入的字体，关闭字体库并保持原来的排版。'];
 if(t.matches('button.pv-card:not(.choice)'))return ['选择书写区','选中对应的书写区，在属性面板中编辑文字、排版和位置。'];
 if(t.matches('summary'))return buttonNotes['位置与尺寸'];
 if(id==='paperPreset')return buttonNotes['纸张预设'];
 if(title==='手写模拟参数'&&text==='取消')return ['取消','保留当前笔迹和涂改设置，关闭参数面板。'];
 if(t.matches('.switch'))return buttonNotes[localeUI.original(t.querySelector('input'),'aria-label')];
 if(t.matches('.check')&&t.querySelector('#serpentine'))return buttonNotes['弓形书写'];
 if(t.matches('.check'))return buttonNotes[t.id==='dotCheck'?'单点停留':'写后回程'];
 if(id==='originStep')return buttonNotes['微调步长'];
 if(id==='uiLanguage')return localeUI.english()?['Language','Save settings to switch languages.']:['界面语言','保存设置后切换界面语言。'];
 if(t.matches('select')&&id!=='font')return buttonNotes[localeUI.original(t,'aria-label')];
 if(id==='theme')return ['切换主题','切换为'+(root.dataset.theme==='dark'?'浅色':'深色')+'界面，保持纸张和导出效果不变。'];
 if(id==='preview'&&mode==='anchor')return ['预览','退出标定后可进入只读预览，检查笔迹和底稿是否对齐。'];
 if(id==='preview')return mode==='preview'?['编辑','退出只读预览，继续移动书写区或编辑文字。','Esc']:['预览','进入只读预览，翻页查看底稿与新增笔迹的叠加效果。'];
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
 if(id==='delete')return buttonNotes[cardMode||drawing?'删除笔迹':'删除书写区'];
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

const hintSelector='button,summary,.switch,.check,select,.stepper,.variantControl,.parameterRow:has(#verticalShift,#correctionRate,#correctionDensity,#pairChance,#swapChance),.line:has(> #strikePower),#fontList [role=option],[id^=fallback][role=option]';
function mountButtonHelp(){
 const tip=el('div','pv-tip');tip.id='actionTip';tip.setAttribute('role','tooltip');tip.setAttribute('popover','manual');tip.hidden=true;
 let current=null,job=0;
 const hide=()=>{
  clearTimeout(job);current=null;
  if(tip.matches(':popover-open'))tip.hidePopover();
  tip.hidden=true
 };
 function show(t){
  if(!settings.hints||!t.isConnected||!t.getClientRects().length||drag||$('tour'))return hide();
  const note=describeControl(t);if(!note)return hide();
  const [name,body,key]=note;
  tip.replaceChildren(row(el('strong','',name),key?el('span','hintKey',key):el('span','')),el('div','hintBody',body));
  const host=t.closest('dialog')||root;
  if(tip.parentNode!==host)host.append(tip);
  tip.hidden=false;tip.style.left='0px';tip.style.top='0px';tip.showPopover();
  const r=t.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
  let x=r.left+(r.width-w)/2,y=r.bottom+8;
  if(t.closest('#context')||t.matches('.thumbnail,[role=option]')){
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
  if(t.matches('button')&&!t.closest('.stepper')&&!t.matches('.thumbnail,.choice,.pv-card'))t.setAttribute('aria-label',name)
 }
 function scan(node){
  if(node.nodeType!==1||tip.contains(node))return;
  if(node.matches(hintSelector))annotate(node);
  node.querySelectorAll(hintSelector).forEach(annotate)
 }
 scan(root);
 document.addEventListener('localechange',()=>{hide();scan(root)});
 new MutationObserver(list=>{
  for(const change of list){
   if(change.type==='attributes'&&change.target.matches(hintSelector))annotate(change.target);
   for(const n of change.addedNodes)scan(n)
  }
  if(current&&(!current.isConnected||!current.getClientRects().length))hide()
 }).observe(root,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','aria-pressed','data-set']});
 // Return the shared tip before dialog cleanup strips IDs from descendants.
 root.addEventListener('close',e=>{
  if(e.target.contains(tip)){hide();root.append(tip)}
 },true);
 // The transparent text-editing surface owns pointer events above the SVG.
 inkLayer.addEventListener('pointermove',e=>{
  if(!settings.hints||e.buttons||e.pointerType==='touch'||drag)return;
  let marker;
  if(e.target.matches('.hit.bad')){
   const id=Number(e.target.dataset.id),b=pages[page].find(item=>item.id===id);
   const data=b&&(fontTrial.get(b)||currentInk(b));
   if(data?.missing?.length){
    const p=point(e);
    const line=data.lines.find(l=>p.y>=l.y-l.h&&p.y<=l.y);
    const cell=line?.chars.find(c=>c.missing&&p.x>=line.x+c.x&&p.x<line.x+c.x+c.w&&p.y>=line.y-c.w);
    if(cell)marker=inkLayer.querySelector('.missingGlyph[data-box="'+id+'"][data-pos="'+cell.i+'"]')
   }
  }
  if(current===marker)return;
  if(current?.matches('.missingGlyph'))hide();
  if(marker){hide();current=marker;job=setTimeout(()=>show(marker),320)}
 },true);
 root.addEventListener('pointerover',enter,true);
 root.addEventListener('focusin',enter,true);
 root.addEventListener('pointerout',leave,true);
 root.addEventListener('focusout',leave,true);
 for(const k of ['pointerdown','keydown','click','scroll','close','change'])root.addEventListener(k,hide,true);
 window.addEventListener('blur',hide);window.addEventListener('resize',hide)
}
mountButtonHelp();
