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
 let players=[],ticket=0,rescan=0,retry=0,singlePad=false,known=false,route=null;
 const connected=p=>p&&p.connected!==false;
 const output=p=>/^ZOCKO Player [1-4](?: \((?:STANDARD GAMEPAD )?Vendor: 045e Product: 028e\))?$/i.test(p?.id||'');
 function set(list,notify=false){
   if(!Array.isArray(list))return;
   const previous=players;
   players=list;
   route=null;
   known=true;
   singlePad=list.length===1&&list[0].kind!=='wii';
   ticket++;
   if(notify&&modal.hidden&&osFocused()&&!window.Retro?.active&&!window.jetInput&&!portal.game()){
     const joined=list.find(p=>p.slot&&!previous.some(old=>old.id===p.id));
     const master=list.find(p=>p.slot===1&&!previous.some(old=>old.id===p.id&&old.slot===1));
     const p=joined||master;
     if(p)show('Spieler '+p.slot+' · '+(p.name||'Controller')+(p.bus===3&&!p.wireless?' · USB':''));
   }
 }
 async function refresh(notify=false){
   const request=++ticket;
   try{
     const data=await hostAPI('os',{action:'players'});
     if(request===ticket&&data?.ok)set(data.players,notify);
   }catch{}
 }
 function change(event){
   route=null;
   singlePad=false; // Never use the previous device count during hotplug.
   clearTimeout(rescan);
   if(!osFocused())return; // Focus refreshes the list on return from a game.
   const notify=event.type!=='focus';
   refresh(notify);
   rescan=setTimeout(()=>{if(osFocused())refresh(notify)},850);
 }
 for(const event of ['gamepadconnected','gamepaddisconnected','focus'])window.addEventListener(event,change);
 // Pro bridges use the same XInput ID as physical Xbox pads. Their numbered
 // names are controlled by GALAXIO. Never compare a prefix (e.g. 1 with 10).
 const proxy=p=>/^(ZOCKO Pro Controller [0-9]+)(?: \((?:STANDARD GAMEPAD )?Vendor: 045e Product: 028e\))?$/i.exec(p?.id||'')?.[1];
 function matchesPlayer(pad,list,master,strict=false){
   if(!master)return pad===list.find(connected);
   if(master.kind==='wii')return false; // nintendo.py forwards this remote as keys
   const named=list.some(p=>connected(p)&&proxy(p));
   if(named&&master.proxy)return pad===list.find(p=>connected(p)&&proxy(p)===master.proxy);
   if(named&&proxy(pad))return false;
   // For browsers without bridge names, retain the native rank fallback.
   const eligible=p=>connected(p)&&(!named||!proxy(p));
   const native=p=>p.kind!=='wii'&&(!named||!p.proxy);
   const matches=p=>{
     if(!eligible(p))return false;
     const id=/Vendor:\s*([0-9a-f]{4})\s+Product:\s*([0-9a-f]{4})/i.exec(p.id||'');
     return id&&parseInt(id[1],16)===master.vendor&&parseInt(id[2],16)===master.product;
   };
   const same=list.filter(matches);
   if(same.length){
     const peers=players.filter(p=>native(p)&&p.vendor===master.vendor&&p.product===master.product);
     // Before Chromium exposes the virtual pad, the wired Xbox can be
     // the only visible XInput device. Do not mask it during that interval.
     const candidates=same.length<peers.length?peers.filter(p=>!p.proxy):peers;
     // A recycled browser index can expose both the old and new pad
     // briefly. Ranking by index then gives the old pad menu control.
     if(!candidates.includes(master)||same.length!==candidates.length)return false;
     return pad===same[candidates.filter(p=>p.order<master.order).length];
   }
   // A translated ID is unambiguous only with one gamepad on both sides.
   if(singlePad&&connected(pad)&&list.filter(connected).length===1)return pad===list.find(connected);
   if(strict)return false; // No per-player signal based on an anonymous rank.
   // A secondary pad can be visible to Chromium before player 1 presses a button.
   if(list.some(p=>eligible(p)&&/Vendor:\s*[0-9a-f]{4}\s+Product:/i.test(p.id||'')))return false;
   const rank=players.filter(p=>native(p)&&p.order<master.order).length;
   return pad===list.filter(eligible)[rank];
 }
 // Resolve the master once per ordered inventory. Chromium can reuse or
 // replace Gamepad objects between polls. Keep only the IDs and position,
 // never a Gamepad or its buttons, axes or timestamp.
 const identity=p=>connected(p)?p.id||'':null;
 function menuRoute(list){
   if(route&&route.ids.length===list.length&&route.ids.every((id,i)=>identity(list[i])===id))return route;
   const pads=list.filter(p=>connected(p)&&!output(p));
   const master=players.find(p=>p.slot===1);
   const selected=pads.find(p=>matchesPlayer(p,pads,master));
   route={ids:Array.from(list,identity),index:selected?list.indexOf(selected):-1,master};
   return route;
 }
 window.zockoSeatOutput=output;
 window.zockoMenuPad=(pad,list)=>{
   if(output(pad))return false;
   const {index,master}=menuRoute(list);
   const accepted=index>=0&&pad===list[index];
   if(accepted&&master)return true;
   // Recover missed hotplug events on a real gesture, even on the first
   // browser pad we're accepting while the OS inventory is empty. Ignore
   // drift and unmapped triggers resting at -1 on later axes.
   const now=performance.now();
   if(now>retry&&connected(pad)&&(pad.buttons?.some(b=>b?.pressed)||
      Math.abs(pad.axes?.[0])>.60||Math.abs(pad.axes?.[1])>.60)){
     retry=now+2000;
     refresh();
   }
   return accepted;
 };
 // The player overview observes held inputs only. Do not send menu keys,
 // rescan Bluetooth or guess a seat if identical pads are still appearing.
 function activeIds(list){
   const ids=new Set(),pads=list.filter(p=>connected(p)&&!output(p));
   for(const pad of pads){
     if(!pad.buttons?.some(b=>b?.pressed)&&!(Math.abs(pad.axes?.[0])>.5||Math.abs(pad.axes?.[1])>.5))continue;
     const matched=players.filter(p=>matchesPlayer(pad,pads,p,true));
     if(matched.length===1&&matched[0].slot)ids.add(matched[0].id);
   }
   return ids;
 }
 return {set,refresh,players:()=>players,known:()=>known,output,activeIds};
})();
