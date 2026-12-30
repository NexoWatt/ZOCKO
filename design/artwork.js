/* Each provider's ID identifies a particular edition. No fuzzy matching by title. */
window.ZArt=(()=>{
 const assets=window.ZArtwork;
 delete window.ZArtwork;
 function key(a){
   if(a.kind==='Stream')return a.url?.match(/\/products\/([A-Z0-9]{12})\//)?.[1];
   if(/^steam:[1-9][0-9]{0,9}$/.test(a.id))return a.id.substring(6);
   return a.steamId;
 }
 function image(a){
   if(a.zockoLocal&&a.kind==='ZOCKO')return window.zockoGames?.cover(a.id)||'';
   if(/^win32:[a-f0-9]{32}$/.test(a.id)&&typeof a.winCover==='string'&&/^[a-zA-Z0-9+/]+=*$/.test(a.winCover)){
     return '<img alt="" class="official-cover" src="data:image/jpeg;base64,'+a.winCover+'">';
   }
   const id=key(a);
   if(!id||!Object.hasOwnProperty.call(assets,id))return '';
   const src=assets[id];
   if(!/^(?:data:image\/(?:jpeg|png|webp);base64,|https:\/\/(?:shared.fastly.steamstatic.com|store-images.s-microsoft.com)\/)/.test(src))return '';
   return '<img alt="" class="official-cover" decoding="async" referrerpolicy="no-referrer" data-release="'+id+'" src="'+src.replace(/&/g,'&amp;').replace(/"/g,'&quot;')+'">';
 }
 document.addEventListener('error',e=>{
   if(e.target?.matches?.('img.official-cover'))e.target.remove();
 },true);
 return {image};
})();
