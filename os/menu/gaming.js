// ZOCKO OS only. Keep the existing modal, gamepad navigation and return focus.
window.zockoGames=(()=>{
 const home=['games:home','Zurück zur Auswahl'], done=['dismiss','Schließen'];
 const pc=()=>hub.profile().arch==='x86_64';
 const title='Lokal spielen';
 const valid=s=>typeof s==='string'&&/^[a-z0-9_-]{1,48}$/.test(s);
 const entries=data=>(data.localTitles||[]).filter(g=>/^(native|exe):[a-z0-9_-]{1,48}$/.test(g.id))
   .map(g=>({id:'zlocal:'+g.id,name:String(g.name).slice(0,100),kind:g.source==='Alpine Linux'?'Linux':g.source,
     note:g.detail,available:true,native:true,isGame:true,zockoLocal:true,icon:'pad',hi:'#1f827f',bg:'#102b39'}));
 const open=id=>action(id.slice(7));
 const facts=rows=>'<div class="game-facts">'+rows.map(([name,value])=>'<div><small>'+esc(name)+'</small><strong>'+esc(String(value))+'</strong></div>').join('')+'</div>';
 function menu(name,info,options,extra=''){
   dialog(name,info,options,extra);
   modal.firstChild.classList.add('local-games');
 }
 async function request(data,handler){
   menu(title,'Gerät wird geprüft …',[done]);
   const panel=modal.firstChild;
   let r;
   try{r=await hostAPI('os',data)}catch{}
   if(panel!==modal.firstChild||modal.hidden)return;
   if(!r?.ok)return menu(title,r?.error||'Prüfung fehlgeschlagen. Versuche es erneut.',[home,done]);
   handler(r);
 }
 async function observe(native,back){
   const current=modal.firstChild;
   const check=async()=>{
     if(current!==modal.firstChild||modal.hidden)return;
     let item;
     try{item=await hostAPI('os',{action:native?'native-status':'games-status'})}catch{}
     if(current!==modal.firstChild||modal.hidden)return;
     if(!item?.ok)return menu(title,'Status nicht erreichbar.',[home,done]);
     if(item.busy){
       current.querySelector('p').textContent=item.message;
       const bar=current.querySelector('progress');
       if(bar&&item.progress)bar.value=item.progress;
       setTimeout(check,1200);return;
     }
     await refresh();
     if(current!==modal.firstChild||modal.hidden)return;
     render(true);
     menu(title,item.message||'Vorgang beendet.',[['games:'+back,'Zur Liste'],home,done]);
   };
   setTimeout(check,900);
 }
 function running(r,native,back){
   menu('Einrichtung',r.message,[['dismiss','Im Hintergrund laden'],...(native?[['games:cancel','Abbrechen']]:[])],
     '<progress aria-label="Fortschritt" max="100"></progress>');
   observe(native,back);
 }
 function selection(){
   const arch=pc()?'x86-64':'ARM64',model=hub.profile().model||'ZOCKO';
   menu(title,model+' · '+arch,[
     ['games:linux','Linux-Spiele'],['games:ports','PortMaster'],
     pc()?['deck:status','Steam und Proton']:['games:arm','Steam für ARM64'],
     pc()?['games:windows','Windows mit Wine']:['games:proton','Windows mit Proton'],
     ['os:cores-status','Retro-Emulatoren'],['quality:list','Spielprofile'],done],
     '<div class="local-note">Wähle eine Quelle. ZOCKO prüft den Startweg und den freien Platz vor der Einrichtung.</div>');
 }
 function nativeList(group,id){
   request({action:'native-status'},r=>{
     const items=r.games.filter(g=>valid(g.id));
     const game=items.find(g=>g.id===id);
     const ports=game?game.source==='PortMaster':group==='ports';
     const section=ports?'ports':'linux',back=['games:'+section,'Zur Liste'];
     if(r.busy)return running(r,true,section);
     if(!game)return menu(ports?'PortMaster':'Linux-Spiele',r.free+' MiB frei · '+(ports?'Ausgewählte Ports mit LÖVE':'Passend zur Prozessorarchitektur'),
       [...items.filter(g=>(g.source==='PortMaster')===ports).map(g=>['games:native:'+g.id,g.name+' · '+
         (g.installed?'Installiert':g.available?g.mb+' MiB':'Prüfen')]),home,done],
       '<div class="local-note">Die Größen geben den benötigten freien Platz an.</div>');
     const actions=game.installed?[
       ['games:play:'+id,'Spielen'],['games:remove:'+id,'Deinstallieren']]:
       game.removable?[['games:remove:'+id,'Reste entfernen']]:game.available?[['games:install:'+id,'Installation prüfen']]:
       [['os:ota-storage','Speicherplatz prüfen']];
     menu(game.name,[game.detail,game.reason].filter(Boolean).join(' '),[...actions,back,home],
       facts([['Quelle',game.source],['Gerät',r.arch],['Platzbedarf',game.mb+' MiB'],['Status',game.installed?'Installiert':game.available?'Installierbar':'Gesperrt']]));
   });
 }
 function arm(r){
   const s=r.arm;
   if(!s)return selection();
   if(r.busy)return running(r,false,'arm');
   const low=r.free<r.minimum;
   const choices=[];
   if(s.ready)choices.push(['games:steam','Steam starten'],['games:proton','Windows-Spiele']);
   if(s.canInstall&&!low)choices.push(['games:setup:arm','Steam einrichten']);
   if(s.ready&&!s.fex&&!low)choices.push(['games:setup:fex','FEX-Gastsystem laden']);
   if(low&&(s.canInstall||s.ready&&!s.fex))choices.push(['os:ota-storage','Speicher erweitern']);
   menu('Steam für ARM64',s.message+' '+(low&&(s.canInstall||s.ready&&!s.fex)?'Für weitere Downloads werden mindestens '+r.minimum+' GiB frei benötigt.':''),
     [...choices,['games:arm','Neu prüfen'],home,done],facts([['Speicher',r.free+' GiB frei'],['Speicherseiten',s.pagesize/1024+' KiB'],
       ['FEX-Gastsystem',s.fex?'Erkannt':'Fehlt'],['ARM64-Proton',s.proton?'Erkannt':'Nicht erkannt']])+
       '<div class="local-note">Experimentell · Linux-x86-Spiele benötigen ein FEX-Gastsystem. Windows-Spiele verwenden die Übersetzung von ARM64-Proton.</div>');
 }
 function windows(r,id,page){
   if(r.busy)return running(r,false,'windows');
   const game=r.games?.find(g=>g.id===id);
   if(game&&r.wine)return menu(game.name,game.detail+'. Starte nur Dateien aus vertrauenswürdiger Quelle. Das Spiel hat Zugriff auf seinen Ordner und das Wine-Profil.',
     [['games:windows','Zurück'],['games:run:'+id,'Mit Wine starten']]);
   const games=r.games||[],start=page*6;
   const tools=r.wine?[...games.slice(start,start+6).map(g=>['games:exe:'+g.id,g.name]),
     ...(page?[['games:windows:'+(page-1),'‹ Vorherige']]:[]),...(games.length>start+6?[['games:windows:'+(page+1),'Weitere ›']]:[]),
     ['games:setup:wine','Wine aktualisieren']]:r.free>=r.minimum?[['games:setup:wine','Wine einrichten']]:[['os:ota-storage','Speicher erweitern']];
   menu('Windows mit Wine',(r.wine?'Wine installiert':r.minimum+' GiB für Wine erforderlich')+' · '+r.free+' GiB frei · '+games.length+' EXE-Dateien',
     [...tools,['games:windows','Neu suchen'],home,done],
     '<div class="local-note">Lege deine entpackten, portablen Spiele in ZOCKO/Windows oder ZOCKO/Downloads/Windows ab. Verwende pro Spiel einen eigenen Ordner. Installationsprogramme und Kopierschutz können Probleme verursachen.</div>');
 }
 function action(value){
   const [cmd,id]=value.split(':');
   if(['linux','ports','native'].includes(cmd))return nativeList(cmd,id);
   if(cmd==='arm')return request({action:'games-status'},arm);
   if(cmd==='windows'||cmd==='exe')return request({action:'games-status'},r=>windows(r,cmd==='exe'?id:'',cmd==='windows'&&/^\d+$/.test(id)?+id:0));
   if(cmd==='proton')return menu('Windows mit Proton','Starte Steam und wähle in den Eigenschaften des Spiels unter Kompatibilität eine ARM64-Proton-Version. Für eine eigene EXE wähle zuerst „Steam-fremdes Spiel hinzufügen“. Steam lädt Proton. Grafikleistung, Kopierschutz oder Anti-Cheat können den Start verhindern.',[['games:arm','Steam und Proton prüfen'],home]);
   if(cmd==='steam'){close();return refresh().then(()=>{render(true);return run('app_steam')})}
   if(cmd==='setup'){
     const note={wine:'Wine und seine Laufzeiten kommen als Community-Paket von Flathub.',arm:'ZOCKO lädt die experimentelle Steam-Version von Valve und eine Debian-Laufzeit.',fex:'ZOCKO lädt das Arch-Linux-Gastsystem von FEX für x86-Spiele.'}[id];
     if(note)return menu('Download bestätigen',note+' Dazu werden mehrere Gigabyte auf dem Startmedium benötigt.',[home,['games:confirm:'+id,'Herunterladen']]);
   }
   if(cmd==='confirm'&&['arm','wine','fex'].includes(id))return request({action:'games-'+id,confirm:'yes'},r=>running(r,false,id==='wine'?'windows':'arm'));
   if(cmd==='cancel')return request({action:'native-cancel'},()=>menu(title,'Abbruch angefordert.',[home,done]));
   if(valid(id)){
     if(cmd==='play'||cmd==='run')return request(cmd==='play'?{action:'native-play',id}:{action:'games-exe',id,confirm:'yes'},()=>{
       close();logged('zlocal:'+(cmd==='play'?'native':'exe')+':'+id);
     });
     if(cmd==='install'||cmd==='remove')return request({action:'native-status'},r=>{
       const game=r.games.find(g=>g.id===id);
       if(!game)return selection();
       const remove=cmd==='remove';
       menu(game.name,remove?'Spiel und zugehörige Installationsdateien auf diesem Gerät entfernen?':
         game.source+' · '+game.mb+' MiB freier Platz nötig. Das Spiel und seine Laufzeit werden aus dem Internet geladen.',
         [['games:native:'+id,'Zurück'],['games:yes-'+cmd+':'+id,remove?'Entfernen':'Installieren']]);
     });
     if(cmd==='yes-install'||cmd==='yes-remove')return request({action:'native-'+cmd.slice(4),id,confirm:'yes'},r=>running(r,true,'native:'+id));
   }
   selection();
 }
 return {action,entries,open};
})();
