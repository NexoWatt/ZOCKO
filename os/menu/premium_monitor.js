// Display submitted retro frames only. External games can use the separate,
// user-started Linux sampler while this tab is parked in the background.
const premiumMonitor=(()=>{
 const prefix='premium:monitor',back=[prefix,'Zurück'],home=['premium:home','Zu Premium'];
 const opt=(key,label)=>[prefix+':'+key,label];
 const active=()=>premium.active()&&!window.zockoFamily?.locked();
 const modes=['Aus','FPS & Bildzeit','Mit Systemwerten'];
 const mode=()=>{const v=read('monitorHud',0);return [0,1,2].includes(v)?v:0};
 const fmt=(n,d=0)=>Number.isFinite(n)?n.toFixed(d).replace('.',','):'–';
 const unit=(n,s,d=0)=>Number.isFinite(n)?fmt(n,d)+' '+s:'–';
 const gb=n=>Number.isFinite(n)?n/1024:null;
 const storage=(used,total)=>Number.isFinite(used)&&Number.isFinite(total)?
   fmt(gb(used),1)+' / '+fmt(gb(total),1)+' GiB':'–';
 const time=secs=>Math.floor(secs/60)+'∶'+String(secs%60).padStart(2,'0');
 function save(v){
   if(!active()||![0,1,2].includes(v))return false;
   write('monitorHud',v);
   return mode()===v;
 }
 function panel(title,summary,options,body='',parent='monitor'){
   const form=premium.panel(title,summary,options,body,parent);
   form.classList.add('zp-performance');
   return form;
 }
 function current(form){return form?.isConnected&&!modal.hidden&&active()}
 async function sample(op,extra={}){
   if(!active())return null;
   try{return await hostAPI('premium-monitor',{action:'monitor-'+op,...extra})}
   catch{return null}
 }
 const failed=r=>r?.error||'Keine Messdaten verfügbar. Bitte erneut versuchen.';
 function info(message=''){
   const owned=active();
   const body='<div class="pm-features">'+
     '<div><b>A / B</b>Leistung bei zwei Grafikeinstellungen vergleichen</div>'+
     '<div><b>Live</b>CPU, GPU, Temperatur und Speicher beobachten</div>'+
     '<div><b>Retro</b>Bildrate und Bildzeit direkt im Spiel sehen</div></div>';
   const buttons=owned?[home,opt('live','Live-Werte'),opt('plan','Messung starten'),
     opt('report','Vergleich'),opt('hud','Retro-Anzeige'),opt('net','Netztest')]:[home];
   panel('Performance Monitor Pro'+(owned?'':' · Vorschau'),message||
     'Auch für Gaming-PCs. Die Messung läuft auf Wunsch bei Steam- und Linux-Spielen im Hintergrund. Verfügbare Sensoren hängen vom Treiber ab.',
     buttons,body,'home');
 }
 function dataRow(key,value){
   return '<div><small>'+esc(key)+'</small><strong>'+esc(value)+'</strong></div>';
 }
 function system(live){
   return '<div class="pm-live">'+
     dataRow('CPU',unit(live.cpu,'%'))+dataRow('CPU-Temperatur',unit(live.temp,'°C'))+
     dataRow('RAM belegt',storage(live.ram,live.capacity))+dataRow('Netzwerk',live.route?'Route aktiv':'Keine Route')+
     live.devices.map(d=>dataRow('GPU · '+d.name,unit(d.load,'%'))+dataRow('GPU-Temperatur',unit(d.temp,'°C'))+
       dataRow('Grafikspeicher',storage(d.vram,d.capacity))+dataRow('Leistungsaufnahme',unit(d.watts,'W'))).join('')+
     '</div>';
 }
 function live(){
   const form=panel('Live-Werte','Gesamtes Gerät · Aktualisierung alle zwei Sekunden. Ein Strich bedeutet, dass der Sensor keine Werte liefert.',
     [back,opt('plan','Messung starten'),opt('net','Netztest')],'<div class="pm-output">Sensoren werden gelesen …</div>');
   const out=form.querySelector('.pm-output');
   async function tick(){
     if(!current(form))return;
     if(!document.hidden){
       const r=await sample('sample');
       if(!current(form))return;
       if(r?.ok&&Array.isArray(r.live?.devices)){
         out.innerHTML=system(r.live)+(r.live.devices.length?'':'<p>Keine GPU-Sensordaten verfügbar.</p>');
       }else out.textContent=failed(r);
     }
     setTimeout(tick,2000);
   }
   tick();
 }
 function plan(){
   panel('Zwei Einstellungen vergleichen',
     'Starte A und spiele eine Szene. Ändere danach deine Grafikoptionen und spiele sie für B erneut. Beginne beide Durchläufe möglichst am gleichen Punkt.',
     [back,opt('start:180','3 Minuten'),opt('start:600','10 Minuten')],
     '<p>Die Messung erfasst alle zwei Sekunden Systemlast, Temperaturen und Speicher im Hintergrund. Auch Ladebildschirm und Menü zählen mit. Zwei Berichte bleiben bis zum Löschen oder zum Neustart des Launchers im Arbeitsspeicher. Keine Spieldaten und keine Übertragung.</p>');
 }
 const label=(run,i)=>String.fromCharCode(65+i)+' · '+time(run.elapsed)+' · '+(run.running?'läuft':'beendet')+' · '+run.count+(run.count===1?' Wert':' Werte');
 const metrics=[['cpu','CPU','%'],['temp','CPU','°C'],['ram','RAM','GiB']];
 const gpu=[['load','GPU','%'],['temp','GPU','°C'],['vram','VRAM','GiB'],['watts','GPU','W']];
 function compare(runs,card){
   if(!runs.some(r=>r.count))return '<p>Es liegen noch keine Sensorwerte vor.</p>';
   let html='<div class="pm-table"><b>Sensor</b><b>A · Ø / Spitze</b><b>B · Ø / Spitze</b><b>B − A · Ø</b>';
   function rows(names,values,card=''){
     for(const [key,name,suffix] of names){
       const convert=v=>suffix==='GiB'?gb(v):v;
       const pair=[values[0]?.[key],values[1]?.[key]];
       if(!pair.some(Boolean))continue;
       html+='<span>'+esc((card||name)+(key==='vram'?' VRAM':'')+' · '+suffix)+'</span>';
       for(const entry of pair)html+='<span>'+(entry?fmt(convert(entry.avg),1)+' / '+fmt(convert(entry.peak),1):'–')+'</span>';
       const delta=pair.every(Boolean)?convert(pair[1].avg-pair[0].avg):null;
       html+='<strong>'+(delta>0.049?'+':'')+fmt(delta,1)+'</strong>';
     }
   }
   rows(metrics,runs.map(r=>r.system));
   if(card)rows(gpu,runs.map(r=>r.devices.find(d=>d.name===card)),card);
   return html+'</div>';
 }
 const adapters=data=>[...new Set(data.flatMap(r=>r.devices.map(d=>d.name)))];
 async function report(note='',index=0){
   const owner=panel('Vergleich','Messungen werden gelesen …',[back]);
   const r=await sample('summary');
   if(!current(owner))return;
   if(!r?.ok||!Array.isArray(r.reports))return info(failed(r));
   const runs=r.reports;
   if(!runs.length)return panel('Vergleich',note||'Es liegt noch keine Messung vor.',[back,opt('plan','Messung starten')]);
   const running=runs.find(r=>r.running),buttons=[back],cards=adapters(runs);
   index=cards[index]?index:0;
   const next=(index+1)%Math.max(cards.length,1);
   if(cards.length>1)buttons.push(opt('gpu:'+next,'GPU wechseln'));
   if(running)buttons.push(opt('stop:'+running.id,'Messung beenden'));
   else if(runs.length<2)buttons.push(opt('plan','B starten'));
   runs.forEach((v,i)=>{if(!v.running)buttons.push(opt('ask:'+v.id,String.fromCharCode(65+i)+' löschen'))});
   const form=panel('Vergleich · Systemwerte',note||'Ø ist der Mittelwert, Spitze der höchste Messwert. B − A zeigt die Änderung des Mittelwerts, bei Auslastung in Prozentpunkten.',
     buttons,'<div class="pm-summary"></div><div class="pm-results"></div><p>Die Werte gelten für das ganze Gerät. Bei externen Spielen wird keine Bildrate gemessen.</p>');
   const status=form.querySelector('.pm-summary'),table=form.querySelector('.pm-results');
   function paint(data){
     status.textContent=data.map(label).join('     /     ');
     table.innerHTML=compare(data,cards[index]);
   }
   paint(runs);
   async function tick(){
     if(!current(form))return;
     const reply=await sample('summary');
     if(!current(form))return;
     if(!reply?.ok||!Array.isArray(reply.reports)){status.textContent=failed(reply);return}
     if(!reply.reports.some(v=>v.running)||adapters(reply.reports).join()!==cards.join())return report('',index);
     paint(reply.reports);
     setTimeout(tick,2000);
   }
   if(running)setTimeout(tick,2000);
 }
 async function commit(op,value){
   const owner=panel('Messung','Bitte warten …',[back]);
   const r=await sample(op,op==='start'?{duration:value}:{id:value});
   if(!current(owner))return;
   if(!r?.ok)return panel('Messung',failed(r),[back,opt('report','Vergleich')]);
   if(op==='start')return panel('Messung läuft','Starte jetzt dein Spiel. Du findest das Ergebnis unter Monitor → Vergleich.',
     [['dismiss','Zum Spielen'],opt('report','Bericht ansehen'),back]);
   return report(op==='clear'?'Bericht gelöscht.':'Messung beendet.');
 }
 function network(){
   panel('Netztest','Testet die Verbindung zu Cloudflare. Bis zu 10 MB Datenverkehr. Deine IP-Adresse wird für diese Verbindung an Cloudflare übermittelt.',
     [back,opt('net-start','Test starten')],'<p>Die gemessene HTTPS-Latenz ist ein Vergleichswert. Die Verzögerung zum Spielserver kann abweichen. Ein gestarteter Test läuft beim Schließen weiter.</p>');
 }
 async function testNetwork(){
   const owner=panel('Netztest','Cloudflare · Download und HTTPS-Latenz',[back],'<p role="status">Bitte warten …</p>');
   const status=owner.querySelector('[role=status]');
   async function step(first){
     if(!current(owner))return;
     try{
       const r=await hostAPI('os',first?{action:'net-test',confirm:'yes'}:{action:'net-result'});
       if(!current(owner))return;
       status.textContent=r?.ok?r.message:failed(r);
       if(r?.busy)setTimeout(()=>step(false),1000);
     }catch{if(current(owner))status.textContent='Netztest nicht verfügbar.'}
   }
   await step(true);
 }
 function hud(){
   panel('Retro-Anzeige','FPS zählt die vom eingebauten Spieler ausgegebenen Bilder. P95 zeigt eine Bildzeit, die 95 % der gemessenen Abstände zwischen Bildern nicht überschreiten.',
     [back,...modes.map((m,i)=>opt('mode:'+i,m+(mode()===i?' ✓':'')))],
     '<p>Die ausführliche Anzeige liest zusätzlich lokale Systemwerte. Die Einstellung gilt für alle Profile außerhalb der Kinderansicht. Im Spiel über Pause → Monitor wechseln.</p>');
   premium.focus(prefix+':mode:'+mode());
 }
 function action(key){
   if(!active()||key==='monitor')return info();
   const [,op,value]=key.split(':');
   if(op==='live')return live();
   if(op==='plan')return plan();
   if(op==='report')return report();
   if(op==='hud')return hud();
   if(op==='net')return network();
   if(![...modal.querySelectorAll('.zp-performance button')].some(b=>b.dataset.action==='premium:'+key))return;
   if(op==='gpu')return report('',Number(value));
   if(op==='net-start')return testNetwork();
   if(op==='mode'){
     if(!save(Number(value)))return show('Monitor konnte nicht gespeichert werden.');
     return hud();
   }
   if(op==='start'&&['180','600'].includes(value))return commit(op,value);
   if(!/^[a-f0-9]{16}$/.test(value))return;
   if(op==='ask')return panel('Bericht löschen?','Der gewählte Bericht wird aus dem Speicher entfernt. Ein verbleibender Bericht wird zur Vergleichsbasis A.',
     [opt('report','Abbrechen'),opt('clear:'+value,'Bericht löschen')],'','monitor:report');
   if(op==='clear'||op==='stop')return commit(op,value);
 }
 function attach(root,panel,notice){
   if(!active())return null;
   const hud=document.createElement('div'),button=document.createElement('button');
   hud.className='pm-hud';hud.hidden=true;root.appendChild(hud);
   button.className='plain';button.dataset.fn='perf-hud';
   panel.querySelector('[data-fn=metrics]').before(button);
   let level=mode(),disposed=false,last=0,data=null,pending=false;
   const refresh=()=>{button.textContent='Monitor · '+modes[level]};
   refresh();
   function toggle(){
     if(!active()||disposed)return;
     if(!save((level+1)%modes.length))return notice('Monitor konnte nicht gespeichert werden.');
     level=mode();refresh();hud.hidden=true;last=0;data=null;
     notice('Monitor · '+modes[level]);
   }
   function record(stat){
     if(disposed||!active()){hud.hidden=true;return}
     level=mode();refresh();
     if(!level||!panel.hidden||root.hidden||document.hidden){hud.hidden=true;return}
     const now=performance.now();
     if(level===2&&!pending&&(!last||now-last>=1900)){
       pending=true;last=now;
       sample('sample').then(r=>{
         if(!disposed&&level===2)data=r?.ok?r.live:null;
       }).finally(()=>{pending=false});
     }
     let text=unit(stat.fps,'FPS')+'  ·  '+unit(stat.ms,'ms',1)+'  ·  P95 '+unit(stat.p95,'ms',1);
     if(level===2&&data){
       text+='\nCPU '+unit(data.cpu,'%')+'  ·  '+unit(data.temp,'°C')+'  ·  RAM '+unit(gb(data.ram),'GiB',1);
       const gpu=data.devices?.reduce((a,b)=>!a||(b.load??-1)>(a.load??-1)?b:a,null);
       if(gpu)text+='\n'+gpu.name+'  ·  '+unit(gpu.load,'%')+'  ·  '+unit(gpu.temp,'°C');
     }
     hud.textContent=text;hud.hidden=false;
   }
   function dispose(){disposed=true;hud.remove()}
   return {record,toggle,dispose};
 }
 window.zockoPerf={attach};
 return {action};
})();
