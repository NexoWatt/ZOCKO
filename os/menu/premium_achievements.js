// Local, optional GALAXIO goals. No account data, timestamps or uploads.
const premiumAwards=(()=>{
 const goals=[
   ['first','Erste Runde','Starte ein Spiel.',25],
   ['variety','Abwechslung','Starte drei verschiedene Spiele.',75],
   ['pc','Am PC','Starte ein installiertes PC-Spiel über GALAXIO.',50],
   ['trio','PC-Trio','Starte drei verschiedene lokale PC-Spiele.',100],
   ['rally','Zielflagge','Beende eine Strecke in Kurvenwind.',50],
   ['gold','Goldrunde','Schlage die Goldzeit in Kurvenwind oder erreiche sie genau.',125],
   ['tour','Dreifachsieg','Beende alle drei Strecken in Kurvenwind.',100],
   ['putt','Eingelocht','Beende eine Bahn in Bogenbucht.',50],
   ['ace','Hole-in-one','Schaffe eine Bahn mit einem Schlag.',125],
   ['garden','Gärtner','Erreiche das Ziel eines Gartens in Wolkensaat.',50],
   ['bloom','Blütenmeer','Schließe alle drei Gärten ab.',150],
   ['cup','Turnierleitung','Trage alle Ergebnisse eines Sofa-Turniers ein.',100]
 ];
 const levels=[0,100,300,600,1000],prefix='premium:awards:',home=['premium:home','Zurück'];
 const storage=()=>premiumSlot?'player.'+premiumSlot+'.achievements':'achievements';
 const allowed=()=>premium.active()&&!premiumFamily.locked();
 let consent,confirmation;
 function data(){
   const d=read(storage(),{});
   const list=(a,n)=>Array.isArray(a)?[...new Set(a.filter(s=>typeof s==='string'&&s.length<=100))].slice(0,n):[];
   return {enabled:d.enabled===true,done:list(d.done,goals.length).filter(k=>goals.some(g=>g[0]===k)),
     played:list(d.played,3),pc:list(d.pc,3),tracks:list(d.tracks,3)};
 }
 function save(d){
   write(storage(),d);
   if(JSON.stringify(read(storage(),null))===JSON.stringify(d))return true;
   show('Erfolge konnten nicht gespeichert werden.');
   return false;
 }
 function grant(d,keys){
   const additions=goals.filter(g=>keys.includes(g[0])&&!d.done.includes(g[0]));
   if(!additions.length)return false;
   d.done.push(...additions.map(g=>g[0]));
   return true;
 }
 function record(d,candidates){
   const before=d.done.length;
   grant(d,candidates);
   if(!save(d)||before===d.done.length)return;
   const newGoals=goals.filter(g=>d.done.slice(before).includes(g[0]));
   const text='+'+newGoals.reduce((sum,g)=>sum+g[3],0)+' XP · '+newGoals.map(g=>g[1]).join(' · ');
   const root=document.getElementById('console');
   if(!root)return show(text);
   root.querySelector('.za-award')?.remove();
   const badge=document.createElement('span');
   badge.className='za-award';badge.textContent=text;badge.setAttribute('role','status');
   root.appendChild(badge);setTimeout(()=>badge.remove(),3200);
 }
 function launched(id){
   if(!allowed())return;
   const d=data();
   if(!d.enabled)return;
   const a=get(id),key=a?.localId||id;
   const pc=/^(steam:[1-9]\d{0,9}|zlocal:(?:exe:[a-f0-9]{32}|native:[a-z0-9_-]{1,48}))$/.test(key);
   if(!pc&&!/^(demo:|cart:|rom:|pack:|jet$)/.test(id))return;
   if(d.played.length<3&&!d.played.includes(key))d.played.push(key);
   if(pc&&d.pc.length<3&&!d.pc.includes(key))d.pc.push(key);
   record(d,['first',d.played.length===3&&'variety',pc&&'pc',d.pc.length===3&&'trio']);
 }
 function event(game,index,bonus){
   if(!allowed())return;
   const d=data();if(!d.enabled)return;
   if(game==='race'){
     if(!d.tracks.includes(String(index)))d.tracks.push(String(index));
     record(d,['rally',bonus&&'gold',d.tracks.length===3&&'tour']);
   }
   if(game==='golf')record(d,['putt',bonus&&'ace']);
   if(game==='jump')record(d,['garden',bonus&&'bloom']);
   if(game==='cup')record(d,['cup']);
 }
 function overview(page=0){
   const d=data(),on=allowed()&&d.enabled;
   const xp=goals.filter(g=>d.done.includes(g[0])).reduce((s,g)=>s+g[3],0);
   const level=levels.filter(v=>v<=xp).length;
   const rows=goals.slice(page*4,page*4+4).map(([id,title,info,score])=>
     '<div class="zp-slot za-goal '+(d.done.includes(id)?'earned':'')+'"><strong>'+
       (d.done.includes(id)?'✓ ':'')+title+' · '+score+' XP</strong><span>'+info+'</span></div>').join('');
   const actions=[home];
   if(allowed())actions.push([prefix+(on?'off':'on'),on?'Pausieren':'Aktivieren']);
   if(page)actions.push([prefix+(page-1),'Vorige']);
   if(page<2)actions.push([prefix+(page+1),'Weitere Ziele']);
   if(d.done.length||d.enabled)actions.push([prefix+'erase','Fortschritt löschen']);
   consent=premium.panel('GALAXIO Erfolge · '+(allowed()?premiumProfiles.name(premiumSlot):'Vorschau'),
     on?'Aktiv · Lokale Ziele für GALAXIO. Steam-Erfolge bleiben getrennt.':
     'Freiwillig und lokal. Nach Aktivierung speichert das Profil erreichte Ziele, bis zu sechs Spielkennungen und drei Streckennummern.',
     actions,'<div class="za-score"><b>Level '+level+' / 5</b><span>'+xp+' / 1.000 XP</span><strong>'+d.done.length+
       ' von 12 Erfolgen</strong></div><div class="zp-list">'+rows+'</div><p>Seite '+(page+1)+' von 3</p>');
 }
 function action(cmd){
   const [,op]=cmd.split(':');
   if(!op||/^[0-2]$/.test(op))return overview(Number(op)||0);
   if(op==='clear'&&confirmation?.isConnected){
     try{localStorage.removeItem('zocko.'+storage())}catch{return show('Löschen fehlgeschlagen.')}
     return overview();
   }
   if(!consent?.isConnected)return;
   if(op==='erase'){
     confirmation=premium.panel('Erfolge löschen?','Entfernt nur die lokalen GALAXIO-Erfolge und XP dieses Profils und beendet die Erfassung.',
       [['premium:awards','Abbrechen'],[prefix+'clear','Löschen']],'','awards');
   }
   if(allowed()&&['on','off'].includes(op)){
     const d=data();d.enabled=op==='on';if(save(d))overview();
   }
 }
 window.zockoAwards={event};
 return {action,launched};
})();
