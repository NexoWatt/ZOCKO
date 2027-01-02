// Indexed by profile, Multi-Save bank, game, system, sequence and local time.
// Read only the small keys for menus. Opening a point never writes a live slot.
const premiumTimeline=(()=>{
 const tag='zocko-timeline-v1',limit=6,home=['premium:home','Zurück'];
 const preference=slot=>'player.'+slot+'.timeline';
 const enabled=()=>read(preference(premiumSlot),false)===true;
 const bank=()=>[tag,premiumSlot,premiumMulti.owner()];
 const allowed=()=>premium.active()&&!premiumFamily.locked();
 const same=k=>allowed()&&k[1]===premiumSlot&&k[2]===premiumMulti.owner();
 const ready=()=>!Retro.active&&!window.jetInput&&!osSessions.playing();
 const live=(k,form)=>same(k)&&form.isConnected&&form===modal.firstChild&&!modal.hidden;
 const range=k=>IDBKeyRange.bound(k,[...k,[]],true,true);
 const stamp=k=>new Date(k[6]).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'medium'});
 const option=(cmd,label)=>['premium:timeline:'+cmd,label];
 const check=value=>{if(!value)throw Error('Zeitpunkt nicht verfügbar')};
 let queue=Promise.resolve(),view;
 function valid(k){
   return Array.isArray(k)&&k.length===7&&premiumSaves.supports({id:k[3],system:k[4]})&&
     Number.isSafeInteger(k[5])&&k[5]>0&&Number.isSafeInteger(k[6])&&k[6]>0&&k[6]<8640000000000000;
 }
 // One transaction adds the new point and retires the oldest. A quota error
 // rolls back both operations, and no free/manual save keys are ever touched.
 async function access(k,guard,edit){
   const db=await Retro.premiumDB();
   check(guard());
   return new Promise((resolve,reject)=>{
     const tx=db.transaction('states',edit?'readwrite':'readonly');
     const store=tx.objectStore('states');
     const request=k.length===7?store.get(k):store.getAllKeys(range(k));
     tx.oncomplete=()=>resolve(request.result);
     tx.onabort=()=>reject(tx.error||Error());
     if(edit)request.onsuccess=()=>{
       try{check(guard());edit(store,request.result)}catch{tx.abort()}
     };
   });
 }
 function capture(item,saved,bytes){
   if(!allowed()||!enabled()||!premiumSaves.supports(item))return;
   const k=[...bank(),item.id,item.system],date=Date.now();
   const guard=()=>same(k)&&enabled();
   const failed=()=>{if(same(k))show('Time Machine konnte keine Kopie anlegen. Der manuelle Stand ist gespeichert.')};
   let state;
   try{state=structuredClone(saved)}catch{return failed()}
   queue=queue.then(async()=>{
     if(!guard())return;
     const file=await Retro.premiumFile(bytes||await Retro.unpack(item),item.system,state);
     await access(k,guard,(store,keys)=>{
       check(keys.length<=limit&&keys.every(valid));
       const next=[...k,(keys.at(-1)?.[5]||0)+1,date];
       check(valid(next));
       store.add({key:JSON.stringify(next),file},next);
       if(keys.length===limit)store.delete(keys[0]);
     });
   }).catch(failed);
 }
 window.zockoTimeline=capture;
 function wait(k,back){
   view=null;
   return premium.panel('Time Machine','Öffne lokale Zeitpunkte …',[['premium:'+back,'Abbrechen']],'',back);
 }
 function name(group){
   const a=get(group[0][3]);
   return (a?String(a.name).slice(0,40):'Spiel erneut importieren')+' · '+group[0][4].toUpperCase();
 }
 async function overview(n=0){
   const hint='Nach dem Einschalten legt GALAXIO bei Pause → Speichern im internen Spieler einen Zeitpunkt an. Pro Spiel bleiben die letzten sechs Einträge. Das Ausschalten erhält die Kopien.';
   if(!allowed())return premium.panel('Time Machine · Vorschau',hint,[home]);
   const k=bank(),form=wait(k,'home');
   try{
     await queue;
     const keys=await access(k,()=>live(k,form));
     if(!live(k,form))return;
     const grouped=new Map();
     for(const row of keys){
       if(!valid(row))continue;
       const id=row[3]+'/'+row[4];
       if(!grouped.has(id))grouped.set(id,[]);
       grouped.get(id).unshift(row);
     }
     const groups=[...grouped.values()].sort((a,b)=>b[0][6]-a[0][6]);
     const pages=Math.max(1,Math.ceil(groups.length/6)),page=Math.min(n,pages-1);
     const on=enabled();
     const actions=[home,option(on?'off':'on',on?'Ausschalten':'Einschalten')];
     if(page>0)actions.push(option('page:'+(page-1),'Vorige'));
     if(page+1<pages)actions.push(option('page:'+(page+1),'Weitere'));
     const buttons=groups.slice(page*6,page*6+6).map((g,j)=>
       btn('premium:timeline:game:'+(page*6+j),esc(name(g))+' · '+g.length+' / '+limit,'plain')).join('');
     const details=esc(premiumProfiles.name(k[1])+' · '+premiumMulti.title())+
       (buttons?' · Seite '+(page+1)+' / '+pages:' · Noch keine Zeitpunkte')+
       (keys.some(v=>!valid(v))?' · Beschädigte Einträge übersprungen':'');
     const screen=premium.panel('Time Machine · '+(on?'An':'Aus'),hint,actions,
       '<p>'+details+'</p>'+(buttons?'<div class="zp-list">'+buttons+'</div>':'')+
       '<p>Für Lichtspur und weitere unterstützte Module. Die Kopien liegen auf diesem Gerät. Sie bleiben beim Wechsel der Ablage getrennt.</p>');
     view={k,form:screen,groups,page};
     if(!buttons)premium.focus('premium:timeline:'+(on?'off':'on'));
   }catch{
     if(live(k,form))premium.panel('Time Machine','Zeitpunkte nicht lesbar. Bitte prüfe den lokalen Speicher.',[home]);
   }
 }
 function history(index,message=''){
   const {groups,page}=view,group=groups[index];
   if(!group)return;
   const game=get(group[0][3]),present=premiumSaves.supports(game)&&game.system===group[0][4];
   const rows=group.map((row,j)=>{
     const title='Nr. '+row[5]+' · '+esc(stamp(row));
     return present?btn('premium:timeline:play:'+j,title,'plain'):'<span class="zp-slot">'+title+'</span>';
   }).join('');
   const label=present?'Wähle einen Zeitpunkt. Dein aktueller Stand bleibt erhalten, bis du im Spiel erneut speicherst. Dann beginnt von hier ein neuer Verlauf.':
      'Importiere dasselbe Spiel erneut, um diese Zeitpunkte zu starten.';
   view.index=index;
   view.form=premium.panel(name(group),message||label,
     [option('page:'+page,'Zurück'),option('erase','Zeitpunkte löschen')],
     '<div class="zp-list">'+rows+'</div>','timeline:page:'+page);
 }
 async function play(j){
   const {groups,index}=view,k=groups[index][j];
   if(!k)return;
   const game=get(k[3]);
   if(!premiumSaves.supports(game)||game.system!==k[4])return history(index);
   const form=wait(k,'timeline');
   try{
     const entry=await access(k,()=>live(k,form)&&ready());
     check(entry?.key===JSON.stringify(k)&&typeof entry.file==='string'&&entry.file.length<=2*1024*1024);
     const state=await Retro.premiumImport(new File([entry.file],'time.zsave'),await Retro.unpack(game),game.system);
     if(live(k,form)&&ready())await startCart(game,{state,form});
   }catch{
     if(live(k,form))premium.panel('Zeitpunkt nicht geladen',
       'Das Spiel oder die Kopie ist beschädigt oder fehlt. Dein manueller Spielstand bleibt unverändert.',
       [['premium:timeline','Zur Übersicht']],'','timeline');
   }
 }
 async function clear(){
   const {groups,index,page}=view,group=groups[index],k=group[0].slice(0,5);
   const form=wait(k,'timeline');
   try{
     await access(k,()=>live(k,form)&&ready(),(store,keys)=>{
       // Do not remove any snapshots added since the confirmation dialog.
       check(JSON.stringify(keys.reverse())===JSON.stringify(group));
       for(const row of keys)store.delete(row);
     });
     if(live(k,form))await overview(page);
   }catch{
     if(live(k,form))premium.panel('Keine Änderung','Bitte lade den Verlauf erneut.',
       [['premium:timeline','Zur Übersicht']],'','timeline');
   }
 }
 function action(cmd){
   const [,op,value]=cmd.split(':');
   if(!op||!allowed())return overview();
   if(!view||!live(view.k,view.form))return;
   const current=view.form;
   if(current.dataset.zpBack!==cmd&&![...current.querySelectorAll('button')].some(b=>b.dataset.action==='premium:'+cmd))return;
   if(op==='page')return overview(Number(value));
   if(!ready())return show('Bitte zuerst alle laufenden und pausierten Spiele beenden.');
   if(op==='on'||op==='off'){
     write(preference(premiumSlot),op==='on');
     if(enabled()!==(op==='on'))return show('Die Einstellung konnte nicht gespeichert werden.');
     return overview(view.page);
   }
   if(op==='game')return history(Number(value));
   if(op==='play')return play(Number(value));
   if(op==='erase'){
     const group=view.groups[view.index];
     view.form=premium.panel('Zeitpunkte löschen?',name(group)+' · Entfernt '+group.length+
       ' Einträge dieser Ablage. Die manuellen Spielstände und die anderen Sicherungen bleiben erhalten.',
       [option('game:'+view.index,'Abbrechen'),option('clear','Löschen')],'','timeline:game:'+view.index);
   }
   if(op==='clear')return clear();
 }
 return {action};
})();
