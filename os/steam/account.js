// The isolated Steam browser verifies identity. The local menu never receives
// a password, a Steam Guard code, a session cookie or OpenID response fields.
async function osSteam(action){
 if(action==='forget')return dialog('Steam-Verknüpfung entfernen?',
   'Damit löschst du die gespeicherte Steam-ID auf diesem Gerät. Melde dich auf gemeinsam genutzten Geräten auch bei Steam im Browser und im Client ab.',
   [['book:steam','Zurück'],['steam-account:unlink','Verknüpfung entfernen']]);
 if(!['status','begin','cancel','unlink','games'].includes(action))return;
 const pc=hub.profile().arch==='x86_64';
 const title='Steam-Konto';
 dialog(title,'Konto wird geprüft …',[['dismiss','Schließen']]);
 const pending=modal.firstChild;
 const request=async action=>{
   try{return await hostAPI('steam-account',{action})}catch{return null}
 };
 const result=await request(action);
 if(pending!==modal.firstChild||modal.hidden)return;
 if(action==='games'&&result?.ok){close();return}
 function display(data){
   const linked=data?.state==='linked'&&/^[0-9]{17}$/.test(data.steamId);
   const waiting=data?.state==='waiting';
   const note=waiting?'Bestätige die Anmeldung bei Steam. Mit der PS-Taste kommst du zurück.':
     linked?'Verknüpft · Steam-ID '+data.steamId:
     data?.error||(!data?.ok?'Verbindung derzeit nicht verfügbar. Öffne Steam direkt oder versuche es erneut.':
     'Scanne bei Steam den QR-Code oder nutze die Tastatur. Bestätige die Verknüpfung für diese Konsole (127.0.0.1). GALAXIO OS speichert nur deine Steam-ID.');
   const options=waiting?[['steam-account:cancel','Anmeldung abbrechen']]:
     linked?[['steam-account:games','Meine Steam-Spiele']]:
     [['steam-account:begin','Mit Steam anmelden'],['retro:launch:steam_games','Spieleliste im Web']];
   if(!waiting)options.unshift(['free:home','Free-to-Play']);
   if(!waiting&&!pc&&hub.profile().steamArm)options.unshift(['games:steam','Steam-Client öffnen']);
   if(!waiting&&!pc)options.push(['games:arm','Steam für ARM64 prüfen']);
   if(!waiting&&pc)options.push(hub.native(get('app_steam'))?['deck:open','Steam-Client öffnen']:['deck:status','Steam einrichten']);
   if(!waiting&&!pc)options.push(['remote:help:moonlight','Vom PC streamen']);
   if(!waiting)options.push(['hub:details:geforcenow','GeForce NOW']);
   options.push(['retro:launch:steam_login','Shop-Anmeldung'],['retro:launch:steam_account','Accountdetails']);
   if(linked)options.push(['steam-account:forget','Verknüpfung entfernen']);
   options.push(['dismiss','Schließen']);
   const guide=waiting?'Scanne den QR-Code mit der Steam-Mobile-App oder nutze Share für die Tastatur.':
      pc?'Zum Installieren und Spielen meldest du dich separat im Steam-Client an.':
      'Prüfe für lokale Spiele die ARM64-Einrichtung. Die Webanmeldung öffnet nur deine Spieleliste.';
   dialog(title,note,options,'<p class="steam-guide">'+esc(guide)+'</p>');
   if(!waiting)return;
   // Re-check only while this very dialog is open. Never overwrite another
   // menu or relaunch a cancelled login after returning from Chromium.
   const current=modal.firstChild;
   const check=async()=>{
     if(current!==modal.firstChild||modal.hidden)return;
     const state=await request('status');
     if(current!==modal.firstChild||modal.hidden)return;
     if(state?.state==='waiting')setTimeout(check,1500);else display(state);
   };
   setTimeout(check,1200)
 }
 display(result)
}
