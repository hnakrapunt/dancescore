// The Tune key: another tune to dance to, for this listener and for anyone sent the link. The
// dance itself keeps its own, which is the first choice here.
const tuneKey=$('tune'),tuneDialog=/** @type {HTMLDialogElement} */($('tunes')),tuneList=$('tune-list'),tuneSaid=$('tune-said');
const tuneSearch=/** @type {HTMLInputElement} */($('tune-search'));
/** @type {{tunes:Record<string,{title:string,file:string}>,bytesOf:(url:string)=>Promise<Uint8Array>}|null} */
let shelf=null;
const ownUrl=dance.tune??'';
let playedUrl=ownUrl,fits={};
const tuneSlug=url=>shelf.tunes[url]?.file.replace(/\.midi?$/,'');
const tuneTitle=url=>shelf.tunes[url]?.title??(url?fileOf(url):'No tune');
async function chooseTune(url){
  try{
    if(!await takeTune(url===ownUrl?music:{title:tuneTitle(url),data:shelf.bytesOf(url)}))return;
  }catch(error){
    // Asking for this one may have stopped the dance's own from being taken.
    if(!tune && music)ownTune();
    throw error;
  }
  sayTune('');
  playedUrl=url;
  linkedTune=url===ownUrl?'':tuneSlug(url)??url;
  syncLink();
}
// The page that opened the dance offers its library of tunes, or takes it back.
function offerTunes(given){
  shelf=given;
  tuneKey.hidden=!given;
  if(!given){
    tuneDialog.close();
    if(!linkedTune)return;
    linkedTune='';
    syncLink();
    if(playedUrl!==ownUrl)ownTune();
    playedUrl=ownUrl;
    return;
  }
  if(!linkedTune || playedUrl!==ownUrl)return;
  const url=Object.keys(shelf.tunes).find(url=>tuneSlug(url)===linkedTune)??(isAddress(linkedTune)?linkedTune:null);
  if(!url)return sayTune(message('player.unknown-tune',{name:linkedTune}));
  chooseTune(url).catch(error=>sayTune(message('player.tune-failed',{title:tuneTitle(url),reason:error.message})));
}
// Those that go with the dance come first, and the rest under what is wrong with them.
function drawTunes(){
  const typed=tuneSearch.value.trim(),terms=typed.toLowerCase().split(/\s+/).filter(Boolean);
  const known=Object.keys(shelf.tunes).sort((a,b)=>tuneTitle(a).localeCompare(tuneTitle(b)));
  const all=[...new Set([ownUrl,playedUrl,...known])];
  const found=typed.includes('://')?[typed]:all.filter(url=>terms.every(term=>tuneTitle(url).toLowerCase().includes(term)));
  const wrong=url=>url===ownUrl?'':fits[url]?.warned??'';
  const reasons=[...new Set(['',...found.map(wrong)])];
  const at=/** @type {HTMLElement} */(document.activeElement)?.dataset.url;
  tuneList.replaceChildren(...reasons.flatMap(reason=>{
    const items=found.filter(url=>wrong(url)===reason).map(url=>{
      const item=document.createElement('button'),note=document.createElement('small');
      item.dataset.url=url;
      note.textContent=[url===ownUrl && message('player.own-tune'),url && fits[url]?.noted].filter(Boolean).join(', ');
      item.append(tuneTitle(url),note);
      if(url===playedUrl)item.setAttribute('aria-current','true');
      return item;
    });
    const heading=Object.assign(document.createElement('h3'),{textContent:reason});
    return reason && items.length?[heading,...items]:items;
  }));
  if(!found.length)tuneList.append(Object.assign(document.createElement('p'),{textContent:message('editor.no-choices')}));
  if(at!==undefined)tuneItems().find(({dataset})=>dataset.url===at)?.focus();
}
const tuneItems=()=>[...tuneList.querySelectorAll('button')];
async function pickTune(url){
  if(url && !isAddress(url)){tuneSaid.textContent=message('tune.not-https');return;}
  tuneSaid.textContent='';
  try{
    await chooseTune(url);
    tuneDialog.close();
    // Whoever chooses a tune wants to hear it.
    if(muted)muteMusic();
    else wakeSound();
  }catch(error){tuneSaid.textContent=whyNot(error);}
}
tuneKey.onclick=async()=>{
  tuneSearch.value=tuneSaid.textContent='';
  drawTunes();
  tuneDialog.showModal();
  const current=tuneItems().find(item=>item.ariaCurrent);
  // A touch screen would raise its keyboard over the list.
  (matchMedia('(hover:hover) and (pointer:fine)').matches?tuneSearch:current)?.focus({preventScroll:true});
  current?.scrollIntoView({block:'center'});
  const {tunes,bytesOf}=shelf,ofDance={round:cycle,beat:dance['counts-per-bar']};
  fits=Object.fromEntries(await Promise.all([...new Set([...Object.keys(tunes),playedUrl])].map(async url=>{
    const read=await Promise.resolve(url && bytesOf(url)).then(bytes=>bytes && readTune(bytes,dance.tempo)).catch(()=>null);
    return [url,read && fitOf(read,read.lead,ofDance)];
  })));
  if(tuneDialog.open)drawTunes();
};
tuneSearch.oninput=()=>{tuneSaid.textContent='';drawTunes();};
tuneList.onclick=({target})=>{
  const item=/** @type {Element} */(target).closest('button');
  if(item)pickTune(item.dataset.url);
};
tuneDialog.querySelector('button').onclick=()=>tuneDialog.close();
tuneDialog.onkeydown=event=>{
  const items=tuneItems(),at=items.indexOf(/** @type {Found} */(document.activeElement));
  if(event.key==='Enter' && event.target===tuneSearch && tuneSearch.value.trim() && items.length)pickTune(items[0].dataset.url);
  else if(event.key==='ArrowDown')items[Math.min(items.length-1,at+1)]?.focus();
  else if(event.key==='ArrowUp')(items[at-1]??tuneSearch).focus();
  else return;
  event.preventDefault();
};
