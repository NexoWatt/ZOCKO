// One WebRTC connection per invited remote seat. Only the supplied game
// canvas and optional game audio leave the host. The host owns the seat.
const premiumPeer=(()=>{
 const invalid=()=>Error('Ungültige Verbindung zum Mitspieler.');
 const timeout=()=>Error('Zeitüberschreitung beim Verbindungsaufbau.');
 const label=(slot,split,wide,grid)=>'zocko-pad-'+slot+'-v1'+
   (slot&&grid?'-grid':slot===2&&split?'-bottom':'')+(slot&&wide?'-wide':'');
 function config({iceServers:servers,online}){
   const base={iceServers:[],bundlePolicy:'max-bundle'};
   if(servers===undefined&&online!==true)return base;
   // Only the launcher's short-lived TLS TURN grant. Invalid or missing
   // relay parameters in an explicit online request must not enable LAN.
   if(!Array.isArray(servers)||servers.length!==1||!servers[0])throw invalid();
   const {urls,username,credential}=servers[0];
   const domain=typeof urls==='string'&&/^turns:([a-z0-9.-]{3,253}):5349\?transport=tcp$/.exec(urls)?.[1];
   if(!domain||!domain.includes('.')||!/[.][a-z]{2,63}$/.test(domain)||/[.](local|localhost)$/.test(domain)||
      !domain.split('.').every(p=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(p))||
      typeof username!=='string'||!/^\d{10}:[a-f0-9]{24}$/.test(username)||
      typeof credential!=='string'||!/^[a-zA-Z0-9+/]{27}=$/.test(credential))throw invalid();
   return {...base,iceTransportPolicy:'relay',iceServers:[{urls,username,credential}]};
 }
 const ip=value=>{
   const parts=value.split('.');
   if(parts.length!==4||!parts.every(p=>/^(?:0|[1-9][0-9]{0,2})$/.test(p)&&Number(p)<256))return [];
   return parts.map(Number);
 };
 const privateIP=value=>{
   const [a,b]=ip(value);
   return a===10||a===172&&b>=16&&b<=31||a===192&&b===168;
 };
 const permitHost=value=>privateIP(value)||/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\.local$/i.test(value);
 function publicIP(value){
   const [a,b,c]=ip(value);
   return a>0&&a<224&&a!==127&&!privateIP(value)&&
     !(a===100&&b>=64&&b<=127||a===169&&b===254||
       a===192&&(b===0&&(c===0||c===2)||b===88&&c===99)||
       a===198&&(b===18||b===19||b===51&&c===100)||a===203&&b===0&&c===113);
 }
 function candidate(line,relay,local){
   const match=/^(a=candidate:[a-z0-9+/]{1,32} 1 udp \d{1,10} ([a-z0-9.-]{7,48}) ([1-9]\d{3,4}) typ (host|relay))( raddr [0-9a-f:.]{2,45} rport \d{1,5})?((?: (?:generation|network-id|network-cost) \d{1,9}| ufrag [a-z0-9+/]{1,256}){0,4})$/i.exec(line);
   if(!match||+match[3]<1024||+match[3]>65535)return null;
   const [,base,address,,kind,related,extensions]=match;
   if(!relay)return kind==='host'&&permitHost(address)&&!related?line:null;
   const masked=' raddr 0.0.0.0 rport 0';
   if(kind!=='relay'||+match[3]<49152||!publicIP(address)||!local&&related&&related!==masked)return null;
   return local?base+masked+extensions:line;
 }
 function description(sdp,type,local=false,relay=false){
   if(typeof sdp!=='string'||sdp.length>16384||!sdp.startsWith('v=0\r\n')||!sdp.endsWith('\r\n'))throw invalid();
   const lines=[],media=[];
   let candidates=0,directions=0;
   for(let line of sdp.slice(0,-2).split('\r\n')){
     if(!/^[a-z]=[ -~]{1,2048}$/.test(line))throw invalid();
     if(line.startsWith('a=candidate:')){
       line=candidate(line,relay,local);
       if(!line||candidates===16){
         if(local)continue;
         throw invalid();
       }
       candidates++;
     }else if(/^a=\s*(?:candidate|remote-candidates)/i.test(line))throw invalid();
     if(line.startsWith('c=')){
       if(local)line='c=IN IP4 0.0.0.0';
       if(line!=='c=IN IP4 0.0.0.0')throw invalid();
     }
     if(line.startsWith('a=rtcp:')){
       if(local)line='a=rtcp:9 IN IP4 0.0.0.0';
       if(line!=='a=rtcp:9 IN IP4 0.0.0.0')throw invalid();
     }
     if(line.startsWith('m='))media.push(line.split(' ')[0].slice(2));
     if(/^a=(?:recvonly|sendonly|sendrecv|inactive)$/.test(line)){
       if(line!==(type==='offer'?'a=sendonly':'a=recvonly'))throw invalid();
       directions++;
     }
     lines.push(line);
   }
   if(!candidates)throw Error(relay?'Kein Online-Relay verfügbar. Prüfe die Internetverbindung.':
     'Keine lokale UDP-Adresse gefunden. Prüfe LAN oder WLAN und die Gerätefreigabe im Heimnetz.');
   if(!['video,application','video,audio,application'].includes(media.join())||directions!==media.length-1)throw invalid();
   return {type,sdp:lines.join('\r\n')+'\r\n'};
 }
 async function bounded(promise,limit=4000){
   let timer;
   try{
     return await Promise.race([promise,new Promise((_,fail)=>{timer=setTimeout(()=>fail(timeout()),limit)})]);
   }finally{clearTimeout(timer)}
 }
 async function gather(pc,initial,relay){
   // Non-trickle signaling. Filter the wire copy, not the browser's own
   // description, so Chromium keeps the original ICE credentials and state.
   const finished=new Promise(resolve=>{
     pc.onicegatheringstatechange=()=>{if(pc.iceGatheringState==='complete')resolve()};
   });
   await bounded(pc.setLocalDescription(initial));
   try{
     if(pc.iceGatheringState!=='complete')await bounded(finished,relay?8000:3200);
   }catch{/* An unreachable interface need not block an already gathered LAN candidate. */}
   finally{pc.onicegatheringstatechange=null}
   return description(pc.localDescription?.sdp,initial.type,true,relay).sdp;
 }

 function link(video,options,{onKeys=()=>{},onState=()=>{},onSplit=()=>{},onGrid=()=>{},onSlot=()=>{},onWide=()=>{}},assigned,requestPicture){
   const pc=new RTCPeerConnection(options),media=new MediaStream(),host=!video;
   let slot=assigned?.slot,wide=assigned?.wide;
   let pad,deadline,heartbeat,settling=0,ended=false,up=false,picture=false,mask=0,last=null;
   function stop(lost=false){
     if(ended)return;
     ended=true;
     clearTimeout(deadline);clearInterval(heartbeat);
     window.removeEventListener('pagehide',leave);
     window.removeEventListener('blur',release);
     document.removeEventListener('visibilitychange',background);
     pad?.close();pc.close();
     for(const track of media.getTracks())track.stop();
     if(video&&video.srcObject===media)video.srcObject=null;
     if(host&&slot)onKeys(0);
     if(lost)onState('closed');
   }
   const loss=()=>stop(true),leave=()=>stop();
   function arm(ms){
     if(ended)throw invalid();
     clearTimeout(deadline);deadline=setTimeout(loss,ms);
   }
   function send(){
     if(ended||pad?.readyState!=='open'||pad.bufferedAmount>32)return;
     // Viewers acknowledge liveness with a distinct text frame. They never
     // send a controller byte, even when no buttons are held.
     const payload=host?Uint8Array.of(0):!slot?'view':
       wide?Uint8Array.of(mask>>>8,mask&255):Uint8Array.of(mask);
     try{pad.send(payload)}catch{loss()}
   }
   function keys(value){
     if(ended||host||!up||!slot)return;
     const next=!document.hidden&&Number.isInteger(value)&&value>=0&&value<=(wide?65535:255)?value:0;
     if(next!==mask){mask=next;send()}
   }
   const release=()=>keys(0);
   const background=()=>{if(document.hidden)release()};
   window.addEventListener('pagehide',leave);
   if(video){
     window.addEventListener('blur',release);
     document.addEventListener('visibilitychange',background);
     video.srcObject=media;
     pc.ontrack=({track})=>{
       if(ended){track.stop();return}
       if(media.getTracks().some(t=>t.kind===track.kind)){track.stop();return loss()}
       media.addTrack(track);
       track.onended=loss;
       if(track.kind==='video'){
         track.onunmute=()=>{picture=true;announce()};
         if(!track.muted){picture=true;announce()}
       }
     };
   }
   function announce(){
     if(ended||up||last===null||!host&&!picture||pad?.readyState!=='open')return;
     up=true;clearTimeout(deadline);
     // A guest's video track can unmute before its first frame is decoded.
     // Keep a paused lobby visible for six more heartbeats, then stop painting.
     if(host)settling=6;
     if(!host)send();
     onState('connected');
   }
   function channel(c){
     const name=/^zocko-pad-([0234])-v1(-bottom|-grid)?(-wide)?$/.exec(c.label);
     if(ended||pad||!name||!c.ordered||c.label!==label(+name[1],name[2]==='-bottom',!!name[3],name[2]==='-grid')||
        host&&c.label!==assigned.label){c.close();return loss()}
     pad=c;
     if(!host){
       slot=+name[1];wide=!!name[3];
       onSlot(slot);onWide(wide);
       if(name[2]==='-bottom')onSplit();
       if(name[2]==='-grid')onGrid();
     }
     pad.binaryType='arraybuffer';
     pad.onclose=pad.onerror=loss;
     pad.onmessage=({data})=>{
       if(ended)return;
       let value=0;
       if(host&&!slot){
         if(data!=='view')return loss();
       }else{
         const size=host&&wide?2:1;
         if(!(data instanceof ArrayBuffer)||data.byteLength!==size)return loss();
         value=size===2?new DataView(data).getUint16(0):new Uint8Array(data)[0];
         if(!host&&value!==0)return loss();
       }
       last=performance.now();
       announce();
       if(host&&slot&&up&&!ended)onKeys(value);
     };
     const open=()=>{
       if(ended||heartbeat)return;
       // The host sends a one-byte zero heartbeat. The guest acknowledges
       // only once remote video is flowing. Repeat held keys after loss.
       if(host){
         send();
         try{requestPicture()}catch{return loss()}
       }
       if(ended)return;
       heartbeat=setInterval(()=>{
         if(ended)return;
         const gap=performance.now()-last;
         if(last!==null&&gap>5000)return loss();
         if(host&&(!up||settling>0)){
           if(up)settling--;
           // A paused canvas otherwise has no follow-up after a lost first frame.
           try{requestPicture()}catch{return loss()}
         }
         if(host&&slot&&up&&gap>650)onKeys(0);
         if(host||up)send();
       },150);
       announce();
     };
     pad.onopen=open;
     if(pad.readyState==='open')open();
   }
   // Only the host opens a channel. A guest cannot request another slot
   // or turn a spectator connection into an input channel.
   pc.ondatachannel=event=>{
     if(host){event.channel.close();return loss()}
     channel(event.channel);
   };
   pc.onconnectionstatechange=()=>{
     if(['failed','disconnected','closed'].includes(pc.connectionState))loss();
   };
   return {pc,media,arm,channel,keys,close:leave,loss};
 }
 async function host(canvas,audioTrack,callbacks={}){
   const options=config(callbacks),relay=options.iceTransportPolicy==='relay';
   const {slot=2,fps=60}=callbacks;
   if(!(canvas instanceof HTMLCanvasElement)||!canvas.width||!canvas.height||!canvas.captureStream||
      ![0,2,3,4].includes(slot)||![30,60].includes(fps))throw invalid();
   const wide=slot!==0&&callbacks.wide===true;
   const assigned={slot,wide,label:label(slot,callbacks.split,wide,callbacks.grid)};
   // The game can be paused while pairing. Chromium emits a captured
   // frame only after a paint. Recommit one unchanged pixel until acknowledged,
   // without advancing the engine.
   const firstFrame=()=>{
     const ctx=canvas.getContext('2d');
     if(ctx&&canvas.width&&canvas.height)ctx.putImageData(ctx.getImageData(0,0,1,1),0,0);
   };
   const session=link(null,options,callbacks,assigned,firstFrame),{pc,media,close}=session;
   try{
     const [picture]=canvas.captureStream(fps).getVideoTracks();
     picture.onended=session.loss;
     media.addTrack(picture);
     if(audioTrack){
       if(audioTrack.kind!=='audio'||audioTrack.readyState!=='live')throw invalid();
       media.addTrack(audioTrack.clone());
     }
     for(const track of [...media.getVideoTracks(),...media.getAudioTracks()]){
       pc.addTransceiver(track,{direction:'sendonly',streams:[media]});
     }
     session.channel(pc.createDataChannel(assigned.label,{ordered:true,maxPacketLifeTime:300}));
     const offer=await gather(pc,await bounded(pc.createOffer()),relay);
     session.arm(180000);
     let used=false;
     async function accept(sdp){
       if(used)throw invalid();
       used=true;
       try{
         session.arm(12000);
         await bounded(pc.setRemoteDescription(description(sdp,'answer',false,relay)));
         picture.requestFrame?.();
       }catch(error){close();throw error}
     }
     return {offer,accept,close};
   }catch(error){close();throw error}
 }
 async function guest(sdp,video,callbacks={}){
   if(!(video instanceof HTMLVideoElement))throw invalid();
   const options=config(callbacks),relay=options.iceTransportPolicy==='relay';
   const offer=description(sdp,'offer',false,relay);
   const session=link(video,options,callbacks),{pc,close,keys}=session;
   try{
     await bounded(pc.setRemoteDescription(offer));
     const answer=await gather(pc,await bounded(pc.createAnswer()),relay);
     // Allow for the host's manual approval before its ICE timeout starts.
     session.arm(32000);
     return {answer,keys,close};
   }catch(error){close();throw error}
 }
 return {host,guest};
})();
