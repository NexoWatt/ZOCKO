// Device measurements stay local. Only the separate, confirmed download contacts Cloudflare.
const playBoost=(()=>{
 const title='Leistung & Netzwerk',back=['os:boost','Zur Übersicht'],wifi=['os:wifi','Netzwerk einrichten'];
 const pi=()=>hub.profile().arch==='arm64';
 let measuring=false;
 function panel(name,text,options,extra=''){
   dialog(name,text,options,extra);
   const root=modal.firstChild;
   root.classList.add('local-games');
   return root;
 }
 async function request(action,confirm=false){
   try{return await hostAPI('os',confirm?{action,confirm:'yes'}:{action})}
   catch{return {ok:false,error:'Systemdienst nicht erreichbar.'}}
 }
 function links(root,data){
   const area=root.querySelector('#boost-links'),note=root.querySelector('#boost-note');
   const rows=data?.ok&&Array.isArray(data.links)?data.links:[];
   area.style.gridTemplateColumns='repeat(auto-fit,minmax(min(100%,15em),1fr))';
   area.innerHTML=rows.map(link=>{
     const status=link.active?'Standardroute':'Verbunden';
     const color=link.quality==='Signal schwach'?'#ffcd83':link.quality==='Signal stark'?'#74e6ce':'inherit';
     const quality=link.quality?' · <b style="color:'+color+'">'+esc(link.quality)+'</b>':'';
     const change=link.recent?'<small style="color:#ffcd83">Seit letzter Messung · '+esc(link.recent)+'</small>':'';
     return '<div><small>'+esc(link.label)+' · '+status+quality+'</small><strong>'+esc(link.speed||'–')+
       '</strong><small>'+esc(link.detail||'')+'</small><small>'+esc(link.traffic||'')+'</small>'+change+'</div>';
   }).join('');
   area.hidden=!rows.length;
   note.textContent=data?.ok?data.note||(rows.length?'Lokale Verbindung zum Router.':'Keine Netzwerkschnittstelle erkannt.'):
     data?.error||'Verbindung konnte nicht geprüft werden.';
 }
 function cpu(root,data){
   const info=root.querySelector('#boost-cpu'),button=root.querySelector('[data-boost-toggle]');
   if(!data?.ok){
     info.textContent=data?.error||'CPU-Status nicht verfügbar.';
     // A failed refresh must not offer to enable a mode we cannot verify.
     if(button.dataset.action==='os:boost-off')return;
   }else{
     const state=data.active?'Aktiv':data.enabled?'Eingeschaltet':data.available?'Aus':'Nicht verfügbar';
     info.innerHTML='<div class="os-board"><b>Pi 5 · CPU-Boost</b><strong>'+state+'</strong></div>'+
       '<div class="local-note" style="margin:.25em 0 .45em">'+esc([
         Number.isFinite(data.mhz)?Math.round(data.mhz)+' MHz':'',
         Number.isFinite(data.temp)?Math.round(data.temp)+' °C':'',data.message
       ].filter(Boolean).join(' · '))+'</div>';
     button.dataset.action=data.enabled?'os:boost-off':'os:boost-on';
     button.textContent=data.enabled?'Boost ausschalten':'Boost einschalten';
   }
   button.hidden=!data?.ok||(!data.enabled&&!data.available);
   if(button.hidden&&button.classList.contains('sel'))choose(root.querySelector('[data-action="os:boost-test"]'),false);
 }
 function overview(saved){
   const onPi=pi();
   const root=panel(title,'',[['os:boost-test','Internet testen'],wifi,['dismiss','Schließen']],
     (onPi?'<div id="boost-cpu">CPU wird geprüft …</div>':'')+
     '<div class="os-board"><b>Verbindung zum Router</b><span class="os-live">Alle 4 s</span></div>'+
     '<div class="game-facts" id="boost-links" style="padding:.45em 0" hidden></div>'+
     '<div class="local-note" style="margin:.35em 0" id="boost-note">Verbindungen werden geprüft …</div>');
   root.querySelector('p').hidden=true;
   root.style.maxHeight='96vh';
   root.querySelector('.actions').style.marginTop='.65em';
   if(onPi){
     const toggle=document.createElement('button');
     toggle.hidden=true;
     toggle.className='plain';
     toggle.dataset.boostToggle='';
     root.querySelector('.actions').prepend(toggle);
     if(saved)cpu(root,saved);
   }
   async function refresh(){
     if(!root.isConnected)return;
     if(!document.hidden){
       const [network,status]=await Promise.all([request('link-speed'),onPi?request('boost-status'):null]);
       if(!root.isConnected)return;
       links(root,network);
       if(onPi)cpu(root,status);
     }
     setTimeout(refresh,4000);
   }
   refresh();
 }
 async function change(enable){
   const root=panel('CPU-Boost','Einstellung wird gespeichert …',[['dismiss','Ausblenden']]);
   const data=await request(enable?'boost-on':'boost-off',true);
   if(!root.isConnected)return;
   if(!data?.ok)return panel('CPU-Boost',data?.error||'Änderung fehlgeschlagen.',[back,['dismiss','Schließen']]);
   overview(data);
 }
 async function measure(start){
   const root=panel('Internettest','Download wird geprüft …',[['dismiss','Ausblenden'],back],
     '<progress aria-label="Download läuft"></progress>');
   measuring=true;
   async function update(first){
     if(!root.isConnected)return;
     const data=first?await request('net-test',true):await request('net-result');
     if(!root.isConnected)return;
     if(data?.ok&&data.busy){
       root.querySelector('p').textContent=data.message||'Messung läuft …';
       setTimeout(()=>update(false),1000);
       return;
     }
     measuring=false;
     panel('Internettest',data?.ok?data.message||'Keine Messwerte.':data?.error||'Messung fehlgeschlagen.',
       [back,['os:boost-test','Erneut testen'],wifi,['dismiss','Schließen']]);
   }
   await update(start);
 }
 function action(cmd){
   if(cmd==='boost')return overview();
   if(cmd==='boost-test'){
     if(measuring)return measure(false);
     return panel('Internet testen?','Für diesen Test lädt ZOCKO einmal bis zu 10 MB per HTTPS von speed.cloudflare.com herunter. Cloudflare sieht deine öffentliche IP-Adresse. Es gibt keinen Upload-Test.',
       [back,['os:boost-download','Test starten']]);
   }
   if(cmd==='boost-download')return measure(true);
   if(!pi())return;
   if(cmd==='boost-on')return panel('CPU-Boost einschalten?',
     'Bei Spielen und Cloud Gaming fordert ZOCKO den höchsten vom System erlaubten CPU-Takt an. Es wird nicht übertaktet. Der Pi kann mehr Strom verbrauchen und heißer werden. Achte auf Temperatur, Kühlung und Stromversorgung.',
     [back,['os:boost-confirm-on','Einschalten']]);
   if(cmd==='boost-off')return panel('CPU-Boost ausschalten?',
     'Das System regelt den CPU-Takt wieder selbst.',[back,['os:boost-confirm-off','Ausschalten']]);
   if(cmd==='boost-confirm-on'||cmd==='boost-confirm-off')return change(cmd==='boost-confirm-on');
 }
 return {action};
})();
