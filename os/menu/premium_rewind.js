// Rewind belongs to one running cartridge. Only the opt-in flag survives exit.
// Use emulated time, so pauses and time in the launcher never consume history.
const premiumRewind=(()=>{
 const pref='zocko.rewind.enabled.v1';
 const maxBytes=1024*1024,capacity=9,interval=1250;
 let current=null;
 function enabled(){
   try{return premium.active()&&localStorage.getItem(pref)==='1'}catch{return false}
 }
 function clear(){current?.dispose()}
 function attach(item,engine,panel,notice,restore){
   if(item.port||!['nes','gb'].includes(item.system)||typeof engine.save!=='function'||
      typeof engine.load!=='function'||!enabled())return;
   const metrics=panel.querySelector('[data-fn="metrics"]');
   if(!metrics)return;
   clear();
   const buttons=[5,10].map(seconds=>{
     const b=document.createElement('button');
     b.type='button';b.dataset.fn='rewind'+seconds;b.className='plain';
     b.textContent=seconds+' s zurück';
     return b;
   });
   metrics.before(...buttons);
   const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true});
   const ring=[];
   let elapsed=0,next=0,stopped=false,reason='';
   function reset(){
     ring.length=0;elapsed=0;next=0;
   }
   function dispose(message='Rewind ist aus. Du kannst es für den nächsten Spielstart im Premium-Menü einschalten.'){
     stopped=true;reason=message;reset();
     if(current===session)current=null;
   }
   function frame(period){
     if(stopped)return;
     if(!premium.active())return dispose();
     elapsed+=period;
     if(elapsed<next)return;
     next+=interval;
     try{
       const state=engine.save();
       if(!state||typeof state!=='object')throw Error();
       // A snapshot must never alias the running engine's mutable RAM arrays.
       const text=JSON.stringify(state);
       if(text.length>maxBytes)throw Error();
       const bytes=encoder.encode(text);
       if(bytes.length>maxBytes)throw Error();
       if(ring.length===capacity)ring.shift();
       ring.push({at:elapsed,bytes});
     }catch{
       dispose('Rewind ist für diese Runde aus. Der Spielstand ist zu groß oder nicht lesbar.');
     }
   }
   function target(seconds){
     const at=elapsed-seconds*1000;
     if(at<0||!ring.length)return;
     return ring.reduce((best,e)=>Math.abs(e.at-at)<Math.abs(best.at-at)?e:best);
   }
   function pause(){
     if(!premium.active()&&!stopped)dispose();
     for(const [i,b] of buttons.entries()){
       const seconds=(i+1)*5,available=target(seconds);
       b.textContent=seconds+' s zurück'+(stopped?' · aus':available?'':' · wartet');
       b.setAttribute('aria-disabled',String(!available));
     }
     if(stopped)notice(reason);
   }
   function jump(fn){
     if(fn!=='rewind5'&&fn!=='rewind10')return;
     if(!premium.active()&&!stopped)dispose();
     if(stopped)return notice(reason);
     const seconds=fn==='rewind5'?5:10,point=target(seconds);
     if(!point)return notice('Spiele noch etwa '+Math.max(1,Math.ceil(seconds-elapsed/1000))+' s, bevor du so weit zurückspringen kannst.');
     try{
       // The player's restore function checks the engine format, releases held
       // inputs and resumes. Cut the abandoned future only after success.
       restore(JSON.parse(decoder.decode(point.bytes)));
       ring.length=ring.indexOf(point)+1;
       elapsed=point.at;next=elapsed+interval;
     }catch{
       dispose('Zurückspringen fehlgeschlagen. Dein gespeicherter Stand bleibt erhalten.');
       pause();
     }
   }
   const session={frame,pause,jump,reset,dispose};
   current=session;
   return session;
 }
 function action(key){
   const active=premium.active();
   let message='';
   if(active&&['rewind:on','rewind:off'].includes(key)&&
       modal.querySelector('[data-action="premium:'+key+'"]')){
     const on=key==='rewind:on';
     if(!on)clear();
     try{
       if(on)localStorage.setItem(pref,'1');else localStorage.removeItem(pref);
       if(enabled()!==on)throw Error();
       message=on?'Ab dem nächsten Spielstart aktiv.':'Der Rückspulspeicher ist jetzt leer.';
     }catch{message='Einstellung konnte nicht gespeichert werden. Prüfe den lokalen Speicher.'}
   }
   const options=[['premium:home','Zurück']];
   if(active)options.push(enabled()?['premium:rewind:off','Ausschalten']:['premium:rewind:on','Einschalten']);
   const example=['Vor dem Sprung','Vor der Landung','Versuch verpasst'];
   const timeline='<div class="zp-grid">'+example.map((title,i)=>
      '<span class="zp-slot"><b>'+['−10 s','−5 s','Jetzt'][i]+'</b><strong>'+title+'</strong></span>').join('')+'</div>';
   premium.panel('GALAXIO Rewind · '+(active?enabled()?'An':'Aus':'Vorschau'),
     'Im eingebauten NES- und Game-Boy-Player kannst du über Pause etwa 5 oder 10 Spielsekunden zurückspringen. Wähle mit dem Steuerkreuz und bestätige mit A.',
     options,timeline+'<p>Beispiel · Gilt für alle Profile auf dem Gerät. Bis zu 9 MiB im Arbeitsspeicher. Laden und Beenden leeren den Verlauf. Spielstände bleiben unverändert.</p>'+
     (message?'<p role="status">'+message+'</p>':''));
 }
 window.zockoRewind=attach;
 return {action,clear};
})();
