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

// Part of the local GALAXIO kiosk. Selection only affects subsequent game starts.
const osVideoDriver=(()=>{
 const title='Videotreiber',back=['dismiss','Zurück'];
 const modes=[
   ['stock','Werkstreiber','Für alle Spiele'],
   ['auto','Automatisch pro Spiel','Werkstreiber oder ZGE nach 3D-Test'],
   ['once','GALAXIO Graphics Engine · Test','Einmal'],
   ['zge','GALAXIO Graphics Engine','Standard für kompatible Spiele']
 ];
 const pi=device=>device?.arch==='arm64'&&/^Raspberry Pi 5(?: |$)/.test(device.model||'');
 let active=null,allowed=[],confirm=null,testing=false,stressChoice=false;
 function display(data,saved){
   if(data.supported!==true){
     dialog(title,'Die Treiberauswahl ist nur auf einem Raspberry Pi 5 verfügbar.',[back]);
     return;
   }
   allowed=modes.filter(([id])=>id==='stock'||data.available===true);
   const selected=allowed.find(([id])=>id===data.mode);
   const detail=data.available===true?'ZGE 0.4.3 · Im Spiel L3 + R3 1 Sekunde halten und loslassen.':
     'ZGE ist nicht verfügbar. Du kannst den Werkstreiber auswählen.';
   const rows=allowed.map(([id,label,hint])=>{
     const mark=id===selected?.[0]?'<span class="zge-choice">'+
       (id==='zge'&&data.defaulted===true?'Standard':'Gewählt')+'</span>':'';
     return btn('os:video-driver:'+id,'<span><b>'+label+'</b><small>'+hint+'</small></span>'+mark,'plain');
   }).join('');
   dialog(title,[(saved?'Gespeichert. ':'')+detail,typeof data.live==='string'?data.live:'',typeof data.info==='string'?data.info:''].filter(Boolean).join(' '),
     [back,['os:video-driver','Neu prüfen'],...(data.available?[['os:video-driver:check','3D-Test']]:[])],'<div id="zge-drivers" role="group" aria-label="Treiber für Spiele">'+rows+'</div>');
   active=modal.firstChild;
   for(const b of active.querySelectorAll('#zge-drivers button'))
     b.setAttribute('aria-pressed',String(!!b.querySelector('.zge-choice')));
   choose(active.querySelector('#zge-drivers [aria-pressed="true"]')||active.querySelector('button'),true);
 }
 function load(mode){
   active=null;allowed=[];confirm=null;testing=false;stressChoice=false;
   const body=mode?{action:'video-driver-select',mode}:{action:'video-driver-status'};
   return osRequest(body,title,mode?'Auswahl wird gespeichert …':'Verfügbare Treiber werden geprüft …',
     data=>display(data,!!mode));
 }
 function resultView(lines){
   const metric=/^(OpenGL ES|Vulkan|GLES über Zink) +(\d+(?:\.\d+)?) \/ (\d+(?:\.\d+)?) \/ (\d+(?:\.\d+)?) ms · ZGE ([+-]?\d+(?:\.\d+)?) % zu Werk$/;
   const rate=/^Render-FPS +(\d+(?:\.\d+)?) \/ (\d+(?:\.\d+)?) \/ (\d+(?:\.\d+)?)$/;
   const tone=change=>change<0?'lower':change>0?'higher':'same';
   const comparison=change=>change===0?'gleich':
     String(Math.abs(change)).replace('.',',')+' % '+(change<0?'kürzer':'länger');
   const fault=line=>'Messfehler · '+esc(line);
   const fallback=()=>lines.map(line=>{
     const hit=metric.exec(line);
     if(hit){
       const change=Number(hit[5]);
       return '<div>'+esc(line.split(' · ZGE ')[0])+' · ZGE zu Werk <span class="'+tone(change)+'">'+comparison(change)+'</span></div>';
     }
     if(/^(OpenGL ES|Vulkan|GLES über Zink|Render-FPS)\b/.test(line)&&!rate.test(line))
       return '<div class="zge-fault">'+fault(line)+'</div>';
     return '<div>'+esc(line)+'</div>';
   }).join('');
   if(!lines[0]?.startsWith('P95 in ms')||lines.length<6)return fallback();
   const num=value=>esc(value.replace('.',','));
   const cells=(values,unit)=>values.map(t=>'<td>'+num(t)+'<small>'+unit+'</small></td>').join('');
   let body='';
   for(let i=1;i<lines.length-2;i++){
     const hit=metric.exec(lines[i]);
     if(!hit){
       body+='<tr><td class="zge-fault" colspan="5">'+fault(lines[i])+'</td></tr>';
       continue;
     }
     const fps=rate.exec(lines[++i]);
     if(!fps)return fallback();
     const change=Number(hit[5]);
     body+='<tr><th scope="rowgroup" rowspan="2">'+esc(hit[1])+'</th>'+cells(hit.slice(2,5),' ms')+
       '<td rowspan="2" class="'+tone(change)+'">'+comparison(change)+'</td></tr>'+
       '<tr class="zge-fps">'+cells(fps.slice(1),' FPS')+'</tr>';
   }
   return '<table aria-label="P95-Bildzeiten und Render-FPS"><thead><tr><th>Grafik</th><th>Werk</th><th>Basis</th><th>ZGE</th><th>ZGE zu Werk</th></tr></thead><tbody>'+
     body+'</tbody></table><div class="zge-sensors">'+esc(lines.at(-2))+'</div><div>'+esc(lines.at(-1))+'</div>';
 }
 function lastTest(){
   dialog('3D-Lasttest','Etwa 5 Minuten mit doppelter Geometrie. Der optionale Kombitest (CPU + GPU) erfordert aktive Kühlung und eine stabile Stromversorgung. Fehlen Schutzwerte, stoppt der Test.',
     [['os:video-driver:test:stress1080','1080p starten'],['os:video-driver:test:stress720','720p optional'],
      ['os:video-driver:test:combo1080','CPU + GPU · 1080p'],['os:video-driver:test:back','Zurück']]);
   active=modal.firstChild;stressChoice=true;
 }
 // The renderer and its protection checks run independently in the host.
 // Retry only read-only queries. Never repeat a launch after a lost reply.
 async function probeStatus(){
   const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),5000);
   try{
     const s=await hostAPI('os',{action:'video-driver-benchmark',task:'status'},abort.signal);
     if(s?.ok===true&&typeof s.running==='boolean')return s;
   }catch{}finally{clearTimeout(timer)}
   return null;
 }
 function statusLost(){
   dialog('3D-Test','Status nicht verfügbar. Ein Test kann noch laufen. Bitte vor dem Spielen erneut prüfen.',
     [['os:video-driver:test:status','Status prüfen'],['os:video-driver','Zurück']]);
   active=modal.firstChild;testing=true;stressChoice=false;
 }
 function updateRun(data){
   const box=active.querySelector('.zge-running');
   const elapsed=Math.max(0,Math.floor(Number(data.elapsed)||0));
   const seconds=Math.floor(elapsed/60)+':'+String(elapsed%60).padStart(2,'0');
   const track=box.querySelector('progress');
   active.querySelector('p').textContent=(data.combined?'Aktive Kühlung erforderlich · ca. 5 Minuten':
       data.stress?'Doppelte Geometrie · ca. 5 Minuten':'Drei Runden mit wechselnder Reihenfolge')+
       ' · '+seconds+' min. Bitte kein Spiel starten.';
   if(track)track.value=Math.min(300,elapsed);
   const count=Number.isSafeInteger(data.step)&&data.step>0?'Messung '+data.step+' · ':'';
   const phase=typeof data.phase==='string'&&data.phase?data.phase:'Grafiktest läuft …';
   const stop=active.querySelector('[data-action="os:video-driver:test:stop"]');
   if(data.stopping)stop.setAttribute('aria-disabled','true');
   box.querySelector('strong').textContent=stop.hasAttribute('aria-disabled')?'Test wird beendet …':count+phase;
   box.querySelector('span').textContent=data.stress&&elapsed>=300?'Letzte Runde wird abgeschlossen.':'Ausblenden lässt den Test weiterlaufen.';
 }
 // On a one-shot clock boot this same poller must also supervise the return
 // to stock. Its lifetime then extends beyond closing the dialog.
 function watch(returnToStock){
   const original=active;
   const ownsView=()=>testing&&!modal.hidden&&active===modal.firstChild&&
      (returnToStock||active===original)&&active.querySelector('.zge-running');
   let failures=0;
   async function tick(){
     if(!returnToStock&&!ownsView())return;
     const data=await probeStatus();
     const view=ownsView();
     if(!returnToStock&&!view)return;
     if(!data){
       if(++failures>=3){
         if(returnToStock)return returnToStock(null);
         return statusLost();
       }
       if(view)view.querySelector('span').textContent='Status verzögert · Erneuter Versuch '+failures+' von 2 …';
     }else{
       failures=0;
       if(!data.running){
         if(returnToStock)return returnToStock(data);
         return drawTest(data);
       }
       if(view)updateRun(data);
     }
     setTimeout(tick,1600);
   }
   setTimeout(tick,1600);
 }
 function drawTest(data,atBoot=false){
   const busy=data.running===true,stress=data.stress===true,combined=stress&&data.combined===true;
   const clockTest=typeof osGameClock!=='undefined'&&osGameClock.inTest();
   const restored=!clockTest&&!busy&&!stress&&data.restored===true;
   const opts=clockTest&&!busy?[['os:gameclock:return','Zurück zum Werkstakt']]:[['os:video-driver',busy?'Ausblenden':'Zurück']];
   if(busy)opts.push(['os:video-driver:test:stop','Test stoppen']);
   else if(!clockTest)opts.unshift(['os:video-driver:test:1080','1080p testen'],['os:video-driver:test:720','720p optional'],
     ['os:video-driver:test:stress','Lasttest'],['os:video-driver:test:clock','Spieltakt …']);
   const lines=Array.isArray(data.lines)?data.lines:[];
   const complete=lines[0]?.startsWith('P95 in ms');
   const info=complete?'ZGE und Werkstreiber im selben Taktprofil. Kürzere P95-Bildzeiten sind besser.':
      stress&&lines[0]?.includes('nicht lesbar')?'Der Lasttest braucht alle Schutzwerte. Die fehlenden Werte stehen unten.':
      lines.length?'Der Test lieferte keinen vollständigen Vergleich.':
      'Für die Automatik genügt der 1080p-Kurztest. 1080p und 720p starten direkt ohne Neustart. „Spieltakt …“ wechselt bei Bedarf das Taktprofil.';
   const results=busy?'<div class="zge-running"><strong role="status"></strong>'+
      (stress?'<progress aria-label="Zeit im Lasttest" max="300" value="0"></progress>':'')+'<span></span></div>':resultView(lines);
   dialog((combined?'Kombitest · CPU + GPU':stress?'3D-Lasttest':'3D-Test')+(data.height?' · '+data.height+'p':''),
       (clockTest&&!busy?'Spieltakt · Neustart mit Werkstakt in 45 Sekunden. ':'')+
       (combined?'Aktive Kühlung erforderlich. ':'')+info,
       restored&&atBoot?[['dismiss','Schließen']]:opts,
       '<div id="zge-result">'+(restored?'<strong class="zge-restored">Ergebnis vom Spieltakt · jetzt Werkstakt</strong>':'')+results+'</div>');
   active=modal.firstChild;testing=true;stressChoice=false;
   if(busy){
     updateRun(data);
     if(!clockTest)watch();
   }
 }
 async function stopTest(){
   const panel=active,stop=panel.querySelector('[data-action="os:video-driver:test:stop"]');
   if(!stop||stop.hasAttribute('aria-disabled'))return;
   stop.setAttribute('aria-disabled','true');
   panel.querySelector('.zge-running strong').textContent='Test wird beendet …';
   let data;
   try{data=await hostAPI('os',{action:'video-driver-benchmark',task:'stop'})}catch{}
   if(panel!==modal.firstChild||modal.hidden)return;
   if(!data?.ok){
     stop.removeAttribute('aria-disabled');
     panel.querySelector('.zge-running strong').textContent='Stopp nicht bestätigt. Bitte erneut versuchen.';
   }else if(data.running===false)drawTest(data);
 }
 async function test(task){
   testing=false;
   if(task==='status'){
     dialog('3D-Test','Test wird geprüft …',[['dismiss','Ausblenden']]);
     const panel=modal.firstChild,data=await probeStatus();
     if(modal.hidden||modal.firstChild!==panel)return;
     return data?drawTest(data):statusLost();
   }
   return osRequest({action:'video-driver-benchmark',task},'3D-Test','Test wird geprüft …',drawTest)
 }
 function action(cmd){
   if(!pi(hub.profile()))return;
   if(cmd==='video-driver')return load();
   if(modal.hidden||!active||active!==modal.firstChild)return;
   if(testing){
     const task=cmd.slice('video-driver:test:'.length);
     if(!cmd.startsWith('video-driver:test:'))return;
     if(stressChoice){
       if(task==='back')return test('status');
       if(['stress720','stress1080','combo1080'].includes(task))return test(task);
       return;
     }
     if(task==='stress')return lastTest();
     if(task==='stop')return stopTest();
     if(task==='status')return test(task);
     if(['720','1080'].includes(task))return test(task);
     if(task==='clock'&&typeof osGameClock!=='undefined')return osGameClock.offer({kind:'benchmark'});
     return;
   }
   if(!confirm&&cmd==='video-driver:check'&&allowed.length===modes.length)return test('status');
   if(confirm){
     if(cmd==='video-driver:save:'+confirm)return load(confirm);
     return;
   }
   const item=allowed.find(([id])=>cmd==='video-driver:'+id);
   if(!item)return;
   const [id,label]=item;
   const note=id==='stock'?'GALAXIO verwendet wieder den Werkstreiber. Ein vorgemerkter Test entfällt.':
     id==='auto'?'GALAXIO wählt beim Start anhand der lokalen 3D-Tests. Ohne eindeutigen Vorteil oder nach einem Absturz bleibt das Spiel beim Werkstreiber.':
     (id==='once'?'Der Testtreiber gilt für einen unterstützten Spielstart. Anschließend gilt wieder der Werkstreiber.':
     'Kompatible Spiele nutzen standardmäßig ZGE. Nach einem Absturz gilt wieder der Werkstreiber.')+
     ' Bei Bildfehlern kannst du hier zurückwechseln.';
   const option=id==='stock'?'Werkstreiber verwenden':id==='auto'?'Automatik wählen':id==='once'?'Einmal testen':'Dauerhaft wählen';
   dialog(label,note,[['os:video-driver','Abbrechen'],['os:video-driver:save:'+id,option]]);
   confirm=id;active=modal.firstChild;
 }
 return {pi,action,runTest:test,summary:drawTest,watch};
})();

// PC uses the installed driver. The native offscreen test does not change
// display modes, game profiles or Pi driver/clock settings.
const osPcGraphics=(()=>{
 const title='3D-Test · PC',back=['os:pc-graphics','Zurück'],hide=['dismiss','Ausblenden'];
 const sizes=new Map([['high1080','1080p · 1920 × 1080'],['high720','720p · 1280 × 720'],['high1440','1440p · 2560 × 1440'],['high2160','4K · 3840 × 2160']]);
 const presets=['1080p','720p',...sizes.keys()];
 const phases=['Schlucht','Industriehafen','Nachtfahrt'];
 const loadMenu=['os:pc-3d:load','Spielelast · 30 s'];
 const fmt=n=>n.toLocaleString('de-DE',{maximumFractionDigits:2});
 const value=(n,unit='')=>Number.isFinite(n)&&n>=0?fmt(n)+unit:'–';
 const isPC=()=>hub.profile()?.arch==='x86_64';
 const current=panel=>!modal.hidden&&panel===modal.firstChild;
 function settings(){
   const rows=[
     ['os:pc-3d','3D-Test','Kurztest oder Spielelast bis 4K'],
     ['os:pc-3d:meter','FPS im Spiel','Bildrate, Bildzeit und CPU-Auslastung'],
     ['os:hdmi-status','HDMI','Standard 1080p · 60 Hz bei passendem TV'],
     ['quality:list','Spielprofile','Grafik pro Spiel'],
     ['quality:open','Gameplay','Leistung und FPS']
   ];
   dialog('Grafikeinstellungen','Wähle ein Spielprofil oder prüfe die Grafik deines PCs.',
     [['dismiss','Zurück'],['os:hardware','Grafik & Leistung']],
     '<div class="os-list">'+rows.map(([key,name,hint])=>
       btn(key,'<b>'+name+'</b><small>'+hint+'</small>','plain')).join('')+'</div>');
 }
 function meter(key){
   const body={action:'pc-3d',task:'meter'};
   if(key!=='meter')body.enabled=key==='meter-on';
   return osRequest(body,'FPS im Spiel',key==='meter'?'Einstellung wird geprüft …':'Einstellung wird gespeichert …',data=>{
     if(typeof data.enabled!=='boolean'||('enabled' in body&&data.enabled!==body.enabled))
       return dialog('FPS im Spiel','Einstellung konnte nicht bestätigt werden.',[back,['os:pc-3d:meter','Erneut prüfen']]);
     dialog('FPS im Spiel · '+(data.enabled?'Ein':'Aus'),
       'Blende FPS, Bildzeit und CPU-Auslastung in Kipu & Taro, ASCHORBIT und KARDYRON ein. '+
       'Die Anzeige funktioniert lokal mit kompatiblen Mesa-OpenGL-Treibern. Vulkan und Cloud-Spiele sind ausgenommen. '+
       'Deine Wahl bleibt gespeichert und gilt ab dem nächsten Spielstart.',
       [back,data.enabled?['os:pc-3d:meter-off','Ausschalten']:['os:pc-3d:meter-on','Einschalten']]);
   });
 }
 function unavailable(message){
   dialog(title,message||'Status unklar. Ein Test kann noch laufen. Bitte erneut prüfen.',
     [['os:pc-3d','Status prüfen'],back]);
 }
 function loadSettings(){
   dialog('Spielelast · 30 s','Drei Testszenen messen die Grafikleistung. Wähle die interne Auflösung. Der HDMI-Modus bleibt unverändert.',
     [...Array.from(sizes,([key,label])=>['os:pc-3d:choose-'+key,label]),['os:pc-3d','Zurück']]);
 }
 function historyGraph(history){
   const points=Array.isArray(history)?history.slice(-30).filter(n=>Number.isFinite(n)&&n>=0):[];
   if(!points.length)return '<span>Verlauf wird gemessen …</span>';
   const max=Math.max(70,...points),y=fps=>(90-80*(fps/max)).toFixed(1);
   const line=points.map((fps,i)=>(36+560*i/29).toFixed(1)+','+y(fps)).join(' ');
   return '<svg viewBox="0 0 605 100" width="100%" style="max-height:14vh" role="img" aria-label="FPS je Sekunde im Verlauf des 30-Sekunden-Tests">'+
     [60,30].map(fps=>'<g transform="translate(0 '+y(fps)+')">'+
       (fps===60||max<=150?'<text y="5" fill="#ced3e3" font-size="15">'+fps+'</text>':'')+
       '<path d="M36 0H596" stroke="#8595ab" stroke-dasharray="5 5"/></g>').join('')+
     '<path d="M36 90H596" stroke="#8595ab"/>'+
     '<polyline points="'+line+'" stroke="#dfff54" stroke-width="3" stroke-linejoin="round" fill="none"/>'+
     '<circle cx="'+(36+560*(points.length-1)/29).toFixed(1)+'" cy="'+y(points.at(-1))+'" r="4" fill="#dfff54"/></svg>';
 }
 function advice(data){
   const rates=data.phaseFps;
   if(data.accelerated===false)return 'Softwaregrafik erkannt. Prüfe die Grafikbeschleunigung vor einem Vergleich.';
   if(!Array.isArray(rates)||rates.length!==3||!rates.every(n=>Number.isFinite(n)&&n>0)||
      !Number.isFinite(data.lowFps)||data.lowFps<=0||!Number.isFinite(data.p99Ms)||data.p99Ms<=0)
     return 'Nur für diese Szenen. 1 % Low misst die langsamsten Bilder. 99 % der Bilder benötigen höchstens die P99-Zeit.';
   const worst=Math.min(...rates),scene=phases[rates.indexOf(worst)];
   const target=Math.min(worst,data.lowFps,1000/data.p99Ms);
   if(target>=60)return 'Alle drei Testszenen und das langsamste Prozent erreichen hier mindestens 60 FPS. Spiele können abweichen.';
   const next=data.preset==='high720'?'Im Spiel Details reduzieren.':
     'Zum Vergleich '+({high1080:'720p',high1440:'1080p',high2160:'1440p'})[data.preset]+' testen.';
   return 'Niedrigster Szenenschnitt in „'+scene+'“. '+(target<30?'Einbrüche unter 30 FPS. ':'60 FPS werden nicht durchgehend erreicht. ')+next;
 }
 function loadStats(panel,data){
   const root=panel.querySelector('#pc-load');
   const live=data.running;
   const phase=Number.isInteger(data.phase)&&phases[data.phase-1];
   const time=Number.isFinite(data.seconds)?Math.max(0,Math.min(30,data.seconds)):0;
   const ram=Number.isFinite(data.ramAvailable)?value(data.ramAvailable/1024,' GiB'):'–';
   const phaseRates=phases.map((name,i)=>name+' '+value(data.phaseFps?.[i])).join(' · ');
   const renderer=typeof data.renderer==='string'?data.renderer.slice(0,120):'';
   const gpu=data.accelerated===false?'Softwaregrafik':data.accelerated===true?'Hardwarebeschleunigung':'';
   const late=n=>!live&&Number.isSafeInteger(n)&&n>=0&&n<=data.frames&&data.frames>0?
     value(n)+' ('+(n/data.frames).toLocaleString('de-DE',{style:'percent',maximumFractionDigits:1})+')':value(n);
   root.innerHTML='<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:.3em">'+
     '<strong>'+(live?(phase||'Vorbereitung')+' · '+value(data.liveFps,' FPS'):'Ø '+value(data.fps,' FPS'))+'</strong>'+
     '<span>'+(live?'Ø '+value(data.fps,' FPS')+' · ':'')+'1 % Low '+value(data.lowFps,' FPS')+'</span></div>'+
     '<span>'+value(data.frames,' Bilder')+' · '+value(data.seconds,' s')+' von 30 s · '+value(data.avgMs,' ms')+' je Bild · P99 '+value(data.p99Ms,' ms')+'</span>'+
     (live?'<progress aria-label="Fortschritt" value="'+time+'" max="30"></progress>':'')+
     historyGraph(data.history)+
     '<span>FPS je Szene · '+phaseRates+'</span>'+
     '<span>Bilder über 16,7 ms (60 FPS) · '+late(data.slow60)+' &nbsp; Über 33,3 ms (30 FPS) · '+late(data.slow30)+'</span>'+
     '<div class="zge-sensors">CPU '+value(data.cpuTemp,' °C')+' · Spitze '+value(data.peakTemp,' °C')+
       ' · Last '+value(data.cpuLoad,' %')+' · RAM frei '+ram+'</div>'+
     (!live&&renderer?'<small>'+esc([gpu,renderer].filter(Boolean).join(' · '))+'</small>':'');
 }
 function result(data){
   const options=[['os:pc-3d:1080p','1080p testen'],['os:pc-3d:720p','720p testen'],loadMenu,back];
   const info='Der Test rendert eine 3D-Szene im Hintergrund. Die Bildausgabe bleibt unverändert.';
   if(data.state==='idle')return dialog(title,info,options);
   if(data.state==='stopped')return dialog(title,'Test gestoppt. '+info,options);
   const partial=data.state==='failed'&&sizes.has(data.preset)&&data.frames>0&&data.seconds>0&&data.fps>0;
   if(data.state==='failed'&&!partial)return dialog(title,data.error||'Die 3D-Messung ist fehlgeschlagen.',options);
   if((data.state!=='done'&&!partial)||!presets.includes(data.preset)||!Number.isSafeInteger(data.frames)||data.frames<1||
      !Number.isFinite(data.fps)||data.fps<=0||!Number.isFinite(data.seconds)||data.seconds<=0)
     return unavailable('Keine vollständigen Messwerte erhalten.');
   if(sizes.has(data.preset)){
     dialog('Spielelast · '+sizes.get(data.preset),partial?'Abgebrochen · Teilmessung. '+(data.error||''):
       advice(data),
       [loadMenu,['os:pc-3d:short','Kurztest'],back],
       '<div id="zge-result"><div class="zge-running" id="pc-load"></div></div>');
     loadStats(modal.firstChild,data);
     return;
   }
   const mode=data.accelerated===false?'Softwaregrafik':data.accelerated===true?'Hardwarebeschleunigung':'Beschleunigung unbestätigt';
   const renderer=typeof data.renderer==='string'?data.renderer.slice(0,160):'';
   dialog(title+' · '+data.preset,'Die Render-FPS gelten nur für die Testszene. Im Spiel kann die Bildrate abweichen.',
     options,'<div id="zge-result"><div class="zge-running" role="status"><strong>'+fmt(data.fps)+' Render-FPS</strong>'+
       '<span>'+fmt(data.frames)+' Bilder in '+fmt(data.seconds)+' s</span><span>'+mode+
       (renderer?' · '+esc(renderer):'')+'</span></div></div>');
 }
 // Poll only the current panel. Never repeat a start or stop after a lost reply.
 async function request(panel,body,until,first=true){
   if(!current(panel))return;
   const remaining=until-performance.now();
   if(remaining<=0)return unavailable();
   const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),Math.min(4000,remaining));
   let data;
   try{data=await hostAPI('os',body,abort.signal)}catch{}finally{clearTimeout(timer)}
   if(!current(panel))return;
   if(data?.ok!==true||typeof data.running!=='boolean')return unavailable(data?.error);
   if(!data.running)return result(data);
   const heavy=sizes.has(data.preset);
   if(!panel.querySelector('[data-action="os:pc-3d:stop"]')||heavy!==!!panel.querySelector('#pc-load')){
     if(heavy&&first)until+=30000;
     dialog(heavy?'Spielelast · '+sizes.get(data.preset):title+(presets.includes(data.preset)?' · '+data.preset:''),
       'Beim Ausblenden läuft die Messung im Hintergrund weiter.',
       [hide,['os:pc-3d:stop','Test stoppen']],
       heavy?'<div id="zge-result"><div class="zge-running" id="pc-load"></div></div>':'');
     panel=modal.firstChild;
   }
   if(heavy)loadStats(panel,data);
   setTimeout(()=>request(panel,{action:'pc-3d',task:'status'},until,false),600);
 }
 async function action(cmd){
   if(!isPC())return;
   if(cmd==='pc-graphics')return settings();
   const preset=cmd.slice('pc-3d:'.length);
   const task=cmd==='pc-3d'?'status':preset==='stop'?'stop':presets.includes(preset)?'start':'';
   const choice=preset.startsWith('choose-')?preset.slice(7):'';
   const panel=modal.firstChild;
   const isMeter=['meter','meter-on','meter-off'].includes(preset);
   if(!task&&preset!=='load'&&preset!=='short'&&!sizes.has(choice)&&!isMeter)return;
   if(!panel||!current(panel)||!panel.querySelector('[data-action="os:'+cmd+'"]'))return;
   if(isMeter)return meter(preset);
   if(preset==='load')return loadSettings();
   if(preset==='short')return result({state:'idle'});
   if(sizes.has(choice))return dialog('Spielelast · '+sizes.get(choice),
     'Der Test belastet die Grafik 30 Sekunden lang stärker. Prüfe vorher die Kühlung. Ab 75 °C CPU-Temperatur bricht der Test ab.',
     [['os:pc-3d:load','Abbrechen'],['os:pc-3d:'+choice,'Test starten']]);
   if(task==='start'&&(!await osSessions.guard('pc-3d')||!current(panel)))return;
   const body={action:'pc-3d',task};
   if(task==='start')body.preset=preset;
   dialog(title,task==='start'?'3D-Test startet …':task==='stop'?'Test wird beendet …':'Status wird geprüft …',[hide]);
   return request(modal.firstChild,body,performance.now()+18000);
 }
 return {action,isPC};
})();

// The preference is independent of the current firmware session.
// Only the current status dialog can authorize one change.
const osConsoleClock=(()=>{
 const title='Übertaktung · Raspberry Pi 5',back=['dismiss','Zurück'];
 let current=null,permitted='',pending=false,restart=false,offerBoost=false,offerFixed=false;
 function display(data){
   const active=data.active===true,continuous=data.continuous===true,fixed=data.fixed===true;
   const supported=data.ok===true&&data.supported===true&&data.gameOnly===true&&
     typeof data.active==='boolean'&&typeof data.enabled==='boolean';
   const enable=supported&&!active&&!continuous&&!data.enabled&&data.canEnable===true&&data.canDisable===false;
   const disable=supported&&(active||data.enabled||continuous)&&data.canDisable===true&&data.canEnable===false;
   const message=typeof data.message==='string'?data.message:'';
   permitted=enable?'oc-on':disable?'oc-off':'';
   offerBoost=!!permitted&&!active&&data.canBoost===true&&data.verified===false&&data.bootProfile==='werk';
   offerFixed=offerBoost&&typeof data.fixed==='boolean';
   restart=active&&disable;
   const setting=data.supported===true&&data.gameOnly===true?
     (fixed?'Festtakt':continuous?'Dauerboost':'Ab erstem Spiel')+' · '+(data.enabled===true?'Ein':data.enabled===false?'Aus':'Einstellung nicht lesbar')+'. ':'';
   const state=data.verified!==true?'Spielstart mit Testprofil. Takt nicht bestätigt.':
     fixed?'Taktgrenzen bestätigt. Die Firmware kann drosseln.':'Spieltakt aktiv.';
   // A saved game preference can still be switched off after a failed boost check.
   const boostBlocked=disable&&!active&&!continuous&&data.canBoost===false;
   const status=setting+(active?state:continuous?message:'Der Pi läuft mit Werkstakt.')+
     (boostBlocked?' Dauerboost und Festtakt gesperrt.'+(message?' '+message:''):'');
   if(data.ok===true&&data.supported===true&&data.gameOnly===true&&data.enabled===null&&
      data.canReset===true&&typeof data.active==='boolean'&&!permitted){
     dialog(title,'Die Takteinstellung ist beschädigt. Zurücksetzen löscht nur die Taktwahl.'+
       (active?' Speichere offene Daten. Die Konsole startet mit Werkstakt neu.':' Der Werkstakt bleibt aktiv.'),
       [['dismiss','Abbrechen'],['os:oc-off',active?'Zurücksetzen & neu starten':'Taktwahl zurücksetzen']]);
     permitted='oc-off';restart=active;current=modal.firstChild;
     return;
   }
   if(!permitted){
     dialog(title,setting+(active?state+' ':'')+(message||'Die Einstellung ist zurzeit gesperrt.'),[back]);
     return;
   }
   const temp=Number.isFinite(data.tempC)?'<div>Temperatur<b>'+Math.round(data.tempC)+' °C</b></div>':'';
   const mhz=n=>Number.isFinite(n)&&n>0?Math.round(n).toLocaleString('de-DE')+' MHz':'';
   const reading=(title,n)=>mhz(n)?'<small>'+title+' '+mhz(n)+'</small>':'';
   const card=(name,value,min,cap,now)=>'<div>Ziel · '+name+'<b>'+value+' MHz</b>'+
      (fixed?reading('Minimum',min):'')+reading('Maximum',cap)+
      (reading('Aktuell',now)||(fixed?'<small>Ist-Takt unbekannt</small>':''))+'</div>';
   const targets='<div class="oc-targets">'+card('CPU','2.800',data.cpuMinMHz,data.cpuMHz,data.cpuNowMHz)+
     card('V3D','1.050',data.v3dMinMHz,data.v3dMHz,data.v3dNowMHz)+temp+'</div>';
   const warning=enable?'<div class="oc-warning"><b>Risiko für Spielstände</b>Übertakten kann zu Abstürzen und Datenverlust führen. Nur mit aktiver Kühlung, stabiler Stromversorgung und Sicherung testen.</div>':'';
   const save=data.dynamicGames===true&&!active&&!continuous?
     'Spiele-Boost · Dynamisch hat Vorrang. „Ab erstem Spiel“ bleibt gespeichert und greift erst wieder, wenn du Dynamisch ausschaltest.':
     active?'Speichere deinen Fortschritt und beende laufende Spiele. Ausschalten startet den Pi wieder mit Werkstakt. Unter Softwareupdate kannst du vorübergehend mit Werkstakt neu starten.':
     continuous?'Für Updates bleibt der Werkstakt aktiv. Nach einem Fehlstart pausiert das Profil bis zu deiner Bestätigung.':
     boostBlocked?'Du kannst „Ab erstem Spiel“ ohne Neustart ausschalten.':
     offerFixed?'„Ab erstem Spiel“ startet den Pi beim ersten unterstützten Spiel neu. „Dauerboost“ passt den Takt der Last an. „Festtakt“ fordert beide Ziele auch im Leerlauf an.':
     'Ab erstem Spiel wird ohne Neustart gespeichert. Das erste unterstützte lokale Spiel startet den Pi ohne Rückfrage neu. Nach Spielende bleibt der Spieltakt bis zum Ausschalten aktiv. Updates behalten die Wahl.';
   const label=enable?'Ab erstem Spiel':active?'Ausschalten & neu starten':'Ausschalten';
   const actions=[['dismiss','Abbrechen'],['os:'+permitted,label]];
   if(offerBoost)actions.push(['os:oc-boost-ask',continuous&&!fixed?'Boost fortsetzen …':'Dauerboost …']);
   if(offerFixed)actions.push(['os:oc-fixed-ask',fixed?'Festtakt fortsetzen …':'Festtakt …']);
   dialog(title,status,actions,
     '<div id="zge-clock" role="note">'+targets+'<div>'+save+'</div>'+warning+'</div>');
   current=modal.firstChild;
 }
 async function action(cmd){
   if(pending||!osVideoDriver.pi(hub.profile()))return;
   const status=cmd==='oc-status';
   if(!status&&(!current||modal.hidden||modal.firstChild!==current))return;
   const fixed=cmd==='oc-fixed-ask';
   if((cmd==='oc-boost-ask'&&offerBoost)||(fixed&&offerFixed)){
     offerBoost=offerFixed=false;
     permitted=fixed?'oc-fixed':'oc-boost';
     const target=fixed?
       'GALAXIO fordert 2.800 MHz CPU und 1.050 MHz V3D als Unter- und Obergrenze an, auch im Menü. Die Firmware kann drosseln.':
       'Die Ziele 2.800 MHz CPU und 1.050 MHz V3D gelten auch im Menü. Der Takt kann bei wenig Last sinken.';
     dialog(fixed?'Festtakt testen?':'Dauerboost einschalten?',
       'Der Pi startet jetzt neu. '+target+' Nach sauberem Ausschalten braucht das Profil beim Hochfahren einen zusätzlichen Startschritt. Bei einem Fehlstart bleibt der Werkstakt aktiv. Updates behalten die Wahl.',
       [['dismiss','Abbrechen'],['os:'+permitted,'Einschalten & neu starten']],
       '<div id="zge-clock" role="note"><div class="oc-warning"><b>Risiko für Spielstände</b>Instabilität, Abstürze und Datenverlust sind möglich. Speichere offene Daten. Nur mit Datensicherung, aktiver Kühlung und stabiler Stromversorgung testen.</div></div>');
     restart=true;current=modal.firstChild;
     return;
   }
   if(!status&&(!permitted||cmd!==permitted))return;
   const reboot=restart;
   current=null;permitted='';restart=false;offerBoost=offerFixed=false;
   if(status)return osRequest({action:'oc-status'},title,'Taktstatus wird geprüft …',display);
   pending=true;
   try{
     await osRequest({action:cmd,confirm:'yes'},title,reboot?'Neustart wird angefordert …':'Einstellung wird gespeichert …',data=>{
       if(data.ok!==true||data.reboot!==reboot||data.enabled!==(cmd!=='oc-off'))
         return dialog(title,'Änderung nicht bestätigt. Bitte den Taktstatus erneut prüfen.',[back]);
       if(reboot)return dialog('GALAXIO startet neu …',data.enabled?
         (cmd==='oc-fixed'?'Festtakt':'Dauerboost')+' wird beim Start geprüft.':'Übertaktung ausgeschaltet. GALAXIO startet mit Werkstakt.',[]);
       dialog('Einstellung gespeichert',data.enabled?
         'Ab erstem Spiel · Ein. Unterstützte lokale Spiele starten automatisch mit Spieltakt, bis du hier ausschaltest. Updates behalten die Einstellung.':
         'Übertaktung · Aus. Spiele starten mit Werkstakt.',[back]);
     });
   }finally{pending=false}
 }
 return {action};
})();

const osSystem=(()=>{
 const sections=[['gear','Konsole'],['pad','Spiele'],['tune','Geräte'],['info','Hilfe']];
 let scroll=0,lastTest;
 const lastRow=new Map();
 function view(row){
   const version='0.12.54';
   const device=hub.profile(),pc=device.arch==='x86_64';
   const groups=[
     row('os:ota-status','refresh','Softwareupdate','Online oder vom USB-Stick aktualisieren')+
     row('os:hardware','proton','Grafik & Leistung',pc?'Auslastung, 2D-Menütest und 3D-Test':'Bildausgabe, Auslastung und 2D-Menütest')+
     (pc?row('os:pc-graphics','tune','Grafikeinstellungen','3D-Test, HDMI und Spielprofile'):'')+
     (osVideoDriver.pi(device)?row('os:video-driver','tune','Videotreiber','GALAXIO Graphics Engine · Automatik und 3D-Test'):'')+
     (osVideoDriver.pi(device)?row('os:oc-status','proton','Übertaktung','Ab erstem Spiel, Dauerboost oder Festtakt · 2.800 MHz CPU und 1.050 MHz V3D'):'')+
     row('os:manager','gear','Hardware Manager','Gerätetreiber prüfen und automatische Spielprofile ansehen')+
     row('os:boost','tune','Spiele-Boost',pc?'CPU-Leistungsprofil für Spiele · LAN und WLAN':'Dynamischer Spieltakt ohne Neustart · LAN und WLAN')+
     row('os:ota-storage','cart','Speicherplatz','Freien Platz prüfen und erweitern')+
     row('os:roms','pad','Spiele übertragen',pc?'Vom PC oder USB-Stick in den Datenbereich':'Vom PC, USB-Stick oder ROMs-Ordner')+
     row('os:wifi','wifi','Netzwerk','LAN-Vorrang und WLAN-Reserve')+
     row('os:downloads','download','Downloads','Fortschritt und neue Spiele'),
     row('session:show','play','Laufendes Spiel','Weiterspielen oder beenden')+
     row('quality:open','tune','Gameplay','FPS-Anzeige und Leistungsprofile')+
     row('games:home','pad','Lokal spielen','Spiele installieren, PortMaster und Windows')+
     (pc?row('deck:status','steam','Steam und Proton',hub.native(get('app_steam'))?'Steam starten und aktualisieren':'PC-Spiele auf diesem Gerät einrichten'):row('games:arm','steam','Steam für ARM64','Steam auf dem Pi einrichten oder starten'))+
     row('os:consoles','pad','PlayStation und Xbox','Lokal spielen, Store und Remote Play')+
     row('os:cores-status','pad','Retro-Konsolen','Unterstützte Systeme prüfen und ergänzen')+
     row('os:care-games','refresh','Spielupdates','Bibliothek neu laden und eigene Spiele aktualisieren')+
     row('games:more','tune','Weitere Optionen','Spielprofile, Steam-Konto und Spielprüfung'+(pc?'':' · Android und Proton')),
     row('os:bt','pad','Controller &amp; Bluetooth','Gamepad, Tastatur und Maus verbinden')+
     row('mapping','tune','Tasten belegen','Steuerung für dein Gerät anpassen')+
     row('test','pad','Controller testen','Sticks, Trigger und Tasten prüfen')+
     row('os:audio','tune','Tonausgabe','HDMI, Lautstärke und Testton')+
     row('os:intro','play','Startlogo &amp; Ton','Animation und Ton beim Einschalten')+
     row('device','globe','Gerätetest','Display, Video und Netzwerk'),
     row('os:diagnostics','info','Systemdiagnose','Controller, Treiber und USB-Bericht')+
     row('help','pad','Hilfe & Bedienung','Touch, Gamepad und Tastatur')+
     row('console','home','Zurück zu GALAXIO','Controller-Tastatur und Fensterwechsel')+
     row('about','info','Über GALAXIO','Version und Lizenzen')+
     row('reset','star','Favoriten & Verlauf','Gespeicherte Einträge löschen')
   ];
   return '<div class="section os-title"><h2>System</h2><span>'+esc((device.model||'GALAXIO').replace(/^ZOCKO\b/,'GALAXIO'))+' · GALAXIO OS '+esc(version)+'</span></div>'+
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
     lastRow.set(row.dataset.section,selection.dataset.action);
     choose(stage.querySelectorAll('.os-category')[Number(row.dataset.section)]);
   }else if(!row&&selection.matches('.os-category')&&key===(compact?'down':'right')){
     const index=selection.dataset.action.split(':')[2];
     const group=$('.os-options')?.children[Number(index)];
     const saved=[...group.querySelectorAll('.row')].find(b=>!b.disabled&&b.dataset.action===lastRow.get(index));
     if(saved)choose(saved);
     else jump(index);
   }else if(row?vertical:compact!==vertical){
     const choices=[...stage.querySelectorAll(row?'.os-options .row':'.os-index button')].filter(b=>!b.disabled&&!b.hidden);
     const next=choices.indexOf(selection)+(['up','left'].includes(key)?-1:1);
     if(next<0&&key==='up')choose(compact?$('.os-category'):$('#tabs .active'));
     else choose(choices[next]);
   }else if(compact&&!row&&key==='up')choose($('#tabs .active'));
   // Consume outward presses at the edges of either pane. They must never
   // jump diagonally out of System to the logo or to the power shortcut.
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
 // Page the snapshot locally. A new scan is always explicit, never on a timer.
 let snapshot=null;
 function manager(cmd){
   if(cmd==='manager'){
     snapshot=null;
     return osRequest({action:'hardware',display:'current'},'Hardware Manager','Geräte und Treiber werden geprüft …',data=>{
       const report=data.hardwareManager;
       if(!Array.isArray(report?.devices))return dialog('Hardware Manager','Die Geräteliste ist derzeit nicht verfügbar.',[['os:manager','Erneut prüfen'],['dismiss','Zurück']]);
       const devices=[...report.devices].sort((a,b)=>Number(!!b.hint)-Number(!!a.hint));
       snapshot={report,devices,page:0};
       driverPage();
     });
   }
   if(!snapshot||!$('#os-manager'))return;
   const last=Math.max(0,Math.ceil(snapshot.devices.length/3)-1);
   snapshot.page=Math.max(0,Math.min(last,snapshot.page+(cmd==='manager-next'?1:-1)));
   driverPage();
 }
 function driverPage(){
   const {report:m,devices,page}=snapshot;
   const pages=Math.max(1,Math.ceil(devices.length/3));
   const cards=devices.slice(page*3,page*3+3).map(d=>{
     const issue=d.hint||d.missing?.length||!d.driver;
     const title=d.kind+' · '+d.vendor+(d.count>1?' ×'+d.count:'');
     const detail=[d.driver||'Kein Treiber',d.status,...(d.missing||[])].join(' · ');
     return '<li'+(issue?' class="os-issue"':'')+'><b>'+esc(title)+'</b><span>'+esc(detail)+
       (d.hint?'<small>'+esc(d.hint)+'</small>':'')+'</span></li>';
   }).join('');
   const decode=Object.hasOwn(m,'videoH264')?' · H.264 '+(m.videoH264===true?'verfügbar':m.videoH264===false?'nicht gemeldet':'ungeprüft'):'';
   const screen='<div id="os-manager"><div class="os-profiles"><div>3D-Automatik<strong>'+esc(m.recommendedProfile)+'</strong></div>'+
     '<div>Cloud-Standard<strong>'+esc(m.cloudTarget)+'</strong></div></div>'+
     '<div class="os-policy">'+esc(m.reason)+'. Spielprofile haben Vorrang'+esc(decode)+'.'+'</div>'+
     '<div class="os-bus"><b>Treiber · '+(page+1)+' / '+pages+'</b><span>'+esc(m.issueCount===1?'1 Hinweis':m.issueCount+' Hinweise')+'</span></div>'+
     '<ul id="os-manager-list">'+(cards||'<li>Keine passenden Geräte erkannt.</li>')+'</ul>'+
     '<div class="os-policy">'+(m.packageInventory?'Treiber über signierte Systemupdates aktualisieren.':'Paketliste nicht lesbar. Systemupdate prüfen.')+'</div></div>';
   const actions=[];
   if(page<pages-1)actions.push(['os:manager-next','Weiter']);
   if(page>0)actions.push(['os:manager-prev','Vorherige']);
   actions.push(['os:manager','Neu prüfen'],['os:ota-status','Update'],['dismiss','Schließen']);
   dialog('Hardware Manager','',actions,screen);
 }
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
     const screen='<div id="os-hardware"><div class="os-board"><b>'+esc((data.model||hub.profile().model||'GALAXIO').replace(/^ZOCKO\b/,'GALAXIO'))+'</b>'+
       '<span class="os-live">Live</span></div><div class="os-meters">'+
       '<div>CPU<strong class="os-cpu"></strong><progress class="os-load" max="100"></progress></div>'+
       '<div>RAM belegt<strong class="os-used"></strong><progress class="os-ram" max="100"></progress><span class="os-available"></span></div>'+
       '<div>CPU-Temperatur<strong class="os-temp"></strong></div></div>'+
       '<dl>'+item('Bildausgabe',output)+item('Prozessor',cpu)+item('OpenGL · '+accel,data.renderer)+item(vk,driver||'Keine Hardware bestätigt')+
       (Object.hasOwn(data,'intelH264')?item('Intel · VA-API',data.intelH264===true?'H.264-Dekodierung verfügbar':
          data.intelH264===false?'Kein H.264-Decoder gemeldet':'Treiberprüfung ohne Ergebnis'):'')+
       (pi5?item('Grafikspeicher','V3D nutzt den RAM nach Bedarf.'):'')+
       (pi5&&data.startInfo?item('Dieser Start',data.startInfo.current)+item('Zuletzt erfasst',data.startInfo.previous):'')+'</dl>'+
       (pi5&&data.startInfo?'<p>Startversuche vor dem Laden von GALAXIO bleiben unsichtbar.</p>':'')+
       (lowRefresh?'<p>Für flüssigere Bewegungen 60 Hz wählen, falls verfügbar.</p>':'')+
       (data.accelerated===false?'<p>OpenGL nutzt den Prozessor. 3D-Spiele können deutlich langsamer laufen.</p>':'')+
       (lastTest?'<p>Letzter 720p-Test · '+esc(lastTest)+'</p>':'')+'</div>';
     const extra=pi5?['os:hdmi-status','HDMI']:osPcGraphics.isPC()?['os:pc-3d','3D-Test']:['quality:open','Gameplay'];
     dialog('Grafik & Leistung','',[['os:benchmark',osPcGraphics.isPC()?'2D-Test':'720p-Test'],extra,['dismiss','Zurück']],screen);
     const root=$('#os-hardware');
     // Keep the three controls on one line even on a narrow portrait display.
     for(const button of root.parentElement.querySelectorAll('.actions button'))button.style.paddingInline='min(2vw,1.05em)';
     stats(root,data);watch(root);
   });
 }

 // Fixed load in the same 2D canvas used by integrated titles. Samples belong
 // only to this test, never to a game, an external emulator or a GPU driver.
 function benchmark(){
   dialog('720p-Test · 2D-Menü','Eine Sekunde Aufwärmen, dann acht Sekunden Messung.'+
     (osVideoDriver.pi(hub.profile())?' Dieser Test ist unabhängig vom 3D-Test unter Videotreiber.':''),
     [['os:hardware','Abbrechen']],'<div id="os-bench"><canvas width="1280" height="720"></canvas><progress max="9000" value="0"></progress></div>');
   const box=$('#os-bench'),canvas=box.querySelector('canvas'),bar=box.querySelector('progress');
   const ctx=canvas.getContext('2d',{alpha:false});
   let first,previous,timeout,frame;
   const times=[];
   function finish(message){
     clearTimeout(timeout);
     cancelAnimationFrame(frame);
     document.removeEventListener('visibilitychange',hidden);
     if(!box.isConnected)return;
     dialog('720p-Test · 2D-Menü',message,[['os:hardware','Zur Übersicht'],['os:benchmark','Wiederholen'],['dismiss','Fertig']]);
   }
   function hidden(){if(document.hidden)finish('Test unterbrochen. Lass das Fenster während der Messung geöffnet.')}
   if(!ctx)return finish('Die Zeichenfläche ist nicht verfügbar.');
   document.addEventListener('visibilitychange',hidden);
   const bg=ctx.createRadialGradient(640,360,0,640,360,730);
   bg.addColorStop(0,'#1c3559');bg.addColorStop(1,'#080e20');
   function draw(now){
     if(!box.isConnected)return finish();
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
     frame=requestAnimationFrame(draw);
   }
   // A stalled graphics context can stop rAF without a visibility change.
   timeout=setTimeout(()=>finish('Zu lange keine Bilder. Bitte den 2D-Menütest wiederholen.'),15000);
   frame=requestAnimationFrame(draw);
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
     const back=[osPcGraphics.isPC()?'os:pc-graphics':'os:hardware','Zurück'];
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
 return {view,sync,jump,move,hardware,manager,benchmark,hdmi,hdmiOptions};
})();
