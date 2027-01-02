// Only the OS launcher chooses the permitted flags. No CLI strings or paths cross this API.
const premiumGraphics=(()=>{
 const sizes={'1080p':'Full HD','1440p':'QHD','2160p':'4K UHD','native':'Nativ'};
 const rates=[30,60,90,120,144,165,180,240,360], back=['premium:home','Zurück'];
 let page=0,edit=null,rows=[];
 const pictures=['Standard','TV-Vollbild','Röhre','LCD-Raster'];
 const tvLink=['premium:graphics:tv','TV-Bild für Retro-Spiele'];
 function picture(){
   const i=read('tvPicture',0);
   return Number.isInteger(i)&&pictures[i]?i:0;
 }
 function remember(i){
   write('tvPicture',i);
   return picture()===i;
 }
 // Only CSS compositing. Never touch the emulated frame, saved state or clocks.
 window.zockoPremiumTV=(root,screen,panel,pause,notify)=>{
   if(!premium.active())return;
   const toggle=document.createElement('button');
   toggle.className='plain';toggle.dataset.fn='tv';
   panel.querySelector('[data-fn=metrics]').after(toggle);
   function apply(i){
     toggle.textContent='Bild · '+pictures[i];
     if(i)root.dataset.zpTv=i;
     else delete root.dataset.zpTv;
   }
   apply(picture());
   screen.addEventListener('click',()=>{if(root.dataset.zpTv&&panel.hidden)pause()});
   return ()=>{
     if(!premium.active())return apply(0);
     const i=((Number(root.dataset.zpTv)||0)+1)%pictures.length;
     apply(i);
     notify(!remember(i)?'Nur in dieser Sitzung aktiv.':i?'Pause mit L, Esc oder Tipp ins Bild. Für Touch-Steuerung „Standard“ wählen.':'Bildschirmtasten wieder aktiv.');
   };
 };
 function tv(i=picture()){
   if(!Number.isInteger(i)||!pictures[i])return;
   const controls=pictures.map((name,n)=>['premium:graphics:show:'+n,(i===n?'✓ ':'')+name]);
   if(premium.active())controls.push(['premium:graphics:use:'+i,'Für mein Profil übernehmen']);
   controls.push(['premium:graphics','Zurück']);
   const form=premium.panel('TV-Bild · '+pictures[i],
     'Für den eingebauten Spieler mit Controller. Vollbild behält die Proportionen bei und blendet die Bildschirmtasten aus. Pause mit L, Esc oder Tipp ins Bild.',
     controls,'<div class="zp-tv-demo" data-zp-tv="'+i+'"></div><p>Beispiel mit Kurvenwind. Der Filter ändert die Darstellung, die interne Spielauflösung bleibt gleich.</p>','graphics');
   const game=get('demo:kurvenwind');
   if(game?.port==='kurvenwind')form.querySelector('.zp-tv-demo').append(Retro.preview(game));
   premium.focus('premium:graphics:show:'+i);
 }
 function identity(a){
   const id=a?.localId||a?.id;
   if(/^steam:[1-9]\d{0,9}$/.test(id)||/^zlocal:(?:exe:[a-f0-9]{32}|native:[a-z0-9_-]{1,48})$/.test(id))return id;
 }
 function list(n=0){
   edit=null;
   if(!premium.active()){
     const sizes=[['Full HD','1.920 × 1.080'],['QHD','2.560 × 1.440'],['4K UHD','3.840 × 2.160']];
     return premium.panel('Grafik Pro · Vorschau',
       'Nativ übernimmt auch das Format eines Ultrawide-Monitors. Bei unterstützten Source- und DXVK-Spielen sind bis zu 360 FPS als Ziel möglich. Die Auswahl wird für jedes unterstützte lokale Spiel gespeichert.',
       [tvLink,back],'<div class="zp-modes">'+sizes.map(([label,px])=>'<div><strong>'+label+'</strong>'+px+'</div>').join('')+
       '</div><p>Beispiele für 16:9. Display und Spiel begrenzen die Startwerte. Keine höhere Cloud-Qualität oder garantierte Bildrate.</p>');
   }
   const library=new Map();
   for(const a of all()){
     const key=identity(a);
     if(key)library.set(key,{key,name:a.name,id:a.id});
   }
   const games=[...library.values()].sort((a,b)=>a.name.localeCompare(b.name,'de'));
   const total=Math.max(1,Math.ceil(games.length/8));
   page=Math.min(total-1,Math.max(0,n));
   rows=games.slice(page*8,page*8+8);
   const actions=[tvLink,back];
   if(page)actions.push(['premium:graphics:page:'+(page-1),'Vorige']);
   if(page+1<total)actions.push(['premium:graphics:page:'+(page+1),'Weitere']);
   premium.panel('Grafik Pro',games.length?
     'Lokale Titel · Seite '+(page+1)+' von '+total+'. Wähle ein Spiel, um seine Startoptionen zu prüfen.':
     'Noch kein passender Titel installiert. Öffne nach der Installation das Spielprofil und wähle „Grafik für dieses Spiel“.',actions,
     (games.length?'<div class="zp-list">'+rows.map((g,i)=>btn('premium:graphics:pick:'+i,esc(g.name),'plain')).join('')+'</div>':'')+
     '<p>Für ausgewählte Steam-, Linux- und Wine-Spiele. Cloud-Dienste, Remote Play und Retro-Konsolen behalten ihre eigenen Einstellungen.</p>');
 }
 function editor(focus,message=''){
   const {data:r,game,resolution,fps}=edit;
   const target=r.targets[resolution];
   const w=target.width,h=target.height;
   const rate=r.fpsSupported?' · Ziel '+Math.min(fps,r.refresh,Math.max(...edit.rates))+' FPS':'';
   const choices=Object.entries(sizes).filter(([v])=>r.targets[v]).map(([v,name])=>['premium:graphics:size:'+v,(v===resolution?'✓ ':'')+name]);
   if(r.fpsSupported)for(const option of edit.rates)choices.push(['premium:graphics:fps:'+option,(fps===option?'✓ ':'')+option+' FPS']);
   const actions=[...choices,['premium:graphics:save','Für dieses Spiel speichern']];
   if(r.active)actions.push(['premium:graphics:off','Pro ausschalten']);
   actions.push(['premium:graphics:return','Zurück']);
   const note=r.backend==="wine"?"Wine nutzt einen virtuellen Desktop. Das FPS-Ziel benötigt kompatibles DXVK.":r.fpsSupported?'Das Spiel kann Zielwerte ignorieren.':'Dieses Spiel bestimmt die Bildrate selbst.';
   const details='<div class="zp-modes"><div>Anzeige<strong>'+r.displayWidth+' × '+r.displayHeight+'</strong>'+r.refresh+' Hz</div>'+
     '<div>Beim nächsten Start<strong>'+w+' × '+h+'</strong>'+esc(sizes[resolution]+rate)+'</div></div>'+
     '<p>Die Auswahl gilt für alle Profile auf dem Gerät. GALAXIO behält das Seitenverhältnis und begrenzt die Ausgabe auf das Display. '+note+'</p>';
   premium.panel('Grafik Pro · '+game.name,message||r.summary,actions,details,'graphics:return');
   premium.focus(focus||'premium:graphics:size:'+resolution);
 }
 async function request(game,fromTitle,settings){
   const root=premium.panel('Grafik Pro',settings?'Speichere Profil …':'Prüfe Spiel und Bildschirm …',[['premium:graphics:return','Zurück']],'','graphics:return');
   const session={game,fromTitle};
   edit=session;
   let r;
   try{r=await hostAPI('os',{action:settings?'graphics-pro-set':'graphics-pro-status',id:game.key,...settings})}catch{}
   if(!root.isConnected||edit!==session||!premium.active())return;
   if(!r?.ok||!r.supported||!Object.keys(sizes).filter(k=>k!=='native').every(k=>r.targets?.[k]?.width&&r.targets[k].height)){
     return premium.panel(game.name,r?.error||r?.summary||'Grafik Pro ist hier nicht verfügbar.',
       [['premium:graphics:return','Zurück']],'<p>'+esc(r?.note||'Deine bisherigen Einstellungen bleiben erhalten.')+'</p>','graphics:return');
   }
   const allowed=rates.filter(v=>(r.rates||[30,60,120]).includes(v));
   Object.assign(session,{data:r,rates:allowed,resolution:Object.hasOwn(sizes,r.resolution)&&r.targets[r.resolution]?r.resolution:'1080p',
     fps:allowed.includes(r.fps)?r.fps:60});
   editor(null,settings?(r.active?'Gespeichert. Starte das Spiel über GALAXIO neu.':'Pro aus. Dein bisheriges Grafikprofil ist wieder aktiv.'):'');
 }
 function action(key){
   const [,op,value]=key.split(':');
   if(op==='tv')return tv();
   if(op==='show')return tv(Number(value));
   if(op==='use'&&premium.active()&&/^[0-3]$/.test(value)){
     if(osSessions.playing())return show('Ändere das Bild im Pausemenü oder beende das Spiel.');
     if(!remember(Number(value)))return show('Die Bildeinstellung konnte nicht gespeichert werden.');
     list();
     return show('TV-Bild gespeichert · '+pictures[Number(value)]);
   }
   if(!op||!premium.active())return list();
   if(op==='page'&&/^\d+$/.test(value))return list(Number(value));
   if(op==='pick'&&/^[0-7]$/.test(value)&&rows[value])return request(rows[value],false);
   if(op==='title'){
     const a=get(key.slice('graphics:title:'.length)),id=identity(a);
     if(!id)return list();
     return request({key:id,name:a.name,id:a.id},true);
   }
   if(op==='return'){
     if(edit?.fromTitle)return window.zockoGames.action('graphics:'+edit.game.id);
     return list(page);
   }
   if(!edit?.data)return;
   if(op==='size'&&Object.hasOwn(sizes,value)&&edit.data.targets[value]){
     edit.resolution=value;
     return editor('premium:'+key,'Vorschau · erst mit Speichern übernehmen.');
   }
   if(op==='fps'&&edit.data.fpsSupported&&edit.rates.includes(Number(value))){
     edit.fps=Number(value);
     return editor('premium:'+key,'Vorschau · erst mit Speichern übernehmen.');
   }
   if(op==='save'||op==='off')return request(edit.game,edit.fromTitle,{resolution:op==='off'?'off':edit.resolution,fps:edit.fps});
 }
 return {action};
})();
