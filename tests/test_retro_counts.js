'use strict';
// Run the real system grid against a large, changing local library.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {systems}=require('../linux/catalog.json');
const source=fs.readFileSync(path.join(__dirname,'../main.js'),'utf8');
function section(start,end){
  const i=source.indexOf(start),j=source.indexOf(end,i);
  assert(i>=0&&j>i);
  return source.slice(i,j);
}
let visits=0,discReads=0;
const game=id=>({get system(){visits++;return id}});
const ctx={
  systems,retroPage:1,group:'Alle',query:'',
  bundled:[game('nes'),game('zocko')],carts:[game('nes')],
  playStationTitles:()=>{discReads++;return [game('psx')]},
  nativeGames:Array.from({length:10000},()=>game('gb')),
  webplay:{uses:()=>false,active:()=>false},insideOnly:()=>false,
  emulatorChoice:(_,s)=>s.id==='gb',esc:s=>s
};
vm.runInNewContext([
  section('const profiles=','const bundled='),
  section('const retroList=','const romStyle='),
  section('function visibleText','let store;'),
  section('function retroGrid','function consoleList'),
  'this.lookup=system;'
].join('\n'),ctx);
for(const s of systems)assert.equal(ctx.lookup(s.id),s);
assert.equal(ctx.lookup('zocko').name,'GALAXIO');
assert.equal(ctx.lookup('unknown'),undefined);

const all=ctx.retroGrid();
assert.equal((all.match(/class="system-card"/g)||[]).length,systems.length);
assert.equal(discReads,1);
assert.equal(visits,10004);
assert.match(all,/>Game Boy<\/strong><span>Bereit · 10000 Spiele</);
assert.match(all,/>NES<\/strong><span>Einrichten · 2 Spiele</);
assert.match(all,/>PlayStation<\/strong><span>Einrichten · 1 Spiel</);
assert.doesNotMatch(all,/ · 0 Spiele/);

// Rebuild counts after a rescan, and respect both the group and search text.
ctx.nativeGames=[game('gb'),game('gb'),game('nes')];
ctx.group='Nintendo';
ctx.query='  GaMe BoY  ';
const filtered=ctx.retroGrid();
assert.match(filtered,/>Game Boy<\/strong><span>Bereit · 2 Spiele</);
assert.doesNotMatch(filtered,/retro:system:nes"/);
assert.equal(discReads,2);
assert.equal(visits,10011);
ctx.group='Sony';
assert.equal(ctx.retroGrid(),'<p class="empty">Kein System gefunden.</p>');
assert.equal(discReads,2);
assert.equal(visits,10011);
