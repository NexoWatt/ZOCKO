/* Bogenbucht · five original island greens. The host owns the frame clock and controls. */
(() => {
 'use strict';
 const W=384,H=240,ink='#151e3b',paper='#ffffeb',gold='#ffd45c',cyan='#70ffe5';
 const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
 // Greens are unions of rounded rectangles. The optional fourth collection adds sand.
 const holes=[
   {name:'PALMENKAP',par:2,tee:[65,151],cup:[318,87],
    green:[[26,87,137,107],[104,77,179,77],[226,44,132,108]],
    palms:[[178,177],[205,170],[68,59],[319,177]]},
   {name:'SICHELRIFF',par:3,tee:[62,162],cup:[321,164],aim:-90,
    green:[[24,48,80,147],[24,44,336,68],[280,44,80,151]],
    palms:[[139,157],[170,173],[232,136],[210,178]]},
   {name:'GOLDLAGUNE',par:2,tee:[57,120],cup:[326,120],aim:25,
    green:[[22,46,103,145],[22,44,339,54],[259,44,102,147],[22,137,339,55]],
    sand:[[133,52,85,39],[236,140,38,28]],
    palms:[[171,120],[205,120]]},
   {name:'ZICKZACK',par:3,tee:[53,75],cup:[330,165],
    green:[[24,43,207,65],[154,43,77,150],[154,127,206,66]],
    sand:[[91,44,43,33],[249,158,58,35]],
    palms:[[102,161],[58,149],[270,79],[311,61]]},
   {name:'FLUTTOR',par:5,tee:[49,72],cup:[332,163],aim:90,
    green:[[20,43,62,151],[20,137,200,57],[156,43,64,151],[156,43,207,56],[301,43,62,151]],
    sand:[[96,140,37,29],[236,68,43,31]],
    palms:[[118,91],[259,151],[247,181]]}
 ];
 const greens=[['#55d780','#4aca77'],['#84da6d','#76d266'],['#4cd6a4','#44cb97'],
   ['#a7d95f','#98ce54'],['#4bcec2','#42c1b6']];
 // Pixel lettering keeps the HUD readable on a scaled handheld screen.
 const glyph={"%":"19190204081313",".":"00000000000606",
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
     rect(x+3,y,w-6,h,ink);rect(x,y+3,w,h-6,ink);rect(x+1,y+1,w-2,h-2,ink);
     rect(x+3,y+1,w-6,1,'#455675');
   }
   function disc(x,y,r,c){
     for(let i=-r;i<=r;i++){
       const w=Math.round(Math.sqrt(r*r-i*i));
       rect(x-w,y+i,2*w+1,1,c);
     }
   }
   const held=new Set(),pressed=new Set();
   function input(k,on){
     if(on){
       if(!held.has(k))pressed.add(k);
       held.add(k);
     }else held.delete(k);
   }
   let index,hole,ball,angle,power,shots,state,clock=0,turn,wait,preview,trail;
   const layers=[],scores=[],map=new Uint8Array(W*H),safe=new Uint8Array(W*H);
   // Store rounded corners as horizontal runs so rendering and collision share one outline.
   function shape(box,pad,drop,radius,fill){
     const [a,b,w,h]=box,x=a-pad,y=b-pad+drop,n=w+pad*2,m=h+pad*2;
     const r=Math.min(radius+pad,Math.floor(m/2),Math.floor(n/2));
     for(let j=0;j<m;j++){
       const v=Math.max(0,r-Math.min(j,m-j-1));
       const d=Math.round(r-Math.sqrt(r*r-v*v));
       fill(x+d,y+j,n-2*d);
     }
   }
   function terrain(){
     layers.length=0;map.fill(0);safe.fill(0);
     for(const [pad,drop,c] of [[11,5,'#77f1e4'],[9,5,'#29bbbf'],[7,5,'#244466'],
        [7,3,'#9b574b'],[7,0,'#844839'],[6,0,'#ffc269'],[4,0,'#ffec9c'],[2,0,'#217765']]){
       for(const b of hole.green)shape(b,pad,drop,23,(x,y,w)=>layers.push([x,y,w,1,c]));
     }
     function paint(b,type){
       shape(b,0,0,type===1?23:14,(x,y,w)=>map.fill(type,y*W+x,y*W+x+w));
     }
     hole.green.forEach(b=>paint(b,1));
     (hole.sand||[]).forEach(b=>paint(b,2));
     const flecks=[];
     const rim=[3,-3,W*3,-W*3,2*W+2,2*W-2,-2*W+2,-2*W-2];
     for(let y=0;y<H;y++){
       let last='',start=0;
       for(let x=0;x<W;x++){
         const k=y*W+x,t=map[k];
         if(t&&rim.every(n=>map[k+n]))safe[k]=t;
         const c=t===2?(safe[k]?'#ffde84':'#f4bd63'):t===1?greens[index][((x+y)>>4)&1]:'';
         if(c!==last){
           if(last)layers.push([start,y,x-start,1,last]);
           last=c;start=x;
         }
         if(t===2&&(x*103+y*27)%73===0)flecks.push([x,y,2,1,'#e1ac55']);
       }
     }
     layers.push(...flecks);
   }
   const at=(x,y)=>safe[Math.round(x)+W*Math.round(y)];
   const aim=()=>Math.atan2(hole.cup[1]-ball.y,hole.cup[0]-ball.x);
   function init(i){
     hole=holes[index=i];terrain();
     ball={x:hole.tee[0],y:hole.tee[1],vx:0,vy:0};
     angle=hole.aim===undefined?aim():hole.aim*Math.PI/180;
     state='aim';turn=0;power=62;shots=[];trail=[];preview=null;wait=0;
   }
   function hit(){
     const speed=power*.049;
     return {x:ball.x,y:ball.y,vx:Math.cos(angle)*speed,vy:Math.sin(angle)*speed};
   }
   // The guide uses the same substeps, rail restitution and sand drag as the shot.
   function move(p){
     const steps=Math.ceil(Math.hypot(p.vx,p.vy));
     for(let j=0;j<steps;j++){
       let x=p.x+p.vx/steps;
       if(at(x,p.y))p.x=x;else p.vx*=-.79;
       let y=p.y+p.vy/steps;
       if(at(p.x,y))p.y=y;else p.vy*=-.79;
       if((p.x-hole.cup[0])**2+(p.y-hole.cup[1])**2<42){
         p.x=hole.cup[0];p.y=hole.cup[1];return 'sunk';
       }
     }
     const v=Math.hypot(p.vx,p.vy),loss=at(p.x,p.y)===2 ? .093 : .029;
     if(v<=loss){p.vx=p.vy=0;return 'stop'}
     p.vx*=1-loss/v;p.vy*=1-loss/v;
     return '';
   }
   function predict(){
     const p=hit(),dots=[];
     let dist=0,end;
     do{
       const x=p.x,y=p.y;
       end=move(p);
       dist+=Math.hypot(p.x-x,p.y-y);
       if(dist>=8){dist-=8;dots.push([p.x,p.y])}
     }while(!end);
     return {dots,x:p.x,y:p.y,goal:end==='sunk'};
   }
   function simulate(){
     clock++;
     if(pressed.has('start'))return init(index);
     if(state==='sunk'){
       if(wait>0)wait--;
       else if(pressed.has('a'))init((index+1)%holes.length);
       return;
     }
     if(pressed.has('b')&&shots.length){
       const snap=shots.pop();
       ball=snap.ball;angle=snap.angle;power=snap.power;preview=null;
       state='aim';trail=[];turn=0;return;
     }
     if(state==='roll'){
       trail.unshift([ball.x,ball.y]);trail.length=Math.min(8,trail.length);
       const end=move(ball);
       if(end==='sunk'){
         scores[index]=shots.length;wait=20;state='sunk';
       }else if(end==='stop'){
         state='aim';angle=aim();preview=null;trail=[];
       }
       return;
     }
     const active=k=>Number(held.has(k)||pressed.has(k));
     const dir=active('right')-active('left'),strength=active('up')-active('down');
     turn=dir?turn+1:0;
     if(dir||strength){
       angle+=dir*(turn<10 ? .012 : turn<28 ? .031 : .055);
       power=clamp(power+strength,10,100);
       preview=null;
     }
     if(pressed.has('a')){
       shots.push({ball,angle,power});ball=hit();state='roll';turn=0;
     }
   }
   function palm(x,y){
     disc(x,y+5,16,'#168aa3');disc(x,y+2,15,'#974d46');disc(x,y,15,'#fed377');
     disc(x-2,y-2,11,'#ffec99');rect(x+3,y,4,8,'#b7673a');
     for(let i=0;i<7;i++){
       const a=i*.898+.35;
       for(let j=12;j>=1;j-=2){
         const u=x+j*Math.cos(a),v=y-4+j*Math.sin(a),w=j===12?2:4;
         rect(u-w,v-w+3,w*2,w*2,'#176459');
         rect(u-w,v-w,w*2,w*2,i%2?'#158e59':'#24ad62');
         rect(u-2,v-w,4,2,'#a9ed69');
       }
     }
     rect(x-2,y-7,5,5,'#69423c');rect(x-1,y-7,3,2,gold);
   }
   function paintBase(){
     rect(0,0,W,H,'#1cbcd3');
     for(let y=0;y<H;y+=4)for(let x=0;x<W;x+=4){
       const wave=Math.sin((x+y)*.041)+Math.cos((x-2*y)*.085)+Math.sin(y*.19);
       if(wave>.65)rect(x,y,4,4,wave>1.3?'#1aabc9':'#16b4cd');
     }
     for(const run of layers)rect(...run);
     for(const [x,y] of hole.palms)palm(x,y);
     disc(...hole.tee,8,'#288767');disc(...hole.tee,6,'#a6efaa');
     const [x,y]=hole.cup;
     disc(x,y,10,'#278960');disc(x,y,8,paper);disc(x,y,7,ink);
     rect(x-1,y-25,3,24,ink);rect(x,y-25,1,23,paper);
   }
   let base,baseIndex;
   function scenery(){
     if(!base||index!==baseIndex){
       paintBase();
       if(ctx.getImageData&&ctx.putImageData){
         base=ctx.getImageData(0,0,W,H);baseIndex=index;
       }
     }else ctx.putImageData(base,0,0);
     for(let n=0;n<128;n++){
       const x=(n*43+Math.floor(clock*.09)+32)%W,y=(n*83+11)%H;
       if(hole.green.some(([a,b,w,h])=>x>a-22&&x<a+w+13&&y>b-11&&y<b+h+17))continue;
       if(hole.palms.some(([px,py])=>Math.abs(x-px)<24&&Math.abs(y-py)<18))continue;
       if(Math.sin(n*35+clock*.065)>.12)rect(x,y,4+(n%6),1,'#96edec');
     }
     const [x,y]=hole.cup;
     for(let j=0;j<16;j++){
       const v=y-25+Math.sin(j*.22-clock*.1)*j*.12;
       rect(x+j+1,v,1,11-j*.47,'#962d56');rect(x+j+1,v,1,9-j*.47,'#ff4061');
     }
     rect(x+3,y-23,4,2,paper);rect(x-1,y-27,3,3,gold);
   }
   function guide(){
     if(!preview)preview=predict();
     const {x,y,dots,goal}=preview;
     for(const [i,[u,v]] of dots.entries()){
       rect(u-1,v-1,3,3,'#28755d');rect(u-1,v-1,2,2,(i-Math.floor(clock/6))%5===0?gold:paper);
     }
     for(let j=0;j<10;j++){
       const a=j*.628+clock*.035,r=goal?13:6;
       rect(x+Math.cos(a)*r-1,y+Math.sin(a)*r-1,2,2,goal?gold:ink);
     }
     for(const s of [-1,1])for(let t=0;t<6;t++){
       const a=angle+s*.62;
       rect(ball.x+16*Math.cos(angle)-t*Math.cos(a),ball.y+16*Math.sin(angle)-t*Math.sin(a),3,3,ink);
     }
   }
   function hud(){
     panel(5,5,134,23);text('0'+(index+1)+'/05',13,13,cyan);text(hole.name,53,13);
     panel(235,5,144,23);text('PAR '+hole.par,245,13,gold);text('SCHLAEGE '+shots.length,293,13);
     if(state==='sunk'){
       panel(68,58,248,122);
       const final=index===holes.length-1,d=shots.length-hole.par;
       const name=shots.length===1?'ASS!':d===0?'PAR!':d<0?'UNTER PAR!':'EINGELOCHT!';
       text(name,192,74,gold,2,true);
       text(hole.name+'   '+shots.length+' / PAR '+hole.par,192,100,paper,1,true);
       const total=scores.slice(0,index+1).reduce((a,b)=>a+b,0);
       text('GESAMT '+total+' / PAR '+holes.slice(0,index+1).reduce((a,b)=>a+b.par,0),192,120,cyan,1,true);
       if(!wait)text(final?'A  NEUE RUNDE':'A  NAECHSTE BAHN',192,151,gold,1,true);
       return;
     }
     panel(5,211,374,24);
     text('KRAFT',13,220);rect(51,219,65,9,'#3b5277');
     rect(52,220,.63*power,7,power>84?'#ff9b55':cyan);
     text(power+'%',122,220,gold);
     text('HOCH / RUNTER   A SCHLAG   B ZURUECK',155,220);
   }
   function draw(){
     scenery();
     if(state==='aim')guide();
     else for(const [x,y] of trail)rect(x-1,y-1,3,3,'#b9ffbf');
     if(state!=='sunk'){
       disc(ball.x+1,ball.y+2,5,'#287863');disc(ball.x,ball.y,5,ink);
       disc(ball.x,ball.y,4,'#afdff5');disc(ball.x-1,ball.y-1,3,paper);
     }
     hud();
   }
   init(0);draw();
   return {
     input,
     frame(present=true){simulate();pressed.clear();if(present)draw()},
     destroy(){held.clear();pressed.clear();base=null;layers.length=0}
   };
 }
 window.ZBogenbucht={create};
})();
