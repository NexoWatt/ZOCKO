// The local and Store views share the backend catalogue and the same installer.
// Never infer entitlement from browser state or accept a URL from a web page.
window.zockoGameStore=async tier=>{
 if(!['free','premium'].includes(tier))return;
 const paid=tier==='premium', title=paid?'Premium-Spiele':'Kostenlose Spiele';
 const close=['dismiss','Schließen'];
 const panel=(note,options)=>{
   dialog(title,note,options);
   modal.firstChild.classList.add('local-games','zs-list');
 };
 panel('Spielangebot wird geladen …',[close]);
 const opening=modal.firstChild;
 let status;
 try{status=await hostAPI('os',{action:'native-status'})}catch{}
 if(modal.hidden||modal.firstChild!==opening)return;
 if(!status?.ok||!Array.isArray(status.games))
   return panel('Das Spielangebot ist gerade nicht erreichbar.',[['localstore:'+tier,'Erneut versuchen'],close]);
 const entries=status.games.filter(g=>g.source==='ZOCKO'&&/^[a-z0-9_-]{1,48}$/.test(g.id)&&
   (paid?g.premiumRequired===true:g.freeGame===true&&!g.premiumRequired));
 const options=entries.map(g=>{
   const state=paid&&!g.entitled?'Premium erforderlich':g.updateAvailable?'Update auf '+g.version:
     g.installed?'Installiert':g.available?'Installieren':'Details';
   return ['games:native:'+g.id,g.name+' · '+state];
 });
 if(paid){
   options.push(['premium:home','Premium ansehen'],['localstore:free','Kostenlose Spiele']);
 }else{
   options.push(['games:linux','Linux-Spiele'],['games:ports','PortMaster'],['localstore:premium','Premium-Spiele']);
 }
 const message=paid&&!entries.length?'Noch keine Premium-Spiele veröffentlicht. Die kostenlosen Spiele kannst du schon installieren.':
   'Auf diesem Gerät sind '+status.free+' MiB frei. Installierte Spiele findest du in der Bibliothek.';
 panel(message,[...options,close]);
 window.zockoGames.coverList();
};
