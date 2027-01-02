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
 const analogStorage='zocko.sticks.v1.';
 const defaults={dead:12,sens:100};
 const neutral={lx:0,ly:0,rx:0,ry:0,lt:0,rt:0};
 const validRaw=s=>typeof s==='string'&&(standard.includes(s)||/^(btn\d{1,3}|axis\d{1,3}[+-])$/.test(s));

 function calibration(id){
   try{
     const {dead,sens}=JSON.parse(localStorage.getItem(analogStorage+id));
     if(Number.isInteger(dead)&&dead>=0&&dead<=40&&Number.isInteger(sens)&&sens>=50&&sens<=200)
       return {dead,sens};
   }catch{}
   return {...defaults};
 }
 // Radial dead zone preserves diagonal angles. The response curve retains full
 // travel at every sensitivity and stays independent of digital menu navigation.
 function calibrated([lx,ly,rx,ry,lt,rt],{dead,sens}){
   function scale(x,y){
     const r=Math.hypot(x,y),limit=dead/100;
     return r<=limit?0:Math.pow((Math.min(1,r)-limit)/(1-limit),100/sens)/r;
   }
   const l=scale(lx,ly),r=scale(rx,ry);
   return {lx:lx*l,ly:ly*l,rx:rx*r,ry:ry*r,lt,rt};
 }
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
 function create({android,down,up,dialog,close,show,isGame=()=>false,isTest=()=>false,isMenu=()=>false,isPCMenu=()=>false}){
   const slots=new Map();
   const webPads=!android&&typeof navigator.getGamepads==='function';
   let last=null,wizard=null,repeat=null,frame=null,asleep=true;
   function device(slot,id,label,web,number){
     let d=slots.get(slot);
     if(d&&d.id!==id){disconnect(slot);d=null}
     if(!d){
       const choices=load(id);
       // Browser indices distinguish connected pads only for this session.
       // Keep both saved settings keyed by the original device profile.
       const tag=web?'Browser-Pad '+number:'';
       d={id,label:web?tag+' · '+label:label,tag,web,choices,map:bindings(web,choices),held:new Map(),rest:[],first:true,
         tune:calibration(id),raw:[0,0,0,0,0,0],axes:neutral,triggerSeen:[false,false]};
       slots.set(slot,d);
       if(wizard?.step==='test')drawTest();
       profileHint();
     }
     return d;
   }
   const current=()=>last||slots.values().next().value;
   function read(index){
     const d=index===undefined?current():[...slots.values()][index];
     if(asleep||!d)return {...neutral};
     const v={...d.axes};
     if(!d.choices.length)return v;
     // Never issue an extra analog command for a direction reassigned to a
     // button. The button mapping still goes through the normal digital path.
     for(const [i,name] of ['lx','ly','rx','ry'].entries()){
       const axis='axis'+i+(v[name]<0?'-':'+'),key=stick.get(axis);
       if(d.map.get(!d.web&&key?key:axis)!==key)v[name]=0;
     }
     v.lt=v.rt=0;
     for(const name of ['lt','rt']){
       const key=d.map.get(d.web?'btn'+standard.indexOf(name):name);
       if(key==='lt'||key==='rt')v[key]=d.axes[name];
     }
     return v;
   }
   function sample(d,values){
     let changed=false;
     for(let i=0;i<6;i++){
       const value=Number.isFinite(values[i])?Math.min(1,Math.max(i<4?-1:0,values[i])):0;
       if(d.raw[i]!==value){d.raw[i]=value;changed=true}
     }
     if(!changed)return;
     const v=d.axes=calibrated(d.raw,d.tune);
     if(v.lx||v.ly||v.rx||v.ry||v.lt>.02||v.rt>.02)last=d;
     if(wizard?.step==='test'||wizard?.step==='tune')drawTest();
   }
   const held=key=>[...slots.values()].some(d=>[...d.held.values()].includes(key));
   function stopRepeat(){
     if(repeat)clearTimeout(repeat.timer);
     repeat=null;
   }
   function repeating(key){
     stopRepeat();
     if(isGame()||isTest()||wizard?.step==='listen')return;
     // Directional holds only. A single tap still fires immediately.
     // Never carry accelerated navigation into a popup or another app.
     const fast=menuVisible()&&isPCMenu();
     const task={key};
     repeat=task;
     function tick(){
       if(repeat!==task)return;
       if(asleep||!held(key)||isGame()||isTest()||wizard?.step==='listen')return stopRepeat();
       if(fast&&!menuVisible())return stopRepeat();
       down(key);
       if(repeat===task)task.timer=setTimeout(tick,fast?90:110);
     }
     task.timer=setTimeout(tick,fast?290:390);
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
     if(wizard?.step==='tune'&&wizard.pad!==d){d.held.set(raw,null);return}
     last=d;
     if(wizard?.step==='test')drawTest();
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
     if(wizard?.step==='test'&&key==='start'){
       d.held.set(raw,null);return tune();
     }
     if(wizard?.step==='tune'){
       d.held.set(raw,null);
       const action={l:'dead-',r:'dead+',x:'sens-',y:'sens+',a:'keep',b:'abort',select:'defaults'}[key];
       if(action)act('pad:'+action);
       return;
     }
     const busy=held(key);
     d.held.set(raw,key);
     if(busy)return;
     // Synthetic padKey calls in the browser may represent single taps without a key-up.
     if(arrows.has(key)&&(d.web||android))repeating(key);
     down(key);
   }
   function native(profile,create){
     const token=typeof profile==='string'&&profile?profile.slice(0,160):'default';
     const slot='native/'+token;
     if(!create)return slots.get(slot);
     // Android supplies a transient device ID after '#'. Never persist that suffix.
     const stable=token.replace(/#-?\d+$/,'');
     const suffix=token.startsWith('android:')?' · '+stable.slice(8).slice(-4):'';
     return device(slot,'native/'+stable,'Android-Controller'+suffix,false);
   }
   function nativeAxes(profile,values){
     if(asleep||!Array.isArray(values)||values.length!==6)return;
     const d=native(profile,true);
     for(let i=0;i<2;i++){
       if(values[i+4]>0)d.triggerSeen[i]=true;
       else if(!d.triggerSeen[i]&&d.held.has(i?'rt':'lt'))values[i+4]=1;
     }
     sample(d,values);
   }
   function input(raw,pressed,profile){
     if(!validRaw(raw)||asleep)return;
     const d=native(profile,pressed);
     if(!d)return;
     // On digital-only pads an LT/RT button supplies zero or full travel.
     if(raw==='lt'||raw==='rt'){
       const i=raw==='lt'?0:1;
       if(!d.triggerSeen[i]){
         const values=d.raw.slice();
         values[4+i]=pressed?1:0;sample(d,values);
       }
     }
     if(!pressed){
       return lift(d,raw);
     }
     if(d.held.has(raw)&&!isGame()&&wizard?.step!=='listen')lift(d,raw);
     press(d,raw);
   }
   function disconnect(slot){
     const d=slots.get(slot);
     if(!d)return;
     for(const raw of [...d.held.keys()])lift(d,raw);
     slots.delete(slot);
     if(last===d)last=null;
     if(wizard?.pad===d){cancel();close();show('Controller getrennt. Einstellungen bleiben unverändert.')}
     if(wizard?.step==='test')drawTest();
     profileHint();
   }
   function release(profile){
     if(typeof profile==='string')return disconnect('native/'+profile.slice(0,160));
     stopRepeat();
     for(const d of slots.values()){
       for(const raw of [...d.held.keys()])lift(d,raw);
       d.raw.fill(0);d.axes=neutral;
     }
     if(wizard?.step==='test'||wizard?.step==='tune')drawTest();
   }

   function resting(d,buttons,axes){
     // Standard pads use at most four stick axes. Compare live values,
     // not timestamps or objects that the browser may reuse in place.
     if(d.first||d.held.size||axes.length>4||d.raw[4]||d.raw[5]||
        wizard||!isPCMenu()||isGame()||isTest())return false;
     for(let i=0;i<axes.length;i++)if(axes[i]!==d.raw[i])return false;
     for(let i=0;i<buttons.length;i++){
       const b=buttons[i];
       if(b?.pressed||(typeof b==='number'?b:b?.value))return false;
     }
     return true;
   }
   function readPad(d,pad){
     const buttons=pad.buttons||[],axes=pad.axes||[];
     if(pad.mapping==='standard'&&resting(d,buttons,axes))return;
     const keys=new Set();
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
     const trigger=b=>typeof b==='number'?b:(b?.value??(b?.pressed?1:0));
     // Unmapped axes resting at -1 are often triggers. Preserve their original
     // digital bindings while avoiding a spurious full right-stick deflection.
     sample(d,[axes[0],axes[1],d.rest[2]===-1?0:axes[2],d.rest[3]===-1?0:axes[3],
       trigger(buttons[6]),trigger(buttons[7])]);
     d.first=false;
     for(const raw of [...d.held.keys()])if(!keys.has(raw))lift(d,raw);
     for(const raw of keys)press(d,raw);
   }
   function samplePads(){
     let list;
     try{list=Array.from(navigator.getGamepads()||[])}catch{list=[]}
     const present=new Set();
     list.forEach((pad,i)=>{
       if(!pad||pad.connected===false)return;
       const index=pad.index??i,slot='web/'+index;
       present.add(slot);
       // The Pro bridge uses inputN for live routing only. Reconnecting
       // must not discard calibration or create an unbounded set of profiles.
       const label=String(pad.id||'Gamepad').slice(0,200)
         .replace(/^ZOCKO Pro Controller [0-9]+(?= \((?:STANDARD GAMEPAD )?Vendor: 045e Product: 028e\)$|$)/,'ZOCKO Pro Controller');
       const id=['web',label,pad.mapping||'',pad.buttons?.length||0,pad.axes?.length||0].join('/');
       const d=device(slot,id,label.slice(0,48),true,index+1);
       readPad(d,pad);
     });
     for(const [slot,d] of slots)if(d.web&&!present.has(slot))disconnect(slot);
     // Even a pad temporarily rejected by seat assignment needs every
     // frame. Only a genuinely empty browser inventory may go idle.
     if(!present.size&&!list.some(p=>p&&p.connected!==false))return null;
     return present.size;
   }
   let lastFrame=null,between=null,probe=null;
   function cancelBetween(){
     if(between!==null)clearTimeout(between);
     between=null;
   }
   function menuVisible(){
     return !asleep&&!wizard&&!document.hidden&&document.hasFocus?.()!==false&&
       typeof window.zockoMenuPad==='function'&&isMenu()&&!isTest()&&!isGame();
   }
   function wake(event){
     if(probe===null)return;
     clearTimeout(probe);probe=null;
     if(document.hidden||document.hasFocus?.()===false)return blur();
     // A first button press can itself expose the gamepad. Read now,
     // then allow a frame for browsers that deliver the event first.
     poll(null,event?.type==='gamepadconnected');
   }
   function poll(stamp,hotplug=false){
     if(asleep)return;
     frame=null;
     cancelBetween();
     const slow=lastFrame!==null&&stamp-lastFrame>=24;
     lastFrame=stamp;
     try{
       const count=samplePads();
       if(count===null&&!hotplug&&frame===null&&menuVisible()&&isPCMenu()){
         // No continuous compositor wakeups on an empty PC home screen.
         // The timer is a backstop for a missed connection event.
         lastFrame=null;
         probe=setTimeout(wake,200);
       }else if(count&&slow&&menuVisible()){
         // At 30 Hz a quick tap can fall entirely between paints.
         between=setTimeout(()=>{
           between=null;
           if(menuVisible())samplePads();
         },16);
       }
     }finally{
       if(!asleep&&frame===null&&probe===null)frame=requestAnimationFrame(poll);
     }
   }
   function blur(){
     asleep=true;
     cancelBetween();lastFrame=null;
     if(probe!==null){clearTimeout(probe);probe=null}
     if(frame!==null){cancelAnimationFrame(frame);frame=null}
     release();
   }
   // An X11 launcher can remain visible underneath the streaming window.
   // Keep one polling loop only while focused. Android delivers native events.
   function focus(){
     if(document.hidden||(webPads&&document.hasFocus?.()===false))return blur();
     asleep=false;
     if(webPads&&frame===null&&probe===null)frame=requestAnimationFrame(poll);
   }
   function unplug(e){if(!android&&e.gamepad)disconnect('web/'+e.gamepad.index)}
   window.addEventListener('blur',blur);
   window.addEventListener('focus',focus);
   window.addEventListener('gamepadconnected',wake);
   window.addEventListener('gamepaddisconnected',unplug);
   document.addEventListener('visibilitychange',focus);
   focus();

   // Changes stay in memory until the user explicitly saves the preview.
   const abort=['pad:abort','Abbrechen'];
   function cancel(){
     if(wizard)stopRepeat();
     wizard=null;
   }
   function panel(title,text,actions,extra=''){
     dialog(title,text,actions,extra);
     wizard.message=document.querySelector('#popup .dialog>p');
     wizard.text=text;
     profileHint();
   }
   function profileHint(){
     if(!wizard?.message)return;
     const d=wizard.pad||current();
     const count=d?.web?[...slots.values()].filter(p=>p.id===d.id).length:0;
     const text=wizard.text+(count>1?' '+count+' Pads teilen dieses Profil.':'');
     if(wizard.message.textContent!==text)wizard.message.textContent=text;
   }
   function test(){
     stopRepeat();
     wizard={step:'test'};
     panel('Controller testen','Bewege beide Sticks und drücke die Auslöser. Start öffnet die Einstellungen.',
       [['pad:tune','Sticks anpassen'],['dismiss','Schließen · B']],
       monitor()+'<div class="testkey" aria-live="polite">Drücke eine Taste …</div>');
     connectTest();
   }
   function monitor(){
     return '<div class="pad-meter">'+['L','R'].map(name=>
       '<div><div class="pad-disc"><i></i></div><div class="pad-values">'+
       '<div class="pad-reading"><b>'+name+' · Stick</b><small></small></div><span></span><label>'+name+'T <output></output></label>'+
       '<div class="pad-track"><i></i></div></div></div>').join('')+
       '</div><small class="pad-label"><span></span><span></span></small>';
   }
   function connectTest(){
     const root=document.querySelector('#popup .dialog');
     // Keep the native keyboard activation of focused buttons in this test dialog.
     root.addEventListener('keydown',e=>{
       if(e.target.matches('button')&&(e.key==='Enter'||e.key===' '))e.stopPropagation();
     });
     wizard.meters=[...root.querySelectorAll('.pad-meter>div')].map(box=>({
       stick:box.querySelector('.pad-disc i'),value:box.querySelector('span'),raw:box.querySelector('.pad-reading small'),
       bar:box.querySelector('.pad-track i'),trigger:box.querySelector('output')
     }));
     [wizard.name,wizard.caption]=root.querySelectorAll('.pad-label span');
     drawTest();
   }
   function drawTest(){
     if(!wizard?.meters)return;
     const d=wizard.pad||current(),settings=wizard.preview||d?.tune;
     const v=!d?neutral:wizard.preview?calibrated(d.raw,settings):d.axes;
     const percent=x=>Math.round(x*100)+' %';
     const name=d?.label||'Noch kein Controller verbunden';
     if(wizard.name.textContent!==name){
       wizard.name.textContent=name;
       profileHint();
     }
     const caption=d?'Totzone '+settings.dead+' % · Empfindlichkeit '+settings.sens+' %':'';
     if(wizard.caption.textContent!==caption)wizard.caption.textContent=caption;
     for(const [i,m] of wizard.meters.entries()){
       const x=i?v.rx:v.lx,y=i?v.ry:v.ly,t=i?v.rt:v.lt;
       // Only the open diagnostic panel needs raw stick displacement.
       // Keep the game and calibration preview on the adjusted coordinates.
       const raw=d?'Roh '+percent(Math.min(1,Math.hypot(d.raw[2*i],d.raw[2*i+1]))):'';
       if(m.raw.textContent!==raw)m.raw.textContent=raw;
       m.stick.style.left=(50+x*42)+'%';m.stick.style.top=(50+y*42)+'%';
       m.bar.style.transform='scaleX('+t+')';
       const text='X '+Math.round(x*100)+' · Y '+Math.round(y*100);
       if(m.value.textContent!==text)m.value.textContent=text;
       if(m.trigger.textContent!==percent(t))m.trigger.textContent=percent(t);
     }
   }
   function tune(){
     const pad=current();
     if(!pad)return show('Drücke zuerst eine Taste am Controller.');
     wizard={step:'tune',pad,preview:{...pad.tune}};
     const row=(title,key,minus,plus)=>
       '<div><button class="plain" data-action="pad:'+key+'-" aria-label="'+title+' senken">'+minus+' −</button>'+
       '<span>'+title+'</span><button class="plain" data-action="pad:'+key+'+" aria-label="'+title+' erhöhen">+ '+plus+'</button></div>';
     panel('Sticks anpassen','Eine größere Totzone gleicht leichtes Abdriften in ZOCKO aus.',
       [['pad:keep','Speichern · A'],['pad:defaults','Standard'],['pad:abort','Abbrechen · B']],
       monitor()+'<div class="pad-tune">'+row('Totzone','dead','L','R')+row('Empfindlichkeit','sens','X','Y')+
       '</div><div class="testkey" hidden></div>');
     connectTest();
   }
   function adjust(action){
     const {pad,preview}=wizard;
     switch(action){
       case 'pad:dead-':preview.dead=Math.max(0,preview.dead-2);break;
       case 'pad:dead+':preview.dead=Math.min(40,preview.dead+2);break;
       case 'pad:sens-':preview.sens=Math.max(50,preview.sens-5);break;
       case 'pad:sens+':preview.sens=Math.min(200,preview.sens+5);break;
       case 'pad:defaults':Object.assign(preview,defaults);break;
       case 'pad:abort':return close();
       case 'pad:keep':
         try{localStorage.setItem(analogStorage+pad.id,JSON.stringify(preview))}
         catch{return show('Stick-Einstellungen konnten nicht gespeichert werden.')}
         for(const d of slots.values())if(d.id===pad.id){
           d.tune={...preview};d.axes=calibrated(d.raw,d.tune);
         }
         close();return show('Stick-Einstellungen gespeichert.');
     }
     drawTest();
   }
   function setup(){
     stopRepeat();
     const d=current();
     wizard={step:'home',pad:d};
     const intro=d?d.label+' · '+(d.choices.length?'Eigene Belegung':'Standardbelegung'):
       'Verbinde deinen Controller und drücke eine Taste.';
     panel('Tasten belegen',intro+' Die Belegung gilt für ZOCKO und die eingebauten Spiele. Externe Apps haben eigene Einstellungen.',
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
     const tag=wizard.pad?.tag;
     panel((tag?tag+' · ':'')+'Taste '+(wizard.index+1)+' von '+order.length,prompt,actions,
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
     panel('Belegung prüfen',wizard.pad.label+' · '+summary.join('   ·   '),actions);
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
     if(wizard.step==='tune')return adjust(action);
     if(wizard.step==='test')return action==='pad:tune'&&tune();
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
         return panel('Standard wiederherstellen?',wizard.pad.label+' erhält wieder die ursprüngliche Belegung.',
           [abort,['pad:restore','Zurücksetzen']],'');
       case 'pad:restore':return apply([]);
       case 'pad:abort':cancel();return close();
     }
   }
   function destroy(){
     window.removeEventListener('blur',blur);
     window.removeEventListener('focus',focus);
     window.removeEventListener('gamepadconnected',wake);
     window.removeEventListener('gamepaddisconnected',unplug);
     document.removeEventListener('visibilitychange',focus);
     blur();cancel();
     if(window.padAxes===nativeAxes)delete window.padAxes;
     if(window.padRelease===release)delete window.padRelease;
     if(window.ZPad.read===read)delete window.ZPad.read;
   }
   window.padAxes=nativeAxes;
   window.padRelease=release;
   window.ZPad.read=read;
   return {setup,test,act,cancel,input,release,read,destroy};
 }
 window.ZPad={create};
})();
