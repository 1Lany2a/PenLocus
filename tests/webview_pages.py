"""Run manually on Windows with python -m tests.webview_pages from the project root."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import time
import json

import pymupdf
import webview

from tests.test_desktop import add_test_fonts
from paperink import core
from paperink.desktop import Session, page_html


def exercise(folder):
    with pymupdf.open() as pdf:
        for width, height in [(210, 297), (105, 148), (105, 148)]:
            pdf.new_page(width=width*72/25.4, height=height*72/25.4)
        pdf.save(folder / "sample.pdf")
    with patch.object(core, "FONTS_DEFAULT", folder / "demo.json"):
        session = Session(core.GlyphCatalog(), lambda ext, name=None: folder / ("sample." + ext))
    add_test_fonts(session.catalog)
    def saved_file():
        return json.loads((folder / "sample.plx").read_text(encoding="utf8"))

    prefs = {"guided": True, "language": "en"}
    errors = []
    fail_save = []

    def request(op, state):
        if op == "save" and fail_save:
            fail_save.pop()
            return {"error": "Test save failure"}
        if op == "drawingEffect":
            time.sleep(.12)
        if op == "preferences":
            return {"data": {"settings": prefs, "panels": {}}}
        if op == "settings":
            prefs.update(state)
        if op in ("settings", "panels", "dirty", "theme"):
            return {"data": True}
        return {"data": session.execute(op, state)}

    window = webview.create_window("PenLocus test", html=page_html(), hidden=True)
    window.expose(request)

    def check():
        js = window.evaluate_js

        def wait_for(expr):
            deadline = time.monotonic()+10
            while not js(expr):
                if time.monotonic() >= deadline:
                    raise AssertionError(expr)
                time.sleep(.05)

        try:
            window.events.loaded.wait(10)
            wait_for("!!source && !busy && $('files').textContent.trim()==='File'")
            assert js("saveWarningNote([{file_type:'pdf',target:'new.pdf'}])===' · 1 条暂存清理警告（PDF: new.pdf）'")
            assert js("saveWarningNote([{file_type:'plx',target:'C:/tmp/new.plx'},{file_type:'pdf',target:'new.pdf'}])===' · 2 条暂存清理警告（PLX: new.plx, PDF: new.pdf）'")
            assert js("localeUI.translate('工程已保存 · new.plx · new.pdf · 1 条暂存清理警告（PDF: new.pdf）')==='Project saved as new.plx and new.pdf. 1 temporary-file cleanup warning(s): PDF: new.pdf.'")
            assert js("localeUI.translate('工程已保存 · new.plx · 1 条暂存清理警告（PLX: new.plx）')==='Project saved as new.plx. 1 temporary-file cleanup warning(s): PLX: new.plx.'")
            assert js("localeUI.translate('工程已保存 · legacy.plx · 已将旧配套 PDF .reference.pdf 另存为 legacy.pdf（原底稿保留） · 1 条暂存清理警告（PDF: legacy.pdf）')==='Project saved as legacy.plx. Old companion PDF .reference.pdf was copied to legacy.pdf; the original was kept. 1 temporary-file cleanup warning(s): PDF: legacy.pdf.'")
            assert js("""[.25,.55,1,2,3.5].every(zoom=>{
                const scale=zoom*96/25.4;
                const raw=cleanLine(Array.from({length:5001},(_,i)=>
                    [10+i/50,40+.65*i/50].map(x=>Math.round(x*scale)/scale)));
                const curve=cleanLine(smoothPen(raw,1/scale));
                const jitter=pts=>pts.slice(1).reduce((sum,[x,y],i)=>
                    sum+Math.abs(y-pts[i][1]-.65*(x-pts[i][0])),0);
                return curve.length<raw.length && jitter(curve)<jitter(raw)*.3 &&
                    String(curve[0])===String(raw[0]) && String(curve.at(-1))===String(raw.at(-1))
            })""")
            assert js("""smoothPen([[1,2]],1).length===1 &&
                smoothPen([[1,2],[1.01,2]],1).length===2 &&
                smoothPen([[0,0],[10,0],[10,10]],1).some(([x,y])=>Math.hypot(10-x,y)<.2)""")
            assert js("document.querySelector('.brand').textContent==='PenLocus' && pageItemCounts(0)==='文本 0 · 绘迹 0'")
            js("""window.setPower=v=>{const p=$('inkPower');p.value=v;p.dispatchEvent(new Event('input'))};
                setPower(72);true""")
            assert js("textDefaults.simulation.vertical===72 && textDefaults.simulation.variant_rate===50")
            js("setPower(50);simulationSettings(textDefaults);true")
            wait_for("!!$('verticalShift')")
            assert js("""$('verticalShift').value==='50' && (() => {
                const tracks=[...document.querySelectorAll('.simulationDialog .parameterRow input[type=range]')];
                return tracks.length===12 && tracks.every(t=>t.offsetWidth===tracks[0].offsetWidth &&
                    t.offsetLeft===tracks[0].offsetLeft && t.offsetWidth>60)
            })()""")
            js("""window.verticalValue=$('verticalShift').parentElement.querySelector('.dim .pv-input');
                verticalValue.value=73;verticalValue.dispatchEvent(new Event('input'));true""")
            assert js("$('verticalShift').value==='73'")
            js("""$('verticalShift').value=27;$('verticalShift').dispatchEvent(new Event('input'));true""")
            assert js("verticalValue.value==='27'")
            assert js("""(()=>{
                const field=verticalValue, track=$('verticalShift');
                field.focus();
                const gap=field.getBoundingClientRect().left-track.getBoundingClientRect().right;
                if(gap<0||gap>7||parseFloat(getComputedStyle(field).borderRadius)<=0)return false;
                for(const v of ['0','100','37']){
                    field.value=v;field.dispatchEvent(new Event('input'));
                    if(track.value!==v)return false
                }
                for(const v of ['101','-1','1e2','2.5','abc','%']){
                    field.value=v;field.dispatchEvent(new Event('input'));
                    if(field.value!=='37'||track.value!=='37')return false
                }
                field.select();
                return !field.dispatchEvent(new InputEvent('beforeinput',
                    {cancelable:true,data:'999',inputType:'insertFromPaste'}))
            })()""")
            # A hidden WebView may suspend the close event until the next animation frame.
            js("(()=>{const d=$('correctionRate').closest('dialog');d.close();d.remove()})();true")
            js("""window.setRange=(id,v)=>{const p=$(id);p.value=v;p.dispatchEvent(new Event('input'))};
                setRange('strikePower',21);simulationSettings(textDefaults);true""")
            assert js("!$('strikeFrequency') && $('correctionDensity').value==='21' && $('correctionRate').value==='2.1'")
            js("""setRange('pairChance',35);setRange('swapChance',73);
                document.querySelector('.simulationDialog[open] .solid').click();true""")
            js("setRange('strikePower',50);true")
            assert js("textDefaults.simulation.rate===5 && textDefaults.simulation.pair===35 && textDefaults.simulation.swap===73")
            js("openDocument('import');true")
            wait_for("pages.length===3 && !busy")
            js("""setDrawing(true);brush='polyline';
                window.pt=(x,y)=>drawDown({target:sheet},{x,y},()=>{});
                window.key=k=>view.dispatchEvent(new KeyboardEvent('keydown',{key:k,bubbles:true}));
                pt(20,60);pt(110,100);key('PageDown');key('Enter');true""")
            wait_for("page===1 && !poly && pages.map(p=>p.length).join()==='1,0,0'")
            js("dashed=true;pt(10,10);pt(60,50);key('PageDown');true")
            wait_for("page===2 && !busy && pages[1][0]?.dashed && !pages[2].length")
            js("pt(10,10);pt(40,40);key('Escape');key('PageUp');true")
            wait_for("page===1 && !poly && pages.map(p=>p.length).join()==='1,1,0'")
            js("dashed=false;pt(5,5);pt(10,10);key('PageUp');true")
            wait_for("page===0 && pages.map(p=>p.length).join()==='1,2,0'")
            js("travel(true);true")
            wait_for("page===1 && pages.map(p=>p.length).join()==='1,1,0'")
            assert js("pageItemCounts(1)==='文本 0 · 绘迹 1'")
            js("$('export').click();true")
            wait_for("document.querySelectorAll('dialog[open] .exportPage').length===3")
            js("""window.panel=document.querySelector('dialog[open].exportDialog');
                window.cards=panel.querySelectorAll('.exportPage');
                window.actions=panel.querySelectorAll('.choice');true""")
            assert js("actions.length===3 && cards[1].ariaPressed==='true' && cards[0].ariaPressed==='false'")
            js("cards[0].dispatchEvent(new MouseEvent('mouseenter'));true")
            wait_for("panel.querySelector('.exportPeek svg')!==null")
            assert js("""(()=>{const r=panel.querySelector('.exportPeek').getBoundingClientRect();
                return r.width>0 && r.left>=0 && r.right<panel.getBoundingClientRect().left})()""")
            js("cards[0].dispatchEvent(new MouseEvent('mouseleave'));$('exportAll').click();true")
            assert js("[...cards].every(c=>c.ariaPressed==='true')")
            assert js("""panel.querySelector('.pv-heading #exportAll svg')!==null &&
                panel.querySelector('.pv-heading .exportCount')!==null &&
                getComputedStyle(panel.querySelector('.exportList')).scrollbarWidth==='none' &&
                [...actions,cards[0],$('exportAll')].every(b=>!!describeControl(b)?.[1])""")
            js("$('exportAll').click();true")
            for index in range(3):
                js(f"actions[{index}].click();true")
                wait_for("panel.open && !!panel.querySelector('.dialogWarning.visible:popover-open')")
                assert js("document.querySelectorAll('dialog[open]').length===1")
                js("panel.querySelector('.dialogWarning').classList.remove('visible');true")
            js("$('exportAll').click();actions[2].click();true")
            wait_for("panel.open && !!panel.querySelector('.dialogWarning.visible:popover-open')")
            js("cards[2].click();actions[2].click();true")
            wait_for("mode==='anchor' && page===0")
            js("setOrigin(12,20);$('originConfirm').click();true")
            wait_for("mode==='anchor' && page===1")
            js("setOrigin(10,15);$('originConfirm').click();true")
            wait_for("!!document.querySelector('dialog[open] #penDown')")
            assert js("""(()=>{const r=document.querySelector('dialog[open] .reviewSubmit');
                return Math.abs(r.getBoundingClientRect().right-r.firstChild.getBoundingClientRect().right)<1})()""")
            js("document.querySelector('dialog[open]').close();$('export').click();true")
            js("document.querySelectorAll('dialog[open] .choice')[2].click();true")
            wait_for("mode!=='anchor' && !!document.querySelector('dialog[open] #penDown')")
            js("document.querySelector('dialog[open]').close();anchors=pages.map(()=>null);render();true")
            js("""window.ctrlSave=()=>document.activeElement.dispatchEvent(new KeyboardEvent('keydown',
                    {key:'s',code:'KeyS',ctrlKey:true,bubbles:true,cancelable:true}));
                window.pressButton=b=>{
                    b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));
                    b.click();
                };
                ctrlSave();true""")
            wait_for("!busy && saved===serialize()")
            assert (folder / "sample.plx").is_file()
            for target in (1, 2):
                js(f"go({target});true")
                wait_for(f"page==={target} && !busy")
                for action in ("ctrlHistory('z')", "ctrlHistory('y')",
                               "pressButton($('undo'))", "pressButton($('redo'))"):
                    assert js("""window.ctrlHistory=k=>view.dispatchEvent(new KeyboardEvent('keydown',
                        {key:k,ctrlKey:true,bubbles:true,cancelable:true}));
                        window.historyState=()=>JSON.stringify([page,pages,undo,redo]);
                        window.beforeDraft=historyState();
                        brush='polyline';dashed=page===2;pt(15,15);pt(60,30);!!poly""")
                    assert js(action + ";key('Enter');!poly && !busy && historyState()===beforeDraft")
            js("go(1);true")
            wait_for("page===1 && !busy")
            js("dashed=true;pt(15,15);pt(60,30);pressButton($('pages').children[2]);true")
            wait_for("page===2 && !busy && !poly && pages[1].length===2 && !pages[2].length")
            js("pt(15,15);pt(40,55);ctrlSave();true")
            wait_for("!busy && !poly && saved===serialize() && pages[2].length===1")
            assert saved_file()["drawings_by_page"]["3"][-1]["dashed"]
            js("pt(25,15);pt(50,55);pressButton($('save'));true")
            wait_for("!busy && saved===serialize() && pages[2].length===2")
            assert len(saved_file()["drawings_by_page"]["3"]) == 2
            js("travel(true);travel(true);travel(true);dashed=false;true")
            wait_for("page===1 && pages.map(p=>p.length).join()==='1,1,0'")
            js("""setDrawing(false);
                window.multiButton=$('multiSelect');
                window.locationOf=b=>[b.getBoundingClientRect().x,b.getBoundingClientRect().y].join();
                window.fixedLocation=locationOf(multiButton);
                setDrawing(true);brush='pick';true""")
            wait_for("multiButton===$('multiSelect') && fixedLocation===locationOf(multiButton)")
            js("""multiButton.click();$('selectAllStrokes').click();true""")
            wait_for("fixedLocation===locationOf(multiButton) && $('selectAllStrokes').getAttribute('aria-pressed')==='true'")
            assert js("[...$('actions').querySelectorAll('button')].map(b=>b.id)") == [
                "lockBlock", "multiCopy", "delete", "selectAllStrokes", "multiSelect"]
            js("$('selectAllStrokes').click();true")
            wait_for("!group().length && !!cardMode")
            js("""multiButton.click();setDrawing(false);
                window.visibleCards=()=>[...$('content').querySelectorAll('[data-block]')];
                window.clickAt=(x,y,node=sheet)=>{
                    const r=sheet.getBoundingClientRect();
                    for(const type of ['pointerdown','pointerup'])
                        node.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:1,
                            clientX:r.left+x*r.width/pw(),clientY:r.top+y*r.height/ph()}))
                };
                window.clickText=id=>clickAt(12,12,sheet.querySelector('.hit[data-id="'+id+'"]'));
                true""")
            wait_for("$('title').textContent==='Edit text' && !!$('font') && !$('text') && !visibleCards().length")
            assert js("$('variantRate').closest('.variantControl').hidden")
            js("""window.typeSample=value=>{
                inline.value=value;inline.dispatchEvent(new Event('input'))
            };format({font:3});add(make('',10,10,60,20));format({font:0});typeSample('一AA！1');true""")
            wait_for("!!$('fallback2') && !$('variantRate').closest('.variantControl').hidden")
            wait_for("$('canvasWarning').textContent==='Fallback font limit reached'")
            assert js("!layout(selectedItem()).overflow")
            assert js("describeControl($('font'))[0].startsWith('Primary font')")
            assert js("describeControl($('fallback0'))[0]==='Fallback font · latin'")
            assert js("describeControl(document.querySelector('.variantControl'))[1].includes('alternate shapes')")
            js("$('fallback0').dispatchEvent(new PointerEvent('pointerover',{bubbles:true}));true")
            wait_for("$('actionTip')?.matches(':popover-open') && $('actionTip').textContent.includes('Fill missing glyphs')")
            js("""$('variantRate').value=100;$('variantRate').dispatchEvent(new Event('input'));
                 settings.autoFallback=false;refreshFontLayouts();true""")
            wait_for("$('fallback0')?.value==='-1' && !$('fallback1') && selectedItem().simulation.variant_rate===100")
            wait_for("$('canvasWarning').textContent.includes('Automatic fallback is off')")
            js("settings.autoFallback=true;settings.fallbackLimit=1;refreshFontLayouts();true")
            wait_for("$('fallback0')?.value==='1' && !$('fallback1')")
            wait_for("$('canvasWarning').textContent.includes('Fallback font limit reached') && layout(selectedItem()).overflow")
            js("$('fallback0').click();true")
            wait_for("$('fallback0Options')?.matches(':popover-open')")
            js("[...$('fallback0Options').children].find(el=>el.textContent==='latin').click();true")
            wait_for("selectedItem().fallbacks?.[0]===1")
            js("settings.autoFallback=false;refreshFontLayouts();true")
            wait_for("$('fallback0')?.value==='1' && currentInk(selectedItem())?.missing?.includes('A')===false")
            js("settings.autoFallback=true;refreshFontLayouts();true")
            js("settings.fallbackLimit=3;refreshFontLayouts();true")
            wait_for("!!$('fallback2')")
            wait_for("$('fallback2').offsetTop>$('fallback1').offsetTop")
            assert js("$('fallback1').offsetTop===$('font').offsetTop")
            js("$('font').parentElement.getAnimations({subtree:true}).forEach(a=>a.finish());true")
            assert js("$('font').offsetWidth < $('font').parentElement.offsetWidth*.35")
            js("$('fallback0').click();true")
            wait_for("$('fallback0Options')?.matches(':popover-open')")
            assert js("$('fallback0Options').lastElementChild.textContent==='Auto'")
            js("""window.hoverOther=()=>[...$('fallback0Options').children].find(el=>el.textContent==='other')
                .dispatchEvent(new PointerEvent('pointerenter'));
                window.beforeTrial=serialize();hoverOther();true""")
            wait_for("fontTrial.get(selectedItem())?.fallbacks[0]===3")
            assert js("serialize()===beforeTrial && $('fallback0').value==='1'")
            js("$('fallback0Options').dispatchEvent(new PointerEvent('pointerleave'));true")
            assert js("!fontTrial.size && serialize()===beforeTrial")
            js("""hoverOther();$('fallback0Options').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));true""")
            time.sleep(.15)
            assert js("!fontTrial.size && serialize()===beforeTrial")
            js("$('fallback0').click();true")
            wait_for("$('fallback0Options')?.matches(':popover-open')")
            js("hoverOther();true")
            wait_for("fontTrial.get(selectedItem())?.fallbacks[0]===3")
            js("[...$('fallback0Options').children].find(el=>el.textContent==='other').click();true")
            wait_for("$('fallback0').value==='3' && $('variantRate').closest('.variantControl').hidden")
            assert js("selectedItem().font===0 && selectedItem().fallbacks[0]===3")
            js("""window.previousBox=selected;select(null);add(make('',10,80,60,20));true""")
            assert js("selectedItem().font===0 && !selectedItem().fallbacks?.length && $('font').value==='0'")
            js("select(previousBox);beginEdit(selectedItem(),0);typeSample('一雪');true")
            wait_for("!$('fallback0') && $('canvasWarning').textContent.includes('No fallback font available')")
            assert js("$('canvasWarning').textContent.includes('雪')")
            wait_for("$('canvasWarning').textContent.includes('Paragraph 1, character 2')")
            assert js("$('canvasWarning').textContent.includes(fonts[0])")
            assert js("inkLayer.querySelector('.missingGlyph text').textContent==='雪'")
            js("""const marker=inkLayer.querySelector('.missingGlyph').getBoundingClientRect();
                inkLayer.querySelector('.hit.bad').dispatchEvent(new PointerEvent('pointermove',
                {bubbles:true,clientX:marker.left+marker.width/2,clientY:marker.top+marker.height/2}));true""")
            wait_for("$('actionTip').textContent.includes('Missing glyph') && $('actionTip').textContent.includes('U+96EA')")
            js("typeSample('一　雪雪<&');true")
            wait_for("inkLayer.querySelectorAll('.missingGlyph').length===4")
            assert js("[...inkLayer.querySelectorAll('.missingGlyph text')].map(n=>n.textContent).join('')==='雪雪<&'")
            assert js("!svg(page,true).includes('missingGlyph')")
            js("typeSample('一');true")
            wait_for("!inkLayer.querySelector('.missingGlyph')")
            wait_for("!!currentInk(selectedItem()) && !layout(selectedItem()).overflow")
            assert js("!$('canvasWarning').classList.contains('visible')")
            # Hidden WebView2 windows may suspend their animation clock.
            js("$('font').parentElement.getAnimations({subtree:true}).forEach(a=>a.finish());true")
            wait_for("$('font').offsetWidth===$('font').parentElement.offsetWidth")
            js("""window.shortBlock=selected;select(null);add(make('',10,45,60,20));
                typeSample('一A！1');select(shortBlock,[selected],shortBlock,true);true""")
            wait_for("!!$('fallback2') && group().length===2")
            js("$('fallback0').click();true")
            wait_for("$('fallback0Options')?.matches(':popover-open')")
            js("[...$('fallback0Options').children].find(el=>el.textContent==='other').click();true")
            wait_for("group().every(b=>b.fallbacks[0]===3)")
            js("""select(group().find(b=>b.text==='一A！1').id);
                batch({fallbacks:[]});window.pendingLayout=!currentInk(selectedItem());toggleLock();true""")
            assert js("pendingLayout")
            wait_for("!busy && selectedItem().locked && selectedItem().fallbacks.join(',')==='1,2,4'")
            assert js("$('lockBlock').querySelector('path').getAttribute('d')===paths.unlock")
            js("travel(true);true")
            assert js("!selectedItem().locked && !selectedItem().fallbacks.length")
            assert js("$('lockBlock').querySelector('path').getAttribute('d')===paths.lock")
            js("travel(false);settings.fallbackLimit=1;refreshFontLayouts();true")
            wait_for("currentInk(selectedItem())?.fallbacks.length===3 && !!$('fallback2')")
            assert js("selectedItem().locked && !layout(selectedItem()).overflow")
            js("""toggleLock();settings.fallbackLimit=3;batch({fallbacks:[]});$('save').click();true""")
            wait_for("!busy && saved===serialize() && selectedItem().fallbacks.length===3")
            js("settings.fallbackLimit=1;refreshFontLayouts();true")
            wait_for("currentInk(selectedItem())?.fallbacks.length===3 && !layout(selectedItem()).overflow")
            js("""settings.fallbackLimit=3;select(shortBlock,[selected],shortBlock,true);
                remove();select(null);true""")
            wait_for("!visibleCards().length")
            js("""$('sizeUp').click();$('align1').click();
                add(make('',10,10,60,20));inline.value='一';inline.dispatchEvent(new Event('input'));
                window.firstBox=selected;true""")
            wait_for("$('text')?.value==='一' && selectedItem().size===7 && selectedItem().align==='center'")
            js("ctrlSave();true")
            wait_for("!busy && saved===serialize()")
            assert saved_file()["fills_by_page"]["2"][0]["text"] == "一"
            js("""select(null);add(make('',10,40,60,20));inline.value='二';inline.dispatchEvent(new Event('input'));
                select(null);multiButton.click();clickText(firstBox);visibleCards()[1].click();$('sizeUp').click();true""")
            wait_for("cardMode && !$('text') && group().length===2 && group().every(b=>!b.kind && b.size===7.5)")
            js("""const r=sheet.getBoundingClientRect(),node=sheet.querySelector('.hit[data-id="'+firstBox+'"]');
                for(const type of ['pointerdown','pointermove','pointerup'])
                    (type==='pointerdown'?node:view).dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:1,
                        clientX:r.left+(type==='pointerdown'?12:22)*r.width/pw(),clientY:r.top+12*r.height/ph()}));
                true""")
            wait_for("group().length===2 && group().every(b=>Math.abs(b.x-20)<1)")
            js("clickText(firstBox);true")
            wait_for("group().length===1 && !chosen({id:firstBox})")
            js("$('selectAllStrokes').click();true")
            wait_for("group().length===2 && visibleCards().length===2")
            js("multiButton.click();true")
            wait_for("!selected && $('size').value==='7' && !$('text')")
            js("""window.ctrlAll=(target=view)=>!target.dispatchEvent(new KeyboardEvent('keydown',
                {key:'a',code:'KeyA',ctrlKey:true,bubbles:true,cancelable:true}));true""")
            assert js("ctrlAll() && cardMode && group().length===2 && group().every(b=>!b.kind)")
            assert js("ctrlAll() && group().length===2")
            js("select(firstBox);true")
            assert js("!ctrlAll($('text')) && !ctrlAll($('size')) && group().length===1")
            js("select(null);true")
            js("""setDrawing(true);dashed=false;commitStroke('pen',[[[10,120],[40,120]]]);true""")
            assert js("ctrlAll() && cardMode && group().length===2 && group().every(b=>b.kind)")
            js("""select(null);
                $('brush-eraser').click();multiButton.click();clickAt(20,120);true""")
            wait_for("$('title').textContent==='Edit strokes' && brush==='pick' && cardMode && group().length===1")
            js("visibleCards()[0].click();true")
            wait_for("group().length===2 && group().every(b=>b.kind) && visibleCards().length===2")
            js("clickAt(20,120);true")
            wait_for("group().length===1 && cardMode")
            js("multiButton.click();true")
            wait_for("!cardMode && !selected && brush==='eraser' && !$('rubberSize').closest('label').inert")
            wait_for("$('hatch').inert && getComputedStyle($('hatch')).opacity==='0'")
            js("$('brush-rect').click();true")
            # Hidden WebView2 windows may pause the compositor clock.
            js("window.finishHatch=()=>$('hatch').getAnimations().forEach(a=>a.finish());finishHatch();true")
            wait_for("!$('hatch').inert && getComputedStyle($('hatch')).opacity==='1'")
            assert js("+$('dashPitch').min===2.5 && +$('hatchPitch').min===1")
            js("$('brush-line').click();finishHatch();true")
            wait_for("$('hatch').inert && getComputedStyle($('hatch')).opacity==='0'")
            js("""$('brush-ellipse').click();$('hatch').click();$('dash').click();
                $('hatchPitch').closest('label').firstChild.click();
                commitStroke('ellipse',shapeLines({at:{x:20,y:70},brush:'ellipse'},{x:60,y:100}).map(cleanLine));true""")
            wait_for("!busy && pages[page].at(-1).hatch_pitch===3.5 && pages[page].at(-1).dashed")
            js("""select(pages[page].at(-1).id);
                $('hatchAngle').dispatchEvent(new WheelEvent('wheel',{deltaY:-1,bubbles:true}));true""")
            wait_for("!busy && selectedItem().hatch_angle===50")
            js("select(null);$('settingsBtn').click();true")
            wait_for("!!$('uiLanguage')")
            assert js("document.querySelectorAll('.settingsDialog .settingSection').length") == 4
            js("""window.autoSwitch=document.querySelector('.settingsDialog input[aria-label="Automatic fallback"]');
                autoSwitch.click();true""")
            wait_for("document.querySelector('.settingsDialog .dialogWarning.visible')?.textContent.includes('Automatic fallback is off')")
            assert js("describeControl(autoSwitch.closest('.switch'))[1].includes('manual selection')")
            assert js("describeControl($('fallbackLimit'))[1].includes('excluding the primary font')")
            js("autoSwitch.click();$('fallbackLimit').click();true")
            wait_for("$('fallbackLimitOptions')?.matches(':popover-open')")
            js("$('fallbackLimitOptions').children[4].click();$('uiLanguage').click();$('uiLanguage').click();$('uiLanguage').click();true")
            wait_for("$('uiLanguageOptions')?.matches(':popover-open') && !$('uiLanguageOptions').inert")
            js("""const field=$('uiLanguage');
                $('uiLanguageOptions').children[0].click();
                [...field.closest('dialog').querySelectorAll('button')].at(-1).click();true""")
            wait_for("$('files').textContent.trim()==='文件'")
            assert js("localeUI.translate('暂无可用的补充字体')==='No fallback font available'")
            js("$('settingsBtn').click();true")
            js("""window.limitZh=document.querySelector('.settingsDialog[open] #fallbackLimit');true""")
            assert js("describeControl(limitZh)[1].includes('不含主字体')")
            js("""const sw=document.querySelector('.settingsDialog[open] input[aria-label="自动补充缺字"]');
                sw.click();true""")
            wait_for("document.querySelector('.settingsDialog[open] .dialogWarning.visible')?.textContent.includes('已关闭自动补充')")
            js("limitZh.dispatchEvent(new PointerEvent('pointerover',{bubbles:true}));true")
            wait_for("$('actionTip')?.matches(':popover-open') && $('actionTip').textContent.includes('不含主字体')")
            # A hidden WebView can defer the native close event until its next animation frame.
            js("""const panel=limitZh.closest('dialog');panel.close();
                if(panel.contains($('actionTip')))panel.dispatchEvent(new Event('close'));true""")
            wait_for("$('actionTip')?.parentElement===root && $('actionTip').hidden")
            assert prefs["fallbackLimit"] == 5
            assert prefs["language"] == "zh-CN"
            js("startAnchor();setOrigin(12,20);$('originStep').click();true")
            wait_for("!!$('originStepOptions')?.querySelector('[aria-selected=true]')")
            js("$('originStepOptions').children[2].click();$('originConfirm').click();true")
            wait_for("step===.5 && $('originBtn').dataset.set==='true'")
            wait_for("pages[page].every(b=>b.kind || !!currentInk(b))")
            js("""window.saveLeft=$('save').getBoundingClientRect().left;
                for(let i=0;i<12;i++)setDrawing(!drawing);
                switchPreview();for(let i=0;i<12;i++)setPreviewLayer(!inkOnly);true""")
            wait_for("$('preview').textContent.trim()==='编辑' && $('save').getBoundingClientRect().left===saveLeft")
            assert js("$('modes').getBoundingClientRect().right <= $('originBtn').getBoundingClientRect().left")
            assert js("$('routeSnake').hidden")
            js("$('modes').lastChild.click();true")
            wait_for("!routeLayer.hidden && [...routeLayer.querySelectorAll('path')].every(p=>p.getTotalLength()>0)")
            assert js("!$('routeSnake').hidden && $('paperBtn').nextElementSibling===$('routeSnake')")
            js("""window.initialSnake=routeSerpentine();window.originalOptions=JSON.stringify(options);
                $('routeSnake').click();true""")
            wait_for("!routeLayer.hidden && routeSerpentine()!==initialSnake")
            assert js("$('routeSnake').getAttribute('aria-pressed')===String(!initialSnake)")
            assert js("JSON.stringify(options)===originalOptions")
            js("$('modes').firstChild.click();true")
            wait_for("routeLayer.hidden && !inkOnly && $('routeSnake').hidden")
            js("window.lastRoute=routeLayer.firstChild;setPreviewLayer('route');true")
            assert js("!routeLayer.hidden && routeLayer.firstChild===lastRoute")
            js("""switchPreview();
                window.saveGeometry=()=>['savePair','save','saveAs','preview'].map(id=>{
                  const r=$(id).getBoundingClientRect();return [r.x,r.width]
                });
                window.hoverSave=(id,event='pointerenter')=>{
                  $(id).dispatchEvent(new PointerEvent(event));
                  saveGeometry();
                  $('savePair').getAnimations({subtree:true}).forEach(a=>a.finish());
                  return saveGeometry()
                };true""")
            window.resize(1380, 880)
            wait_for("innerWidth>1050")
            initial = js("saveGeometry()")
            expanded = js("hoverSave('savePair')")
            icon_x = js("$('saveAs').querySelector('.ico').getBoundingClientRect().x")
            swapped = js("hoverSave('saveAs')")
            assert js("$('saveAs').querySelector('.ico').getBoundingClientRect().x") == icon_x
            assert js("""(()=>{const label=$('saveAs').querySelector('.txt');
                return label.offsetWidth>0 && (label.scrollWidth<=label.clientWidth &&
                    label.getBoundingClientRect().right<=$('saveAs').getBoundingClientRect().right-3)})()""")
            assert expanded[1] == initial[1] and expanded[3] == initial[3]
            assert expanded[0] == swapped[0] and swapped[3] == initial[3]
            assert swapped[2][1] == initial[1][1] and swapped[1][1] == expanded[2][1]
            assert js("hoverSave('save')") == expanded
            assert js("hoverSave('savePair','pointerleave')")[1] == initial[1]
            js("$('files').click();true")
            assert js("""[...document.querySelectorAll('dialog[open] .choice')].map(b=>b.dataset.action).join(',')
                      ==='导入 PDF,打开工程,新建工程,导出,清除所有笔迹,保存,另存为'""")
            assert js("settings.keys.save==='Ctrl+S' && settings.keys.saveAs==='Ctrl+Shift+S'")
            js("""window.oldData=serialize();window.oldOrigins=JSON.stringify(anchors);
                document.querySelector('dialog[open] [data-action="清除所有笔迹"]').click();true""")
            wait_for("pages.flat().length===0 && JSON.stringify(anchors)===oldOrigins")
            js("travel(true);true")
            assert js("serialize()===oldData")
            js("ctrlSave();true")
            wait_for("!busy && saved===serialize()")
            assert js("hoverSave('savePair')[0][1]===saveGeometry()[1][1]")
            js("hoverSave('savePair','pointerleave');openDocument('open');true")
            wait_for("!busy && $('savePair').classList.contains('named') && saved===serialize()")
            js("hoverSave('savePair');true")
            assert js("getComputedStyle($('saveAs')).visibility==='hidden'")
            js("hoverSave('savePair','pointerleave');$('files').click();true")
            js("""document.querySelector('dialog[open] [data-action="清除所有笔迹"]').click();true""")
            js("hoverSave('savePair');true")
            assert js("getComputedStyle($('saveAs')).visibility==='visible'")
            fail_save.append(True)
            js("window.beforeFailure=saved;ctrlSave();true")
            wait_for("!busy && saved===window.beforeFailure && saved!==serialize()")
            assert not fail_save
            js("travel(true);hoverSave('savePair','pointerleave');hoverSave('savePair');true")
            assert js("saved===serialize() && getComputedStyle($('saveAs')).visibility==='hidden'")
            js("paperDialog(true,null,[210,297]);$('applyPaper').click();true")
            wait_for("!busy && pages.length===1 && !pages[0].length && !$('savePair').classList.contains('named')")
            assert js("getComputedStyle($('saveAs')).visibility==='hidden'")
            js("""add(make('',12,12,70,40));typeSample('一');select(selected);
                batch({size:12,line:20});window.resizeSheet=(w,h)=>{
                  paperDialog();
                  const field=id=>document.querySelector('dialog[open] #'+id);
                  field('paperWidth').value=w;field('paperHeight').value=h;
                  field('paperWidth').dispatchEvent(new Event('input'));field('applyPaper').click()
                };resizeSheet(420,594);true""")
            wait_for("!busy && pw()===420 && $('size').value==='24' && $('line').value==='40'")
            js("resizeSheet(215.9,279.4);true")
            wait_for("!busy && pw()===215.9 && paperBox(0)[0]>8")
            js("window.letterBox=paperBox(0).join();settings.fitInk=false;resizeSheet(297,210);true")
            wait_for("!busy && pw()===297 && !frames[1] && paperBox(0).join()==='0,0,297,210'")
            js("travel(true);settings.fitInk=true;true")
            assert js("paperBox(0).join()===letterBox && pw()===215.9")
            js("travel(true);true")
            wait_for("!busy && pw()===420 && $('size').value==='24'")
            js("$('sizeUp').click();true")
            assert js("selectedItem().size===24.5")
            js("batch({size:6});resizeSheet(105,148.5);true")
            wait_for("!busy && pw()===105 && $('size').value==='1.5'")
            js("$('sizeDown').click();true")
            assert js("selectedItem().size===1")
            js("""batch({text:'一二三十一二三十',size:3,line:7,random:false,font:0,
                simulation:{correct:true,rate:100,pair:100,seed:84,strength:50,draft_version:1}});
                selectedItem().locked=true;paint();sync();true""")
            wait_for("!!currentInk(selectedItem())?.path")
            js("window.oldDraft=currentInk(selectedItem()).path;toggleLock();true")
            assert js("!selectedItem().locked && selectedItem().simulation.draft_version===3")
            js("travel(true);true")
            wait_for("selectedItem().locked && currentInk(selectedItem())?.path===oldDraft")
            js("travel(false);batch(b=>({simulation:{...b.simulation,strength:65}}));true")
            wait_for("!!currentInk(selectedItem())?.path && currentInk(selectedItem()).path!==oldDraft")
            js("window.editedDraft=currentInk(selectedItem()).path;toggleLock();true")
            wait_for("selectedItem().locked && currentInk(selectedItem())?.path===editedDraft")
            existing = folder / "relocked.pdf"
            existing.write_bytes(b"existing PDF")
            session.pick = lambda ext, name=None: folder / ("relocked." + ext)
            js("ctrlSave();true")
            wait_for("!busy && saved===serialize()")
            js("openDocument('open');true")
            wait_for("!busy && pages[0][0]?.locked && currentInk(pages[0][0])?.path===editedDraft")
            assert existing.read_bytes() == b"existing PDF"
            assert (folder / "relocked.source.pdf").is_file()
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()

    webview.start(check, gui="edgechromium", storage_path=str(folder / "profile"))
    if errors:
        raise errors[0]


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        exercise(Path(tmp))
    print("Page and language checks passed")
