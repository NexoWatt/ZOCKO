// ZOCKO OS controls all entry points. External programs only run on explicit action.
const osRoom=(()=>{
 const title=id=>id==='chiaki'?'PlayStation · PS4 und PS5':'Gaming-PC';
 const manages=id=>id==='chiaki'||id==='moonlight';
 const names={moonlight:'Gaming-PC',chiaki:'PS4 / PS5',dolphin:'GameCube / Wii',retroarch:'Retro-Konsolen',
              ppsspp:'PlayStation Portable',pcsx2:'PlayStation 2',duckstation:'PlayStation'};
 const label=a=>Object.hasOwn(names,a.id)?names[a.id]:a.kind==='Emulator'?'Retro-Konsolen':a.name;
 const field=(id,caption,value)=>'<button data-action="room:'+id+'" class="plain room-field"><span>'+
   esc(caption)+'</span><b>'+esc(value)+'</b>'+ico('arrow')+'</button>';
 const controls=[['os:bt','Controller'],['test','Tasten testen'],['os:audio','Ton']];
 const dismiss=['dismiss','Zurück'];
 const open=id=>'room:open:'+id;
 let pendingPair=null;
 let client='',draft={},devices=[],current={},busy=false;
 function consolePanel(app){
   const a=get(app);
   if(a?.kind!=='Emulator')return;
   const matching=systems.filter(s=>s.emulators?.includes(app));
   const actions=matching.length>5?[['retro:systems','Alle Konsolen']]:matching.map(s=>['retro:system:'+s.id,s.name]);
   const dolphin=app==='dolphin';
   dialog(label(a),dolphin?'ZOCKO startet dein Spiel im Vollbild. Die Nutzungsstatistik ist dabei aus.':
     'Wähle ein System oder passe Controller und Ton an. Grafik und Startoptionen findest du direkt beim Spiel.',
     [...actions,...controls,['os:roms','Spiele übertragen'],['os:rom-drive','USB-Spielespeicher'],
      ...(!dolphin?[['os:cores-status','Konsolen prüfen']]:[]),dismiss],
     '<div class="room-badge">'+ico('pad')+'<span>'+esc(label(a))+' · Spiele in ZOCKO</span></div>');
 }
 function consoleOptions(s,options){
   // A system may have several compatible backends. Its controls should only
   // appear once, and must stay on the selected console.
   if(!['psx','ps2','psp','gc','wii'].includes(s.id)&&!romApps(s).some(a=>a.native))return;
   if([...nativeGames,...playStationTitles()].some(a=>a.system===s.id&&emulatorChoice(a)))
     options.push(['room:games:'+s.id,'Grafik und Spieloptionen']);
   if(['gc','wii'].includes(s.id)&&get('dolphin')?.native)
     options.push(['retro:configure:dolphin','GameCube / Wii · Startoptionen']);
   options.push(['os:bt','Controller'],['os:audio','Ton'],['os:roms','Spiele übertragen'],['os:rom-drive','USB-Spielespeicher']);
 }
 function games(id){
   const s=system(id);if(!s)return;
   const items=[...nativeGames,...playStationTitles()].filter(a=>a.system===id&&emulatorChoice(a));
   dialog(s.name,'Wähle einen Titel. Das Grafikprofil gilt nur für dieses Spiel.',[['retro:system:'+id,'Zurück']],
     '<div class="os-list">'+items.map(a=>btn('retro:options:'+a.id,'<b>'+esc(a.name)+'</b>'+ico('tune'),'plain')).join('')+'</div>');
 }
 const note=t=>'<div class="room-note">'+esc(t)+'</div>';
 const chiakiKeys='<div class="room-badge">'+ico('pad')+'<span>'+
   '<b>Stick</b> Zeiger bewegen · <b>A/Kreuz</b> Klick · <b>Y/Dreieck</b> Doppelklick auf die Konsole<br>'+
   '<b>View/Share</b> Bildschirmtastatur · <b>L1/R1</b> Feld wechseln<br>'+
   '<b>Start/Options</b> Bestätigen · <b>B/Kreis</b> Zurück · <b>Home</b> zu ZOCKO</span></div>';
 const pcPin='Bestätige die PIN von Moonlight am PC in Sunshine.';
 function panel(message=''){
   const ps=client==='chiaki',pc=!ps,active=current.active;
   const help=['remote:help:'+client,'Anleitung'];
   if(active){
     const setup=['remote-register','remote-pair'].includes(current.mode);
     const label=title(active)+(setup?' · Kopplung':' · Remote Play');
     const next=active==='chiaki'?'Schließe die Kopplung in Chiaki ab.':pcPin;
     return dialog(label,message||(setup?next+' Kehre mit Home zu ZOCKO zurück und wähle „Fenster schließen“.':
       'Die Sitzung ist noch geöffnet. Ein Online-Spiel kann auf dem anderen Gerät weiterlaufen.'),
       [['room:resume','Fortsetzen'],['room:close','Fenster schließen'],[open(client),'Aktualisieren'],dismiss],
       setup&&active==='chiaki'?chiakiKeys:'<div class="room-badge">'+ico(active)+'<span>Bereits geöffnet</span></div>');
   }
   const ready=draft.host&&(pc?draft.app:devices.includes(draft.name));
   const options=[];
   if(ready)options.push(['room:start','Vollbild starten']);
   if(ps)options.push(['room:register',devices.length?'Weitere Konsole koppeln':'Konsole koppeln']);
   else options.push(['room:pair','PC koppeln']);
   if(ready)options.push(['room:save','Ziel merken']);
   if(current.profile?.host)options.push(['room:forget','Ziel vergessen']);
   options.push(help,['os:boost','Netzwerk'],dismiss);
   const knownPC=pc&&draft.host&&(draft.host===current.profile?.host||draft.host===pendingPair?.host);
   const first=ps?(devices.length?'Wähle deine Konsole und gib ihre IPv4-Adresse im Heimnetz ein.':
     'Aktiviere Remote Play auf deiner PlayStation und wähle „Konsole koppeln“.'):
     knownPC?'Wähle den Desktop oder gib unter „Programm“ den Namen aus Sunshine ein.':
     'Gib mit dem Controller die IPv4-Adresse des PCs ein und wähle „PC koppeln“. '+pcPin;
   const target=ps?field('console','Konsole',draft.name||'Noch nicht gekoppelt'):
     field('program','Programm',draft.app||'Namen eingeben')+
     field('profile','Übertragung',draft.profile==='eco'?'720p · 30 FPS · 5 Mbit/s':'Automatisch');
   const hint=ps?'Home (PS oder Guide) bringt dich zu ZOCKO zurück.':
     'Home bringt dich zu ZOCKO zurück. Bei Rucklern teste unter „Übertragung“ 720p.';
   dialog(title(client),message||(current.failed?'Die letzte Verbindung wurde beendet. Prüfe Adresse, Kopplung und Netzwerk.':first),options,
    '<div class="room-fields">'+field('address','IPv4 im Heimnetz',draft.host||'Adresse eingeben')+target+'</div>'+note(hint));
   if(ps&&!devices.length)choose(modal.querySelector('[data-action="room:register"]'));
   else if(ready)choose(modal.querySelector(pc&&!knownPC?'[data-action="room:pair"]':'[data-action="room:start"]'));
 }
 async function load(id,message=''){
   if(!manages(id)||busy)return;
   client=id;busy=true;
   dialog(title(id),'Lokale Einstellungen werden geladen …',[dismiss]);
   const view=modal.firstChild;
   try{
     const r=await hostAPI('os',{action:'remote-status',client:id});
     if(view!==modal.firstChild)return;
     if(!r.ok)throw Error();
     current=r;
     devices=Array.isArray(r.devices)?r.devices:[];
     // Preserve an entered address only for the current pairing flow.
     const saved=(id==='moonlight'&&pendingPair)||r.profile||{};
     draft={host:id==='chiaki'&&!devices.includes(saved.name)?'':saved.host||'',name:devices.includes(saved.name)?saved.name:devices[0]||'',
       app:saved.app||'Desktop',profile:saved.profile==='auto'||(!saved.profile&&hub.profile().arch==='x86_64')?'auto':'eco'};
     panel(message);
   }catch{if(view===modal.firstChild)dialog(title(id),'Gerät konnte nicht geprüft werden.',[[open(id),'Erneut versuchen'],dismiss])}
   finally{busy=false}
 }
 function edit(key,upper=false,previous){
   const addr=key==='host',value=previous??draft[key];
   const chars=addr?'123456789.0':('1234567890'+(upper?'QWERTZUIOPASDFGHJKLYXCVBNM':'qwertzuiopasdfghjklyxcvbnm')+'.-_');
   const pad=Array.from(chars,ch=>btn('room:key:'+ch.codePointAt(0),ch,'plain')).join('')+
    (addr?'':btn('room:key:32','Leer','plain'));
   dialog(addr?'IPv4 im Heimnetz':'Programm auf dem PC',addr?'Die Adresse des anderen Geräts steht in dessen Netzwerkeinstellungen.':'So eingeben, wie der Titel in Sunshine heißt.',
     [['room:accept','Übernehmen'],...(!addr?[['room:shift',upper?'abc':'ABC']]:[]),['room:clear','Leeren'],['room:cancel','Zurück']],
     '<div class="os-entry"><input id="room-text" data-key="'+key+'" data-upper="'+Number(upper)+'" maxlength="'+(addr?15:96)+
     '" aria-label="'+(addr?'IPv4-Adresse':'Programmname')+'" autocomplete="off" spellcheck="false" placeholder="'+(addr?'192.168.1.20':'Desktop')+'">'+
     '<button class="plain" data-action="room:erase" aria-label="Zeichen löschen">⌫</button></div>'+
     '<div class="room-keys'+(addr?' numeric':'')+'">'+pad+'</div>');
   const f=$('#room-text');f.value=value;f.setSelectionRange(value.length,value.length);
   choose(modal.querySelector('.room-keys button'),false);
 }
 function editKey(op,code){
   const f=$('#room-text');if(!f)return;
   if(op==='accept'){draft[f.dataset.key]=f.value.trim();return panel()}
   if(op==='shift')return edit(f.dataset.key,f.dataset.upper!=='1',f.value);
   if(op==='clear'){f.value='';return}
   const value=op==='key'?String.fromCodePoint(Number(code)):'';
   let start=f.selectionStart;
   if(op==='erase'&&start===f.selectionEnd&&start)start-=Array.from(f.value.slice(0,start)).pop().length;
   if(f.value.length+value.length-(f.selectionEnd-start)>f.maxLength)return;
   f.setRangeText(value,start,f.selectionEnd,'end');f.scrollLeft=f.scrollWidth;
 }
 function target(){
   return client==='chiaki'?{action:'remote-ps',host:draft.host,name:draft.name}:
     {action:'remote-stream',host:draft.host,app:draft.app,profile:draft.profile};
 }
 async function send(body){
   if(busy)return;
   busy=true;
   const view=modal.firstChild,id=client;
   try{
     if(['remote-stream','remote-ps'].includes(body.action)&&!await osSessions.guard(id))return;
     const result=await hostAPI('os',body);
     if(view!==modal.firstChild)return;
     if(!result.ok)return panel(result.error||'Start fehlgeschlagen. Prüfe die Eingaben und die Verbindung.');
     if(id==='moonlight'){
       if(body.action==='remote-pair')pendingPair={...draft};
       if(['remote-save','remote-forget','remote-stream'].includes(body.action))pendingPair=null;
     }
     if(body.action==='remote-save'){current.profile={...draft};return panel('Ziel auf diesem Gerät gespeichert.')}
     if(body.action==='remote-forget'){busy=false;return load(id,'Ziel entfernt. Die Kopplung bleibt im Client erhalten.')}
     if(body.action==='remote-close'){close();return show('Schließen angefordert.')}
     if(['remote-stream','remote-ps'].includes(body.action))logged(id);
     close();
   }catch{if(view===modal.firstChild)panel('Verbindung konnte nicht gestartet werden.')}
   finally{busy=false}
 }
 function action(cmd){
   const [op,key]=cmd.split(':');
   if(op==='games')return games(key);
   if(op==='open')return load(key);
   if(!manages(client)||busy)return;
   if(['accept','shift','clear','key','erase'].includes(op))return editKey(op,key);
   if(op==='address')return edit('host');
   if(op==='program')return edit('app');
   if(op==='profile'){draft.profile=draft.profile==='eco'?'auto':'eco';panel();return choose(modal.querySelector('[data-action="room:profile"]'),false)}
   if(op==='console'){
     if(!devices.length)return action('register');
     return dialog('PlayStation auswählen','Bereits mit Chiaki gekoppelt.',[...devices.map((v,i)=>['room:choose:'+i,v]),['room:cancel','Zurück']]);
   }
   if(op==='choose'&&devices[+key]){
     const name=devices[+key];
     if(name!==draft.name)draft.host=current.profile?.name===name?current.profile.host:'';
     draft.name=name;
     return panel();
   }
   if(op==='cancel')return panel();
   if(op==='start')return send(target());
   if(op==='save')return send({action:'remote-save',target:target()});
   if(op==='forget')return send({action:'remote-forget',client});
   if(op==='register')return dialog('PlayStation koppeln','Aktiviere Remote Play und wähle auf der PS5 „Gerät koppeln“. Öffne die Konsole in Chiaki mit Y/Dreieck oder füge sie über + hinzu. Gib für PS5 und aktuelle PS4 zuerst die PSN-Account-ID in Base64 ein, dann die achtstellige PIN der Konsole. Gib kein PSN-Passwort ein.',
     [['room:register-now','Kopplung öffnen'],['remote:help:chiaki','Anleitung'],['room:cancel','Zurück']],
     chiakiKeys);
   if(op==='register-now')return send({action:'remote-register'});
   if(op==='pair')return draft.host?send({action:'remote-pair',host:draft.host}):edit('host');
   if(op==='resume')return send({action:'remote-resume',client:current.active});
   if(op==='close')return dialog('Remote-Fenster schließen?','Die Verbindung wird getrennt. Das Spiel auf der Konsole oder dem PC kann weiterlaufen.',
       [['room:cancel','Zurück'],['room:confirm','Fenster schließen']]);
   if(op==='confirm')return send({action:'remote-close',client:current.active});
 }
 return {load,action,manages,consolePanel,consoleOptions,label};
})();
