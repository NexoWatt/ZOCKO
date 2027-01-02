// The only media input is the canvas supplied by the integrated retro player.
// The gallery is shared on this console. Never ask for a display, camera or microphone.
const premiumCapture=(()=>{
 const dbName='zocko.capture.v1',storeName='media',prefix='premium:capture:';
 const MiB=1024*1024,capacity=48*MiB,limit=24,perPage=6;
 const home=['premium:home','Zurück'],full='Galerie voll. Lösche zuerst eine Aufnahme unter Premium → Capture.';
 const failed='Aufnahme nicht verfügbar. Prüfe den freien lokalen Speicher.';
 const title=name=>typeof name==='string'&&!/[\\/@]/.test(name)&&name.trim()?
   name.replace(/[\u0000-\u001f]/g,' ').trim().slice(0,50):'Retro-Spiel';
 const formatted=n=>(n/MiB).toLocaleString('de-DE',{maximumFractionDigits:1})+' MiB';
 const isClip=r=>r.data.type==='video/webm';
 // Existing clips stay private to the gallery. Use only a stable catalogue
 // ID, never a launch path or a guessed title, for a newly recorded clip.
 const eligible=id=>typeof id==='string'&&/^(?:demo|cart|pack):[a-zA-Z0-9:_-]{1,140}$/.test(id);
 const previewKey=()=>'player.'+premiumSlot+'.preview';
 const pins=()=>{
   const value=read(previewKey(),[]);
   return Array.isArray(value)?value.filter(x=>x&&eligible(x.game)&&Number.isSafeInteger(x.id)&&Number.isSafeInteger(x.time)).slice(0,limit):[];
 };
 const same=(x,y)=>x.id===y.id&&x.time===y.time&&x.game===y.game;
 const pinned=row=>pins().some(x=>same(x,row));
 const canPreview=()=>premium.active()&&!premiumFamily.locked();
 async function preview(game){
   if(!eligible(game)||!canPreview())return;
   const slot=premiumSlot,ref=pins().find(x=>x.game===game);
   if(!ref)return;
   try{
     const row=await access('one',ref.id);
     if(slot===premiumSlot&&canPreview()&&row&&same(row,ref)&&pinned(row)&&
        row.data instanceof Blob&&isClip(row)&&row.data.size&&row.data.size<=8*MiB)return row.data;
   }catch{} // The selected poster remains available without storage.
 }
 const size=rows=>rows.reduce((n,r)=>n+r.data.size,0);

 // Check both limits within the same write transaction as insertion so that
 // simultaneous finalizations cannot displace or overwrite an earlier item.
 function access(op='list',value){
   return new Promise((resolve,reject)=>{
     const write=op==='add'||op==='remove';
     const request=indexedDB.open(dbName,1);
     request.onupgradeneeded=()=>request.result.createObjectStore(storeName,{keyPath:'id',autoIncrement:true});
     request.onerror=()=>reject(Error());
     let blocked=false;
     request.onblocked=()=>{blocked=true;reject(Error())};
     request.onsuccess=()=>{
       const db=request.result;
       if(blocked){db.close();return}
       try{
         const tx=db.transaction(storeName,write?'readwrite':'readonly');
         const store=tx.objectStore(storeName);
         let result,reason='';
         tx.onabort=()=>reject(Error(reason));
         tx.oncomplete=()=>resolve(result);
         if(op==='remove'){store.delete(value);return}
         if(op==='one'){
           const one=store.get(value);
           one.onsuccess=()=>{result=one.result};
           return;
         }
         const request=store.getAll(undefined,limit+1);
         request.onsuccess=()=>{
           const rows=request.result;
           if(rows.some(r=>!(r.data instanceof Blob)||!Number.isSafeInteger(r.id)||
              !Number.isSafeInteger(r.time)||!['video/webm','image/png'].includes(r.data.type))){
             tx.abort();return;
           }
           if(op==='list'){result=rows.reverse();return}
           if(rows.length>=limit||size(rows)+(op==='add'?value.data.size:1)>capacity){
             reason=full;tx.abort();return;
           }
           if(op==='add')store.add(value);
         };
       }catch(e){reject(e)}finally{db.close()}
     };
   });
 }

 function codec(){
   try{
     return ['video/webm;codecs=vp8','video/webm'].find(t=>MediaRecorder.isTypeSupported(t));
   }catch{return ''}
 }
 function attach({root,screen,item,notice,resume}){
   if(!premium.active()||root.id!=='console'||root.querySelector('canvas')!==screen)return;
   const panel=root.querySelector('.pausepanel'),anchor=panel.querySelector('[data-fn="metrics"]');
   const mime=typeof screen.captureStream==='function'&&codec();
   let busy=false,disposed=false,recording,flashTimer;
   function add(fn,label){
     const b=document.createElement('button');
     b.className='plain';b.dataset.fn=fn;b.textContent=label;
     anchor.before(b);
   }
   add('capture-shot','Screenshot');
   if(mime)add('capture-clip','Clip · 15 s');
   const info=document.createElement('span');
   info.className='pcap-notice';info.textContent='Gemeinsame lokale Galerie'+
     (mime?' · Clips ohne Ton · Pause beendet die Aufnahme':' · Nur Bilder auf diesem Gerät');
   panel.querySelector('.actions').after(info);
   const badge=document.createElement('span');
   badge.className='pcap-badge';badge.hidden=true;root.appendChild(badge);
   function flash(message){
     if(disposed)return;
     clearTimeout(flashTimer);badge.hidden=true;
     if(!panel.hidden)return notice(message);
     badge.textContent=message;badge.hidden=false;
     flashTimer=setTimeout(()=>{badge.hidden=true},3500);
   }
   async function save(blob,video){
     try{
       if(!blob?.size||blob.size>(video?8:4)*MiB)return flash('Aufnahme leer oder zu groß. Bitte kürzer aufnehmen.');
       if(!premium.active())return flash('Aufnahme ohne aktive Lizenz verworfen.');
       const data={name:title(item.name),time:Date.now(),data:blob};
       if(video&&eligible(item.id))data.game=item.id;
       await access('add',data);
       flash(video?'Clip in der Galerie gespeichert.':'Screenshot in der Galerie gespeichert.');
     }catch(e){flash(e.message===full?full:failed)}
     finally{busy=false}
   }
   function clip(){
     const parts=[];
     let stream,encoder,length=0,timer,safety,done=false,stopping=false,error='';
     function stopTracks(){stream?.getTracks().forEach(t=>t.stop())}
     function finish(){
       if(done)return;
       done=true;clearTimeout(timer);clearTimeout(safety);
       stopTracks();recording=null;
       if(error){busy=false;flash(error);return}
       save(new Blob(parts,{type:'video/webm'}),true);
     }
     function stop(){
       if(done||stopping)return;
       stopping=true;clearTimeout(timer);
       safety=setTimeout(()=>{error=failed;finish()},5000);
       try{if(encoder.state!=='inactive')encoder.stop()}
       catch{error=failed;finish()}
       finally{stopTracks()}
     }
     try{
       stream=screen.captureStream(24);
       if(stream.getAudioTracks().length||stream.getVideoTracks().length!==1)throw Error();
       encoder=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:1400000});
       encoder.ondataavailable=event=>{
         if(done||!event.data?.size)return;
         length+=event.data.size;
         if(length>8*MiB){error='Clip zu groß. Bitte kürzer aufnehmen.';stop()}
         else parts.push(event.data);
       };
       encoder.onerror=()=>{error=failed;stop()};
       encoder.onstop=finish;
       encoder.start(500);
       recording={stop};
       timer=setTimeout(stop,15000);
       clearTimeout(flashTimer);
       badge.textContent='● Aufnahme · Pause zum Beenden';badge.hidden=false;
       resume();
     }catch{error='Clip auf diesem Gerät nicht verfügbar.';finish()}
   }
   async function action(fn){
     if(busy||disposed||panel.hidden||!premium.active()||!root.isConnected)return;
     if(fn!=='capture-shot'&&!(fn==='capture-clip'&&mime))return;
     busy=true;
     try{
       await access('check');
       if(disposed||panel.hidden||!premium.active()||!root.isConnected){busy=false;return}
       if(fn==='capture-shot')screen.toBlob(blob=>save(blob,false),'image/png');
       else clip();
     }catch(e){busy=false;flash(e.message===full?full:failed)}
   }
   function stop(){recording?.stop();badge.hidden=true}
   function dispose(){disposed=true;clearTimeout(flashTimer);stop()}
   return {action,stop,dispose};
 }

 let view=null;
 function release(){
   if(!view)return;
   const current=view;view=null;
   current.observer.disconnect();
   if(current.video){
     current.video.pause();
     current.video.removeAttribute('src');current.video.load();
   }
   current.urls.forEach(url=>URL.revokeObjectURL(url));
 }
 function scene(title,info,actions,body='',back='home'){
   release();
   const root=premium.panel(title,info,actions,body,back);
   root.classList.add('pcap');
   const observer=new MutationObserver(()=>{
     if(view?.root===root&&(modal.hidden||!root.isConnected))release();
   });
   observer.observe(modal,{childList:true,attributes:true,attributeFilter:['hidden']});
   view={root,observer,urls:[]};
   return root;
 }
 function url(blob){
   const path=URL.createObjectURL(blob);view.urls.push(path);return path;
 }
 function help(){
   scene('Galerie · Vorschau','Im integrierten Retro-Spieler kannst du über Pause das aktuelle Spielbild oder die nächsten 15 Sekunden ohne Ton aufnehmen.',
     [home,[prefix+'list:0','Vorhandene Aufnahmen']],
     '<div class="pcap-preview"><div><b>PNG</b>Screenshot</div><div><b>15 s</b>Videoclip</div></div>'+
     '<p>Videoclips benötigen einen kompatiblen Browser. Aufnahmen liegen lokal und sind für alle an dieser Konsole sichtbar.</p>');
 }
 function list(rows,number){
   const page=Math.min(number,Math.max(0,Math.ceil(rows.length/perPage)-1));
   const subset=rows.slice(page*perPage,(page+1)*perPage);
   const body=subset.map(row=>{
     const icon=isClip(row)?'<b aria-hidden="true">▶</b>':'<img alt="">';
     const date=new Date(row.time).toLocaleString('de-DE',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
     return btn(prefix+'view:'+row.id,icon+'<span><strong>'+esc(title(row.name))+'</strong><small>'+
       (isClip(row)?'Clip':'Bild')+' · '+esc(date)+'</small></span>','pcap-tile');
   }).join('');
   const options=[];
   if(page)options.push([prefix+'list:'+(page-1),'Vorige']);
   if((page+1)*perPage<rows.length)options.push([prefix+'list:'+(page+1),'Weitere']);
   options.push(home);
   const advice=rows.length?'Für alle auf dieser Konsole sichtbar. Nur lokal gespeichert.':
     'Noch keine Aufnahmen. Öffne in einem integrierten Retro-Spiel die Pause und wähle Screenshot oder Clip.';
   const root=scene('Galerie · '+rows.length+' von '+limit,advice,options,
     '<div class="pcap-list">'+body+'</div><p>'+formatted(size(rows))+' von 48 MiB · Kein automatisches Löschen</p>');
   root.querySelectorAll('.pcap-tile').forEach((el,i)=>{
     if(!isClip(subset[i]))el.querySelector('img').src=url(subset[i].data);
   });
 }
 function detail(row,page){
   const video=isClip(row),back='capture:list:'+page;
   const controls=video?[[prefix+'play','Abspielen'],[prefix+'pause','Pause'],[prefix+'stop','Stopp']]:[];
   const date=new Date(row.time).toLocaleString('de-DE');
   if(video&&eligible(row.game)&&canPreview())controls.push([prefix+'feature:'+row.id,
     pinned(row)?'Vorschau entfernen':'Als Vorschau']);
   const root=scene(title(row.name),date+' · '+(video?'Clip ohne Ton':'Screenshot')+' · '+formatted(row.data.size),
     [...controls,['premium:'+back,'Zurück'],[prefix+'ask:'+row.id,'Löschen']],
     '<div class="pcap-media">'+(video?'<video playsinline muted preload="metadata"></video>':'<img alt="Spielbild">')+'</div>'+
     '<span role="status"></span>',back);
   const player=root.querySelector('video,img');
   const error=()=>{root.querySelector('[role=status]').textContent='Diese Aufnahme kann nicht angezeigt werden.'};
   player.onerror=error;
   if(video){view.video=player;view.clip=row;view.page=page;player.muted=true}
   player.src=url(row.data);
 }
 async function action(cmd){
   if(cmd==='open'&&!premium.active())return help();
   const [op,n]=cmd.split(':'),id=Number(n||0);
   if(op==='feature'){
     const row=view?.clip;
     if(!row||row.id!==id||!view.root.isConnected||modal.hidden||!eligible(row.game)||!canPreview())return;
     const use=!pinned(row),next=pins().filter(x=>x.game!==row.game);
     if(use)next.unshift({game:row.game,id,time:row.time});
     write(previewKey(),next.slice(0,limit));
     if(pinned(row)!==use)return show('Die Vorschau konnte nicht gespeichert werden.');
     detail(row,view.page);
     return premium.focus(prefix+'feature:'+id);
   }
   if(['play','pause','stop'].includes(op)){
     const player=view?.video;
     if(!player?.isConnected)return;
     if(op==='play')return player.play().catch(e=>{if(e.name!=='AbortError')player.onerror()});
     player.pause();if(op==='stop')player.currentTime=0;
     return;
   }
   if(!Number.isSafeInteger(id)||id<0||!['open','list','view','ask','erase'].includes(op))return;
   if(op==='erase'&&(view?.erase!==id||modal.hidden||!view.root.isConnected))return;
   const loading=scene('Galerie','Lokale Aufnahmen werden geladen …',[home]);
   const valid=()=>view?.root===loading&&loading.isConnected&&!modal.hidden;
   try{
     if(op==='erase'){
       await access('remove',id);
       const kept=pins().filter(x=>x.id!==id);
       if(kept.length!==pins().length)write(previewKey(),kept);
     }
     const rows=await access();
     if(!valid())return;
     if(op==='list'||op==='open')return list(rows,id);
     const index=rows.findIndex(r=>r.id===id);
     if(index===-1)return list(rows,0);
     if(op==='view')return detail(rows[index],Math.floor(index/perPage));
     if(op==='ask'){
       const back='capture:view:'+id;
       scene('Aufnahme löschen?',title(rows[index].name)+' · Diese Datei geht für alle an der Konsole endgültig verloren.',
         [['premium:'+back,'Abbrechen'],[prefix+'erase:'+id,'Endgültig löschen']],'',back);
       view.erase=id;
     }
   }catch{
     if(valid())scene('Galerie','Die lokalen Aufnahmen sind derzeit nicht verfügbar.',[home]);
   }
 }
 return {action,attach,preview};
})();
window.ZCapture={attach:premiumCapture.attach,preview:premiumCapture.preview};
