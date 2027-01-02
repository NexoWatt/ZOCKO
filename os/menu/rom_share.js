// Only the authenticated console session can start the temporary receiver.
const romShare=(()=>{
 const title='Vom PC im Heimnetz';
 let generation=0;
 function details(data){
   const code=$('#rom-code'),line=$('#rom-transfer'),bar=$('#rom-progress');
   code.textContent=data.paired?'PC verbunden':'Einmalcode · '+data.code;
   const pct=data.busy&&data.size?Math.min(99,Math.floor(data.received*100/data.size)):0;
   line.textContent=data.busy?data.message+' · '+pct+' %':
     data.count+' gespeichert · '+(data.paired?'Bei Inaktivität endet der Empfang':'Der Code verfällt')+
       ' in '+Math.ceil(data.seconds/60)+' Min.';
   $('#rom-free').textContent=Number.isFinite(data.available)?(data.available/1073741824).toLocaleString('de-DE',{maximumFractionDigits:2})+' GiB für Spiele verfügbar':'';
   bar.hidden=!data.busy;bar.value=pct
 }
 function view(data,sequence){
   if(!data.active){
     const choices=[['dismiss','Zurück'],['os:share-start','Empfang starten']];
     if(data.count)choices.push(['os:share-library','Bibliothek öffnen']);
     dialog(title,'Sende eigene Spiele vom PC direkt auf die große Datenpartition. Beide Geräte müssen im selben privaten Heimnetz sein.',
       choices,'<p class="local-note">Nur im vertrauten Netz starten. HTTP überträgt Code und Dateien unverschlüsselt. Kein Zugriff auf vorhandene Dateien. 1,5 GiB bleiben frei.</p>'+
       (data.message?'<p>'+esc(data.message)+' · '+Number(data.count)+' gespeichert</p>':''));
     modal.firstChild.classList.add('local-games');
     return
   }
   dialog(title,'Öffne diese Adresse im Browser am PC. Gib den Code ein und wähle deine Spieldateien.',
     [['os:share-stop','Empfang stoppen'],['os:share-library','Beenden und Bibliothek öffnen'],['dismiss','Im Hintergrund empfangen']],
     '<div class="local-note"><strong>'+esc(data.url)+'</strong><br><b id="rom-code"></b><br><span id="rom-transfer"></span><br><span id="rom-free"></span>'+
     '<progress aria-label="Übertragung" id="rom-progress" max="100" hidden></progress></div>');
   modal.firstChild.classList.add('local-games');
   details(data);
   const panel=modal.firstChild;
   const visible=()=>sequence===generation&&!modal.hidden&&panel===modal.firstChild;
   async function poll(){
     if(!visible())return;
     let item;
     try{item=await hostAPI('os',{action:'share-status'})}catch{}
     if(!visible())return;
     if(!item?.ok)$('#rom-transfer').textContent='Empfangsstatus nicht verfügbar.';
     else if(!item.active)return view(item,sequence);
     else details(item);
     setTimeout(poll,1000)
   }
   setTimeout(poll,1000)
 }
 async function action(cmd){
   const sequence=++generation;
   let payload={action:'share-status'};
   if(cmd==='share-start')payload={action:cmd,confirm:'yes'};
   if(cmd==='share-stop'||cmd==='share-library')payload={action:'share-stop'};
   dialog(title,'Einen Moment …',[['dismiss','Schließen']]);
   const panel=modal.firstChild;
   let data;
   try{data=await hostAPI('os',payload)}catch{}
   if(sequence!==generation||modal.hidden||panel!==modal.firstChild)return;
   if(!data?.ok)return dialog(title,data?.error||'Prüfe den Empfang in GALAXIO.',
     [['os:share','Neu prüfen'],['os:wifi','Netzwerk'],['dismiss','Zurück']]);
   if(cmd==='share-library'){close();await refresh();return changePage(1)}
   view(data,sequence)
 }
 return {action}
})();
