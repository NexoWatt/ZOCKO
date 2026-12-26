/* Two-colour CHIP-8 interpreter for the bundled Octo archive.
 * The player owns the 60 Hz clock, input listeners and canvas lifetime.
 */
(() => {
  'use strict';
  const DEFAULT_KEYS={left:7,right:9,up:5,down:8,a:6,b:4,select:1};
  const FONT=[
    0xf0,0x90,0x90,0x90,0xf0, 0x20,0x60,0x20,0x20,0x70,
    0xf0,0x10,0xf0,0x80,0xf0, 0xf0,0x10,0xf0,0x10,0xf0,
    0x90,0x90,0xf0,0x10,0x10, 0xf0,0x80,0xf0,0x10,0xf0,
    0xf0,0x80,0xf0,0x90,0xf0, 0xf0,0x10,0x20,0x40,0x40,
    0xf0,0x90,0xf0,0x90,0xf0, 0xf0,0x90,0xf0,0x10,0xf0,
    0xf0,0x90,0xf0,0x90,0x90, 0xe0,0x90,0xe0,0x90,0xe0,
    0xf0,0x80,0x80,0x80,0xf0, 0xe0,0x90,0x90,0x90,0xe0,
    0xf0,0x80,0xf0,0x80,0xf0, 0xf0,0x80,0xf0,0x80,0x80
  ];

  function create(canvas,item){
    const rom=Uint8Array.from(atob(item.data),c=>c.charCodeAt(0));
    if(!rom.length||rom.length>3584)throw Error('Ungültige CHIP-8-Dateigröße.');
    const ticks=Math.min(1000,Math.max(1,item.ticks|0));
    const mapping={...DEFAULT_KEYS,...item.remap};
    const memory=new Uint8Array(4096);
    const v=new Uint8Array(16);
    const pixels=new Uint8Array(64*32);
    const stack=[];
    const held=new Set();
    let pc,i,delay,sound,dirty,keys,tapped,released,stopped;
    canvas.width=384;canvas.height=240;
    const ctx=canvas.getContext('2d',{alpha:false});
    ctx.imageSmoothingEnabled=false;

    function reset(){
      memory.fill(0);memory.set(FONT);memory.set(rom,0x200);
      v.fill(0);pixels.fill(0);stack.length=0;
      pc=0x200;i=delay=sound=0;dirty=true;stopped=false;
      held.clear();keys=tapped=0;released=-1;
    }

    function input(key,down){
      if(key==='start'){
        if(down&&!held.has(key)){reset();held.add(key)}
        else if(!down)held.delete(key);
        return;
      }
      const code=mapping[key];
      if(!Number.isInteger(code)||code<0||code>15)return;
      const bit=1<<code;
      if(down){
        if(!held.has(key))tapped|=bit;
        held.add(key);keys|=bit;
      }else if(held.delete(key)){
        // Two physical buttons may share a CHIP-8 key, e.g. A and up.
        for(const other of held)if(mapping[other]===code)return;
        keys&=~bit;released=code;
      }
    }

    function sprite(x,y,height){
      let hit=0;
      for(let row=0;row<height;row++){
        const bits=memory[(i+row)&4095],offset=((y+row)&31)*64;
        for(let col=0;col<8;col++){
          if(!(bits&(128>>col)))continue;
          const p=offset+((x+col)&63);
          hit|=pixels[p];pixels[p]^=1;
        }
      }
      v[15]=hit;dirty=true;
    }

    function step(){
      const op=(memory[pc]<<8)|memory[(pc+1)&4095];
      const x=op>>8&15,y=op>>4&15;
      const addr=op&4095,byte=op&255,n=op&15;
      // Read operands before changing VF, which is a valid source and destination.
      const a=v[x],b=v[y];
      pc=(pc+2)&4095;
      const skip=()=>{pc=(pc+2)&4095};
      function unknown(){
        throw Error('Unbekannter CHIP-8-Befehl '+op.toString(16).padStart(4,'0'));
      }
      switch(op>>12){
        case 0:
          if(op===0x00e0){pixels.fill(0);dirty=true}
          else if(op===0x00ee){
            if(!stack.length)throw Error('CHIP-8-Rücksprung ohne Aufruf.');
            pc=stack.pop();
          }else if(op===0x00fd){stopped=true;return false}
          else unknown();
          break;
        case 1:pc=addr;break;
        case 2:
          // Flight Runner restarts by calling main inside its game-over handler.
          // Drop obsolete frames, keeping the 32 newest return addresses bounded.
          if(stack.length===32)stack.shift();
          stack.push(pc);pc=addr;break;
        case 3:if(a===byte)skip();break;
        case 4:if(a!==byte)skip();break;
        case 5:if(n)unknown();if(a===b)skip();break;
        case 6:v[x]=byte;break;
        case 7:v[x]+=byte;break;
        case 8:
          switch(n){
            case 0:v[x]=b;break;
            case 1:v[x]=a|b;break;
            case 2:v[x]=a&b;break;
            case 3:v[x]=a^b;break;
            case 4:v[x]=a+b;v[15]=Number(a+b>255);break;
            case 5:v[x]=a-b;v[15]=Number(a>=b);break;
            case 6:v[x]=b>>1;v[15]=b&1;break;
            case 7:v[x]=b-a;v[15]=Number(b>=a);break;
            case 14:v[x]=b<<1;v[15]=b>>7;break;
            default:unknown();
          }
          break;
        case 9:if(n)unknown();if(a!==b)skip();break;
        case 10:i=addr;break;
        case 11:pc=(addr+v[0])&4095;break;
        case 12:v[x]=Math.floor(Math.random()*256)&byte;break;
        case 13:sprite(a,b,n);break;
        case 14:{
          const down=Boolean((keys|tapped)&(1<<(a&15)));
          if(byte===0x9e){if(down)skip()}
          else if(byte===0xa1){if(!down)skip()}
          else unknown();
          break;
        }
        case 15:
          switch(byte){
            case 0x07:v[x]=delay;break;
            case 0x0a:
              // Octo waits for a release. One release satisfies at most one wait.
              if(released<0){pc=(pc-2)&4095;return false}
              v[x]=released;released=-1;break;
            case 0x15:delay=a;break;
            case 0x18:sound=a;break; // Silent, but count down at the same rate as DT.
            case 0x1e:i=(i+a)&4095;break;
            case 0x29:i=5*(a&15);break;
            case 0x33:
              memory[i]=Math.floor(a/100);
              memory[(i+1)&4095]=Math.floor(a/10)%10;
              memory[(i+2)&4095]=a%10;break;
            case 0x55:case 0x65:
              for(let k=0;k<=x;k++){
                if(byte===0x55)memory[i]=v[k];else v[k]=memory[i];
                i=(i+1)&4095;
              }
              break;
            default:unknown();
          }
          break;
      }
      return true;
    }

    function draw(){
      if(!dirty)return;
      dirty=false;
      ctx.fillStyle='#101527';ctx.fillRect(0,0,384,240);
      ctx.fillStyle=item.paper;ctx.fillRect(0,24,384,192);
      ctx.fillStyle=item.ink;
      for(let y=0;y<32;y++){
        let x=0;
        while(x<64){
          if(!pixels[y*64+x]){x++;continue}
          const first=x;
          while(x<64&&pixels[y*64+x])x++;
          ctx.fillRect(first*6,24+y*6,(x-first)*6,6);
        }
      }
    }
    function frame(){
      if(stopped)return;
      for(let cycle=0;cycle<ticks;cycle++)if(!step())break;
      if(delay)delay--;
      if(sound)sound--;
      tapped=0;released=-1;
      draw();
    }
    reset();frame();
    return {input,frame,destroy(){held.clear();stopped=true}};
  }

  window.ZChip={create};
})();
