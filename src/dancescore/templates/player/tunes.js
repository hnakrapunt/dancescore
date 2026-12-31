// The Tune key: another tune to dance to, for this listener and for anyone sent the link. The
// dance itself keeps its own, which is the first choice here.
const tuneKey=$('tune'),tuneDialog=/** @type {HTMLDialogElement} */($('tunes')),tuneSaid=$('tune-said');
/** @type {{tunes:Record<string,{title:string,file:string}>,bytesOf:(url:string)=>Promise<Uint8Array>}|null} */
let shelf=null;
const tuneByName=$('tune-name');
tuneByName.onclick=()=>tuneKey.click();
const awaited=/** @type {HTMLElement|null} */(window.frameElement)?.dataset.tunes==='coming';
tuneByName.classList.toggle('awaited',awaited);
tuneByName.hidden=!awaited;
// Clearing a tune that was chosen leaves the dance its default one, if it has one.
const clears=[$('tune-clear'),$('tune-reset')];
for(const clear of clears)clear.onclick=async()=>{
  await chooseTune(ownUrl).catch(error=>sayTune(whyNot(error)));
  if(tuneDialog.open)drawTunes();
};
const ownUrl=dance.tune??'';
let playedUrl=ownUrl,fits={};
const tuneSlug=url=>shelf.tunes[url]?.file.replace(/\.midi?$/,'');
const tuneTitle=url=>shelf.tunes[url]?.title??(url?fileOf(url):'');
async function chooseTune(url){
  try{
    if(!await takeTune(url===ownUrl?music:{title:tuneTitle(url),data:shelf.bytesOf(url)}))return false;
  }catch(error){
    // Asking for this one may have stopped the dance's own from being taken.
    if(!tune && music)ownTune();
    throw error;
  }
  sayTune('');
  playedUrl=url;
  linkedTune=url===ownUrl?'':tuneSlug(url)??url;
  markTuneKey();
  syncLink();
  return true;
}
// Like the speed key, this one takes the accent while it changes the playback. The header names the tune.
function markTuneKey(){
  tuneKey.toggleAttribute('data-changed',playedUrl!==ownUrl);
  tuneByName.hidden=tuneKey.hidden;
  tuneByName.classList.remove('awaited');
  bandstand.classList.toggle('asked',!tuneKey.hidden);
  if(tuneKey.hidden)delete bandstand.dataset.hint;
  else bandstand.dataset.hint=tuneKey.dataset.hint;
  for(const clear of clears){
    clear.hidden=tuneKey.hidden || playedUrl===ownUrl;
    clear.dataset.hint=ownUrl?'Back to the default tune':'Clear tune';
  }
  if(!shelf)return;
  tuneByName.querySelector('span').textContent=playedUrl?tuneTitle(playedUrl):'Choose a tune';
  tuneByName.setAttribute('aria-label',playedUrl?`Tune: ${tuneTitle(playedUrl)}. Choose another`:'Choose a tune');
}
// The page that opened the dance offers its library of tunes, or takes it back.
function offerTunes(given){
  shelf=given;
  tuneKey.hidden=!given;
  markTuneKey();
  if(!given){
    tuneDialog.close();
    if(!linkedTune)return;
    linkedTune='';
    syncLink();
    if(playedUrl!==ownUrl)ownTune();
    playedUrl=ownUrl;
    markTuneKey();
    return;
  }
  if(!linkedTune || playedUrl!==ownUrl)return;
  const url=Object.keys(shelf.tunes).find(url=>tuneSlug(url)===linkedTune)??(isAddress(linkedTune)?linkedTune:null);
  if(!url)return sayTune(message('player.unknown-tune',{name:linkedTune}));
  chooseTune(url).catch(error=>sayTune(message('player.tune-failed',{title:tuneTitle(url),reason:error.message})));
}
const rows=new Map();
let choosing=false;
const tunePicker=listPicker(tuneDialog,{
  draw:()=>{tuneSaid.textContent='';drawTunes();},
  pick:row=>pickTune(row.dataset.url),
});
function rowOf(url){
  if(!rows.has(url)){
    const row=document.createElement('div');
    row.id='tune-'+rows.size;
    row.dataset.url=url;
    row.setAttribute('role','option');
    rows.set(url,row);
  }
  const row=rows.get(url),note=document.createElement('small');
  note.textContent=[url===ownUrl && message('player.own-tune'),url && fits[url]?.noted].filter(Boolean).join(', ');
  row.replaceChildren(tuneTitle(url),note);
  row.setAttribute('aria-selected',url===playedUrl);
  return row;
}
// Those that go with the dance come first, led by its own, and the rest under what is wrong with
// them, the shortest first. Each group is in the order of its titles.
function drawTunes(){
  const typed=tunePicker.typed(),words=tunePicker.words(),begins=url=>plain(tuneTitle(url)).startsWith(words.join(' '))?0:1;
  const found=typed.includes('://')?[typed]:[...new Set([ownUrl,playedUrl,...Object.keys(shelf.tunes)])].filter(Boolean)
    .sort((a,b)=>Number(b===ownUrl)-Number(a===ownUrl) || byTitle(tuneTitle(a),tuneTitle(b)))
    .filter(url=>words.every(word=>plain(tuneTitle(url)).includes(word)));
  if(words.length)found.sort((a,b)=>begins(a)-begins(b));
  const wrong=url=>url===ownUrl?'':fits[url]?.warned??'';
  const groups=Object.entries(Object.groupBy(found,wrong)).sort(([a],[b])=>byTitle(a,b));
  tunePicker.fill(groups.map(([reason,urls])=>[reason,urls.map(rowOf)]),words.length?undefined:rows.get(playedUrl),message('editor.no-choices'));
}
async function pickTune(url){
  if(url && !isAddress(url)){tuneSaid.textContent=message('tune.not-https');return;}
  tuneSaid.textContent=url && !shelf.tunes[url]?message('tune.checking'):'';
  choosing=true;
  try{
    if(!await chooseTune(url))return;
    choosing=false;
    tuneDialog.close();
    // Whoever chooses a tune wants to hear it.
    if(muted)muteMusic();
    else wakeSound();
  }catch(error){
    choosing=false;
    tuneSaid.textContent=whyNot(error);
  }
}
tuneKey.onclick=async()=>{
  tunePicker.open();
  const {tunes,bytesOf}=shelf,ofDance={round:cycle,beat:dance['counts-per-bar']};
  const unread=[...new Set([...Object.keys(tunes),playedUrl])].filter(url=>url && !fits[url]);
  if(!unread.length)return;
  const read=await Promise.all(unread.map(url=>bytesOf(url).then(bytes=>readTune(bytes,dance.tempo)).catch(()=>null)));
  unread.forEach((url,k)=>{if(read[k])fits[url]=fitOf(read[k],read[k].lead,ofDance);});
  if(tuneDialog.open)drawTunes();
};
// Closing gives up a tune that is still being fetched.
tuneDialog.onclose=()=>{
  if(!choosing)return;
  choosing=false;
  tuneTurn++;
  if(!tune && music)ownTune();
};
