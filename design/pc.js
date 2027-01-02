/* Windows games on x86-64 desktops. The demo has no native API or file access. */
window.ZPC=({host,hub,btn,esc,ico,dialog,close,run,call,refresh,render,show,logged,enter,leave,active})=>{
 const demo=()=>host()==='browser';
 const allowed=()=>hub.profile().os==='linux'&&hub.profile().arch==='x86_64'&&(demo()||host()==='linux');
 const names={flatpak:'Flatpak',flathub:'Flathub',steam:'Steam',proton:'Proton',heroic:'Heroic',wine:'Wine',picker:'Zenity',chiaki:'chiaki-ng',moonlight:'Moonlight'};
 const effects={
   chiaki:'chiaki-ng über Flathub installieren und öffnen. Kopple im Client deine PS4 oder PS5. Für eine Konsole kannst du dort Auto Connect aktivieren.',
   moonlight:'Moonlight über Flathub installieren und öffnen. Kopple darin deinen PC mit Sunshine.',
   flatpak:'Flatpak und Abhängigkeiten über die Systempaketverwaltung installieren.',
   flathub:'Die Flathub-Quelle für dein Benutzerkonto hinzufügen.',
   steam:'Steam als Community-Paket von Flathub für dein Konto installieren.',
   heroic:'Heroic von Flathub für dein Konto installieren.',
   wine:'Wine und bei Bedarf Zenity samt Abhängigkeiten über die Systempaketverwaltung installieren.',
   picker:'Zenity für die Dateiauswahl über die Systempaketverwaltung installieren.',
   proton:'Die Installation von Proton Experimental in Steam anfragen. Melde dich dort an und bestätige den Download.'
 };
 const steps={chiaki:['flatpak','flathub','chiaki'],moonlight:['flatpak','flathub','moonlight'],steam:['flatpak','flathub','steam'],proton:['flatpak','flathub','steam','proton'],
   heroic:['flatpak','flathub','heroic'],wine:['wine'],picker:['picker']};
 const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 const wineId=id=>/^wine:[a-f0-9]{32}$/.test(id);
 const ids=['steam','proton','heroic','wine'];
 let state,win,running=false,loading=false,error='',message='',confirmed=[],ticket=0,pairing='';
 function example(){
   const tools={};
   for(const id of Object.keys(names))tools[id]={installed:['steam','flatpak','flathub','picker'].includes(id),available:true};
   state={tools,busy:false,supported:true,vulkan:'hardware',job:{}};
   win={games:[],wine:false,picker:true};message='';error='';
 }
 const has=id=>!!state?.tools?.[id]?.installed;
 const busy=()=>loading||running||state?.busy||win?.busy;
 const draw=()=>{if(active())render(true)};
 const actionButton=(id,label,style='plain')=>btn('pc:'+id,label,'pc-btn '+style);
 const cardInfo={
   steam:['steam','Steam','Spiele aus deiner Steam-Bibliothek.','Steam öffnen'],
   proton:['proton','Proton','Windows-Spiele über Steam starten.','In Steam nutzen'],
   heroic:['heroic','Heroic','Epic Games, GOG und Amazon Games.','Heroic öffnen'],
   wine:['wine','Wine','Eigene Windows-Spiele als EXE.','EXE hinzufügen']
 };
 function card(id){
   const [ic,name,desc,open]=cardInfo[id],ready=has(id);
   const target=ready?'use:'+id:'plan:'+id;
   const pending=running&&state.job?.action===id&&state.busy;
   const label=pending?'Läuft …':ready?open:'Einrichten';
   return '<section class="pc-card pc-'+id+'"><div class="pc-top"><b>'+ico(ic)+'</b><span class="'+(ready?'pc-ready':'')+'">'+
     (pending?'In Arbeit':ready?'Erkannt':'Fehlt')+'</span></div><h3>'+name+'</h3><p>'+desc+'</p><div>'+
     actionButton(target,label)+(btn('pc:info:'+id,ico('info')+'<span>Info zu '+name+'</span>','pc-info'))+'</div></section>';
 }
 function wineGame(g){
   const id=g.id;
   return '<div class="pc-game"><strong>'+esc(g.name)+'</strong><div>'+
      (g.ready?actionButton('play:'+id,'Spielen','main'):'')+actionButton('select:'+id,g.ready?'EXE ändern':'Spiel-EXE wählen')+
      actionButton('forget:'+id,'Verknüpfung lösen')+'</div></div>';
 }
 function view(){
   const p=hub.profile();
   const title='<div class="section pc-title"><h2>Windows-Spiele auf Linux</h2>'+actionButton('back',ico('arrow')+' Zurück','pc-back')+'</div>';
   const missing=ids.filter(id=>!has(id));
   if(has('wine')&&!has('picker'))missing.push('picker');
   let note=demo()?'Simulation · Änderungen bleiben in der Vorschau.':'';
   const vulkan={hardware:'Vulkan-GPU erkannt',software:'Vulkan nur per CPU',unknown:'Vulkan ungeprüft'};
   const head='<div class="pc-head"><div><strong>'+(demo()?'Vorschau · Linux-PC':'Linux-PC')+'</strong><small>x86-64'+
     (demo()?' · 16 GiB RAM':p.ramMiB?' · '+(p.ramMiB/1024).toLocaleString('de-DE',{maximumFractionDigits:1})+' GiB RAM':'')+
     (state?' · '+esc(vulkan[state.vulkan]||vulkan.unknown):'')+'</small></div><div>'+
     (state?.supported&&missing.length?actionButton('plan:all','Fehlende einrichten','main'):'')+
     actionButton('refresh',ico('refresh')+(demo()?' Zurücksetzen':' Neu prüfen'))+'</div></div>';
   const msg=error||message||(loading?'PC wird geprüft …':state?.reason||state?.job?.message||win?.error||win?.message);
   const tools=state?.supported?'<div class="pc-tiles">'+ids.map(card).join('')+'</div>':'';
   const ready=state?.supported&&has('wine');
   const own=!ready&&!win?.games?.length?'':'<section class="pc-owned"><div><h3>Eigene Windows-Spiele</h3>'+
     (ready?(win?.picker?actionButton('install','Installer wählen')+actionButton('portable','Portable EXE wählen'):
     actionButton('plan:picker','Dateiauswahl einrichten')):'')+'</div>'+
     (win?.games||[]).filter(g=>wineId(g.id)).map(wineGame).join('')+'</section>';
   return title+'<div class="pc-scroll"><div class="pc-wrapper">'+head+
     (note||msg?'<div role="status" class="pc-message'+(error?' pc-error':'')+'">'+esc([note,msg].filter(Boolean).join(' '))+'</div>':'')+
     tools+own+'<div class="pc-foot"><p>Ob ein Spiel läuft, hängt auch von Grafiktreibern und Anti-Cheat ab. Für Steam-Spiele findest du in der Bibliothek Berichte bei ProtonDB.</p>'+
     actionButton('library','Spiele suchen '+ico('arrow'))+'</div></div></div>';
 }
 async function request(endpoint,action){
   if(host()!=='linux'||!allowed())throw Error('Nur in der Linux-App verfügbar.');
   const data=await call(endpoint,action?{action}:undefined);
   if(!data.ok)throw Error(data.error||'Vorgang fehlgeschlagen.');
   return data;
 }
 async function poll(endpoint,action){
   let data;
   do{
     if(data)await sleep(1150);
     data=await request(endpoint,data?undefined:action);
     if(endpoint==='pc')state=data;else win=data;
     if(data.busy){
       const next=endpoint==='pc'?data.job.message:data.message;
       if(next!==message){message=next;draw()}
     }
   }while(data.busy);
   return data;
 }
 async function scan(reset=false){
   if(loading||running||!allowed())return;
   if(demo()){if(!state||reset)example();draw();return}
   loading=true;error=message='';draw();
   try{
     state=await poll('pc');
     win=await poll('wine');
     message=win.error||win.message||state.job.message;
     if((state.job.state==='error'&&!win.message)||win.error)error=win.error||state.job.message;
     await refresh();
   }catch(e){error=e.message||'Prüfung fehlgeschlagen.'}
   finally{loading=false;draw()}
 }
 function plan(id){
   const list=[],skip=[];
   for(const key of id==='all'?['heroic',has('wine')?'picker':'wine','proton']: [id]){
     if(!Object.hasOwnProperty.call(steps,key)||has(key))continue;
     // Resolve dependencies only for the chosen app. Native Steam needs no Flatpak or Flathub.
     const required=(key==='proton'&&has('steam')?['proton']:steps[key]).filter(k=>!has(k));
     const first=state.tools[required[0]];
     if(!demo()&&!first?.available){
       skip.push(names[key]+' – '+(first?.reason||'Bitte in der Paketverwaltung prüfen.'));
       continue;
     }
     for(const step of required)if(!list.includes(step))list.push(step);
   }
   return {list,skip};
 }
 function review(id,remote=false){
   const {list,skip}=plan(id);
   if(!list.length)return dialog('Einrichtung prüfen',skip.join(' ')||'Schon eingerichtet. Prüfe den PC bei Bedarf erneut.');
   const notice=demo()?'Nur zur Vorschau. Es werden keine Dateien geladen oder installiert.':
     'GALAXIO führt die angezeigten Schritte nacheinander aus. Bestätige Systemänderungen im Linux-Dialog. Bei einem Fehler bleiben abgeschlossene Schritte erhalten.';
   const details=(remote&&id==='steam'?'<p>Steam wird nach der Installation zur Kopplung geöffnet.</p>':'')+'<ol class="pc-steps">'+list.map(key=>'<li>'+esc(effects[key])+'</li>').join('')+'</ol>'+(skip.length?'<p>Separat einrichten</p><ul>'+skip.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul>':'');
   confirmed=list;pairing=remote?id:'';
   dialog('Einrichtung prüfen',notice,[['pc:confirm:'+(++ticket),demo()?'Simulieren':'Einrichtung starten'],['dismiss','Abbrechen']],details);
 }
 async function install(){
   const list=confirmed,remote=pairing;confirmed=[];pairing='';close();running=true;error=message='';draw();
   try{
     for(const id of list){
       if(has(id))continue;
       if(!active())throw Error('Weitere Schritte pausiert. Öffne die Einrichtung erneut.');
       if(demo()){
         message=names[id]+' · Simulation …';draw();await sleep(370);
         state.tools[id].installed=true;win.wine=has('wine');
       }else{
         const step=state.tools[id];
         if(!step?.available)throw Error(step?.reason||'Bitte neu prüfen.');
         await poll('pc',id);
         if(state.job?.action!==id||state.job.state!=='done')throw Error(state.job.message||'Installation abgebrochen.');
         if(id!=='proton'&&!has(id))throw Error(names[id]+' fehlt noch. Prüfe den PC erneut.');
         if(id==='wine'||id==='picker')win=await request('wine');
       }
     }
     if(remote&&has(remote)&&active()){
       await refresh();leave(false);
       if(!demo())await run(remote);
     }
     message=demo()?'Simulation abgeschlossen. Dein Gerät blieb unverändert.':state.job.message;
   }catch(e){error=e.message||'Einrichtung unterbrochen.'}
   finally{if(!demo())await refresh();running=false;draw();if(!active())show(error||message)}
 }
 function info(id){
   const help={
     steam:'Melde dich in Steam an. Öffne dann die GALAXIO-Bibliothek und wähle Installieren. Spiele und Lizenzen verwaltest du in Steam.',
     proton:'Steam wählt für viele Spiele automatisch Proton. Falls nötig, öffne in Steam die Eigenschaften des Spiels und wähle unter Kompatibilität eine Proton-Version. „Erkannt“ bedeutet, dass eine Version installiert ist.',
     heroic:'Melde dich in Heroic bei Epic, GOG oder Amazon an und installiere dein Spiel dort. Heroic verwaltet eigene Wine- und Proton-Versionen. Danach in GALAXIO die Bibliothek neu laden.',
     wine:'Wähle einen vertrauenswürdigen EXE-Installer und installiere auf Laufwerk C. Danach wählst du die EXE des Spiels aus. Portable Spiele kannst du direkt verknüpfen. Für jedes Spiel nutzt GALAXIO einen eigenen Wine-Ordner. Ältere Spiele können zusätzliche 32-Bit-Pakete benötigen. Wine schützt deine persönlichen Dateien nicht vor fremden Programmen.'
   };
   if(help[id])dialog(names[id],help[id]);
 }
 async function wine(action,id){
   if(busy())return show('Bitte den laufenden Vorgang abwarten.');
   if(demo())return dialog('Windows-Spiel hinzufügen','In der Linux-App öffnet sich hier die Dateiauswahl. Wähle nur vertrauenswürdige EXE-Dateien. Die Vorschau greift nicht auf deine Dateien zu.');
   if(id&&!wineId(id))return;
   running=true;error=message='';draw();
   try{
     win=await poll('wine',action+(id?':'+id:''));
     if(win.error)throw Error(win.error);
     if(action==='play')logged(id);
     message=win.message;
   }catch(e){error=e.message||'Wine ist nicht verfügbar.'}
   finally{
     await refresh();running=false;
     if(active())draw();
     else{render(true);if(error)dialog('Wine',error,[['pc:open','PC einrichten'],['dismiss','Schließen']]);else if(message)show(message)}
   }
 }
 async function action(key){
   const [cmd,arg,token]=key.split(':'),id=arg+':'+token;
   if(cmd==='remote'&&['chiaki','moonlight','steam'].includes(arg)&&allowed()){
     if(running||loading)return show('Bitte die aktuelle Prüfung abwarten.');
     close();enter();await scan();
     if(!active()||!state?.supported||busy())return;
     if(has(arg)){leave(false);return demo()?show('Vorschau · Client bereit.'):run(arg)}
     return review(arg,true);
   }
   if(cmd==='open'){
     if(host()==='browser'&&!allowed())hub.preview('pc');
     if(!allowed())return;
     close();enter();return scan();
   }
   if(!allowed()||!active())return;
   if(cmd==='back'||cmd==='library')return leave(cmd==='library');
   if(cmd==='info')return info(arg);
   if(cmd==='refresh'&&!running&&!loading)return scan(true);
   if(busy())return show('Bitte den laufenden Vorgang abwarten.');
   if(cmd==='plan'&&state?.supported)return review(arg);
   if(cmd==='confirm'&&String(ticket)===arg&&confirmed.length)return install();
   if(cmd==='use'&&has(arg)){
     if(arg==='proton')return info(arg);
     if(demo()&&arg!=='wine')return info(arg);
     if(arg==='wine')return win?.picker?wine('install'):review('picker');
     if(['steam','heroic'].includes(arg))return run('app_'+arg);
   }
   if(cmd==='install'||cmd==='portable')return wine(cmd);
   if(!wineId(id))return;
   if(cmd==='forget')return dialog('Verknüpfung lösen?','Die Spieldateien und der Wine-Ordner bleiben auf deinem PC. Zum Spielen musst du das Spiel erneut einbinden.',[['dismiss','Abbrechen'],['pc:remove:'+id,'Verknüpfung lösen']]);
   if(cmd==='remove'){close();return wine('forget',id)}
   if(cmd==='play'||cmd==='select')return wine(cmd,id);
 }
 return {action,view,scan,allowed,working:()=>running,play:id=>wine('play',id)};
};
