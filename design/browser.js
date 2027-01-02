/* One locally stored address. The privileged launcher never displays a remote page. */
window.ZBrowser=({host,android,call,portal,read,write,btn,esc,ico,dialog,close,choose,render,show})=>{
 const key='browserHome';
 const field=()=>document.querySelector('#browser-url');
 const keys='1234567890qwertyuiopasdfghjkl-zxcvbnm./_';
 function address(raw){
   if(typeof raw!=='string')return null;
   const s=raw.trim();
   if(!s||s.length>2048||/[\s\x00-\x1f\x7f\\]/.test(s)||/^[/?#]/.test(s))return null;
   const input=/^https:\/\//i.test(s)?s:'https://'+s;
   const authority=input.slice(8).split(/[/?#]/,1)[0];
   if(!authority||/[@%]/.test(authority)||authority.endsWith(':'))return null;
   try{
     const u=new URL(input),h=u.hostname;
     if(u.protocol!=='https:'||u.port==='0'||u.username||u.password||u.href.length>2048||
        h.length>253||!h.includes('.')||!/^([a-z]{2,63}|xn--[a-z0-9-]+)$/.test(h.split('.').pop())||
        /%(?![\da-f]{2})|%(?:[01][\da-f]|7f)/i.test(u.href)||
        h.split('.').some(p=>!/^([a-z0-9]|[a-z0-9][a-z0-9-]{0,61}[a-z0-9])$/.test(p))||
        /(^|\.)(localhost|local|lan|internal|invalid|localdomain|home|home\.arpa)$/.test(h))return null;
     return u;
   }catch{return null}
 }
 const home=()=>address(read(key,''));
 function card(){
   const site=home();
   return '<button class="hub-item row" data-action="browser:show" style="--bg:#17333d;--hi:#208584"><b>'+
     ico('globe')+'</b><span><strong>Webbrowser</strong><small>'+
     esc(site?site.host:'Eigene Website')+'</small><em class="ready">'+ico('arrow')+
     (site?'Zur Startseite':'Adresse eingeben')+'</em></span></button>';
 }
 function editor(){
   const site=home();
   const note=host()==='android'?'Wähle beim Download den Zielordner, zum Beispiel auf deiner SD-Karte. Über GALAXIO kommst du zurück.':
     host()==='linux'?'Wähle beim Download den Systemordner unter ZOCKO/ROMs. Mit Alt + F4 schließt du das Fenster.':
     'GALAXIO bleibt geöffnet. Dein Browser bestimmt den Speicherort. Öffne Anmeldeseiten in einem eigenen Tab.';
   dialog('Webbrowser',note,[['browser:open','Öffnen'],['browser:save','Startseite speichern'],
     ...(site?[['browser:clear','Entfernen']]:[]),['dismiss','Zurück']],
     '<div class="web-controls"><label for="browser-url">Webadresse</label><div><input id="browser-url" type="url" inputmode="url" spellcheck="false" autocapitalize="off" autocomplete="off" autocorrect="off" placeholder="www.example.org" value="'+esc(site?.href||'')+'">'+
     btn('browser:keys','Tastatur','plain')+'</div><small role="alert"></small><div class="web-keypad" hidden>'+
     [...keys].map((c,i)=>btn('browser:key:'+i,c)).join('')+btn('browser:erase','⌫')+
     btn('browser:empty','Leeren')+btn('browser:done','Fertig')+'</div></div>'+
     '<div class="web-bookmark">'+btn('browser:bookmark',ico('globe')+' ROMsGames','plain')+
     '<span>Externes Lesezeichen · Für jede ROM brauchst du laut Anbieter eine eigene Lizenz. Keine gewinnorientierte Nutzung der Dateien.</span>'+
     btn('browser:terms','Bedingungen','link')+'</div>');
   const box=field();
   box.addEventListener('input',()=>error(''));
   choose(document.querySelector('[data-action="browser:'+(site?'open':'keys')+'"]'),false);
 }
 function error(text){
   const label=document.querySelector('.web-controls small');
   if(label)label.textContent=text;
 }
 let pending=false;
 async function action(cmd){
   if(cmd==='show')return editor();
   const box=field();
   if(!box)return;
   const pad=document.querySelector('.web-keypad');
   if(cmd==='keys'||cmd==='done'){
     pad.hidden=cmd==='done'||!pad.hidden;
     return choose(pad.hidden?document.querySelector('[data-action="browser:open"]'):pad.querySelector('button'));
   }
   if(cmd.startsWith('key:')||cmd==='erase'||cmd==='empty'){
     const ch=keys[Number(cmd.slice(4))]||'';
     box.value=cmd==='empty'?'':cmd==='erase'?box.value.slice(0,-1):box.value+ch;
     box.scrollLeft=box.scrollWidth;return error('');
   }
   if(cmd==='bookmark'||cmd==='terms'){
     box.value='https://www.romsgames.net/'+(cmd==='terms'?'terms-of-service/':'');
     cmd='open';
   }
   const url=address(box.value)?.href;
   if(cmd!=='clear'&&!url)return error('Gib eine gültige HTTPS-Adresse ein, zum Beispiel www.example.org.');
   if(cmd==='save'||cmd==='clear'){
     try{
       if(cmd==='clear')localStorage.removeItem('zocko.'+key);
       else write(key,url);
       if((home()?.href||'')!==(cmd==='clear'?'':url))throw Error();
     }catch{return error('Die Startseite konnte auf diesem Gerät nicht geändert werden.')}
     close();render(true);return show(cmd==='clear'?'Startseite entfernt.':'Startseite auf diesem Gerät gespeichert.');
   }
   if(cmd!=='open'||pending)return;
   pending=true;
   try{
     if(android){
       if(!android.browser?.(url))throw Error();
     }else if(host()==='linux'){
       const res=await call('browser',{url});
       if(!res?.ok)return error(res?.error||'Chromium konnte nicht starten.');
     }else{
       close();return portal.navigate(url,true);
     }
     if(box.isConnected)close();
   }catch{if(box.isConnected)error('Der Browser konnte nicht starten. Prüfe, ob deine GALAXIO-Version aktuell ist.')}
   finally{pending=false}
 }
 return {card,action};
};
