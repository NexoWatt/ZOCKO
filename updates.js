'use strict';
/* Only the native host can download, verify and install a package. */
window.ZUpdates=({host,android,call,open,read,write,dialog,close,toast,allowed,online})=>{
 const current='0.12.55';
 let status='idle',version='',format='',note='',last=0,timer,generation=0;
 const automatic=()=>read('updateAuto',true)===true;
 const beta=()=>read('updateChannel','stable')==='beta';
 const labels={checking:'Suche nach neuer Version …',current:'Keine neuere Version',none:'Noch keine stabile Veröffentlichung',
   error:'Erneut versuchen',loading:'Paket wird vorbereitet …',installing:'Installation angefordert',
   installed:'Update installiert · Neustart nötig',idle:'Version '+current+' · GitHub Releases'};
 const label=()=>status==='available'?'Version '+version+' verfügbar':
   status==='none'&&beta()?'Noch keine Veröffentlichung':labels[status];
 const shown=()=>document.querySelector('#update-panel');
 const refresh=()=>{
   const row=document.querySelector('[data-action="update:show"] small');
   if(row)row.textContent=label();
   const tab=document.querySelector('nav [data-action="page:3"]');
   if(tab)tab.classList.toggle('has-update',status==='available');
 };
 const valid=v=>/^(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})$/.test(v);
 const compare=(v,w)=>{
   const nums=v.split('.').map(Number),other=w.split('.').map(Number);
   for(let i=0;i<3;i++)if(nums[i]!==other[i])return nums[i]-other[i];
   return 0;
 };
 const newer=v=>valid(v)&&compare(v,current)>0;
 const busy=()=>['checking','loading','installed'].includes(status);
 function panel(){
   const browser=host()==='browser';
   const actions=[], ready=status==='available';
   let text=note||label();
   if(ready){
     if(browser)text+=' auf GitHub. Öffne die Veröffentlichung für Android oder Linux.';
     else if(android){
       text+='. GALAXIO prüft die APK und die Signatur. Android fragt vor der Installation nach deiner Bestätigung.';
       actions.push(['update:install','Update installieren']);
     }else if(format==='SOURCE'){
       text+='. Quellinstallation. Aktualisiere den Projektordner und baue GALAXIO neu.';
     }else{
       text+='. GALAXIO prüft die Signatur und installiert das Update'+(format==='DEB'?' nach deiner Systemfreigabe.':' im Benutzerkonto.');
       actions.push(['update:install','Update installieren · '+format]);
     }
   }
   if(!busy()){
     actions.push(['update:check','Jetzt prüfen'],['update:channel','Kanal · '+(beta()?'Beta':'Stabil')]);
     if(beta())text+=' Beta schließt Testversionen ein. Zurück zu Stabil erfolgt ohne Downgrade.';
   }
   actions.push(['update:releases','GitHub Releases']);
   if(browser){
     if(location.protocol==='https:')actions.push(['update:reload','Live-Version neu laden']);
     text+=' Diese Vorschau installiert nichts auf deinem Gerät.';
   }else if(!busy()){
     actions.push(['update:toggle','Automatisch prüfen · '+(automatic()?'An':'Aus')]);
     text+=' Bei automatischer Suche fragt GALAXIO beim Start und danach alle sechs Stunden GitHub ab.';
   }
   actions.push(['dismiss','Schließen']);
   dialog('Updates · GALAXIO '+current,text,actions,'<span id="update-panel" hidden></span>');
 }
 function receive(data,id=generation){
   if(id!==generation)return;
   clearTimeout(timer);
   const from=data?.state;
   status=['error','current','none','installing','installed','available'].includes(from)?from:'error';
   note=String(data?.message||data?.error||'').slice(0,240);
   if(status==='error'&&!note)note='Die Prüfung ist gerade nicht möglich. Prüfe deine Internetverbindung.';
   version=String(data?.version||'');
   format=android?'APK':['DEB','ZIP'].includes(data?.format)?data.format:'SOURCE';
   if(status==='available'&&!newer(version)){status='error';note='Die Versionsnummer ist ungültig.'}
   if(status==='available')note='';
   refresh();
   if(shown())panel();
   else if(status==='available'&&allowed())toast('GALAXIO '+version+' verfügbar · System → Updates');
   else if(status==='installed'&&allowed())toast(note||label());
 }
 if(android)window.padUpdate=data=>{
   if((status==='loading'&&['available','none','current'].includes(data?.state))||
      (status==='checking'&&data?.state==='installing')||
      (data?.channel&&data.channel!==(beta()?'beta':'stable')))return;
   receive(data);
 };
 async function check(install=false){
   if(busy())return;
   if(install&&(status!=='available'||!newer(version)||host()==='browser'||format==='SOURCE'))return;
   const id=++generation,preview=beta(),done=data=>receive(data,id);
   last=Date.now();
   if(!online())return done({state:'error',message:'Du bist offline. Verbinde dein Gerät für die Updateprüfung.'});
   status=install?'loading':'checking';note='';refresh();if(shown())panel();
   timer=setTimeout(()=>{
     done({state:'error',message:'Zeitüberschreitung. Bitte prüfe den Stand erneut.'});
     if(generation===id)generation++;
   },install?1500000:35000);
   try{
     if(android){
       const action=(install?'install':'check')+(preview?'-beta':'');
       if(!android.update?.(action,install?version:''))done({state:'error'});
       return;
     }
     if(host()==='linux'){
       let result=install?await call('update-open',{version,channel:preview?'beta':'stable'}):
         await call(preview?'update-beta':'update');
       while(result.state==='loading'&&generation===id){
         const message=String(result.message||labels.loading).slice(0,240);
         if(status!=='loading'||message!==note){
           status='loading';note=message;refresh();if(shown())panel();
         }
         await new Promise(resolve=>setTimeout(resolve,1500));
         if(generation!==id)return;
         result=await call('update-status');
       }
       return done(result);
     }
     const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),12500);
     try{
       const readAPI=path=>fetch('https://api.github.com/repos/NexoWatt/'+path,{
         credentials:'omit',referrerPolicy:'no-referrer',redirect:'error',cache:'no-store',signal:controller.signal});
       let source='';
       for(const name of ['GALAXIO','ZOCKO']){
         const repo=await readAPI(name);
         if(name==='GALAXIO'&&repo.status===404)continue;
         if(!repo.ok)throw Error();
         const meta=await repo.json();
         if(meta.id!==1512853468||meta.owner?.id!==237103456||meta.full_name!=='NexoWatt/'+name)throw Error();
         source=name;
         break;
       }
       if(!source)throw Error();
       const resp=await readAPI(source+'/releases'+(preview?'?per_page=20':'/latest'));
       if(resp.status===404)return done({state:'none'});
       if(!resp.ok)throw Error();
       const data=await resp.json(),records=preview?data:[data];
       if(!Array.isArray(records))throw Error();
       const versions=records.filter(r=>r?.draft===false&&(r.prerelease===false||(preview&&r.prerelease===true)))
         .map(r=>String(r.tag_name||'').replace(/^v/,'')).filter(valid).sort(compare);
       if(!versions.length){
         if(records.length)throw Error();
         return done({state:'none'});
       }
       const v=versions[versions.length-1];
       done({state:newer(v)?'available':'current',version:v});
     }finally{clearTimeout(timeout)}
   }catch{done({state:'error'})}
 }
 function poll(){
   if(host()!=='browser'&&(!android||android.update)&&automatic()&&online()&&
      !document.hidden&&Date.now()-last>=21600000&&allowed())check();
 }
 async function action(key){
   if(key==='check'||key==='install')return check(key==='install');
   if(key==='channel'&&!busy()){
     write('updateChannel',beta()?'stable':'beta');
     status='idle';version='';format='';note='';last=0;
     return check();
   }
   if(key==='toggle'&&!busy()){write('updateAuto',!automatic());return panel()}
   if(key==='releases'){close();return open('releases')}
   if(key==='reload'&&host()==='browser'){location.reload();return}
   panel();
 }
 return {action,label,refresh,poll};
};
