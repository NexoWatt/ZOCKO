// Portable display settings and fixed catalogue identifiers only. No account
// lookup, device pairing, browser data, links, provider IDs or arbitrary URLs.
const premiumPass=(()=>{
 const home=['premium:home','Zurück'], back=['premium:pass','Zurück'];
 const services=['xbox','luna','demo:kurvenwind','demo:bogenbucht','demo:wolkensaat'];
 // Stable indices for version 1. Never recycle an index for another title.
 const catalogue=['pick-asphalt','pick-precinct','pick-grinch','pick-dig','luna-marine',
   'luna-bond','luna-lego','luna-mouse','luna-hogwarts','luna-fallout','luna-kingdom','luna-adventure'];
 const find=i=>[...lunaPicks,...xboxPicks].find(p=>p.id===catalogue[i]);
 const title=p=>(p.provider==='luna'?'Luna':'Xbox')+' · '+p.name;
 const enabled=()=>premium.active()&&!premiumFamily.locked();
 const key=()=>'player.'+premiumSlot+'.passGames';
 const games=()=>{
   const ids=read(key(),[]);
   return catalogue.filter((id,i)=>Array.isArray(ids)&&ids.includes(id)&&find(i));
 };
 const profile=()=>premiumSlot>=1&&premiumSlot<=4&&!premiumFamily.configured(premiumSlot);
 const canEdit=()=>profile()&&!osSessions.playing()&&!Retro.active&&!window.jetInput&&enabled();
 const mask=(items,selected)=>items.reduce((v,id,i)=>v+(selected.includes(id)?2**i:0),0);
 const unpack=(items,n)=>items.filter((_,i)=>n&(1<<i));
 const alias=()=>premiumProfiles.name(premiumSlot).toUpperCase().replace(/Ä/g,'AE').replace(/Ü/g,'UE')
   .replace(/Ö/g,'OE').replace(/[^A-Z0-9 ]/g,'').trim().slice(0,14).trim()||'GAST';
 // Two decimal check digits detect typing mistakes, not proof of identity.
 const check=s=>String([...s].reduce((r,c)=>(r*31+c.charCodeAt(0))%97,0)).padStart(2,'0');
 function encode(){
   const layout=read('premiumLayout',{}),tv=read('tvPicture',0);
   const theme=[0,1,2].includes(layout?.theme)?layout.theme+1:0;
   const picture=[1,2,3].includes(tv)?tv:0;
   const n=mask(services,fav)+(mask(catalogue,games())<<5)+(theme<<17)+(picture<<19)+(Number(layout?.motion===true)<<21);
   const s=alias()+'-1'+String(n).padStart(7,'0');
   return s+check(s);
 }
 function decode(input){
   const match=/^([A-Z0-9 ]{1,14})-1(\d{7})(\d\d)$/.exec(input);
   if(!match||!match[1].trim()||check(input.slice(0,-2))!==match[3])return;
   const n=Number(match[2]);
   if(n>=2**22)return;
   return {name:match[1].trim(),favorites:unpack(services,n).filter(get),
     games:unpack(catalogue,n>>5).filter(id=>find(catalogue.indexOf(id))),
     theme:((n>>17)&3)-1,tv:(n>>19)&3,motion:!!(n>>21)};
 }
 let draft,confirm,offer;
 function open(message=''){
   draft=confirm=offer=null;
   if(!enabled())return premium.panel('Player Pass · Vorschau',
     'Nimm deinen Spielernamen, Design, TV-Bild und ausgewählte Favoriten per QR- und Textcode mit. Cloud-Anmeldungen bleiben beim Anbieter.',[home]);
   if(!profile())return premium.panel('Player Pass','Wechsle zu einem persönlichen Profil ohne Kinderansicht. Das gemeinsame Profil bleibt unverändert.',
     [home,['premium:profiles','Profil wählen']]);
   const rows=games().map(id=>{
     const i=catalogue.indexOf(id);
     return btn('premium:pass:open:'+i,esc(title(find(i))),'plain');
   }).join('');
   premium.panel('Player Pass · '+premiumProfiles.name(premiumSlot),message||
     'Einmal kopieren, ohne Server. Konten, Käufe und Spielstände bleiben beim Anbieter oder auf dem Gerät. Anmeldungen im Browser können auf dieser Konsole gemeinsam genutzt werden.',
     [home,['premium:pass:games','Cloud-Spiele wählen'],['premium:pass:show','Pass anzeigen'],['premium:pass:enter','Pass eingeben']],
     rows?'<div class="zp-list">'+rows+'</div>':'<p>Speichere hier Verknüpfungen zu ausgewählten Xbox- und Luna-Spielen.</p>');
 }
 function select(i){
   const saved=games();
   if(find(i)){
     const id=catalogue[i],list=saved.includes(id)?saved.filter(v=>v!==id):[...saved,id];
     write(key(),list);
     if(games().includes(id)!==list.includes(id))return show('Änderung konnte nicht gespeichert werden.');
   }
   premium.panel('Cloud-Favoriten','A zum Markieren oder Entfernen. Ob ein Spiel spielbar ist, entscheidet der Anbieter mit deinem eigenen Konto.',
     [back],'<div class="zp-list">'+catalogue.map((id,k)=>{
       const p=find(k);
       return p?btn('premium:pass:toggle:'+k,(games().includes(id)?'✓ ':'')+esc(title(p)),'plain'):'';
     }).join('')+'</div>','pass');
   if(find(i))premium.focus('premium:pass:toggle:'+i);
 }
 async function exportPass(){
   const code=encode(),slot=premiumSlot;
   const form=premium.panel('Dein Player Pass','QR-Code am Handy als Text speichern. Gib den angezeigten Code auf der anderen Konsole unter Player Pass ein. Jeder mit dem Code kann diese Einstellungen lesen.',
     [back],'<div class="zp-check"><div><strong class="zp-code">'+esc(code)+'</strong><p>Name, Design, TV-Bild, markierte Cloud-Spiele und Favoriten für Xbox, Luna und drei GALAXIO-Spiele. Keine Zugangsdaten.</p></div></div>','pass');
   let result;
   try{result=await hostAPI('premium-pass',{code})}catch{}
   if(!form.isConnected||slot!==premiumSlot||!enabled())return;
   if(!result?.ok||typeof result.qr!=='string'||!/^[a-zA-Z0-9+/=]{1,90000}$/.test(result.qr))
     return show('QR-Code nicht verfügbar. Der Textcode funktioniert auch ohne Kamera.');
   const image=document.createElement('img');
   image.alt='GALAXIO Player Pass als Text';image.src='data:image/png;base64,'+result.qr;
   form.querySelector('.zp-check').prepend(image);
 }
 const alphabet='1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ -';
 function input(value=''){
   const form=premium.panel('Pass eingeben','Gib den Text vom Handy ein, einschließlich Leerzeichen, Bindestrich und zehn Ziffern.',
     [back,['premium:pass:del','Löschen'],['premium:pass:check','Vorschau']],
     '<div class="zp-name"></div><div class="zp-keys">'+[...alphabet].map((c,i)=>
       btn('premium:pass:type:'+i,c===' '?'␣':c,'plain')).join('')+'</div>','pass');
   draft={slot:premiumSlot,form,value};
   draw();
 }
 function draw(){draft.form.querySelector('.zp-name').textContent=draft.value+'▏'}
 function inspect(){
   const parsed=decode(draft.value);
   if(!parsed)return show('Bitte Schreibweise und Prüfziffern prüfen.');
   const list=parsed.favorites.map(id=>get(id).name).concat(parsed.games.map(id=>title(find(catalogue.indexOf(id)))));
   const form=premium.panel(parsed.name+' übernehmen?',
     'Ersetzt Name, Design, TV-Bild und die Cloud-Liste von '+premiumProfiles.name(premiumSlot)+'. Bestehende Bibliotheksfavoriten bleiben erhalten. Öffnet keine Anmeldung.',
     [['premium:pass:correct','Korrigieren'],['premium:pass:apply','Profil übernehmen']],
     '<p>'+esc(list.join(' · ')||'Keine mitgebrachten Favoriten')+'</p>','pass:correct');
   confirm={form,parsed,slot:premiumSlot};
 }
 function apply(){
   if(!confirm?.form.isConnected||confirm.slot!==premiumSlot||!canEdit())return;
   const p=confirm.parsed,layout=read('premiumLayout',{}),index='player.'+premiumSlot+'.';
   // Write the small list atomically from the user's perspective on quota failure.
   const changes=[[index+'name',p.name],['premiumLayout',{...layout,theme:p.theme,motion:p.motion}],
     ['tvPicture',p.tv],[key(),p.games],['favorites',[...new Set([...fav,...p.favorites])]]];
   const undo=[];
   try{
     for(const [k,v] of changes){
       const storageKey=playerKey(k);
       undo.push([storageKey,localStorage.getItem(storageKey)]);
       localStorage.setItem(storageKey,JSON.stringify(v));
     }
   }catch{
     for(const [k,v] of undo.reverse())try{if(v===null)localStorage.removeItem(k);else localStorage.setItem(k,v)}catch{}
     return show('Speicher prüfen. Profil konnte nicht übernommen werden.');
   }
   premium.switchPlayer(premiumSlot);
   open('Profil übernommen. Prüfe vor jedem Cloud-Start, wer im Browser angemeldet ist. Auf fremden Geräten danach beim Anbieter abmelden.');
 }
 function action(cmd){
   const [,op,arg]=cmd.split(':'),i=Number(arg);
   if(!op||!enabled()||!profile())return open();
   if(!canEdit())return show('Bitte erst das laufende Spiel beenden.');
   if(op==='games')return select();
   if(op==='toggle'&&find(i))return select(i);
   if(op==='show')return exportPass();
   if(op==='enter')return input();
   if(op==='open'&&find(i)&&games().includes(catalogue[i])){
     const p=find(i);
     const form=premium.panel(title(p),'Prüfe beim Anbieter das aktive Konto. Profile trennen Browser-Anmeldungen nicht. Auf fremden Geräten danach abmelden.',
       [back,['premium:pass:provider','Anbieter öffnen']],'','pass');
     offer={slot:premiumSlot,form,p};return;
   }
   if(op==='provider'&&offer?.form.isConnected&&offer.slot===premiumSlot){
     const id=offer.p.id;offer=null;close();return osStreams.open(id);
   }
   if(op==='apply')return apply();
   if(op==='correct'&&confirm?.form.isConnected&&confirm.slot===premiumSlot)return input(draft.value);
   if(!draft?.form.isConnected||draft.slot!==premiumSlot)return;
   if(op==='type'&&alphabet[i]&&draft.value.length<25)draft.value+=alphabet[i];
   if(op==='del')draft.value=draft.value.slice(0,-1);
   if(op==='check')return inspect();
   draw();
 }
 return {action};
})();
