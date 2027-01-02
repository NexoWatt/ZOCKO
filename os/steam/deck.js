// Only the x86-64 system image can use these actions.
async function deckAction(cmd) {
 if(hub.profile().arch!=='x86_64')return;
 if(cmd==='open'){
   await refresh();render(true);
   if(!hub.native(get('app_steam')))return deckAction('status');
   return window.zockoGames.action('steam');
 }
 if(cmd==='library'){
   return window.zockoGames.action('steam-library');
 }
 const prompts={
   install:['Steam installieren','Steam wird als Community-Paket von Flathub mit seinen Laufzeiten auf diesem Startmedium installiert. Der Download umfasst mehrere Gigabyte. Anmeldung und Käufe erfolgen direkt bei Steam.'],
   update:['Steam-Paket aktualisieren','Beende zuerst Steam und deine Spiele. GALAXIO OS prüft das installierte Flathub-Paket und installiert verfügbare Aktualisierungen. Die Spiele und Proton aktualisiert Steam selbst.'],
   proton:['Proton Experimental','Öffnet Valve Proton Experimental in Steam. Melde dich dort an und bestätige den Download. Für viele Windows-Spiele wählt Steam automatisch eine passende Proton-Version.']
 };
 if(prompts[cmd])return dialog(...prompts[cmd],[['deck:status','Zurück'],['deck:confirm:'+cmd,'Fortfahren']]);
 const action=cmd.startsWith('confirm:')?cmd.slice(8):'status';
 dialog('Steam und Proton','Installation wird geprüft …',[['dismiss','Schließen']]);
 const pending=modal.firstChild;
 let data;
 try{data=await hostAPI('deck',{action})}catch{}
 if(pending!==modal.firstChild||modal.hidden)return;
 if(!data?.ok)return dialog('Steam und Proton',data?.error||'Anfrage fehlgeschlagen.',[['deck:status','Erneut prüfen'],['dismiss','Schließen']]);
 if(!data.busy){
   await refresh();
   if(pending!==modal.firstChild||modal.hidden)return;
   render(true);
 }
 const low=!data.steam&&data.free<data.minimum;
 const line=[hub.profile().model,data.free+' GiB frei',data.steam?'Steam installiert':'Steam fehlt',data.proton?'Proton erkannt':'Proton fehlt'].join(' · ');
 const explanation=low?'Für die Einrichtung sind mindestens '+data.minimum+' GiB frei erforderlich. Öffne bei einem größeren Startmedium System → Speicherplatz → Speicher erweitern.':
   data.steam?'Wähle bei Bedarf in Steam unter Spieleigenschaften → Kompatibilität eine Proton-Version. Nicht jedes Windows-Spiel läuft auf diesem Gerät.':
   'Richte Steam ein und starte es im Big-Picture-Modus. Windows-Spiele kannst du danach über Proton starten.';
 const actions=data.busy?[['dismiss','Im Hintergrund laden']]:[
   ...(!data.steam&&!low?[['deck:install','Steam installieren']]:[]),
   ...(data.steam?[['deck:open','Steam starten'],['deck:library','Spielebibliothek'],['deck:proton','Proton Experimental'],['deck:update','Steam-Paket aktualisieren']]:[]),
   ['book:steam','Steam-Konto'],['deck:status','Neu prüfen'],['dismiss','Schließen']];
 dialog('Steam und Proton',line,actions,'<p>'+esc(data.message||'')+'</p><p>'+esc(explanation)+'</p>');
 if(data.busy){
   const current=modal.firstChild;
   const check=async()=>{
     if(current!==modal.firstChild||modal.hidden)return;
     let item;
     try{item=await hostAPI('deck',{action:'status'})}catch{}
     if(current!==modal.firstChild||modal.hidden)return;
     if(item?.busy)setTimeout(check,2000);else deckAction('status');
   };
   setTimeout(check,2000);
 }
}
