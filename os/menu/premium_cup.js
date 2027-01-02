// One local tournament per console. Scores are entered manually, including for
// matches played outside GALAXIO. The preview never opens the saved tournament.
const premiumCup=(()=>{
 const key='zocko.cup.v1',prefix='premium:cup:';
 const seeds=['BLITZ','FUCHS','NOVA','KOMET','EDDY','LUNA','TURBO','FALKE'];
 const keys='1234567890QWERTZUIOPASDFGHJKLÖÄYXCVBNMÜ-';
 const home=['premium:home','Zurück'],overview=[prefix+'open','Übersicht'];
 let names=[],entry='',slot=-1,expected,eraseTarget;

 // Rotate around one fixed seat. An empty seat is a bye in odd-sized groups.
 // Pair order is part of the v1 data format, only outcomes are persisted.
 function schedule(count){
   const ring=Array.from({length:count},(_,i)=>i),matches=[];
   if(count%2)ring.push(-1);
   for(let r=1;r<ring.length;r++){
     for(let i=0;i<ring.length/2;i++){
       const a=ring[i],b=ring[ring.length-1-i];
       if(a>=0&&b>=0)matches.push([a,b]);
     }
     ring.splice(1,0,ring.pop());
   }
   return matches;
 }
 function standings(cup,pairs){
   const list=cup.names.map((name,id)=>({name,id,games:0,wins:0,draws:0,points:0}));
   cup.scores.forEach((value,i)=>{
     if(!value)return;
     const [a,b]=pairs[i].map(index=>list[index]);
     a.games++;b.games++;
     if(value===3){a.draws++;b.draws++;a.points++;b.points++}
     else{const winner=value===1?a:b;winner.wins++;winner.points+=3}
   });
   list.sort((a,b)=>b.points-a.points||a.id-b.id);
   let rank=1;
   list.forEach((row,i)=>{
     if(i&&row.points!==list[i-1].points)rank=i+1;
     row.rank=rank;
   });
   return list;
 }
 function hasData(){
   try{return localStorage.getItem(key)!==null}catch{return false}
 }
 function load(raw){
   if(!raw||raw.length>512)return null;
   try{
     const item=JSON.parse(raw),n=item.names.length;
     if(!Array.isArray(item.names)||n<2||n>8||new Set(item.names).size!==n||
        !item.names.every(s=>typeof s==='string'&&/^[A-ZÄÖÜ0-9-]{1,10}$/.test(s))||
        !Array.isArray(item.scores)||item.scores.length!==n*(n-1)/2||
        !item.scores.every(v=>[0,1,2,3].includes(v)))return null;
     return {names:item.names,scores:item.scores};
   }catch{return null}
 }
 function panel(title,info,actions,body='',back='home',selected=''){
   dialog(title,info,actions,body);
   const root=modal.firstChild;
   root.classList.add('zp','pcup');
   root.dataset.zpBack=back;
   if(selected)choose(root.querySelector('[data-action="'+prefix+selected+'"]'));
 }
 function warning(message){
   panel('Sofa-Turnier',message,[[prefix+'open','Erneut öffnen'],home]);
 }
 function save(cup){
   const data=JSON.stringify(cup);
   if(!load(data))return warning('Bitte prüfe die Namen und Ergebnisse.');
   localStorage.setItem(key,data);
   if(localStorage.getItem(key)!==data)throw Error();
   expected=data;
   if(cup.scores.length&&cup.scores.every(Boolean)&&typeof window!=='undefined')window.zockoAwards?.event('cup');
   board(cup);
 }
 function setup(){
   const choices=seeds.slice(0,7).map((_,i)=>btn(prefix+'count:'+(i+2),i+2,'plain')).join('');
   panel('Sofa-Turnier','Wie viele spielen mit? Alle treten einmal gegeneinander an. Ihr könnt jedes Spiel nutzen und tragt die Ergebnisse selbst ein.',
     [home],'<div class="pcup-count">'+choices+'</div>','home','count:'+(names.length||4));
 }
 function roster(){
   const rows=names.map((name,i)=>btn(prefix+'name:'+i,'<span>'+(i+1)+'</span>'+esc(name),'plain')).join('');
   panel('Eure Runde · '+names.length+' Personen','Wählt einen Namen zum Ändern. GALAXIO speichert Namen und Ergebnisse lokal auf dieser Konsole.',
     [[prefix+'start','Turnier starten'],[prefix+'open','Anzahl ändern'],home],
     '<div class="pcup-roster">'+rows+'</div>','cup:open','start');
 }
 function editor(focus='key:10',note=''){
   const letters=[...keys].map((c,i)=>btn(prefix+'key:'+i,c,'plain')).join('');
   panel('Name für Platz '+(slot+1),note||'Wähle bis zu zehn Zeichen. Mit „Abbrechen“ bleibt '+names[slot]+' erhalten.',
     [[prefix+'keep','Übernehmen'],[prefix+'undo','Zeichen löschen'],[prefix+'roster','Abbrechen']],
     '<div class="pcup-entry" aria-live="polite">'+(esc(entry)||'—')+'</div><div class="pcup-keys">'+letters+'</div>',
     'cup:roster',focus);
 }
 function board(cup,demo=false){
   const pairs=schedule(cup.names.length),next=cup.scores.indexOf(0),table=standings(cup,pairs);
   const done=cup.scores.filter(Boolean).length,complete=next<0;
   const ranks=table.map(r=>'<tr'+(r.rank===1&&done?' class="pcup-first"':'')+'><td>'+r.rank+'</td><th scope="row">'+
     esc(r.name)+'</th><td>'+r.games+'</td><td>'+r.wins+'</td><td>'+r.draws+'</td><td>'+r.points+'</td></tr>').join('');
   const heading=complete?'Endstand':'Nächstes Duell';
   const leaders=table.filter(r=>r.rank===1);
   const match=complete?'<strong>'+(leaders.length>1?'Geteilter Sieg':esc(leaders[0].name))+'</strong><span>'+
     leaders[0].points+(leaders[0].points===1?' Punkt':' Punkte')+'</span>':'<strong>'+esc(cup.names[pairs[next][0]])+'</strong><span>gegen</span><strong>'+
     esc(cup.names[pairs[next][1]])+'</strong>';
   const body='<div class="pcup-board"><div class="pcup-next"><b>'+heading+'</b><div>'+match+'</div><div>'+
     '<progress value="'+done+'" max="'+pairs.length+'"></progress><small>'+done+' von '+pairs.length+' Duellen</small></div></div>'+
     '<table aria-label="Rangliste"><thead><tr><th>Pl.</th><th>Name</th><th>Sp.</th><th>Siege</th><th>Remis</th><th>Pkt.</th></tr></thead>'+
     '<tbody>'+ranks+'</tbody></table></div>';
   const actions=[],round=complete?0:Math.floor(next/Math.floor(cup.names.length/2));
   if(demo){
     actions.push(home);
     if(hasData())actions.push([prefix+'reset','Lokales Turnier löschen']);
   }else{
     if(!complete)actions.push([prefix+'play:'+next,'Ergebnis eintragen']);
     actions.push([prefix+'plan:'+round,'Spielplan & Korrektur'],['dismiss','Schließen'],[prefix+'reset','Turnier löschen']);
   }
   const hint=demo?'Beispiel mit vier Personen. Ihr tragt die Ergebnisse selbst ein. Die Vorschau speichert nichts.':
     'Sieg 3 Punkte · Remis 1 Punkt · Bei Gleichstand teilt ihr den Platz. '+(complete?'Das Turnier ist beendet.':'Nach dem Spiel hier fortsetzen.');
   panel(demo?'Sofa-Turnier · Vorschau':'Sofa-Turnier',hint,actions,body);
 }
 function plan(cup,pairs,r){
   const perRound=Math.floor(cup.names.length/2),total=pairs.length/perRound;
   if(!Number.isInteger(r)||r<0||r>=total)return;
   const actions=[],rows=pairs.slice(r*perRound,(r+1)*perRound).map(([a,b],offset)=>{
     const i=r*perRound+offset,result=cup.scores[i];
     const label=['Offen','Sieg '+cup.names[a],'Sieg '+cup.names[b],'Remis'][result];
     return btn(prefix+'play:'+i,'<span>'+esc(cup.names[a])+' · '+esc(cup.names[b])+'</span><b>'+esc(label)+'</b>','plain');
   });
   if(r>0)actions.push([prefix+'plan:'+(r-1),'Vorige Runde']);
   if(r+1<total)actions.push([prefix+'plan:'+(r+1),'Nächste Runde']);
   panel('Spielplan · Runde '+(r+1)+' von '+total,'Wählt ein Duell, um das Ergebnis einzutragen oder zu ändern.',
     [...actions,overview],'<div class="pcup-pairs">'+rows.join('')+'</div>','cup:open');
 }
 function play(cup,pairs,index){
   const [a,b]=pairs[index].map(i=>cup.names[i]);
   const result=cup.scores[index],round=Math.floor(index/Math.floor(cup.names.length/2));
   const cmd=prefix+'result:'+index+':';
   const options=[[cmd+'1','Sieg '+a],[cmd+'3','Remis'],[cmd+'2','Sieg '+b]];
   const hint=result?'Bisheriges Ergebnis · '+['','Sieg '+a,'Sieg '+b,'Remis'][result]:'Wie ging euer Duell aus?';
   if(result)options.push([cmd+'0','Ergebnis entfernen']);
   const back='plan:'+round;
   options.push([prefix+back,'Zum Spielplan']);
   panel(a+' gegen '+b,hint,options,'','cup:'+back,result?'result:'+index+':'+result:back);
 }
 function action(cmd){
   try{
     const owned=premium.active();
     if(cmd==='reset'&&hasData()){
       eraseTarget=localStorage.getItem(key);
       return panel('Lokales Turnier löschen?','Alle Namen und Ergebnisse dieses Turniers auf der Konsole gehen verloren. Das lässt sich nicht rückgängig machen.',
         [[prefix+'open','Abbrechen'],[prefix+'erase','Endgültig löschen']],'','cup:open');
     }
     if(cmd==='erase'){
       if(typeof eraseTarget!=='string')return;
       const prior=eraseTarget;eraseTarget=undefined;
       if(modal.hidden||!modal.querySelector('[data-action="'+prefix+'erase"]'))return;
       if(localStorage.getItem(key)!==prior)return warning('Das Turnier wurde inzwischen geändert. Bitte prüfe den aktuellen Stand.');
       localStorage.removeItem(key);
       if(localStorage.getItem(key)!==null)throw Error();
       names=[];entry='';slot=-1;cmd='open';
     }
     eraseTarget=undefined;
     if(!owned)return board({names:seeds.slice(0,4),scores:[1,3,2,0,0,0]},true);
     const raw=localStorage.getItem(key);
     if(cmd==='open')expected=raw;
     else if(raw!==expected)return warning('Das Turnier wurde inzwischen geändert. Öffne den aktuellen Stand.');
     const [op,arg,value]=cmd.split(':'),i=Number(arg);
     if(raw===null){
       if(cmd==='open')return setup();
       if(op==='count'&&Number.isInteger(i)&&i>=2&&i<=8){
         names=names.slice(0,i);
         for(const seed of seeds)if(names.length<i&&!names.includes(seed))names.push(seed);
         slot=-1;entry='';return roster();
       }
       if(!names.length)return;
       if(cmd==='roster')return roster();
       if(op==='name'&&Number.isInteger(i)&&names[i]){slot=i;entry='';return editor()}
       if(cmd==='start'&&modal.querySelector('[data-action="'+prefix+'start"]'))
         return save({names,scores:Array(schedule(names.length).length).fill(0)});
       if(slot<0||!names[slot])return;
       if(op==='key'&&Number.isInteger(i)&&keys[i]){
         if(entry.length<10)entry+=keys[i];
         return editor('key:'+i);
       }
       if(cmd==='undo'){entry=entry.slice(0,-1);return editor('undo')}
       if(cmd==='keep'){
         if(!entry||names.some((n,id)=>n===entry&&id!==slot))return editor('undo','Bitte wähle einen eindeutigen Namen.');
         names[slot]=entry;entry='';slot=-1;return roster();
       }
       return;
     }
     const cup=load(raw);
     if(!cup)return panel('Sofa-Turnier','Der gespeicherte Spielplan ist beschädigt. Die Daten bleiben erhalten, bis du sie löschst.',
       [home,[prefix+'reset','Turnier löschen']]);
     const pairs=schedule(cup.names.length);
     if(cmd==='open')return board(cup);
     if(op==='plan')return plan(cup,pairs,i);
     if(!Number.isInteger(i)||!pairs[i])return;
     if(op==='play')return play(cup,pairs,i);
     if(op==='result'&&/^[0-3]$/.test(value)&&modal.querySelector('[data-action="'+prefix+cmd+'"]')){
       cup.scores[i]=Number(value);return save(cup);
     }
   }catch{warning('Der lokale Speicher ist nicht verfügbar. Änderungen konnten nicht gespeichert werden.')}
 }
 return {action,hasData};
})();
