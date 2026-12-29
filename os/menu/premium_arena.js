// Neonpass • a single local simulation, four independently framed cameras.
// The canvas is the only media source. Transport and controller ownership
// belong to Party Stream. No player or device data persists across races.
const premiumArena=(()=>{
 const distance=2400,step=1/60,skyline=113;
 const paint=['#48f6fa','#ff895d','#c69bff','#c6ff55'];
 const lanes=[-.64,0,.64];
 const clamp=(n,a,b)=>Math.max(a,Math.min(n,b));
 const bend=d=>7*Math.sin(d*.022)+2.45*Math.sin(d*.049);
 const slope=d=>.154*Math.cos(d*.022)+.12005*Math.cos(d*.049);
 // Coordinates are world distances, shared by all four views. Rings and
 // barriers never overlap on the same line.
 const gates=Array.from({length:38},(_,i)=>{
   const lane=[2,1,0,1,2,0,1,0,2,1,0,2,1][i%13];
   const block=(lane+(i%3?2:1))%3;
   return {d:37+i*62,ring:lanes[lane],bars:i%5===4?[lanes[block],lanes[3-block-lane]]:[lanes[block]]};
 });

 function surface(w,h){
   const el=document.createElement('canvas');
   el.width=w;el.height=h;return el;
 }
 function art(ctx){
   function box(x,y,w,h,fill){
     ctx.fillStyle=fill;ctx.fillRect(x,y,w,h);
   }
   function poly(color,...xy){
     ctx.beginPath();ctx.moveTo(xy[0],xy[1]);
     for(let i=2;i<xy.length;i+=2)ctx.lineTo(xy[i],xy[i+1]);
     ctx.closePath();ctx.fillStyle=color;ctx.fill();
   }
   function line(color,width,...xy){
     ctx.beginPath();ctx.moveTo(xy[0],xy[1]);
     for(let i=2;i<xy.length;i+=2)ctx.lineTo(xy[i],xy[i+1]);
     ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
   }
   function wash(x,y,w,h,...stops){
     const g=ctx.createLinearGradient(0,y,0,y+h);
     stops.forEach((v,i)=>g.addColorStop(i/(stops.length-1),v));
     box(x,y,w,h,g);
   }
   function glow(x,y,r,c){
     const g=ctx.createRadialGradient(x,y,0,x,y,r);
     g.addColorStop(0,c);g.addColorStop(1,c.slice(0,7)+'00');
     box(x-r,y-r,2*r,2*r,g);
   }
   return {box,poly,line,wash,glow};
 }
 // Bake a wide, deterministic sunset panorama once. Only the camera moves.
 function mountain(){
   const bg=surface(880,360),ctx=bg.getContext('2d',{alpha:false});
   const {box,poly,wash,glow,line}=art(ctx);
   let seed=36241;
   const rand=()=>((seed=seed*16807%2147483647)/2147483647);
   wash(0,0,880,128,'#101739','#50336f','#ea6084','#ffb46e');
   glow(484,101,135,'#ff815eec');
   for(let i=0;i<165;i++){
     const size=rand()+.35;
     box(rand()*880,rand()*71,size,size,'#ffeaf9a8');
   }
   ctx.save();ctx.beginPath();ctx.arc(484,95,46,0,Math.PI*2);ctx.clip();
   wash(432,49,104,75,'#fff6b8','#ffac64','#ff616f');
   for(let j=0;j<7;j++)box(430,72+j*7,110,1+j*.4,'#e96587');
   ctx.restore();
   for(let j=0;j<25;j++)box(rand()*880,50+rand()*55,rand()*94,rand()*1.7,'#ffc4ac44');
   for(let layer=0;layer<3;layer++){
     const base=124+layer*7;
     const dark=['#964478','#512e65','#211e4c'][layer];
     const light=['#cd597a','#803c76','#3d2c68'][layer];
     for(let x=-100;x<1010;x+=38+rand()*32){
       const w=35+rand()*77,peak=x+w*(rand()-.5);
       const y=95+layer*7-rand()*Math.min(54,Math.abs(peak-475)*.34);
       poly(dark,x-w,base,peak,y,x+w,base);
       const foot=peak+(x<475?1:-1)*w;
       poly(light,peak,y,foot,base,peak+14,base,peak-7,y+11);
       line(layer===0?'#ffc38b75':'#ee8ace5c',1,peak,y,foot,base);
     }
   }
   wash(0,137,880,223,'#492970','#191935','#080f21');
   for(let i=0;i<36;i++){
     const x=rand()*880;
     if(Math.abs(x-440)<115)continue;
     const y=97+rand()*37;
     box(x,y,4+rand()*19,137-y,'#27204b');
     line('#fc69c8',1,x,y,x+2,y);box(x+1,y+2,1,134-y,'#c686e84a');
   }
   for(let i=0;i<60;i++)box(rand()*880,139+rand()*221,rand()*120,.8,'#cf88ed35');
   return bg;
 }
 // Each hovercraft is built from facets in the player's livery. Rendered once
 // for the local view and as a scaled sprite for each of the other cameras.
 function craft(color){
   const sprite=surface(184,103),c=sprite.getContext('2d');
   const {poly,line,glow,box}=art(c);
   c.translate(92,45);
   glow(0,15,68,color+'57');
   for(const side of [-1,1]){
     c.save();c.scale(side,1);
     poly('#081023',0,-32,23,-14,57,-4,69,-10,78,19,47,26,10,20,0,24);
     poly(color,16,-14,58,-1,65,-10,74,16,43,20,14,9);
     poly('#ffffffb0',18,-12,51,0,67,0,46,4);
     poly('#152942',22,-5,57,3,46,14,10,10);
     poly(color,14,1,46,6,40,9,16,6);
     poly('#14233c',37,2,53,-21,56,-17,51,7);
     poly(color,43,-5,53,-21,52,-7);
     poly('#050d25',19,8,56,10,50,24,20,22);
     line(color,2,18,8,55,10,50,22,21,21);
     poly('#fff',24,12,51,13,48,17,25,17);
     line('#ff4975',3,57,13,70,11);
     glow(37,16,23,color+'c0');box(27,14,20,2,'#fff');
     c.restore();
   }
   poly('#142440',-28,8,-11,-30,0,-34,11,-30,28,8,16,23,-16,23);
   poly(color,-23,7,-10,-30,0,-33,10,-30,23,7,9,22,-9,22);
   poly('#111a39',-18,3,-8,-25,0,-30,8,-25,18,3,10,8,-10,8);
   poly('#264b71',-14,0,-7,-24,0,-26,6,-23,13,0,0,4);
   poly('#87dbfc',-11,-9,-5,-24,0,-26,6,-22,-3,-20);
   poly('#0c1832',-13,12,13,12,8,19,-8,19);
   line('#fff',2,-6,15,6,15);
   return sprite;
 }
 function start(){
   const canvas=surface(1280,720),ctx=canvas.getContext('2d',{alpha:false});
   const {box,poly,line,wash,glow}=art(ctx),bg=mountain(),ships=paint.map(craft);
   let stopped=false,paused=true,last=null,request,bank=0,t=0,result=[],lastPaint=-1;
   let pilots=[];
   function text(label,x,y,size,color='#fff',align='left',weight=750){
     ctx.font=weight+' '+size+'px "Space Grotesk",sans-serif';
     ctx.fillStyle=color;ctx.textAlign=align;ctx.textBaseline='middle';
     ctx.fillText(label,x,y);
   }
   const order=()=>[...pilots].sort((a,b)=>b.d-a.d||a.slot-b.slot);
   const get=slot=>pilots.find(p=>p.slot===slot);
   function pilot(slot){
     return {slot,x:0,d:0,v:0,dx:0,energy:65,next:0,boost:false,hit:0,charge:0,
       color:paint[slot-1],held:0,tap:0,tail:0};
   }
   function grid(){
     const gap=pilots.length>1?1.32/(pilots.length-1):0;
     pilots.forEach((p,i)=>{p.x=(i-(pilots.length-1)/2)*gap});
   }
   function reset(){
     t=-3;result=[];bank=0;last=null;lastPaint=-1;
     pilots=pilots.map(p=>pilot(p.slot));grid();
   }
   function players(slots){
     if(stopped||!Array.isArray(slots))return;
     const active=[1,2,3,4].filter(i=>i===1||slots.includes(i));
     if(active.length===pilots.length&&active.every((slot,i)=>pilots[i].slot===slot))return;
     const tail=order().at(-1);
     pilots=active.map(i=>{
       const current=get(i);
       if(current)return current;
       const p=pilot(i);
       if(t>0&&tail){
         p.d=Math.max(0,tail.d-5);p.v=tail.v;p.energy=tail.energy;
         p.next=gates.filter(g=>g.d<=p.d).length;
         p.x=[-.63,.63,-.26,.26][i-1];
       }
       return p;
     });
     if(t<=0)grid();
     draw();
   }
   function run(){
     t+=step;
     if(t<0)return;
     let arrival=Infinity;
     for(const p of pilots){
       const keys=p.held|p.tap|p.tail;
       p.tail=p.tap;p.tap=0;
       const turn=Number(!!(keys&128))-Number(!!(keys&64)),brake=!!(keys&34);
       p.boost=!!(keys&1)&&!brake&&p.energy>.5;
       p.hit=Math.max(0,p.hit-step);
       p.charge=Math.max(0,p.charge-step);
       p.energy=Math.max(0,p.energy-(p.boost?20:0)*step);
       const ceiling=brake?23:Math.abs(p.x)>.86?40:p.boost?90:60;
       p.v+=clamp(ceiling-p.v,-(brake?90:46)*step,(p.boost?46:25)*step);
       p.dx+=(turn*1.72-p.dx)*.23;
       p.x=clamp(p.x+step*p.dx,-.91,.91);
       p.d+=p.v*step;
       const gate=gates[p.next];
       if(gate&&p.d>=gate.d){
         p.next++;
         if(Math.abs(p.x-gate.ring)<.235){
           p.energy=Math.min(100,p.energy+34);p.charge=.44;
         }else if(gate.bars.some(v=>Math.abs(p.x-v)<.26)){
           p.v*=.34;p.hit=.45;
         }
       }
       if(p.d>=distance){
         const when=t-(p.d-distance)/p.v;
         if(when<arrival-.00001){result=[];arrival=when}
         if(Math.abs(when-arrival)<.00001)result.push(p.slot);
       }
     }
   }
   function road(p,project){
     const near=project(-6),far=project(320);
     // A receding grid and foreshortened strips define the road perspective.
     for(let i=-6;i<=6;i++){
       line('#a06bfd49',1,far.x+i*16,far.y,near.x+i*174,near.y);
     }
     let a=far;
     for(let n=48;n>=0;n--){
       const b=project(338*(n/49)**2-6);
       const shade=Math.floor((b.z+p.d)/10)&1;
       const band=(l,r,c)=>poly(c,a.x+l*a.w,a.y-.3,a.x+r*a.w,a.y-.3,b.x+r*b.w,b.y+.3,b.x+l*b.w,b.y+.3);
       band(-1,1,shade?'#181c39':'#1c203d');
       for(const s of [-1,1]){
         band(1*s,1.08*s,shade?'#773566':'#3e2d60');
         band(.969*s,1.002*s,'#fe6aaf');
         band(.87*s,.882*s,'#30dcf5');
         if(shade)band(.311*s,.326*s,'#667397');
       }
       a=b;
     }
     // Gates and other pilots are sorted together so an overtake really
     // changes the depth order, even during boost.
     const objects=[];
     for(let j=Math.ceil((p.d-5)/19);j*19-p.d<160;j++){
       const z=j*19-p.d;
       objects.push({z,post:true});
     }
     for(const g of gates.slice(p.next,p.next+3))objects.push({z:g.d-p.d,gate:g});
     if(distance-p.d<170)objects.push({z:distance-p.d,finish:true});
     for(const q of pilots){
       const z=q.d-p.d;
       if(q!==p&&z>=-3&&z<145)objects.push({z,q});
     }
     for(const item of objects.sort((a,b)=>b.z-a.z)){
       const {x,y,w}=project(item.z);
       if(item.post){
         for(const s of [-1,1]){
           const xx=x+w*1.095*s,off=.04*w*s;
           line('#211939',Math.max(3,.054*w),xx,y+2,xx+off,y-.29*w);
           line('#ff83c8',Math.max(1,.018*w),xx,y,xx+off,y-.25*w);
           box(xx+off-w*.026,y-w*.29,w*.052,w*.04,'#fff');
         }
       }else if(item.finish){
         line('#dfff54',4,x-w,y,x-w,y-w*.77,x+w,y-w*.77,x+w,y);
         for(let j=0;j<20;j++)for(let row=0;row<2;row++)
           box(x-w+j*w/10,y+w*(row/10-.79),w/10+.5,w/10,(j+row)%2?'#fff':'#111731');
         text('ZIEL',x,y-.45*w,w*.13,'#fff','center');
       }else if(item.q){
         const q=item.q,xx=x+q.x*w,size=w*.40;
         ctx.drawImage(ships[q.slot-1],xx-size/2,y-size*.31,size,size*.56);
         if(item.z<58){
           box(xx-13,y-size*.31-17,26,14,q.color);
           text('P'+q.slot,xx,y-size*.31-10,10,'#101326','center');
         }
       }else{
         const g=item.gate,rx=x+g.ring*w,ry=y-w*.235;
         glow(rx,ry,w*.34,'#20ffed83');
         ctx.beginPath();ctx.arc(rx,ry,.17*w,0,Math.PI*2);
         ctx.lineWidth=Math.max(2,w*.046);ctx.strokeStyle='#1ff6ec';ctx.stroke();
         ctx.lineWidth=Math.max(1,w*.019);ctx.strokeStyle='#edffff';ctx.stroke();
         poly('#dfffff',rx,ry-w*.11,rx-w*.064,ry+w*.015,rx,ry+w*.015,rx,ry+w*.11,rx+w*.068,ry-w*.021,rx,ry-w*.021);
         for(const v of g.bars){
           const bx=x+v*w,by=y-.23*w;
           box(bx-.22*w,by,.44*w,.23*w,'#631c46');
           for(let j=-2;j<2;j++){
             const u=bx+j*w*.1;
             poly('#ff654e',u,by+w*.19,u+w*.054,by+w*.19,u+w*.104,by+w*.038,u+w*.05,by+w*.038);
           }
           box(bx-.23*w,by,w*.46,.031*w,'#fff2bb');
           box(bx-.23*w,y-w*.033,w*.46,.026*w,'#ff5349');
         }
       }
     }
   }
   function camera(p,rank){
     const camD=p.d,camX=bend(camD),heading=slope(camD)*.65;
     function project(z){
       const w=4300/(z+16);
       return {x:320+w*((bend(camD+z)-camX-z*heading)/9-p.x*.53),y:skyline+w*.577,w,z};
     }
     ctx.drawImage(bg,-120-heading*410-p.x*22,0);
     road(p,project);
     const x=320+p.x*126,y=259+Math.sin(t*7+p.slot)*2;
     ctx.save();ctx.translate(x,y);
     ctx.rotate(p.dx*.09);
     glow(0,12,68,p.color+'54');
     for(const s of [-1,1]){
       const u=s*27,len=(p.boost?61:27)+5*Math.sin(52*t+s);
       poly(p.color+'60',u-10,11,u+11,11,u+9*s,12+len);
       poly('#edffffe8',u-7,11,u+7,11,u+4*s,10+len*.72);
     }
     ctx.drawImage(ships[p.slot-1],-67,-33,134,75);
     ctx.restore();
     if(p.boost){
       for(let j=0;j<12;j++){
         const a=(t*2+j*.142)%1;
         const x=320+(j%2?1:-1)*(150+190*a),y=144+((j*151)%207);
         line('#a9ffff9e',1.8,x,y,x+(x-320)*.16,y+(y-130)*.19);
       }
     }
     if(p.hit>0)box(0,0,640,360,'rgba(255,60,30,'+(p.hit*.43)+')');
     wash(0,0,640,70,'#050820ef','#05082000');
     wash(0,289,640,71,'#040c2100','#040c21ed');
     poly(p.color,19,15,78,15,68,46,19,46);
     text('P'+p.slot,45,31,20,'#0e1228','center',900);
     text(rank+'. / '+pilots.length,88,31,19);
     text(Math.round(p.v*3.6),568,31,27,'#fff','right',900);
     text('km/h',576,34,13,'#d7e3fc');
     // Ruler is shared; markers move independently on all cameras.
     box(184,28,272,4,'#aca5e457');
     box(184,28,272*clamp(p.d/distance,0,1),4,p.color);
     for(const q of [...pilots.filter(q=>q!==p),p]){
       const marker=184+272*clamp(q.d/distance,0,1),n=q===p?6:4;
       poly(q.color,marker,30-n,marker+n,30,marker,30+n,marker-n,30);
     }
     text(Math.max(0,Math.ceil(distance-p.d))+' m',618,332,20,'#fff','right');
     text('BOOST',22,332,15,p.color);
     for(let j=0;j<10;j++){
       const u=86+j*13;
       poly(j*10<p.energy?p.color:'#626c89a1',u,338,u+4,326,u+14,326,u+10,338);
     }
     if(p.hit>0||p.charge>0)text(p.hit>0?'TREFFER':'ENERGIE +',320,186,19,p.hit>0?'#ffcd90':'#6dffe9','center',900);
     if(result.length||paused||t<0){
       const label=result.length?(result.length>1?'GLEICHSTAND':result.includes(p.slot)?'GEWONNEN':'P'+result[0]+' GEWINNT'):
         paused?(t<=-3?'NEONPASS':'PAUSE'):String(Math.ceil(-t));
       const info=result.length?'P1 · Start für die nächste Runde':paused&&t>-3?'Rennen angehalten':'← → Lenken     A  Schub     B  Bremsen';
       poly('#081431eb',139,111,509,111,492,191,122,191);
       poly(p.color,139,111,146,111,129,191,122,191);
       text(label,320,140,34,p.color,'center',900);
       text(info,320,173,15,'#f3f5ff','center',600);
     }
   }
   function waiting(slot,rank){
     ctx.drawImage(bg,-120,0);
     wash(0,0,640,360,'#0a0c2e9e','#0f1031db','#090b26');
     text('NEONPASS',34,48,30,paint[slot-1],'left',900);
     text('P'+slot+'  ·  Platz frei',605,48,18,'#d2daff','right');
     // Unoccupied views double as different live race boards on the TV.
     const board=[2,3,4].filter(i=>!get(i)).indexOf(slot);
     if(board===2){
       text('←  →',40,132,22,paint[0]);
       text('Lenken · Dein Gleiter beschleunigt selbst',145,132,18);
       text('A',40,188,22,paint[3]);
       text('Schub · Sammle Ringe zum Aufladen',145,188,18);
       text('B  /  ↓',40,244,22,paint[1]);
       text('Bremsen · Weiche den Sperren aus',145,244,18);
       text('2,4 km bis ins Ziel',34,317,18,'#d8dcf0');
       return;
     }
     text(board?'SCHUBENERGIE':'STRECKE',165,92,13,'#c7cfea');
     text(board?'TEMPO':'BIS ZUM ZIEL',595,92,13,'#c7cfea','right');
     for(const [j,p] of rank.entries()){
       const y=135+j*52;
       ctx.drawImage(ships[p.slot-1],38,y-17,62,35);
       text('P'+p.slot,118,y,18,p.color);
       box(165,y-3,310,6,'#8e98d049');
       box(165,y-3,(board?p.energy/100:Math.min(1,p.d/distance))*310,6,p.color);
       text(board?Math.round(p.v*3.6)+' km/h':Math.max(0,Math.ceil(distance-p.d))+' m',595,y,19,'#fff','right');
     }
     text(board?'Rennzeit  ·  '+Math.max(0,t).toFixed(2).replace('.',',')+' s':
       'Energieringe sammeln · Roten Sperren ausweichen',34,317,18,'#d8dcf0');
   }
   function draw(){
     const rank=order();
     for(let slot=1;slot<=4;slot++){
       ctx.save();ctx.translate((slot-1)%2*640,slot>2?360:0);ctx.beginPath();
       ctx.rect(0,0,640,360);ctx.clip();
       const p=get(slot);
       if(p)camera(p,rank.indexOf(p)+1);else waiting(slot,rank);
       ctx.restore();
     }
     box(638,0,4,720,'#070d21');box(0,358,1280,4,'#070d21');
   }
   function frame(now){
     if(paused||stopped)return;
     if(last===null)last=now;
     bank+=clamp((now-last)/1000,0,.2);last=now;
     while(bank>=step&&!result.length){run();bank-=step}
     // All four cameras are composited at 30 Hz. Physics always uses 60 Hz.
     if(lastPaint<0||now-lastPaint>=32||result.length){draw();lastPaint=now}
     if(!result.length)request=requestAnimationFrame(frame);
   }
   function release(slot){
     const p=get(slot);
     if(p)p.held=p.tap=p.tail=0;
   }
   function keys(mask,slot=1){
     if(stopped||paused)return;
     const p=get(slot);
     if(!p||!Number.isInteger(mask)||mask<0||mask>255)return release(slot);
     const edge=mask&~p.held;
     p.tap|=edge;p.held=mask;
     if(result.length&&slot===1&&(edge&8)){
       reset();draw();request=requestAnimationFrame(frame);
     }
   }
   function pause(value){
     if(stopped||typeof value!=='boolean'||paused===value)return;
     paused=value;last=null;lastPaint=-1;
     if(paused){
       cancelAnimationFrame(request);
       pilots.forEach(p=>release(p.slot));
     }else if(!result.length)request=requestAnimationFrame(frame);
     draw();
   }
   function stop(){
     stopped=true;paused=true;cancelAnimationFrame(request);
     pilots=[];
   }
   reset();players([1]);
   return {canvas,players,keys,release,pause,paused:()=>paused,stop,audio:()=>null};
 }
 return {start};
})();
