/* Physical controllers only. Touch controls and the keyboard keep their own bindings. */
(() => {
 'use strict';
 const standard=['a','b','x','y','l','r','lt','rt','select','start','ls','rs','up','down','left','right'];
 const names={
   a:'A · Bestätigen',b:'B · Zurück',up:'↑ Oben',down:'↓ Unten',left:'← Links',right:'→ Rechts',
   start:'Start',select:'Select',x:'X',y:'Y',l:'L · Schulter links',r:'R · Schulter rechts',
   lt:'LT · Auslöser links',rt:'RT · Auslöser rechts',ls:'LS · Linker Stick drücken',rs:'RS · Rechter Stick drücken'
 };
 const order=Object.keys(names);
 const arrows=new Set(['up','down','left','right']);
 const stick=new Map([['axis0-','left'],['axis0+','right'],['axis1-','up'],['axis1+','down']]);
 const storage='zocko.pad.v1.';
 const validRaw=s=>typeof s==='string'&&(standard.includes(s)||/^(btn\d{1,3}|axis\d{1,3}[+-])$/.test(s));

 // Store only user choices. Swapping two controls keeps even partial setups navigable.
 function bindings(web,choices){
   const map=new Map(web?stick:[]);
   const primary=new Map();
   standard.forEach((key,i)=>{
     const raw=web?'btn'+i:key;
     map.set(raw,key);
     primary.set(key,raw);
   });
   for(const [raw,key] of choices){
     const old=map.get(raw), prior=primary.get(key);
     if(old&&old!==key&&raw===primary.get(old)){
       map.set(prior,old);
       primary.set(old,prior);
     }
     map.set(raw,key);
     primary.set(key,raw);
   }
   return map;
 }
 function load(id){
   try{
     const rows=JSON.parse(localStorage.getItem(storage+id));
     if(Array.isArray(rows)&&rows.length<=order.length&&rows.every(row=>
       Array.isArray(row)&&row.length===2&&validRaw(row[0])&&standard.includes(row[1]))&&
       new Set(rows.map(r=>r[0])).size===rows.length&&new Set(rows.map(r=>r[1])).size===rows.length)return rows;
   }catch{}
   return [];
 }
 function create({android,down,up,dialog,close,show,isGame=()=>false,isTest=()=>false}){
   const slots=new Map();
   let last=null,wizard=null,repeat=null,frame=0,asleep=document.hidden;
   function device(slot,id,label,web){
     let d=slots.get(slot);
     if(d&&d.id!==id){disconnect(slot);d=null}
     if(!d){
       const choices=load(id);
       d={id,label,web,choices,map:bindings(web,choices),held:new Map(),rest:[],first:true};
       slots.set(slot,d);
     }
     return d;
   }
   const current=()=>last||slots.values().next().value;
   const held=key=>[...slots.values()].some(d=>[...d.held.values()].includes(key));
   function stopRepeat(){
     if(repeat)clearTimeout(repeat.timer);
     repeat=null;
   }
   function repeating(key){
     stopRepeat();
     if(isGame()||isTest()||wizard?.step==='listen')return;
     const task={key};
     repeat=task;
     function tick(){
       if(repeat!==task)return;
       if(asleep||!held(key)||isGame()||isTest()||wizard?.step==='listen')return stopRepeat();
       down(key);
       if(repeat===task)task.timer=setTimeout(tick,110);
     }
     task.timer=setTimeout(tick,390);
   }
   function lift(d,raw){
     const key=d.held.get(raw);
     d.held.delete(raw);
     if(key&&!held(key)){
       if(repeat?.key===key)stopRepeat();
       up(key);
     }
     if(wizard?.lock===raw&&wizard.pad===d)wizard.lock=null;
   }
   function press(d,raw){
     if(asleep||d.held.has(raw))return;
     last=d;
     if(wizard?.step==='listen'){
       d.held.set(raw,null);
       if(!wizard.pad)wizard.pad=d;
       if(wizard.pad!==d||wizard.lock)return;
       wizard.lock=raw;
       if(wizard.rows.some(r=>r[0]===raw))return review();
       wizard.rows.push([raw,order[wizard.index]]);
       return next();
     }
     const map=wizard?.step==='review'&&wizard.pad===d?wizard.preview:d.map;
     const key=map.get(raw);
     if(!key){d.held.set(raw,null);return}
     const busy=held(key);
     d.held.set(raw,key);
     if(busy)return;
     // Synthetic padKey calls in the browser may represent single taps without a key-up.
     if(arrows.has(key)&&(d.web||android))repeating(key);
     down(key);
   }
   function input(raw,pressed,profile){
     if(!validRaw(raw)||asleep)return;
     const token=typeof profile==='string'&&profile?profile.slice(0,160):'default';
     const id='native/'+token;
     if(!pressed){
       const d=slots.get(id);
       if(d)lift(d,raw);
       return;
     }
     const suffix=token.startsWith('android:')?' · '+token.slice(-4):'';
     const d=device(id,id,'Android-Controller'+suffix,false);
     if(d.held.has(raw)&&!isGame()&&wizard?.step!=='listen')lift(d,raw);
     press(d,raw);
   }
   function disconnect(slot){
     const d=slots.get(slot);
     if(!d)return;
     for(const raw of [...d.held.keys()])lift(d,raw);
     slots.delete(slot);
     if(last===d)last=null;
     if(wizard?.pad===d){cancel();close();show('Controller getrennt. Belegung bleibt unverändert.')}
   }
   function release(profile){
     if(typeof profile==='string')return disconnect('native/'+profile.slice(0,160));
     stopRepeat();
     for(const d of slots.values())for(const raw of [...d.held.keys()])lift(d,raw);
   }

   function readPad(d,pad){
     const keys=new Set();
     const buttons=pad.buttons||[],axes=pad.axes||[];
     for(let i=0;i<buttons.length;i++){
       const b=buttons[i];
       if(b?.pressed||(typeof b==='number'?b:b?.value)>.55)keys.add('btn'+i);
     }
     for(let i=0;i<axes.length;i++){
       const value=axes[i];
       if(!Number.isFinite(value))continue;
       // Some nonstandard analog triggers rest at -1 instead of zero.
       if(d.first)d.rest[i]=i>1&&!pad.mapping&&value<-.95?-1:0;
       const amount=d.rest[i]===-1?(value+1)/2:value;
       const raw='axis'+i+(amount<0?'-':'+');
       if(Math.abs(amount)>(d.held.has(raw)?.36:.60))keys.add(raw);
     }
     d.first=false;
     for(const raw of [...d.held.keys()])if(!keys.has(raw))lift(d,raw);
     for(const raw of keys)press(d,raw);
   }
   function poll(){
     frame=requestAnimationFrame(poll);
     if(asleep)return;
     let list;
     try{list=Array.from(navigator.getGamepads()||[])}catch{list=[]}
     const present=new Set();
     list.forEach((pad,i)=>{
       if(!pad||pad.connected===false)return;
       const slot='web/'+(pad.index??i);
       present.add(slot);
       const label=String(pad.id||'Gamepad').slice(0,200);
       const id=['web',label,pad.mapping||'',pad.buttons?.length||0,pad.axes?.length||0].join('/');
       const d=device(slot,id,label.slice(0,48),true);
       readPad(d,pad);
     });
     for(const [slot,d] of slots)if(d.web&&!present.has(slot))disconnect(slot);
   }
   function blur(){
     asleep=true;
     release();
   }
   function focus(){asleep=document.hidden}
   function visibility(){if(document.hidden)blur();else focus()}
   function unplug(e){if(!android&&e.gamepad)disconnect('web/'+e.gamepad.index)}
   window.addEventListener('blur',blur);
   window.addEventListener('focus',focus);
   window.addEventListener('gamepaddisconnected',unplug);
   document.addEventListener('visibilitychange',visibility);
   if(!android&&typeof navigator.getGamepads==='function')frame=requestAnimationFrame(poll);

   // Changes stay in memory until the user explicitly saves the preview.
   const abort=['pad:abort','Abbrechen'];
   function cancel(){
     if(wizard)stopRepeat();
     wizard=null;
   }
   function setup(){
     stopRepeat();
     const d=current();
     wizard={step:'home',pad:d};
     const intro=d?d.label+' · '+(d.choices.length?'Eigene Belegung':'Standardbelegung'):
       'Verbinde deinen Controller und drücke eine Taste.';
     dialog('Tasten belegen',intro+' Die Belegung gilt für ZOCKO und die eingebauten Spiele. Externe Apps haben eigene Einstellungen.',
       [['pad:start','Einrichten'],['pad:reset','Standard'],abort],'');
   }
   function listen(){
     if(wizard.index>=order.length)return review();
     wizard.step='listen';
     const label=names[order[wizard.index]];
     const prompt=wizard.rows.length?'Drücke die gewünschte Taste oder wiederhole eine belegte Taste, um abzuschließen.':
       'Drücke die gewünschte Taste am Controller. Fehlende Tasten kannst du überspringen.';
     const actions=[['pad:skip','Überspringen']];
     if(wizard.index)actions.push(['pad:undo','Zurück']);
     if(wizard.rows.length)actions.push(['pad:finish','Fertig']);
     actions.push(abort);
     dialog('Taste '+(wizard.index+1)+' von '+order.length,prompt,actions,
       '<div class="testkey" aria-live="polite">'+label+'</div>');
   }
   function next(){wizard.index++;listen()}
   function review(){
     if(!wizard.rows.length)return setup();
     wizard.step='review';
     wizard.preview=bindings(wizard.pad.web,wizard.rows);
     const actions=[['pad:save','Speichern']];
     if(wizard.index<order.length)actions.push(['pad:continue','Weiter']);
     actions.push(['pad:undo','Zurück'],abort);
     const summary=wizard.rows.map(([raw,key])=>{
       const label=raw.startsWith('btn')?'Taste '+raw.slice(3):raw.replace('axis','Achse ').toUpperCase();
       return label+' → '+key.toUpperCase();
     });
     dialog('Belegung prüfen',wizard.pad.label+' · '+summary.join('   ·   '),actions,'');
   }
   function apply(rows){
     const d=wizard.pad;
     if(!d)return;
     try{
       if(rows.length)localStorage.setItem(storage+d.id,JSON.stringify(rows));
       else localStorage.removeItem(storage+d.id);
     }catch{
       show('Speichern fehlgeschlagen. Prüfe den lokalen Speicher.');
       return;
     }
     for(const pad of slots.values())if(pad.id===d.id){
       pad.choices=rows;pad.map=bindings(pad.web,rows);
     }
     cancel();close();show(rows.length?'Tastenbelegung gespeichert.':'Standardbelegung wiederhergestellt.');
   }
   function act(action){
     if(!wizard)return;
     switch(action){
       case 'pad:start':
         stopRepeat();
         wizard={step:'listen',index:0,rows:[],pad:null,lock:null};
         return listen();
       case 'pad:skip':return next();
       case 'pad:undo':
         if(wizard.index)wizard.index--;
         wizard.rows=wizard.rows.filter(row=>row[1]!==order[wizard.index]);
         return listen();
       case 'pad:finish':return review();
       case 'pad:continue':return listen();
       case 'pad:save':return apply(wizard.rows);
       case 'pad:reset':
         wizard.pad=current();
         if(!wizard.pad)return show('Drücke zuerst eine Taste am Controller.');
         wizard.step='confirm';
         return dialog('Standard wiederherstellen?',wizard.pad.label+' erhält wieder die ursprüngliche Belegung.',
           [abort,['pad:restore','Zurücksetzen']],'');
       case 'pad:restore':return apply([]);
       case 'pad:abort':cancel();return close();
     }
   }
   function destroy(){
     cancelAnimationFrame(frame);release();cancel();
     window.removeEventListener('blur',blur);
     window.removeEventListener('focus',focus);
     window.removeEventListener('gamepaddisconnected',unplug);
     document.removeEventListener('visibilitychange',visibility);
   }
   return {setup,act,cancel,input,release,destroy};
 }
 window.ZPad={create};
})();
