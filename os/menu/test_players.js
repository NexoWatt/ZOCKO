'use strict';
// Run the actual browser seat filter with a delayed OS response. No DOM,
// network, local hardware or previously paired controller required.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

async function check() {
  const pending = [], events = {}, window = {addEventListener(name,fn){events[name]=fn}};
  let now = 100;
  const hostAPI = (type, request) => {
    assert.equal(type, 'os');
    assert.equal(request.action, 'players');
    return new Promise(resolve => pending.push(resolve));
  };
  const seats = vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'players.js'), 'utf8') +
      '\nosPlayers', {window, document:window, hostAPI, performance:{now:()=>now},
        osFocused:()=>false, clearTimeout});
  const allowed = window.zockoMenuPad;
  const id = 'Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 09cc)';
  const one = {id, axes:[0,0], buttons:[]};
  const two = {id, axes:[0,0], buttons:[]};
  const first = {id:'one', vendor:0x054c, product:0x09cc, order:0, slot:1, bus:5};
  const second = {...first, id:'two', order:1, slot:2};
  const port = {id:'ZOCKO Player 1 (STANDARD GAMEPAD Vendor: 045e Product: 028e)'};
  const both = [port, one, two];
  seats.set([first,second]);
  assert(allowed(one,both));
  assert(!allowed(two,both));
  assert(!allowed(port,both));
  two.axes=[-.8,0];
  assert.deepEqual([...seats.activeIds(both)],['two']);
  one.buttons=[{pressed:true}];
  assert.deepEqual([...seats.activeIds(both)],['one','two']);
  assert.equal(seats.activeIds([port,null,two]).size,0);
  seats.set([{...first,slot:2},{...second,slot:1}]);
  two.axes=[0,0];
  assert.deepEqual([...seats.activeIds(both)],['one']);
  one.buttons=[];
  assert(!allowed(one,both));
  seats.set([first,second]);
  assert.equal(seats.activeIds(both).size,0);
  assert.equal(pending.length,0);

  // The first gamepad vanished silently. Avoid guessing the master from the
  // browser's single remaining pad. Triggers resting at -1 must not poll.
  const remaining = [port,null,two];
  two.axes = [.19,-.22,-1,-1];
  assert(!allowed(two,remaining));
  assert.equal(pending.length,0);
  two.axes[1] = -.9;
  for(let i=0;i<60;i++)assert(!allowed(two,remaining));
  assert.equal(pending.length,1);
  pending.shift()({ok:true, players:[{...second,slot:1}]});
  await new Promise(resolve=>setImmediate(resolve));
  assert(allowed(two,remaining));

  // A stale rescan cannot undo USB takeover, even for matching gamepad IDs.
  now += 2100;
  seats.set([first,second]);
  two.axes = [.8,0];
  assert(!allowed(two,remaining));
  assert.equal(pending.length,1);
  seats.set([{...first,bus:3},second]);
  pending.shift()({ok:true, players:[{...second,slot:1}]});
  await new Promise(resolve=>setImmediate(resolve));
  assert(allowed(one,both));
  assert(!allowed(two,both));
  assert(!allowed(two,remaining));
  assert.equal(pending.length,0);

  // During a quick handover the browser can still expose the previous
  // radio node with the same VID/PID as the new USB master. Neither the
  // menu nor the activity indicator can safely guess from that list.
  now += 2100;
  seats.set([{...second,slot:1,bus:3}]);
  assert(!allowed(one,both));
  assert(!allowed(two,both));
  assert.equal(seats.activeIds(both).size,0);
  assert.equal(pending.length,1);
  pending.shift()({ok:true, players:[{...second,slot:1,bus:3}]});
  await new Promise(resolve=>setImmediate(resolve));
  assert(allowed(two,remaining));

  // At startup Chromium may have a pad before Linux publishes its seat.
  // Keep the first browser pad usable, but recover the real master even
  // if the browser never delivers another connection event.
  now += 2100;
  seats.set([]);
  two.axes=[0,0];
  assert(allowed(one,both));
  assert(!allowed(two,both));
  assert.equal(pending.length,0);
  one.buttons=[{pressed:true}];
  for(let i=0;i<60;i++)assert(allowed(one,both));
  assert.equal(pending.length,1);
  pending.shift()({ok:true, players:[]});
  await new Promise(resolve=>setImmediate(resolve));
  assert(allowed(one,both));
  assert.equal(pending.length,0);
  now += 2100;
  assert(allowed(one,both));
  assert.equal(pending.length,1);
  pending.shift()({ok:true, players:[{...first,slot:2},{...second,slot:1,bus:3}]});
  await new Promise(resolve=>setImmediate(resolve));
  assert(!allowed(one,both));
  assert(allowed(two,both));

  // The wired Xbox must work before the matching Pro bridge is exposed.
  const xbox={id:'Xbox (Vendor: 045e Product: 028e)'};
  const pro={id:'ZOCKO Pro Controller 10 (Vendor: 045e Product: 028e)'};
  const usb={...first,vendor:0x045e,product:0x028e,bus:3,order:1};
  seats.set([usb,{...usb,id:'two',slot:2,order:0,kind:'pro',proxy:'ZOCKO Pro Controller 10',wireless:true}]);
  assert(allowed(xbox,[port,xbox]));
  assert(allowed(xbox,[pro,port,xbox]));
  assert(!allowed(pro,[pro,port,xbox]));
  assert.equal(pending.length,0);

  // Repeated samples, including fresh Gamepad objects, should not resolve
  // the same OS identities again. Always route by live browser position.
  let lookups=0;
  one.buttons=[];
  seats.set([{...first,get vendor(){lookups++;return first.vendor}},second]);
  const pads=[null,one,port,two];
  assert(allowed(one,pads));
  const initial=lookups;
  assert(initial>0);
  for(let i=0;i<60;i++){
    const list=[null,{...two},port,{...one}];
    assert(allowed(list[1],list));
    assert(!allowed(list[3],list));
  }
  assert.equal(lookups,initial);
  // Missing events must not leave the old master in control after a
  // disconnect or replacement, even if the same array and index survive.
  two.connected=false;
  assert(!allowed(one,pads));
  two.connected=true;
  assert(allowed(one,pads));
  delete pads[3];
  assert(!allowed(one,pads));
  pads[3]=two;
  assert(allowed(one,pads));
  two.id=xbox.id;
  assert(!allowed(one,pads));
  two.id=id;
  assert(allowed(one,pads));

  // A hotplug invalidates the single-device fallback before the OS rescan,
  // even when the browser inventory hasn't caught up yet.
  seats.set([first]);
  assert(allowed(xbox,[xbox]));
  events.gamepadconnected({type:'gamepadconnected'});
  assert(!allowed(xbox,[xbox]));
  assert.equal(pending.length,0);
}
check().catch(error=>{console.error(error);process.exitCode=1});
