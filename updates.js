'use strict';
/* Only the native host can start the system's package handler. */
window.ZUpdates=({host,android,call,open,read,write,dialog,close,toast,allowed,online})=>{
 const current='0.10.0';
 let status='idle',version='',format='',note='',last=0,timer;
 const automatic=()=>read('updateAuto',true)===true;
 const labels={checking:'Suche nach neuer Version …',current:'Keine neuere Version',none:'Noch keine stabile Veröffentlichung',
   error:'Erneut versuchen',loading:'Paket wird vorbereitet …',installing:'Installation angefordert',idle:'Version '+current+' · GitHub Releases'};
 const label=()=>status==='available'?'Version '+version+' verfügbar':labels[status];
 const shown=()=>document.querySelector('#update-panel');
 const refresh=()=>{
   const row=document.querySelector('[data-action="update:show"] small');
   if(row)row.textContent=label();
   const tab=document.querySelector('nav [data-action="page:3"]');
   if(tab)tab.classList.toggle('has-update',status==='available');
 };
 const valid=v=>/^(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})$/.test(v);
 const newer=v=>{
   if(!valid(v))return false;
   const nums=v.split('.').map(Number),local=current.split('.').map(Number);
   for(let i=0;i<3;i++)if(nums[i]!==local[i])return nums[i]>local[i];
   return false;
 };
 function panel(){
   const browser=host()==='browser',busy=status==='checking'||status==='loading';
   const actions=[], ready=status==='available';
   let text=note||label();
   if(ready){
     if(browser)text+=' auf GitHub. Öffne die Veröffentlichung für Android oder Linux.';
     else if(android){
       text+='. ZOCKO prüft die APK und die Signatur. Android fragt vor der Installation nach deiner Bestätigung.';
       actions.push(['update:install','Update installieren']);
     }else if(format==='SOURCE'){
       text+='. Quellinstallation. Aktualisiere den Projektordner und baue ZOCKO neu.';
     }else{
       text+=format==='ZIP'?'. Starte nach dem Download im Downloadordner python3 ZOCKO-'+version+'.zip':'. Öffne nach dem Download das DEB-Paket zur Installation.';
       actions.push(['update:install',format+' herunterladen']);
     }
   }
   if(!busy)actions.push(['update:check','Jetzt prüfen']);
   actions.push(['update:releases','GitHub Releases']);
   if(browser){
     if(location.protocol==='https:')actions.push(['update:reload','Live-Version neu laden']);
     text+=' Diese Vorschau installiert nichts auf deinem Gerät.';
   }else if(!busy){
     actions.push(['update:toggle','Automatisch prüfen · '+(automatic()?'An':'Aus')]);
     text+=' Bei automatischer Suche fragt ZOCKO beim Start und danach alle sechs Stunden GitHub ab.';
   }
   actions.push(['dismiss','Schließen']);
   dialog('Updates · ZOCKO '+current,text,actions,'<span id="update-panel" hidden></span>');
 }
 function receive(data){
   clearTimeout(timer);
   const from=data?.state;
   status=['error','current','none','installing','available'].includes(from)?from:'error';
   note=String(data?.message||data?.error||'').slice(0,240);
   if(status==='error'&&!note)note='Die Prüfung ist gerade nicht möglich. Prüfe deine Internetverbindung.';
   version=String(data?.version||'');
   format=android?'APK':['DEB','ZIP'].includes(data?.format)?data.format:'SOURCE';
   if(status==='available'&&!newer(version)){status='error';note='Die Versionsnummer ist ungültig.'}
   if(status==='available')note='';
   refresh();
   if(shown())panel();
   else if(status==='available'&&allowed())toast('ZOCKO '+version+' verfügbar · System → Updates');
 }
 if(android)window.padUpdate=receive;
 async function check(install=false){
   if(['checking','loading'].includes(status))return;
   if(install&&(status!=='available'||!newer(version)||host()==='browser'||format==='SOURCE'))return;
   last=Date.now();
   if(!online())return receive({state:'error',message:'Du bist offline. Verbinde dein Gerät für die Updateprüfung.'});
   status=install?'loading':'checking';note='';refresh();if(shown())panel();
   timer=setTimeout(()=>receive({state:'error',message:'Zeitüberschreitung. Bitte versuche es erneut.'}),install?180000:35000);
   try{
     if(android){
       if(!android.update?.(install?'install':'check',install?version:''))receive({state:'error'});
       return;
     }
     if(host()==='linux'){
       if(!install)return receive(await call('update'));
       const hint=format==='ZIP'?'Starte im Downloadordner python3 ZOCKO-'+version+'.zip':'Öffne das DEB-Paket zum Installieren.';
       const res=await call('update-open',{version});
       return receive(res.ok?{state:'installing',message:'Download im Browser geöffnet. '+hint}:res);
     }
     const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),12500);
     try{
       const resp=await fetch('https://api.github.com/repos/NexoWatt/ZOCKO/releases/latest',{
         credentials:'omit',referrerPolicy:'no-referrer',redirect:'error',cache:'no-store',signal:controller.signal});
       if(resp.status===404)return receive({state:'none'});
       if(!resp.ok)throw Error();
       const record=await resp.json(),v=String(record.tag_name||'').replace(/^v/,'');
       if(record.draft!==false||record.prerelease!==false||!valid(v))throw Error();
       receive({state:newer(v)?'available':'current',version:v});
     }finally{clearTimeout(timeout)}
   }catch{receive({state:'error'})}
 }
 function poll(){
   if(host()!=='browser'&&(!android||android.update)&&automatic()&&online()&&
      !document.hidden&&Date.now()-last>=21600000&&allowed())check();
 }
 async function action(key){
   if(key==='check'||key==='install')return check(key==='install');
   if(key==='toggle'){write('updateAuto',!automatic());return panel()}
   if(key==='releases'){close();return open('releases')}
   if(key==='reload'&&host()==='browser'){location.reload();return}
   panel();
 }
 return {action,label,refresh,poll};
};
