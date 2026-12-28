// ZOCKO OS reads standard ROMs folders. The menu never passes a device, path or URL.
const romImport=(()=>{
 const title='Spiele übertragen', back=['os:roms','Zur Auswahl'], space=['os:ota-storage','Speicherplatz'];
 let ticket='';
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
   panel(title,'Spiele direkt vom USB-Laufwerk oder kopiere Spiele in den Datenbereich der Systemkarte. Der Ordner ROMs im Windows-Explorer liegt auf der kleinen Startpartition.',
     [...(status?[status]:[]),['os:share','Vom PC im Heimnetz'],['os:rom-drive','USB-Spielespeicher'],['os:rom-usb','Von USB kopieren'],
     ['os:rom-card','Aus ROMs auf der Karte'],space,['dismiss','Schließen']],
     '<div class="local-note">Nutze vorher „Speicher erweitern“, falls noch Platz auf der Karte ungenutzt ist. 1,5 GiB bleiben für ZOCKO frei.</div>');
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
     r.allVerified&&r.source==='card'?'Alle übernommenen Dateien sind geprüft. Teste deine Spiele und sichere sie separat. Entferne danach bei ausgeschaltetem Pi am PC nur die gesicherten Originale aus ROMs, falls du Platz brauchst.':
     r.skipped?'Vorhandene oder nicht unterstützte Dateien wurden übersprungen. Lass die Originale auf der Quelle.':'';
   const stats=[['Quelle',r.source==='usb'?'USB-Speicher':'Karte · ROMs'],['Zum Kopieren',r.count+' · '+amount(r.bytes)],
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
 function usbList(page){
   const games=nativeGames.filter(a=>a.source==='usb');
   const last=Math.max(0,Math.ceil(games.length/8)-1);
   page=Math.min(Math.max(0,page|0),last);
   return panel('USB-Spiele',games.length?games.length+' Spiele · Seite '+(page+1)+' von '+(last+1):'Keine unterstützten Spiele gefunden.',
     [...games.slice(page*8,page*8+8).map(a=>['retro:launch:'+a.id,a.name+' · '+system(a.system).name]),
      ...(page>0?[['os:rom-list-'+(page-1),'Vorige Seite']]:[]),
      ...(page<last?[['os:rom-list-'+(page+1),'Nächste Seite']]:[]),drive,['dismiss','Schließen']]);
 }
 async function storage(action){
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
     'Schließe einen USB-Stick oder eine externe Festplatte mit einer exFAT- oder FAT32-Partition an. Verwende exFAT für Dateien ab 4 GiB.',
     [['os:rom-use','Als Spielespeicher nutzen'],...(state.remembered?[memory]:[]),back,['dismiss','Schließen']],
     '<div class="local-note">Lege zum Beispiel ROMs/snes/Spiel.sfc oder ROMs/ps2/Spiel.iso an. Verwende nur eigene, vertrauenswürdige Spiele und ein separates Laufwerk ohne Startsystem oder Update. ZOCKO liest die Spiele direkt und formatiert nichts.</div>');
   const info=facts?.total?amount(facts.free)+' frei von '+amount(facts.total):'Speicherplatz unbekannt';
   return panel(drive[1],info+' · '+count+' Spiele · '+(state.remembered?'Verbindet beim Start':'Für diese Sitzung verbunden'),
     [...(count?[['os:rom-list-0','USB-Spiele öffnen']]:[]),memory,['os:rom-eject','Sicher auswerfen'],['dismiss','Schließen']],
     '<div class="local-note">'+(count?'Spiele erscheinen auch in der Bibliothek und in Retro. ':'Lege unterstützte Einzeldateien in ROMs im jeweiligen Systemordner ab. ')+
     'ZOCKO liest direkt von USB. Spielstände bleiben auf der Systemkarte. Vor dem Abziehen Spiele beenden und auswerfen. Auswerfen schaltet die Automatik aus.</div>');
 }
 function action(cmd){
   if(cmd.startsWith('rom-list-'))return usbList(Number(cmd.slice(9)));
   const action={'rom-drive':'status','rom-use':'open','rom-eject':'eject','rom-remember':'remember','rom-forget':'forget'}[cmd];
   if(action)return storage(action);
   if(cmd==='rom-library'){close();changePage(1);return refresh().then(()=>render(true))}
   if(cmd==='rom-usb'||cmd==='rom-card'){
     const card=cmd==='rom-card';
     return panel(card?'Spiele der Startkarte':'Von USB kopieren',
       card?'ZOCKO durchsucht den sichtbaren Ordner ROMs der eingelegten Systemkarte und kopiert ausgewählte Formate in die Datenpartition.':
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
