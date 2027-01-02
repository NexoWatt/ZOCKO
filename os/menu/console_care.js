// Console maintenance. No background network scan or arbitrary file actions.
const osCare=(()=>{
 const key='gameUpdates.v1', labels={off:'Aus',local:'Nur lokale Pakete',online:'Lokal und online'};
 const mode=()=>Object.hasOwn(labels,read(key,''))?read(key,'off'):'off';
 const idle=()=>host==='linux'&&modal.hidden&&!pcOpen&&tab===0&&document.hasFocus()&&!document.hidden&&!osClockGameOpen();
 const call=(action,params={})=>hostAPI('os',{action,...params});
 let busy=false,started=false,timer,info='',lastError=0;
 function settings(){
   const choice=m=>['os:care-set-'+m,(m===mode()?'✓ ':'')+labels[m]];
   dialog('Spielupdates',(info?info+' ':'')+'GALAXIO aktualisiert im Startmenü nur installierte eigene Spiele. Lokale Pakete liegen im Spielordner oder auf dem verbundenen USB-Spielespeicher. Online sind zusätzlich freigegebene Downloads möglich. Entwicklerpakete bleiben manuell.',[
     choice('off'),choice('local'),choice('online'),['os:care-scan','Jetzt prüfen'],['os:care-reload','Bibliothek neu laden'],['dismiss','Schließen']]);
 }
 async function scan(){
   return osRequest({action:'native-status'},'Spielupdates','Prüfe verfügbare Pakete …',r=>{
     const list=r.games.filter(g=>g.source==='ZOCKO'&&g.installed&&g.updateAvailable);
     const items=list.filter(g=>/^[a-z0-9_-]{1,48}$/.test(g.id)).map(g=>['games:native:'+g.id,g.name+' · '+g.installedVersion+' → '+g.version]);
     dialog('Spielupdates',r.busy?r.message:list.length?'Wähle ein Spiel für die Einzelheiten.':(r.usbErrors?.[0]||'Keine neueren Pakete für installierte GALAXIO-Spiele gefunden.'),
       [...items,['os:care-games','Automatik einstellen'],['os:rom-drive','USB-Spielespeicher'],['dismiss','Schließen']]);
     modal.firstChild.classList.add('local-games');
   });
 }
 function schedule(delay){
   clearTimeout(timer);
   if(mode()!=='off')timer=setTimeout(tick,delay);
 }
 async function tick(){
   if(busy||mode()==='off')return;
   if(!idle())return schedule(60000);
   busy=true;
   let delay=300000;
   try{
     const [ota,dl]=await Promise.all([call('ota-status'),hostAPI('download-status')]);
     if(!ota?.ok||ota.busy||ota.ready||ota.prepared||!dl?.ok||dl.running||!idle()||mode()==='off')return;
     let v=await call('native-update-next',{confirm:mode()});
     if(!v?.ok){info=v?.error||'Prüfung zurückgestellt.';return}
     if(!v.busy){info=v.pending?'Für einige Updates ist ein manueller Schritt nötig.':'Keine ausstehenden Spielupdates.';return}
     const game=v.current;
     info='Spielupdate läuft. Lass den Spielespeicher angeschlossen.';
     if(idle())show(info);
     for(let i=0;i<600&&v.busy;i++){
       await new Promise(done=>setTimeout(done,3000));
       v=await call('native-status');
       if(!v?.ok||v.current!==game)return;
     }
     if(v.busy)return;
     info=v.message||'Update abgeschlossen.';
     if(idle())show(info);
     if(v.progress===100){
       if(idle()){await refresh();if(idle())render(true)}
       delay=30000;
     }else{
       lastError=Date.now();
       delay=1800000;
     }
   }catch{info='Spielupdates gerade nicht erreichbar.'}
   finally{busy=false;schedule(delay)}
 }
 function boot(){
   if(started)return;
   started=true;
   schedule(30000);
   window.addEventListener('focus',()=>{if(!busy&&Date.now()-lastError>1800000)schedule(30000)});
 }
 function report(r,history=false){
   const f=r.report,metrics=f.messwerte;
   const facts=[];
   if(f.bild.width&&f.bild.height)facts.push(f.bild.width+' × '+f.bild.height+(f.bild.hz?' bei '+f.bild.hz+' Hz':''));
   facts.push(f.gpu===true?'GPU aktiv':f.gpu===false?'Softwaregrafik':'GPU-Status offen',
      'HDMI-Ton '+(f.hdmiTon?(f.tonAktiv?'ausgewählt':'stumm'):'nicht aktiv'),
      'Bluetooth-Adapter '+f.bluetooth,'Gamepads '+(metrics.pads??'–'));
   if(Number.isFinite(metrics.cpu))facts.push('CPU '+metrics.cpu+' °C');
   if(Number.isFinite(f.luefter))facts.push('Lüfter '+f.luefter+' U/min');
   if(Number.isFinite(f.start.anzeige_s))facts.push('Anzeige nach '+f.start.anzeige_s+' s');
   if(Number.isFinite(f.start.logoAngefordert_s))facts.push('Logo angefordert nach '+f.start.logoAngefordert_s+' s ab Kernelstart');
   const groups=Object.entries(f.treiber).map(([k,[total,bound]])=>k+' '+bound+'/'+total);
   const detail=f.hinweise.length?f.hinweise.join(' · '):'Keine Auffälligkeit bei dieser Prüfung.';
   const recent=f.ereignisse.slice(-8).reverse().map(e=>e.sekunde+' s · '+e.ereignis);
   const body=history?(recent.length?'Seit dem Systemstart in dieser Sitzung · '+recent.join(' / '):'Bisher keine Einträge.'):
     facts.join(' · ')+'. '+(groups.length?'Treiber gebunden · '+groups.join(', ')+'. ':'')+detail;
   dialog(history?'Fehlerprotokoll':'Treiber & Fehlerbericht',body,[
    ['dismiss','Schließen'],history?['os:care-check','Aktuell']:['os:care-log','Fehlerprotokoll'],
    ['os:care-export','Auf USB speichern'],['os:audio','Ton prüfen'],['os:bt','Controller']]);
   modal.firstChild.classList.add('local-games');
 }
 function action(cmd){
   if(cmd==='care-reload'){close();return refresh().then(()=>{clock();render(true);show('Bibliothek aktualisiert')})}
   if(cmd==='care-games')return settings();
   if(cmd==='care-scan')return scan();
   if(cmd.startsWith('care-set-')){
     const value=cmd.slice(9);
     if(!Object.hasOwn(labels,value))return;
     write(key,value);
     info=mode()!==value?'Einstellung konnte nicht gespeichert werden.':value==='off'?'Begonnene Updates laufen zu Ende.':'Nächste Prüfung im Startmenü.';
     schedule(5000);return settings();
   }
   if(cmd==='care-export')return dialog('Diagnose auf USB speichern?',
     'Verwende den verbundenen USB-Spielespeicher. GALAXIO schreibt einen Bericht in ZOCKO-MESSUNGEN/ASCHORBIT. Enthalten sind Messwerte und Fehlerkategorien, keine Kontodaten oder Tasteneingaben.',
     [['dismiss','Abbrechen'],['os:rom-drive','USB-Spielespeicher'],['os:care-write','Bericht speichern']]);
   if(cmd==='care-write')return osRequest({action:'console-export',confirm:'yes'},'USB-Bericht','Speichere Bericht …',r=>{
     dialog('Diagnose gespeichert','ZOCKO-MESSUNGEN/ASCHORBIT/'+r.file+(r.restored?'':' · USB-Messordner noch aktiv. Bitte sicher auswerfen.'),
       [['dismiss','Schließen'],['os:rom-drive','USB-Spielespeicher']]);
   },[['os:rom-drive','USB-Spielespeicher']]);
   if(cmd==='care-check'||cmd==='care-log')return osRequest({action:'console-report'},'Systemdiagnose','Prüfe Treiber, Eingabe und Ton …',r=>report(r,cmd==='care-log'));
 }
 return {action,boot};
})();
