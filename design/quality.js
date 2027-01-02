/* Device-local launch checks, personal ratings and actual in-game measurements. */
window.ZQuality=({host,hub,android,get,all,dialog,read,write,btn,esc,show,close,run,online,canPlay,emulatorState})=>{
 const modes={auto:'Automatisch',eco:'Akku',balanced:'Ausgewogen',performance:'Leistung'};
 const ratings={unknown:'Ungetestet',good:'Läuft flüssig',ok:'Mit Einschränkungen',bad:'Läuft nicht'};
 const routes={auto:'Automatisch',local:'Lokal',cloud:'Cloud'};
 const device=()=>{const p=hub.profile();return [host(),p.os,p.arch,p.model,p.ramMiB].join('|')};
 const keyForDevice=()=> 'play08.'+device();
 let playing='',sample=null,network=null,probeTimer,testing=false,probeId=0;
 const load=id=>{const data=read(id,{});return data&&typeof data==='object'&&!Array.isArray(data)?data:{}};
 const recordFor=id=>load(keyForDevice()+'.title.'+id);
 const profile=()=>load(keyForDevice());
 const status=()=>{try{return JSON.parse(android.status())||{}}catch{return {}}};
 function settings(id=playing) {
   const global=profile(), local=id?recordFor(id):{};
   const chosen=Object.hasOwnProperty.call(modes,local.mode)?local.mode:global.mode||'auto';
   const p=hub.profile(), s=status();
   const low=s.powerSave||(s.battery>=0&&s.battery<=15&&!s.charging)||s.thermal>=3;
   const high=(p.ramMiB>=8192&&p.refresh>60&&(s.thermal??-1)<2);
   const mode=chosen==='auto'?(low?'eco':high?'performance':'balanced'):modes[chosen]?chosen:'balanced';
   const automatic=chosen==='auto'&&host()==='linux';
   let limit={eco:30,balanced:60,performance:120}[mode];
   if(automatic&&Number.isFinite(p.refresh)&&p.refresh>=24&&p.refresh<=360){
     const hz=Math.round(p.refresh);
     limit=hz/Math.ceil(hz/limit);
   }
   return {mode,automatic,metrics:global.metrics===true,limit};
 }
 function begin(id){playing=id;sample=null}
 function record(fps,p95){
   if(!playing||![fps,p95].every(Number.isFinite)||fps<0||fps>500||p95<0)return;
   if(!sample)sample={n:0,sum:0,worst:0};
   sample.last={fps,p95};
   sample.n++;sample.sum+=fps;sample.worst=Math.max(sample.worst,p95);
 }
 function end(){
   if(playing&&sample)write(keyForDevice()+'.title.'+playing,{...recordFor(playing),last:{
     fps:Math.round(sample.sum/sample.n),p95:Math.round(sample.worst*10)/10,intervals:sample.n
   }});
   playing='';sample=null;
 }
 // The same scan drives the local filter, tile, game profile and start action.
 // An executable or core proves a launch route, never a particular frame rate.
 function readiness(a){
   if(host()!=='linux'||!isGame(a))return null;
   const fit=window.zockoCompatibility?.(a,hub.profile());
   const state=(kind,label,note,local=false)=>({
     kind,label:fit?.warning&&(local||kind==='setup')?fit.warning:label,
     note:fit?note+' '+fit.note:note,local
   });
   const internal=()=>state('builtin','Integriert','GALAXIO startet das Spiel direkt auf diesem Gerät.',true);
   if(a.id==='jet'||a.kind==='Offline')return internal();
   if(a.system){
     if(a.available===false)return state('missing','Datei fehlt','Wähle die Spieldatei erneut aus.');
     const {selected,missingCore}=emulatorState(a);
     if(!selected)return missingCore
       ?state('missing','Einrichtung fehlt','Prüfe die Einrichtung dieser Konsole.')
       :state('missing','Nicht verfügbar','Dieses Dateiformat ist hier nicht spielbar.');
     if(selected.id==='internal')return internal();
     if(a.system==='psx'&&selected.core?.startsWith('mednafen_psx'))
       return state('check','BIOS prüfen',selected.name+' benötigt ein eigenes PlayStation-BIOS.',true);
     if(selected.core==='play')return state('check','Experimentell','PlayStation 2 ist experimentell.',true);
     return state('installed','Bereit','Start über '+selected.name+'. Je nach Spiel kann Firmware erforderlich sein.',true);
   }
   if(a.localId||a.isGame){
     const client=a.localId?'Steam':a.kind;
     if(a.zockoLocal)return state(a.available?'installed':'missing',a.available?client+' · bereit':'Voraussetzung fehlt',a.note,a.available);
     if(hub.profile().steamArm&&client==='Steam')return state('check','Steam · ARM-Test','Installiert. Windows-Titel brauchen ARM64-Proton, Linux-x86-Spiele eine passende FEX-Umgebung.',true);
     return state('installed',client+' · installiert','GALAXIO hat die Installation erkannt. Teste den Start und die Leistung auf diesem Gerät.',true);
   }
   const nativeOption=window.zockoGames?.linuxOption?.(a);
   if(nativeOption){
     const local=nativeOption.installed;
     return {kind:local?'installed':'setup', label:nativeOption.button[1], local,
       note:'Die Linux-Fassung für GALAXIO benötigt kein Steam-Konto. Die Installation prüft den freien Speicher.'};
   }
   if(a.steamId&&hub.profile().steamArm)return state('setup','Steam · ARM-Test','Prüfe für diesen Titel die Grafikvoraussetzungen und die passende Übersetzung. Die Installation ist experimentell.');
   if(a.steamId&&hub.profile().arch==='x86_64'){
     if(!hub.native(get('app_steam')))return state('setup','Steam einrichten','Richte Steam ein und prüfe dort die Systemanforderungen.');
     return state('setup','Über Steam installieren',a.compatibility?'Prüfe vor der Installation die Proton-Kompatibilität.':'Prüfe vor der Installation die Linux-Systemanforderungen.');
   }
   if(a.kind==='Stream')return state('cloud','Nur Cloud','Für dieses Gerät ist nur der Cloud-Zugang hinterlegt.');
   return state('missing','Kein lokaler Start',a.steamId?(window.zockoGames?'Unter Lokal spielen kannst du die Unterstützung für Steam auf diesem Gerät prüfen.':'Für dieses System ist kein passender Steam-Client eingerichtet.'):'Für dieses Gerät ist keine lokale Fassung hinterlegt.');
 }
 function caption(result,text){
   return '<small'+(result?' data-readiness="'+result.kind+'" title="'+esc(result.note)+'"':'')+'>'+esc(text)+'</small>';
 }
 function capabilities(a){
   return {local:readiness(a)?.local??(!!a&&(a.kind==='Offline'||a.id==='jet'||a.localId||a.isGame||a.system&&canPlay(a))),
           cloud:a?.kind==='Stream'};
 }
 function preferred(a){
   const {local,cloud}=capabilities(a),pref=recordFor(a.id).route;
   if(cloud&&online()&&(pref==='cloud'||!local))return 'cloud';
   return local?'local':cloud?'offline':'none';
 }
 const isGame=a=>a&&(a.id==='jet'||a.isGame||a.system||a.localId||a.kind==='Stream'||a.kind==='Titel');
 function label(a){
   const saved=recordFor(a.id);
   return ratings[saved.rating]||ratings.unknown;
 }
 function overview(){
   const p=hub.profile(),s=status(),cfg=profile(),now=settings('');
   const spec=[host()==='browser'?'Vorschau':'',p.model||p.os,p.soc&&p.soc!=='unknown'?p.soc:p.arch,p.ramMiB?Math.round(p.ramMiB/102.4)/10+' GiB':'',p.refresh?p.refresh+' Hz':''].filter(Boolean).join(' · ');
   const current=cfg.mode||'auto';
   const facts=[['Gerät',spec],['Aktiv',modes[now.mode]],['Jetstrom','bis '+now.limit+' FPS'],['Retro',now.mode==='eco'?'30 Bilder/s · Originaltempo':'Originaltempo']];
   if(android&&s.thermal>=0)facts.push(['Wärmelast',s.thermal>=3?'Hoch':s.thermal>=1?'Erhöht':'Normal']);
   if(android&&s.battery>=0)facts.push(['Akku',s.battery+' %'+(s.powerSave?' · Sparmodus':'')]);
   dialog('Gameplay','Automatik berücksichtigt Akku, Wärmelast und Display, soweit das Gerät sie meldet. Profile wirken beim nächsten Start eines integrierten Spiels.',
     [...Object.entries(modes).map(([v,n])=>['quality:mode:'+v,(v===current?'✓ ':'')+n]),
      ['quality:metrics','FPS-Anzeige · '+(now.metrics?'An':'Aus')],['quality:list','Spielprofile'],['quality:network','Streaming testen'],['dismiss','Fertig']],
     factsHTML(facts));
 }
 const factsHTML=facts=>'<div class="facts">'+facts.map(([k,v])=>'<div><small>'+esc(k)+'</small><strong>'+esc(String(v))+'</strong></div>').join('')+'</div>';
 function deviceInfo(){
   const p=hub.profile(), screen=window.screen,cv=document.createElement('video');
   const data=[['System',host()==='android'?'Android':host()==='linux'?'Linux':'Vorschau'],['Gerät',p.model||'Browser'],
     ['CPU',[p.soc||p.arch,p.cores||navigator.hardwareConcurrency?(p.cores||navigator.hardwareConcurrency)+' Threads':''].filter(Boolean).join(' · ')||'Unbekannt'],
     ['RAM',p.ramMiB?Math.round(p.ramMiB/102.4)/10+' GiB':'Unbekannt'],
     ['Display',p.width?p.width+' × '+p.height+' · '+p.refresh+' Hz':screen.width+' × '+screen.height+' CSS-Pixel'],
     ['H.264',cv.canPlayType('video/mp4; codecs="avc1.42E01E"')?'Gemeldet':'Unbestätigt'],
     ['Verbindung',online()?'Netz verfügbar':'Offline']];
   try{
     const gl=document.createElement('canvas').getContext('webgl'),ext=gl?.getExtension('WEBGL_debug_renderer_info');
     if(gl)data.push(['Grafik',String(gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL||gl.RENDERER)).slice(0,100)]);
     gl?.getExtension('WEBGL_lose_context')?.loseContext();
   }catch{}
   dialog('Gerätetest','Die Werte bleiben auf diesem Gerät. Treiber können Details zur Grafik verbergen.',
     [['quality:open','Gameplay'],['quality:network','Streaming testen'],['dismiss','Schließen']],factsHTML(data));
 }
 function list(page=0){
   const items=all().filter(isGame)
     .sort((a,b)=>Number(b.kind==='Offline')-Number(a.kind==='Offline'));
   const index=Math.max(0,Math.min(Math.ceil(items.length/10)-1,page||0));
   dialog('Spielprofile',host()==='linux'?'GALAXIO zeigt, wie ein Spiel auf diesem Gerät startet. Für Messwerte und eigene Tests wähle ein Spiel oder drücke in der Bibliothek Select.':'Bewertungen sind deine persönlichen Einträge für dieses Gerät. Wähle ein Spiel oder drücke in der Bibliothek Select.',
     [...items.slice(index*10,index*10+10).map(a=>['quality:title:'+a.id,a.name+' · '+(readiness(a)?.label||label(a))]),
       ...(index?[['quality:list:'+(index-1),'‹ Vorherige']]:[]),
       ...(items.length>(index+1)*10?[['quality:list:'+(index+1),'Weitere ›']]:[]),
       ['quality:open','Zurück'],['dismiss','Schließen']]);
 }
 function title(a){
   if(!isGame(a))return show('Wähle zuerst ein Spiel aus.');
   const v=recordFor(a.id), cap=capabilities(a), route=preferred(a);
   const check=readiness(a);
   const gpu=typeof window.zockoGameGPU==='function'&&check&&(check.local||check.kind==='setup');
   const internal=check?check.kind==='builtin':a.id==='jet'||a.kind==='Offline'||a.system&&['nes','gb','chip8','schip','gba','gbc','sms','gamegear','sg1000'].includes(a.system);
   const info=[['Startweg',({local:'Lokal',cloud:'Cloud-Seite',none:'Kein Direktstart',offline:'Offline'})[route]],['Eigener Test',label(a)]];
   if(check){
     info.unshift([hub.profile().model||'Dieses Gerät',check.label]);
   }
   if(internal&&v.last&&Number.isFinite(v.last.fps)&&Number.isFinite(v.last.p95))info.push(['Letzter Lauf · '+(v.last.intervals||1)+' Messungen',v.last.fps+' FPS · P95 max. '+v.last.p95+' ms']);
   if(internal)info.push(['Profil',modes[settings(a.id).mode]]);
   const actions=[];
   const nativeOption=!a.localId&&window.zockoGames?.linuxOption?.(a);
   if(nativeOption)actions.push(nativeOption.button);
   else if(cap.local||cap.cloud&&online())actions.push(['quality:play:'+a.id,check&&route==='cloud'?'Cloud öffnen':'Spielen']);
   if(check&&a.system&&/^(rom|pack):/.test(a.id))actions.push(['retro:options:'+a.id,'Spieloptionen']);
   if(window.zockoGames)actions.push(...window.zockoGames.options(a,internal));
   if(window.zockoGames&&a.steamId&&hub.profile().arch==='arm64')actions.push(['games:arm','Steam für ARM64 prüfen']);
   if(!nativeOption&&check?.kind==='setup')actions.push(['book:details:'+a.id,'Installation prüfen']);
   if(internal)actions.push(['quality:setmode:'+a.id,'Profil · '+(modes[v.mode]||'Gerätestandard')]);
   if(cap.local&&cap.cloud)actions.push(['quality:route:'+a.id,'Bevorzugt · '+(routes[v.route]||routes.auto)]);
   actions.push(['quality:rate:'+a.id,'Test eintragen'],['quality:list','Alle Spiele'],['dismiss','Schließen']);
   const facts=window.ZGameFacts?.(a);
   const note=check?.note||'Automatik bevorzugt lokal spielbare Titel. Ein Cloud-Link belegt weder Lizenz noch Kompatibilität. Messungen gelten nur für das integrierte Spiel.';
   const detail=[facts?.description,!note.includes('Steam-Minimum')&&facts?.need].filter(x=>x&&!note.includes(x)).join(' · ');
   dialog(a.name,[detail,note].filter(Boolean).join(' '),actions,
     factsHTML(info)+(gpu?'<div id="game-gpu" hidden></div>':''));
   if(gpu)window.zockoGameGPU();
 }
 function networkPanel(){
   const note=testing?'Antwortzeiten werden gemessen …':network||'Sechs HTTPS-Anfragen an www.xbox.com. Gemessen wird die Antwortzeit der Website. Spiele-Server, Paketverlust und Eingabeverzögerung können davon abweichen.';
   const available=host()!=='browser'&&online()&&!testing;
   dialog('Streaming testen',note+(host()==='browser'?' Die Messung läuft in der App.':!online()?' Du bist offline.':''),
     [...(available?[['quality:probe','Messung starten']]:[]),['quality:open','Gameplay'],['dismiss','Schließen']],'<span id="quality-network"></span>');
 }
 function probeResult(ms){
   if(!testing)return;
   clearTimeout(probeTimer);testing=false;
   const ok=Array.isArray(ms)?ms.filter(v=>Number.isFinite(v)&&v>=0):[];
   const jitter=ok.slice(1).reduce((sum,v,i)=>sum+Math.abs(v-ok[i]),0)/Math.max(1,ok.length-1);
   network=ok.length>=2?'Xbox-Website · '+ok.length+' von 6 Antworten. Ø '+Math.round(ok.reduce((s,n)=>s+n,0)/ok.length)+' ms. Mittlere Schwankung '+Math.round(jitter)+' ms. Kein Spielserver-Ping.':'Zu wenige Antworten. Die Website oder die Verbindung ist nicht erreichbar.';
   if(document.getElementById('quality-network'))networkPanel();
 }
 async function startProbe(){
   if(testing||!online()||host()==='browser')return;
   testing=true;networkPanel();const id=++probeId;
   probeTimer=setTimeout(()=>probeResult([]),35000);
   try {
     if(android){if(!android.probe())probeResult([]);return}
     const results=[];
     for(let i=0;i<6;i++){
       const start=performance.now(),abort=new AbortController(),timer=setTimeout(()=>abort.abort(),3500);
       try{
         await fetch('https://www.xbox.com/',{method:'HEAD',credentials:'omit',mode:'no-cors',cache:'no-store',redirect:'manual',signal:abort.signal,referrerPolicy:'no-referrer'});
         results.push(Math.round(performance.now()-start));
       }catch{results.push(-1)}finally{clearTimeout(timer)}
     }
     if(id===probeId)probeResult(results);
   }catch{probeResult([])}
 }
 function action(key){
   const [cmd,...args]=key.split(':'),id=args.join(':'),a=get(id);
   if(cmd==='open')return overview();
   if(cmd==='device')return deviceInfo();
   if(cmd==='network')return networkPanel();
   if(cmd==='probe')return startProbe();
   if(cmd==='list')return list(Number(id));
   if(cmd==='mode'||cmd==='metrics'){
     const p=profile();
     if(cmd==='mode'&&Object.hasOwnProperty.call(modes,id))p.mode=id;else if(cmd==='metrics')p.metrics=!p.metrics;
     write(keyForDevice(),p);return overview();
   }
   if(cmd!=='persist'&&!isGame(a))return;
   if(cmd==='play'){close();return run(id,true)}
   const choices={rate:ratings,setmode:{default:'Gerätestandard',...modes},route:routes};
   if(Object.hasOwnProperty.call(choices,cmd))return dialog(a.name,cmd==='rate'?'Wie lief das Spiel bei deinem Test?':'Wähle die Einstellung für dieses Spiel.',
     [...Object.entries(choices[cmd]).map(([v,t])=>['quality:persist:'+cmd+':'+v+':'+id,t]),['quality:title:'+id,'Zurück']]);
   if(cmd==='persist'){
     const [kind,value,...rest]=args,target=rest.join(':');
     if(!Object.hasOwnProperty.call(choices,kind)||!Object.hasOwnProperty.call(choices[kind]||{},value)||!isGame(get(target)))return;
     const v=recordFor(target);
     v[({rate:'rating',setmode:'mode',route:'route'})[kind]]=value;
     write(keyForDevice()+'.title.'+target,v);
     return title(get(target));
   }
   return title(a);
 }

 return {settings,preferred,action,overview,record,begin,end,lastSample:id=>playing===id?sample?.last:null,probeResult,host,isGame,label,readiness,caption};
};
