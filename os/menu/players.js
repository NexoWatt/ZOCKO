// The native Wii helper sends one short F8 chord per change, with a digit
// for each currently held button. An empty chord releases everything.
(()=>{
 // Minus, up, down, left, right, A, B, 1, 2, Plus (see nintendo.WII_KEYS).
 const upright=[null,'up','down','left','right','a','b','b','a',null];
 const sideways=['select','left','right','down','up','a','menu','b','a','start'];
 const held=new Map();
 let incoming=null;
 function apply(buttons){
   const game=window.Retro?.active;
   const layout=game&&!document.querySelector('#console .pausepanel:not([hidden])')?sideways:upright;
   // Remember each press's original meaning across pause, resume and game
   // changes. Releasing one of two aliases must not release the other one.
   const same=key=>[...held.values()].some(entry=>entry.game===game&&entry.key===key);
   for(const [button,entry] of held){
     if(buttons.has(button))continue;
     held.delete(button);
     if(game&&entry.game===game&&entry.key&&!same(entry.key))game.key(entry.key,false);
   }
   for(const button of buttons){
     if(held.has(button))continue;
     const key=layout[button],duplicate=same(key);
     held.set(button,{game,key});
     if(!key||duplicate)continue;
     if(game)game.key(key,true);
     else{
       // Preserve the launcher’s existing arrow/Enter/Escape handling,
       // including text fields, without sending those keys to other windows.
       const k={up:'ArrowUp',down:'ArrowDown',left:'ArrowLeft',right:'ArrowRight',a:'Enter',b:'Escape'}[key];
       for(const type of ['keydown','keyup'])
         (document.activeElement||document.body).dispatchEvent(new KeyboardEvent(type,{key:k,bubbles:true,cancelable:true}));
     }
   }
 }
 function reset(){incoming=null;apply(new Set())}
 function receive(e){
   if(!e.isTrusted)return;
   if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey){
     if(incoming||held.size)reset();
     return;
   }
   const down=e.type==='keydown';
   if(e.code==='F8'){
     e.preventDefault();e.stopImmediatePropagation();
     if(down){if(!e.repeat)incoming=new Set()}
     else if(incoming){const buttons=incoming;incoming=null;apply(buttons)}
   }else if(incoming&&/^Digit[0-9]$/.test(e.code)){
     e.preventDefault();e.stopImmediatePropagation();
     if(down)incoming.add(Number(e.code[5]));
   }
 }
 for(const event of ['keydown','keyup'])window.addEventListener(event,receive,true);
 window.addEventListener('blur',reset);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)reset()});
})();

const osPlayers=(()=>{
 let players=[],ticket=0,rescan=0,retry=0,singlePad=false;
 const connected=p=>p&&p.connected!==false;
 function set(list){
   if(!Array.isArray(list))return;
   players=list;
   singlePad=list.length===1&&list[0].kind==='gamepad';
   ticket++;
 }
 async function refresh(){
   const request=++ticket;
   try{
     const data=await hostAPI('os',{action:'players'});
     if(request===ticket&&data?.ok)set(data.players);
   }catch{}
 }
 function change(){
   singlePad=false; // Never use the previous device count during hotplug.
   clearTimeout(rescan);
   refresh();
   rescan=setTimeout(refresh,850);
 }
 for(const event of ['gamepadconnected','gamepaddisconnected','focus'])window.addEventListener(event,change);
 // Chromium's indices and the evdev device numbers are different. Prefer
 // hardware IDs and rank identical devices by input order, never by label.
 function allowed(pad,list){
   const master=players.find(p=>p.slot===1);
   if(!master)return pad===list.find(connected);
   if(master.kind==='wii')return false; // nintendo.py forwards this remote as keys
   const matches=p=>{
     if(!connected(p))return false;
     const id=/Vendor:\s*([0-9a-f]{4})\s+Product:\s*([0-9a-f]{4})/i.exec(p.id||'');
     return id&&parseInt(id[1],16)===master.vendor&&parseInt(id[2],16)===master.product;
   };
   const same=list.filter(matches);
   const earlier=players.filter(p=>p.vendor===master.vendor&&p.product===master.product&&p.order<master.order).length;
   if(same.length)return pad===same[earlier];
   // A translated ID is unambiguous only with one gamepad on both sides.
   if(singlePad&&connected(pad)&&list.filter(connected).length===1)return pad===list.find(connected);
   // A secondary pad can be visible to Chromium before player 1 presses a button.
   if(list.some(p=>connected(p)&&/Vendor:\s*[0-9a-f]{4}\s+Product:/i.test(p.id||'')))return false;
   const rank=players.filter(p=>p.kind!=='wii'&&p.order<master.order).length;
   return pad===list.filter(connected)[rank];
 }
 window.zockoMenuPad=(pad,list)=>{
   if(allowed(pad,list))return true;
   // Some Remotes emit no browser disconnect. Recheck on attempted
   // control, without polling either sysfs or the launcher when idle.
   const now=performance.now();
   if(now>retry&&pad.buttons?.some(b=>b?.pressed)){
     retry=now+2000;
     refresh();
   }
   return false;
 };
 return {set,refresh,players:()=>players};
})();
