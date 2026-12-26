/* Kurvenwind · three original rally sprints, 384×240 at 60 simulation steps per second. */
(() => {
 'use strict';
 const W=384,H=240,CY=170,ink='#151930',paper='#fffbe7',gold='#ffd352',cyan='#47ffe3';
 const clamp=(n,l,h)=>Math.max(l,Math.min(h,n));
 // The control points are lateral offsets. Each pair spans one eased turn.
 const tracks=[
  {name:'SONNENBUCHT',span:385,radius:59,target:34,
   bend:[0,78,-22,-76,4,91,36,-63,-94,26,76,-40,48,97,-12,-81,-36,65,21,0],
   ground:['#50ba70','#57c573','#96dc65'],tree:['#236151','#168361','#11a967','#86df64'],
   edge:['#ffd277','#fae999','#fff5cd','#61e4df','#32ced7','#21b2ce']},
  {name:'GLUTPASS',span:336,radius:51,target:37,
   bend:[0,-93,22,93,-48,-91,53,-42,97,16,-86,63,92,-8,-83,46,-74,76,-33,81,-69,0],
   ground:['#d97c4c','#e98950','#ffbd5b'],tree:['#87364b','#b8423c','#f4603e','#ffa943'],
   edge:['#bc5143','#ff9e59','#ad4944','#8f3d48','#67364c','#4f334b']},
  {name:'EISGRAT',span:308,radius:44,target:40,
   bend:[0,96,-59,77,-89,46,-83,7,90,-70,-34,96,-65,67,-97,47,94,-82,52,-69,85,-68,58,-91,0],
   ground:['#b8e4ed','#d3f0f3','#ffffff'],tree:['#5681a2','#24567d','#268991','#f8ffff'],
   edge:['#f5fcff','#83c7df','#6696cc','#536db1','#394c8f','#2a407b']}
 ];
 // Pixel lettering keeps the HUD readable on a scaled handheld screen.
 const glyph={".":"00000000000606",
  A:'0e11111f111111',B:'1e11111e11111e',C:'0f10101010100f',D:'1e11111111111e',
  E:'1f10101e10101f',F:'1f10101e101010',G:'0f10101311110f',H:'1111111f111111',
  I:'0e04040404040e',J:'0702020212120c',K:'11121418141211',L:'1010101010101f',
  M:'111b1515111111',N:'11191513111111',O:'0e11111111110e',P:'1e11111e101010',
  Q:'0e11111115120d',R:'1e11111e141211',S:'0f10100e01011e',T:'1f040404040404',
  U:'1111111111110e',V:'11111111110a04',W:'1111111515150a',X:'11110a040a1111',
  Y:'11110a04040404',Z:'1f01020408101f','!':'04040404040004','/':'01010204081010',
  '0':'0e11131519110e','1':'040c040404040e','2':'0e11010204081f','3':'1e01010e01011e',
  '4':'02060a121f0202','5':'1f10101e01011e','6':'0e10101e11110e','7':'1f010204040404',
  '8':'0e11110e11110e','9':'0e11110f01010e','+':'0004041f040400','-':'0000001f000000'
 };
 const letters={};
 for(const [ch,h] of Object.entries(glyph)){
   letters[ch]=[];
   for(let y=0;y<7;y++)for(let x=0;x<5;x++)
     if(parseInt(h.slice(y*2,y*2+2),16)&(16>>x))letters[ch].push([x,y]);
 }
 function create(canvas){
   canvas.width=W;canvas.height=H;
   const ctx=canvas.getContext('2d',{alpha:false});
   ctx.imageSmoothingEnabled=false;
   function rect(x,y,w,h,color){
     ctx.fillStyle=color;
     ctx.fillRect(Math.round(x),Math.round(y),Math.round(w),Math.round(h));
   }
   function text(s,x,y,c=paper,scale=1,center=false){
     if(center)x-=Math.floor((s.length*6-1)*scale/2);
     for(const ch of s){
       for(const [u,v] of letters[ch]||[])rect(x+u*scale,y+v*scale,scale,scale,c);
       x+=6*scale;
     }
   }
   function panel(x,y,w,h){
     rect(x+2,y,w-4,h,ink);rect(x,y+2,w,h-4,ink);
     rect(x+3,y+1,w-6,1,'#515273');
   }
   function blob(x,y,r,c){
     rect(x-r,y-r+4,r*2,r*2-8,c);rect(x-r+4,y-r,r*2-8,r*2,c);
     rect(x-r+1,y-r+2,r*2-2,r*2-4,c);
   }
   const time=frames=>(Math.floor(frames*100/60)/100).toFixed(2);
   const held=new Set(),pressed=new Set(),times=[],best=[];
   function input(k,on){
     if(on){
       if(!held.has(k))pressed.add(k);
       held.add(k);
     }else held.delete(k);
   }
   let track,index,length,road,left,right,gates,car,state,ticks,clock,wake,celebrate;
   function start(i){
     track=tracks[index=i];
     length=track.span*(track.bend.length-1)+150;
     road=[];left=[];right=[];gates=[];wake=[];
     car={x:192,d:0,v:0,vx:0,boost:0,rough:false,brake:false};
     state='ready';clock=0;ticks=0;celebrate=0;
     // Precompute the world-space scanlines. The look-ahead is also used by the scenery.
     for(let k=0;k<length+H;k++){
       const t=clamp((k-48)/track.span,0,track.bend.length-1);
       const n=Math.floor(t),a=track.bend[n],b=track.bend[n+1]??a;
       const x=192+Math.round(a+(b-a)*(.5-.5*Math.cos(Math.PI*(t-n))));
       road[k]=x;
       left[k]=x-track.radius;right[k]=x+track.radius;
     }
     for(let k=370;k<length-220;k+=Math.round(track.span*1.72)){
       gates.push({d:k,x:road[k],used:false});
     }
   }
   function simulate(){
     clock++;
     if(pressed.has('start'))return start(index);
     if(state==='finish'){
       if(celebrate>0)celebrate--;
       else if(pressed.has('a')||pressed.has('up'))start((index+1)%tracks.length);
       return;
     }
     // Cover previews render on a detached canvas and must ignore player input.
     const pad=canvas.isConnected?window.ZPad?.read?.():null;
     const throttle=pad?.rt>.025?pad.rt:0,brake=pad?.lt>.025?pad.lt:0;
     const gas=held.has('a')||held.has('up')||pressed.has('a')||pressed.has('up')?1:throttle;
     if(state==='ready'){
       if(!gas)return;
       state='race';
     }
     ticks++;
     const h=car,dir=pad?.lx||(Number(held.has('right'))-Number(held.has('left')));
     const pressure=held.has('down')||held.has('b')?1:brake;
     h.brake=pressure>0;
     h.rough=Math.abs(h.x-road[Math.floor(h.d)])>track.radius-7;
     if(h.boost)h.boost--;
     if(h.rough)h.boost=0;
     const limit=h.rough?1.52:h.boost?5.25:4;
     if(h.brake)h.v=Math.max(0,h.v-(.043+.093*pressure));
     else if(!gas)h.v=Math.max(0,h.v-.043);
     else if(h.v>limit)h.v=Math.max(limit,h.v-.115);
     else h.v=Math.min(limit,h.v+gas*(h.boost ? .142 : .058));
     h.vx+=(dir*Math.min(3.92,h.v*1.25)-h.vx)*(dir ? .225 : .31);
     h.x=clamp(h.x+h.vx,16,W-16);
     h.d+=h.v;
     if(h.v>.7&&(h.rough||h.brake||h.boost)&&clock%2===0){
       for(const s of [-1,1])wake.push({x:h.x+s*7,d:h.d-12,t:13,c:h.rough?track.ground[2]:h.boost?cyan:ink});
     }
     wake=wake.filter(p=>--p.t>0);
     for(const g of gates){
       if(!g.used&&Math.abs(g.d-h.d)<10&&Math.abs(h.x-g.x)<21){
         g.used=true;h.boost=82;
       }
     }
     if(h.d>=length){
       h.d=length;state='finish';celebrate=30;
       times[index]=ticks;best[index]=Math.min(best[index]??Infinity,ticks);
     }
   }
   function tree(x,y,q){
     const [shadow,dark,mid,high]=track.tree;
     const r=10+q%5;
     blob(x+3,y+5,r+1,shadow);blob(x,y,r,dark);
     blob(x-1,y-3,r-2,mid);blob(x-3,y-6,r-5,high);
     rect(x+4,y-8,3,3,high);rect(x+6,y-2,3,3,dark);
     if(!index){
       for(let j=0;j<4;j++){
         const a=j*1.57+q,b=x+Math.sin(a)*9,c=y+Math.cos(a)*9;
         rect(b-5,c-3,10,6,mid);rect(b-2,c-5,5,10,mid);rect(b-3,c-3,3,5,high);
       }
       rect(x-3,y-3,5,5,gold);
     }
   }
   function course(){
     const pos=Math.floor(car.d)+CY,rad=track.radius,e=track.edge;
     for(let y=0;y<H;y++){
       const z=pos-y,k=Math.max(0,z),x=road[k],l=left[k],r=right[k];
       const parity=(z>>4)&1;
       rect(0,y,W,1,track.ground[(z>>5)&1]);
       for(let j=0;j<6;j++){
         const edge=55-j*8+9*Math.sin(z*.023+j*.24)+5*Math.cos(z*.051);
         const coast=edge;
         rect(0,y,Math.min(l-9,Math.max(0,coast)),1,e[j]);
         rect(W-Math.min(W-r-9,Math.max(0,coast)),y,68,1,e[j]);
       }
       rect(l-8,y,rad*2+16,1,track.tree[0]);
       rect(l-6,y,rad*2+12,1,parity?paper:'#f34b4c');
       rect(l,y,rad*2,1,'#32364b');
       rect(l+2,y,rad*2-4,1,parity?'#555c6e':'#575e71');
       rect(l+5,y,1,1,'#c7cace');rect(r-6,y,1,1,'#c7cace');
       if((z&31)<15)rect(x-1,y,3,1,'#ffecab');
       if(Math.abs(z-27)<9||Math.abs(z-length)<9){
         for(let j=0;j<rad*2;j+=8)rect(l+j,y,Math.min(8,rad*2-j),1,((j+z)>>3)&1?paper:ink);
       }
     }
     for(let n=Math.floor((pos-H-25)/30);n*30<pos+25;n++){
       const z=n*30,k=Math.max(z,0),y=pos-z;
       for(const sign of [-1,1]){
         const q=Math.abs((n*381+sign*1427)^705),x=road[k]+sign*(rad+27+q%44);
         if(q%4!==1)tree(x,y,q);
         const tx=road[k]+sign*(rad+12+q%7);
         rect(tx,y,4,2,track.ground[2]);rect(tx+4,y-3,2,2,track.ground[2]);
         if(n%3===0){
           rect(road[k]+sign*(rad+10)-2,y,5,7,ink);
           rect(road[k]+sign*(rad+10)-2,y-2,5,4,gold);
         }
         if(q%3===0&&x>10&&x<W-10)tree(x+sign*32,y-17,q+3);
       }
     }
     for(const g of gates){
       const y=pos-g.d;
       if(g.used||y<-15||y>H+15)continue;
       rect(g.x-19,y-13,38,27,'#153f56');rect(g.x-17,y-11,34,23,'#069f9d');
       for(let j=-1;j<2;j++)for(let u=-11;u<=11;u++)
         rect(g.x+u,y-3+7*j+Math.abs(u)*.41,1,3,(Math.floor(clock/6)+j)%3===0?paper:cyan);
     }
     for(const z of [27,length]){
       if(Math.abs(pos-z-H/2)>H/2+24)continue;
       for(const s of [-1,1]){
         const x=road[z]+s*(rad+9),y=pos-z;
         rect(x-2,y-19,4,25,ink);rect(x-1,y-18,2,21,paper);
         for(let j=0;j<12;j++)rect(x+s*((j%4)*4+2)-1,y-18+Math.floor(j/4)*4,4,4,j%2===Math.floor(j/4)%2?ink:gold);
       }
     }
   }
   function vehicle(){
     for(const p of wake){
       const y=CY+car.d-p.d;
       rect(p.x-1,y,3,2+Math.floor(p.t/4),p.c);
     }
     ctx.save();ctx.translate(Math.round(car.x),CY+(car.rough&&car.v>1?clock%2:0));
     ctx.rotate(car.vx*.12);
     rect(-10,-13,22,32,'#25293c');rect(-8,-16,16,34,ink);
     for(const s of [-1,1]){
       rect(s*10-2,-11,5,9,ink);rect(s*10-2,6,5,9,ink);
       rect(s*12-1,-3,3,3,gold);
     }
     rect(-10,-13,20,27,'#c72548');rect(-8,-15,16,30,'#ff4245');
     rect(-9,-12,2,23,'#ff9363');rect(-2,-15,4,30,gold);
     rect(-8,-7,16,18,'#24324c');rect(-7,-6,14,4,'#1ea1b5');
     rect(-6,-6,8,2,'#93f1ea');rect(-6,-1,12,8,'#ff4644');
     rect(-2,-1,4,8,gold);rect(-10,12,20,3,ink);
     rect(-9,12,18,1,'#ff7960');
     for(const s of [-1,1]){
       rect(s*6-2,-14,5,3,paper);rect(s*6-2,14,5,2,car.brake?paper:'#fa3150');
       if(car.boost)rect(s*5-1,17,3,4+clock%6,cyan);
     }
     ctx.restore();
   }
   function hud(){
     panel(6,5,105,24);text('0'+(index+1),14,14,gold);text(track.name,33,14);
     panel(272,5,106,24);text(time(ticks),282,14,cyan);
     text('/ '+track.target+' S',328,14);
     panel(117,11,149,11);rect(121,15,141,3,'#545a79');rect(121,15,141*car.d/length,3,gold);
     if(state==='finish'){
       const medal=ticks<=track.target*60?'GOLD':ticks<=track.target*72?'SILBER':'BRONZE';
       panel(64,53,256,134);
       text('ZIEL  '+medal,192,67,gold,2,true);
       text('ZEIT '+time(ticks)+' S   BESTE '+time(best[index])+' S',192,94,paper,1,true);
       text(index===2?'GESAMT '+time(times.reduce((a,b)=>a+b,0))+' S':'DANACH  '+tracks[index+1].name,192,113,cyan,1,true);
       if(!celebrate)text(index===2?'A  NEUE RALLYE':'A  WEITER',192,142,gold,1,true);
       text('START  STRECKE WIEDERHOLEN',192,164,paper,1,true);
     }else if(state==='ready'){
       panel(82,47,220,52);
       text('KURVENWIND',192,57,gold,2,true);
       text('GOLD IN '+track.target+' S   TURBO AUF PFEILEN',192,83,cyan,1,true);
       panel(58,210,268,22);text('A/RT GAS    LINKS / RECHTS    B/LT BREMSEN',192,218,paper,1,true);
     }else{
       panel(8,210,107,21);text(String(Math.round(car.v*35))+' KM/H',16,217);
       for(let j=0;j<10;j++)rect(69+j*4,223-j,3,3+j,j*5.25<car.v*10?(car.boost?cyan:gold):'#4c4e6a');
       if(car.rough||car.boost){
         panel(295,210,80,21);text(car.rough?'NEBEN SPUR':'TURBO!',335,217,car.rough?gold:cyan,1,true);
       }
     }
   }
   function draw(){course();vehicle();hud()}
   start(0);draw();
   return {
     input,
     frame(present=true){simulate();pressed.clear();if(present)draw()},
     destroy(){held.clear();pressed.clear();wake=[]}
   };
 }
 window.ZKurvenwind={create};
})();
