// OS-only menu. Settings stay in a single list so every action remains directly
// reachable by touch, gamepad and keyboard, including while an update is active.
// On X11 an external fullscreen game can cover a still-visible launcher.
function osFocused(){return !document.hidden&&document.hasFocus()}

// Only passive launcher work belongs here. Pairing, transfers, session control
// and the HDMI rollback must continue independently of the visible menu.
const osMenuPoll=(()=>{
 const jobs=new Set();
 function sync(){
   const active=osFocused();
   pausePreviews(!active);
   for(const schedule of jobs)schedule(active,0);
 }
 window.addEventListener('blur',sync);
 window.addEventListener('focus',sync);
 document.addEventListener('visibilitychange',sync);
 sync();
 return (poll,delay,initial=delay,root)=>{
   let timer=null,busy=false;
   function schedule(active,wait=delay){
     if(root&&!root.isConnected){jobs.delete(schedule);active=false}
     if(!active){clearTimeout(timer);timer=null}
     else if(!busy&&timer===null)timer=setTimeout(run,wait);
   }
   async function run(){
     timer=null;
     busy=true;
     try{if(osFocused()&&(!root||root.isConnected))await poll()}
     finally{busy=false;schedule(osFocused())}
   }
   jobs.add(schedule);
   schedule(osFocused(),initial);
 };
})();

const osSystem=(()=>{
 const sections=[['gear','Konsole'],['pad','Spiele'],['tune','Geräte'],['info','Hilfe']];
 let scroll=0,lastTest;
 function view(row){
   const version='0.12.27';
   const device=hub.profile(),pc=device.arch==='x86_64';
   const groups=[
     row('os:ota-status','refresh','Softwareupdate','Online oder vom USB-Stick aktualisieren')+
     row('os:hardware','proton','Grafik & Leistung','Bildausgabe, Auslastung und 720p-Test')+
     row('os:boost','tune',pc?'LAN &amp; WLAN':'Spiele-Boost','LAN, WLAN und Internetgeschwindigkeit')+
     row('os:ota-storage','cart','Speicherplatz','Freien Platz prüfen und erweitern')+
     row('os:roms','pad','Spiele übertragen','Vom PC, USB-Stick oder ROMs-Ordner')+
     row('os:wifi','wifi','Netzwerk','LAN-Vorrang und WLAN-Reserve')+
     row('os:downloads','download','Downloads','Fortschritt und neue Spiele'),
     row('session:show','play','Laufendes Spiel','Weiterspielen oder beenden')+
     row('quality:open','tune','Gameplay','FPS-Anzeige und Leistungsprofile')+
     row('games:home','pad','Lokal spielen','Spiele installieren, PortMaster und Windows')+
     (pc?row('deck:status','steam','Steam und Proton',hub.native(get('app_steam'))?'Steam starten und aktualisieren':'PC-Spiele auf diesem Gerät einrichten'):row('games:arm','steam','Steam für ARM64','Steam auf dem Pi einrichten oder starten'))+
     row('os:consoles','pad','PlayStation und Xbox','Lokal spielen, Store und Remote Play')+
     row('os:cores-status','pad','Retro-Konsolen','Unterstützte Systeme prüfen und ergänzen')+
     row('refresh','refresh','Bibliothek neu laden','Apps und Spiele erneut suchen')+
     row('games:more','tune','Weitere Optionen','Spielprofile, Steam-Konto und Spielprüfung'+(pc?'':' · Android und Proton')),
     row('os:bt','pad','Controller &amp; Bluetooth','Gamepad, Tastatur und Maus verbinden')+
     row('mapping','tune','Tasten belegen','Steuerung für dein Gerät anpassen')+
     row('test','pad','Controller testen','Sticks, Trigger und Tasten prüfen')+
     row('os:audio','tune','Tonausgabe','HDMI, Lautstärke und Testton')+
     row('os:intro','play','Startlogo &amp; Ton','Animation und Ton beim Einschalten')+
     row('device','globe','Gerätetest','Display, Video und Netzwerk'),
     row('os:diagnostics','info','Systemdiagnose','Controller, Browserleiste und Arbeitsspeicher')+
     row('help','pad','Hilfe & Bedienung','Touch, Gamepad und Tastatur')+
     row('console','home','Zurück zu ZOCKO','Controller-Tastatur und Fensterwechsel')+
     row('about','info','Über ZOCKO','Version und Lizenzen')+
     row('reset','star','Favoriten & Verlauf','Gespeicherte Einträge löschen')
   ];
   return '<div class="section os-title"><h2>System</h2><span>'+esc(device.model||'ZOCKO')+' · ZOCKO OS '+esc(version)+'</span></div>'+
     '<div id="os-system"><div class="os-index" role="group" aria-label="Systembereiche">'+
     sections.map(([icon,name],i)=>btn('os:section:'+i,ico(icon)+name,'os-category')).join('')+
     btn('leave',ico('exit')+'Energie','os-energy')+'</div><div class="os-options">'+
     groups.map((group,i)=>'<section data-section="'+i+'"><h3>'+sections[i][1]+'</h3>'+group+'</section>').join('')+
     '</div></div>';
 }
 function sync(keep){
   const list=$('.os-options');
   if(!list)return;
   const buttons=[...stage.querySelectorAll('.os-category')],groups=[...list.children];
   function update(){
     scroll=list.scrollTop;
     const top=list.getBoundingClientRect().top+list.clientHeight*.2;
     const active=scroll+list.clientHeight>=list.scrollHeight-1?groups.length-1:
       groups.reduce((index,g,i)=>g.getBoundingClientRect().top<=top?i:index,0);
     buttons.forEach((b,i)=>b.setAttribute('aria-current',String(i===active)));
   }
   list.addEventListener('scroll',update,{passive:true});
   list.scrollTop=keep?scroll:0;
   update();
 }
 function jump(index){
   const list=$('.os-options'), group=list?.children[Number(index)];
   if(!group)return;
   list.scrollTop+=group.getBoundingClientRect().top-list.getBoundingClientRect().top;
   choose(group.querySelector('.row'),false);
 }
 function move(key){
   if(!modal.hidden||!selection?.closest('#os-system'))return false;
   const row=selection.closest('[data-section]'), vertical=['up','down'].includes(key);
   const compact=matchMedia('(max-aspect-ratio:1/1)').matches;
   if(row&&key==='left'){
     choose(stage.querySelectorAll('.os-category')[Number(row.dataset.section)]);
   }else if(!row&&selection.matches('.os-category')&&key===(compact?'down':'right')){
     jump(selection.dataset.action.split(':')[2]);
   }else if(row?vertical:compact!==vertical){
     const choices=[...stage.querySelectorAll(row?'.os-options .row':'.os-index button')];
     const next=choices.indexOf(selection)+(['up','left'].includes(key)?-1:1);
     if(next<0&&key==='up')choose(compact?$('.os-category'):$('#tabs .active'));
     else choose(choices[next]);
   }else return false;
   return true;
 }

 const number=(n,unit)=>Number.isFinite(n)?Math.round(n)+unit:'–';
 const memory=m=>Number.isFinite(m)?(m/1024).toLocaleString('de-DE',{maximumFractionDigits:1})+' GiB':'–';
 function stats(root,s){
   const cpu=root.querySelector('.os-load'),ram=root.querySelector('.os-ram');
   const used=Number.isFinite(s.ramAvailable)&&s.ramTotal>0?Math.max(0,s.ramTotal-s.ramAvailable):null;
   root.querySelector('.os-cpu').textContent=number(s.cpuLoad,' %');
   root.querySelector('.os-temp').textContent=number(s.cpuTemp,' °C');
   root.querySelector('.os-used').textContent=used==null?'–':memory(used)+' / '+memory(s.ramTotal);
   root.querySelector('.os-available').textContent=used==null?'':memory(s.ramAvailable)+' verfügbar';
   cpu.hidden=!Number.isFinite(s.cpuLoad);cpu.value=s.cpuLoad||0;
   ram.hidden=used==null;ram.value=used==null?0:used/s.ramTotal*100;
 }
 function watch(root){
   osMenuPoll(async()=>{
     let next;
     try{next=await hostAPI('os',{action:'performance'})}catch{}
     if(!root.isConnected||!osFocused())return;
     stats(root,next?.ok?next:{});
     root.querySelector('.os-live').textContent=next?.ok?'Live':'Messung unterbrochen';
   },2000,1200,root);
 }
 // The launch check already knows the game and emulator inventory.
 // Resolve graphics independently without replacing an open game dialog.
 let pendingGPU;
 window.zockoGameGPU=async()=>{
   const line=$('#game-gpu');
   if(!line)return;
   line.textContent='Grafik wird geprüft …';
   line.hidden=false;
   let info;
   try{
     pendingGPU??=hostAPI('os',{action:'hardware'}).finally(()=>{pendingGPU=null});
     info=await pendingGPU;
   }catch{}
   if(!line.isConnected)return;
   if(!info?.ok){line.textContent='Grafik nicht ermittelt';return}
   const gl=info.accelerated===false?'Softwaregrafik erkannt':info.accelerated===true?'OpenGL beschleunigt':'OpenGL unbestätigt';
   const vk=info.vulkan?'Vulkan '+(info.vulkanVersion||'')+' · '+info.vulkan:'Vulkan unbestätigt';
   line.textContent=gl+' · '+vk;
 };
 function hardware(){
   osRequest({action:'hardware',display:'current'},'Grafik & Leistung','Bildausgabe und Grafiktreiber werden geprüft …',data=>{
     const accel=data.accelerated===true?'Hardware aktiv':data.accelerated===false?'Softwaremodus':'Unbestätigt';
     const item=(name,value)=>'<div><dt>'+esc(name)+'</dt><dd>'+esc(value||'Unbekannt')+'</dd></div>';
     const cpu=[data.cpuModel,data.cores?data.cores+' Threads':'',data.arch].filter(Boolean).join(' · ');
     const display=data.display;
     const output=display?display.width+' × '+display.height+(display.hz?' · '+number(display.hz,' Hz'):''):'Nicht ermittelt';
     const lowRefresh=display?.hz>0&&display.hz<=30;
     const pi5=data.model?.startsWith('Raspberry Pi 5');
     const vk=data.vulkan?['Vulkan',data.vulkanVersion].filter(Boolean).join(' '):'Vulkan';
     const driver=[data.vulkan,data.vulkanDriver].filter(Boolean).join(' · ');
     const screen='<div id="os-hardware"><div class="os-board"><b>'+esc(data.model||hub.profile().model||'ZOCKO')+'</b>'+
       '<span class="os-live">Live</span></div><div class="os-meters">'+
       '<div>CPU<strong class="os-cpu"></strong><progress class="os-load" max="100"></progress></div>'+
       '<div>RAM belegt<strong class="os-used"></strong><progress class="os-ram" max="100"></progress><span class="os-available"></span></div>'+
       '<div>CPU-Temperatur<strong class="os-temp"></strong></div></div>'+
       '<dl>'+item('Bildausgabe',output)+item('Prozessor',cpu)+item('OpenGL · '+accel,data.renderer)+item(vk,driver||'Keine Hardware bestätigt')+
       (pi5?item('Grafikspeicher','V3D nutzt den RAM nach Bedarf.'):'')+'</dl>'+
       (lowRefresh?'<p>Für flüssigere Bewegungen 60 Hz wählen, falls verfügbar.</p>':'')+
       (data.accelerated===false?'<p>OpenGL nutzt den Prozessor. 3D-Spiele können deutlich langsamer laufen.</p>':'')+
       (lastTest?'<p>Letzter 720p-Test · '+esc(lastTest)+'</p>':'')+'</div>';
     dialog('Grafik & Leistung','',[['os:benchmark','720p-Test'],pi5?['os:hdmi-status','HDMI']:['quality:open','Gameplay'],['dismiss','Zurück']],screen);
     const root=$('#os-hardware');
     // Keep the three controls on one line even on a narrow portrait display.
     for(const button of root.parentElement.querySelectorAll('.actions button'))button.style.paddingInline='min(2vw,1.05em)';
     stats(root,data);watch(root);
   });
 }

 // Fixed load in the same 2D canvas used by integrated titles. Samples belong
 // only to this test, never to a game, an external emulator or a GPU driver.
 function benchmark(){
   dialog('720p-Test','Eine Sekunde Aufwärmen, dann acht Sekunden Messung im ZOCKO-Menü.',
     [['os:hardware','Abbrechen']],'<div id="os-bench"><canvas width="1280" height="720"></canvas><progress max="9000" value="0"></progress></div>');
   const box=$('#os-bench'),canvas=box.querySelector('canvas'),bar=box.querySelector('progress');
   const ctx=canvas.getContext('2d',{alpha:false});
   let first,previous;
   const times=[];
   function finish(message){
     if(!box.isConnected)return;
     document.removeEventListener('visibilitychange',hidden);
     dialog('720p-Test',message,[['os:hardware','Zur Übersicht'],['os:benchmark','Wiederholen'],['dismiss','Fertig']]);
   }
   function hidden(){if(document.hidden)finish('Test unterbrochen. Lass das Fenster während der Messung geöffnet.')}
   if(!ctx)return finish('Die Zeichenfläche ist nicht verfügbar.');
   document.addEventListener('visibilitychange',hidden);
   const bg=ctx.createRadialGradient(640,360,0,640,360,730);
   bg.addColorStop(0,'#1c3559');bg.addColorStop(1,'#080e20');
   function draw(now){
     if(!box.isConnected){document.removeEventListener('visibilitychange',hidden);return}
     if(!osFocused()||ctx.isContextLost?.())return finish('Messung unterbrochen. Bitte erneut versuchen.');
     first??=now;
     const t=now-first;
     if(t>=1000){
       if(previous!=null&&now>previous)times.push(now-previous);
       previous=now;
     }
     if(t>=9000){
       if(times.length<2)return finish('Zu wenige Messwerte. Bitte erneut versuchen.');
       const fps=1000*times.length/times.reduce((a,b)=>a+b,0);
       const p95=times.sort((a,b)=>a-b)[Math.ceil(times.length*.95)-1];
       lastTest=number(fps,' FPS')+' · '+number(p95,' ms')+' (95. Perzentil)';
       return finish(lastTest+'. Gemessen wurde die 2D-Szene im Menü bei 1280 × 720. Das Display kann die Bildrate begrenzen. Die Leistung in Spielen kann abweichen.');
     }
     ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
     ctx.save();ctx.translate(640,360);ctx.rotate(t*.00015);
     for(let i=0;i<180;i++){
       const z=(i*.618034+t*.00042)%1,r=42+z*z*725,a=i*2.4;
       ctx.lineWidth=1+z*4;ctx.strokeStyle=['#a0c9ff','#5574cd','#7ce2e1','#dfff54'][i%4];
       ctx.beginPath();ctx.moveTo(Math.cos(a)*r,Math.sin(a)*r);
       ctx.lineTo(Math.cos(a)*(r+z*z*90),Math.sin(a)*(r+z*z*90));ctx.stroke();
     }
     ctx.restore();
     ctx.fillStyle='#fff';ctx.textAlign='center';ctx.font='bold 56px Space, sans-serif';
     ctx.fillText(t<1000?'•':Math.ceil((9000-t)/1000),640,380);
     bar.value=t;
     requestAnimationFrame(draw);
   }
   requestAnimationFrame(draw);
 }
 // Xorg changes last for this session only. The launcher owns the rollback
 // timer, including when the menu loses focus or this dialog is dismissed.
 let hdmiId;
 function hdmiOptions(data){
   if($('#os-playing')?.hidden===false)return [];
   const options=[];
   for(const preset of ['1080p','720p']){
     const hz=data.targets?.[preset];
     if(hz===60||hz===59.94)options.push([preset==='720p'?'os:hdmi-test-720':'os:hdmi-test',
       preset+' testen · '+hz.toLocaleString('de-DE')+' Hz']);
   }
   return options;
 }
 async function hdmi(action){
   const low=action==='hdmi-test-720';
   const payload={action:low?'hdmi-test':action};
   if(payload.action==='hdmi-test'){
     // Also guard paused, in-menu games invisible to the X11 backend.
     if(!await osSessions.guard('hdmi-test'))return;
     payload.confirm='yes';
     if(low)payload.preset='720p';
   }
   if(action==='hdmi-keep'||action==='hdmi-restore')payload.id=hdmiId;
   osRequest(payload,'HDMI · Bildausgabe','Anzeige wird geprüft …',data=>{
     hdmiId=data.id;
     const back=['os:hardware','Zurück'];
     const restore=['os:hdmi-restore','Zurücksetzen'];
     const target=data.target;
     if(data.state==='testing'){
       const until=performance.now()+data.seconds*1000;
       dialog('Ist das Bild gut zu sehen?',target+' · Ohne Bestätigung kehrt die bisherige Anzeige automatisch zurück.',
         [restore,['os:hdmi-keep','Übernehmen']],'<p id="hdmi-count"></p>');
       const counter=$('#hdmi-count');
       const tick=()=>{
         if(!counter?.isConnected)return;
         const seconds=Math.ceil((until-performance.now())/1000);
         if(seconds<=0)return hdmi('hdmi-status');
         const label='Noch '+seconds+' s · Bisher '+data.previous;
         if(counter.textContent!==label)counter.textContent=label;
         setTimeout(tick,250);
       };
       tick();
       return;
     }
     const tests=hdmiOptions(data);
     if(data.state==='kept')return dialog('HDMI · Bildausgabe',target+' aktiv bis zum Neustart. Vorher '+data.previous+'.',
       [back,restore,...tests]);
     if(data.state==='available')return dialog('HDMI · Bildausgabe','Aktuell '+data.previous+'. '+
       (tests.length?(data.targets['720p']?'720p kann die Bildausgabe entlasten. Die Stream-Auflösung bestimmt der Anbieter. ':'')+
       'Ohne Bestätigung kehrt das Bild nach zwölf Sekunden zurück.':'Beende zuerst das laufende Spiel.'),
       [back,...tests]);
     dialog('HDMI · Bildausgabe','Kein Wechsel nötig oder kein passender Modus erkannt. Der Test benötigt einen einzelnen aktiven HDMI-Ausgang mit 1080p oder 720p bei rund 60 Hz.',[back]);
   });
 }
 return {view,sync,jump,move,hardware,benchmark,hdmi,hdmiOptions};
})();
