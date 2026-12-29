// Device bindings run first. A local game may then swap its action buttons
// and override the stick curve, without changing any connected device.
const premiumPadPro=(()=>{
 const prefix='premium:padpro:', home=['premium:home','Zurück'];
 const labels={a:'A',b:'B',x:'X',y:'Y',r:'R',lt:'LT',rt:'RT',select:'Select',start:'Start'};
 const buttons=game=>['a','b','start','select',...(game.system==='gba'?['lt','rt']:[]),'x','y','r'];
 function gameLabel(game,key){
   if(key==='select'&&(game.port&&game.key!=='octorancher'||['sms','sg1000','gamegear'].includes(game.system)))return '';
   if(game.system==='gba'&&['lt','rt'].includes(key))return key==='lt'?'L':'R';
   if(['sms','sg1000','gamegear'].includes(game.system)&&['a','b'].includes(key))return key==='a'?'1':'2';
   return labels[key];
 }
 const supports=game=>game&&(/^demo:[a-z0-9:_-]{1,72}$/.test(game.id)||
   (/^cart:[a-f0-9]{64}$/.test(game.id)&&['nes','gb','gbc','gba','sms','sg1000','gamegear','chip8','schip'].includes(game.system)));
 const storage=i=>'zocko.'+(i?'player.'+i+'.':'')+'padPro';
 const validTune=t=>t&&Number.isInteger(t.dead)&&t.dead>=0&&t.dead<=40&&
                         Number.isInteger(t.sens)&&t.sens>=50&&t.sens<=200;
 const valid=(v,keys)=>Array.isArray(v?.keys)&&v.keys.length===keys.length&&
   new Set(v.keys).size===keys.length&&v.keys.every(key=>keys.includes(key))&&
   (v.tune===null||validTune(v.tune));
 function load(slot){
   try{
     const data=JSON.parse(localStorage.getItem(storage(slot)));
     if(data&&typeof data==='object'&&!Array.isArray(data))return data;
   }catch{}
   return {};
 }
 // The game keeps a stable snapshot until exit, including across pause and park.
 window.zockoPadProfile=game=>{
   if(!premium.active()||!supports(game))return null;
   const slot=premiumSlot, keys=buttons(game), cfg=load(slot)[game.id];
   if(!valid(cfg,keys))return null;
   return {
     buttons:Object.fromEntries(cfg.keys.map((source,i)=>[source,keys[i]])),
     tune:cfg.tune,enabled:()=>premium.active()&&slot===premiumSlot
   };
 };

 let rows=[],page=0,draft=null,owner=null;
 function panel(title,summary,actions,body='',back='home'){
   owner=premium.panel(title,summary,actions,body,back);
   owner.style.overflowWrap='anywhere';
   return owner;
 }
 function list(n=0,message=''){
   draft=null;
   if(!premium.active())return panel('Controller Pro · Vorschau',
     'Passe Tasten und Stick für einzelne Spiele an. Im Pausenmenü gilt immer deine normale Belegung.',[home],
     '<div class="zp-list"><span class="zp-slot"><b>X</b> Springen</span><span class="zp-slot"><b>A</b> Aktion</span></div>'+
     '<p>Beispiel · Eigene Einstellungen je Spieler und Titel im eingebauten Spieler.</p>');
   const games=[...bundled,...carts].filter(supports);
   const titles=load(premiumSlot),pages=Math.max(1,Math.ceil(games.length/8));
   page=Math.min(pages-1,Math.max(0,n));
   rows=games.slice(page*8,page*8+8);
   const options=[home];
   if(page)options.push([prefix+'page:'+(page-1),'Vorige']);
   if(page+1<pages)options.push([prefix+'page:'+(page+1),'Weitere']);
   const body=rows.map((g,i)=>btn(prefix+'pick:'+i,(valid(titles[g.id],buttons(g))?'✓ ':'')+esc(g.name),'plain')).join('');
   panel('Controller Pro · '+premiumProfiles.name(premiumSlot),
     (message||'Wähle ein Spiel im eingebauten Spieler. Eigene Belegungen sind mit ✓ markiert.')+' · '+(page+1)+' / '+pages,
     options,'<div class="zp-list">'+body+'</div><p>Für mitgelieferte Spiele und lokal importierte Module. Externe Programme verwenden ihre eigenen Einstellungen.</p>');
 }
 function open(game){
   if(!supports(game))return;
   const keys=buttons(game),saved=load(premiumSlot)[game.id];
   draft={slot:premiumSlot,game,keys,custom:valid(saved,keys),v:valid(saved,keys)?saved:{keys:keys.slice(),tune:null}};
   editor();
 }
 const option=(key,label)=>[prefix+key,label];
 const tuneLabel=t=>t?'Totzone '+t.dead+' % · Empfindlichkeit '+t.sens+' %':'Globale Stick-Einstellungen';
 function editor(focus){
   const {keys,v,game,custom}=draft;
   const body=keys.slice(0,-3).map((key,i)=>{
     const title=gameLabel(game,key);
     return title?btn(prefix+'button:'+i,'Spiel '+title+' ← Taste '+labels[v.keys[i]],key===v.keys[i]?'plain':'main'):'';
   }).join('');
   const options=[option('list','Abbrechen'),option('stick','Stick anpassen'),option('save','Speichern')];
   if(custom)options.push(option('reset','Zurücksetzen'));
   panel('Controller Pro · '+game.name,'Wähle die Spieltaste und dann die gewünschte Taste deines Controllers.',
     options,'<div class="zp-list">'+body+'</div><p>'+tuneLabel(v.tune)+
     '. L bleibt Pause. Speichern gilt ab dem nächsten Spielstart. B verwirft Änderungen.</p>','padpro:list');
   if(focus)premium.focus(prefix+focus);
 }
 function pick(i){
   const {game,v,keys}=draft;
   if(!Number.isInteger(i)||i<0||i>=keys.length-3)return;
   draft.index=i;
   const body=keys.map(key=>{
     const prior=v.keys.indexOf(key);
     const previous=prior<keys.length-3&&gameLabel(game,keys[prior]);
     const suffix=prior===i?' ✓':previous?' · tauscht mit '+previous:' · frei';
     return btn(prefix+'assign:'+key,labels[key]+suffix,prior===i?'main':'plain');
   }).join('');
   const back='edit:'+i;
   panel('Spieltaste '+gameLabel(game,keys[i]),'Die Zuordnung folgt deiner globalen Controller-Belegung. Bereits verwendete Tasten werden getauscht.',
     [option(back,'Zurück')],'<div class="zp-list">'+body+'</div>','padpro:'+back);
   premium.focus(prefix+'assign:'+v.keys[i]);
 }
 function stick(focus='dead-minus'){
   const v=draft.v;
   const rows=[['dead','Totzone'],['sens','Empfindlichkeit']].map(([key,title])=>
     ['minus','plus'].map((change,i)=>btn(prefix+key+'-'+change,title+(i?' +':' −'),'plain')).join('')).join('');
   const form=panel('Stick anpassen','Mehr Totzone hilft gegen Driften. Eine höhere Empfindlichkeit lässt den Stick früher reagieren.',
     [option('edit:stick','Zurück zu den Tasten'),option('device','Global nutzen')],
     '<div class="zp-name">'+tuneLabel(v.tune)+'</div><div class="zp-list">'+rows+
     '</div><p data-pad-preview></p><p>Vorschau · Linker Stick. Änderungen im Tastenmenü speichern.</p>','padpro:edit:stick');
   premium.focus(prefix+focus);
   const label=form.querySelector('[data-pad-preview]');
   function update(){
     if(!form.isConnected)return;
     const a=window.ZPad.previewStick(v.tune);
     const value=a?'X '+Math.round(a.lx*100)+' % · Y '+Math.round(a.ly*100)+' %':'Drücke eine Taste auf dem Controller.';
     if(label.textContent!==value)label.textContent=value;
     requestAnimationFrame(update);
   }
   update();
 }
 function persist(reset){
   const {slot,game,v,keys}=draft;
   if(!valid(v,keys))return;
   const stored=load(slot);
   if(reset||(!v.tune&&v.keys.every((key,i)=>key===keys[i])))delete stored[game.id];
   else stored[game.id]=v;
   try{
     if(Object.keys(stored).length)localStorage.setItem(storage(slot),JSON.stringify(stored));
     else localStorage.removeItem(storage(slot));
     if(JSON.stringify(load(slot)[game.id])!==JSON.stringify(stored[game.id]))throw Error();
   }catch{return show('Einstellungen konnten nicht gespeichert werden.')}
   const i=rows.indexOf(game);
   list(page,stored[game.id]?'Gespeichert. Gilt ab dem nächsten Spielstart.':'Globale Einstellungen ab dem nächsten Spielstart.');
   if(rows[i]?.id===game.id)premium.focus(prefix+'pick:'+i);
 }
 function action(key){
   const [,op,value]=key.split(':'), i=Number(value);
   if(!op||!premium.active())return list();
   if(owner!==modal.firstChild||!owner?.isConnected)return;
   if(op==='list')return list(page);
   if(op==='page'&&Number.isInteger(i))return list(i);
   if(op==='pick')return open(rows[i]);
   if(!draft||draft.slot!==premiumSlot)return list();
   const {v,game,index}=draft;
   if(op==='edit')return editor(value==='stick'?'stick':'button:'+i);
   if(op==='button')return pick(i);
   if(op==='assign'&&v.keys.includes(value)&&Number.isInteger(index)){
     const prior=v.keys.indexOf(value);
     [v.keys[prior],v.keys[index]]=[v.keys[index],v.keys[prior]];
     return editor('button:'+index);
   }
   if(op==='stick')return stick();
   if(op==='device'){v.tune=null;return stick('device')}
   if(/^(dead|sens)-(plus|minus)$/.test(op)){
     const [field,change]=op.split('-');
     v.tune??=window.ZPad.previewStick(null)?.defaults||{dead:12,sens:100};
     const [lo,hi,step]=field==='dead'?[0,40,2]:[50,200,5];
     v.tune[field]=Math.min(hi,Math.max(lo,v.tune[field]+(change==='plus'?step:-step)));
     return stick(op);
   }
   if(op==='save')return persist(false);
   if(op==='reset')return panel('Einstellungen entfernen?',game.name+' verwendet dann wieder die globale Belegung und die globalen Stick-Werte.',
     [option('edit:0','Abbrechen'),option('clear','Entfernen')],'','padpro:edit:0');
   if(op==='clear'&&owner.querySelector('[data-action="premium:padpro:clear"]'))persist(true);
 }
 return {action};
})();
