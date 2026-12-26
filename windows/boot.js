/* ZOCKO's offline adapter for Boxedwine 26R2 ST-JIT. SPDX-License-Identifier: GPL-2.0-or-later */
(() => {
 'use strict';
 const cfg = window.ZWIN;
 const frame = document.getElementById('zwin') || document.body.appendChild(document.createElement('div'));
 frame.id = 'zwin';
 frame.innerHTML = `
   <div id="loading" role="status"><span id="spinner"></span><span id="status">Windows wird geladen …</span><progress id="progress"></progress></div>
   <div id="console" hidden><textarea id="output"></textarea></div>
   <div id="app">
     <div id="controls" hidden>
       <button id="startbtn"></button><button id="downloadbtn"></button><button id="savejitbtn"></button>
       <select id="cdromdisc"></select><button id="cdromejectbtn"></button><input id="pointerLock" type="checkbox">
       <input id="showConsole" type="checkbox">
     </div>
     <div id="dropzone"><div class="emscripten_border">
       <canvas class="emscripten" id="canvas" tabindex="0"></canvas>
       <canvas class="emscripten boxedwine-webgl-canvas" id="boxedwine-webgl-canvas-0"></canvas>
     </div></div>
   </div>`;
 const link = document.createElement('link');
 link.rel = 'stylesheet'; link.href = 'boxedwine.css';
 document.head.appendChild(link);
 const style = document.createElement('style');
 style.textContent = `
 #zwin{font:500 14px/1.35 sans-serif;display:flex;flex-flow:column;flex:1;min-height:0;background:#080e18;color:#eee}
 #zwin #loading{background:#1b2636;color:#e3fa89;text-align:center;padding:8px;overflow-wrap:anywhere}
 #zwin #loading:not([hidden])::before{display:inline-block;content:"";width:.7em;height:.7em;margin-right:.65em;border-radius:50%;background:#c9eb47}
 #zwin #loading[hidden],#zwin [hidden]{display:none!important}
 #zwin #progress{accent-color:#dfff54;margin:0 10px}
 #zwin #dropzone{padding:0;touch-action:none;user-select:none}
 #zwin #canvas{outline:none;touch-action:none}
 `;
 document.head.appendChild(style);
 const canvas = document.getElementById('canvas'), loading = document.getElementById('loading');
 const message = text => {
   loading.hidden = !text;
   document.getElementById('status').textContent = text;
   document.getElementById('progress').hidden = true;
 };
 const state = window.ZWinEngine = {
   status:'loading', ready:false, flushState:'idle', eraseState:'idle',
   key(code,down){
     if(state.status!=='running' || typeof code!=='string')return false;
     const keys = {Escape:27,Tab:9,Backspace:8,Enter:13,Space:32,ShiftLeft:16,ShiftRight:16,
                   ControlLeft:17,ControlRight:17,AltLeft:18,AltRight:18,Delete:46,Insert:45,
                   PageUp:33,PageDown:34,End:35,Home:36,ArrowLeft:37,ArrowUp:38,ArrowRight:39,ArrowDown:40};
     let keyCode = Object.hasOwn(keys,code)?keys[code]:0;
     let key = code==='Space'?' ':code;
     if(/^(Key[A-Z]|Digit[0-9])$/.test(code)){
       key=code.slice(-1).toLowerCase();
       keyCode=key.toUpperCase().charCodeAt(0);
     } else if(/^F([1-9]|1[0-2])$/.test(code)) keyCode=111+Number(code.slice(1));
     if(!keyCode)return false;
     canvas.dispatchEvent(new KeyboardEvent(down?'keydown':'keyup',{
       code,key,keyCode,which:keyCode,bubbles:true,cancelable:true
     }));
     return true;
   },
   // Deletion runs on a separate page, with no active Wine processes.
   erase(){
     if(!cfg || cfg.erase!==true || state.ready || state.eraseState!=='idle')return;
     state.eraseState='pending';
     message('Lokale Installation und Spielstände werden entfernt …');
     const remove = name=>new Promise((resolve,reject)=>{
       const request=indexedDB.deleteDatabase(name);
       request.onsuccess=resolve;
       request.onerror=request.onblocked=reject;
     });
     Promise.all(['/root/key/'+cfg.id, '/d_drive/key/'+cfg.id, 'boxedwine-wasm-jit'].map(remove))
       .then(()=>{state.eraseState='ok';message('Lokale Daten entfernt.')})
       .catch(()=>{state.eraseState='error';message('Lokale Daten konnten nicht entfernt werden.')});
   },
   flush(){
     if(state.flushState==='pending')return;
     if(!state.ready){ state.flushState='ok'; return }
     state.flushState='pending';
     try {
       FS.syncfs(false, error => { state.flushState=error?'error':'ok' });
     } catch { state.flushState='error' }
   },
   installed(){
     if(!state.ready)return [];
     const drive = ROOT + '/home/username/.wine/drive_c', out = [];
     let budget = 12000;
     function walk(folder, depth) {
       if(depth>12 || budget<1 || out.length>=160)return;
       const path = drive + folder;
       let files;
       try { files=FS.readdir(path) } catch { return }
       for(const entry of files){
         if(--budget<1 || out.length>=160)break;
         if(entry==='.' || entry==='..' || (depth===0 && /^(windows|files|system volume information)$/i.test(entry)))continue;
         const next = folder + '/' + entry;
         if(next.length>500 || /[\x00-\x1f<>:"\\|?*]/.test(next))continue;
         try {
           const stat = FS.lstat(drive+next);
           if(FS.isDir(stat.mode))walk(next,depth+1);
           else if(FS.isFile(stat.mode) && /\.exe$/i.test(entry))out.push('C:'+next);
         } catch { /* game can change its files during enumeration */ }
       }
     }
     walk('',0);
     return out.sort();
   }
 };
 const fail = () => {
   state.status='error';
   message('Windows konnte nicht gestartet werden. Prüfe Spieldateien, Speicher und WebView.');
 };
 const load = src => new Promise((ok,bad) => {
   const js = document.createElement('script');
   js.src=src;js.onload=ok;js.onerror=bad;document.head.appendChild(js);
 });
 function installInput(){
   // Boxedwine expects mouse coordinates in viewport space, transformed by
   // its own canvas scaler. Wait for movement to distinguish a drag from
   // a two-finger right click. Avoid the browser's duplicate synthetic click.
   let touch=null;
   function mouse(type,button,point){
     canvas.dispatchEvent(new MouseEvent(type,{
       clientX:point.x,clientY:point.y,button,buttons:type==='mouseup'?0:button===2?2:1,
       bubbles:true,cancelable:true,view:window
     }));
   }
   function stopTouch(){
     if(touch?.drag)mouse('mouseup',0,touch.last);
     touch=null;
   }
   function onTouch(event){
     if(event.target!==canvas || state.status!=='running')return;
     event.preventDefault();
     event.stopImmediatePropagation();
     if(event.type==='touchcancel'){stopTouch();return}
     const finger=event.changedTouches[0];
     const here={x:finger.clientX,y:finger.clientY};
     if(event.type==='touchstart'){
       if(!touch)touch={id:finger.identifier,start:here,last:here};
       if(event.touches.length>1 && !touch.drag)touch.right=true;
       return;
     }
     if(!touch)return;
     if(event.type==='touchend'){
       if(event.touches.length)return;
       if(!touch.drag){
         const button=touch.right?2:0;
         mouse('mousemove',button,touch.start);
         mouse('mousedown',button,touch.start);
         mouse('mouseup',button,touch.start);
       }
       stopTouch();
       return;
     }
     if(touch.right || finger.identifier!==touch.id)return;
     if(!touch.drag && Math.hypot(here.x-touch.start.x,here.y-touch.start.y)>5){
       touch.drag=true;
       mouse('mousedown',0,touch.start);
     }
     if(touch.drag)mouse('mousemove',0,here);
     touch.last=here;
   }
   for(const name of ['touchstart','touchend','touchmove','touchcancel'])
     window.addEventListener(name,onTouch,{capture:true,passive:false});
   let held=new Set();
   function update(next){
     for(const code of held)if(!next.has(code))state.key(code,false);
     for(const code of next)if(!held.has(code))state.key(code,true);
     held=next;
   }
   window.addEventListener('blur',()=>{stopTouch();update(new Set())});
   // Only the standard gamepad layout has unambiguous D-pad/A/B indices.
   if(navigator.getGamepads && cfg.pad!==false){
     const poll=setInterval(()=>{
       if(state.status==='exited' || state.status==='error'){clearInterval(poll);return}
       if(state.status!=='running' || document.hidden || !document.hasFocus())return;
       const next=new Set();
       let pads;
       try {pads=navigator.getGamepads()} catch {clearInterval(poll);return}
       for(const pad of pads){
         if(!pad || pad.mapping!=='standard')continue;
         const b=i=>pad.buttons[i]?.pressed;
         if(b(0)||b(9))next.add('Enter');
         if(b(1)||b(8))next.add('Escape');
         if(b(2))next.add('Space');
         if(b(3))next.add('Tab');
         if(b(12)||pad.axes[1]<-.55)next.add('ArrowUp');
         if(b(13)||pad.axes[1]>.55)next.add('ArrowDown');
         if(b(14)||pad.axes[0]<-.55)next.add('ArrowLeft');
         if(b(15)||pad.axes[0]>.55)next.add('ArrowRight');
       }
       update(next);
     },25);
   }
 }
 function parameters(){
   const opts = {root:'wine.zip',app:'package.zip',auto:'true',storage:'idb',storageKey:cfg.id,
                 'wine-override':'nomono',resolution:cfg.width+'x'+cfg.height,network:'off'};
   const path = cfg.exe.replace(/\\/g,'/');
   if(path){
     const isInstalled=/^c:\//i.test(path);
     const parts=(isInstalled?path.slice(3):path).split('/');
     if(path.length>510 || !/\.exe$/i.test(path) || parts.some(p=>!p||p==='..'||p==='.'||/[\x00-\x1f<>:"|?*]/.test(p)))throw Error();
     opts.p=parts.pop();
     opts.w=(isInstalled?'c:/':'c:/files/')+parts.join('/');
   } else opts.desktop='true';
   return Object.entries(opts).map(([k,v])=>k+'='+encodeURIComponent(v)).join('&');
 }
 async function start(){
   if(!cfg || !/^[0-9a-f]{32}$/.test(cfg.id))throw Error();
   if(cfg.erase===true){state.erase();return}
   if(typeof cfg.exe!=='string' || typeof indexedDB==='undefined' || typeof WebAssembly==='undefined' ||
      ![cfg.width,cfg.height].every(n=>Number.isInteger(n)&&n>=200&&n<=1920))throw Error();
   const query = parameters();
   installInput();
   canvas.addEventListener('contextmenu',e=>e.preventDefault());
   for(const event of ['dragover','drop'])document.addEventListener(event,e=>{e.preventDefault();e.stopImmediatePropagation()},true);
   await load('fsfs.js');
   await load('boxedwine-shell.js');
   Config.urlParams=query;
   Config.showSaveJITCache=false;
   // No cache archive is supplied by the user. Never load code from an app ZIP as WASM.
   window.fetchServerJitCache=done=>done();
   // Keep diagnostic output and guest filenames out of the DOM.
   Module.print=text=>{
     if(state.status==='running' && String(text).trim()==='Showing Window'){
       state.visible=true;
       message('');
     }
   };
   Module.printErr=()=>{};
   Module.setStatus = text => {
     if(text && /exception|failed|unable/i.test(text)){fail();return}
     if(state.status==='loading')message('Windows wird geladen …');
   };
   const init = Module.onRuntimeInitialized;
   Module.onRuntimeInitialized = function(){
     init.call(this);
     state.ready=true;
     state.status='running';
     message('Wine startet lokal. Das kann eine Weile dauern …');
     canvas.focus();
   };
   Module.onAbort=fail;
   Module.onExit=code=>{
     state.status=code?'error':'exited';
     state.flush();
     message(code?'Das Programm wurde mit einem Fehler beendet.':'Programm beendet.');
   };
   await load('boxedwine.js');
   setTimeout(()=>{if(state.status==='loading')fail()},120000);
 }
 start().catch(fail);
})();
