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
// Like the speed key, this one takes the accent while it changes the playback.
const markTuneKey=()=>tuneKey.toggleAttribute('data-changed',playedUrl!==ownUrl);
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
    markTuneKey();
    return;
  }
  if(!linkedTune || playedUrl!==ownUrl)return;
  const url=Object.keys(shelf.tunes).find(url=>tuneSlug(url)===linkedTune)??(isAddress(linkedTune)?linkedTune:null);
  if(!url)return sayTune(message('player.unknown-tune',{name:linkedTune}));
  chooseTune(url).catch(error=>sayTune(message('player.tune-failed',{title:tuneTitle(url),reason:error.message})));
}
// The focus stays in the search. One tune is marked: the one playing, or the best match as words are
// typed, until the arrows or the mouse move the mark. Enter or a press takes the tune.
const rows=new Map();
let shown=[],markedUrl='',moved=false,choosing=false;
const plain=text=>text.normalize('NFD').replace(/[\p{M}'’]/gu,'').toLowerCase();
const terms=()=>plain(tuneSearch.value).split(/\s+/).filter(Boolean);
function markTune(url){
  markedUrl=url;
  for(const [each,row] of rows)row.classList.toggle('at',each===url);
  const row=shown.includes(url)?rows.get(url):null;
  row?.scrollIntoView({block:'nearest'});
  if(row)tuneSearch.setAttribute('aria-activedescendant',row.id);
  else tuneSearch.removeAttribute('aria-activedescendant');
}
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
// Those that go with the dance come first, and the rest under what is wrong with them.
function drawTunes(){
  const typed=tuneSearch.value.trim(),words=terms(),begins=url=>plain(tuneTitle(url)).startsWith(words.join(' '))?0:1;
  const found=typed.includes('://')?[typed]:[...new Set([ownUrl,playedUrl,...Object.keys(shelf.tunes)])]
    .filter(url=>words.every(word=>plain(tuneTitle(url)).includes(word)));
  if(words.length)found.sort((a,b)=>begins(a)-begins(b));
  const wrong=url=>url===ownUrl?'':fits[url]?.warned??'';
  const groups=Object.entries(Object.groupBy(found,wrong)).sort(([a],[b])=>Number(a!=='')-Number(b!==''));
  shown=groups.flatMap(([,urls])=>urls);
  tuneList.replaceChildren(...groups.flatMap(([reason,urls])=>[
    ...(reason?[Object.assign(document.createElement('h3'),{role:'presentation',textContent:reason})]:[]),...urls.map(rowOf)]));
  if(!shown.length)tuneList.append(Object.assign(document.createElement('p'),{textContent:message('editor.no-choices')}));
  markTune(moved && shown.includes(markedUrl)?markedUrl:words.length?shown[0]:playedUrl);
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
  tuneSearch.value=tuneSaid.textContent='';
  moved=false;
  tuneDialog.showModal();
  drawTunes();
  // A touch screen would raise its keyboard over the list.
  (matchMedia('(hover:hover) and (pointer:fine)').matches?tuneSearch:tuneList).focus({preventScroll:true});
  rows.get(playedUrl).scrollIntoView({block:'center'});
  const {tunes,bytesOf}=shelf,ofDance={round:cycle,beat:dance['counts-per-bar']};
  const unread=[...new Set([...Object.keys(tunes),playedUrl])].filter(url=>url && !fits[url]);
  if(!unread.length)return;
  const read=await Promise.all(unread.map(url=>bytesOf(url).then(bytes=>readTune(bytes,dance.tempo)).catch(()=>null)));
  unread.forEach((url,k)=>{if(read[k])fits[url]=fitOf(read[k],read[k].lead,ofDance);});
  if(tuneDialog.open)drawTunes();
};
tuneSearch.oninput=()=>{
  tuneSaid.textContent='';
  moved=false;
  drawTunes();
};
const rowAt=target=>/** @type {Element} */(target).closest('[role=option]');
tuneList.onclick=({target})=>{
  const row=/** @type {HTMLElement} */(rowAt(target));
  if(row)pickTune(row.dataset.url);
};
// The list moves under a mouse that is still, which does not take the mark.
tuneList.onpointermove=({target,pointerType,movementX,movementY})=>{
  const row=/** @type {HTMLElement} */(rowAt(target));
  if(!row || pointerType!=='mouse' || !(movementX||movementY) || row.dataset.url===markedUrl)return;
  moved=true;
  markTune(row.dataset.url);
};
// A press beside the search leaves the typing where it is.
tuneDialog.onmousedown=event=>{if(event.target!==tuneSearch && event.target!==tuneList)event.preventDefault();};
tuneDialog.querySelector('button').onclick=()=>tuneDialog.close();
// Closing gives up a tune that is still being fetched.
tuneDialog.onclose=()=>{
  if(!choosing)return;
  choosing=false;
  tuneTurn++;
  if(!tune && music)ownTune();
};
tuneDialog.onkeydown=event=>{
  const {key,target}=event;
  if(event.isComposing || target instanceof HTMLButtonElement)return;
  // Typing goes to the search from anywhere in the box.
  if(target!==tuneSearch && key.length===1 && !event.metaKey && !event.ctrlKey)return tuneSearch.focus();
  if(key==='Enter'){if(shown.includes(markedUrl))pickTune(markedUrl);}
  else if(key==='ArrowDown'||key==='ArrowUp'){
    moved=true;
    markTune(shown[Math.max(0,Math.min(shown.length-1,shown.indexOf(markedUrl)+(key==='ArrowDown'?1:-1)))]);
  }else return;
  event.preventDefault();
};
