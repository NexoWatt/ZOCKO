/* Only the separately built web player has permission to create frames.
   Remote pages get an opaque origin, no top navigation, no app bridge, and
   no fullscreen. Account and stream links go to a normal browser tab. */
window.ZPortal=({host,android,dialog,close,choose,btn,esc,modal})=>{
 const hosted=()=>!android&&host()==='browser'&&/^https?:$/.test(location.protocol)&&
   !!document.querySelector('meta[name="zocko-web-player"]');
 let frame=null, pending=null, timer=0, external=null;
 function clear(){
   clearTimeout(timer);
   pending=null;external=null;
   if(frame){frame.remove();frame=null}
 }
 function tab(){
   if(!external)return;
   const a=document.createElement('a');
   a.href=external.href;a.rel='noopener noreferrer';a.target='_blank';
   document.body.append(a);a.click();a.remove();
 }
 function mount(title,game){
   dialog(title,'',[]);
   modal.innerHTML='<section id="webview" role="dialog" aria-modal="true" aria-label="'+esc(title)+'">'+
     '<div class="web-bar">'+btn('dismiss','← Zurück zu GALAXIO','main')+
     '<strong dir="auto">'+esc(title)+'</strong>'+
     (game?'<small>F10 · L1 + R1 + Start</small>':btn('portal:tab','Im Tab öffnen ↗','plain'))+'</div>'+
     '<div class="web-note" role="status">'+(game?'Emulator wird geladen …':'Externe Seite · Falls die Vorschau leer bleibt, öffne sie im Tab. Schließe den Tab für die Rückkehr.')+'</div>'+
     '</section>';
   const panel=modal.querySelector('#webview');
   choose(panel.querySelector('button'),false);
   frame=document.createElement('iframe');
   frame.title=title;frame.referrerPolicy='no-referrer';
   frame.allow="fullscreen 'none'; camera 'none'; microphone 'none'; geolocation 'none'; payment 'none'; display-capture 'none'";
   if(!game)frame.setAttribute('sandbox','allow-scripts allow-forms allow-downloads');
   frame.src=game?'cores/index.html':external.href;
   panel.append(frame);
 }
 function navigate(url,embed=false){
   let target;
   try{target=new URL(url)}catch{return false}
   if(android||host()!=='browser'||target.protocol!=='https:'||target.username||target.password)return false;
   clear();external=target;
   if(embed&&hosted()&&target.origin!==location.origin){
     mount('Geöffnet über '+target.hostname,false);
   }else{
     dialog(target.hostname,'Die Website öffnet in einem eigenen Tab. GALAXIO bleibt hier geöffnet. Schließe den anderen Tab, um an diese Stelle zurückzukehren.',
       [['portal:tab','Im Tab öffnen ↗'],['dismiss','Zurück zu GALAXIO']]);
   }
   return true;
 }
 function status(message){
   const note=modal.querySelector('.web-note');
   if(note){note.textContent=message;note.hidden=!message}
 }
 function play(system,name,file,bios){
   if(!hosted()||!file?.size)return;
   clear();pending={type:'zocko-load',system,file,bios};
   mount(name,true);
   timer=setTimeout(()=>status('Der Start dauert länger. Prüfe Verbindung, Dateiformat und ggf. BIOS.'),40000);
 }
 window.addEventListener('message',e=>{
   if(!frame||external||e.source!==frame.contentWindow||e.origin!==location.origin||!e.data)return;
   switch(e.data.type){
    case 'zocko-ready':
     if(pending){frame.contentWindow.postMessage(pending,location.origin);pending=null}
     break;
    case 'zocko-running':clearTimeout(timer);status('');frame.focus();break;
    case 'zocko-error':clearTimeout(timer);status(String(e.data.message||'Spiel konnte nicht starten.').slice(0,320));break;
    case 'zocko-close':close();break;
   }
 });
 return {hosted,clear,tab,navigate,play,game:()=>!!frame&&!external};
};
