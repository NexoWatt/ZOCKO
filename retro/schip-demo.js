/* Leuchtfang — original SUPER-CHIP program. All input, drawing, game logic
 * and timing below run as bytecode on the same core as imported .sc8 files. */
(()=>{
  'use strict';
  const base=0x200,code=[],labels={},fixups=[];
  const mark=name=>{labels[name]=base+code.length};
  const op=(...words)=>{for(const n of words)code.push(n>>>8,n&255)};
  function address(prefix,name){
    fixups.push([code.length,name]);op(prefix);
  }
  const go=name=>address(0x1000,name),call=name=>address(0x2000,name),at=name=>address(0xa000,name);

  // V0/V1 boat, V2/V3 spark, V4 points, V5 hearts, V6/V7 left/right.
  // V8 sets the step time. A–E are scratch registers.
  mark('reset');
  op(0x00ff,0x6038,0x612f,0x621c,0x630e,0x6400,0x6503,0x6607,0x6709,0x6803);
  mark('draw');
  op(0x00e0);call('hud');
  at('boat');op(0xd010);
  at('spark');op(0xd237,0xf815);
  mark('wait');op(0xfa07,0x3a00);go('wait');
  op(0xe6a1);call('left');
  op(0xe7a1);call('right');
  op(0x7301,0x332c);go('draw');
  // The spark centre must lie within the boat's opening.
  op(0x8a20,0x7a03,0x8a05,0x3f01);go('miss');
  op(0x6b0f,0x8ba5,0x3f01);go('miss');
  op(0x7401,0x4404,0x6802,0x4409);go('win');go('next');
  mark('miss');op(0x75ff,0x4500);go('loss');
  mark('next');op(0xc270,0x7204,0x630e);go('draw');
  mark('left');op(0x3000,0x70fc,0x00ee);
  mark('right');op(0x3070,0x7004,0x00ee);

  mark('hud');
  at('spark');op(0x6a02,0x6b02,0xdab7,0x6a0d,0x6b00,0xf430,0xdaba);
  at('heart');op(0x6a77,0x6b02,0x8c50,0x4c00);go('line');
  mark('hearts');op(0xdab6,0x7af6,0x7cff,0x3c00);go('hearts');
  mark('line');at('dots');op(0x6a00,0x6b0b);
  mark('field');op(0xdab1,0x7a08,0x3a80);go('field');
  at('star');op(0x6a0e,0x6b21,0xdab5,0x6a38,0x6b15,0xdab5,0x6a65,0x6b26,0xdab5,0x00ee);

  mark('loss');op(0x00e0);call('hud');at('broken');go('end');
  mark('win');op(0x00e0);call('hud');at('cup');
  mark('end');op(0x6a38,0x6b1f,0xdab0,0xfa0a);go('reset');

  mark('heart');code.push(0x6c,0xfe,0xfe,0x7c,0x38,0x10);
  mark('dots');code.push(0xcc);
  mark('spark');code.push(0x10,0x38,0x6c,0xd6,0x6c,0x38,0x10);
  mark('star');code.push(0x00,0x10,0x38,0x10,0x00);
  mark('boat');op(0x8001,0xc003,0xa005,0xa005,0x9009,0x8ff1,0xffff,0x7ffe,
                  0x4812,0x27e4,0x1ff8,0x03c0,0x0000,0x1818,0x67e6,0x0000);
  mark('broken');op(0x0000,0x0020,0x0870,0x1c98,0x322c,0x6246,0xc44b,0x8891,
                    0xd123,0x6246,0x348c,0x1938,0x0e10,0x0400,0x0000,0x0000);
  mark('cup');op(0x1ff8,0x1008,0xf18f,0x9999,0x9999,0x581a,0x3ffc,0x0ff0,
                 0x07e0,0x03c0,0x0180,0x0180,0x03c0,0x07e0,0x0ff0,0x0000);
  for(const [p,label] of fixups){
    const addr=labels[label];
    if(!addr||addr>4095)throw Error('Leuchtfang: '+label);
    code[p]|=addr>>8;code[p+1]=addr&255;
  }
  window.ZSchipDemo={
    name:'Leuchtfang',system:'schip',authors:['ZOCKO'],paper:'#15102a',ink:'#87ffd4',
    ticks:176,data:btoa(String.fromCharCode(...code)),
    description:'Fange mit dem Boot neun Kristalle, bevor du drei verpasst. Links und rechts lenken, Start beginnt von vorn.'
  };
})();
