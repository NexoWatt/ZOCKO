'use strict';
// Only installed in ZOCKO's dedicated Luna / Xbox windows. No page injection,
// cookies, titles, DOM, account inventory, URL parameters or browsing history.
const sites = new Map([['luna.amazon.de','luna'],['luna.amazon.com','luna'],
                       ['play.xbox.com','xbox'],['www.xbox.com','xbox']]);
function route(address){
  let u;
  try { u=new URL(address); } catch { return; }
  const provider=sites.get(u.hostname);
  if(!provider||u.protocol!=='https:'||u.port||u.username||u.password)return;
  const path=u.pathname.replace(/\/$/,'');
  if(provider==='xbox'&&/^\/(?:[a-z]{2}-[a-z]{2}\/)?(?:play\/)?remoteplay(?:\/|$)/i.test(path))
    return {provider,game:'',remote:true};
  const game=provider==='luna' ? /^\/game\/[A-Za-z0-9_-]{1,100}(?:\/[A-Z0-9]{10})?$/.test(path) :
    /^\/(?:[a-z]{2}-[a-z]{2}\/)?(?:play\/)?(?:products|games)\/(?:[A-Za-z0-9_-]{1,100}\/)?[A-Z0-9]{12}$/i.test(path)||
    /^\/(?:[a-z]{2}-[a-z]{2}\/)?products\/[A-Z0-9]{12}\/[A-Za-z0-9_-]{1,100}$/i.test(path);
  return {provider,game:game?u.origin+path:'',clear:/\/(?:logout|signout|signed-out)(?:\/|$)/i.test(path)};
}
let port, owner, scope, last='', reconnect;
// Keep playback attribution separate from tab navigation. Only a public game
// page in this tab may carry over into an immediately following player route.
let candidate='';
function playingPage(address){
  const here=route(address);
  if(!candidate||!here||here.provider!==scope||here.clear)return '';
  if(here.game)return here.game===candidate?candidate:'';
  const path=new URL(address).pathname;
  if(scope==='luna'){
    if(!/^\/(?:play|player|stream|launch|session)(?:\/|$)/i.test(path))return '';
    const asin=path.match(/\/(B0[A-Z0-9]{8})(?:\/|$)/)?.[1];
    return !asin||candidate.endsWith('/'+asin)?candidate:'';
  }
  if(!/^\/(?:[a-z]{2}-[a-z]{2}\/)?(?:play\/)?(?:launch|player|stream)(?:\/|$)/i.test(path))return '';
  const product=path.match(/\/([A-Z0-9]{12})\/?$/i)?.[1];
  return !product||new URL(candidate).pathname.toLowerCase().split('/').includes(product.toLowerCase())?candidate:'';
}
function reset(){
  const old=port;
  candidate='';
  port=owner=scope=undefined;last='';
  if(old)old.disconnect();
}
function attach(tab){
  if(!tab?.active||!Number.isInteger(tab.id)||owner!==undefined&&tab.id!==owner)return;
  const state=route(tab.url);
  candidate=state&&!state.clear&&(!scope||scope===state.provider)&&state.game?state.game:playingPage(tab.url);
  if(!state||scope&&state.provider!==scope)return;
  if(!port){
    scope=state.provider;owner=tab.id;
    const channel=chrome.runtime.connectNative('org.zocko.stream');
    port=channel;
    channel.onDisconnect.addListener(()=>{
      void chrome.runtime.lastError;
      if(port!==channel)return;
      candidate='';
      port=owner=scope=undefined;last='';
      clearTimeout(reconnect);reconnect=setTimeout(scan,4000);
    });
    channel.onMessage.addListener(async msg=>{
      if(port!==channel||!Number.isInteger(msg?.seq))return;
      let ok=false;
      try{
        const tab=await chrome.tabs.get(owner);
        const here=route(tab.url);
        const dest=msg.url&&route(msg.url);
        const same=(scope==='luna'&&last&&msg.url&&route(msg.url)?.provider===scope&&
                    new URL(last).pathname===new URL(msg.url).pathname)||!msg.url||msg.url===last||msg.url===here?.game||(here&&msg.url===new URL(tab.url).origin+new URL(tab.url).pathname);
        if(!same){
          if(!here||here.provider!==scope||!dest||dest.provider!==scope||
             new URL(msg.url).origin+new URL(msg.url).pathname!==msg.url)throw Error();
          await chrome.tabs.update(owner,{url:msg.url,active:true});
        }else await chrome.tabs.update(owner,{active:true});
        await chrome.windows.update(tab.windowId,{focused:true});
        await chrome.windows.update(tab.windowId,{state:'fullscreen'});
        ok=true;
      }catch{}
      if(port===channel)channel.postMessage({seq:msg.seq,ok});
    });
    channel.postMessage({provider:scope});
  }
  if(state.clear){last='';port.postMessage({clear:true});}
  else if(state.game&&last!==state.game){last=state.game;port.postMessage({game:last});}
  else if(!state.game&&/^\/(?:[a-z]{2}-[a-z]{2}(?:\/play)?)?\/?$/i.test(new URL(tab.url).pathname))last='';
}
async function scan(){
  try{for(const t of await chrome.tabs.query({active:true}))attach(t)}catch{}
}
chrome.tabs.onUpdated.addListener((id,change,tab)=>{if(change.url||change.status==='complete')attach(tab)});
chrome.tabs.onActivated.addListener(({tabId})=>chrome.tabs.get(tabId).then(attach,()=>{}));
chrome.tabs.onRemoved.addListener(id=>{if(id===owner){reset();scan()}});
chrome.runtime.onStartup.addListener(scan);
scan();
function validVideo(video){
  return Array.isArray(video)&&video.length===2&&
    [240,100].every((max,i)=>Number.isInteger(video[i])&&video[i]>=0&&video[i]<=max);
}
chrome.runtime.onMessage.addListener((message,sender,reply)=>{
  const here=route(sender.tab?.url);
  if(!port||sender.id!==chrome.runtime.id||sender.tab?.id!==owner||!sender.tab.active||
     sender.frameId!==0||here?.provider!==scope)return;
  // Remote Play is not a public game page. Forward only a fixed controller
  // hint, never a URL, console identifier, video report or catalogue entry.
  if(here.remote||message?.remote!==undefined){
    if(scope!=='xbox'||!here.remote||sender.url!==sender.tab.url)return;
    if(message?.remote==='setup'&&Object.keys(message).length===1){
      port.postMessage({remote:'setup'});
      reply(true);
    }
    if(message?.remote==='playing'&&message.live===true&&message.padReady===true&&
       validVideo(message.video)&&message.video[0]>0){
      port.postMessage({remote:'playing'});
      reply(true);
    }
    return;
  }
  if(scope==='luna'&&message?.lunaHint===true){port.postMessage({lunaHint:true});return}
  if(Array.isArray(message?.fresh)){
    const fresh=[...new Set(message.fresh.slice(0,4).map(url=>{
      const r=route(url);
      return r?.provider===scope&&r.game===url&&url.length<=200?r.game:'';
    }).filter(Boolean))];
    if(fresh.length)port.postMessage({fresh});
    return;
  }
  const video=message?.video;
  if(validVideo(video)){
    const playing=message.live===true&&video[0]>0&&playingPage(sender.tab.url);
    const report=playing?{video,playing}:{video};
    if(playing&&message.padReady===true)report.padReady=true;
    // Login can redirect straight into an Xbox player with no preceding
    // catalogue page. Allow the mode change without inventing a history item.
    if(scope==='xbox'&&!candidate&&message.live===true&&video[0]>0&&message.padReady===true&&
       sender.url===sender.tab.url&&
       /^\/(?:[a-z]{2}-[a-z]{2}\/)?(?:play\/)?launch\/(?:[\w-]{1,100}\/)?[a-z0-9]{12}\/?$/i.test(new URL(sender.url).pathname))
      report.directReady=true;
    const health=message.networkHealth;
    if(playing&&Array.isArray(health)&&health.length>=6&&health.length<=9){
      const min=[0,0,0,1,1,0,health.length>=8?-1:0,health.length===9?0:1,0];
      if([4000,1000,2000,8192,8192,240,4000,5,10000].slice(0,health.length).every((max,i)=>
         Number.isInteger(health[i])&&health[i]>=min[i]&&health[i]<=max)){
        report.networkHealth=health;
        const decoder=message.decoder;
        if(Array.isArray(decoder)&&decoder.length===2&&Number.isInteger(decoder[0])&&
           decoder[0]>=0&&decoder[0]<=10&&Number.isInteger(decoder[1])&&decoder[1]>=0&&
           decoder[1]<=2&&(decoder[0]||decoder[1]))report.decoder=decoder;
      }
    }
    const delay=message.displayDelay,peak=message.displayPeak;
    if(playing&&Number.isInteger(delay)&&delay>=0&&delay<=4000){
      report.displayDelay=delay;
      if(Number.isInteger(peak)&&peak>=delay&&peak<=4000)report.displayPeak=peak;
    }
    port.postMessage(report);
  }
});
