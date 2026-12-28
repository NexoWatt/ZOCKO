// Minimum RAM (MiB) and installation space (decimal MB) from the respective
// Steam store pages, 2026-12-28. Prefer SteamOS/Linux, otherwise Windows.
// A null size is unknown. A matching amount of memory never proves playability.
window.zockoCompatibility=(()=>{
 const minimum={
   413150:[2048,500],105600:[2560,200],1536610:[256,null],1127400:[1024,200],
   874390:[1024,400],570:[4096,60000],730:[8192,85000],731490:[8192,30000],
   586200:[4096,6000],1794960:[6144,null],2478970:[4096,5000],250180:[1024,500],
   1018010:[4096,800],996580:[4096,40000],1665130:[4096,null],363440:[1024,379],
   1659600:[4096,12000],1018020:[4096,504],1919470:[8192,12000],1240440:[8192,50000],
   1172620:[8192,100000],1672970:[8192,6000]
 };
 function check(a,profile){
   if(a.localId?.startsWith('waydroid:'))return;
   const id=a.steamId||a.id?.match(/^steam:(\d+)$/)?.[1];
   const meta=minimum[id];
   if(!Array.isArray(meta))return;
   const [ram,storage]=meta;
   const have=a.localId||a.id?.startsWith('steam:');
   const notes=['Steam-Minimum · '+ram+' MiB RAM'+(storage?' · '+storage.toLocaleString('de-DE')+' MB Speicherplatz':'')+'.'];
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
     if(a.compatibility&&!profile.armProton)attention.push('Proton prüfen');
     if(!a.compatibility&&!profile.armFex)attention.push('FEX prüfen');
   }
   if(attention.length)notes.unshift(attention.join(' · ')+'.');
   notes.push('Grafik, Prozessor und Kompatibilität im Spiel testen.');
   return {note:notes.join(' '),warning:attention[0]};
 }
 return check;
})();
