// ZOCKO OS. Only a public numeric app ID crosses from a Steam product page.
// The web account, Steam client and Xbox session remain independent.
const osFree=(()=>{
 const games={
   '1815780':{name:'Asphalt Legends',xbox:'pick-asphalt',windows:true},
   '599390':{name:'Battle for Wesnoth',native:'wesnoth'},
   '1536610':{name:'OpenTTD',native:'openttd'},
   '291550':{name:'Brawlhalla',windows:true}
 };
 const order=['1815780','599390','1536610','291550'];
 const valid=id=>/^[1-9][0-9]{0,9}$/.test(id)&&Number(id)<4294967295;
 const done=['dismiss','Schließen'],home=['free:home','Free-to-Play'];
 const arm=()=>hub.profile().arch==='arm64';
 const ready=()=>hub.native(get('app_steam'))&&(!arm()||hub.profile().steamArm===true);
 const setup=()=>arm()?['games:arm','Steam für ARM64']:['deck:status','Steam und Proton'];
 const client=()=>ready()?[arm()?'games:steam':'deck:open','Steam-Client öffnen']:setup();
 const local=id=>all().find(a=>a.id==='steam:'+id||a.localId==='steam:'+id);
 let pending='',busy=false;
 function panel(name,note,options,extra=''){
   if($('#toast').textContent.startsWith('Bibliothek aktualisiert'))$('#toast').hidden=true;
   dialog(name,note,options,extra);
   modal.firstChild.classList.add('local-games','free-panel');
   return modal.firstChild;
 }
 function list(){
   const status=ready()?'Melde dich zum Installieren im Steam-Client an.':'Richte für lokale Steam-Spiele zuerst den Client ein.';
   const keys=[...order];
   if(pending&&!keys.includes(pending))keys.unshift(pending);
   panel('Free-to-Play',status+' Bei Xbox Cloud prüft Microsoft deinen Zugang.',
     [...keys.map(id=>['free:title:'+id,(games[id]?.name||'Steam · '+id)+(local(id)?' · Installiert':'')]),
      ['free:catalog','Mehr bei Steam'],client(),['games:lookup','App-ID eingeben'],done]);
 }
 function detail(id,item,message=''){
   const source=games[id],installed=local(id),have=ready(),saved=item?.id===id?item:null;
   const name=source?.name||installed?.name||saved?.name||'Steam-Spiel';
   const choices=[];
   if(installed)choices.push(['free:play:'+id,'Lokal spielen']);
   if(source?.xbox)choices.push(['free:cloud:'+id,'Xbox Cloud öffnen']);
   if(source?.native)choices.push(['games:native:'+source.native,arm()?'Pi-Version ohne Steam':'Linux-Version ohne Steam']);
   const device=hub.profile(), ram=saved?.ramMiB||window.zockoMinimum[id]?.[0];
   const mb=saved?.storageMB||window.zockoMinimum[id]?.[1];
   const low=!installed&&mb>device.freeMB;
   const note=[message];
   if(!installed){
     if(!have)choices.push(setup());
     if(low)choices.push(['os:ota-storage','Speicher prüfen']);
     if(have&&saved?.free===true&&!low&&saved?.current===true)choices.push(['free:confirm:'+id,'In Steam installieren']);
     if(have)choices.push(['free:store:'+id,'Im Steam-Client ansehen']);
     choices.push(['free:check:'+id,saved?'Bei Steam aktualisieren':'Bei Steam prüfen']);
     if(saved?.free===false)note.push('Steam bestätigt kein kostenloses Spiel. Prüfe den Preis im Client.');
     else if(!have)note.push('Die Shop-Anmeldung ersetzt die Anmeldung im Steam-Client nicht.');
     if(low)note.push('Prüfe den freien Platz für die lokale Installation.');
   }
   if(arm()){
     if(source?.xbox)note.push('Xbox prüft deinen Cloud-Zugang. Lokal auf dem Pi ist der Start mit ARM64-Proton und DirectX 12 experimentell.');
     else if(source?.native)note.push('Die separate Pi-Version läuft ohne Steam. Spielstände können abweichen.');
     else note.push('Pi 5 · Experimentell. Prüfe '+(saved?.linux?'FEX für Linux-x86':source?.windows?'ARM64-Proton':'FEX oder ARM64-Proton')+' und die Grafik im Spiel.');
   }else if(source?.xbox)note.push('Für Xbox Cloud gelten die Zugangsbedingungen von Microsoft.');
   const ramLow=ram&&device.ramMiB>0&&device.ramMiB<ram;
   const amount=n=>n.toLocaleString('de-DE',{maximumFractionDigits:1});
   const facts=!installed?[
     ram&&('RAM · '+amount(ram/1024)+' GiB'+(ramLow?' benötigt, '+amount(device.ramMiB/1024)+' GiB erkannt':'')),
     mb&&('Speicher · '+amount(mb/1000)+' GB')
   ].filter(Boolean):[];
   choices.push(['free:refresh:'+id,'Installation prüfen'],home,done);
   const fee=saved?.free===true?(saved.current?' · Kostenlos laut Steam':' · Angaben erneut prüfen'):'';
   panel(name,note.filter(Boolean).join(' ')||'Wähle einen Startweg.',choices,
     '<div class="steam-meta"><strong>Steam · '+esc(id)+(installed?' · Installiert':fee)+'</strong>'+
     facts.map((text,i)=>'<span'+((!i&&ram&&ramLow||text.startsWith('Speicher')&&low)?' class="steam-warn"':'')+'>'+esc(text)+'</span>').join('')+'</div>'+
     (installed?'':'<div class="local-note">Beim Prüfen erhält Steam die App-ID und deine IP-Adresse.</div>'));
 }
 async function inspect(id,cmd){
   const el=panel(games[id]?.name||'Steam',cmd==='check'?'Preisstatus und Anforderungen werden abgerufen …':'Installation wird geprüft …',[done]);
   let result;
   try{
     if(cmd!=='check')await refresh();
     if(el!==modal.firstChild||modal.hidden)return;
     result=await hostAPI('os',{action:cmd==='check'?'requirements-refresh':'requirements-status',id,...(cmd==='check'?{confirm:'yes'}:{})});
   }catch{}
   if(el!==modal.firstChild||modal.hidden)return;
   render(true);
   detail(id,result?.item,result?.ok?'':result?.error||'Prüfung nicht verfügbar.');
 }
 async function send(cmd,id){
   if(busy)return;
   busy=true;
   const origin=modal.firstChild;
   try{
     const installed=local(id);
     if(['cloud','play'].includes(cmd)&&!await osSessions.guard(cmd==='cloud'?'screen:'+games[id].xbox:'steam:'+id))return;
     const result=cmd==='catalog'?await hostAPI('browser',{url:'https://store.steampowered.com/genre/Free%20to%20Play'}):
        cmd==='cloud'?await hostAPI('launch',{id:'screen:'+games[id].xbox}):
        cmd==='play'&&installed?await hostAPI('launch',{id:'steam:'+id}):
        ['store','install'].includes(cmd)?await hostAPI('steam-game',{action:cmd,id,confirm:'yes'}):null;
     if(!result?.ok)throw Error(result?.error||'Bitte den Steam-Client und die Installation prüfen.');
     if(cmd==='play')logged(installed.id);
     if(modal.hidden||modal.firstChild!==origin)return;
     if(cmd==='store'||cmd==='install'){
       panel(games[id]?.name||'Steam · '+id,'Anfrage an Steam gesendet. Melde dich im Client an und bestätige dort den Download. Prüfe nach Abschluss die Installation.',
         [['free:refresh:'+id,'Installation prüfen'],client(),home,done]);
     }else close();
   }catch(err){
     if(!modal.hidden&&modal.firstChild===origin)panel('Start prüfen',err.message||'Anfrage fehlgeschlagen.',[home,done]);
   }finally{busy=false}
 }
 return action=>{
   const [cmd,id]=action.split(':');
   if(cmd==='home')return list();
   if(cmd==='catalog')return send(cmd);
   if(!valid(id))return;
   pending=id;
   if(['title','refresh','check'].includes(cmd))return inspect(id,cmd);
   if(cmd==='confirm')return panel('Steam-Installation anfragen?',(games[id]?.name||'Steam-Spiel')+' · App-ID '+id+'. Prüfe Titel und Preis im Steam-Client. Der Client verwaltet die Lizenz, mögliche Käufe im Spiel und den Download.',
     [['free:title:'+id,'Abbrechen'],['free:install:'+id,'An Steam senden']]);
   if(cmd==='cloud'&&!games[id]?.xbox)return;
   if(['catalog','cloud','store','install','play'].includes(cmd))return send(cmd,id);
 };
})();
