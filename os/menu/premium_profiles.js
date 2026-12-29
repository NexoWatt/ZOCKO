// Presentation profiles only. Library, OS accounts and save data remain on the device.
const premiumProfiles=(()=>{
 const defaults=['Gemeinsam','Spieler 1','Spieler 2','Spieler 3','Spieler 4'];
 const icons=['home','pad','proton','star','heart'];
 const fallback=['Gemeinsam','Lina','Timo','Alex','Mika'];
 const home=['premium:home','Zurück'];
 const valid=i=>Number.isInteger(i)&&i>=0&&i<defaults.length;
 const local=(i,key)=>'zocko.player.'+i+'.'+key;
 const profileFields=['name','favorites','recent','playedAt','premiumLayout','tvPicture','remotePro','padPro',
   'achievements','resumeOn','savesSeparate','race','smartLinks','partyRules','memos','timeline','passGames'];
 const name=i=>{
   const value=i?read('player.'+i+'.name',''):'';
   return typeof value==='string'&&value.trim()?value.trim().slice(0,14):defaults[i];
 };
 const badge=()=>premium.active()?btn('premium:profiles',ico(icons[premiumSlot])+esc(name(premiumSlot))+' '+ico('arrow'),'zp-badge'):'';
 function saved(){
   const i=read('premiumPlayer',0);
   return valid(i)?i:0;
 }
 function load(i){
   if(!valid(i))return;
   premiumSlot=i;
   const safe=key=>{
     const entries=read(key,[]);
     return Array.isArray(entries)?entries.filter(x=>typeof x==='string'):[];
   };
   fav=safe('favorites');
   recent=safe('recent');
   osStreams.loadHistory();
 }
 function hasData(){
   try{
     return defaults.slice(1).some((_,i)=>profileFields.some(key=>
       localStorage.getItem(local(i+1,key))!==null)||['enabled','days'].some(key=>
       localStorage.getItem('zocko.diary.'+key+'.v1.'+(i+1))!==null));
   }catch{return false}
 }
 function open(){
   const owned=premium.active();
   const tiles=defaults.map((_,i)=>{
     const selected=owned&&premiumSlot===i;
     const content='<b>'+ico(icons[i])+'</b><strong>'+esc(owned?name(i):fallback[i])+'</strong><span>'+
     (owned&&premiumFamily.configured(i)?'Kinderansicht':selected?'Aktiv':i===0?'Standard':'Profil '+i)+'</span>';
     return owned?btn('premium:profiles:pick:'+i,content,'zp-user'):'<div class="zp-user">'+content+'</div>';
   }).join('');
   const options=[home];
   if(!owned&&hasData())options.push(['premium:profiles:erase','Zusatzprofile löschen']);
   premium.panel(owned?'Wer spielt?':'Spielerprofile · Vorschau',
     'Vier persönliche Startseiten und ein gemeinsames Profil. Jeder hat eigene Favoriten, zuletzt gespielte Titel, Designs, Schnellstarts und ein optionales Spieltagebuch.',
     options,'<div class="zp-users">'+tiles+'</div><p>Eigene Spielstände unter Multi-Save einrichten. Family-Profile öffnen die Kinderansicht. PC-Konten und Cloud-Daten bleiben gemeinsam.</p>');
   if(owned)premium.focus('premium:profiles:pick:'+premiumSlot);
 }
 function chooseSlot(i){
   const same=i===premiumSlot,options=[['premium:profiles','Zurück']];
   if(!same)options.push(['premium:profiles:use:'+i,'Profil wechseln']);
   if(i)options.push(['premium:profiles:edit:'+i,'Name ändern'],['premium:profiles:ask:'+i,'Profil zurücksetzen']);
   if(same)options.push(['premium:home','Zu Premium']);
   premium.panel(name(i),same?'Dieses Profil ist aktiv.':'Das Profil bleibt bis zum nächsten Wechsel ausgewählt.',
     options,'','profiles');
   if(!same)premium.focus('premium:profiles:use:'+i);
 }
 function edit(i){
   const chars='QWERTZUIOPASDFGHJKLÖYXCVBNMÜÄß1234567890';
   const field='<div class="zp-name" aria-live="polite"></div><div class="zp-keys">'+
    [...chars].map((c,j)=>btn('premium:profiles:letter:'+j,c,'plain')).join('')+'</div>';
   const panel=premium.panel('Name für Profil '+i,'Bis zu 14 Zeichen. Wähle die Buchstaben mit dem Controller.',
     [['premium:profiles:pick:'+i,'Abbrechen'],['premium:profiles:space','Leertaste'],['premium:profiles:remove','Löschen'],['premium:profiles:save','Speichern']],field,'profiles:pick:'+i);
   const nameBox=panel.querySelector('.zp-name');
   let value='';
   function update(){
     nameBox.textContent=value||'Neuer Name …';
   }
   update();
   editor=cmd=>{
     if(!panel.isConnected||!premium.active())return;
     const [,op,index]=cmd.split(':');
     if(op==='remove')value=value.slice(0,-1);
     if(op==='space'&&value.length&&value.length<14&&!value.endsWith(' '))value+=' ';
     if(op==='letter'&&chars[Number(index)]&&value.length<14){
       const c=chars[Number(index)];
       value+=!value||value.endsWith(' ')?c:c.toLowerCase();
     }
     if(op==='save'){
       const v=value.trim();
       if(!v)return show('Bitte zuerst einen Namen wählen.');
       write('player.'+i+'.name',v);
       if(name(i)!==v)return show('Der Name konnte nicht gespeichert werden.');
       if(i===premiumSlot&&tab===0)render(true);
       return open();
     }
     update();
   };
 }
 let editor;
 function erase(slots){
   if(slots.some(premiumFamily.configured))return show('Bitte zuerst die Kinderansicht in Family entfernen.');
   if(slots.includes(premiumSlot))return show('Wechsle vor dem Löschen zum gemeinsamen Profil.');
   try{
     for(const i of slots){
       for(const key of profileFields)localStorage.removeItem(local(i,key));
       // Do not let a replacement player inherit an automatic destination.
       for(const key of Object.keys(localStorage)){
         if(key.startsWith('zocko.backup.v1.')&&key.split('.')[4]?.startsWith('player:'+i+':'))localStorage.removeItem(key);
       }
       for(const key of ['enabled','days'])localStorage.removeItem('zocko.diary.'+key+'.v1.'+i);
     }
     if(slots.includes(saved()))localStorage.removeItem('zocko.premiumPlayer');
   }catch{return show('Das Profil konnte nicht vollständig gelöscht werden.')}
   open();
   show('Profildaten zurückgesetzt. Spielstände bleiben erhalten.');
 }
 function action(key){
   const [,op,index]=key.split(':'), i=Number(index);
   if(!op)return open();
   if(!premium.active()){
     if(op==='erase'&&hasData())return premium.panel('Alle vier Zusatzprofile löschen?',
       'Einstellungen, Verläufe, Erfolge, Notizen, Geisterspuren und Verknüpfungen der Zusatzprofile werden entfernt. Das gemeinsame Profil bleibt erhalten.',
       [['premium:profiles','Abbrechen'],['premium:profiles:erase-all','Alle vier löschen']],'','profiles');
     if(op==='erase-all'&&modal.querySelector('[data-action="premium:profiles:erase-all"]'))return erase([1,2,3,4]);
     return;
   }
   if(['letter','save','space','remove'].includes(op))return editor?.(key);
   if(!valid(i))return;
   if(op==='pick'&&premiumFamily.configured(i))return premiumFamily.offer(i);
   if(op==='pick')return chooseSlot(i);
   if(premiumFamily.configured(i))return;
   if(op==='use'){
     if(osSessions.playing())return show('Beende vor dem Profilwechsel das laufende Spiel.');
     write('premiumPlayer',i);
     if(saved()!==i)return show('Das Profil konnte nicht gespeichert werden.');
     premium.switchPlayer(i);
     close();changePage(0);show('Aktiv · '+name(i));
     return;
   }
   if(!i)return;
   if(op==='edit')return edit(i);
   if(op==='ask'){
     if(i===premiumSlot)return show('Bitte wechsle zuerst zum gemeinsamen Profil.');
     return premium.panel(name(i)+' zurücksetzen?','Löscht Einstellungen, Verlauf, Erfolge, Notizen, Geisterspuren und Verknüpfungen dieses Profils. Persönliche Speicherstände bleiben erhalten und sind über Multi-Save erneut wählbar.',
       [['premium:profiles:pick:'+i,'Abbrechen'],['premium:profiles:clear:'+i,'Zurücksetzen']],'','profiles:pick:'+i);
   }
   if(op==='clear'&&modal.querySelector('[data-action="premium:profiles:clear:'+i+'"]'))erase([i]);
 }
 return {action,badge,saved,load,name};
})();
