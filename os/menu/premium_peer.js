// One private, direct WebRTC connection. Only the supplied game canvas and
// optional game audio leave the host. Player two sends NES button states.
const premiumPeer=(()=>{
 const label='zocko-pad-2-v1',config={iceServers:[],bundlePolicy:'max-bundle'};
 const invalid=()=>Error('Ungültige Verbindung im Heimnetz.');
 const timeout=()=>Error('Zeitüberschreitung beim Verbindungsaufbau.');
 const privateIP=value=>{
   const parts=value.split('.');
   if(parts.length!==4||!parts.every(p=>/^(?:0|[1-9][0-9]{0,2})$/.test(p)&&Number(p)<256))return false;
   const [a,b]=parts.map(Number);
   return a===10||a===172&&b>=16&&b<=31||a===192&&b===168;
 };
 const permitHost=value=>privateIP(value)||/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\.local$/i.test(value);
 function candidate(line){
   const match=/^a=candidate:[a-z0-9+/]{1,32} 1 udp \d{1,10} ([a-z0-9.-]{7,48}) ([1-9]\d{3,4}) typ host(?: (?:generation|network-id|network-cost) \d{1,9}| ufrag [a-z0-9+/]{1,256}){0,4}$/i.exec(line);
   return !!match&&permitHost(match[1])&&+match[2]>=1024&&+match[2]<=65535;
 }
 function description(sdp,type,local=false){
   if(typeof sdp!=='string'||sdp.length>16384||!sdp.startsWith('v=0\r\n')||!sdp.endsWith('\r\n'))throw invalid();
   const lines=[],media=[];
   let candidates=0,directions=0;
   for(let line of sdp.slice(0,-2).split('\r\n')){
     if(!/^[a-z]=[ -~]{1,2048}$/.test(line))throw invalid();
     if(line.startsWith('a=candidate:')){
       if(!candidate(line)||candidates===16){
         if(local)continue;
         throw invalid();
       }
       candidates++;
     }else if(/^a=\s*(?:candidate|remote-candidates)/i.test(line))throw invalid();
     if(line.startsWith('c=')){
       if(local)line='c=IN IP4 0.0.0.0';
       if(line!=='c=IN IP4 0.0.0.0')throw invalid();
     }
     if(line.startsWith('a=rtcp:')&&line!=='a=rtcp:9 IN IP4 0.0.0.0')throw invalid();
     if(line.startsWith('m='))media.push(line.split(' ')[0].slice(2));
     if(/^a=(?:recvonly|sendonly|sendrecv|inactive)$/.test(line)){
       if(line!==(type==='offer'?'a=sendonly':'a=recvonly'))throw invalid();
       directions++;
     }
     lines.push(line);
   }
   if(!candidates)throw Error('Keine lokale UDP-Adresse gefunden. Prüfe LAN oder WLAN und die Gerätefreigabe im Heimnetz.');
   if(!['video,application','video,audio,application'].includes(media.join())||directions!==media.length-1)throw invalid();
   return {type,sdp:lines.join('\r\n')+'\r\n'};
 }
 async function bounded(promise,limit=4000){
   let timer;
   try{
     return await Promise.race([promise,new Promise((_,fail)=>{timer=setTimeout(()=>fail(timeout()),limit)})]);
   }finally{clearTimeout(timer)}
 }
 async function gather(pc,initial){
   // Non-trickle signaling. Filter the wire copy, not the browser's own
   // description, so Chromium keeps the original ICE credentials and state.
   const finished=new Promise(resolve=>{
     pc.onicegatheringstatechange=()=>{if(pc.iceGatheringState==='complete')resolve()};
   });
   await bounded(pc.setLocalDescription(initial));
   try{
     if(pc.iceGatheringState!=='complete')await bounded(finished,3200);
   }catch{/* An unreachable interface need not block an already gathered LAN candidate. */}
   finally{pc.onicegatheringstatechange=null}
   return description(pc.localDescription?.sdp,initial.type,true).sdp;
 }

 function link(video,{onKeys=()=>{},onState=()=>{},onSplit=()=>{}},requestPicture){
   const pc=new RTCPeerConnection(config),media=new MediaStream(),host=!video;
   let pad,deadline,heartbeat,ended=false,up=false,picture=false,mask=0,last=null;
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
     if(host)onKeys(0);
     if(lost)onState('closed');
   }
   const loss=()=>stop(true),leave=()=>stop();
   function arm(ms){
     if(ended)throw invalid();
     clearTimeout(deadline);deadline=setTimeout(loss,ms);
   }
   function send(){
     if(ended||pad?.readyState!=='open'||pad.bufferedAmount>32)return;
     try{pad.send(Uint8Array.of(mask))}catch{loss()}
   }
   function keys(value){
     if(ended||host||!up)return;
     const next=!document.hidden&&Number.isInteger(value)&&value>=0&&value<=255?value:0;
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
     if(!host)send();
     onState('connected');
   }
   function channel(c){
     const split=c.label===label+'-bottom';
     if(ended||pad||(c.label!==label&&!split)||!c.ordered){c.close();return loss()}
     if(!host&&split)onSplit();
     pad=c;
     pad.binaryType='arraybuffer';
     pad.onclose=pad.onerror=loss;
     pad.onmessage=({data})=>{
       if(ended)return;
       if(!(data instanceof ArrayBuffer)||data.byteLength!==1)return loss();
       const value=new Uint8Array(data)[0];
       if(!host&&value!==0)return loss();
       last=performance.now();
       announce();
       if(host&&up&&!ended)onKeys(value);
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
         if(host&&up&&gap>650)onKeys(0);
         if(host||up)send();
       },150);
       announce();
     };
     pad.onopen=open;
     if(pad.readyState==='open')open();
   }
   pc.ondatachannel=event=>channel(event.channel);
   pc.onconnectionstatechange=()=>{
     if(['failed','disconnected','closed'].includes(pc.connectionState))loss();
   };
   return {pc,media,arm,channel,keys,close:leave,loss};
 }
 async function host(canvas,audioTrack,callbacks={}){
   if(!(canvas instanceof HTMLCanvasElement)||!canvas.captureStream)throw invalid();
   // The game can be paused while pairing. Chromium emits a captured
   // frame only after a paint. Recommit one unchanged NES pixel once,
   // without advancing the engine or scheduling further draws.
   const firstFrame=()=>{
     const ctx=canvas.getContext('2d');
     if(ctx&&canvas.width&&canvas.height)ctx.putImageData(ctx.getImageData(0,0,1,1),0,0);
   };
   const session=link(null,callbacks,firstFrame),{pc,media,close}=session;
   try{
     const [picture]=canvas.captureStream(60).getVideoTracks();
     picture.onended=session.loss;
     media.addTrack(picture);
     if(audioTrack){
       if(audioTrack.kind!=='audio'||audioTrack.readyState!=='live')throw invalid();
       media.addTrack(audioTrack.clone());
     }
     for(const track of [...media.getVideoTracks(),...media.getAudioTracks()]){
       pc.addTransceiver(track,{direction:'sendonly',streams:[media]});
     }
     session.channel(pc.createDataChannel(callbacks.split?label+'-bottom':label,{ordered:true,maxPacketLifeTime:300}));
     const offer=await gather(pc,await bounded(pc.createOffer()));
     session.arm(180000);
     let used=false;
     async function accept(sdp){
       if(used)throw invalid();
       used=true;
       try{
         session.arm(12000);
         await bounded(pc.setRemoteDescription(description(sdp,'answer')));
         picture.requestFrame?.();
       }catch(error){close();throw error}
     }
     return {offer,accept,close};
   }catch(error){close();throw error}
 }
 async function guest(sdp,video,callbacks={}){
   if(!(video instanceof HTMLVideoElement))throw invalid();
   const offer=description(sdp,'offer');
   const session=link(video,callbacks),{pc,close,keys}=session;
   try{
     await bounded(pc.setRemoteDescription(offer));
     const answer=await gather(pc,await bounded(pc.createAnswer()));
     // Allow for the host's manual approval before its ICE timeout starts.
     session.arm(32000);
     return {answer,keys,close};
   }catch(error){close();throw error}
 }
 return {host,guest};
})();
