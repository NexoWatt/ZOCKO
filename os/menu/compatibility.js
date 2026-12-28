// Minimum RAM (MiB) and installation space (decimal MB) from the respective
// Steam store pages, 2026-12-28. Prefer SteamOS/Linux, otherwise Windows.
// A null size is unknown. A matching amount of memory never proves playability.
window.zockoCompatibility=(()=>{
 const minimum=window.zockoMinimum||{};
 function check(a,profile){
   if(a.localId?.startsWith('waydroid:'))return;
   const id=a.steamId||a.id?.match(/^steam:(\d+)$/)?.[1];
   if(!id)return;
   const meta=minimum[id], cached=profile.requirements?.[id];
   if(!Array.isArray(meta)&&!cached)return;
   const ram=cached?.ramMiB||meta?.[0],storage=cached?.storageMB||meta?.[1];
   const have=a.localId||a.id?.startsWith('steam:');
   const parts=[ram?ram+' MiB RAM':'',storage?storage.toLocaleString('de-DE')+' MB Speicherplatz':''].filter(Boolean);
   const notes=[parts.length?'Steam-Minimum · '+parts.join(' · ')+'.':'Keine eindeutigen Mindestwerte für RAM und Speicherplatz.'];
   const attention=[];
   if(profile.ramMiB>0&&profile.ramMiB<ram){
     // Linux omits reserved pages. A nominal 8 GB board may report less.
     attention.push('RAM prüfen');
     notes.push('Das System meldet '+profile.ramMiB+' MiB nutzbaren RAM. Ein Teil kann reserviert sein.');
   }
   if(!have&&storage&&Number.isFinite(profile.freeMB)&&profile.freeMB<storage){
     attention.push('Platz prüfen');
     notes.push('Auf dem Startmedium sind nur '+profile.freeMB.toLocaleString('de-DE')+' MB frei.');
   }
   if(profile.arch==='arm64'&&profile.steamArm){
     const proton=cached?!cached.linux:a.compatibility;
     if(proton&&!profile.armProton)attention.push('Proton prüfen');
     if(!proton&&!profile.armFex)attention.push('FEX prüfen');
   }
   if(cached?.deck===1&&/Steam Deck/i.test(profile.model))attention.push('Deck prüfen');
   if(attention.length)notes.unshift(attention.join(' · ')+'.');
   notes.push('Grafik, Prozessor und Kompatibilität im Spiel testen.');
   return {note:notes.join(' '),warning:attention[0]};
 }
 return check;
})();
