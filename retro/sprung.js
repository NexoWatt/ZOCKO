/* Wolkensaat · original, self-contained 384×240 adventure for ZOCKO.
 * One simulation step per frame. The host owns the canvas, timing and controls.
 */
(() => {
 'use strict';
 const W=384,H=240,PI=Math.PI,TAU=2*PI;
 const clamp=(n,min,max)=>Math.max(min,Math.min(max,n));
 const ink='#192143',paper='#fffbe6',gold='#ffd449',mint='#99ffd0';
 // Each island has a gap before it, width, surface height, and an optional feature.
 const stages=[
  {
   name:'TAUWIESE',sky:['#42addd','#92e8ec','#ffe7ac'],mist:'#e8ffff',cloud:'#bcedf9',
   far:'#92d7d3',near:'#63bfbf',sod:['#dcfa72','#7dd34e','#339465'],shade:'#1a6670',
   rock:['#914f55','#6c4258','#4b3857'],crown:['#297d69','#43ae6e','#a6e960'],
   islands:[
    [0,151,183],[42,102,148],[49,110,174],[47,83,133],[51,106,166,'thorn'],
    [48,114,141,'lamp'],[53,69,105],[46,114,144,'thorn'],[58,98,174],
    [60,82,136],[56,135,156,'exit']
   ]
  },{
   name:'ABENDHAIN',sky:['#8954cb','#ff929f','#ffca7e'],mist:'#fff0df',cloud:'#ffbdd1',
   far:'#d386ab',near:'#9a639e',sod:['#ffeb89','#ffac53','#c65363'],shade:'#773870',
   rock:['#984673','#66355c','#382d57'],crown:['#a93c76','#ee5579','#ffb46f'],
   islands:[
    [0,124,179],[60,68,149,'lift'],[71,100,125],[65,87,172,'thorn'],[62,62,143,'lift'],
    [85,113,154,'lamp'],[56,78,105],[85,65,123,'lift'],[54,106,169,'thorn'],
    [48,72,133],[73,75,136,'lift'],[79,98,166,'thorn'],[58,128,140,'exit']
   ]
  },{
   name:'STERNENMEER',sky:['#172054','#3952a0','#939ae8'],mist:'#b6c7f7',cloud:'#7486d1',
   far:'#5366b4',near:'#3d4898',sod:['#b8ffe6','#4bd9c6','#25949f'],shade:'#2c5689',
   rock:['#525396','#423e7e','#2b2a5b'],crown:['#4b38a0','#8050cc','#ed84dc'],
   islands:[
    [0,127,185],[78,80,138],[68,59,107,'lift'],[78,91,157,'thorn'],[72,75,134,'bee'],
    [55,50,175,'lift'],[77,112,137,'lamp'],[76,87,166,'thorn'],[67,72,127,'bee'],
    [68,57,90,'lift'],[84,80,145,'thorn'],[75,68,154,'bee'],[73,58,139,'lift'],
    [82,102,115],[78,133,168,'exit']
   ]
  }
 ];
 const sprite=[
  '    bb       bbb   ',
  '   bffcbb  bbgffb  ',
  '   bcgggbbbggggb   ',
  '    bbbbgcgbbbb    ',
  '       bbgb        ',
  '     bbbbbbbbb     ',
  '   bbyyyyyyyyybb   ',
  '  byywwwwyyyyyyyb  ',
  ' byywwyyyyoooooyyb ',
  ' byyyyoobbbbbbboob ',
  ' byyyobbbbwbbbwbbb ',
  ' byyoobbbbwbbbwbbb ',
  ' byyoobbbbbbbbbbbb ',
  '  byyooppbbbbbbob  ',
  '   bbbyyoooooobb   ',
  '    bccggggggcb    ',
  '    bbccccccbb     ',
  '     byyyoob       ',
  '      bbbbb        '
 ];
 const palette={b:ink,w:paper,f:'#effc84',c:'#129eab',g:'#53efcb',y:gold,o:'#ff973e',p:'#ff6574'};
 // Pixel lettering keeps the HUD readable on a scaled handheld screen.
 const glyph={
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
   const rect=(x,y,w,h,color)=>{
     ctx.fillStyle=color;
     ctx.fillRect(Math.round(x),Math.round(y),Math.round(w),Math.round(h));
   };
   function disc(x,y,r,color){
     // Horizontal spans with integer edges for round, pixel-aligned shapes.
     for(let j=0;j<=r;j++){
       const w=Math.round(Math.sqrt(r*r-j*j));
       rect(x-w,y+j,w*2+1,1,color);
       if(j)rect(x-w,y-j,w*2+1,1,color);
     }
   }
   function text(s,x,y,color=paper,scale=1,center=false){
     if(center)x-=Math.floor((s.length*6-1)*scale/2);
     for(const ch of s){
       for(const [u,v] of letters[ch]||[])rect(x+u*scale,y+v*scale,scale,scale,color);
       x+=6*scale;
     }
   }
   function panel(x,y,w,h){
     rect(x+3,y,w-6,h,ink);rect(x,y+3,w,h-6,ink);
     rect(x+1,y+1,w-2,h-2,ink);rect(x+3,y+1,w-6,1,'#49507a');
   }
   function spark(x,y,r,c){
     rect(x-r,y,r*2+1,1,c);rect(x,y-r,1,r*2+1,c);
     if(r>2)rect(x-1,y-1,3,3,c);
   }
   const held=new Set(),pressed=new Set();
   let index=0,scene,islands,seeds,last,clock=0,cam=0,phase,hero,checkpoint;
   let scores=[],particles=[],message='',ttl=0,sky;
   function input(k,on){
     if(on){
       if(!held.has(k))pressed.add(k);
       held.add(k);
     }else held.delete(k);
   }
   function restart(){
     const p=islands[checkpoint];
     hero={x:p.x+(checkpoint?p.w/2:46), y:p.y, vx:0,vy:0,dir:1,ground:p,air:true,
       grace:6,queue:0,bob:0,land:0,blink:35,glide:false};
     cam=clamp(hero.x-121,0,last.x+last.w-W);
   }
   function init(i){
     index=i;scene=stages[i];phase='play';checkpoint=0;clock=0;ttl=0;
     let x=0;
     islands=scene.islands.map(([gap,w,y,kind],id)=>{
       x+=gap;
       const item={id,x,w,y,base:y,kind};
       x+=w;
       return item;
     });
     last=islands[islands.length-1];
     particles=[];seeds=[];
     for(const p of islands){
       if(p.kind==='exit')continue;
       addSeed(p,p.id===0?94:p.w*.43,p.kind==='thorn'?49:25);
       if(p.id%3===0)addSeed(p,p.w+22,51);
     }
     function addSeed(p,dx,dy){seeds.push({p,x:p.x+dx,dy,taken:false})}
     scores[i]=0;restart();
     sky=ctx.createLinearGradient(0,0,0,H);
     scene.sky.forEach((v,n)=>sky.addColorStop(n/2,v));
   }
   function announce(s,t=105){message=s;ttl=t}
   function scatter(x,y,c,n=8){
     for(let i=0;i<n;i++){
       const a=TAU*i/n,d=.6+(i%5)*.49;
       particles.push({x,y,vx:Math.cos(a)*d,vy:Math.sin(a)*d-.7,life:19+i%13,c:i%3===0?paper:c});
     }
   }
   function lose(){
     scatter(hero.x,hero.y-8,'#ff746f',14);
     phase='lost';announce('ZUM LEUCHTSTEIN',38);
   }
   function seedY(s){return s.p.y-s.dy+Math.sin(clock*.064+s.x)*2.5}
   function hazard(p){
     return p.kind==='thorn'?[p.x+p.w*.52,p.y-5,13,5]:
       [p.x+p.w*(.5+.32*Math.sin(clock*.038+p.id)),p.y-34+11*Math.cos(clock*.055+p.id),8,7];
   }
   function simulate(){
     clock++;
     if(ttl>0)ttl--;
     particles=particles.filter(p=>--p.life>0);
     for(const p of particles){p.x+=p.vx;p.y+=p.vy;p.vy+=.105}
     if(phase==='won'){
       if(ttl===0&&(pressed.has('start')||pressed.has('a'))){scores=[];init(0)}
       return;
     }
     if(phase==='clear'){
       if(ttl===0)init(index+1);
       return;
     }
     if(phase==='lost'){
       if(!ttl){restart();phase='play'}
       return;
     }
     if(pressed.has('start')){restart();announce('NEUER ANLAUF',60);return}
     const h=hero;
     for(const p of islands){
       if(p.kind!=='lift')continue;
       const prior=p.y;
       p.y=p.base+Math.sin(clock*.03+p.id)*17;
       if(h.ground===p)h.y+=p.y-prior;
     }
     h.blink=Math.max(0,h.blink-1);h.land=Math.max(0,h.land-1);
     if(pressed.has('a')||pressed.has('up'))h.queue=7;
     if(h.queue>0){
       if(h.grace>0||h.air){
         if(h.grace<=0)h.air=false;
         h.vy=h.grace>0?-5.85:-5.15;
         h.grace=0;h.ground=null;h.queue=0;h.land=0;
         scatter(h.x,h.y-1,h.air?mint:gold);
       }else h.queue--;
     }
     const dx=Number(held.has('right'))-Number(held.has('left'));
     if(dx){
       h.vx=clamp(h.vx+dx*(h.ground ? .48 : .31),-2.48,2.48);
       h.dir=dx;
     }else h.vx*=h.ground ? .64 : .84;
     h.x=clamp(h.x+h.vx,7,last.x+last.w-8);
     h.bob+=Math.abs(h.vx)*.19;
     const prior=h.y;
     h.glide=held.has('b')&&h.vy>=0&&!h.ground;
     h.vy=Math.min(h.vy+.29,h.glide?1.16:6.7);
     h.y+=h.vy;
     if(h.y<37){h.y=37;h.vy=0}
     const prev=h.ground;
     h.ground=null;
     for(const p of islands){
       if(h.x<p.x-5||h.x>p.x+p.w+5||h.vy<0||prior>p.y+.6||h.y<p.y)continue;
       if(!prev){
         h.land=6;
         if(h.vy>3)scatter(h.x,p.y-1,mint,4);
       }
       h.y=p.y;h.vy=0;h.ground=p;h.air=true;h.grace=6;h.glide=false;
       if(p.kind==='lamp'&&checkpoint!==p.id){
         checkpoint=p.id;announce('LEUCHTSTEIN AKTIV');scatter(p.x+p.w/2,p.y-13,mint,20);
       }
       break;
     }
     if(!h.ground&&h.grace>0)h.grace--;
     if(h.y>H+18)return lose();
     for(const p of islands){
       if(p.kind!=='thorn'&&p.kind!=='bee')continue;
       const [x,y,hw,hh]=hazard(p);
       if(h.blink===0&&Math.abs(h.x-x)<hw+6&&Math.abs(h.y-9-y)<hh+8)return lose();
     }
     for(const s of seeds){
       if(!s.taken&&Math.abs(h.x-s.x)<14&&Math.abs(h.y-12-seedY(s))<18){
         s.taken=true;scores[index]++;
         scatter(s.x,seedY(s),gold,10);
         if(scores[index]===seeds.length)announce('ALLE KERNE GEFUNDEN');
       }
     }
     if(h.ground===last&&Math.abs(h.x-(last.x+last.w-45))<25){
       phase=index===stages.length-1?'won':'clear';
       scatter(h.x,h.y-20,gold,48);
       announce('GARTEN ERREICHT!',phase==='won'?34:72);
     }
     cam+=.14*(clamp(h.x-127,0,last.x+last.w-W)-cam);
   }
   function cloud(x,y,w,h){
     const shade=scene.cloud,light=scene.mist;
     rect(x+5,y,w-10,3,shade);
     rect(x,y-4,w,5,light);
     rect(x+6,y-8,w-12,7,light);
     rect(x+w*.23,y-h,w*.37,h,light);
     rect(x+w*.31,y-h-3,w*.22,4,light);
     rect(x+w*.55,y-h*.7,w*.26,h*.7,light);
     rect(x+w*.3,y-3,w*.7-2,3,shade);
     rect(x-10,y+6,w*.34,2,shade);
   }
   function backdrop(){
     rect(0,0,W,H,sky);
     const night=index===2,day=index===0;
     const sx=289-cam*.036,sy=62;
     ctx.globalAlpha=.16;disc(sx,sy,40,paper);ctx.globalAlpha=.24;disc(sx,sy,32,paper);
     ctx.globalAlpha=1;
     disc(sx,sy,24,night?'#dce4ff':day?'#fffbd1':'#fff794');
     if(night)disc(sx+9,sy-7,20,'#35488f');
     for(let i=0;i<(night?48:13);i++){
       const x=((19+i*127-cam*.088+1200)%400)-8,y=28+(i*61)%105;
       if(Math.sin(clock*.041+i*29)>.1)spark(x,y,i%3===0?2:0,paper);
     }
     for(let i=0;i<6;i++)cloud((i*104-(clock*.11+cam*.16)%624+624)%624-84,45+(i*29)%65,46+i%3*17,13+i%2*8);
     for(let k=0;k<2;k++){
       const speed=k ? .28 : .15,width=k?6:8;
       for(let i=0;i<=W+width;i+=width){
         const u=(i+Math.floor(cam*speed/width)*width);
         const y=Math.round(164+k*18+Math.sin(u*.035+2*k)*20+Math.cos(u*.073+1+k)*12);
         rect(i-Math.floor(cam*speed)%width,y,width,H-y,k?scene.near:scene.far);
       }
     }
     // Distant orchard islands with waterfalls fading into the cloud bank.
     for(let i=0;i<3;i++){
       const x=Math.floor((178+i*218-cam*.35+1962)%654)-90;
       const y=98+(i*31)%39;
       if(x<-73||x>W)continue;
       const c=scene.near;
       rect(x+11,y-22,3,23,c);disc(x+12,y-22,10,c);disc(x+22,y-18,8,c);
       rect(x+36,y-14,3,16,c);disc(x+38,y-15,7,c);
       for(let r=0;r<6;r++)rect(x+r*5,y+r*4,63-r*10,4,c);
       rect(x+42,y,6,86,scene.cloud);rect(x+44,y,2,84,scene.mist);
       for(let k=0;k<4;k++)rect(x+43+k%2*4,y+(clock*.62+21*k)%78,1,6,paper);
     }
     for(let i=0;i<8;i++)cloud((i*82-(clock*.16+cam*.47)%656+656)%656-86,202+(i*17)%32,94,15+i%3*5);
     rect(0,233,W,7,scene.mist);
   }
   function tree(x,y){
     const [d,m,l]=scene.crown;
     rect(x-3,y-31,7,31,scene.rock[2]);rect(x-1,y-25,2,25,scene.rock[0]);
     rect(x-10,y-20,14,4,scene.rock[2]);rect(x+1,y-24,12,4,scene.rock[2]);
     for(const [dx,dy,r] of [[-13,-31,13],[12,-34,14],[1,-46,17]]){
       disc(x+dx,y+dy,r,d);disc(x+dx-1,y+dy-3,r-2,m);disc(x+dx-4,y+dy-6,r-6,l);
       rect(x+dx-7,y+dy-10,4,2,mint);rect(x+dx+2,y+dy+1,3,3,paper);
       rect(x+dx+7,y+dy+1,3,3,gold);
     }
   }
   function flower(x,y,c){
     rect(x,y-7,1,7,scene.shade);rect(x+1,y-4,2,2,scene.sod[1]);
     rect(x-1,y-10,3,6,c);rect(x-3,y-8,7,2,c);rect(x-1,y-8,3,2,'#ffab3a');
   }
   function island(p){
     const x=Math.round(p.x-cam),y=Math.round(p.y),w=p.w;
     if(x+w<-40||x>W+32)return;
     const [a,b,c]=scene.rock,[hi,grass,low]=scene.sod;
     if((p.id===0||p.id%4===0)&&p.kind!=='exit')tree(x+(p.id===0?14:w-7),y);
     if(p.kind==='lift'){
       rect(x-2,y-2,w+4,10,ink);rect(x,y,w,6,'#acfbe7');
       rect(x+4,y+7,w-8,4,scene.shade);
       for(let i=0;i<3;i++){
         const xx=x+w/2+(i-1)*12;
         rect(xx-2,y+1,4,2,'#3791b3');
         spark(xx,y+16+(i*7+clock*.33)%18,2,paper);
       }
       return;
     }
     const rows=p.id===0||p.kind==='exit'?13:6;
     for(let i=0;i<rows;i++){
       const offset=i*(rows===13?3:6);
       if(w-2*offset<=4)break;
       rect(x+offset,y+5+i*6,w-2*offset,7,c);
       rect(x+offset+1,y+5+i*6,w-2*offset-3,5,i<3?b:c);
       for(let k=offset+3;k<w-offset-10;k+=11){
         const q=(p.id*5+k*13+i*29)%7;
         if(q<5)rect(x+k,y+6+i*6,q+3,4,i<2?a:b);
       }
     }
     rect(x-2,y-1,w+4,9,scene.shade);
     rect(x-2,y,w+4,6,grass);
     rect(x-2,y-1,w+4,3,hi);
     for(let i=0;i<w-3;i+=7){
       const seed=(p.id*127+i*17)%49;
       rect(x+i,y+4,5,3+seed%5,low);rect(x+i,y+2,3,3+seed%3,grass);
       if(seed%4===0)rect(x+i,y-4,2,4,hi);
       if(seed%3===1&&seed<24)flower(x+i+2,y-1,seed%2?paper:'#ff7a91');
       if(seed%5===4){
         const n=2+seed%7;
         for(let j=0;j<n;j++){
           const sway=Math.sin(clock*.031+i)*j*.44;
           rect(x+i+sway,y+7+j*3,2,4,scene.shade);
           rect(x+i+sway+(j%2?-2:1),y+9+j*3,3,2,grass);
         }
       }
     }
     if(p.kind==='lamp'){
       const on=checkpoint===p.id;
       rect(x+w/2-3,y-21,6,21,ink);rect(x+w/2-5,y-4,10,4,scene.rock[0]);
       disc(x+w/2,y-23,9,ink);disc(x+w/2,y-23,7,on?mint:'#6a6891');
       spark(x+w/2,y-23,4,paper);
       if(on)spark(x+w/2,y-38+Math.sin(clock*.1)*3,2,mint);
     }else if(p.kind==='exit'){
       const xx=x+w-45;
       rect(xx-3,y-36,6,36,scene.shade);rect(xx-1,y-36,3,36,mint);
       for(let i=0;i<7;i++){
         const t=clock*.021+i*TAU/7;
         const u=xx+Math.cos(t)*14,v=y-40+Math.sin(t)*14;
         disc(u,v,8,'#ef6191');disc(u,v-2,6,'#ff9ea5');spark(u,v-4,2,paper);
       }
       disc(xx,y-40,11,ink);disc(xx,y-40,9,gold);spark(xx,y-40,5,paper);
     }else if(p.kind==='thorn'||p.kind==='bee'){
       const [u,v]=hazard(p),xx=u-cam;
       if(p.kind==='thorn'){
         for(let i=-1;i<=1;i++)for(let j=0;j<=6;j++){
           rect(xx+i*9-j/2-1,y-13+2*j,j+2,2,ink);
           rect(xx+i*9-j/2,y-12+2*j,j,2,j<2?paper:'#ff4971');
         }
       }else{
         disc(xx-7,v-5,4,paper);disc(xx+7,v-5,4,paper);
         disc(xx,v,9,ink);disc(xx,v-1,7,'#ef3062');
         rect(xx-5,v-3,4,2,ink);rect(xx+2,v-3,4,2,ink);
         rect(xx-4,v+3,9,2,ink);rect(xx,v+7,2,5,ink);
       }
     }
   }
   function seed(x,y,twinkle){
     if(twinkle){ctx.globalAlpha=.21;disc(x,y,11,'#ffed68');ctx.globalAlpha=1}
     for(let j=-7;j<=7;j++){
       const w=Math.floor((7-Math.abs(j))*.76)+1;
       rect(x-w,y+j,2*w+1,1,'#8e532b');
       if(w>1)rect(x-w+1,y+j,2*w-1,1,'#ff9416');
       if(w>2)rect(x-w+1,y+j-1,w+1,1,gold);
     }
     spark(x-1,y-2,2,paper);
     if(twinkle&&Math.sin(clock*.1+x)>.55)spark(x+6,y-7,2,paper);
   }
   function drawHero(){
     const h=hero;
     if(phase==='lost')return;
     const walk=!!h.ground&&Math.abs(h.vx)>.23;
     const bob=walk?Math.sin(h.bob)*1.5:Math.sin(clock*.065)*.8;
     const x=Math.round(h.x-cam),y=Math.round(h.y);
     if(h.ground)rect(x-9,y,18,2,scene.shade);
     ctx.save();ctx.translate(x,y);ctx.scale(h.dir,1);
     if(h.glide){
       for(let i=-2;i<=2;i++){
         const yy=Math.abs(i)*2-25;
         rect(i*7-4,yy,9,5,ink);rect(i*7-3,yy,7,4,mint);
       }
     }
     for(const i of [-1,1]){
       const dy=h.ground?(walk?Math.min(0,Math.sin(h.bob)*i*3):0):i*2-2;
       rect(i*4-2,dy-5,5,5,ink);rect(i*4-1,dy-3,4,2,'#ff793b');
     }
     ctx.translate(0,Math.round(-21+bob+h.land*.52));
     for(let u=0;u<10;u++)rect(-5-u,14+Math.sin((u+clock*.44)*.55),2,3,'#01bfc0');
     for(let j=0;j<sprite.length;j++)for(let i=0;i<sprite[j].length;i++){
       const c=sprite[j][i];
       if(c!==' ')rect(i-9,j,1,1,(j===10||j===11)&&c==='w'&&clock%209<7?ink:palette[c]);
     }
     ctx.restore();
     if(!h.ground&&h.air)spark(x,y+4,2,paper);
   }
   function hud(){
     panel(7,6,102,20);text('0'+(index+1),14,13,mint);text(scene.name,32,13);
     panel(310,6,67,20);seed(321,16,false);
     text(String(scores[index]).padStart(2,'0')+'/'+seeds.length,336,13,gold);
     rect(125,15,168,3,'#1c3467');
     rect(125,15,168*hero.x/(last.x+last.w),3,mint);
     disc(125+Math.round(168*hero.x/(last.x+last.w)),16,3,paper);
     if(phase==='won'||phase==='clear'){
       const won=phase==='won',n=scores.reduce((a,b)=>a+b,0);
       const total=stages.slice(0,index+1).reduce((a,s)=>a+s.islands.length-1+Math.ceil((s.islands.length-1)/3),0);
       panel(64,68,256,99);
       text(won?'WOLKEN IN BLUETE':'GARTEN ERREICHT',192,83,gold,2,true);
       text(n+' VON '+total+' SONNENKERNEN',192,109,paper,1,true);
       text(n===total?'PERFEKTE ERNTE!':won?'DIE WINDBLUMEN BLUEHEN!':'WEITER ZUM NAECHSTEN GARTEN',192,126,mint,1,true);
       if(won&&ttl===0)text('A  NOCH EINE RUNDE',192,147,gold,1,true);
       return;
     }
     let hint='';
     if(ttl>0)hint=message;
     else if(hero.x<210)hint=['A  SPRINGEN    A+A  LUFTSPRUNG    B  GLEITEN','HALTE B IM FALL ZUM GLEITEN','WEICHE DEN ROTEN SUMMERN AUS'][index];
     if(hint){
       const w=hint.length*6+18;
       panel((W-w)/2,213,w,20);text(hint,W/2,220,paper,1,true);
     }
   }
   function draw(){
     backdrop();
     for(const p of islands)island(p);
     for(const s of seeds)if(!s.taken&&s.x>cam-12&&s.x<cam+W+12)seed(s.x-cam,seedY(s),true);
     drawHero();
     for(const p of particles)spark(p.x-cam,p.y,p.life>12?1:0,p.c);
     hud();
   }
   init(0);draw();
   return {
     input,
     frame(present=true){simulate();pressed.clear();if(present)draw()},
     destroy(){held.clear();pressed.clear();particles=[]}
   };
 }
 window.ZSprung={create};
})();
