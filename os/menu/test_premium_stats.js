'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const src=['game_sessions','premium_stats'].map(f=>fs.readFileSync(path.join(__dirname,f+'.js'),'utf8')).join('\n');
const permission='zocko.diary.enabled.v1',storage='zocko.diary.days.v1';
process.env.TZ='Europe/Berlin';

function harness(){
 const db=new Map(),events=new Map(),timers=new Map();
 let now=new Date(2026,11,26,23,59,45).getTime(),tick=0,id=0;
 const state={focus:true,paused:false,flight:false,calls:0,reads:0,rows:[],buttons:[],db,timers};
 const sys={
   Date:class extends Date{static now(){return now}},performance:{now:()=>tick},
   document:{addEventListener(){},hasFocus:()=>state.focus,querySelector:q=>q.includes('pausepanel')?state.paused:state.flight},
   window:{addEventListener:(k,fn)=>events.set(k,fn),removeEventListener:k=>events.delete(k)},
   host:'linux',Retro:{active:null},get:game=>game==='rom:1'?{name:'Rennspiel'}:null,osStreams:{liveTitle:()=>null},
   localStorage:{
     getItem(k){state.reads++;return db.get(k)??null},
     setItem(k,v){if(state.full)throw Error('quota');db.set(k,v)},removeItem:k=>db.delete(k)
   },
   setTimeout(fn,delay){timers.set(++id,{fn,delay});return id},clearTimeout:key=>timers.delete(key),
   dialog(title,content,options,body=''){state.html=title+' '+content+' '+body;state.buttons=Array.from(options,x=>x[0])},
   modal:{querySelector:q=>state.buttons.includes(q.split('"')[1])},
   choose(){},esc:s=>s.replaceAll('<','&lt;').replaceAll('>','&gt;'),
   async hostAPI(api,query){
     assert.equal(api,'os');assert.equal(query.action,'sessions');state.calls++;
     if(state.wait)return state.wait;
     return {ok:true,sessions:state.rows};
   }
 };
 state.stats=vm.runInNewContext(src+'\npremiumStats',sys);
 state.retro=sys.Retro;state.win=sys.window;
 state.data=()=>JSON.parse(db.get(storage)||'[]');
 state.advance=async (wall,elapsed=wall)=>{
   assert.equal(timers.size,1);
   const [key,t]=timers.entries().next().value;
   timers.delete(key);now+=wall??t.delay;tick+=elapsed??t.delay;
   await t.fn();
 };
 state.switchFocus=value=>{state.focus=value;events.get(value?'focus':'blur')?.()};
 state.enable=async()=>{
   state.stats.start();state.stats.action('open');state.stats.action('enable');
   await Promise.resolve();
 };
 return state;
}

async function check(){
 const h=harness(),p=h.stats;
 p.preview();assert.match(h.html,/Vorschau.*Beispieldaten/);assert.match(h.html,/3 Std. 45 Min./);
 assert.equal(h.reads,0);assert.equal(h.db.size,0);assert.deepEqual(h.buttons,['premium:home']);assert(!p.hasData());
 p.action('enable');p.start();p.action('open');p.action('confirm-delete');
 assert.equal(h.db.size,0);assert.equal(h.timers.size,0);assert.equal(h.calls,0);
 h.retro.active={name:'<img onerror=alert()>',game:'internal-id'};
 await h.enable();assert.equal(h.db.get(permission),'1');assert.equal(h.timers.size,1);assert(p.hasData());
 // One sample interval spanning local midnight belongs to two separate days.
 await h.advance(30000);
 assert.deepEqual(h.data().map(r=>r[2]),[15000,15000]);
 assert(!h.db.get(storage).includes('internal-id'));
 p.action('open');assert.match(h.html,/&lt;img/);assert(!h.html.includes('<img'));
 p.action('older');assert.match(h.html,/Vorige 7 Tage/);assert(!h.html.includes('&lt;img'));
 p.action('recent');assert.match(h.html,/Letzte 7 Tage/);
 await h.advance(8*3600000,15000);await h.advance(30000,5000);await h.advance(90000);
 h.paused=true;await h.advance();await h.advance();
 assert.deepEqual(h.data().map(r=>r[2]),[15000,15000]);
 h.retro.active=null;h.win.jetSession={name:'Jetstrom'};h.win.jetInput=()=>{};
 await h.advance();h.flight=true;await h.advance();await h.advance();
 assert.equal(h.data().at(-1)[1],'Jetstrom');assert.equal(h.data().at(-1)[2],15000);
 p.action('pause');assert.equal(h.timers.size,0);assert(!h.db.has(permission));
 const saved=h.db.get(storage);p.stop();assert(p.hasData());p.start();assert.equal(h.timers.size,0);
 p.action('open');p.action('delete');p.action('open');p.action('confirm-delete');
 assert.equal(h.db.get(storage),saved);
 p.action('delete');p.action('confirm-delete');assert.equal(h.db.size,0);assert.equal(h.timers.size,0);assert(!p.hasData());

 const n=harness(),s=n.stats,live={kind:'local',id:'a'.repeat(32),game:'rom:1'};
 await n.enable();assert.equal(n.calls,0);n.switchFocus(false);
 for(const row of [{...live,starting:true},{...live,closing:true},{...live,kind:'web'},{...live,id:'bad'}]){
   n.rows=[row];await n.advance();await n.advance();
 }
 assert.equal(n.data().length,0);
 n.rows=[live];await n.advance();await n.advance();assert.equal(n.data()[0][1],'Rennspiel');
 assert.equal(n.data()[0][2],30000);assert(!n.db.get(storage).includes(live.id));
 n.switchFocus(true);await n.advance();n.switchFocus(false);await n.advance();
 assert.equal(n.data()[0][2],30000);
 let resolve;
 n.wait=new Promise(done=>{resolve=done});
 const pending=n.advance();
 s.stop();s.action('delete');s.action('confirm-delete');
 resolve({ok:true,sessions:[live]});await pending;
 assert.equal(n.db.size,0);assert.equal(n.timers.size,0);

 const b=harness();await b.enable();await b.advance(60000);
 for(let i=0;i<60;i++){
   b.retro.active={name:'Z'.repeat(60)+i};await b.advance();await b.advance();
 }
 assert.equal(b.data().length,33);
 assert.equal(b.data().reduce((sum,r)=>sum+r[2],0),60*15000);
 b.stats.stop();b.stats.start();await Promise.resolve();
 await b.advance(14*86400000);assert.equal(b.data().length,0);
 b.full=true;await b.advance();assert.equal(b.timers.size,0);assert(!b.db.has(permission));
 b.stats.action('open');assert.match(b.html,/Speicher/);
 const bad=harness();bad.db.set(storage,'{');bad.db.set(permission,'1');bad.stats.start();
 assert.equal(bad.timers.size,0);assert(!bad.db.has(permission));
 console.log('Spieltagebuch: Opt-in, Vorschau, Zeitmessung, Speichergrenzen und Löschen geprüft.');
}
check().catch(e=>{console.error(e);process.exitCode=1});
