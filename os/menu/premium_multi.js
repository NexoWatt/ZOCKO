// Only the storage namespace changes. Never migrate, clear or copy an existing
// slot on a profile switch. Slot zero is always the original shared bank.
const premiumMulti=(()=>{
 const home=['premium:home','Zurück'], prefix='premium:multi:';
 const separate=i=>i>0&&i<=4&&read('player.'+i+'.savesSeparate',false)===true;
 function owner(){
   const i=window.zockoFamily?.locked()?premiumFamily.slot():premiumSlot;
   return (premium.active()||window.zockoFamily?.locked())&&separate(i)?i:0;
 }
 function scope(id,i=owner()){return i?'player:'+i+':'+id:id}
 function title(){return owner()?'Persönlich · '+premiumProfiles.name(owner()):'Gemeinsam'}
 window.zockoSaveOwner=scope;
 function open(focus){
   const licensed=premium.active();
   const tiles=[1,2,3,4].map(i=>{
     const status=licensed&&separate(i)?'Eigene Spielstände':'Gemeinsam';
     const content='<b>'+esc(licensed?premiumProfiles.name(i):'Spieler '+i)+'</b><span>'+status+'</span>';
     return licensed?btn(prefix+'pick:'+i,content,'plain'):'<span class="zp-slot">'+content+'</span>';
   }).join('');
   premium.panel('Multi-Save'+(licensed?'':' · Vorschau'),
     'Wähle für jedes Profil eigene Speicherplätze im integrierten Spieler. Aktueller und vorheriger Stand, fünf Zusatzplätze und Backup-Verlauf bleiben dann getrennt.',
     licensed?[home,['premium:profiles','Profil wechseln']]:[home],
     '<div class="zp-list zf-profiles">'+tiles+'</div><p>Bestehende Stände bleiben erhalten. Die gemeinsame Ablage ist jederzeit wieder wählbar. Externe Spiele und PC-Konten verwalten ihre Spielstände selbst.</p>');
   if(focus)premium.focus(prefix+'pick:'+focus);
 }
 let pending;
 function action(cmd){
   const [,op,value]=cmd.split(':'),i=Number(value);
   if(!op||!premium.active())return open();
   if(!Number.isInteger(i)||i<1||i>4)return;
   if(osSessions.playing()||Retro.active||window.jetInput)return show('Bitte zuerst alle Spiele beenden.');
   if(op==='pick'){
     const before=separate(i);
     const form=premium.panel(premiumProfiles.name(i)+' · Speicher wählen',before?
       'Möchtest du wieder die gemeinsamen Speicherplätze nutzen? Die persönlichen Stände bleiben auf diesem Gerät.':
       'Der erste Wechsel öffnet leere persönliche Plätze. Bisherige gemeinsame Stände bleiben erhalten. Richte automatische Backups im persönlichen Bereich separat ein.',
       [['premium:multi','Abbrechen'],[prefix+'set:'+i,before?'Gemeinsam nutzen':'Eigene Plätze nutzen']],'','multi');
     pending={form,i,before};
   }
   if(op==='set'&&pending?.form.isConnected&&pending.i===i&&pending.before===separate(i)){
     write('player.'+i+'.savesSeparate',!pending.before);
     if(separate(i)===pending.before)return show('Speicherwahl konnte nicht geändert werden.');
     pending=null;
     premiumQuick.refresh();
     if(tab===0)render(true);
     open(i);
   }
 }
 return {owner,scope,title,action};
})();
