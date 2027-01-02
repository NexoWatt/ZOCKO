// Installed only on GALAXIO OS. Entitlement and permission to record are separate.
const premiumStats=(()=>{
 const optKey='zocko.diary.enabled.v1',daysKey='zocko.diary.days.v1';
 let permission=optKey,storage=daysKey;
 const DAY=86400000,limit=32,back=['premium:home','Zurück'],erase=['pstats:delete','Daten löschen'];
 const days=new Map(),engines=new WeakMap();
 let allowed=false,recording=false,previous=null,timer,generation=0,error='';

 // Use calendar dates, not elapsed 24-hour periods, across DST changes.
 const dayOf=d=>Date.UTC(d.getFullYear(),d.getMonth(),d.getDate())/DAY;
 const today=()=>dayOf(new Date(Date.now()));
 function prune(day){
   const count=days.size;
   for(const key of days.keys())if(key<day-13||key>day)days.delete(key);
   return count!==days.size;
 }
 function hasData(){
   try{return localStorage.getItem(permission)==='1'||localStorage.getItem(storage)!==null}
   catch{return false}
 }
 function add(day,title,ms){
   if(!days.has(day))days.set(day,new Map());
   const games=days.get(day);
   // Overflow still counts towards the day's total but never wins a ranking.
   if(!games.has(title)&&games.size>=limit)title='';
   games.set(title,Math.min(25*3600000,(games.get(title)||0)+ms));
 }
 function store(){
   const rows=[];
   for(const [day,games] of days)for(const [title,ms] of games)rows.push([day,title,ms]);
   localStorage.setItem(storage,JSON.stringify(rows));
 }
 function load(){
   const raw=localStorage.getItem(storage);
   if(!raw)return;
   if(raw.length>150000)throw Error();
   const rows=JSON.parse(raw);
   if(!Array.isArray(rows)||rows.length>14*(limit+1))throw Error();
   for(const row of rows){
     if(!Array.isArray(row)||row.length!==3)throw Error();
     const [day,title,ms]=row;
     if(!Number.isSafeInteger(day)||typeof title!=='string'||title.length>64||
        !Number.isSafeInteger(ms)||ms<1||ms>25*3600000)throw Error();
     add(day,title,ms);
   }
   if(prune(today()))store();
 }
 function clearSample(){previous=null}
 function halt(){
   recording=false;generation++;clearTimeout(timer);clearSample();
   window.removeEventListener('focus',clearSample);
   window.removeEventListener('blur',clearSample);
 }
 function fail(){
   halt();
   try{localStorage.removeItem(permission)}catch{}
   error='Aufzeichnung gestoppt. Der lokale Speicher ist voll, nicht verfügbar oder beschädigt.';
 }
 async function current(){
   if(host!=='linux')return;
   const engine=Retro.active||(window.jetInput&&window.jetSession);
   if(engine){
     if(document.hidden||!document.hasFocus())return;
     if(engine===Retro.active&&document.querySelector('#console .pausepanel:not([hidden])'))return;
     if(engine===window.jetSession&&!document.querySelector('#jetstrom-flight[data-mode="flight"]'))return;
     if(!engines.has(engine))engines.set(engine,Symbol());
     return {id:engines.get(engine),title:engine.name};
   }
   // The normal session list stops refreshing when the launcher loses focus.
   // Never wake it, repaint the menu or change which game Home can resume.
   if(document.hasFocus())return;
   const r=await hostAPI('os',{action:'sessions'});
   if(document.hasFocus()||!r?.ok||!Array.isArray(r.sessions))return;
   const live=r.sessions.filter(s=>s&&!s.starting&&!s.closing&&['local','remote','stream'].includes(s.kind)&&
      typeof s.game==='string'&&typeof s.id==='string'&&/^[a-f0-9]{32}$/.test(s.id));
   if(live.length===1)return {id:live[0].id,title:osSessions.diaryTitle(live[0])};
 }
 async function sample(gen){
   let live;
   try{live=await current()}catch{}
   if(gen!==generation||!recording)return;
   const now=Date.now(),tick=performance.now(),day=dayOf(new Date(now)),old=previous;
   let dirty=prune(day);
   const title=typeof live?.title==='string'?live.title.replace(/[\u0000-\u001f]/g,' ').trim().slice(0,64):'';
   // No IDs, tokens, per-session timestamps or launch paths go to storage.
   previous=title?{id:live.id,title,now,tick}:null;
   if(previous&&old&&old.id===previous.id&&old.title===title){
     const gap=now-old.now;
     // Never extrapolate across sleep, clock corrections or missing samples.
     if(gap>0&&gap<=70000&&Math.abs(gap-(tick-old.tick))<2000){
       const midnight=new Date(now).setHours(0,0,0,0);
       if(old.now<midnight)add(day-1,title,midnight-old.now);
       if(now>midnight)add(day,title,now-Math.max(midnight,old.now));
       dirty=true;
     }
   }
   if(dirty)try{store()}catch{fail();return}
   timer=setTimeout(()=>sample(gen),document.hasFocus()?15000:30000);
 }
 function begin(){
   if(recording)return;
   recording=true;
   window.addEventListener('focus',clearSample);
   window.addEventListener('blur',clearSample);
   sample(++generation);
 }
 function start(slot=0){
   if(allowed)return;
   const suffix=slot?'.'+slot:'';
   permission=optKey+suffix;
   storage=daysKey+suffix;
   allowed=true;error='';
   try{
     load();
     if(localStorage.getItem(permission)==='1')begin();
   }catch{fail()}
 }
 function stop(){halt();allowed=false;days.clear();error='';permission=optKey;storage=daysKey}

 const duration=ms=>ms>0&&ms<60000?'unter 1 Min.':(ms>=3600000?Math.floor(ms/3600000)+' Std. ':'')+
   (Math.floor(ms/60000)%60)+' Min.';
 const shortDate=d=>new Date(d*DAY).toLocaleDateString('de-DE',{timeZone:'UTC',day:'2-digit',month:'2-digit'});
 function chart(data,end){
   const names=new Map(),weekly=[];
   for(let d=end-6;d<=end;d++){
     let sum=0;
     for(const [title,ms] of data.get(d)||[]){
       sum+=ms;
       if(title)names.set(title,(names.get(title)||0)+ms);
     }
     weekly.push(sum);
   }
   const peak=Math.max(1,...weekly),total=weekly.reduce((a,b)=>a+b,0);
   const bars=weekly.map((ms,i)=>{
     const date=new Date((end-6+i)*DAY),weekday=['So','Mo','Di','Mi','Do','Fr','Sa'][date.getUTCDay()];
     const value=ms&&ms<60000?'&lt;1':Math.floor(ms/60000);
     return '<div><b>'+value+'</b><span><i style="height:'+(ms?Math.max(3,Math.round(ms*100/peak)):0)+'%"></i></span>'+weekday+'</div>';
   }).join('');
   const top=[...names].sort((a,b)=>b[1]-a[1]).slice(0,3).map(([name,ms],i)=>
     '<div><b>'+(i+1)+'</b><span>'+esc(name)+'</span><strong>'+duration(ms)+'</strong></div>').join('');
   return '<div class="pstats"><div><div class="pstats-total"><strong>'+duration(total)+'</strong>'+
     '<span>'+shortDate(end-6)+' – '+shortDate(end)+'</span></div>'+
     '<div class="pstats-bars" aria-label="Minuten pro Tag">'+bars+'</div><small>Minuten pro Tag</small></div>'+
     '<div class="pstats-top"><b>Längste Spielzeiten</b>'+(top||'<small>Noch keine Sitzung in diesem Zeitraum erfasst.</small>')+
     '</div></div>';
 }
 function preview(){
   const data=new Map(),end=today();
   [25,0,50,30,45,75,0].forEach((mins,i)=>{
     if(mins)data.set(end-6+i,[[['Jetstrom','Sternenpfad','Kurvenwind'][i%3],mins*60000]]);
   });
   dialog('Spieltagebuch · Vorschau','Beispieldaten für sieben Tage. Die Vorschau speichert nichts.',[back],chart(data,end));
 }
 function panel(older=false){
   if(prune(today()))try{store()}catch{fail()}
   if(error)return dialog('Spieltagebuch',error,[back,erase]);
   if(!recording&&!days.size)return dialog('Spieltagebuch · Aus',
     'GALAXIO speichert Spieltitel und geschätzte Sitzungszeiten pro Tag nur auf diesem Gerät. Die letzten 14 Tage sind für alle am Gerät sichtbar. Pausen in externen Spielen können mitzählen.',
     [back,['pstats:enable','Aufzeichnung starten']]);
   const heading=older?'Vorige 7 Tage':'Letzte 7 Tage';
   const toggle=recording?['pstats:pause','Pausieren']:['pstats:enable','Fortsetzen'];
   const swap=older?['pstats:recent','7 Tage vor']:['pstats:older','7 Tage zurück'];
   dialog('Spieltagebuch · '+heading,(recording?'Aufzeichnung aktiv':'Aufzeichnung pausiert')+
     ' · Lokal auf diesem Gerät. Geschätzte Zeiten können Spielpausen enthalten.',
     [back,swap,toggle,erase],chart(days,today()-(older?7:0)));
 }
 function action(cmd){
   if(cmd==='delete')return dialog('Spieltagebuch löschen?',
     'Die Aufzeichnung endet und die Zeiten dieses Profils werden gelöscht. Spiele und Spielstände bleiben erhalten.',
     [[allowed?'pstats:open':'premium:home','Abbrechen'],['pstats:confirm-delete','Jetzt löschen']]);
   if(cmd==='confirm-delete'&&modal.querySelector('[data-action="pstats:confirm-delete"]')){
     halt();days.clear();error='';
     try{localStorage.removeItem(permission);localStorage.removeItem(storage)}
     catch{error='Die Aufzeichnung ist gestoppt. Löschen fehlgeschlagen. Prüfe deinen lokalen Speicher.'}
     return dialog('Spieltagebuch',error||'Deine Zeiten sind gelöscht. Die Aufzeichnung ist aus.',[back]);
   }
   if(!allowed)return;
   try{
     if(cmd==='enable'&&!error&&modal.querySelector('[data-action="pstats:enable"]')){
       localStorage.setItem(permission,'1');begin();
     }else if(cmd==='pause'){halt();localStorage.removeItem(permission)}
   }catch{fail()}
   panel(cmd==='older');
   if(cmd==='older'||cmd==='recent')choose(modal.querySelector('[data-action="pstats:'+(cmd==='older'?'recent':'older')+'"]'));
 }
 return {action,start,stop,preview,hasData};
})();
