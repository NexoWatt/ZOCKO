// Presentation profiles only. Library, OS accounts and save data remain on the device.
const premiumProfiles=(()=>{
 const defaults=['Gemeinsam','Spieler 1','Spieler 2','Spieler 3','Spieler 4'];
 const icons=['home','pad','proton','star','heart'];
 const fallback=['Gemeinsam','Lina','Timo','Alex','Mika'];
 const home=['premium:home','Zurück'];
 const valid=i=>Number.isInteger(i)&&i>=0&&i<defaults.length;
 const local=(i,key)=>'zocko.player.'+i+'.'+key;
 const profileFields=['name','avatar','preview','favorites','recent','playedAt','premiumLayout','tvPicture','remotePro','padPro',
   'achievements','resumeOn','savesSeparate','race','smartLinks','partyRules','memos','timeline','passGames'];
 const name=i=>{
   const value=i?read('player.'+i+'.name',''):'';
   return typeof value==='string'&&value.trim()?value.trim().slice(0,14):defaults[i];
 };
 // Eight local, hand-drawn silhouettes. No images, identifiers or names leave the console.
 const portraits=[
   ['Roboter','#77f9fb','M22 13h8V9h-3V6h-6v3h-3v4h4ZM9 15h30v23H9ZM6 20h3v11H6Zm33 0h3v11h-3Z'],
   ['Fuchs','#ffc88f','M6 8l13 8h10l13-8-3 15 3 6-18 12L6 29l3-6Z'],
   ['Krake','#ed9cfc','M8 29C8 3 40 3 40 29l3 7-6 2-4-5-3 7-6-4-6 4-3-7-4 5-6-2Z'],
   ['Bär','#ffcb50','M9 21a7 7 0 1 1 9-9q6-2 12 0a7 7 0 1 1 9 9c10 24-40 24-30 0Z'],
   ['Frosch','#bbfa67','M8 23C4 10 18 5 23 14h2C30 5 44 10 40 23q11 17-16 17T8 23Z'],
   ['Hase','#ffe4f9','M14 18Q8 4 15 4q6 0 7 12h4Q27 4 33 4q7 0 1 14c17 28-37 28-20 0Z'],
   ['Katze','#99bcff','M8 8l11 8h10l11-8v22c0 12-32 12-32 0Z'],
   ['Geist','#f5efff','M9 40V24C9 4 39 4 39 24v16l-7-5-8 5-8-5Z']
 ];
 const avatarId=i=>{
   const n=read('player.'+i+'.avatar',i);
   return Number.isInteger(n)&&n>=0&&n<portraits.length?n:i;
 };
 function portrait(n){
   const [,color,path]=portraits[n];
   return '<svg class="zp-face" aria-hidden="true" viewBox="0 0 48 48" style="color:'+color+'">'+
     '<circle cx="24" cy="24" r="24" fill="currentColor" opacity=".19"/><path fill="currentColor" d="'+path+'"/>'+
     '<g fill="#132443"><ellipse cx="17" cy="24" rx="2.3" ry="3"/><ellipse cx="31" cy="24" rx="2.3" ry="3"/>'+
     '<path d="M21 30q3 4 6 0" stroke="#132443" fill="none" stroke-width="2" stroke-linecap="round"/></g></svg>';
 }
 const badge=()=>premium.active()?btn('premium:profiles',portrait(avatarId(premiumSlot))+esc(name(premiumSlot))+' '+ico('arrow'),'zp-badge'):
   btn('premium:profiles:avatar:0',portrait(avatarId(0))+'Mein Avatar','zp-guest');
 function picker(i){
   const path='premium:profiles:portrait:'+i+':',back=premium.active()?'profiles:pick:'+i:'';
   const cards=portraits.map(([label],n)=>btn(path+n,portrait(n)+label,'plain')).join('');
   premium.panel('Avatar wählen','Nur auf dieser Konsole · '+name(i),
     [[back?'premium:'+back:'dismiss','Zurück']],'<div class="zp-avatar-picker">'+cards+'</div>',back);
   premium.focus(path+avatarId(i));
 }
 function saved(){
   const i=read('premiumPlayer',0);
   return valid(i)?i:0;
 }
 function load(i){
   if(!valid(i))return;
   premiumSlot=i;
   fav=readLibraryIds('favorites');
   recent=readLibraryIds('recent');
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
     const content='<b>'+(owned?portrait(avatarId(i)):ico(icons[i]))+'</b><strong>'+esc(owned?name(i):fallback[i])+'</strong><span>'+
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
   options.push(['premium:profiles:avatar:'+i,'Avatar wählen']);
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
   if(op==='avatar'||op==='portrait'){
     if(!valid(i)||premiumFamily.locked()||i&&(!premium.active()||premiumFamily.configured(i)))return;
     if(op==='avatar')return picker(i);
     const n=Number(key.split(':')[3]);
     if(!Number.isInteger(n)||n<0||n>=portraits.length||modal.hidden||
        !modal.querySelector('.zp-avatar-picker [data-action="premium:profiles:portrait:'+i+':'+n+'"]'))return;
     write('player.'+i+'.avatar',n);
     if(avatarId(i)!==n)return show('Der Avatar konnte nicht gespeichert werden.');
     if(i===premiumSlot&&tab===0)render(true);
     if(premium.active())return chooseSlot(i);
     return close();
   }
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
