/* Android PC library. The client owns game files, accounts and installation state. */
window.ZAndroidPC=({host,android,hub,get,read,write,btn,esc,ico,dialog,close,render,refresh,show,logged,enter,leave,active})=>{
 const demo=()=>host()==='browser';
 const allowed=()=>hub.profile().os==='android'&&(demo()||host()==='android');
 const clients={gamenative:['GameNative','1.4.2','575 MB','Steam, Epic, GOG und Amazon. Melde dich in GameNative an und installiere dein Spiel dort.','steam'],
    winlator:['Winlator','11.3','158 MB','Eigene Windows-Installer und portable EXE-Dateien. Öffne sie im Windows-Container von Winlator.','wine']};
 const sources={STEAM:'Steam',GOG:'GOG',EPIC:'Epic',AMAZON:'Amazon',CUSTOM_GAME:'Eigenes Spiel'};
 const validKey=key=>typeof key==='string'&&/^gn:(STEAM|GOG|EPIC|AMAZON|CUSTOM_GAME):[1-9]\d{0,9}$/.test(key)&&Number(key.split(':')[2])<=2147483647;
 const validPin=key=>typeof key==='string'&&/^pin:[0-9a-f]{32}$/.test(key);
 const sample=()=>({sdk:33,home:false,pins:[],gamenative:{supported:true,bundled:true},winlator:{supported:true,bundled:true}});
 let state={},example=sample(),pending={},timer=0,simLinks=[],notice='';
 const info=()=>demo()?example:state;
 const detected=id=>!!info()[id]?.installed;
 const busy=()=>!!(pending.files?.busy||pending.installer?.busy);
 const button=(key,label,klass='plain')=>btn('apc:'+key,label,'pc-btn '+klass);
 const links=()=>{
   const saved=demo()?simLinks:read('pcLinks',[]);
   return Array.isArray(saved)?saved.filter(g=>g&&validKey(g.id)&&typeof g.name==='string'&&g.name.trim()).slice(0,200):[];
 };
 const save=items=>{if(demo())simLinks=items;else write('pcLinks',items)};
 function games(){
   if(!allowed())return [];
   const pins=(Array.isArray(info().pins)?info().pins:[]).filter(g=>validPin(g?.id)&&['gamenative','winlator'].includes(g.runtime));
   return [...pins,...links()].map(g=>{
     const gn=g.runtime!=='winlator';
     return {id:g.id,name:String(g.name||'Windows-Spiel').slice(0,100),icon:gn?'steam':'wine',kind:gn?'GameNative':'Winlator',
       native:detected(gn?'gamenative':'winlator'),available:true,isGame:true,pcLink:true,bg:'#192237',hi:gn?'#176E8A':'#922e52'};
   });
 }
 function sync(response){
   if(response.platform!=='android')return;
   state=response.pc||{};
   poll(false);
 }
 function poll(redraw=true){
   clearTimeout(timer);
   if(!android?.pcStatus)return;
   const before=busy();
   try{pending=JSON.parse(android.pcStatus())||{}}catch{pending={}}
   if(busy())timer=setTimeout(()=>poll(),650);
   if(before&&!busy()&&redraw){
     refresh().then(()=>{if(active()&&document.querySelector('#popup').hidden)render(true)});
   }else if(redraw&&active()&&document.querySelector('#popup').hidden)render(true);
 }
 function command(id){
   if(demo())return false;
   try{if(android?.pcAction(id)){poll();return true}}catch{}
   show('Aktion nicht verfügbar. Prüfe die installierten Apps und den laufenden Vorgang.');
   return false;
 }
 function status(){
   const msg=(type,s)=>!s?.message?'':'<div class="pc-message apc-progress" role="status"><span>'+esc(s.message)+'</span>'+
     (s.busy?'<progress max="100" value="'+(Math.max(0,Math.min(100,Number(s.percent)))||0)+'"></progress>'+button('cancel-'+type,'Abbrechen'):'')+'</div>';
   return msg('install',pending.installer)+msg('files',pending.files)+(notice?'<p role="status" class="pc-message">'+esc(notice)+'</p>':'');
 }
 function card(id){
   const [label,ver,size,desc,icon]=clients[id],c=info()[id]||{},ready=c.installed;
   const compatible=!!c.supported,version=ready?String(c.version||'').slice(0,25):ver;
   const detail=ready?'Installiert':!compatible?'Nicht verfügbar':c.bundled?'In der APK':'Download · '+size;
   const start=ready?button('use:'+id,label+' öffnen'):compatible?button('install:'+id,'Einrichten'):'';
   const extra=ready?(id==='gamenative'?button('add','Spiel verknüpfen'):button('files','EXE auswählen')):'';
   return '<section class="pc-card pc-'+icon+'"><div class="pc-top"><b>'+ico(icon)+'</b><span class="'+(ready?'pc-ready':'')+'">'+
      esc(detail)+'</span></div><h3>'+label+' <small>'+esc(version)+'</small></h3><p>'+esc(desc)+'</p><div>'+start+extra+
      btn('apc:info:'+id,ico('info')+'<span>Hinweise zu '+label+'</span>','pc-info')+'</div></section>';
 }
 function row(g){
   return '<div class="pc-game"><strong>'+esc(g.name)+'<small>'+(validPin(g.id)?g.kind+' · Startbildschirm':sources[g.id.split(':')[1]]+' · '+g.id.split(':')[2])+
     '</small></strong><div>'+button('play:'+g.id,'Spielen','main')+button('unlink:'+g.id,'Entfernen')+'</div></div>';
 }
 function view(){
   const p=hub.profile(),cfg=info(),list=games();
   const spec=[p.model||'Android',p.arch==='arm64'?'ARM64':p.arch,p.ramMiB?(p.ramMiB/1024).toLocaleString('de-DE',{maximumFractionDigits:1})+' GiB RAM':''].filter(Boolean).join(' · ');
   const hint=demo()?'Simulation · Hier werden keine Apps oder Spiele installiert.':cfg.gamenative?.supported||cfg.winlator?.supported?
      'Android installiert die gewählten Komponenten als separate Apps.':'Prüfe, ob das Gerät ARM-Apps unterstützt. Winlator benötigt ARM64.';
   return '<div class="section pc-title"><h2>Windows-Spiele auf Android</h2>'+button('back','Zurück','pc-back')+'</div>'+
    '<div class="pc-scroll"><div class="pc-wrapper apc"><div class="pc-head"><div><strong>'+esc(spec)+'</strong><small>'+esc(hint)+'</small></div><div>'+
    button('refresh',ico('refresh')+(demo()?' Zurücksetzen':' Neu prüfen'))+'</div></div>'+status()+
    '<div class="pc-tiles">'+card('gamenative')+card('winlator')+'</div>'+
    '<section class="pc-owned"><div><h3>Meine Windows-Spiele</h3>'+button('pin','Aus GameNative übernehmen')+
    (detected('gamenative')?button('add','Mit Spiel-ID hinzufügen'):'')+'</div>'+
    (list.length?list.map(row).join(''):'<p>Verknüpfe ein installiertes Spiel, um es hier und in der Bibliothek zu starten.</p>')+'</section>'+
    '<div class="pc-foot"><p>Ob ein Spiel läuft, hängt von Grafiktreibern, Speicher und Kopierschutz ab. Bei Winlator wählst du das Spiel im Container.</p>'+
    button('compat','Kompatibilität prüfen')+'</div></div></div>';
 }
 function add(source='STEAM',num='',name=''){
   if(!detected('gamenative'))return setup('gamenative');
   if(!Object.prototype.hasOwnProperty.call(sources,source))return;
   const help=source==='STEAM'?'Die Zahl hinter /app/ in der Steam-Adresse ist die Spiel-ID. Du kannst auch den Steam-Link einfügen.':
     'Nutze die numerische ID aus GameNative. Einfacher geht es über die Startbildschirm-Verknüpfung.';
   const special='<div class="apc-fields"><label>Plattform<select id="apc-source">'+Object.entries(sources).map(([id,title])=>
     '<option value="'+id+'" '+(source===id?'selected':'')+'>'+title+'</option>').join('')+'</select></label>'+
     '<label>Spielname<input id="apc-name" autocomplete="off" maxlength="90" value="'+esc(name)+'" placeholder="z. B. Celeste"></label>'+
     '<label>Spiel-ID<input id="apc-id" autocomplete="off" maxlength="220" value="'+esc(num)+'" placeholder="z. B. 504230"></label></div>'+
     '<p id="apc-help">'+esc(help)+'</p><p id="apc-error" role="alert"></p>';
   dialog('Spiel verknüpfen','Das Spiel muss bereits in GameNative installiert sein.',[['apc:save','Verknüpfen'],['dismiss','Abbrechen']],special);
   document.getElementById('apc-source').onchange=e=>add(e.target.value,'',document.getElementById('apc-name').value);
 }
 function storeLink(){
   const name=document.getElementById('apc-name')?.value.trim();
   const source=document.getElementById('apc-source')?.value;
   let id=document.getElementById('apc-id')?.value.trim();
   const error=document.getElementById('apc-error');
   if(!error)return;
   if(source==='STEAM')id=id.match(/^https:\/\/store\.steampowered\.com\/app\/([1-9]\d{0,9})(?:[/?#].*)?$/i)?.[1]||id;
   const key='gn:'+source+':'+id;
   if(!validKey(key)||!name||name.length>90){error.textContent='Gib einen Namen und eine gültige positive Spiel-ID ein.';return}
   const rest=links().filter(g=>g.id!==key);
   if(rest.length>=200){error.textContent='Alle 200 Plätze belegt. Entferne zuerst eine Verknüpfung.';return}
   save([{id:key,name},...rest]);
   if(!links().some(g=>g.id===key&&g.name===name)){error.textContent='Kein lokaler Speicherplatz.';return}
   close();if(!active())enter();else render(true);
   show('Verknüpfung gespeichert.');
 }
 function play(key){
   const g=games().find(item=>item.id===key);
   if(!g&&!validKey(key))return;
   if(!detected(g?.kind==='Winlator'?'winlator':'gamenative'))return setup(g?.kind==='Winlator'?'winlator':'gamenative');
   close();
   if(demo())return show('Simulation · Auf Android wird das Spiel im Client gestartet.');
   try{if(android.pcGame(key)){if(g)logged(g.id);return}}catch{}
   dialog('Start nicht möglich','Prüfe die App, die Verknüpfung und die Installation des Spiels.',[['apc:refresh','Neu prüfen'],['dismiss','Zurück']]);
 }
 function setup(id){
   const c=info()[id], client=clients[id];
   if(!client)return;
   const text=demo()?'Simulation der Android-Einrichtung. Es wird nichts installiert.':!c?.supported?'Diese Version passt nicht zur erkannten Architektur.':
     (c.bundled?'ZOCKO enthält die Original-APK.':'ZOCKO lädt die Original-APK von GitHub ('+client[2]+').')+
     ' Android fragt nach deiner Bestätigung. Erlaube ZOCKO bei Bedarf als Installationsquelle und wähle anschließend erneut „Einrichten“.';
   dialog(client[0]+' einrichten',text,[...(c?.supported?[['apc:install:'+id,demo()?'Einrichtung simulieren':'Einrichten']]:[]),['apc:info:'+id,'Mehr erfahren'],['dismiss','Zurück']]);
 }
 function title(a){
   if(!a?.steamId||!validKey('gn:STEAM:'+a.steamId))return;
   if(!detected('gamenative'))return setup('gamenative');
   dialog(a.name+' · Windows','Installiere die Windows-Version zuerst in deiner GameNative-Bibliothek. ZOCKO kann den Installationsstand dort nicht auslesen.',
     [['apc:use:gamenative','GameNative zur Installation öffnen'],['apc:play:gn:STEAM:'+a.steamId,'Bereits installiert · Starten'],
     ['apc:link:'+a.id,'In ZOCKO verknüpfen'],['dismiss','Zurück']]);
 }
 async function action(key){
   if(!allowed())return;
   const [cmd,arg]=key.split(':'),rest=key.slice(cmd.length+1);
   if(cmd==='open'){close();enter();poll(false);return}
   if(cmd==='back'){close();return leave()}
   if(cmd==='refresh'){
     close();if(demo()){example=sample();simLinks=[];notice=''}else await refresh();
     render(true);return;
   }
   if(cmd==='add')return add();
   if(cmd==='save')return storeLink();
   if(cmd==='title')return title(get(arg));
   if(cmd==='link'){const g=get(arg);if(g?.steamId)return add('STEAM',g.steamId,g.name);return}
   if(cmd==='play')return play(rest);
   if(cmd==='unlink'||cmd==='remove'){
     const item=games().find(g=>g.id===rest);if(!item)return;
     if(cmd==='unlink')return dialog('Verknüpfung entfernen?',item.name+' bleibt im jeweiligen Client installiert.',[['apc:remove:'+rest,'Entfernen'],['dismiss','Abbrechen']]);
     close();
     if(validPin(rest)){if(!command('unpin:'+rest))return;await refresh()}
     else save(links().filter(g=>g.id!==rest));
     render(true);return;
   }
   if(cmd==='pin'){
     if(!detected('gamenative'))return setup('gamenative');
     return dialog('Startbildschirm-Verknüpfung','Wähle ZOCKO als Android-Start-App. Füge das installierte Spiel dann in GameNative zum Startbildschirm hinzu und bestätige in ZOCKO. Alternativ kannst du die Spiel-ID ohne Änderung der Start-App eintragen.',
       [...(!info().home?[['apc:home','Start-App auswählen']]:[]),['apc:use:gamenative','GameNative öffnen'],['apc:add','Spiel-ID verwenden'],['dismiss','Zurück']]);
   }
   if(cmd==='home'){
     close();if(demo()){example.home=true;notice='Simulation · ZOCKO als Start-App ausgewählt.';return render(true)}
     if(!android?.launch('home'))show('Wähle die Start-App in den Android-Einstellungen.');return;
   }
   if(cmd==='info'&&Object.prototype.hasOwnProperty.call(clients,arg)){
     const text=arg==='gamenative'?'Installiere Spiele über dein Konto in GameNative. Starte installierte Titel dann über eine Verknüpfung oder ihre Spiel-ID. ZOCKO erhält keine Passwörter.':
       'Lege in Winlator einen Container an und starte ihn. Unter D:\\ZOCKO öffnest du die kopierte EXE. Installiere auf C: und lege in Winlator eine Verknüpfung an. Winlator 11.3 erlaubt keinen externen Direktstart einzelner Spiele.';
     return dialog(clients[arg][0],text,[['apc:website:'+arg,'Originalprojekt öffnen'],['dismiss','Zurück']]);
   }
   if(cmd==='website'||cmd==='compat'){
     if(cmd==='website'&&!Object.prototype.hasOwnProperty.call(clients,arg))return;
     close();if(demo())return show('Vorschau · Externe Links bleiben geschlossen.');
     return command(cmd==='compat'?'compat':arg+'-web');
   }
   if(cmd==='cancel-install'||cmd==='cancel-files')return command(cmd);
   if(busy())return show('Warte, bis der laufende Vorgang beendet ist.');
   if(cmd==='files'){
     if(info().sdk<29)return dialog('Android 8 oder 9','Kopiere deine EXE mit dem Dateimanager in Downloads. Öffne sie dann in Winlator auf Laufwerk D.');
     return dialog('Windows-Dateien vorbereiten','Wähle eine vertrauenswürdige EXE und bei Bedarf die zugehörigen BIN-Dateien gemeinsam aus. ZOCKO kopiert sie in den geteilten Ordner Download/ZOCKO. Die Kopien bleiben nach der Deinstallation erhalten. Lass ZOCKO beim Kopieren geöffnet.',
       [['apc:copy','Dateien wählen'],['dismiss','Abbrechen']]);
   }
   if(cmd==='copy'){
     close();if(demo()){notice='Simulation · Öffne die EXE in Winlator unter D:\\ZOCKO.';return render(true)}
     return command('files');
   }
   if(!Object.prototype.hasOwnProperty.call(clients,arg))return;
   if(cmd==='install'&&info()[arg]?.supported&&!detected(arg)){
     close();if(!active())enter();
     if(demo()){example[arg].installed=true;notice='Simulation · '+clients[arg][0]+' eingerichtet.';return render(true)}
     return command('install-'+arg);
   }
   if(cmd==='use'&&detected(arg)){
     close();if(demo())return show('Simulation · Hier öffnet sich '+clients[arg][0]+'.');
     return command(arg);
   }
 }
 return {allowed,sync,games,view,action,busy,play};
};
