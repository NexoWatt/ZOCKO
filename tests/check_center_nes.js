// Exercises the actual cartridges with controller input alone. No RAM writes.
'use strict';
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {NES, Controller} = require('../retro/vendor/jsnes.min.js');
const roms = JSON.parse(execFileSync('python3', ['-B', '-c', [
  'from retro.center_games import games',
  'from retro.homebrew import games as bundled',
  'import json, base64',
  'roms = {game[0]: game[-1] for game in games()}',
  'roms.update({game["id"]: game["data"] for game in bundled()})',
  'print(json.dumps({key: base64.b64encode(data).decode() for key, data in roms.items()}))'
].join('\n')], {cwd: __dirname + '/..'}));

// Measure the actual JSNES output at the player's mixing level. Looking only
// for non-zero samples would also pass on DC offset or the power-on transient.
for (const name of ['mondkurier', 'tiefenlot', 'dachfunk', 'prismapuls', 'nebelwacht']) {
  let low, high, count;
  const nes = new NES({sampleRate: 48000, onAudioSample(l, r) {
    const sample = (l + r) * .3;
    low = Math.min(low, sample);
    high = Math.max(high, sample);
    ++count;
  }});
  nes.loadROM(Buffer.from(roms[name], 'base64').toString('binary'));
  const button = (b, down) => nes[down ? 'buttonDown' : 'buttonUp'](1, Controller['BUTTON_' + b]);
  function span(frames) {
    low = 1; high = -1; count = 0;
    for (let i = 0; i < frames; ++i) nes.frame();
    assert.ok(count > 780 * frames && count < 820 * frames, name + ' sample clock');
    assert.ok(low >= -1 && high <= 1, name + ' finite, unclipped PCM');
    return high - low;
  }
  span(20);
  assert.ok(span(10) < .001, name + ' quiet before input');
  if (name === 'mondkurier') {
    // Collect the first crystal. Flying by itself does not play an effect.
    button('LEFT', true);
    button('UP', true);
    assert.ok(span(16) < .001);
    button('UP', false);
    assert.ok(span(14) > .02, name + ' pickup');
    button('LEFT', false);
    assert.equal(nes.cpu.mem[5], 1);
  } else {
    button('A', true);
    assert.ok(span(4) > .02, name + ' action');
    button('A', false);
  }
  if (name === 'prismapuls' || name === 'nebelwacht') {
    // The first ball/bolt scores a hit even with no steering. Let the launch
    // finish before measuring impact, then miss on purpose for the loss cue.
    span(2);
    assert.ok(span(1) < .001, name + ' launch ended');
    assert.ok(span(35) > .02, name + ' impact');
    assert.equal(nes.cpu.mem[5], 1);
    span(10);
    assert.ok(span(4) < .001, name + ' impact ended');
    assert.equal(nes.cpu.mem[6], 3);
    assert.ok(span(260) > .02, name + ' damage');
    assert.ok(nes.cpu.mem[6] < 3);
  }
  span(20);
  assert.ok(span(4) < .001, name + ' effect ended');
  console.log('OK ·', name, '· controller input and 48 kHz NES audio');
}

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
