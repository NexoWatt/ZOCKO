// Device measurements stay local. Only the separate, confirmed download contacts Cloudflare.
const playBoost=(()=>{
 const title='Leistung & Netzwerk',back=['os:boost','Zur Übersicht'],wifi=['os:wifi','Netzwerk einrichten'];
 const pi=()=>hub.profile().arch==='arm64';
 const pc=()=>hub.profile().arch==='x86_64';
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
   const cloud=root.querySelector('[data-boost-cloud]');
   const mode=root.querySelector('[data-boost-mode]');
   if(!data?.ok){
     mode.hidden=true;
     root.cloudState=null;
     info.textContent=data?.error||'CPU-Status nicht verfügbar.';
     if(mode.classList.contains('sel')||cloud.classList.contains('sel'))choose(root.querySelector('[data-action="os:boost-test"]'),false);
     cloud.hidden=true;
     // A failed refresh must not offer to enable a mode we cannot verify.
     if(button.dataset.action==='os:boost-off')return;
   }else{
     const state=data.active?'Aktiv':data.enabled?'Eingeschaltet':(data.available||data.canDynamic)?'Aus':'Nicht verfügbar';
     info.innerHTML='<div class="os-board"><b>'+(pc()?'PC':'Pi 5')+' · '+(data.dynamic?'Dynamisch':data.cloud?'Cloud-Boost':'CPU-Boost')+'</b><strong>'+state+'</strong></div>'+
       '<div class="local-note" style="margin:.25em 0 .45em">'+esc([
         Number.isFinite(data.mhz)?Math.round(data.mhz)+' MHz':'',
         data.fixed?'Festtakt · Profilwechsel mit Neustart':data.minMHz&&data.maxMHz?(data.minMHz===data.maxMHz?'Nur eine CPU-Stufe':data.minMHz+'–'+data.maxMHz+' MHz erlaubt'):'',
         Number.isFinite(data.temp)?Math.round(data.temp)+' °C':'',data.message
       ].filter(Boolean).join(' · '))+'</div>';
     mode.hidden=!pi()||(data.dynamic?!data.available:!data.canDynamic);
     mode.dataset.action=data.dynamic?'os:boost-on':'os:boost-dynamic';
     mode.textContent=data.dynamic?'Maximal …':'Dynamisch …';
     button.dataset.action=data.enabled?'os:boost-off':'os:boost-on';
     button.textContent=data.enabled?'Boost ausschalten':'Boost einschalten';
     cloud.hidden=!pi()||(!data.available&&!data.dynamic&&!data.cloud);
     cloud.textContent=data.cloud?'Cloud-Boost · An':'Cloud-Boost · Aus';
     cloud.dataset.action='os:boost-cloud';
     root.cloudState=data;
   }
   button.hidden=!data?.ok||(!data.enabled&&!data.available);
   if([mode,cloud,button].some(b=>b.hidden&&b.classList.contains('sel')))choose(root.querySelector('[data-action="os:boost-test"]'),false);
 }
 function overview(saved){
   const showCpu=pi()||pc();
   const root=panel(title,'',[['os:boost-test','Internet testen'],...(pc()?[['os:boost-fan','CPU-Lüfter']]:[]),wifi,['dismiss','Schließen']],
     (showCpu?'<div id="boost-cpu">CPU wird geprüft …</div>':'')+
     '<div class="os-board"><b>Verbindung zum Router</b><span class="os-live">Alle 4 s</span></div>'+
     '<div class="game-facts" id="boost-links" style="padding:.45em 0" hidden></div>'+
     '<div class="local-note" style="margin:.35em 0" id="boost-note">Verbindungen werden geprüft …</div>');
   root.querySelector('p').hidden=true;
   root.style.maxHeight='96vh';
   root.querySelector('.actions').style.marginTop='.65em';
   if(showCpu){
     const toggle=document.createElement('button');
     toggle.hidden=true;
     toggle.className='plain';
     toggle.dataset.boostToggle='';
     const cloud=document.createElement('button');
     cloud.hidden=true;
     cloud.className='plain';
     cloud.dataset.boostCloud='';
     const mode=document.createElement('button');
     mode.hidden=true;
     mode.className='plain';
     mode.dataset.boostMode='';
     root.querySelector('.actions').prepend(mode,toggle,cloud);
     if(saved)cpu(root,saved);
   }
   osMenuPoll(async()=>{
     const [network,status]=await Promise.all([request('link-speed'),showCpu?request('boost-status'):null]);
     if(!root.isConnected)return;
     links(root,network);
     if(showCpu)cpu(root,status);
   },4000,0,root);
 }
 async function change(action){
   const root=panel('Spiele-Boost','Einstellung wird gespeichert …',[['dismiss','Ausblenden']]);
   const data=await request(action,true);
   if(!root.isConnected)return;
   if(!data?.ok)return panel('CPU-Boost',data?.error||'Änderung fehlgeschlagen.',[back,['dismiss','Schließen']]);
   overview(data);
 }
 function fanPanel(saved){
   const root=panel('CPU-Lüfter','Lüfter wird geprüft …',[back,['os:boost-fan-toggle','Einschalten …']],
     '<div class="local-note" id="fan-note"></div>');
   const button=root.querySelector('[data-action="os:boost-fan-toggle"]');
   button.hidden=true;
   function update(data){
     if(root!==modal.firstChild||modal.hidden)return;
     const valid=data?.ok===true&&typeof data.enabled==='boolean'&&typeof data.available==='boolean';
     const state=data?.enabled?'Eingeschaltet':data?.available?'Aus':'Nicht verfügbar';
     const temp=Number.isFinite(data?.temp)?data.temp.toLocaleString('de-DE',{maximumFractionDigits:1})+' °C':'Temperatur nicht lesbar';
     const rpm=Number.isSafeInteger(data?.rpm)&&data.rpm>=0?data.rpm+' U/min':'Drehzahl nicht lesbar';
     root.querySelector('p').textContent=valid?[state,temp,rpm].join(' · '):'Status nicht verfügbar';
     root.querySelector('#fan-note').textContent=valid?data.message||'':data?.error||'Lüfterstatus konnte nicht geprüft werden.';
     root.fanChange=valid&&(data.enabled||data.available)?(data.enabled?'fan-off':'fan-on'):null;
     button.textContent=data?.enabled?'Ausschalten …':'Einschalten …';
     button.hidden=!root.fanChange;
     if(button.hidden&&button.classList.contains('sel'))choose(root.querySelector('button'),false);
   }
   if(saved)update(saved);
   osMenuPoll(async()=>update(await request('fan-status')),2000,saved?2000:0,root);
 }
 async function fanAction(cmd){
   if(cmd==='boost-fan')return fanPanel();
   const current=modal.firstChild;
   if(!current||modal.hidden||!osFocused())return;
   if(cmd==='boost-fan-toggle'&&current.fanChange){
     const on=current.fanChange==='fan-on';
     const confirm=panel(on?'Zusatzkühlung einschalten?':'Zusatzkühlung ausschalten?',
       (on?'Ab 70 °C fordert GALAXIO die höchste Stufe des erkannten CPU-Lüfters an. ':
           'GALAXIO fordert keine zusätzliche Kühlung mehr an. ')+
       'Linux kann die Stufe ändern oder bis zum Neustart beibehalten. Der CPU-Boost bleibt unverändert.',
       [['os:boost-fan','Abbrechen'],['os:boost-fan-confirm-'+(on?'on':'off'),on?'Einschalten':'Ausschalten']]);
     confirm.fanAction=current.fanChange;
   }else if((cmd==='boost-fan-confirm-on'&&current.fanAction==='fan-on')||
            (cmd==='boost-fan-confirm-off'&&current.fanAction==='fan-off')){
     const pending=panel('CPU-Lüfter','Einstellung wird gespeichert …',[['dismiss','Ausblenden']]);
     const result=await request(current.fanAction,true);
     if(pending!==modal.firstChild||modal.hidden)return;
     if(!result?.ok)return panel('CPU-Lüfter',result?.error||'Änderung fehlgeschlagen.',[['os:boost-fan','Status prüfen'],back]);
     fanPanel(result);
   }
 }
 function cloudPanel(){
   const data=modal.firstChild?.cloudState;
   if(!data?.ok)return overview();
   const last=data.lastCloud;
   const result=last?[last.priority?'CPU priorisiert':'CPU-Standardpriorität',
      last.gpu?'V3D · 100 ms bis zur Ruhephase':'V3D automatisch',Number.isFinite(last.mhz)?last.mhz+' MHz':'',
      Number.isFinite(last.gpuPollMs)?'Taktprüfung alle '+last.gpuPollMs+' ms':'',
      last.memoryHint?'Cache-Freigabe angefordert':''].filter(Boolean).join(' · '):'';
   const note=result?'<div class="local-note">'+(data.cloudActive?'Im Stream':'Letzter Stream')+' · '+esc(result)+'</div>':'';
   if(data.cloud)return panel('Cloud-Boost ausschalten?',
     'Das CPU-Profil bleibt ausgewählt. Der temporäre Browser-Cache gilt bis zum Schließen des Cloud-Browsers.',
     [back,['os:boost-cloud-off','Nur CPU-Boost']],note);
   return panel('Cloud-Boost einschalten?',
     'Das gewählte CPU-Profil bleibt erhalten. Bei ausgeschaltetem Boost wird das Leistungsprofil aktiviert. Im Spiel priorisiert Linux den Cloud-Browser und passt die Grafikleistung an, soweit unterstützt. Das kann Wärme und Stromverbrauch erhöhen. Home setzt die Priorität und Taktregelung zurück. Der Cache nutzt freien RAM. Anmeldungen bleiben im Profil.',
     [back,['os:boost-cloud-on','Einschalten']],note);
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
     return panel('Internet testen?','Für diesen Test lädt GALAXIO einmal bis zu 10 MB per HTTPS von speed.cloudflare.com herunter. Cloudflare sieht deine öffentliche IP-Adresse. Es gibt keinen Upload-Test.',
       [back,['os:boost-download','Test starten']]);
   }
   if(cmd==='boost-download')return measure(true);
   if(pc()){
     if(cmd.startsWith('boost-fan'))return fanAction(cmd);
     if(cmd==='boost-on')return panel('CPU-Boost einschalten?',
       'Bei erkannten Spielen fordert GALAXIO das Leistungsprofil der CPU an. Der PC kann wärmer werden und mehr Strom verbrauchen. Die Taktgrenzen bleiben erhalten. Bei 75 °C oder fehlender Temperaturmessung pausiert der Boost. Mit Home gilt wieder das vorherige Profil.',
       [back,['os:boost-confirm-on','Einschalten']]);
     if(cmd==='boost-off')return panel('CPU-Boost ausschalten?',
       'GALAXIO stellt die vorherigen CPU-Profile wieder her.',[back,['os:boost-confirm-off','Ausschalten']]);
     if(cmd==='boost-confirm-on'||cmd==='boost-confirm-off')return change(cmd==='boost-confirm-on'?'boost-on':'boost-off');
     return;
   }
   if(!pi())return;
   if(cmd==='boost-cloud')return cloudPanel();
   if(cmd==='boost-cloud-on'||cmd==='boost-cloud-off')return change(cmd);
   if(cmd==='boost-dynamic')return panel('Dynamischen Spieltakt einschalten?',
     'Linux regelt die CPU bei Spielen und Streams nach Last. V3D bleibt treibergeregelt. Mit Home gilt wieder das vorherige CPU-Profil. „Ab erstem Spiel“ pausiert. Die Taktgrenzen bleiben erhalten.',
     [back,['os:boost-confirm-dynamic','Ohne Neustart aktivieren']]);
   if(cmd==='boost-confirm-dynamic')return change('boost-dynamic');
   if(cmd==='boost-on')return panel('CPU-Boost einschalten?',
     'Bei Spielen und Cloud Gaming fordert GALAXIO den höchsten vom System erlaubten CPU-Takt an. Die Taktgrenzen ändern sich nicht. Bei Werkstakt wird nicht übertaktet. Der Pi kann mehr Strom verbrauchen und heißer werden. Achte auf Temperatur, Kühlung und Stromversorgung.',
     [back,['os:boost-confirm-on','Einschalten']]);
   if(cmd==='boost-off')return panel('Spiele-Boost ausschalten?',
     'CPU- und Cloud-Boost werden ausgeschaltet. Die Cache-Einstellung wechselt beim nächsten Browserstart.',[back,['os:boost-confirm-off','Ausschalten']]);
   if(cmd==='boost-confirm-on'||cmd==='boost-confirm-off')return change(cmd==='boost-confirm-on'?'boost-on':'boost-off');
 }
 return {action};
})();
