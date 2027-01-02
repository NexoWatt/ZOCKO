/* Catalogue art is matched by edition, never by title. The small illustrated
   backplates are local drawings, shared even on very large ROM shelves. */
window.ZArt=(()=>{
 const assets=window.ZArtwork||{};
 delete window.ZArtwork;
 let onlineSteam=false;
 try{onlineSteam=localStorage.getItem('zocko.steamArtwork.online.v1')==='true'}catch{}
 function steamEnabled(value){
   if(typeof value==='boolean')onlineSteam=value;
   return onlineSteam;
 }
 const validSteam=id=>typeof id==='string'&&/^[1-9][0-9]{0,9}$/.test(id)&&Number(id)<4294967295;
 const validXbox=id=>typeof id==='string'&&/^[A-Z0-9]{12}$/.test(id);
 const validLuna=id=>typeof id==='string'&&/^[A-Z0-9]{10}$/.test(id);
 const xboxArt=/^https:\/\/store-images\.s-microsoft\.com\/image\/apps\.[a-zA-Z0-9.-]{8,200}\?(?:w=600&h=338|w=480&h=(?:270|480))&q=85$/;
 const lunaArt=/^https:\/\/m\.media-amazon\.com\/images\/I\/[a-zA-Z0-9+_-]{5,64}\._SX480_\.(?:png|jpg)$/;
 const cloudArt=(id,url)=>typeof url==='string'&&
   ((validXbox(id)&&xboxArt.test(url))||(validLuna(id)&&lunaArt.test(url)));
 // Let Chromium reuse recently displayed provider art on Home. Never initiate
 // a new provider lookup there, or persist the user's viewing history.
 const shown=new Map();
 const steamURL=id=>'https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/'+id+'/header.jpg';
 function key(a){
   if(a.provider==='luna')return validLuna(a.productId)?a.productId:'';
   if(a.kind==='Stream'||a.provider==='xbox'){
     if(validXbox(a.productId))return a.productId;
     if(typeof a.url!=='string')return '';
     const match=a.url.match(/^https:\/\/(?:play|www)\.xbox\.com\/(?:[a-z]{2}-[a-z]{2}\/)?(?:play\/)?(?:products\/([A-Z0-9]{12})(?:\/[a-zA-Z0-9_-]+)?|games\/(?:[a-zA-Z0-9_-]+\/)?([A-Z0-9]{12}))\/?$/);
     return match&&(match[1]||match[2]);
   }
   if(a.provider)return '';
   const id=a.id.startsWith('steam:')?a.id.slice(6):a.steamId;
   return validSteam(id)?id:'';
 }
 function source(a,id,providerURL){
   if(!id)return '';
   const cloud=a.provider==='luna'||a.provider==='xbox'||a.kind==='Stream';
   if(a.provider!=='luna'&&Object.prototype.hasOwnProperty.call(assets,id)){
     const src=assets[id];
     if(typeof src!=='string')return '';
     if(/^data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}$/.test(src))return src;
     if(validSteam(id))return (!a.coverLocal||onlineSteam)&&src===steamURL(id)?src:'';
     if(!a.coverLocal&&validXbox(id)&&xboxArt.test(src))return src;
   }
   if(cloud){
     if(!a.coverLocal&&cloudArt(id,providerURL))return providerURL;
     return shown.get(id)||'';
   }
   // The optional Steam lookup never sends a library title, path or local identifier.
   return onlineSteam&&a.id==='steam:'+id&&validSteam(id)?steamURL(id):'';
 }

 // SVG definitions contain only authored geometry. The palette and orientation
 // vary deterministically by stable game ID; no player text enters the markup.
 const pine='<path d="M0 -43l9 18H5l10 14H9L19 0H-19l10-11h-6l10-14h-4Z"/>';
 const trees=[[15,144,2.1],[38,148,1.25],[76,158,1.7],[95,158,.9],[315,155,1.75],[341,151,2.25]];
 const ridge='<path fill="#14204c" opacity=".48" d="M0 92l46-48 38 25 37-41 62 56 40-30 30 18 42-38 65 34v152H0Z"/>';
 const sky='<path fill="#ffffff" opacity=".48" d="M-8 39h43l13 3h54l-14 3H0Zm247 23h72l8 3h47v4H268l-8-3h-18Z"/>';
 const scenes=[
   // Alpine dusk
   sky+ridge+`
   <path fill="#fff5df" d="M50 131l66-50 26 6 59-66 63 84 26-11 53 60H50Z"/>
   <path fill="#23345d" d="M0 125l116-44-11 16 24-7 12 4 34-28-15 29 41-74 6 43 12 3 6 14 9-6 28 33 28-14 70 53v73H0Z"/>
   <path fill="#162448" d="M0 98l49-20 99 70 56-23 32 6 124-55v144H0Z"/>
   <path fill="#ffb778" d="M97 149h162l-90 6 22 5-109 21 32-19-40-7Z"/>
   <path fill="#0b1633" d="M0 118l104 26 22 42 57 8 177-83v109H0Z"/>
   <g fill="#0b1633">`+trees.map(([x,y,s])=>'<g transform="translate('+x+' '+y+') scale('+s+')">'+pine+'</g>').join('')+'</g>',
   // Desert highway
   sky+ridge+`
   <path fill="#182138" opacity=".8" d="M0 16h47l6 27h17l6 39 15 14h37l7 10h130l13-16 7-53h33l7 26 35-6v163H0Z"/>
   <path fill="#101426" d="M0 46l44 53 92 14 30 3h30l118-26 46-22v152H0Z"/>
   <path fill="#ff8448" d="M0 105l176 12L0 132v-6l149-9-149-8zm360-15v5l-159 21 159-4v7l-181-3Z"/>
   <path fill="#374268" d="M-40 220l210-104h21l235 104Z"/>
   <path fill="#faeeaf" d="M61 220l114-104h2l-94 104Zm174 0-48-104h2l68 104Z"/>
   <g transform="translate(178 110) rotate(-8)">
   <path fill="#0b1021" d="M-78 3l8-21 24-8 18-21h52l26 17 20 3 9 23-5 22H60l-3-7H-46l-4 12h-20Z"/>
   <path fill="#5a91b5" d="M-39-29l14-15h47l20 12Z"/>
   <path fill="#f3e7c7" d="M-39-29l14-15h36l-31 6-7 10ZM-61-18l111-5-42 5Z"/>
   <path fill="#ff4f57" d="M-70-11h46l4 9-50-3ZM12-12l49-4-3 8-47 4Z"/>
   <path stroke="#fffcd6" stroke-width="2" d="M-69-10h41m42 0 42-4"/>
   </g>`,
   // Deep space
   `<path fill="#fff" d="M68 34h2v2h-2zM175 15h3v3h-3zM106 13h2v2h-2zM232 104h3v3h-3zM315 87h3v3h-3zM212 30h2v2h-2zM279 18h4v4h-4zM43 69h3v3h-3zM124 45h2v2h-2zM154 61l2-7 2 7 6 2-6 1-2 7-2-7-7-1Z"/>
   <circle cx="238" cy="33" r="48" fill="#12173b"/>
   <path fill="#ffe8b7" d="M193 17a48 48 0 0 1 92 24 48 48 0 0 0-92-24Z"/>
   <path fill="#fff4b9" d="M193 48Q103 98 232 51T291 18Q371 6 236 60T193 48Z"/>
   <path fill="#ffbeb1" d="M0 154l146-48 24 10L0 180Zm0-42 132-21 9 6L0 127Z"/>
   <path fill="#171c3a" d="M99 77l39 10 69-22-21 22 84-10-25 16-67 13-38 40-14 2 14-36-40-11 22-6Z"/>
   <path fill="#defaff" d="M104 79l37 9 61-20-24 18-39 6Zm35 19 131-21-84 23Zm4 16 35-8-37 33Z"/>
   <path fill="#47e4ff" d="M145 99l83-14-42 9Zm-33 5 31 8-3 4Z"/>`,
   // Citadel
   sky+ridge+`
   <path fill="#19264a" d="M0 100l49-19 39 29 49-9V73h13v17h14V43h19v41h14v-26h16v16h26V47h16v62l25-13 80-19v143H0Z"/>
   <path fill="#0e1936" d="M135 73l8-23 10 23Zm25-30 14-38 13 38Zm33 15 12-29 12 29Zm42-11 12-28 12 28Z"/>
   <path fill="#fc7866" d="M174 7V0h19l-7 5ZM247 21V9l25 6Z"/>
   <path fill="#fff6ac" d="M170 52h4v13h-4zm33 13h4v9h-4zm42-11h4v10h-4zm-69 36h5v9h-5zm47-8h5v11h-5z"/>
   <path fill="#101936" d="M0 112q100 7 142-18l38 21 85-22 95 13v114H0Z"/>
   <path fill="#e2ecfe" opacity=".6" d="M-10 118l148 2-30 6h69l-187 12Zm380-12-99 4 12 3-81 19 168-12Z"/>`,
   // Sailboat
   sky+`
   <path fill="#213157" opacity=".5" d="M0 92l51-23 62 50h139l108-52v63H0Z"/>
   <path fill="#0d2943" d="M0 127l119-9 68 6 173-14v110H0ZM83 113l135-6 53-18-33 38-134 6Z"/>
   <path fill="#f8eeaf" d="M146 87l43-69v81Zm49-56 49 58-49 10ZM112 95l50-53-27 56Z"/>
   <path fill="#fffdf3" d="M189 17l-26 70 26 12Zm6 14 36 58-36 10Z"/>
   <path fill="#0e1937" d="M189 6h6v108h-6zM164 39l-37 66h-4Z"/>
   <path fill="#f96c4b" d="M192 7l29 4-29 10Z"/>
   <path fill="#fff8d6" d="M37 134l119-5-67 8Zm121 7 56-8-5 3 61-4-53 9ZM10 152l166-5-29 6Zm242-30 90-7-33 7Z"/>
   <path fill="#111934" d="M60 48q8-2 13 4 3-9 12-9-10 5-11 13Zm13-15q8-1 12 4 2-7 10-7-9 5-9 12Z"/>`,
   // City lights
   `<path fill="#fff" opacity=".65" d="M0 4l179 69L0 24Zm360 9L219 97 360 44Z"/>
   <path fill="#1d2142" opacity=".6" d="M0 62h28V41h36v34h25V67h21v28h36V61h27v18h74V42h41v28h24V38h48v182H0Z"/>
   <path fill="#101939" d="M0 49h32v39h26v27h19V56h29v32h61V45h13L188 0l6 45h8v64h21V72h35v51h13V30h22v69h20V55h47v165H0Z"/>
   <path fill="#ff887a" d="M82 61h5v46h-5zm91-10h24v4h-24zm58 21h7v31h-7zm44-37h9v7h-9zm0 12h9v7h-9zm74 10h7v48h-7z"/>
   <path fill="#95f4ff" d="M9 49h7v59H9zm77 7h20v4H86zm96 4h12v8h-12Zm0 13h12v8h-12zm88 18h32v4h-32zm43-27h28v4h-28zm0 9h28v4h-28z"/>
   <path fill="#252946" d="M0 110l299 24 61-2v58L0 151Z"/>
   <path fill="#fc766c" d="M0 113l317 21L0 121Zm360 25L0 148v-12Z"/>
   <path fill="#cbfbff" d="M0 123l213 6L0 132Zm360 21-225 15 225-3Z"/>`,
   // Under the floodlights
   `<path fill="#191f3d" d="M0 60Q180 140 360 60V220H0Z"/>
   <path fill="none" stroke="#88cdff" stroke-width="3" stroke-dasharray="4,3" d="M0 72Q180 152 360 72M0 81Q180 161 360 81"/>
   <path fill="#f3fefa" d="M37 18l49 11-2 13-50-11Zm286 0-49 11 2 13 50-11Z"/>
   <path fill="#fff" opacity=".27" d="M34 31l50 11 165 103H42Zm292 0-50 11L111 145h207Z"/>
   <path fill="#417573" d="M0 127Q180 140 360 127V220H0Z"/>
   <path stroke="#e1ffed" stroke-width="3" fill="none" d="M48 220l84-87h122l98 87m-249-60h178"/>
   <g transform="translate(178 79) rotate(15)">
    <circle r="55" fill="#accdea"/><circle cx="-5" cy="-6" r="48" fill="#f8fedf"/>
    <path fill="#142143" d="M-31-45l25-10 15 3-10 8-20 1ZM-31-1l21-17 22 17-8 22h-28ZM28-25l9-5 12 11 4 20-9 3-13-11ZM-53-4l11-12 1-15-9 8Zm8 34 19 3 21 17-8 8-19-7Zm62 18 2-17 22-12 8 4-11 17Z"/>
    <path stroke="#142143" fill="none" stroke-width="3" d="M-11-46v35m-34-7 17 20m34 0 25-16m-11 48L1 16m-32 19 9-17"/>
   </g>`,
   // Floating islands
   sky+`<path fill="#f5fdff" opacity=".74" d="M0 74q22-41 37-6t26 9q20-16 29 9H0Zm226-15q9-22 28-17 24-54 57 3 28-23 49 14Z"/>
   <path fill="#354275" d="M0 139l36 4 26-18 17 66 44 14 42-46 12 14 26-34 74 40 71-91 12 8v124H0Z"/>
   <path fill="#253658" d="M0 93h97l-8 33-17 8-17 40-15-19-40-7Zm117-19h93l-11 28-14 3-10 21-10 15-15-27-21-9Zm118 20h125v69l-41 15-18-32-37-4Z"/>
   <path stroke="#98ef7a" stroke-width="10" d="M0 93h97m20-19h93m25 20h125"/>
   <path stroke="#fef29a" stroke-width="7" fill="none" d="M88 60a7 10 0 1 1 1 0m28-19a7 10 0 1 1 1 0m32-8a7 10 0 1 1 1 0"/>
   <path fill="#d9faff" d="M37 90h25L51 195H38Zm221 2h13l9 80h-9Z"/>
   <path fill="#1b4e56" d="M280 89l16-25h-9l14-25h-6l12-21 12 21h-6l14 25h-10l16 25Z"/>`,
   // Flight over the ridge
   sky+ridge+`
   <path fill="#19284b" d="M0 91l51-26 113 89 36-32 44 13 116-72v157H0Z"/>
   <path fill="#edf8ff" opacity=".73" d="M0 107l125-29 3 4L0 123Zm0 58 111-57 9 2L0 183Z"/>
   <g transform="translate(175 82) rotate(-17)">
    <path fill="#f0faef" d="M-89 2l-15-31 13 1 23 22h50l-45-53h18L23-6l58 1q36 7 11 12L27 10l-69 45h-19l45-46-50-2-29 12h-12Z"/>
    <path fill="#243965" d="M-77 3l172 1-70 6-67 45h-19L-16 9l-51-2-29 12h-11Z"/>
    <path fill="#ff6752" d="M-89 2l-15-31 13 1 23 22ZM-61 55l12-14h28l-21 14Z"/>
   </g>`
 ];
 const palettes=['flame','lagoon','violet','mint','gold','berry'];
 const themes=[/mountain|alpin|snow|winter|weihnacht|ski\b|survival/i,/race|racing|rennen|rally|asphalt|kart|auto\b|forza|speed/i,
   /space|star|orbit|weltraum|galax|halo/i,
   /castle|burg\b|knight|dungeon|fantasy|empire|strateg|schloss|ritter/i,
   /sea\b|ocean|pirat|sail|segel|schiff|insel|island/i,/city|stadt|skate|metro|cyber|street|precinct|warzone/i,
   /football|fu[ßs]+ball|soccer|fifa|sports fc/i,/jump|platform|familie|digging|adventure|abenteuer|arcade/i,
   /flight|flieger|pilot|jet\b/i];
 function shape(g){
   const text=[g.name,g.genre,g.subtitle].join(' ').slice(0,320);
   const id=String(g.productId||g.id||text).slice(0,200);
   let hash=5381;
   for(let i=0;i<id.length;i++)hash=(Math.imul(hash,33)^id.charCodeAt(i))>>>0;
   const theme=themes.findIndex(pattern=>pattern.test(text));
   return [theme<0?hash%scenes.length:theme,palettes[(hash>>>8)%palettes.length],hash&16384];
 }
 // Reuse nine cached vector backgrounds. A card adds just one decorative
 // element regardless of how many paths the scene contains.
 const sheets=document.createElement('style');
 sheets.textContent=scenes.map((scene,i)=>{
   const svg='<svg xmlns="http://www.w3.org/2000/svg" width="360" height="220" viewBox="0 0 360 220">'+scene+'</svg>';
   return '.gp-scene-'+i+'{--gp-scene:url("data:image/svg+xml,'+encodeURIComponent(svg)+'")}';
 }).join('\n');
 document.head.append(sheets);
 function poster(a){
   const [scene,color,mirror]=shape(a);
   return '<span class="game-poster gp-scene-'+scene+' gp-'+color+(mirror?' gp-mirror':'')+'" aria-hidden="true"></span>';
 }
 function image(a,providerURL){
   if(!a||typeof a.id!=='string')return '';
   if(a.zockoLocal&&a.kind==='ZOCKO')return poster(a)+(window.zockoGames?.cover(a.id)||'');
   if(/^win32:[a-f0-9]{32}$/.test(a.id)){
     const src=a.winCover;
     return poster(a)+(typeof src==='string'&&src.length<=2800000&&/^[a-zA-Z0-9+/]+={0,2}$/.test(src)?
       '<img alt="" class="official-cover" decoding="async" src="data:image/jpeg;base64,'+src+'">':'');
   }
   const id=key(a),src=source(a,id,providerURL);
   if(!src)return a.isGame||a.provider||['Stream','Titel','Spiel','Offline'].includes(a.kind)||id?poster(a):'';
   const lazy=a.id.startsWith('steam:')||a.provider||document.documentElement?.hasAttribute('data-intel-compact')?' loading="lazy"':'';
   return poster(a)+'<img alt="" class="official-cover"'+lazy+' decoding="async" referrerpolicy="no-referrer" data-release="'+id+'" src="'+src.replace(/&/g,'&amp;')+'">';
 }
 document.addEventListener('load',e=>{
   const img=e.target,id=img?.dataset?.release;
   if(!id||!img.matches('img.official-cover')||!cloudArt(id,img.src))return;
   shown.delete(id);
   shown.set(id,img.src);
   if(shown.size>12)shown.delete(shown.keys().next().value);
 },true);
 document.addEventListener('error',e=>{
   const img=e.target,id=img?.dataset?.release;
   if(img?.matches?.('img.official-cover,img.zocko-cover')){
     if(id&&shown.get(id)===img.src)shown.delete(id);
     img.remove();
   }
 },true);
 return {image,poster,steamEnabled};
})();
