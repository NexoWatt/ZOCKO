/* JETSTROM · standalone lane flyer. Only the active flight holds a RAF. */
(() => {
  'use strict';
  // Change only the backing store. Physics, input and HDMI use the original coordinates and timing.
  function autoScale(){
    let level=0, slow=0, stable=0;
    return {
      get ratio(){return [1,.85,.7,.6][level]},
      reset(full=false){slow=stable=0;if(full)level=0},
      observe(fps,p95,target){
        const before=level;
        slow=fps<target*.88||p95>1700/target?slow+1:0;
        stable=fps>=target*.97&&p95<1200/target?stable+1:0;
        if(slow>=2){level=Math.min(3,level+1);slow=0}
        if(stable>=6){level=Math.max(0,level-1);stable=0}
        return before!==level;
      }
    };
  }
  window.jetStart = function (onExit) {
    if (window.jetInput) return;
    let cfg=window.ZockoQuality?.settings()||{limit:60,mode:'balanced'};
    const render=autoScale();
    let due=0, measured=0, probe=0, sample=[], note='';
    const canvas = document.createElement('canvas');
    const g = canvas.getContext('2d', {alpha: false});
    const sky = document.createElement('canvas');
    canvas.id = 'jetstrom-flight';
    canvas.tabIndex = -1;
    canvas.setAttribute('role','application');
    canvas.setAttribute('aria-label','Jetstrom. Links und rechts lenken, A zum Starten, B für Pause oder Menü.');
    canvas.style.cssText = 'position:fixed;inset:0;display:block;width:100%;height:100%;margin:0;padding:0;z-index:2147483647;touch-action:none;user-select:none;background:#10152c;border:0;outline:0;cursor:pointer;';
    document.body.appendChild(canvas);
    canvas.focus({preventScroll:true});
    let W, H, mid, step, horizon, altitude, unit, bottom, compact;
    let mode='ready', frame=0, last=0, best=0, distance=0, score=0, hp=3;
    let lane=0, target=0, roll=0, time=0, combo=0, gates=[], next=0, index=0, prev=0;
    let flash=0, hit=false, add=0, oldBest=0, rects=[];
    const lemon='#ffdd42', paper='#f8fbff', cyan='#78f8ff', ink='#10132b';
    try { best=Math.max(0,Number(localStorage.getItem('jetBest'))||0); } catch (_) {}
    function poly(ctx,color,...pts) {
      ctx.fillStyle=color;
      ctx.beginPath();
      ctx.moveTo(pts[0],pts[1]);
      for(let i=2;i<pts.length;i+=2) ctx.lineTo(pts[i],pts[i+1]);
      ctx.closePath();
      ctx.fill();
    }
    function shape(color,...pts) { poly(g,color,...pts); }
    function line(color,w,x,y,u,v){
      g.strokeStyle=color; g.lineWidth=w; g.beginPath(); g.moveTo(x,y); g.lineTo(u,v); g.stroke();
    }
    function text(str,x,y,size,color=paper,align='center',italic=false) {
      g.font=(italic?'italic 900 ':'bold ')+size+'px Arial, sans-serif';
      g.fillStyle=color; g.textAlign=align; g.textBaseline='middle';
      g.fillText(String(str),x,y);
    }
    function resize(){
      const box=canvas.getBoundingClientRect();
      W=box.width; H=box.height;
      if(W<1||H<1) return;
      const base=Math.min(devicePixelRatio||1,({eco:960,balanced:1600,performance:2160}[cfg.mode]||1600)/Math.max(W,H),2.5);
      const scale=Math.min(base,Math.max(720/Math.max(W,H),base*render.ratio));
      canvas.width=sky.width=Math.ceil(W*scale);
      canvas.height=sky.height=Math.ceil(H*scale);
      g.setTransform(scale,0,0,scale,0,0);
      compact=W/H<1.17;
      mid=W/2; unit=Math.min(W/620,H/420);
      step=Math.min(H*.34,W*.207);
      horizon=H*(compact?.36:.415);
      altitude=H*(compact?.698:.765);
      bottom=altitude-horizon;
      drawSky(scale);
      draw();
    }
    // Static facets are cached at the output resolution to keep slower devices cool.
    function drawSky(scale) {
      const c=sky.getContext('2d');
      c.scale(scale,scale);
      const h=horizon, sunX=mid+step*.60, sunY=h*.70;
      let seed=213;
      const random=()=>((seed=(seed*16807)%2147483647)/2147483647);
      const grad=c.createLinearGradient(0,0,0,h);
      ['#1765b4','#41d9ec','#f5cca0','#ff875b','#fb4648'].forEach((color,i)=>grad.addColorStop(i/4,color));
      c.fillStyle=grad;c.fillRect(0,0,W,H);
      const glow=c.createRadialGradient(sunX,sunY,0,sunX,sunY,h*.81);
      glow.addColorStop(0,'#fff688'); glow.addColorStop(1,'#ffb44700');
      c.fillStyle=glow;c.fillRect(0,0,W,h);
      c.fillStyle='#fff9bd';c.beginPath();c.arc(sunX,sunY,Math.min(W*.135,h*.254),0,Math.PI*2);c.fill();
      for(let i=0;i<22;i++){
        const sx=W*random(),sy=h*(.23+random()*.56),width=W*(.015+.19*random());
        poly(c,'#fff6df77',sx-width,sy,sx,sy-h*.012,sx+width*.29,sy,sx-width*.4,sy+h*.007);
      }
      for(let i=0;i<4;i++) {
        const sw=Math.max(step*.28,42)*(i+1)*.52;
        const maxY=h+0.07*H;
        for(let x=-sw;x<W+sw;x+=sw){
          const a=Math.max(0,Math.min(1,Math.abs((x+sw*.68-mid)/mid)));
          const peak=h*(1-(.075+random()*.25)*(1-a)-a*(.21+random()*.50+i*.055)+i*.075);
          const tip=x+sw*(.2+.67*random()), base=x+sw*(.12+random()*.42);
          poly(c,['#fd6e56','#bd4864','#7b345f','#322446'][i],x-sw*.81,maxY,tip,peak,x+sw*1.41,maxY);
          const shade=['#d95760','#91345c','#442457','#201938'][i];
          poly(c,shade,tip,peak,base,peak+(maxY-peak)*.31,base+sw*.19,peak+(maxY-peak)*.44,tip-sw*.46,maxY,x+sw*1.41,maxY);
        }
      }
      const floor=c.createLinearGradient(0,h,0,H);
      floor.addColorStop(0,'#ec6454');floor.addColorStop(.24,'#59335d');floor.addColorStop(1,'#151430');
      c.fillStyle=floor;c.fillRect(0,h,W,H-h);
      for(let side of [-1,1]){
        for(let j=0;j<90;j++){
          const sy=random()*(H-h), x=mid+side*(2.5*step*sy/bottom+random()*W*.55);
          poly(c,j%2?'#f266552d':'#12082e61',x,sy+h,x+side*step*.28,sy+h-1,x+side*step*.74,sy+h+sy*.14);
        }
      }
    }
    function road(){
      const x0=mid-lane*step*.12, h=horizon;
      const xmax=step*(H-h)/bottom;
      const grad=g.createLinearGradient(0,h,0,H);
      grad.addColorStop(0,'#ffb65c');grad.addColorStop(.15,'#803c61');grad.addColorStop(.6,'#31204d');grad.addColorStop(1,'#211736');
      shape(grad,x0,h,mid-xmax*1.62,H,mid+xmax*1.62,H);
      for(const s of [-1,1]) {
        for(const [a,b,col] of [[.493,.507,'#f3bfd585'],[1.49,1.53,'#79effe'],[1.55,1.65,'#270f37'],[1.635,1.66,'#ff835b']])
          shape(col,x0,h,mid+s*a*xmax,H,mid+s*b*xmax,H);
        for(let i=0;i<24;i++){
          const z=(i+.999-distance%1)*.38;
          const p=1/(.4+z), p2=1/(.53+z);
          const x=x0+(mid-x0+s*step*1.57)*p;
          const y=h+bottom*p;
          if(y>H+H*.23) continue;
          const x2=x0+(mid-x0+s*step*1.57)*p2;
          const y2=h+bottom*p2;
          shape('#fff2b6',x,y,x2,y2,x2+s*p2*step*.052,y2,x+s*p*step*.052,y);
          if(i%2===0){
            line('#ffbd903d',Math.max(1,p),x,y,x0+(mid-x0)*p,y);
          }
          if(i<14){
            const height=step*.31*p;
            shape('#240f38',x,y,x,y-height,x+s*height*.22,y-height,x+s*height*.28,y);
            line('#ffa158',Math.max(1,p*2),x,y-height,x,y-height*.63);
          }
        }
      }
      // Geometric pillars receding into the canyon.
      for(let i=8;i>=0;i--){
        const p=1/(.34+(i+1-(distance/4)%1)*.99);
        for(let s of [-1,1]){
          const x=x0+(mid-x0+s*step*2.35)*p,y=h+p*bottom,t=step*p;
          if(x<-2*t||x>W+2*t)continue;
          shape('#52264c',x,y,x+s*t*.42,y-t*1.25,x+s*t*1.8,y-t*1.36,x+s*t*2.2,y);
          shape('#241639',x,y,x+s*t*.79,y-t*.98,x+s*t*1.8,y-t*1.36,x+s*t*2.2,y);
          shape('#d15354',x,y,x+s*t*.42,y-t*1.25,x+s*t*.57,y-t*1.22);
        }
      }
    }
    function gate(row){
      const p=1/(1+(row.at-distance)*1.6);
      if(p<0||p>1.8)return;
      const t=step*p, y=horizon+p*bottom;
      for(let l=-1;l<=1;l++) {
        const x=mid+l*t-(1-p)*lane*step*.12;
        if(l===row.ring) {
          g.save();g.translate(x,y);
          for(let [r,c,w] of [[.426,'#40192e',.103],[.423,'#ff8c1b',.07],[.406,'#ffe347',.049],[.387,'#fffee6',.018]]) {
            g.beginPath(); g.strokeStyle=c; g.lineWidth=t*w; g.arc(0,0,t*r,0,2*Math.PI);g.stroke();
          }
          g.rotate(time*2.1);
          for(let i=0;i<4;i++){
            g.rotate(Math.PI*.5);
            shape('#fffbe5',t*.35,0,t*.43,-.039*t,t*.488,0,t*.43,.039*t);
          }
          g.restore();
        } else if (row.block.includes(l)){
          g.save();g.translate(x,y);g.scale(t,t);
          shape('#501638',-.41,.46,-.41,-.27,-.28,-.43,.28,-.43,.41,-.27,.41,.46);
          shape('#ff4055',-.38,.36,-.38,-.27,-.28,-.38,.28,-.38,.38,-.27,.38,.36);
          shape('#61133a',-.326,.305,-.326,-.24,-.24,-.32,.24,-.32,.326,-.24,.326,.305);
          shape('#27102b',-.275,.24,-.275,-.22,.275,-.22,.275,.04);
          line('#fff0d9',.069,-.145,-.143,.145,.143);
          line('#fff0d9',.069,-.145,.143,.145,-.143);
          line('#ff9f70',.02,-.26,-.37,.26,-.37);
          g.restore();
        }
      }
    }
    function ship(){
      const x=mid+lane*step, y=altitude+Math.cos(time*5)*step*.009;
      g.save();g.translate(x,y);g.scale(step/100,step/100);g.rotate(roll);
      for(const s of [-1,1]) {
        g.save();g.scale(s,1);
        shape('#171537',0,-32,7,-22,13,-5,40,9,47,19,25,17,15,20,0,19);
        shape('#934146',6,-20,17,2,43,9,46,16,15,10);
        shape('#fff4df',0,-30,8,-14,40,9,42,12,16,7,6,12,0,9);
        shape('#ff6234',10,-8,31,3,33,8,15,3);
        shape('#a89bc0',13,8,45,15,17,13);
        shape('#202345',22,9,24,-10,28,-14,30,11);
        shape('#ff713c',23,6,25,-9,27,-10,27,6);
        shape('#d34634',3,-21,9,-11,15,11,3,8);
        shape('#fff7e2',6,-15,14,2,15,9,9,9);
        shape('#10233d',0,-20,5,-12,6,-3,0,-6);
        shape('#87eeff',0,-19,4,-12,0,-14);
        shape('#ce3840',0,-4,7,0,4,10,0,17);
        shape('#21213c',0,13,5,11,6,17,0,20);
        shape('#6d6387',6,7,16,6,18,14,16,20,6,19,4,14);
        shape('#211638',7,9,15,8,17,14,15,19,7,18,5,14);
        const tail=45+5*Math.sin(time*32+s*4);
        shape('#28e1ff66',4,15,18,15,13,tail+29);
        shape('#44eaff',6,13,16,13,12,tail);
        shape('#efffff',8,13,14,13,12,tail-13);
        g.restore();
      }
      g.restore();
    }
    function button(x,y,w,h,label,action,primary=false){
      const cut=h*.24;
      shape(primary?lemon:'#151531ee',x+cut,y,x+w,y,x+w-cut,y+h,x,y+h);
      text(label,x+w/2,y+h*.51,h*.39,primary?ink:paper,'center',true);
      rects.push({x,y,w,h,action});
    }
    function draw() {
      if(!W||!H)return;
      rects=[];
      g.drawImage(sky,0,0,W,H);
      road();
      for(let i=gates.length-1;i>=0;i--)gate(gates[i]);
      ship();
      const f=unit;
      if(mode==='flight') {
        if(flash>0){
          if(hit) {
            g.fillStyle='rgba(255,34,58,'+flash*.45+')'; g.fillRect(0,0,W,H);
          } else {
            text('+'+add,mid,altitude-step*.59-(.42-flash)*step,28*f,lemon,'center',true);
          }
        }
        shape('#0b102cde',0,0,173*f,0,154*f,58*f,0,58*f);
        text(String(score).padStart(5,'0'),20*f,22*f,28*f,paper,'left',true);
        text('KOMBO  ×'+Math.max(1,combo),21*f,45*f,12*f,lemon,'left');
        shape('#0b102cde',W,0,W-184*f,0,W-165*f,58*f,W,58*f);
        for(let i=0;i<3;i++){
          const x=W-(152-i*30)*f;
          shape(hp>i?'#62f2fa':'#584067',x,20*f,x+22*f,20*f,x+15*f,39*f,x-7*f,39*f);
        }
        button(W-65*f,7*f,60*f,46*f,'Ⅱ','b');
        const bw=Math.min(110*f,W*.19),bh=57*f;
        button(9*f,H-bh-12*f,bw,bh,'','left');
        button(W-9*f-bw,H-bh-12*f,bw,bh,'','right');
        for(const side of [-1,1]){
          const x=side<0?9*f+bw*.5:W-9*f-bw*.5, y=H-bh*.5-12*f;
          shape(paper,x+side*12*f,y,x-side*7*f,y-12*f,x-side*7*f,y+12*f);
        }
      }else{
        const ready=mode==='ready', done=mode==='over';
        const title=ready?'JETSTROM':done?'FLUG BEENDET':'PAUSE';
        g.fillStyle='#080e27a1';g.fillRect(0,0,W,H);
        const offset=H*(compact?.35:.32);
        const size=(ready?72:done?52:67)*f;
        const subtitle=ready?'A R C A D E    /    O F F L I N E':done && score>oldBest?'NEUER REKORD':'J E T S T R O M';
        text(subtitle,mid,offset-size*.83,14*f,lemon);
        text(title,mid+2*f,offset+5*f,size,'#792c52','center',true);
        text(title,mid,offset,size,paper,'center',true);
        if(ready) {
          text('Flieg durch die Ringe und weiche den roten Sperren aus.',mid,offset+58*f,19*f);
          text('Steuerkreuz, Pfeiltasten oder links und rechts tippen',mid,offset+88*f,16*f,cyan);
        } else {
          text(score+' Punkte',mid,offset+54*f,28*f,lemon,'center',true);
        }
        text('Rekord   '+best,mid,H*.667,17*f,paper);
        button(mid-232*f,H*.76,210*f,56*f,'B   Menü','b');
        button(mid-10*f,H*.76,242*f,56*f,ready?'A   Start':done?'A   Neustart':'A   Weiter','a',true);
      }
      if(canvas.dataset.mode!==mode)canvas.dataset.mode=mode;
    }
    function fill(){
      while(next<distance+6) {
        const num=index++;
        const choices=[-1,0,1].filter(l=>Math.abs(l-prev)<=1);
        const ring=!num?0:num<5?[0,-1,0,1,1][num]:choices[Math.floor(Math.random()*choices.length)];
        const spare=[-1,0,1].filter(l=>l!==ring);
        let block=num===0?[]:num<5?(ring===0?[-1]:[0]):[spare[Math.floor(Math.random()*2)]];
        if(num>7 && Math.random()<Math.min(.78,num*.017))block=spare;
        gates.push({at:next,ring,block}); prev=ring;
        next+=1;
      }
    }
    function update(dt){
      time+=dt;
      distance+=dt*(.88+Math.min(.62,time*.009));
      lane+=(target-lane)*(1-Math.exp(-dt*17));
      roll+=((target-lane)*.78-roll)*(1-Math.exp(-dt*13));
      flash=Math.max(0,flash-dt);
      fill();
      while(gates.length && gates[0].at<=distance){
        const row=gates.shift(), spot=Math.round(lane);
        hit=row.block.includes(spot);
        if(hit) {
          combo=0;hp--;flash=.51;
          if(!hp) {mode='over'; return;}
        } else if(spot===row.ring){
          combo=Math.min(9,combo+1);
          add=combo*10; score+=add;flash=.42;
          if(score>best){
            best=score;
            try {localStorage.setItem('jetBest',String(best));} catch(_){}
          }
        } else combo=0;
      }
    }
    function tick(now){
      frame=0;
      if(mode!=='flight')return;
      if(now-probe>5000&&window.ZockoQuality){
        const next=window.ZockoQuality.settings();probe=now;
        const changed=next.mode!==cfg.mode||next.limit!==cfg.limit||next.automatic!==cfg.automatic;
        cfg=next;
        if(changed){render.reset(true);resize();due=last=measured=now;sample=[]}
      }
      if(now+.35<due){frame=requestAnimationFrame(tick);return}
      const stepMs=1000/cfg.limit;
      due=due&&now-due<stepMs?due+stepMs:now+stepMs;
      const elapsed=Math.max(0,now-last);
      update(Math.min(.055,elapsed/1000));last=now;
      draw();
      if(elapsed>=500){render.reset();sample=[];measured=now}
      else if(elapsed>0)sample.push(elapsed);
      if(now-measured>=1000&&sample.length){
        const fps=1000*sample.length/(now-measured);
        const p95=sample.sort((a,b)=>a-b)[Math.ceil(.95*sample.length)-1];
        note=Math.round(fps)+' FPS · P95 '+Math.round(p95)+' ms';
        window.ZockoQuality?.record(fps,p95);
        if(cfg.automatic&&render.observe(fps,p95,cfg.limit))resize();
        sample=[];measured=now;
      }
      if(cfg.metrics&&mode==='flight'){
        const sz=Math.max(11,Math.min(17,W/55));
        g.fillStyle='#0a102ad9';g.fillRect(7,H-sz*2.7,sz*12,sz*2);
        text(note||'FPS …',15,H-sz*1.65,sz,cyan,'left');
      }
      if(mode==='flight')frame=requestAnimationFrame(tick);
    }
    function play(){
      if(mode!=='pause'){
        hp=3;score=combo=index=prev=0;
        lane=target=roll=distance=time=flash=0;
        oldBest=best; next=1.48; gates=[];fill();
      }
      render.reset();
      mode='flight';last=measured=performance.now();sample=[];due=last;frame=requestAnimationFrame(tick);draw();
    }
    function pause(){
      if(mode!=='flight')return;
      cancelAnimationFrame(frame);frame=0;mode='pause';draw();
    }
    function close(){
      if(mode==='closed')return;
      mode='closed';
      cancelAnimationFrame(frame);
      window.removeEventListener('resize',resize);
      window.removeEventListener('blur',pause);
      document.removeEventListener('visibilitychange',visibility);
      window.jetInput=null;window.jetStop=null;
      canvas.remove();sky.width=sky.height=1;
      if(typeof onExit==='function')onExit();
    }
    function input(key){
      if(mode==='flight'){
        if(key==='left'||key==='right')target=Math.max(-1,Math.min(1,target+(key==='left'?-1:1)));
        if(key==='b'||key==='start')pause();
      }else if(key==='b')close();
      else if(key==='a'||key==='start')play();
    }
    function visibility(){ if(document.hidden)pause(); }
    canvas.addEventListener('pointerdown',event=>{
      event.preventDefault();event.stopPropagation();
      const p=canvas.getBoundingClientRect(),x=event.clientX-p.left,y=event.clientY-p.top;
      const rect=rects.find(r=>x>=r.x&&x<=r.x+r.w&&y>=r.y&&y<=r.y+r.h);
      if(rect)input(rect.action);
      else if(mode==='flight')input(x<mid?'left':'right');
    });
    canvas.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();});
    window.jetInput=input;window.jetStop=close;
    window.addEventListener('resize',resize);
    window.addEventListener('blur',pause);
    document.addEventListener('visibilitychange',visibility);
    resize();
  };
})();
