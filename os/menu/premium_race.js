// Kurvenwind sprint challenges. Only an explicit start from one of these two
// screens records a run. A code is a friendly time target, not proof of a run.
const premiumRace=(()=>{
 const home=['premium:home','Zurück'],courses=()=>window.ZKurvenwind.courses;
 const allowed=()=>premium.active()&&!premiumFamily.locked();
 const key=slot=>'player.'+slot+'.race';
 const validTrack=i=>Number.isInteger(i)&&i>=0&&i<courses().length;
 const maxTicks=35999,stride=4;
 const validTime=(i,n)=>validTrack(i)&&Number.isInteger(n)&&n>=Math.ceil(courses()[i].length/5.25)&&n<=maxTicks;
 const time=ticks=>(Math.floor(ticks*100/60)/100).toFixed(2);
 const label=i=>courses()[i].name[0]+courses()[i].name.slice(1).toLowerCase();
 // The digit detects single mistypes. The other six digits contain the track
 // and simulation steps only. No account, player name, save or game data.
 function code(i,ticks){
   const text=String(i+1)+String(ticks).padStart(5,'0');
   return text+[...text].reduce((n,c,j)=>n+Number(c)*(j%2?3:1),0)%10;
 }
 function decode(digits){
   if(!/^[1-3][0-9]{6}$/.test(digits))return;
   const index=Number(digits[0])-1,target=Number(digits.slice(1,6));
   if(validTime(index,target)&&code(index,target)===digits)return {index,target};
 }
 // A sample packs lateral position and distance in course coordinates.
 // Verify stored paths and bound work even on damaged storage.
 function trace(i,lap){
   if(!validTime(i,lap?.ticks)||!Array.isArray(lap.path)||
      lap.path.length!==1+Math.ceil(lap.ticks/stride)||lap.path[0]!==192)return null;
   let last=0;
   for(const v of lap.path){
     const x=v%512,d=Math.floor(v/512);
     if(!Number.isSafeInteger(v)||x<16||x>368||d<last||d-last>stride*5.25+1)return null;
     last=d;
   }
   return last===courses()[i].length?{ticks:lap.ticks,path:lap.path}:null;
 }
 function records(slot){
   const data=read(key(slot),{});
   return {shared:data.shared===true,challenge:courses().map((_,i)=>validTime(i,data.challenge?.[i])?data.challenge[i]:null),
     ghost:courses().map((_,i)=>trace(i,data.ghost?.[i]))};
 }
 function shared(slot){
   if(!allowed()||slot===premiumSlot||![0,1,2,3,4].includes(slot)||
      premiumFamily.configured(slot)||premiumFamily.configured(premiumSlot))return;
   const data=records(slot);
   if(data.shared&&data.ghost.some(Boolean))return data.ghost;
 }
 function save(slot,data){
   write(key(slot),data);
   return JSON.stringify(read(key(slot),null))===JSON.stringify(data);
 }
 function sprint({mode,index,target,slot,rival}){
   const active=()=>slot===premiumSlot&&allowed();
   if(!active()||!validTrack(index)||!['challenge','ghost'].includes(mode))return;
   const ghost=mode==='ghost';
   const data=records(slot);
   let path,opponent,goal,message;
   function reset(){
     path=[192];message='';
     opponent=ghost?(rival===undefined?data.ghost[index]:shared(rival)?.[index]):null;
     goal=opponent?.ticks||target;
   }
   function step(ticks,x,d,finished){
     if(!active())return;
     if(ticks>maxTicks){
       message='UEBER 10 MIN  KEIN EINTRAG';
       return;
     }
     if(ghost&&(ticks%stride===0||finished))path.push(Math.round(d)*512+Math.round(x));
     if(!finished||!validTime(index,ticks))return;
     // A friend's faster or slower target must never change which of our
     // runs counts as a personal best. Only the active profile is written.
     const prior=ghost?data.ghost[index]?.ticks:data.challenge[index];
     const faster=!prior||ticks<prior;
     if(faster){
       const entry=ghost?trace(index,{ticks,path}):ticks;
       if(!entry)return;
       const next={...data,[mode]:[...data[mode]]};
       next[mode][index]=entry;
       if(!save(slot,next)){
         message='SPEICHER VOLL';
         return;
       }
       data[mode][index]=entry;
     }
     message=ghost?(faster?'NEUE GEISTERSPUR':'EIGENE BESTZEIT '+time(prior)+' S'):'DEIN CODE  '+code(index,ticks);
   }
   function status(ticks,state){
     if(!active())return 'KURVENWIND';
     if(!goal)return ghost?'GEISTERSPUR AUFNEHMEN':'CHALLENGE  ZEIT FAHREN';
     if(state==='finish'){
       if(ticks===goal)return 'GLEICHSTAND';
       return (ticks<goal?'GESCHLAGEN  -':'RUECKSTAND  +')+time(Math.abs(ticks-goal))+' S';
     }
     return (ghost?'GEIST  ':'ZIEL  ')+time(goal)+' S';
   }
   function paint(ctx,rect,d,cy,ticks){
     if(!opponent||ticks<=0||ticks>opponent.ticks||!active())return;
     const n=Math.floor((ticks-1)/stride),a=opponent.path[n],b=opponent.path[n+1];
     const phase=(ticks-n*stride)/Math.min(stride,opponent.ticks-n*stride);
     const x=a%512+(b%512-a%512)*phase;
     const y=cy+d-Math.floor(a/512)*(1-phase)-Math.floor(b/512)*phase;
     if(y<0||y>240)return;
     // Draw behind the actual car. The ghost never affects physics or gates.
     ctx.save();
     ctx.translate(Math.round(x),Math.round(y));ctx.rotate((b%512-a%512)*.03);
     ctx.globalAlpha=.72;
     rect(-11,-13,22,27,'#0b5379');rect(-9,-16,18,33,'#52f5ff');
     rect(-7,-8,14,18,'#0b5379');rect(-5,-6,10,5,'#cfffff');
     rect(-2,-16,4,32,'#ecffff');
     for(const side of [-1,1]){
       rect(side*12-2,-10,4,8,'#52f5ff');rect(side*12-2,6,4,8,'#52f5ff');
     }
     ctx.restore();
   }
   return {index,reset,step,status,paint,result:()=>active()?message:''};
 }
 window.zockoRace=sprint;
 let view,owner,digits='',match;
 function panel(...args){
   owner=premiumSlot;
   view=premium.panel(...args);
 }
 function overview(mode){
   const ghost=mode==='ghost',title=ghost?'Ghost':'Challenge Creator';
   const hint=ghost?'Fahre in Kurvenwind gegen deine Bestzeit oder einen freigegebenen Geist von dieser Konsole. Die schnellste Fahrt erscheint in Türkis.':
     'Fahre eine Strecke in Kurvenwind und gib den siebenstelligen Zielzeit-Code weiter. Freunde können ihn offline eingeben und deine Zeit schlagen.';
   digits='';match=null;
   if(!allowed())return panel(title+' · Vorschau',hint,[home]);
   const data=records(premiumSlot),rows=data[mode],prefix='premium:'+mode+':';
   const cards=courses().map((_,i)=>{
     const entry=rows[i];
     const info=ghost?(entry?'Geist · '+time(entry.ticks)+' s':'Spur aufnehmen'):
       (entry?time(entry)+' s · Code '+code(i,entry):'Zeit fahren');
     return btn(prefix+'start:'+i,'<strong>'+esc(label(i))+'</strong><br>'+info,'plain');
   }).join('');
   const options=[home];
   const friends=ghost?[0,1,2,3,4].filter(i=>shared(i)).map(i=>
     btn(prefix+'friend:'+i,esc('Gegen '+premiumProfiles.name(i)),'plain')).join(''):'';
   if(ghost&&rows.some(Boolean)&&!premiumFamily.configured(premiumSlot)){
     options.push(data.shared?[prefix+'revoke','Freigabe beenden']:[prefix+'share','Spuren freigeben']);
   }
   if(rows.some(Boolean))options.push([prefix+'erase',ghost?'Spuren löschen':'Zeiten löschen']);
   const extra=ghost?'Gespeichert werden Zeit und Fahrspur der jeweils besten Fahrt.':'Der Code enthält Strecke und Zeit. Er ist ein freiwilliges Ziel ohne Ranglistenprüfung.';
   panel(title+' · '+premiumProfiles.name(premiumSlot),hint,options,
     '<div class="zp-list">'+cards+(ghost?friends:btn(prefix+'enter','Code eingeben','main'))+'</div>'+
     '<p>'+extra+' Nur Starts über dieses Menü zählen. Pro Strecke bis zu zehn Minuten. Die Rekorde bleiben in deinem Profil.</p>');
 }
 function opponent(slot){
   const laps=shared(slot);
   if(!laps)return overview('ghost');
   const cards=laps.map((lap,i)=>lap?btn('premium:ghost:versus:'+slot+':'+i,
     esc(label(i)+' · '+time(lap.ticks)+' s'),'plain'):'').join('');
   panel('Gegen '+premiumProfiles.name(slot),'Deine Bestzeit bleibt getrennt. Wähle eine freigegebene Strecke.',
     [['premium:ghost','Zurück']],'<div class="zp-list">'+cards+'</div>','ghost');
 }
 function entry(){
   digits='';match=null;
   const buttons=[...'1234567890'].map(v=>btn('premium:challenge:digit:'+v,v,'plain')).join('');
   panel('Challenge-Code','Wähle die sieben Ziffern mit dem Steuerkreuz und A.',
     [['premium:challenge','Zurück'],['premium:challenge:del','Letzte löschen'],['premium:challenge:check','Code prüfen']],
     '<div class="zp-name" aria-live="polite">– – – – – – –</div><div class="zp-keys">'+buttons+'</div>','challenge');
 }
 function check(){
   match=decode(digits);
   if(!match)return show('Prüfe die sieben Ziffern und die Reihenfolge.');
   const best=records(owner).challenge[match.index];
   panel(label(match.index)+' · '+time(match.target)+' s',
     'Schlage die Zielzeit aus Code '+digits+'. '+(best?'Deine Bestzeit liegt bei '+time(best)+' s.':'Deine erste Zielzeit wird lokal gespeichert.'),
     [['premium:challenge:accept','Herausforderung starten'],['premium:challenge:enter','Ändern']],'','challenge');
 }
 function launch(mode,index,target,rival){
   if(!validTrack(index))return;
   if(rival!==undefined&&!shared(rival)?.[index])return overview('ghost');
   if(osSessions.playing()||Retro.active||window.jetInput)return show('Beende zuerst das laufende Spiel.');
   const game=get('demo:kurvenwind');
   if(!game)return show('Kurvenwind ist nicht verfügbar.');
   return startCart({...game,rally:{mode,index,target,slot:owner,rival}},{form:view});
 }
 function action(cmd){
   const [mode,op,arg,track]=cmd.split(':');
   if(!op)return overview(mode);
   if(!allowed()||owner!==premiumSlot||!view?.isConnected||view!==modal.firstChild)return;
   if(![...view.querySelectorAll('button')].some(b=>b.dataset.action==='premium:'+cmd))return;
   if(op==='start')return launch(mode,Number(arg));
   if(op==='friend')return opponent(Number(arg));
   if(op==='versus')return launch(mode,Number(track),undefined,Number(arg));
   if(op==='share')return panel('Geisterspuren freigeben?',
     'Andere Profile auf dieser Konsole sehen deinen Profilnamen und können gegen deine aktuellen und künftigen Bestfahrten antreten. Kinderprofile sind ausgeschlossen. Du kannst die Freigabe jederzeit beenden.',
     [['premium:ghost','Abbrechen'],['premium:ghost:publish','Lokal freigeben']],'','ghost');
   if(op==='publish'||op==='revoke'){
     const data=records(owner);
     if(op==='publish'&&(premiumFamily.configured(owner)||!data.ghost.some(Boolean)))return;
     data.shared=op==='publish';
     if(!save(owner,data))return show('Freigabe konnte nicht geändert werden.');
     return overview('ghost');
   }
   if(op==='enter')return entry();
   if(op==='digit'||op==='del'){
     if(op==='del')digits=digits.slice(0,-1);
     else if(digits.length<7)digits+=arg;
     view.querySelector('.zp-name').textContent=digits.padEnd(7,'–').split('').join(' ');
     if(digits.length===7)premium.focus('premium:challenge:check');
     return;
   }
   if(op==='check')return check();
   if(op==='accept'&&match)return launch(mode,match.index,match.target);
   if(op==='erase')return panel(mode==='ghost'?'Geisterspuren löschen?':'Challenge-Zeiten löschen?',
     'Diese Änderung betrifft die drei Kurvenwind-Strecken im aktuellen Profil.'+
       (mode==='ghost'?' Deine Freigabe endet damit ebenfalls.':''),
     [['premium:'+mode,'Abbrechen'],['premium:'+mode+':clear','Löschen']],'',mode);
   if(op==='clear'){
     const data=records(owner);
     data[mode]=courses().map(()=>null);
     if(mode==='ghost')data.shared=false;
     if(!save(owner,data))return show('Löschen fehlgeschlagen.');
     overview(mode);
   }
 }
 return {action};
})();
