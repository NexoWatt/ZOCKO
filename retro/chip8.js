/* CHIP-8 and modern SUPER-CHIP. The archive retains its original Octo profile.
 * The player owns the 60 Hz clock, input listeners and canvas lifetime.
 */
(() => {
  'use strict';
  const DEFAULT_KEYS={left:7,right:9,up:5,down:8,a:6,b:4,select:1};
  for(let n=0;n<16;n++)DEFAULT_KEYS['hex'+n.toString(16)]=n;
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

  // Double the existing 4x5 font in each dimension for the Fx30 instruction.
  const BIG=FONT.flatMap(row=>{
    let expanded=0;
    for(let b=0;b<4;b++)if(row&(0x80>>b))expanded|=0xc0>>(2*b);
    return [expanded,expanded];
  });

  // Raw programs have no signature. Reject impossible entry opcodes and
  // recognizable containers, not arbitrary trailing bytes used as sprites.
  function validate(rom,extended){
    if(!(rom instanceof Uint8Array)||rom.length<2||rom.length>3584)return false;
    const op=rom[0]*256+rom[1],opcode=op>>12,n=op&15,byte=op&255;
    const head=String.fromCharCode(...rom.slice(0,8));
    if(/^(PK[\x03\x05\x07]|\x7fELF|\x1f\x8b|\x89PNG|Rar!|7z\xbc\xaf|%PDF|NES\x1a|GIF8|RIFF|<!doct|<html)/i.test(head))return false;
    if(opcode===0)return op===0x00e0||extended&&([0x00fb,0x00fc,0x00fe,0x00ff].includes(op)||(op&0xfff0)===0x00c0);
    if(opcode===1||opcode===2)return (op&4095)>=0x200&&(op&4095)+1<rom.length+0x200;
    if(opcode===5||opcode===9)return n===0;
    if(opcode===8)return n<=7||n===14;
    if(opcode===13)return n>0||extended;
    if(opcode===14)return byte===0x9e||byte===0xa1;
    if(opcode===15)return [7,10,21,24,30,41,51,85,101].includes(byte)||extended&&[48,117,133].includes(byte);
    return true;
  }
  function create(canvas,item){
    const rom=item.bytes||Uint8Array.from(atob(item.data),c=>c.charCodeAt(0));
    if(rom.length<2||rom.length>3584)throw Error('Ungültige CHIP-8-Dateigröße.');
    const extended=item.system==='schip';
    const ticks=Math.min(1000,Math.max(1,item.ticks|0));
    const mapping={...DEFAULT_KEYS,...item.remap};
    const memory=new Uint8Array(4096);
    const v=new Uint8Array(16);
    const pixels=new Uint8Array(extended?128*64:64*32);
    const flags=new Uint8Array(8);
    let width,height;
    const stack=[];
    const held=new Set();
    let pc,i,delay,sound,dirty,keys,tapped,released,stopped;
    canvas.width=384;canvas.height=240;
    const ctx=canvas.getContext('2d',{alpha:false});
    ctx.imageSmoothingEnabled=false;

    function reset(){
      memory.fill(0);memory.set(FONT);if(extended)memory.set(BIG,80);memory.set(rom,0x200);
      width=64;height=32;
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

    function scroll(dx,dy){
      if(dy){
        pixels.copyWithin(width*dy,0,width*(height-dy));
        pixels.fill(0,0,width*dy);
      }else if(dx){
        for(let y=0;y<width*height;y+=width){
          if(dx>0){
            pixels.copyWithin(y+dx,y,y+width-dx);
            pixels.fill(0,y,y+dx);
          }else{
            pixels.copyWithin(y,y-dx,y+width);
            pixels.fill(0,y+width+dx,y+width);
          }
        }
      }
      dirty=true;
    }

    function sprite(x,y,rows){
      const wide=extended&&!rows, stride=wide?2:1;
      if(wide)rows=16;
      x&=width-1;y&=height-1;
      let hit=0;
      for(let row=0;row<rows;row++){
        if(extended&&y+row>=height)break;
        const base=i+row*stride,offset=((y+row)&(height-1))*width;
        for(let col=0;col<stride*8;col++){
          if(extended&&x+col>=width)break;
          if(!(memory[(base+(col>>3))&4095]&(128>>(col&7))))continue;
          const p=offset+((x+col)&(width-1));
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
          else if(extended&&(op===0x00ff||op===0x00fe)){
            width=op===0x00ff?128:64;height=width>>1;
            pixels.fill(0);dirty=true;
          }else if(extended&&(op&0xfff0)===0x00c0)scroll(0,n);
          else if(extended&&op===0x00fb)scroll(4,0);
          else if(extended&&op===0x00fc)scroll(-4,0);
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
            case 6:v[x]=(extended?a:b)>>1;v[15]=(extended?a:b)&1;break;
            case 7:v[x]=b-a;v[15]=Number(b>=a);break;
            case 14:v[x]=(extended?a:b)<<1;v[15]=(extended?a:b)>>7;break;
            default:unknown();
          }
          break;
        case 9:if(n)unknown();if(a!==b)skip();break;
        case 10:i=addr;break;
        case 11:pc=(addr+v[extended?x:0])&4095;break;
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
            case 0x30:if(!extended)unknown();i=80+10*(a&15);break;
            case 0x75:case 0x85:
              if(!extended||x>7)unknown();
              if(byte===0x75)flags.set(v.subarray(0,x+1));
              else v.set(flags.subarray(0,x+1));
              break;
            case 0x33:
              memory[i]=Math.floor(a/100);
              memory[(i+1)&4095]=Math.floor(a/10)%10;
              memory[(i+2)&4095]=a%10;break;
            case 0x55:case 0x65:
              for(let k=0;k<=x;k++){
                const address=(i+k)&4095;
                if(byte===0x55)memory[address]=v[k];else v[k]=memory[address];
              }
              if(!extended)i=(i+x+1)&4095;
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
      const scale=384/width;
      for(let y=0;y<height;y++){
        let x=0;
        while(x<width){
          if(!pixels[y*width+x]){x++;continue}
          const first=x;
          while(x<width&&pixels[y*width+x])x++;
          ctx.fillRect(first*scale,24+y*scale,(x-first)*scale,scale);
        }
      }
    }
    function frame(present=true){
      if(stopped){if(present)draw();return}
      for(let cycle=0;cycle<ticks;cycle++)if(!step())break;
      if(delay)delay--;
      if(sound)sound--;
      tapped=0;released=-1;
      if(present)draw();
    }
    reset();frame();
    return {input,frame,destroy(){held.clear();stopped=true}};
  }

  window.ZChip={create,validate};
})();
