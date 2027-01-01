# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""R0 WebView2 probe. Run from the repository under test, with a new output directory."""
import time
START = time.perf_counter()
import argparse
import json
import os
import sys
import traceback
from pathlib import Path


def check(value, key):
    if not value:
        raise AssertionError(key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sample", type=Path, default=Path("docs/samples/B5.plx"))
    parser.add_argument("--runs", type=int, default=0)
    parser.add_argument("--memory-batches", type=int, default=0, help="batches of 10 B5 opens")
    parser.add_argument("--tour", action="store_true")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--start", type=float, default=START, help="parent perf_counter before spawning")
    args = parser.parse_args()
    if not args.show:
        parser.error("Run with --show on an unobstructed desktop for frame measurements")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    sample = args.sample.resolve(strict=True)
    for name in ["LOCALAPPDATA", "APPDATA", "TEMP"]:
        (out/name).mkdir()
        os.environ[name] = str(out/name)
    os.environ["TMP"] = os.environ["TEMP"]
    sys.path.insert(0, str(Path.cwd()))
    from paperink import desktop
    check(desktop.theme_path().is_relative_to(out), "preferences not isolated")
    if not args.tour:
        desktop.write_preferences("settings", {"guided": True})
    results = dict(tour=args.tour, visible=args.show, memory={}, private={}, timings={}, blocks=[])
    error = []

    def run(window, session):
        js = window.evaluate_js

        def wait(expr, timeout=40):
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                if js(expr):
                    return
                time.sleep(.006)
            raise TimeoutError(expr)

        def ui(action):
            values = []
            window.native.Invoke(Action(lambda: values.append(action(window.native.webview.CoreWebView2))))
            return values[0]

        def screenshot(key):
            if not args.capture:
                return
            time.sleep(.35)
            stream = MemoryStream()
            task = ui(lambda c: c.CapturePreviewAsync(Format.Png, stream))
            check(task.Wait(7000), "capture timeout")
            data = bytes(stream.ToArray())
            stream.Dispose()
            check(len(data) > 10000, ("empty capture", key, len(data)))
            (out/(key+".png")).write_bytes(data)

        def memory(key):
            ids = ui(lambda c: [int(p.ProcessId) for p in c.Environment.GetProcessInfos()])
            values, private = [], []
            for pid in [os.getpid(), *sorted(set(ids)-{os.getpid()})]:
                process = Process.GetProcessById(pid)
                values.append(int(process.WorkingSet64))
                private.append(int(process.PrivateMemorySize64))
                process.Dispose()
            results["memory"][key] = values
            results["private"][key] = private

        def bench(script, key):
            js("""window.r0done=null; (async()=>{""" + script + """
            })().then(v=>window.r0done={value:v},e=>window.r0done={error:String(e)+' '+e.stack});true""")
            wait("!!window.r0done", 180)
            data = js("window.r0done")
            check("value" in data, (key, data))
            results["timings"][key] = data["value"]
            print(key, str(data["value"])[:130], flush=True)

        try:
            check(window.events.loaded.wait(25), "load timeout")
            wait("!!source && !busy && mode==='edit' && !!$('font')" + (" && !!$('tour')" if args.tour else ""))
            results["start_ms"] = (time.perf_counter()-args.start)*1000
            results["modules"] = sorted(k for k in sys.modules if "." not in k or k.startswith("paperink."))
            results["state"] = js("[innerWidth,innerHeight,devicePixelRatio,document.visibilityState,settings]")
            print("start", results["start_ms"], results["state"][:4], flush=True)
            from System import Action
            from System.Diagnostics import Process
            from System.IO import MemoryStream
            from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
            results["webview"] = ui(lambda c: c.Environment.BrowserVersionString)
            initial_fonts = js("fonts.length")
            memory("blank")
            if args.tour:
                screenshot("tour")
                js("$('tour').querySelector('button').click();true")
                wait("!$('tour')?.open", 6)
            screenshot("blank")
            session.pick = lambda extension, *_: sample if extension == "plx" else None
            original = session.execute

            def instrument(op, state):
                if op not in {"open", "import", "layout", "render", "pathPreview", "fontVariants", "fontSample"}:
                    raise RuntimeError("Probe only permits read-only session requests")
                if op == "layout":
                    results["blocks"].append(len(state["blocks"]))
                return original(op, state)

            session.execute = instrument
            js("""window.r0settled=()=>view.dataset.wait==='false'&&!busy&&!computing&&!layoutTimer&&!waiting.size&&
              pages[page].every(b=>!b.text||currentInk(b)?.path);
              window.r0delay=ms=>new Promise(r=>setTimeout(r,ms));
              window.r0frame=()=>new Promise(r=>requestAnimationFrame(()=>r(performance.now())));
              window.r0wait=async()=>{let end=performance.now()+20000;
                while(!r0settled()){if(performance.now()>end)throw Error('layout timeout');await r0delay(4)}};
              window.r0open=async()=>{
                const t=performance.now();await openDocument('open');
                const ink=performance.now()-t,n=inkLayer.querySelectorAll('svg g[transform] path[d]:not([d=""])').length;
                if(n!==50||pages[0].length!==50)throw Error('unexpected B5 '+n);
                const frame=document.hidden?null:await r0frame()-t;
                await r0wait();return [ink,frame,performance.now()-t,n]};
              true""")
            bench("return await r0open()", "open")
            results["font_counts"] = [initial_fonts, js("fonts.length")]
            memory("b5")
            screenshot("b5")
            if args.memory_batches:
                for i in range(1, args.memory_batches+1):
                    key = "batch"+str(i)
                    bench("""const times=[];for(let n=0;n<10;n++)times.push(await r0open());
                           return times""", key)
                    memory(key)
                for n in (5, 15):
                    time.sleep(5 if n==5 else 10)
                    memory("idle"+str(n))
            if args.capture:
                js("$('export').click();true")
                wait("document.querySelectorAll('dialog[open].exportDialog .exportPage').length===1")
                screenshot("export")
                js("document.querySelector('dialog[open].exportDialog').close();true")
                wait("!document.querySelector('dialog[open]')")
            if not args.runs:
                return
            check(args.runs >= 10, "need 10 cycles for the undo probe")
            js("window.r0n="+str(args.runs)+";true")
            bench("""let times=[];for(let i=0;i<r0n;i++)times.push(await r0open());return times""", "reopen")
            memory("reopened")
            js("""select(pages[0].find(b=>b.random&&!b.locked&&!b.kind).id);
                  window.r0text=v=>changeText(selectedItem(),{value:v,selectionEnd:v.length});
                  window.r0base=selectedItem().text.slice(0,-1);
                  r0text(r0base+'一');r0text(r0base+'二');true""")
            wait("r0settled()")
            check(js("undo.length===1"), "typing not grouped")
            time.sleep(.76)
            js("r0text(r0base+'三');true")
            wait("r0settled()")
            check(js("undo.length===2"), "typing still grouped")
            results["history"] = js("[undo.length,selectedItem().id,$('inkPower')?.value]")
            for key, act in [
                ("text", "r0text(r0base+(i%2?'一':'二'));"),
                ("slider", """const p=$('inkPower');p.value=30+i%50;p.dispatchEvent(new Event('input'));"""),
                ("drag", """const b=selectedItem(),r=sheet.getBoundingClientRect();
                    const x=r.left+(b.x+1)*r.width/pw(),y=r.top+(b.y+1)*r.height/ph();
                    const send=(el,type,dx)=>el.dispatchEvent(new PointerEvent(type,
                        {bubbles:true,pointerId:1,clientX:x+dx,clientY:y}));
                    const old=b.x;
                    send(sheet.querySelector('.hit[data-id="'+b.id+'"]'),'pointerdown',0);
                    send(view,'pointermove',i%2?6:-6);""")
            ]:
                count = len(results["blocks"])
                finish = """send(view,'pointerup',i%2?6:-6);if(old===b.x)throw Error('no movement');""" if key=="drag" else ""
                bench("""let times=[];
                    for(let i=0;i<=r0n;i++){const t=performance.now();""" + act + """
                    const frame=document.hidden?null:await r0frame()-t;""" + finish + """
                    const released=performance.now();await r0wait();const end=performance.now();
                    times.push([frame,end-t,end-released])}return times.slice(1)""", key)
                results[key+"_blocks"] = results["blocks"][count:]
            bench("""for(let i=0;i<10;i++){travel(true);await r0wait()}return [undo.length,redo.length]""", "undo")
            memory("undo")
            bench("return await r0open()", "restored")
            js("switchPreview();setPreviewLayer('route');true")
            wait("mode==='preview'&&!routeLayer.hidden")
            screenshot("route")
            for key in ["route", "dense"]:
                if key == "dense":
                    js("""pages[0]=Array.from({length:1000},(_,i)=>({id:1001+i,kind:'pen',
                       x:5+(i%10)*15,y:5+Math.floor(i/10)*2,w:9.9,h:1,locked:false,dashed:false,
                       paths:[Array.from({length:100},(_,k)=>[k/10,k%2])]}));true""")
                bench("""let fresh=[],cached=[],d;
                   for(let i=0;i<=r0n;i++){
                     routeCache.clear();let t=performance.now();await showRoute(true);
                     fresh.push(performance.now()-t);
                     const path=()=>routeLayer.querySelectorAll('path')[1].getAttribute('d');
                     if(routeLayer.hidden||(d&&d!==path()))throw Error('new route');
                     d=path();const node=routeLayer.firstChild;
                     t=performance.now();await showRoute(true);cached.push(performance.now()-t);
                     if(routeLayer.hidden||d!==path()||node!==routeLayer.firstChild)throw Error('cache');
                   }return {strokes:d.split('M').length-1,points:d.split(',').length-1,
                            fresh:fresh.slice(1),cached:cached.slice(1)}""", key)
                v = results["timings"][key]
                check([v["strokes"], v["points"]] == ([2577,17459] if key=="route" else [1000,100000]), key)
                memory(key)
            bench("return await r0open()", "final")
            time.sleep(1)
            memory("settled")
            import pymupdf
            pdf = out/"flip.pdf"
            with pymupdf.open() as doc:
                for i in range(2):
                    doc.new_page().insert_text((60, 80), str(i+1))
                doc.save(pdf)
            session.pick = lambda extension, *_: pdf if extension == "pdf" else None
            bench("""await openDocument('import');await r0wait();
                if(pages.length!==2)throw Error('PDF import');
                let times=[];
                for(let i=1;i<=r0n+2;i++){
                    select(null);add(make('',12,15,55,16));
                    const t=performance.now();await go(i%2);await r0wait();
                    if(page!==i%2||selected!==null||more.length||pages.flat().length||pendingBox)
                        throw Error('selection or pending box survived');
                    times.push(performance.now()-t)
                }return times.slice(2)""","pages")
            memory("pages")
            time.sleep(10)
            memory("idle")
        except Exception:
            error.append(traceback.format_exc())
            print(error[-1], flush=True)
        finally:
            window.confirm_close = False
            window.destroy()

    desktop.launch(Path.cwd(), on_start=run, hidden=not args.show)
    (out/"ui.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
    check(not error and "open" in results["timings"], "\n".join(error))


if __name__ == "__main__":
    main()
