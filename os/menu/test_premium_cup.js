'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'premium_cup.js'),'utf8');
const storage='zocko.cup.v1';
function consoleUI(db=new Map()){
 const ui={db,owned:true,buttons:[],data:()=>JSON.parse(db.get(storage)||'null')};
 const query=selector=>ui.buttons.find(id=>id===selector.split('"')[1]);
 const root={classList:{add(){}},dataset:{},querySelector:query};
 const api=vm.runInNewContext(source+'\npremiumCup',{
   premium:{active:()=>ui.owned},modal:{firstChild:root,querySelector:query,hidden:false},
   localStorage:{
     getItem:k=>db.get(k)??null,setItem(k,v){if(ui.full)throw Error('quota');db.set(k,v)},removeItem:k=>db.delete(k)
   },
   btn:(id,label)=>'<button data-action="'+id+'">'+label+'</button>',esc:x=>x.replaceAll('<','&lt;'),
   choose(id){assert.ok(id,'expected a focus target');ui.selected=id},
   dialog(title,content,options,body=''){
     ui.title=title;ui.html=[title,content,body].join(' ');
     ui.buttons=[...body.matchAll(/data-action="([^"]+)"/g)].map(x=>x[1]).concat(Array.from(options,a=>a[0]));
     ui.selected=ui.buttons[0];
   }
 });
 ui.act=api.action;ui.hasData=api.hasData;
 ui.press=cmd=>{assert.ok(ui.buttons.includes('premium:cup:'+cmd),cmd+' in '+ui.title);api.action(cmd)};
 return ui;
}

// Cover every size via the same action paths shown on the console.
for(let count=2;count<=8;count++){
 const ui=consoleUI(),cycles=count*(count-1)/2,perRound=Math.floor(count/2),seen=new Set();
 ui.act('open');ui.press('count:'+count);assert.equal(ui.db.size,0);
 ui.press('start');assert.equal(ui.data().scores.length,cycles);
 let round=new Set();
 for(let i=0;i<cycles;i++){
   if(i%perRound===0)round=new Set();
   ui.press('play:'+i);
   const pair=ui.title.split(' gegen ');
   assert.equal(pair.length,2);
   for(const name of pair){
     assert.ok(ui.data().names.includes(name));assert.ok(!round.has(name));round.add(name);
   }
   seen.add(pair.sort().join('/'));
   ui.press('result:'+i+':3');
 }
 assert.equal(seen.size,cycles);
 assert.match(ui.html,/Geteilter Sieg/);
 assert.equal((ui.html.match(/<td>1<\/td><th/g)||[]).length,count);
 assert.match(ui.html,new RegExp((count-1)+(count===2?' Punkt':' Punkte')+'</span>'));
 const resumed=consoleUI(ui.db);
 resumed.act('open');assert.equal(resumed.html,ui.html);
 for(let i=0;i<cycles/perRound;i++){
   resumed.press('plan:'+i);
   for(let j=0;j<perRound;j++)assert.ok(resumed.buttons.includes('premium:cup:play:'+(i*perRound+j)));
 }
 resumed.press('play:'+(cycles-1));resumed.press('result:'+(cycles-1)+':0');
 assert.match(resumed.html,/Nächstes Duell/);
 resumed.press('play:'+(cycles-1));const winner=resumed.title.split(' gegen ')[1];
 resumed.press('result:'+(cycles-1)+':2');
 assert.match(resumed.html,new RegExp('Endstand</b><div><strong>'+winner+'</strong>'));
 assert.match(resumed.html,new RegExp((count+1)+' Punkte'));
}
const guest=consoleUI();guest.owned=false;guest.act('open');
assert.match(guest.html,/Vorschau.*Beispiel/);assert.deepEqual(guest.buttons,['premium:home']);
guest.act('count:2');guest.act('start');assert.equal(guest.db.size,0);
const ui=consoleUI();
ui.act('open');ui.press('count:2');ui.press('name:0');ui.press('key:10');ui.press('key:11');
ui.press('undo');ui.press('keep');ui.press('name:1');ui.press('key:10');ui.press('keep');
assert.match(ui.html,/eindeutigen Namen/);
ui.press('roster');ui.press('open');ui.press('count:3');
assert.match(ui.html,/Q<\/button>/);
ui.press('open');ui.press('count:2');ui.press('start');
assert.deepEqual(ui.data().names,['Q','FUCHS']);
ui.press('play:0');ui.press('result:0:1');assert.deepEqual(ui.data().scores,[1]);
ui.press('plan:0');ui.press('play:0');ui.full=true;ui.press('result:0:2');
assert.match(ui.html,/lokale Speicher/);assert.deepEqual(ui.data().scores,[1]);
ui.full=false;ui.press('open');ui.press('reset');assert.equal(ui.selected,'premium:cup:open');
ui.press('open');ui.act('erase');assert.ok(ui.hasData());
ui.owned=false;ui.act('open');assert.match(ui.html,/Vorschau/);assert.ok(!ui.html.includes('<th scope="row">Q</th>'));
ui.press('reset');ui.db.set(storage,'{');ui.press('erase');
assert.equal(ui.db.get(storage),'{');assert.match(ui.html,/inzwischen geändert/);
ui.owned=true;ui.press('open');assert.match(ui.html,/beschädigt/);
ui.db.set(storage,JSON.stringify({names:['<img>','B'],scores:[1]}));
ui.act('open');assert.match(ui.html,/beschädigt/);assert.ok(!ui.html.includes('<img>'));
ui.owned=false;ui.act('open');ui.press('reset');ui.press('erase');
assert.ok(!ui.hasData());assert.match(ui.html,/Vorschau/);
console.log('Sofa-Turnier · Spielpläne für 2–8, Namenswahl, Punkte, Korrektur, Fortsetzung, Vorschau und Löschbestätigung geprüft.');
