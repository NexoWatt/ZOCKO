/* One Android package. A PC can provide WebRTC playback through its own web front end. */
window.ZAndroidPC=({host,android,hub,get,read,write,btn,esc,ico,dialog,close,render,show,enter,leave})=>{
 const allowed=()=>hub.profile().os==='android';
 function origin(text){
   if(typeof text!=='string'||text.length>500||!/^https:\/\//i.test(text)||/[?#@\\\s]/.test(text))return '';
   try {
     const u=new URL(text);
     if(u.pathname!=='/'||u.port==='0'||u.username||u.password||u.hostname.endsWith('.')||
         /^(?:127\.|localhost$|\[::1\]$|play\.google\.com$|appassets\.androidplatform\.net$)/i.test(u.hostname))return '';
     return u.origin;
   }catch{return ''}
 }
 const address=()=>origin(read('remoteOrigin',''));
 function view(){
   const site=address();
   const services=['geforcenow','boosteroid','luna','xbox'].map(get);
   return '<div class="section pc-title"><h2>PC-Spiele</h2>'+btn('apc:back','‹ Zurück','pc-back')+'</div>'+
    '<div class="pc-scroll"><div class="pc-wrapper"><div class="pc-head"><div><strong>In ZOCKO streamen</strong>'+
    '<small>'+(android?'Webansicht · Keine Zusatz-Apps':'Vorschau · Keine Verbindung')+'</small></div>'+btn('quality:network','Verbindung prüfen','plain pc-btn')+'</div>'+
    '<section class="quality-remote"><div><h3>Eigener Gaming-PC</h3><p>Trage die HTTPS-Adresse deines Web-Streaming-Servers ein, etwa eines eingerichteten Moonlight-Web-Servers. Sunshine allein genügt nicht.</p></div>'+
    '<div class="apc-fields"><input id="remote-origin" type="url" aria-label="Adresse des eigenen Streaming-Servers" autocapitalize="off" autocomplete="off" maxlength="500" placeholder="https://pc.example.org" value="'+esc(site)+'">'+
    btn('apc:save',site?'Ändern':'Speichern','plain pc-btn')+(site?btn('apc:connect','Verbinden','main pc-btn')+btn('apc:forget','Entfernen','pc-btn plain'):'')+'</div></section>'+
    '<div class="pc-tiles">'+services.map(a=>'<section class="pc-card"><b>'+ico(a.id)+'</b><h3>'+esc(a.name)+'</h3>'+
    btn('apc:web:'+a.id,'Webzugang','plain pc-btn')+'</section>').join('')+'</div>'+
    '<p class="hint">Windows-EXE-Dateien laufen hier nicht lokal. Anmeldung, Controller und Stream müssen vom Dienst in der Android-Webansicht unterstützt werden.</p></div></div>';
 }
 function action(key){
   const [cmd,arg]=key.split(':');
   if(cmd==='back')return leave();
   if(!allowed())return;
   if(cmd==='open'){close();return enter()}
   if(cmd==='save'){
     const url=origin(document.querySelector('#remote-origin')?.value.trim());
     if(!url)return show('Nur HTTPS-Adresse mit gültigem Zertifikat, ohne Pfad oder Zugangsdaten.');
     write('remoteOrigin',url);render(true);return show(address()===url?'Server lokal gespeichert.':'Speichern fehlgeschlagen.');
   }
   if(cmd==='forget'){write('remoteOrigin','');render();return}
   if(cmd==='connect'){
     if(!android)return show('Vorschau · Verbinde den PC in der Android-App.');
     if(!address()||!android.remotePC(address()))return show('Serveradresse ist nicht verfügbar.');
   }
   if(cmd==='web'&&['geforcenow','boosteroid','luna','xbox'].includes(arg)){
     if(!android)return show('Vorschau · Öffne den Dienst in der Android-App.');
     return hub.action('web:'+arg);
   }
 }
 return {action,allowed,view};
};
