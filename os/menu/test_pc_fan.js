'use strict';
// Exercise the kiosk fan panel without accessing hardware or the OS socket.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'play_boost.js'),'utf8');
async function check(){
  let arch='x86_64',focused=true,poll,reply,selected;
  const calls=[],modal={hidden:false};
  function node(){
    const el={dataset:{},style:{},classList:{add(){},contains:()=>selected===el},prepend(){}};
    return el;
  }
  function dialog(title,text,buttons){
    const nodes=new Map();
    const root=modal.firstChild={...node(),text,buttons,querySelector(key){
      if(!nodes.has(key))nodes.set(key,node());
      return nodes.get(key);
    }};
    root.querySelector('p').textContent=text;
  }
  const act=vm.runInNewContext(source+'\nplayBoost.action',{
    modal,dialog,document:{createElement:node},hub:{profile:()=>({arch})},
    osFocused:()=>focused,osMenuPoll:fn=>{poll=fn},choose:el=>{selected=el},
    hostAPI:(api,body)=>{assert.equal(api,'os');calls.push({...body});return reply}
  });
  const button=()=>modal.firstChild.querySelector('[data-action="os:boost-fan-toggle"]');
  const status=()=>modal.firstChild.querySelector('p').textContent;
  const hasFan=()=>modal.firstChild.buttons.some(([id])=>id==='os:boost-fan');
  act('boost');
  assert(hasFan());
  await act('boost-fan');
  assert(button().hidden);
  reply={ok:true,available:false,enabled:false,rpm:null,temp:66.5,message:'Kein Zugriff'};
  await poll();
  assert.match(status(),/66,5 °C · Drehzahl nicht lesbar/);
  assert(button().hidden);
  await act('boost-fan-toggle');
  await act('boost-fan-confirm-on');
  assert.deepEqual(calls,[{action:'fan-status'}]);
  reply={...reply,available:true,rpm:0};
  await poll();
  assert.match(status(),/0 U\/min/);
  assert(!button().hidden);
  await act('boost-fan-toggle');
  assert.match(status(),/70 °C/);
  assert.equal(modal.firstChild.buttons[0][1],'Abbrechen');
  await act('boost-fan-confirm-off');
  focused=false;
  await act('boost-fan-confirm-on');
  assert.equal(calls.length,2);
  focused=true;
  reply={...reply,enabled:true,rpm:1800};
  await act('boost-fan-confirm-on');
  await act('boost-fan-confirm-on');
  assert.equal(calls.length,3);
  assert.deepEqual(calls[2],{action:'fan-on',confirm:'yes'});
  assert.match(status(),/1800 U\/min/);
  assert.match(button().textContent,/Ausschalten/);
  let deliver;
  reply=new Promise(resolve=>{deliver=resolve});
  const old=poll();
  await act('boost-fan-toggle');
  deliver({ok:false,error:'Veraltet'});
  await old;
  assert.match(status(),/keine zusätzliche Kühlung/);
  reply={ok:false,error:'Speichern fehlgeschlagen'};
  await act('boost-fan-confirm-off');
  assert.deepEqual(calls.at(-1),{action:'fan-off',confirm:'yes'});
  assert.equal(status(),reply.error);
  await act('boost-fan');
  reply={ok:true,available:true,enabled:false,rpm:500,temp:55};
  await poll();
  selected=button();
  reply={ok:false};
  await poll();
  assert(button().hidden);
  assert.equal(selected,modal.firstChild.querySelector('button'));
  arch='arm64';
  act('boost');
  assert(!hasFan());
  const before=calls.length;
  for(const cmd of ['boost-fan','boost-fan-toggle','boost-fan-confirm-on'])await act(cmd);
  assert.equal(calls.length,before);
  assert(!hasFan());
}
check().then(()=>console.log('OK · PC fan status, missing RPM, opt-in, focus, stale data and Pi exclusion'));
