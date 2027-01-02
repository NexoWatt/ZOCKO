/* Media websites use fixed catalog routes. Local launch targets are short-lived
   IDs from the latest inventory, available only with permission. */
window.ZMediaApps=({android,catalog,btn,esc,ico,dialog,close,openExternal,call,refresh,render,show})=>{
 const media=catalog.filter(a=>a.kind==='Katalog'&&a.mediaPackage);
 const serviceIds=new Set(media.map(a=>a.id));
 const device=!!(android?.androidApps&&android.showAndroidApps&&android.launchAndroidApp);
 let active=false,apps=[],enabled=false,linuxRuntime=false,generation=0;
 const local=()=>device||linuxRuntime;
 function inventory(data){
   apps=[];enabled=data?.enabled===true;
   if(!enabled||!Array.isArray(data.apps))return;
   const seen=new Set();
   for(const a of data.apps){
     if(typeof a?.id!=='string'||!/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(a.id)||
        seen.has(a.id)||typeof a.name!=='string'||!a.name.trim())continue;
     seen.add(a.id);
     apps.push({id:a.id,name:a.name.slice(0,240),game:a.game===true,stream:a.stream===true,
       service:serviceIds.has(a.service)?a.service:''});
   }
   apps.sort((a,b)=>a.name.localeCompare(b.name,'de'));
 }
 async function sync(response){
   const stamp=++generation;
   linuxRuntime=response.platform==='linux'&&response.androidRuntime===true;
   try{
     if(device)inventory(JSON.parse(android.androidApps()));
     else if(linuxRuntime&&response.androidAppsEnabled===true){
       const data=await call('android-apps',{});
       if(stamp===generation)inventory(data);
     }else inventory(null);
   }catch{if(stamp===generation)inventory(null)}
 }
 const card=(id,title,sub,action,icon='play',color='#7744bc')=>
   '<button class="hub-item row" data-action="'+esc(id)+'" style="--bg:#18334a;--hi:'+color+'"><b>'+ico(icon)+
   '</b><span><strong dir="auto">'+esc(title)+'</strong><small>'+esc(sub)+'</small><em class="ready">'+ico('arrow')+esc(action)+'</em></span></button>';
 const cards=()=>card('media:open','Streaming','YouTube, Netflix, Prime Video und Disney+','Dienste öffnen')+
   (window.zockoGames?card('games:linux','Linux-Spiele','Für dieses GALAXIO-Gerät','Lokal installieren','pad','#18866d'):'');
 const appCard=a=>card('media:launch:'+a.id,a.name,
   a.game?'Android-Spiel':a.stream?'Medien und Streaming':'Android-App','Starten',a.game?'pad':'play','#277968');
 function installed(){
   return apps.map(a=>({name:a.name,group:a.game?'Spiele':a.stream?'Streaming':'Apps',html:appCard(a)}));
 }
 function optIn(){
   return local()&&!enabled?card('media:consent','Installierte Apps anzeigen','Spiele, Streaming und weitere Apps','Freigabe prüfen','home','#18866d'):'';
 }
 const match=a=>apps.find(x=>x.service===a.id);
 function view(){
   const body=media.map(a=>card('media:details:'+a.id,a.name,'Streaming',match(a)?'App oder Website':'Website öffnen')).join('')+
     apps.filter(a=>a.stream&&!a.service).map(appCard).join('');
   return '<div class="section hub-heading"><h2>Streaming</h2>'+btn('media:back','← Apps','plain')+'</div>'+
     '<div class="filters hub-filters">'+(enabled?btn('media:disable','Android-Apps ausblenden','plain'):'')+
     btn('hub:refresh',ico('refresh')+' Aktualisieren','plain')+'</div><div class="hub-grid">'+body+'</div>'+
     '<p class="hint">Die Wiedergabe hängt von Gerät, Kopierschutz, Anbieter und Abo ab.</p>';
 }
 function details(a){
   const options=[],installed=match(a);
   if(installed)options.push(['media:launch:'+installed.id,'App starten']);
   options.push(['media:web:'+a.id,'Website öffnen']);
   if(local()&&!enabled)options.push(['media:consent','Installierte Apps anzeigen']);
   dialog(a.name,'Der Anbieter prüft Abo und Wiedergabe.',[...options,['dismiss','Zurück']]);
 }
 async function change(value){
   const stamp=++generation;
   try{
     let data;
     if(device){
       if(!android.showAndroidApps(value))throw Error();
       data=JSON.parse(android.androidApps());
     }else if(linuxRuntime)data=await call('android-apps',{enabled:value});
     if(stamp!==generation)return;
     if(data?.enabled!==value||data.ok===false)throw Error();
     inventory(data);render();
   }catch{if(stamp===generation){inventory(null);render();show('Freigabe konnte nicht geändert werden. Bitte aktualisieren.')}}
 }
 async function action(key){
   const [cmd,arg,extra]=key.split(':');
   if(extra!==undefined)return;
   if(cmd==='open'||cmd==='back'){active=cmd==='open';return render()}
   if(cmd==='consent'&&local())return dialog('Lokale App-Liste freigeben?',
     'GALAXIO liest die Namen startbarer Android-Apps auf diesem Gerät und zeigt auch Spiele an. Die Liste wird nicht hochgeladen. Die separate Spielebibliothek bleibt unverändert.'+(linuxRuntime?' Die Freigabe gilt für diese Sitzung.':''),
     [['media:enable','Lokal anzeigen'],['dismiss','Abbrechen']]);
   if(cmd==='enable'&&local()){close();return change(true)}
   if(cmd==='disable'&&local())return change(false);
   const item=media.find(a=>a.id===arg);
   if(cmd==='details'&&item)return details(item);
   try{
     if(cmd==='launch'&&enabled&&apps.some(x=>x.id===arg)){
       if(document.querySelector('#popup:not([hidden])'))close();
       if(device?android.launchAndroidApp(arg):await openExternal('wayapp:'+arg,null))return;
     }else if(cmd==='web'&&item){
       close();
       if(await openExternal('web:'+arg,item.url))return;
     }else return;
   }catch{}
   await refresh();render(true);
   show('Start nicht möglich. Prüfe die Verbindung und ob die App noch verfügbar ist.');
 }
 return {sync,cards,view,action,local,installed,optIn,enabled:()=>enabled,active:()=>active,reset:()=>{active=false}};
};
