/* The OS image supplies two console clients. No pairing secrets cross this UI. */
window.ZRemote=({host,hub,btn,esc,ico,get,dialog,close,run,show,refresh,render,steamSetup})=>{
 const image=false; // replaced only in the OS staging copy
 const demo=()=>host()==='browser'&&location.hash==='#remote/os';
 const applies=()=>image||demo();
 const clients={
   chiaki:{
     name:'PlayStation',subtitle:'PS4 und PS5 · Remote Play',
     steps:[
       'Schalte die Konsole ein und verbinde sie mit demselben Heimnetz wie GALAXIO.',
       'PS5: Einstellungen → System → Remote Play. Aktiviere Remote Play und wähle „Gerät koppeln“. Auf der PS4 findest du „Gerät hinzufügen“ in den Remote-Play-Verbindungseinstellungen.',
       'Wähle in GALAXIO „PS5 koppeln“ oder „PS4 koppeln“. Gib deinen PSN-Namen und die achtstellige PIN ein. Ohne öffentliche Suche kannst du die Konto-ID in Base64 eingeben.'
     ],note:'Zur Namenssuche geht dein PSN-Name an psn.flipscreen.games. Die PIN bleibt im Heimnetz. GALAXIO braucht kein PSN-Passwort.'
   },
   xboxremote:{
     name:'Xbox',subtitle:'Xbox One und Series X|S · Web',
     steps:[
       'Aktiviere auf der Konsole unter Einstellungen → Geräte und Verbindungen die Remotefunktionen.',
       'Öffne Xbox Remote Play und melde dich bei Microsoft mit dem Konto der Konsole an.',
       'Wähle deine Xbox aus. Schließe für Spiele einen kompatiblen Controller an.'
     ],note:'Die Sitzung läuft beim Anbieter. Die Unterstützung hängt von Browser und Gerät ab.'
   },
   moonlight:{
     name:'Gaming-PC',subtitle:'Moonlight · mit Sunshine',
     steps:[
       'Richte Sunshine auf dem Spiele-PC ein. Für die erste Verbindung sollten beide Geräte im selben Heimnetz sein.',
       'Öffne Moonlight und wähle den PC aus. Falls er fehlt, füge ihn über seine lokale IP-Adresse hinzu.',
       'Gib die angezeigte PIN in Sunshine auf dem PC ein. Wähle danach ein Spiel oder den Desktop in Moonlight.'
     ],note:'Bei Aussetzern hilft oft ein per LAN angeschlossener Spiele-PC. Teste zunächst 720p bei 60 Bildern pro Sekunde.'
   },
   steam:{
     name:'Steam Remote Play',subtitle:'Vom zweiten PC · Steam',
     steps:[
       'Aktiviere Remote Play auf dem Spiele-PC in den Steam-Einstellungen.',
       'Starte Steam auf GALAXIO und melde dich mit demselben Konto an.',
       'Öffne die Bibliothek. Wähle beim Spiel den anderen PC und dann „Streamen“.'
     ],note:'Steam ist optional auf dem PC und Steam Deck. Für den Raspberry Pi verwende Moonlight mit Sunshine.'
   }
 };
 const supported=id=>Object.hasOwnProperty.call(clients,id)&&(id!=='steam'||demo()||hub.profile().arch==='x86_64');
 const target=id=>get(id==='steam'?'app_steam':id);
 const ready=id=>id==='xboxremote'||hub.native(target(id));
 function label(id){
   if(id==='xboxremote')return 'Bei Xbox öffnen';
   if(demo())return 'Kopplung ansehen';
   if(!ready(id))return id==='steam'?'Steam einrichten':'Erneut prüfen';
   return id==='steam'?'Steam starten':'Verbinden';
 }
 function view(){
   const list=Object.entries(clients).filter(([id])=>supported(id)).map(([id,c])=>{
     const action='remote:start:'+id;
     const state=id==='xboxremote'?'Webzugang':demo()?(id==='steam'?'Optional':'Im OS enthalten'):
       ready(id)?'Installiert':id==='steam'?'Optional':'Client fehlt';
     const item=get(id);
     return '<section class="remote-card" style="--hi:'+item.hi+';--bg:'+item.bg+'">'+
       '<button class="remote-start row" data-action="'+action+'" data-item="'+id+'">'+ico(id)+
       '<span><strong>'+esc(c.name)+'</strong><small>'+esc(c.subtitle)+'</small></span></button>'+
       '<div>'+btn(action,label(id),'plain')+
       (demo()&&id!=='xboxremote'?'':btn('remote:help:'+id,'Kopplung','link'))+
       '<small>'+esc(state)+'</small></div></section>';
   });
   const note=demo()?'OS-Vorschau · Für die Verbindung mit PlayStation und PC brauchst du GALAXIO OS.':
     'Nach der ersten Kopplung wählst du dein Gerät im jeweiligen Programm. Zurück mit Super + Z oder L1 + R1 + Start.';
   return '<div class="section"><h2>Remote Play</h2>'+btn('quality:network','Streaming testen','link')+'</div>'+
    '<div class="settings remote-grid os-remote">'+list.join('')+'</div><p class="hint">'+note+'</p>';
 }
 function help(id){
   const item=clients[id];
   const options=demo()&&id!=='xboxremote'?[]:[['remote:start:'+id,label(id)]];
   if(id==='moonlight')options.push(['retro:launch:moon_help','Sunshine und Moonlight']);
   if(id==='steam'&&supported('moonlight'))options.push(['remote:help:moonlight','Über Moonlight']);
   options.push(['dismiss','Zurück']);
   dialog(item.name+' koppeln',item.note,options,
     '<ol class="remote-steps">'+item.steps.map(step=>'<li>'+esc(step)+'</li>').join('')+'</ol>');
 }
 let opening=false;
 async function action(cmd){
   const [op,id]=cmd.split(':');
   if(!applies()||!supported(id)||opening)return;
   if(op==='help'||(demo()&&id!=='xboxremote'))return help(id);
   if(op!=='start')return;
   close();
   if(id==='xboxremote')return run(id);
   opening=true;
   try{
     if(!ready(id)){await refresh();render(true)}
     if(id==='steam')return await steamSetup();
     if(!ready(id))return dialog('Client fehlt','Prüfe unter System → Softwareupdate, ob dein GALAXIO OS aktuell ist. Die Kopplung kannst du dir hier ansehen.',[['remote:help:'+id,'Anleitung'],['dismiss','Zurück']]);
     return await run(id);
   }catch{show('Programm konnte nicht starten. Prüfe den Systemstand.')}
   finally{opening=false}
 }
 return {applies,view,action,supported};
};
