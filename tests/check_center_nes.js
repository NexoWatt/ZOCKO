// Exercises the actual cartridges with controller input alone. No RAM writes.
'use strict';
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {NES, Controller} = require('../retro/vendor/jsnes.min.js');
const roms = JSON.parse(execFileSync('python3', ['-B', '-c', [
  'from retro.center_games import games',
  'import json, base64',
  'print(json.dumps({game[0]: base64.b64encode(game[-1]).decode() for game in games()}))'
].join('\n')], {cwd: __dirname + '/..'}));

for (const [name, goal] of [['prismapuls', 12], ['nebelwacht', 18]]) {
  let picture;
  const nes = new NES({emulateSound: false, onFrame: pixels => { picture = pixels; }});
  const rom = Buffer.from(roms[name], 'base64');
  assert.equal(rom.length, 24592);
  assert.equal(rom.subarray(0, 6).toString('hex'), '4e45531a0101');
  nes.loadROM(rom.toString('binary'));
  const m = nes.cpu.mem;
  const button = (b, down) => nes[down ? 'buttonDown' : 'buttonUp'](1, Controller['BUTTON_' + b]);
  const frames = count => { for (let i = 0; i < count; ++i) nes.frame(); };
  frames(15);
  assert.ok(new Set(picture).size > 6);
  assert.equal(m[3], 0);
  assert.equal(m[6], 3);
  button('A', true);
  let frame = 0;
  for (; frame < 6000 && m[3] < 3; ++frame) {
    let delta;
    if (name === 'prismapuls') {
      // Return to centre after each hit, then vary the paddle contact point.
      delta = m[15] === 254 ? 120 - m[8]
        : m[12] - 12 - m[8] + (Math.floor(frame / 60) % 5 - 2) * 5;
    } else {
      let k = 0;
      for (let i = 1; i < 3; ++i) if (m[35+i] > m[35+k]) k = i;
      delta = m[32+k] + (m[38+k] === 1 ? 4 : -4) - m[8];
    }
    button('LEFT', delta < -2);
    button('RIGHT', delta > 2);
    nes.frame();
  }
  assert.equal(m[3], 3);
  assert.equal(m[5], goal);
  for (const b of ['LEFT', 'RIGHT', 'A']) button(b, false);
  function start() {
    button('START', true);
    nes.frame();
    button('START', false);
    nes.frame();
  }
  start();
  assert.equal(m[3], 0);
  assert.equal(m[5], 0);
  assert.equal(m[6], 3);
  button('A', true);
  frames(5);
  button('A', false);
  start();
  assert.equal(m[3], 2);
  const tick = m[4];
  frames(30);
  assert.equal(m[4], tick);
  start();
  assert.equal(m[3], 1);
  button('RIGHT', true);
  for (let i = 0; i < 1800 && m[3] === 1; ++i) {
    if (name === 'prismapuls') button('A', true);
    nes.frame();
  }
  assert.equal(m[3], 4);
  assert.equal(m[6], 0);
  console.log('OK ·', name, '·', goal, 'points in', frame, 'frames · restart, pause, defeat');
}
