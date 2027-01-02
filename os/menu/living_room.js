// GALAXIO OS controls all entry points. External programs only run on explicit action.
const osRoom=(()=>{
 const title=id=>id==='chiaki'?'PlayStation Remote Play':'Gaming-PC';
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
   dialog(label(a),dolphin?'GALAXIO startet dein Spiel im Vollbild. Die Nutzungsstatistik ist dabei aus.':
     'Wähle ein System oder passe Controller und Ton an. Grafik und Startoptionen findest du direkt beim Spiel.',
     [...actions,...controls,['os:roms','Spiele übertragen'],['os:rom-drive','USB-Spielespeicher'],
      ...(!dolphin?[['os:cores-status','Konsolen prüfen']]:[]),dismiss],
     '<div class="room-badge">'+ico('pad')+'<span>'+esc(label(a))+' · Spiele in GALAXIO</span></div>');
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
 // Discovery and registration are separate. No account data enters the LAN search,
 // previous targets or generic game history. The PIN lives only in this dialog.
 const psSelect=id=>choose(modal.querySelector('[data-action="room:'+id+'"]'));
 const psPath=gen=>gen==='PS4'?'PS4 ab Version 8.00 · Einstellungen → Remote-Play-Verbindungseinstellungen → Gerät hinzufügen':
   'PS5 · Einstellungen → System → Remote Play → Gerät koppeln';
 const psBack=['room:cancel','Abbrechen'];
 async function discover(generation){
   dialog(generation+' koppeln','GALAXIO sucht deine eingeschaltete '+generation+' im Heimnetz …',[psBack],note('Aktiviere Remote Play auf der Konsole.'));
   const view=modal.firstChild;
   let r;
   try{r=await hostAPI('os',{action:'remote-ps-discover',generation})}catch{}
   if(view!==modal.firstChild)return;
   const found=r?.ok&&Array.isArray(r.devices)?r.devices:[];
   if(found.length<=1)return psForm(generation,found[0],r?.message||r?.error);
   dialog(generation+' auswählen','Wähle die Konsole, auf der du den Kopplungscode abrufst.',
     [['room:ps-manual','Adresse eingeben'],['room:ps-retry','Neu suchen'],psBack],
     '<div class="os-list">'+found.map((d,i)=>btn('room:ps-device:'+i,'<b>'+esc(d.name)+'</b><small>'+esc(d.host)+'</small>','plain')).join('')+'</div>');
   modal.firstChild.psChoice={generation,found};
 }
 const psKeys={
   online:['PSN-Name','Online-ID aus deinem Profil',16,'-_'],
   account:['Konto-ID','Base64 mit = am Ende',12,'+/='],
   pin:['PIN','8 Ziffern',8,''],
   ip:['IPv4 im Heimnetz','Adresse der Konsole',15,'.']
 };
 function psRow(id){
   const [label,placeholder,length]=psKeys[id];
   return '<div class="ps-row" data-ps-field="'+id+'">'+
     btn('room:ps-edit:'+id,ico(id==='ip'?'wifi':id==='pin'?'pad':'person')+esc(label),'plain')+
     '<input type="'+(id==='pin'?'password':'text')+'" id="room-'+id+'" maxlength="'+length+'" inputmode="'+
     (id==='pin'?'numeric':id==='ip'?'decimal':'text')+'" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="'+
     esc(label)+'" placeholder="'+esc(placeholder)+'"></div>';
 }
 function psForm(generation,device,message='',manual=false){
   const identity=manual?'account':'online';
   const instruction=device?'Aktiviere Remote Play auf deiner Konsole. Dort findest du auch die PIN.':
     message||'Keine '+generation+' gefunden. Gib die IPv4-Adresse ein oder starte die Suche erneut.';
   const target=device?'<div class="ps-target">'+ico('chiaki')+'<strong>'+esc(device.name)+'</strong><span>'+esc(device.host)+'</span></div>':psRow('ip');
   const privacy=manual?'Du gibst die Konto-ID selbst ein. Die Kopplung bleibt im Heimnetz.':
     'Beim Koppeln erhält psn.flipscreen.games nur deinen öffentlichen PSN-Namen. Die PIN bleibt im Heimnetz. Kein PSN-Passwort nötig.';
   dialog(generation+' koppeln',instruction,
     [['room:ps-submit','Jetzt koppeln'],['room:ps-mode',manual?'PSN-Name verwenden':'Manuelle Konto-ID'],
      ['room:ps-retry','Neu suchen'],...(device?[['room:ps-manual','Andere Adresse']]:[]),psBack],
     '<div class="ps-pair">'+target+psRow(identity)+psRow('pin')+
       '<div class="ps-info"><b>'+esc(psPath(generation))+'</b><span>'+esc(privacy)+'</span></div>'+
       '<div class="ps-error" role="alert"></div><div class="ps-pad" hidden></div></div>');
   const view=modal.firstChild;
   view.psChoice={generation,device,manual};
   $('#room-pin').autocomplete='one-time-code';
   view.addEventListener('keydown',e=>{
     if(!e.target.matches('input')||!['Enter','Escape'].includes(e.key))return;
     e.preventDefault();e.stopPropagation();
     if(e.repeat)return;
     if(e.key==='Escape')return back();
     if(view.dataset.psEdit)return finishPsEdit(true);
     if(e.target.id==='room-pin')return psSubmit(view);
     const next=e.target.id==='room-ip'?identity:'pin';
     psSelect('ps-edit:'+next);
     $('#room-'+next).focus();
   });
   view.querySelectorAll('input').forEach(input=>input.onfocus=()=>{if(!view.dataset.psEdit)psSelect('ps-edit:'+input.id.slice(5))});
   psSelect('ps-edit:'+(device?identity:'ip'));
 }
 function psEdit(id,upper=false){
   const view=modal.firstChild,input=$('#room-'+id);
   if(!input||!Object.hasOwn(psKeys,id))return;
   const letters=id==='online'||id==='account',mode=letters?(upper?'QWERTZUIOPASDFGHJKLYXCVBNM':'qwertzuiopasdfghjklyxcvbnm'):'';
   const chars='1234567890'+mode+psKeys[id][3];
   const pad=view.querySelector('.ps-pad');
   view.dataset.psEdit=id;
   view.querySelectorAll('.ps-row').forEach(row=>{
     row.hidden=row.dataset.psField!==id;
     row.querySelector('button').disabled=true;
   });
   view.querySelector('.ps-error').textContent='';
   input.focus({preventScroll:true});
   pad.hidden=false;
   pad.innerHTML='<div class="room-keys'+(letters?'':' ps-numbers')+'">'+
     Array.from(chars,ch=>btn('room:ps-key:'+ch.charCodeAt(0),ch,'plain')).join('')+'</div>'+
     '<div class="actions">'+btn('room:ps-accept','Übernehmen','main')+
     (letters?btn('room:ps-shift:'+(upper?'lower':'upper'),upper?'abc':'ABC','plain'):'')+
     btn('room:ps-erase','⌫ Löschen','plain')+btn('room:ps-clear','Leeren','plain')+btn('room:ps-return','Zurück','plain')+'</div>';
   choose(pad.querySelector('button'),false);
 }
 function finishPsEdit(accept){
   const view=modal.firstChild,id=view.dataset.psEdit;
   if(!id)return;
   const input=$('#room-'+id);
   input.blur();
   if(!accept)input.value=view.previousPsValue;
   delete view.previousPsValue;
   delete view.dataset.psEdit;
   const pad=view.querySelector('.ps-pad');
   pad.hidden=true;pad.replaceChildren();
   view.querySelectorAll('.ps-row').forEach(row=>{row.hidden=false;row.querySelector('button').disabled=false});
   const next=id==='ip'?(view.psChoice.manual?'account':'online'):'pin';
   psSelect(!accept?'ps-edit:'+id:id==='pin'?'ps-submit':'ps-edit:'+next);
 }
 function back(){
   const view=modal.firstChild;
   if(modal.hidden||!view?.psChoice)return false;
   if(view.dataset.psEdit)finishPsEdit(false);
   else panel();
   return true;
 }
 function psAction(op,key){
   const view=modal.firstChild;
   if(!view?.psChoice)return;
   const {generation,found,device,manual}=view.psChoice;
   if(op==='ps-device'&&found?.[+key])return psForm(generation,found[+key]);
   if(op==='ps-manual')return psForm(generation,null,'Die IPv4-Adresse findest du auf der Konsole unter Einstellungen → Netzwerk → Verbindungsstatus.',manual);
   if(op==='ps-retry')return discover(generation);
   if(op==='ps-mode'){
     const address=$('#room-ip')?.value;
     psForm(generation,device,device?'':'Gib die IPv4-Adresse deiner Konsole ein.',!manual);
     if(address)$('#room-ip').value=address;
     return;
   }
   if(op==='ps-submit')return psSubmit(view);
   if(op==='ps-edit'&&!view.dataset.psEdit){
     view.previousPsValue=$('#room-'+key).value;
     return psEdit(key);
   }
   const id=view.dataset.psEdit;
   if(!id)return;
   if(op==='ps-accept'||op==='ps-return')return finishPsEdit(op==='ps-accept');
   if(op==='ps-shift')return psEdit(id,key==='upper');
   if(op==='ps-clear'||op==='ps-key'||op==='ps-erase')typeKey($('#room-'+id),op.slice(3),key);
 }
 async function psSubmit(view){
   const {generation,device,manual}=view.psChoice;
   const host=device?.host||$('#room-ip')?.value.trim();
   const online_id=$('#room-online')?.value.trim()||'',account_id=$('#room-account')?.value.trim()||'';
   const pin=$('#room-pin').value;
   function invalid(id,message){
     view.querySelector('.ps-error').textContent=message;
     psSelect('ps-edit:'+id);
     $('#room-'+id)?.focus();
   }
   if(!device&&!/^\d{1,3}(\.\d{1,3}){3}$/.test(host))return invalid('ip','Bitte die IPv4-Adresse deiner Konsole eingeben.');
   if(!manual&&!/^[a-zA-Z][a-zA-Z\d_-]{2,15}$/.test(online_id))return invalid('online','Gib deinen PSN-Namen mit 3 bis 16 Zeichen ein. Er beginnt mit einem Buchstaben.');
   if(manual&&!/^[A-Za-z0-9+/]{11}=$/.test(account_id))return invalid('account','Die Konto-ID besteht aus 12 Zeichen und endet mit =.');
   if(!/^\d{8}$/.test(pin))return invalid('pin','Gib alle acht Ziffern aus „Remote Play“ ein.');
   $('#room-pin').value='';
   dialog(generation+' wird gekoppelt','Lass die Konsole eingeschaltet. Du kannst dieses Fenster schließen. Die Kopplung läuft weiter.',[['dismiss','Fenster schließen']]);
   const progress=modal.firstChild;
   let result;
   try{result=await hostAPI('os',{action:'remote-ps-pair',generation,host,online_id,account_id,pin})}catch{}
   if(progress!==modal.firstChild)return;
   if(!result?.ok){
     psForm(generation,device,'Gib bei Bedarf eine neue PIN ein.',manual);
     modal.firstChild.querySelector('.ps-error').textContent=result?.message||result?.error||'Die Kopplung ist fehlgeschlagen. Prüfe deine Verbindung und versuche es erneut.';
     if(!device)$('#room-ip').value=host;
     if(!manual)$('#room-online').value=online_id;
     psSelect('ps-edit:'+(manual?'account':'pin'));
     return;
   }
   draft={name:result.name,host:result.host};
   if(!devices.includes(draft.name))devices.push(draft.name);
   current.profile={...draft};
   panel(generation+' gekoppelt. Wähle „Vollbild starten“, um zu spielen.');
 }
 const pcPin='Bestätige die PIN von Moonlight am PC in Sunshine.';
 function panel(message=''){
   const ps=client==='chiaki',pc=!ps,active=current.active;
   const help=['remote:help:'+client,'Anleitung'];
   if(active){
     const setup=current.mode==='remote-pair';
     const label=title(active)+(setup?' · Kopplung':active==='chiaki'?'':' · Remote Play');
     return dialog(label,message||(setup?pcPin+' Kehre mit Home zu GALAXIO zurück und wähle „Fenster schließen“.':
       'Die Sitzung ist noch geöffnet. Ein Online-Spiel kann auf dem anderen Gerät weiterlaufen.'),
       [['room:resume','Fortsetzen'],['room:close','Fenster schließen'],[open(client),'Aktualisieren'],dismiss],
       '<div class="room-badge">'+ico(active)+'<span>Bereits geöffnet</span></div>');
   }
   const ready=draft.host&&(pc?draft.app:devices.includes(draft.name));
   const options=[];
   if(ready)options.push(['room:start','Vollbild starten']);
   if(ps)options.push(['room:register','PS5 koppeln'],['room:ps4','PS4 koppeln']);
   else options.push(['room:pair','PC koppeln']);
   if(ready)options.push(['room:save','Ziel merken']);
   if(current.profile?.host)options.push(['room:forget','Ziel vergessen']);
   options.push(help,['os:boost','Netzwerk'],dismiss);
   const knownPC=pc&&draft.host&&(draft.host===current.profile?.host||draft.host===pendingPair?.host);
   const first=ps?(ready?'Deine PlayStation ist bereit.':devices.length?'Wähle deine Konsole und gib ihre IPv4-Adresse im Heimnetz ein.':
     'Aktiviere Remote Play und verbinde deine PlayStation mit demselben Heimnetz wie GALAXIO.'):
     knownPC?'Wähle den Desktop oder gib unter „Programm“ den Namen aus Sunshine ein.':
     'Gib mit dem Controller die IPv4-Adresse des PCs ein und wähle „PC koppeln“. '+pcPin;
   const target=ps?field('console','Konsole',draft.name||'Noch nicht gekoppelt'):
     field('program','Programm',draft.app||'Namen eingeben')+
     field('profile','Übertragung',draft.profile==='eco'?'720p · 30 FPS · 5 Mbit/s':'Automatisch');
   const hint=ps?'Home (PS oder Guide) bringt dich zu GALAXIO zurück.':
     'Home bringt dich zu GALAXIO zurück. Bei Rucklern teste unter „Übertragung“ 720p.';
   const fields=ps&&!devices.length?'<div class="room-badge">'+ico('pad')+'<span>Du brauchst deinen PSN-Namen und die achtstellige PIN deiner Konsole.</span></div>':
     '<div class="room-fields">'+field('address','IPv4 im Heimnetz',draft.host||'Adresse eingeben')+target+'</div>'+note(hint);
   dialog(title(client),message||(current.failed?'Die letzte Verbindung wurde beendet. Prüfe Adresse, Kopplung und Netzwerk.':first),options,fields);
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
   typeKey(f,op,code);
 }
 function typeKey(f,op,code){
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
     if(body.action==='remote-forget'){busy=false;return load(id,'Ziel entfernt. Die Kopplung bleibt erhalten.')}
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
     return dialog('PlayStation auswählen','Bereits mit GALAXIO gekoppelt.',[...devices.map((v,i)=>['room:choose:'+i,v]),['room:cancel','Zurück']]);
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
   if(op==='register'||op==='ps4')return discover(op==='ps4'?'PS4':'PS5');
   if(op.startsWith('ps-'))return psAction(op,key);
   if(op==='pair')return draft.host?send({action:'remote-pair',host:draft.host}):edit('host');
   if(op==='resume')return send({action:'remote-resume',client:current.active});
   if(op==='close')return dialog('Remote-Fenster schließen?','Die Verbindung wird getrennt. Das Spiel auf der Konsole oder dem PC kann weiterlaufen.',
       [['room:cancel','Zurück'],['room:confirm','Fenster schließen']]);
   if(op==='confirm')return send({action:'remote-close',client:current.active});
 }
 return {load,action,back,manages,consolePanel,consoleOptions,label};
})();
