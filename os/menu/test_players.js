'use strict';
// Run the actual browser seat filter with a delayed OS response. No DOM,
// network, local hardware or previously paired controller required.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

async function check() {
  const pending = [], window = {addEventListener() {}};
  let now = 100;
  const hostAPI = (type, request) => {
    assert.equal(type, 'os');
    assert.equal(request.action, 'players');
    return new Promise(resolve => pending.push(resolve));
  };
  const seats = vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'players.js'), 'utf8') +
      '\nosPlayers', {window, document:window, hostAPI, performance:{now:()=>now}});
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
}
check().catch(error=>{console.error(error);process.exitCode=1});
