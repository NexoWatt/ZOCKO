// GALAXIO OS reads standard ROMs folders. The menu never passes a device, path or URL.
const romImport=(()=>{
 const title='Spiele übertragen', back=['os:roms','Zur Auswahl'], space=['os:ota-storage','Speicherplatz'];
 let ticket='';
 const pc=()=>hub.profile()?.arch==='x86_64';
 const amount=n=>!Number.isFinite(n)?'–':n>=1073741824?
   (n/1073741824).toLocaleString('de-DE',{maximumFractionDigits:2})+' GiB':Math.ceil(n/1048576)+' MiB';
 function panel(heading,info,buttons,extra=''){
   dialog(heading,info,buttons,extra);
   modal.firstChild.classList.add('local-games');
   return modal.firstChild;
 }
 function chooseSource(state){
   ticket='';
   const status=state?.busy||state?.stage==='ready'?['os:rom-status','Laufender Import']:
      state?.stage&&state.stage!=='idle'?['os:rom-status','Letztes Ergebnis']:null;
   const card=pc()?
     (state?.cardSource===true?[['os:rom-card','Alte ROMs übernehmen']]:[]):
     [['os:rom-card','Aus ROMs auf der Karte']];
   panel(title,pc()?'Kopiere ROMs vom PC oder USB-Stick in den Datenbereich der internen Platte. Alternativ kannst du direkt vom USB-Laufwerk spielen.':
     'Spiele direkt vom USB-Laufwerk oder kopiere Spiele in den Datenbereich der Systemkarte. Der Ordner ROMs im Windows-Explorer liegt auf der kleinen Startpartition.',
     [...(status?[status]:[]),['os:share','Vom PC im Heimnetz'],['os:rom-drive','USB-Spielespeicher'],['os:rom-usb','Von USB kopieren'],
     ...card,space,['dismiss','Schließen']],
     '<div class="local-note">Nutze vorher „Speicher erweitern“, falls noch Platz auf dem Laufwerk ungenutzt ist. 1,5 GiB bleiben für GALAXIO frei.</div>');
 }
 function report(r,existing){
   if(r.busy){
     const item=existing||panel(title,'',[['dismiss','Ausblenden'],['os:rom-cancel','Abbrechen']],
       '<progress max="100" aria-label="Kopierte Daten"></progress>');
     item.querySelector('p').textContent=r.message+(r.bytes?' '+amount(r.done)+' von '+amount(r.bytes)+' · '+r.verified+' geprüft.':'');
     const bar=item.querySelector('progress');
     if(r.bytes)bar.value=Math.max(0,Math.min(100,Math.floor(100*r.done/r.bytes)));
     setTimeout(()=>{if(!modal.hidden&&item===modal.firstChild)send({action:'rom-status'},false,item)},850);
     return;
   }
   const ready=r.stage==='ready'&&r.token;
   ticket=ready?r.token:'';
   const note=ready?'Die Quelldateien bleiben erhalten. Vorhandene Dateien werden nicht überschrieben. Lass den Datenträger bis zum Abschluss angeschlossen.':
     r.allVerified&&r.source==='card'&&pc()?'Die Kopien im Datenbereich sind geprüft. Die Originale auf der alten Startpartition bleiben erhalten.':
     r.allVerified&&r.source==='card'?'Alle übernommenen Dateien sind geprüft. Teste deine Spiele und sichere sie separat. Entferne danach bei ausgeschaltetem Pi am PC nur die gesicherten Originale aus ROMs, falls du Platz brauchst.':
     r.skipped?'Vorhandene oder nicht unterstützte Dateien wurden übersprungen. Lass die Originale auf der Quelle.':'';
   const stats=[['Quelle',r.source==='usb'?'USB-Speicher':pc()?'Bisherige Startpartition':'Karte · ROMs'],['Zum Kopieren',r.count+' · '+amount(r.bytes)],
     ['Kopiert und geprüft',String(r.verified)],['Übersprungen',String(r.skipped)]];
   const buttons=ready?[['os:rom-cancel','Abbrechen'],['os:rom-import','Jetzt kopieren']]:
     [...(r.verified?[['os:rom-library','Bibliothek öffnen']]:[]),back,space,['dismiss','Schließen']];
   panel(ready?'Import bestätigen':title,r.message,buttons,
     '<div class="game-facts">'+stats.map(([k,v])=>'<div><small>'+esc(k)+'</small><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
     (note?'<div class="local-note">'+esc(note)+'</div>':''));
 }
 async function send(data,overview=false,existing=null){
   const current=existing||panel(title,'Speicher wird geprüft …',[['dismiss','Ausblenden']]);
   let state;
   try{state=await hostAPI('os',data)}catch{}
   if(modal.hidden||modal.firstChild!==current)return;
   if(overview)return chooseSource(state);
   if(!state?.ok)return panel(title,state?.error||'Importstatus nicht erreichbar.',[back,space]);
   if(!state.busy&&state.verified){
     await refresh();
     if(modal.hidden||modal.firstChild!==current)return;
     render(true);
   }
   report(state,existing);
 }
 const drive=['os:rom-drive','USB-Spielespeicher'];
 const metrics=['os:rom-measure','ASCHORBIT-Messungen'];
 const eject=['os:rom-eject','Sicher auswerfen'];
 async function measurements(action){
   const heading=metrics[1];
   const current=panel(heading,action==='status'?'Stick wird geprüft …':action==='measure-off'?
     'Speichern wird beendet …':'Messungen werden kopiert. Lass den Stick angeschlossen.',[['dismiss','Ausblenden']]);
   const request={action:'rom-usb-'+action};
   if(action==='measure-on')request.confirm='yes';
   let state;
   try{state=await hostAPI('os',request)}catch{}
   if(modal.hidden||modal.firstChild!==current)return;
   if(!state?.ok||!state.active)return panel(heading,state?.error||
     (state?.ok?'Verbinde zuerst den Spielestick.':'USB-Status nicht erreichbar.'),
     [['os:rom-measure','Erneut prüfen'],drive,['dismiss','Schließen']]);
   const folder='ZOCKO-MESSUNGEN/ASCHORBIT/'+(pc()?'AK1-PC-x86_64':'Pi5-ARM64');
   const note=text=>'<div class="local-note">'+esc(text)+'</div>';
   const local=note('USB-Ordner · '+folder);
   if(!state.measurements)return panel(heading,
     (action==='measure-off'?'Speichern auf USB ausgeschaltet. ':'')+
     'Nach dem Einschalten kopiert GALAXIO bis zu 32 aktuelle Testberichte und danach neue Messungen auf diesen Stick. Die Originale bleiben auf dem Gerät.',
     [drive,['os:rom-measure-on','Für diese Sitzung einschalten'],eject,['dismiss','Schließen']],
     local+note('Beende vor dem Einschalten alle Spiele. Es werden nur Messdaten als JSON kopiert. Es erfolgt kein Upload.'));
   const r=state.report;
   const count=k=>Number.isSafeInteger(r?.[k])&&r[k]>=0?r[k]:0;
   const result=r?note(count('copied')+' neu kopiert · '+count('existing')+' vorhanden'+
     (count('skipped')?' · '+count('skipped')+' übersprungen':'')+
     (count('failed')?' · '+count('failed')+' fehlgeschlagen':'')+
     (r.limited?' · Die Auswahl wurde begrenzt.':'')):'';
   const failure=typeof r?.error==='string'&&r.error?r.error.slice(0,200):
     count('failed')?'Prüfe den Stick und kopiere erneut. Die Originale liegen auf dem Gerät.':'';
   panel(heading,'Für diese Sitzung aktiv. Neue Messungen werden nach jedem abgeschlossenen Test auf USB kopiert.',
     [drive,['os:rom-measure-sync',failure?'Erneut kopieren':'Jetzt kopieren'],
       ['os:rom-measure-off','USB-Kopie ausschalten'],eject,['dismiss','Schließen']],
     local+result+note(failure||'Beende vor dem Ausschalten oder Auswerfen alle Spiele.'));
 }

 function usbList(page){
   const games=nativeGames.filter(a=>a.source==='usb');
   const last=Math.max(0,Math.ceil(games.length/8)-1);
   page=Math.min(Math.max(0,page|0),last);
   return panel('USB-Spiele',games.length?games.length+' Spiele · Seite '+(page+1)+' von '+(last+1):'Keine unterstützten Spiele gefunden.',
     [...games.slice(page*8,page*8+8).map(a=>['retro:launch:'+a.id,a.name+' · '+system(a.system).name]),
      ...(page>0?[['os:rom-list-'+(page-1),'Vorige Seite']]:[]),
      ...(page<last?[['os:rom-list-'+(page+1),'Nächste Seite']]:[]),drive,['dismiss','Schließen']]);
 }
 // Every page change re-checks both the mounted device and the signed catalogue.
 // Button actions contain a validated catalogue ID, never a path from USB.
 const packagePage=(games,page,free,errors)=>{
   const last=Math.max(0,Math.ceil(games.length/6)-1);
   page=Math.min(Math.max(0,page|0),last);
   const options=games.slice(page*6,page*6+6).map(g=>{
     const title=window.zockoGames.packageTitle(g);
     const state=title?window.zockoGames.packageState(g):window.zockoGames.usbState(g);
     return ['games:native:'+g.id,g.name+(g.freeTest===true?' · Testfassung':'')+' · '+state];
   });
   const info=games.length+' Spiele · '+free+' MiB auf dem Gerät frei'+(last?' · Seite '+(page+1)+' von '+(last+1):'');
   const view=panel('GALAXIO-Spiele auf USB',info,
     [...options,...(page>0?[['os:rom-packages-'+(page-1),'Vorige Seite']]:[]),
       ...(page<last?[['os:rom-packages-'+(page+1),'Nächste Seite']]:[]),
       ...(errors.length?[['os:rom-package-errors','Hinweise prüfen']]:[]),metrics,drive,['dismiss','Schließen']]);
   view.classList.add('zs-list');
   window.zockoGames.coverList();
 };
 async function storage(action,page=null){
   const current=panel(drive[1],'Laufwerk wird geprüft …',[['dismiss','Schließen']]);
   let state;
   try{state=await hostAPI('os',{action:'rom-usb-'+action})}catch{}
   if(action!=='status'||state?.ok){await refresh();render(true)}
   if(modal.hidden||modal.firstChild!==current)return;
   if(!state?.ok)return panel(drive[1],state?.error||'Kein Zugriff auf den Systemdienst.',[drive,back,['dismiss','Schließen']]);
   const facts=state.storage;
   const count=nativeGames.filter(a=>a.source==='usb').length;
   const memory=state.remembered?['os:rom-forget','Automatik ausschalten']:['os:rom-remember','Beim Start verbinden'];
   if(!state.active)return panel(drive[1],
     (action==='eject'?'Ausgeworfen. Du kannst das Laufwerk jetzt abziehen. ':state.remembered?'Gespeichertes Laufwerk ist getrennt. ':'')+
     'GALAXIO sucht auf USB nach einer passenden exFAT- oder FAT32-Partition mit dem Ordner ROMs. Zusätzliche Partitionen ohne Spieleordner können bleiben. Ab 4 GiB pro Datei ist exFAT nötig.',
     [['os:rom-use','Als Spielespeicher nutzen'],...(state.remembered?[memory]:[]),back,['dismiss','Schließen']],
     '<div class="local-note">Lege .zgame-Pakete in ROMs/ZOCKO-Spiele ab. Für Retro-Spiele nutze z. B. ROMs/snes/Spiel.sfc. Verwende einen eigenen Spielestick ohne Startsystem oder Update. GALAXIO formatiert nichts.</div>');
   const info=facts?.total?amount(facts.free)+' frei von '+amount(facts.total):'Speicherplatz unbekannt';
   let status;
   try{status=await hostAPI('os',{action:'native-status'})}catch{}
   if(modal.hidden||modal.firstChild!==current)return;
   const ui=window.zockoGames;
   const ok=status?.ok&&Array.isArray(status.games);
   if(ok)ui.learnCovers(status.games);
   const packages=ok?status.games.filter(g=>g?.packageAvailable===true&&
     (ui.packageTitle(g)||ui.usbTitle(g)&&g.usbPlayable===true)):[];
   const errors=Array.isArray(status?.usbErrors)?status.usbErrors.filter(s=>typeof s==='string'&&s.trim()).slice(0,6):[];
   if(!ok)errors.unshift('Die GALAXIO-Spielpakete konnten nicht geprüft werden.');
   if(page==='errors'&&errors.length)return panel('Hinweise zum Spielestick','Bitte die markierten Pakete prüfen.',
     [drive,['dismiss','Schließen']],errors.map(s=>'<div class="local-note">'+esc(s.slice(0,250))+'</div>').join(''));
   if(packages.length>1&&(action==='open'||Number.isInteger(page)))
     return packagePage(packages,page??0,status.free,errors);
   const quick=[];
   const total=count+packages.length;
   let note=count?'Deine Retro-Spiele erscheinen in der Bibliothek. ':
     'Lege .zgame-Pakete in ROMs/ZOCKO-Spiele oder Retro-Spiele im jeweiligen Systemordner ab. ';
   if(packages.length===1){
     const g=packages[0];
     const ready=ui.packageTitle(g)?ui.packageReady(g):g.available&&g.installSpace!==false;
     const text=ui.packageTitle(g)?ui.packageState(g):g.entitled?'Details':'Freischaltung prüfen';
     quick.push([ready?'games:install:'+g.id:'games:native:'+g.id,
       ready?g.name+(g.updateAvailable?' aktualisieren':' installieren'):g.name+' · '+text]);
     if(ready)quick.push(['games:native:'+g.id,'Weitere Spieloptionen']);
     else if(g.developerRequired&&g.entitled!==true)quick.push(['premium:home','Entwicklertest aktivieren']);
     note=ready?'Nach der Installation kannst du auch ohne Stick spielen. ':g.installed?'Das Spiel ist auf dem Gerät installiert. ':'';
     if(g.freeTest===true)note='Kostenlose Testfassung in dieser Beta. '+note;
   }else if(packages.length>1){
     quick.push(['os:rom-packages-0','GALAXIO-Spiele öffnen · '+packages.length]);
     note='Wähle ein Spiel zum Installieren oder Aktualisieren. ';
   }
   if(errors.length){
     note=errors[0].slice(0,170)+' ';
     if(errors.length>1||errors[0].length>170)quick.push(['os:rom-package-errors','Hinweise prüfen']);
   }
   if(errors.length||!packages.length)quick.push(['os:rom-drive','Erneut prüfen']);
   return panel(drive[1],info+' · '+total+(total===1?' Spiel':' Spiele')+' · '+(state.remembered?'Verbindet beim Start':'Für diese Sitzung verbunden'),
     [...quick,...(count?[['os:rom-list-0','USB-Spiele öffnen']]:[]),metrics,memory,eject,['dismiss','Schließen']],
     '<div class="local-note">'+esc(note)+'Spielstände bleiben auf dem Gerät. Vor dem Abziehen Spiele beenden und sicher auswerfen. Auswerfen schaltet die Automatik aus.</div>');
 }
 function action(cmd){
   if(cmd==='rom-measure')return measurements('status');
   if(['rom-measure-on','rom-measure-sync','rom-measure-off'].includes(cmd))return measurements(cmd.slice(4));
   if(cmd==='rom-package-errors')return storage('status','errors');
   if(/^rom-packages-[0-9]+$/.test(cmd))return storage('status',Number(cmd.slice(13)));
   if(cmd.startsWith('rom-list-'))return usbList(Number(cmd.slice(9)));
   const action={'rom-drive':'status','rom-use':'open','rom-eject':'eject','rom-remember':'remember','rom-forget':'forget'}[cmd];
   if(action)return storage(action);
   if(cmd==='rom-library'){close();changePage(1);return refresh().then(()=>render(true))}
   if(cmd==='rom-usb'||cmd==='rom-card'){
     const card=cmd==='rom-card';
     return panel(card?(pc()?'Alte ROMs übernehmen':'Spiele der Startkarte'):'Von USB kopieren',
       card&&pc()?'GALAXIO sucht auf der bisherigen Startpartition nach ROMs und kopiert sie nach Bestätigung in den Datenbereich. Die Originale bleiben erhalten.':
       card?'GALAXIO durchsucht den sichtbaren Ordner ROMs der eingelegten Systemkarte und kopiert ausgewählte Formate in die Datenpartition.':
       'Schließe ein FAT32- oder exFAT-Laufwerk mit einem Ordner ROMs an. Lege jedes Spiel in den Systemordner, zum Beispiel ROMs/snes oder ROMs/ps2. Für Dateien ab 4 GiB brauchst du exFAT.',
       [[card?'os:rom-card-scan':'os:rom-scan','Zum Kopieren suchen'],...(card?[]:[drive]),back],
       '<div class="local-note">Beende externe Spiele und Apps. Verwende nur eigene, vertrauenswürdige Spiele. Du bestätigst den Import erst nach der Suche.</div>');
   }
   if(cmd==='rom-import'&&ticket){
     const token=ticket;
     ticket='';
     return send({action:'rom-import',confirm:'yes',token});
   }
   if(['rom-card-scan','rom-scan','rom-status','rom-cancel'].includes(cmd))return send({action:cmd});
   return send({action:'rom-status'},true);
 }
 return {action};
})();
