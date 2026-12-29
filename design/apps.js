/* A profile in the browser is an example, never a claim about installed apps. */
window.ZHub=({browser,webplay,consoles,play,host,catalog,get,btn,esc,ico,dialog,close,run,openExternal,logged,show,refresh,render,read,write})=>{
 const samples={
   android:{label:'Android',model:'Mi 10T Lite',os:'android',arch:'arm64'},
   rp6:{label:'Retroid',model:'Retroid Pocket 6',os:'android',arch:'arm64',ramMiB:12288,refresh:120,width:1920,height:1080},
   pc:{label:'Linux-PC',model:'Linux-PC',os:'linux',arch:'x86_64'},
   pi:{label:'Pi 5',model:'Raspberry Pi 5',os:'linux',arch:'arm64'},
   web:{label:'Browser',model:'Webzugänge',os:'browser',arch:''}
 };
 const inside=()=>profile().os==='android';
 const types=['Plattform','Cloud','Remote','Emulator','Lokal'];
 const tabs=['Plattformen','Cloud','Remote','Konsolen','Installiert'];
 let sample=read('appsProfile','android'),page=0,hardware={};
 if(!Object.hasOwnProperty.call(samples,sample))sample='android';
 const demo=()=>host()==='browser';
 const profile=()=>demo()?samples[sample]:{...hardware,os:host()};
 const native=a=>!demo()&&a?.native===true;
 function compatible(a){
   const {os,arch}=profile();
   if(native(a))return true;
   if(os==='android')return false;
   if(os!=='linux'||!a?.linux)return false;
   return !a.linux.arches||a.linux.arches.includes(arch);
 }
 const entries=()=>catalog.filter(a=>types.includes(a.kind)&&a.kind!=='Emulator'&&a.id!=='app_play'&&
    (!inside()||a.url&&a.id!=='antstream'&&a.kind!=='Emulator')&&
    (native(a)||compatible(a)||a.url));
 function setup(a){
   if(!compatible(a))return null;
   const {os,arch}=profile();
   if(os==='linux'&&a.id==='steam'&&['arm','arm64'].includes(arch))
     return {id:'web:steam_pi',url:get('steam_pi').url};
   const url=os==='linux'?a.linux?.setup||a.setup:a.setup;
   return url?{id:'setup:'+a.id,url}:null;
 }
 function name(a){
   if(a.id==='chiaki')return profile().os==='linux'?'chiaki-ng':'PS Remote Play';
   if(a.id==='app_ps')return compatible(a)?'PlayStation App':'PlayStation Store';
   if(a.id==='app_nintendo')return compatible(a)?'Nintendo Switch App':'Nintendo eShop';
   if(a.id==='app_steam'&&inside())return 'Steam';
   if(a.id==='app_epic'&&!compatible(a))return 'Epic Games Store';
   return a.name;
 }
 function webLabel(a){
   if(inside())return demo()?'Zur Anbieter-Website':'In ZOCKO öffnen';
   if(a.kind==='Plattform')return 'Zum Web-Store';
   return a.id==='antstream'?'Zum Anbieter':'Im Browser öffnen';
 }
 function clientLabel(a){
   if(native(a))return a.kind==='Emulator'?'Spiele auswählen':'App starten';
   const installer=setup(a);
   if(installer)return installer.url.startsWith('https://play.google.com/')?'Bei Google Play':'Zur Einrichtung';
   return webLabel(a);
 }
 function description(a){
   if(a.id==='app_nintendo')return compatible(a)?'Begleit-App · keine Switch-Spiele':'Shop für Nintendo-Konsolen';
   if(a.id==='app_steam'&&inside())return 'PC-Store';
   if(a.id==='app_steam'&&profile().os==='linux'&&compatible(a))return 'PC-Spiele auf Linux';
   if(a.id==='app_xbox')return 'Konto, Store und Xbox Cloud';
   if(a.id==='app_ps')return inside()?'PlayStation Store':'Store und Remote Play';
   if(a.id==='luna')return 'Cloud-Spiele von Amazon';
   if(a.id==='app_epic')return 'PC-Spiele und Cloud';
   if(a.kind==='Remote')return a.id==='chiaki'?'Eigene PS4 oder PS5':a.id==='xboxremote'?'Eigene Xbox':'Eigener Spiele-PC';
   if(a.kind==='Cloud')return a.id==='shadow'?'Gemieteter PC':'Ohne eigene Konsole';
   return a.desc||'Externer Emulator';
 }
 function card(a){
   return '<button class="hub-item row" data-action="hub:details:'+a.id+'" data-item="'+a.id+'" style="--bg:'+a.bg+';--hi:'+a.hi+'">'+
     '<b>'+ico(a.icon||(a.kind==='Emulator'?'cart':a.id))+'</b><span><strong>'+esc(name(a))+'</strong><small>'+esc(description(a))+
     '</small><em class="'+(native(a)?'ready':'')+'">'+ico(native(a)?'play':setup(a)?'tune':'cloud')+clientLabel(a)+'</em></span></button>';
 }
 const pageCount=()=>demo()||inside()&&!play.local()?4:5;
 const orders=['A–Z','Z–A','Kategorie'];
 let sort=read('appsOrder',0);
 if(!Number.isInteger(sort)||!orders[sort])sort=0;
 const alphabet=new Intl.Collator('de',{numeric:true,sensitivity:'base'});
 function sorted(rows){
   return rows.sort((a,b)=>(sort===2&&alphabet.compare(a.group,b.group))||
     (sort===1?-1:1)*alphabet.compare(a.name,b.name)).map(row=>row.html).join('');
 }
 function view(){
   if(play.active())return play.view();
   if(page>=pageCount())page=0;
   const p=profile(), arch={arm64:'ARM64',arm:'ARM',x86_64:'x86-64',x86:'x86'}[p.arch];
   const spec=[p.model||p.os,arch,p.ramMiB>0?(p.ramMiB/1024).toLocaleString('de-DE',{maximumFractionDigits:1})+' GiB RAM':''].filter(Boolean).join(' · ');
   const chooseDevice=Object.keys(samples).map(key=>btn('hub:sample:'+key,samples[key].label,sample===key?'active':'')).join('');
   const picker=demo()?'<div class="filters hub-samples">'+chooseDevice+'</div>':btn('hub:refresh',ico('refresh')+' Neu suchen','plain');
   const filters=tabs.map((t,i)=>btn('hub:filter:'+i,t,page===i?'active':'')).slice(0,pageCount()).join('');
   const integrated=page===0?browser.card()+play.cards():page===3?consoles().map(({s,ready})=>
     '<button class="hub-item row" data-action="retro:system:'+s.id+'" style="--bg:#18334a;--hi:#387f78"><b>'+ico('cart')+'</b><span><strong>'+esc(s.name)+'</strong><small>'+esc(s.group)+'</small><em class="'+(ready?'ready':'')+'">'+ico(ready?'play':'tune')+(ready?'Spiele auswählen':'Einrichten')+'</em></span></button>').join(''):'';
   const shown=page===3&&webplay.active()?[]:entries().filter(a=>page===4?native(a):a.kind===types[page]||page===0&&a.id==='luna');
   const rows=shown.map(a=>({name:name(a),group:a.kind,html:card(a)}));
   if(page===4)rows.push(...play.installed());
   const tools=(page===3?'':btn('hub:sort','Sortierung · '+orders[sort],'plain'))+
     (page===4&&play.enabled()?btn('play:disable','Android-Apps ausblenden','plain'):'');
   const body=integrated+(page===4?play.optIn():'')+sorted(rows);
   const empty=page===4?'Keine der unterstützten Apps erkannt. Wähle eine Plattform zur Einrichtung.':'Für dieses Profil ist kein passender Client hinterlegt. Probiere einen Cloud-Dienst.';
   return '<div class="section hub-heading"><div><h2>Apps</h2><p>'+(demo()?'Vorschau · ':'')+esc(spec)+'</p></div>'+picker+'</div>'+
    '<div class="filters hub-filters">'+filters+tools+(p.os==='android'?btn('apc:open','PC-Spiele','pc-link'):'')+(p.os==='linux'&&p.arch==='x86_64'?btn('pc:open','PC einrichten','pc-link'):'')+btn('book:accounts',ico('person')+' Konten')+'</div><div class="hub-grid">'+(body||'<p class="empty">'+empty+'</p>')+'</div>'+
    '<p class="hint">'+(page===3&&webplay.active()?'Wähle ein System, dann ein Spiel oder eine eigene Datei.':inside()?'Webdienste öffnen in der Android-App in einer getrennten Ansicht. Manche Anbieter erlauben dort keine Anmeldung oder Wiedergabe.':demo()?'Wähle ein Beispielgerät. App-Erkennung und Installation erfolgen erst auf dem Gerät.':'Die Erkennung zeigt verfügbare Apps. Ob das Spiel läuft, hängt von Hardware und Anbieter ab.')+'</p>';
 }
 function details(a){
   if(!a)return;
   if(a.kind==='Emulator')return action('filter:3');
   const options=[],installer=setup(a);
   if(a.id==='app_steam')options.push(['book:steam','Steam-Konto']);
   if(native(a))options.push(['hub:launch:'+a.id,clientLabel(a)]);
   else if(installer)options.push(['hub:setup:'+a.id,clientLabel(a)]);
   if(profile().os==='android'&&['app_steam','app_epic','app_gog'].includes(a.id))options.push(['apc:open','PC-Spiele']);
   if(profile().os==='linux'&&profile().arch==='x86_64'&&['app_steam','app_heroic','app_epic','app_gog'].includes(a.id))options.push(['pc:open','Linux-PC einrichten']);
   if(a.url)options.push(['hub:web:'+a.id,webLabel(a)]);
   for(const id of a.links||[]){
     const target=get(id);
     if(!target||id==='pick_zara'||inside()&&target.url?.startsWith('https://play.google.com'))continue;
     if(types.includes(target.kind)){
       if(entries().includes(target))options.push(['hub:details:'+id,name(target)]);
     }else options.push(['retro:launch:'+id,target.name]);
   }
   if(a.kind==='Remote'&&!inside()){
     if(!native(a)&&a.id!=='xboxremote'&&profile().os==='linux'&&profile().arch==='x86_64')options.unshift(['pc:remote:'+a.id,'Mit ZOCKO einrichten']);
     const help={chiaki:profile().os==='linux'?'chiaki_help':'ps_help',steam:'steam_help',moonlight:'moon_help',xboxremote:'xb_help'};
     options.push(['retro:launch:'+help[a.id],'Kopplung erklären']);
   }
   const text=demo()?'Vorschau für '+profile().model+'. ':native(a)?'App auf diesem Gerät erkannt. ':'';
   dialog(name(a),text+(inside()?(a.id==='xboxremote'?'Aktiviere Remote Play auf deiner Xbox. Melde dich auf der Xbox-Seite an.':'Anmeldung und Verfügbarkeit hängen vom Anbieter ab. ZOCKO installiert keine weitere App.'):a.info),options.concat([['dismiss','Schließen']]));
 }
 async function action(key){
   const [cmd,arg]=key.split(':');
   if(cmd==='sort'){sort=(sort+1)%orders.length;write('appsOrder',sort);return render(true)}
   if(cmd==='refresh'){await refresh();render(true);return show('App-Liste aktualisiert.')}
   if(cmd==='sample'&&demo()&&Object.hasOwnProperty.call(samples,arg)){
     sample=arg;write('appsProfile',sample);return render();
   }
   if(cmd==='filter'&&tabs[arg]){page=+arg;return render()}
   const a=get(arg);if(!a||!types.includes(a.kind))return;
   if(cmd==='details'&&native(a)&&a.kind==='Emulator')return run(a.id);
   if(cmd==='details')return details(a);
   if(cmd==='launch'&&native(a)){close();return run(a.id)}
   const target=cmd==='web'&&a.url?{id:'web:'+arg,url:a.url}:cmd==='setup'?setup(a):null;
   if(!target)return;
   close();
   try{
     if(await openExternal(target.id,target.url)){if(cmd==='web')logged(a.id);return}
   }catch{}
   show('Der Anbieter konnte nicht geöffnet werden.');
 }
 return {view,action,details,native,compatible,profile,setup,name,preview:key=>{
   page=0;
   if(demo()&&Object.hasOwnProperty.call(samples,key))sample=key;
 },update:h=>{hardware=h||{}},step:delta=>{
   if(play.active())return play.step(delta);
   const n=pageCount();page=(page+delta+n)%n;render();
 }};
};
