/* Extended engines are only provisioned on the hosted player. Files are passed as
   browser File objects instead of going through the launcher's small-ROM store. */
window.ZWebPlay=({portal,system,pack,dialog,close,btn,esc,show,logged})=>{
 const config=window.ZWebConfig||{};
 const cores=new Map(Object.entries(config.cores||{}));
 const active=()=>portal.hosted()&&cores.size>0;
 const uses=id=>active()&&(cores.has(id)||id==='ps2'&&!!config.ps2);
 const names={snes9x:'Snes9x',mupen64plus_next:'Mupen64Plus-Next',melonds:'melonDS',
   pcsx_rearmed:'PCSX-ReARMed',picodrive:'PicoDrive',beetle_vb:'Beetle VB',vice_x64sc:'VICE',
   fceumm:'FCEUmm',stella2014:'Stella 2014',prosystem:'ProSystem',gearcoleco:'Gearcoleco'};
 const engine=id=>id==='ps2'?'Play! · experimentell':names[cores.get(id)?.[0]]||cores.get(id)?.[0]||'';
 const formats=id=>cores.get(id)?.[1].split(' ')||[];
 const accept=id=>formats(id).map(x=>'.'+x).join(',');
 const firmware=new Map();
 function menu(s){
   if(!uses(s.id))return;
   const id=s.id;
   const games=pack.filter(a=>a.system===id).map(a=>['retro:launch:'+a.id,a.name+' spielen']);
   const actions=[...games,['webplay:file:'+id,'Eigene Datei öffnen']];
   if(id==='n64')actions.push(['webplay:test:n64','Farbtest ohne eigene Datei']);
   if(id==='ps2')return dialog(s.name,'Play! im Browser ist experimentell. Auf schwächeren Geräten kann es ruckeln. ZOCKO öffnet eine eigene Spielansicht mit Rückkehrtaste.',[...actions,['dismiss','Zurück']]);
   const bios=firmware.get(id);
   const required=['a5200','fds','coleco','segacd','pcecd'].includes(id);
   const limit=['snes9x','picodrive'].includes(cores.get(id)[0]);
   const note=id==='n64'?'Der Bildtest zeigt drei Farbbalken in Grün, Blau und Rot.':required?'Für dieses System ist meist ein eigenes BIOS erforderlich.':'Falls dein Spiel ein BIOS benötigt, wähle es zuerst aus.';
   actions.push(['webplay:bios:'+id,bios?'BIOS wechseln':'BIOS wählen']);
   if(bios)actions.push(['webplay:remove:'+id,'BIOS entfernen']);
   actions.push(['dismiss','Zurück']);
   dialog(s.name,engine(id)+' · '+accept(id).split(',').join('  ')+(limit?' · Nur nichtkommerziell':''),
     actions,'<div class="core-info"><strong>'+esc(bios?'BIOS · '+bios.name:note)+'</strong>'+
     '<span>Wähle eine einzelne Datei vom Gerät oder der SD-Karte. Sie bleibt lokal. Beim ersten Start wird der Emulator geladen.</span></div>');
 }
 function action(cmd){
   const [mode,id]=cmd.split(':');
   if(!uses(id))return;
   if(id==='ps2')return location.assign('ps2/');
   if(mode==='test'&&id==='n64'){
     const rom=new Uint8Array(1<<20);
     rom.set(Uint8Array.from(atob(config.n64test),c=>c.charCodeAt(0)));
     close();return portal.play(id,'N64 · Farbtest',new File([rom],'ZOCKO-Test.z64'));
   }
   if(mode==='remove'){firmware.delete(id);return menu(system(id))}
   if(!['file','bios'].includes(mode))return;
   const input=document.createElement('input');
   input.type='file';
   if(mode==='file')input.accept=accept(id);
   input.onchange=()=>{
     const file=input.files?.[0];
     if(!file?.size)return show('Bitte wähle eine Datei mit Inhalt.');
     if(mode==='bios'){
       if(file.size>16*1024*1024)return show('BIOS-Datei zu groß. Wähle eine einzelne Datei bis 16 MiB.');
       firmware.set(id,file);return menu(system(id));
     }
     if(!formats(id).includes(file.name.split('.').pop().toLowerCase()))return show('Unpassende Datei. Erlaubt sind '+accept(id)+'.');
     close();portal.play(id,file.name,file,firmware.get(id));
   };
   input.click();
 }
 function start(a){
   if(!uses(a.system)||!pack.includes(a))return;
   const key=a.id.slice(5);
   close();logged(a.id);
   if(a.system==='ps2')return location.assign('ps2/#'+key);
   const encoded=config.games[key];
   if(!encoded)return show('Das Spiel ist nicht enthalten.');
   const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
   portal.play(a.system,a.name,new File([bytes],key+'.exe'));
 }
 function list(profiles){
   const cards=profiles.map(s=>'<button class="system-card" data-action="retro:system:'+s.id+'">'+
     '<small>'+(uses(s.id)?'Web · '+(s.id==='ps2'?'Testversion':'Emulator'):'Offline')+
     '</small><strong>'+esc(s.name)+'</strong><span>'+esc(uses(s.id)?engine(s.id):'.'+s.ext[0]+' · Spiel öffnen')+'</span></button>').join('');
   return '<div class="tools core-tools"><strong>'+profiles.length+' Systeme im Browser</strong>'+
    btn('retro:system:psx','PS1','plain')+(uses('ps2')?btn('retro:system:ps2','PS2','plain'):'')+btn('retro:system:n64','N64','plain')+btn('retro:system:snes','SNES','plain')+
    btn('portal:licenses','Lizenzen','link')+'</div><div class="grid sysgrid">'+cards+'</div>';
 }
 return {active,uses,engine,menu,action,start,list};
};
