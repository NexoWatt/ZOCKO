'use strict';
// Run with node tests/test_artwork.js. No network, games, hardware or browser required.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const script=fs.readFileSync(path.join(__dirname,'../design/artwork.js'),'utf8');
const css=fs.readFileSync(path.join(__dirname,'../design/artwork.css'),'utf8');
const catalogue=require('../linux/catalog.json').apps;
const xbox=require('../design/cover-links.json');
const header=id=>'https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/'+id+'/header.jpg';
function setup(preference,extra={}){
 const window={ZArtwork:{...xbox,...Object.fromEntries(catalogue.filter(a=>a.steamId)
    .map(a=>[a.steamId,header(a.steamId)])),...extra}};
 const rules=[],events={};
 const document={
   createElement(tag){assert.equal(tag,'style');return {}},
   head:{append(sheet){rules.push(sheet.textContent)}},
   addEventListener(event,fn,capture){assert.equal(capture,true);events[event]=fn}
 };
 const localStorage={getItem(key){
   assert.equal(key,'zocko.steamArtwork.online.v1');
   if(preference===undefined)throw new Error('Storage disabled');
   return preference;
 }};
 vm.runInNewContext(script,{window,document,localStorage});
 assert.equal(window.ZArtwork,undefined);
 return {window,art:window.ZArt,events,rules};
}
const {window,art,events,rules}=setup();
const image=art.image;
const fallback=html=>{
 assert.match(html,/^<span class="game-poster gp-scene-[0-9]+ gp-[a-z]+( gp-mirror)?" aria-hidden="true"><\/span>$/);
 assert.doesNotMatch(html,/https?:|<img|src=|script|onclick|filename/);
};
assert.equal(rules.length,1);
const vectors=rules[0].split('\n');
assert.ok(vectors.length>=6);
for(const [i,rule] of vectors.entries()){
 assert.ok(rule.startsWith('.gp-scene-'+i+'{--gp-scene:url("data:image/svg+xml,'));
 const svg=decodeURIComponent(rule.split(',')[1].split('"')[0]);
 assert.match(svg,/^<svg .*<path .*<\/svg>$/s);
 assert.doesNotMatch(svg,/<script|href=|onload|onerror|<image|<foreignObject/i);
}
assert.ok(css.includes('var(--gp-scene) center/cover no-repeat'));
const arts=new Set();
for(const a of catalogue.filter(a=>a.kind==='Stream'||a.kind==='Titel')){
 const id=a.kind==='Stream'?a.url.split('/products/')[1].split('/')[0]:a.steamId;
 const html=image(a),src=(xbox[id]||header(id)).replaceAll('&','&amp;');
 assert.ok(html.includes('data-release="'+id+'"')&&html.includes('src="'+src+'"'),a.id);
 assert.ok(html.includes('referrerpolicy="no-referrer"'));
 assert.equal(html.split('<img').length,2);
 assert.ok(html.startsWith(art.poster(a)));
 arts.add(art.poster(a));
}
assert.ok(arts.size>=15);
assert.equal(image({id:'app_steam',kind:'Plattform'}),'');
assert.equal(image({id:'steam:9999999999',name:'Crash Bandicoot N. Sane Trilogy'}),'');
const local={id:'steam:777',name:'filename<a onclick="bad()">',isGame:true};
fallback(image(local));
assert.equal(art.steamEnabled(),false);
assert.equal(art.steamEnabled('true'),false);
assert.equal(art.steamEnabled(true),true);
assert.ok(image(local).includes('src="'+header('777')+'"'));
assert.match(image(local),/loading="lazy"/);
assert.doesNotMatch(image(local),/filename|onclick/);
assert.ok(setup('true').art.image(local).includes(header('777')));
art.steamEnabled(false);
fallback(image(local));
for(const id of ['0','07','4294967295','../221',' 221','" onclick="bad','777?x=5','777#frag']){
 fallback(setup('true').art.image({...local,id:'steam:'+id}));
}
for(const bad of [header('777')+'.evil',header('17'),header('777').replace('.com/','.com.invalid/'),
 'data:image/svg+xml;base64,VGVzdA==','data:image/jpeg;base64,abc" onload="bad','javascript:alert(1)']){
 fallback(setup('true',{777:bad}).art.image(local));
}
const halo=catalogue.find(a=>a.id==='stream_halo');
assert.ok(image({id:'recent-1',provider:'xbox',productId:'9NP1P1WFS0LB'}).includes('data-release="9NP1P1WFS0LB"'));
fallback(image({...halo,url:halo.url.replace('.com/','.com.bad/')}));
fallback(image({id:'recent-1',provider:'luna',name:'Halo Infinite',steamId:halo.steamId}));
for(const id of ['rom:abcd1234','cart:18f','heroic:900','wine:324','droid:a','zlocal:exe:7']){
 const game={id,isGame:true,name:'filename<script>bad</script>'};
 fallback(image(game));
 assert.equal(image(game),image(game));
}
const native={id:'zlocal:native:kipu',kind:'ZOCKO',zockoLocal:true,isGame:true};
fallback(image(native));
window.zockoGames={cover(id){assert.equal(id,native.id);return '<img class="zocko-cover" alt="" src="data:image/webp;base64,AA==">'}};
assert.ok(image(native).includes(window.zockoGames.cover(native.id)));
const win={id:'win32:'+'a'.repeat(32),winCover:'/9j/AA=='};
assert.ok(image(win).includes('src="data:image/jpeg;base64,/9j/AA=="'));
fallback(image({...win,winCover:'aaa" onerror="bad'}));
let removed=0;
for(const accept of [true,false]){
 events.error({target:{matches:()=>accept,remove(){removed++}}});
}
assert.equal(removed,1);
assert.equal(rules.length,1);
console.log('OK · Exact Xbox and Steam covers, opt-in, local art, edition isolation and offline fallback');
