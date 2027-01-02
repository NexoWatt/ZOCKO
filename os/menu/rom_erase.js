// Only opaque local IDs go to the host. A confirmation belongs to one open dialog.
const romErase=(()=>{
 const perPage=4;
 let ticket=null, inboxPage=null, busy=false;
 const local=a=>host==='linux'&&a?.source==='local'&&a.available!==false&&
   /^rom:[a-f0-9]{32}$/.test(a.id)&&!['cue','gdi','m3u','m3u8','scummvm'].includes(a.ext);
 const current=panel=>!modal.hidden&&modal.firstChild===panel;
 const size=n=>{
   const units=['B','KiB','MiB','GiB','TiB'];
   let i=0;
   while(n>=1024&&i<units.length-1){n/=1024;i++}
   return n.toLocaleString('de-DE',{maximumFractionDigits:2})+' '+units[i];
 };
 const download=a=>typeof a?.id==='string'&&/^inbox:[a-f0-9]{32}$/.test(a.id)&&typeof a.name==='string'&&
   a.name.length>0&&!a.name.startsWith('.')&&!/[\\/\x00-\x1f]/.test(a.name)&&
   !/\.(?:crdownload|part|partial|tmp|download)$/i.test(a.name)&&Number.isSafeInteger(a.size)&&a.size>=0;
 async function list(page){
   ticket=inboxPage=null;
   dialog('Spiele löschen','Downloads werden geprüft …',[['os:downloads','Zu Downloads']]);
   const waiting=modal.firstChild;
   let data;
   try{data=await hostAPI('os',{action:'rom-inbox'})}catch{}
   if(!current(waiting))return;
   const available=data?.ok&&Array.isArray(data.items);
   const files=available?data.items.filter(download):[];
   const games=[...files,...nativeGames.filter(local)];
   const pages=Math.max(1,Math.ceil(games.length/perPage));
   page=Math.min(page,pages-1);
   const start=page*perPage;
   const visible=games.slice(start,start+perPage);
   const rows=visible.map(a=>{
     const only=download(a);
     const label=only?'Nur Download · '+size(a.size):system(a.system)?.name||a.system;
     return btn('os:rom-erase:'+a.id,'<b>'+esc(a.name)+(!only&&a.ext?'.'+esc(a.ext):'')+
       '</b><small>'+esc(label)+'</small>','plain');
   }).join('');
   const options=[['os:downloads','Zu Downloads']];
   if(page>0)options.push(['os:rom-manage:'+(page-1),'Zurück']);
   if(page+1<pages)options.push(['os:rom-manage:'+(page+1),'Weiter']);
   dialog('Spiele löschen',games.length?
     'Interner Speicher · Seite '+(page+1)+' von '+pages+'. Wähle eine Datei für die Vorschau.':
     'Keine einzeln löschbaren Spieldateien im internen Speicher gefunden.',options,
     '<div class="os-list" data-erase-page="'+page+'">'+rows+'</div>'+
     (available?'':'<div class="local-note">Downloads konnten nicht geprüft werden. Hier siehst du nur Spiele aus der Bibliothek.</div>')+
     '<div class="local-note">Originale auf der Startpartition oder auf USB-Speichern bleiben erhalten.</div>');
   inboxPage={panel:modal.firstChild,files:visible.filter(download)};
 }
 async function preview(id){
   ticket=null;
   const file=inboxPage&&current(inboxPage.panel)&&inboxPage.files.find(a=>a.id===id);
   inboxPage=null;
   const game=nativeGames.find(a=>a.id===id);
   if(!file&&!local(game))return show('Bitte die Datei im internen Speicher erneut auswählen.');
   const page=modal.querySelector('[data-erase-page]')?.dataset.erasePage;
   const back=page===undefined?'dismiss':'os:rom-manage:'+page;
   dialog(file?'Download prüfen':'Spieldatei prüfen',file?'GALAXIO prüft den Download …':
     'GALAXIO prüft die Datei und zugehörige Downloads …',[[back,'Abbrechen']]);
   const waiting=modal.firstChild;
   let data;
   try{data=await hostAPI('os',{action:'rom-delete-preview',id})}catch{}
   if(!current(waiting))return;
   if(!data?.ok||!data.token||!data.path||!Number.isSafeInteger(data.size)||data.size<0||
      !Array.isArray(data.downloads))return dialog('Löschen nicht möglich',
        data?.error||'Die Spieldatei konnte nicht geprüft werden.',[[back,'Zurück']]);
   if(file&&(data.path!=='Downloads/'+file.name||data.size!==file.size||data.downloads.length))
     return dialog('Download geändert','Bitte den Download erneut auswählen.',[[back,'Zurück']]);
   const downloads=data.downloads.length?
     '<div class="local-note">Auch diese Downloads werden gelöscht</div>'+
     data.downloads.map(name=>'<div><bdi>'+esc(name)+'</bdi></div>').join(''):'';
   dialog(file?'Download endgültig löschen?':'Spiel endgültig löschen?',
     'Das Löschen lässt sich nicht rückgängig machen. '+(file?
       'Bei einem Archiv wird die ganze Datei einschließlich aller Inhalte entfernt.':'Deine Spielstände bleiben erhalten.'),
     [[back,'Abbrechen'],['os:rom-remove','Endgültig löschen']],
     '<div class="game-facts"><div><small>'+(file?'Nur Download':'Spieldatei')+'</small><strong><bdi>'+esc(data.path)+
     '</bdi></strong></div><div><small>Gesamtgröße</small><strong>'+size(data.size)+'</strong></div></div>'+downloads);
   modal.firstChild.classList.add('local-games');
   ticket={id,token:data.token,panel:modal.firstChild,back,page,only:!!file};
 }
 async function remove(){
   if(!ticket||!current(ticket.panel))return;
   const {id,token,back,page,only}=ticket;
   ticket=null;
   busy=true;
   try{
     dialog(only?'Download löschen':'Spiel löschen','Die bestätigten Dateien werden entfernt …',[['dismiss','Ausblenden']]);
     const waiting=modal.firstChild;
     let result;
     try{result=await hostAPI('os',{action:'rom-delete',id,token,confirm:'yes'})}catch{}
     if(!result?.ok){
       const error=result?.error||'Das Ergebnis konnte nicht geprüft werden. Bitte die Bibliothek neu laden.';
       if(current(waiting))dialog('Löschen nicht bestätigt',error,[[back,'Zurück']]);
       else show(error);
       return;
     }
     // Keep the emulator's save data, even when it uses this game's identifier.
     if(!only){
       fav=fav.filter(key=>key!==id);
       recent=recent.filter(key=>key!==id);
       write('favorites',fav);write('recent',recent);
       osStreams.forgetId(id);
       nativeGames=nativeGames.filter(a=>a.id!==id);
     }
     await refresh();
     const visible=current(waiting);
     if(visible)close();
     render(true);
     if(visible&&page!==undefined)await list(Number(page));
     show((only?'Download gelöscht · ':'Spiel gelöscht · ')+size(result.size));
   }finally{busy=false}
 }
 function action(cmd){
   if(busy||host!=='linux')return;
   if(cmd==='rom-remove')return remove();
   if(cmd.startsWith('rom-erase:'))return preview(cmd.slice('rom-erase:'.length));
   const match=/^rom-manage(?::([0-9]{1,4}))?$/.exec(cmd);
   if(match)return list(Number(match[1]||0));
 }
 // Only the focused library tile may open the shortcut. No Select event
 // ever dispatches a confirmation, even when held across a refresh.
 function target(el){
   if(tab!==1||pcOpen||!el?.isConnected||!el.closest('#book-grid'))return;
   const a=get(idOf(el));
   if(a&&(local(a)||/^cart:[a-f0-9]{64}$/.test(a.id)||
     (a.zockoLocal&&/^zlocal:native:[a-z0-9_-]{1,48}$/.test(a.id))))return a;
 }
 function shortcut(el){
   if(!modal.hidden||busy)return;
   const a=target(el);
   if(a){
     if(local(a))return action('rom-erase:'+a.id);
     if(a.zockoLocal)return window.zockoGames.action('uninstall:'+a.id.split(':')[2]);
     return retroAction('forget:'+a.id);
   }
   const other=get(idOf(el));
   if(other?.source==='usb'||other?.source==='sd')
     return dialog(other.name,'Das Spiel liegt auf einem externen Speicher. GALAXIO liest diese Spiele nur. Zum Löschen schließe den Datenträger an deinen PC an.',
       [['dismiss','Zurück'],['quality:title:'+other.id,'Spielprofil']]);
   return quality.action('title:'+idOf(el));
 }
 return {action,local,target,shortcut};
})();
