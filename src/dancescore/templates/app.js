const $ = id => document.getElementById(id);
const frame = /** @type {Found & HTMLIFrameElement} */($('player'));
document.addEventListener('gesturestart',e=>e.preventDefault(),{passive:false});
document.addEventListener('wheel',e=>{
  if(e.ctrlKey || e.metaKey)e.preventDefault();
},{passive:false});
// These buttons move into the player's header with the dance, so they are held here by name.
const fileTools=$('file-tools'), reconnect=$('reconnect'), editButton=$('edit');
let generation = 0;
// The offline file embeds the library, the player and the compiler. The website serves its
// library dances already compiled, and fetches the compiler only for a visitor's own file or link.
const offline = $('offline');
const embedded=JSON.parse($('catalog').textContent);
const hosted=!embedded;
const libraryPath=new URL('.',location.href).pathname;
// The site keeps no say over caching: a browser may reuse this page for ten minutes, and a
// restored tab for far longer. So the page asks which build is current and reloads once if it is old.
const build=offline.dataset.build;
let checkingBuild=false;
async function refreshStaleBuild(){
  // A file opened from this device may need permission again after a reload, so leave it be.
  if(!build || checkingBuild || new URLSearchParams(location.search).has('dance'))return;
  checkingBuild=true;
  try{
    const response=await fetch(libraryPath+'build.txt',{cache:'no-store',signal:AbortSignal.timeout(5000)});
    const latest=response.ok?(await response.text()).trim():'';
    // Nor is a dance taken away from whoever is editing it.
    if(!latest || latest===build || editing || sessionStorage.getItem('dancescore.reloaded')===latest)return;
    sessionStorage.setItem('dancescore.reloaded',latest);
    // Refresh the cached copy first, for browsers whose reload would reuse it.
    await fetch(location.href,{cache:'reload'});
    location.reload();
  }catch{ // Offline, or storage is unavailable: keep the page that is here.
  }finally{checkingBuild=false;}
}
refreshStaleBuild();
addEventListener('pageshow',e=>{if(e.persisted)refreshStaleBuild();});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshStaleBuild();});
const scorePath=slug=>libraryPath+encodeURIComponent(slug);
// Where the library lives: the site's root, or this file with nothing after its name.
const libraryAddress=new URL(hosted?libraryPath:location.pathname,location.href).href;
const toLibrary=()=>location.assign(libraryAddress);
let catalog=embedded?.scores;
// The library of tunes: the title and file of each, by its address.
let tuneLibrary;
function tunes(){
  tuneLibrary??=embedded?Promise.resolve(embedded.tunes)
    :fetch('tunes/index.json',{cache:'no-cache',signal:AbortSignal.timeout(10000)}).then(response=>{
      if(!response.ok)throw Error(message('app.file-failed',{name:'tunes/index.json',status:response.status}));
      return response.json();
    }).catch(error=>{tuneLibrary=null;throw error;});
  return tuneLibrary;
}
// The bytes of a tune, kept once read: the app's own copy of one in its library.
const tuneBytes=new Map();
function bytesOf(url){
  if(!tuneBytes.has(url))tuneBytes.set(url,tunes().catch(()=>/** @type {Record<string,any>} */({})).then(library=>{
    const known=library[url];
    return known?.data?Uint8Array.from(atob(known.data),letter=>letter.charCodeAt(0))
      :fetchTune(known?'tunes/'+encodeURIComponent(known.file):url);
  })
    .catch(error=>{tuneBytes.delete(url);throw error;}));
  return tuneBytes.get(url);
}
// A dance's tune as the player takes it, if it is one of the library's.
async function musicOf({tune,'lead-in':lead}){
  const known=tune && (await tunes())[tune];
  return known && {title:known.title,'lead-in':lead,data:await bytesOf(tune)};
}
const loading=$('loading');
loading.oncancel=e=>e.preventDefault();
// The player is one fixed page for every dance, with the look of this one. The website fetches it once.
let playerPage;
function loadPlayer() {
  playerPage ??= (hosted
    ? fetch(offline.dataset.player).then(response=>{
        if(!response.ok)throw Error(message('app.player-failed'));
        return response.text();
      })
    : Promise.resolve(JSON.parse($('player-page').textContent)))
    .then(page=>page.replace('/* __THEME__ */',()=>$('theme').textContent));
  playerPage.catch(()=>{playerPage=null;});
  return playerPage;
}
// Most dances are ready at once, so the player simply appears. The loading screen shows only
// when one takes longer, such as a visitor's own file while the compiler starts.
let slow;
function startLoading() {
  endReveal();
  loadPlayer();
  $('notice').textContent='';
  $('loading-name').textContent='';
  document.documentElement.classList.add('opening');
  clearTimeout(slow);
  if(!loading.open)slow=setTimeout(()=>loading.showModal(),400);
}
function stopLoading() {
  clearTimeout(slow);
  document.documentElement.classList.remove('opening');
  loading.close();
}
// Preview common one-line titles while Python starts. The compiler owns YAML parsing.
function previewTitle(text) {
  const value=text?.match(/^\uFEFF?title[ \t]*:[ \t]+(.+)$/m)?.[1].trim();
  if(!value)return '';
  const quoted=value.match(/^('(?:[^']|'')*'|"(?:[^"\\]|\\.)*")[ \t]*(?:#.*)?$/);
  if(quoted){
    const title=quoted[1];
    if(title.startsWith("'"))return title.slice(1,-1).replaceAll("''","'");
    try{return JSON.parse(title);}catch{return '';}
  }
  if(/^['"#|>!&*{\[]/.test(value))return '';
  return value.replace(/[ \t]+#.*/, '').trim();
}
// The compiler's code, unpacked once and kept, so that a compiler that was stopped can start again.
async function unpackCompiler() {
  let compressed;
  if(hosted){
    const response=await fetch(offline.dataset.src);
    if(!response.ok)throw Error(message('app.compiler-failed'));
    compressed=response.body;
  }else{
    const buffer=Uint8Array.from(atob(offline.textContent), c=>c.charCodeAt(0));
    compressed=new Blob([buffer]).stream();
  }
  offline.remove();
  const stream = compressed.pipeThrough(new DecompressionStream('gzip'));
  const url = URL.createObjectURL(new Blob([await new Response(stream).arrayBuffer()], {type:'text/javascript'}));
  return url;
}
let unpacked, compiler;
/** @type {Promise<Answer|void>} */
let pending = Promise.resolve();
// The longest one request may take, in minutes. A set of sixteen couples takes a few.
const PATIENCE = 10;
// Python takes a few seconds to start, so begin as soon as a dance will need it,
// while its files are still being read.
function startCompiler() {
  unpacked ??= unpackCompiler();
  unpacked.catch(()=>{unpacked=null;});
  compiler ??= unpacked.then(url=>new Worker(url));
  compiler.catch(()=>{compiler=null;});
  return compiler;
}
async function compile(files,name) {
  $('loading-name').textContent=previewTitle(files[name]) || name;
  return ask(files);
}
// One request at a time: a selection of files to compile, or a dance to read or write for editing.
// One that is `stale`, because something newer was asked for, is not begun, and is stopped if it
// has been at work for longer than it takes to start again.
/** @type {Answer} */
const STALE={error:message('app.stale')};
/** @returns {Promise<Answer>} */
async function ask(request,stale=()=>false) {
  const answered = pending.catch(()=>{}).then(startCompiler).then(worker=>stale()?STALE:new Promise((resolve,reject)=>{
    // A library's own movements could keep the compiler busy for good, so it is stopped in the end.
    let limit,watch;
    const answer=settle=>value=>{clearTimeout(limit);clearInterval(watch);settle(value);};
    worker.onmessage = ({data})=>{
      if(!data.working)return answer(resolve)(data);
      const began=performance.now();
      watch=setInterval(()=>{
        if(!stale() || performance.now()-began<3000)return;
        worker.terminate();
        compiler=null;
        answer(resolve)(STALE);
      },250);
      limit=setTimeout(()=>{
        clearInterval(watch);
        worker.terminate();
        compiler=null;
        resolve({error:message('app.too-slow',{minutes:PATIENCE})});
      },PATIENCE*60000);
    };
    worker.onerror = answer(reject);
    worker.postMessage(request);
  }));
  pending = answered;
  return answered;
}
// The words of an element's text and where each is drawn, or nothing when a word is
// clipped or broken across lines.
function drawnWords(node) {
  const box=node.getBoundingClientRect(), text=node.firstChild;
  if(text?.nodeType!==Node.TEXT_NODE || node.childNodes.length>1)return null;
  const words=[.../** @type {Text} */(text).data.matchAll(/\S+/g)].map(({0:word,index})=>{
    const range=new Range();
    range.setStart(text,index);
    range.setEnd(text,index+word.length);
    return {word,rects:range.getClientRects()};
  });
  /** @param {{rects:Iterable<DOMRect>}} word */
  const shown=({rects:[rect,...more]})=>!more.length && rect.right<=box.right+1 && rect.top+rect.height/2<box.bottom;
  return words.length && words.every(shown) && node.scrollWidth<=node.clientWidth
    ? words.map(({word,rects})=>({word,rect:rects[0]})) : null;
}
let revealing=[];
function endReveal() {
  for(const animation of revealing.splice(0))animation.cancel();
  loading.classList.remove('revealing');
}
// The loading screen stays as the reveal left it until it has closed, so it never shows again.
loading.addEventListener('close',endReveal);
async function revealFloor() {
  if(!loading.open || matchMedia('(prefers-reduced-motion: reduce)').matches)return;
  await Promise.all([document.fonts.ready,frame.contentDocument.fonts.ready]);
  const heading=frame.contentDocument.querySelector('h1');
  if(!heading)return;
  const title=$('loading-name');
  const viewport=frame.getBoundingClientRect();
  /** @type {KeyframeAnimationOptions} */
  const timing={duration:710,easing:'cubic-bezier(.32,.08,.14,1)',fill:'both'};
  const fade=node=>node.animate([{opacity:1},{opacity:0}],{...timing,duration:140});
  // Each word flies to its own place in the player's heading and lands on the same word there,
  // so the title arrives whole even where the heading breaks its lines differently.
  function liftTitle(places) {
    const scale=parseFloat(getComputedStyle(heading).fontSize)/parseFloat(getComputedStyle(title).fontSize);
    title.replaceChildren(...places.flatMap(({word},i)=>{
      const span=document.createElement('span');
      span.textContent=word;
      return i?[' ',span]:[span];
    }));
    return [...title.children].map((span,i)=>{
      const range=new Range();
      range.selectNodeContents(span);
      const from=range.getBoundingClientRect(), to=places[i].rect;
      const dx=viewport.left+to.left+to.width/2-from.left-from.width/2;
      const dy=viewport.top+to.top+to.height/2-from.top-from.height/2;
      return span.animate([{transform:'none'},{transform:`translate(${dx}px,${dy}px) scale(${scale})`}],
        {...timing,duration:410});
    });
  }
  const places=title.textContent===heading.textContent && drawnWords(heading);
  loading.classList.add('revealing');
  revealing=[
    fade(loading.querySelector('.emblem')),
    ...(places ? liftTitle(places) : [fade(title)]),
    fade($('loading-title')),
    loading.animate([{opacity:1,offset:.54,easing:'ease-in-out'},{opacity:0}],{...timing,easing:'linear'})
  ];
  // A new dance may take over the loading screen before the reveal ends.
  await Promise.all(revealing.map(animation=>animation.finished)).catch(()=>{});
}
// `files` gives the dance's own files by name, `file` among them being its spec: for the player
// to offer as a download, and for the editor to start a copy from.
let opened=null;
let showing=0;
async function display(result, name, files, file=name) {
  if (result.error) {
    $('notice').textContent = result.error;
    return;
  }
  const turn=++showing,dance=result.dance;
  // Without the library of tunes, the player fetches the tune by its address.
  if(dance.tune)dance.music??=await musicOf(dance).catch(()=>undefined);
  const page=await loadPlayer();
  if(turn!==showing)return;
  // A dance being edited has its notes in the editor.
  $('notice').textContent = editing ? '' : result.warnings.join('\n');
  $('name').textContent = name;
  reconnect.hidden = true;
  // Keep the file handlers alive when replacing the current frame document.
  const header=document.querySelector('header');
  header.hidden=true;
  header.append(fileTools);
  $('welcome').hidden = true;
  frame.hidden = false;
  const loaded=new Promise(resolve=>frame.addEventListener('load',resolve,{once:true}));
  // The player reads its dance from the frame. No page is ever assembled from a dance's text.
  frame.dance = result.dance;
  // The player keeps a line for the tune, which comes a little later than the dance.
  frame.dataset.tunes = editing ? '' : 'coming';
  frame.srcdoc = page;
  await loaded;
  opened=files && {files,file};
  if(files)frame.contentWindow.dancescore.offerSpec(async()=>({name:file,text:(await files())[file]}));
  offerEditing();
  await revealFloor();
}
// Local filenames are opaque browser keys, separate from catalog IDs and remote URLs.
function savedDance(name, selection) {
  const key = [hosted?libraryPath:location.pathname, name];
  return new Promise((resolve,reject)=>{
    const request = indexedDB.open('DanceScore',1);
    request.onupgradeneeded=()=>request.result.createObjectStore('dances');
    request.onerror=()=>reject(request.error);
    request.onsuccess=()=>{
      const db=request.result;
      try {
        const tx=db.transaction('dances', selection?'readwrite':'readonly');
        const store=tx.objectStore('dances');
        const operation=selection?store.put(selection,key):store.get(key);
        tx.oncomplete=()=>resolve(operation.result);
        tx.onabort=()=>reject(tx.error);
      } catch (error) {
        reject(error);
      } finally {
        db.close();
      }
    };
  });
}
function setSource(key,value,entry=false){
  const url=new URL(location.href),before=danceAddress();
  const libraryDance=hosted && key==='score';
  for(const param of ['score','url','dance','edit'])url.searchParams.delete(param);
  if(hosted)url.pathname=libraryDance?scorePath(value):libraryPath;
  if(!libraryDance)url.searchParams.set(key,value);
  // A tune chosen for one dance is not for the next.
  if(danceAddress(url)!==before)url.searchParams.delete('tune');
  // A dance opened from the library page or from another dance is a new entry, for Back to return.
  if((entry || location.href.split('#')[0]===libraryAddress) && url.href.split('#')[0]!==location.href.split('#')[0])history.pushState(null,'',url);
  else history.replaceState(null,'',url);
}
// Which dance the address names, whatever else it says.
/** @param {{pathname:string,search:string}} address */
function danceAddress({pathname,search}=location){
  const query=new URLSearchParams(search);
  return JSON.stringify([pathname,...['score','url','dance'].map(key=>query.get(key))]);
}
// The address says when a copy is being edited, so a link to it opens the editor too.
function linkEditing(on){
  const url=new URL(location.href);
  if(on)url.searchParams.set('edit','1');
  else url.searchParams.delete('edit');
  if(url.href!==location.href)history.replaceState(null,'',url);
}
async function linkDance(name, selection, id) {
  try {
    await savedDance(name,selection);
    if(id===generation)setSource('dance',name);
  } catch {
    if(id===generation)$('notice').textContent+=' '+message('app.no-bookmark');
  }
}
// A library dance's own files as the website serves them: its spec and figure libraries.
async function libraryFiles(slug){
  catalog??=await (await fetch('dances/index.json',{signal:AbortSignal.timeout(10000)})).json();
  const {files}=catalog[slug];
  const read=async name=>{
    const response=await fetch('dances/'+encodeURIComponent(name),{signal:AbortSignal.timeout(15000)});
    if(!response.ok)throw Error(message('app.file-failed',{name,status:response.status}));
    return response;
  };
  const texts=await Promise.all(files.map(async name=>[name,await (await read(name)).text()]));
  return Object.fromEntries(texts);
}
async function fetchYaml(url){
  const response=await fetch(url,{cache:'no-cache',credentials:'omit',referrerPolicy:'no-referrer',
    signal:AbortSignal.timeout(15000)});
  if(!response.ok)throw Error(message('app.spec-failed',{status:response.status}));
  if(response.headers.get('content-type')?.includes('text/html'))
    throw Error(message('app.webpage'));
  const reader=response.body.getReader(), decoder=new TextDecoder();
  let text='',size=0;
  for(;;){
    const {done,value}=await reader.read();
    if(done)return text+decoder.decode();
    size+=value.byteLength;
    if(size>8000000){
      await reader.cancel();
      throw Error(message('app.too-big'));
    }
    text+=decoder.decode(value,{stream:true});
  }
}
function linked(address){
  const url=URL.parse(address);
  if(!url || url.protocol!=='https:' || url.username || url.password)throw Error(message('app.not-https'));
  return url;
}
const whyUnopened=error=>error instanceof TypeError?message('app.blocked'):error.message;
// A library dance shows its title at once: the page's own when it opens on that dance.
async function openScore(key,value,title=catalog?.[value]?.title ?? ''){
  const id=++generation;
  startLoading();
  try{
    let name,sources,url,result;
    if(key==='score'){
      const unknown=Error(message('app.unknown-dance'));
      name=value+'.dance.yaml';
      $('loading-name').textContent=title;
      if(hosted){
        const response=await fetch('compiled/'+encodeURIComponent(value)+'.json',
          {cache:'no-cache',signal:AbortSignal.timeout(15000)});
        if(response.status===404)throw unknown;
        if(!response.ok)throw Error(message('app.dance-failed',{status:response.status}));
        result=await response.json();
        result.dance.frames=unpackFrames(result.dance.frames);
      }else{
        if(!Object.hasOwn(catalog,value))throw unknown;
        sources=Object.fromEntries(catalog[value].files.map(file=>[file,embedded.files[file]]));
      }
    }else{
      url=linked(value);
      startCompiler();
      name=url.pathname.split('/').pop()||'remote.dance.yaml';
      sources={[name]:await fetchYaml(url)};
    }
    if(id!==generation)return;
    result??=await compile(sources,name);
    // Only a URL selection may fetch missing libraries, and only simple sibling names.
    while(id===generation && url && result.missing && Object.keys(sources).length<=8){
      const file=result.missing;
      if(!/^[\w-][\w.-]*\.ya?ml$/.test(file) || Object.hasOwn(sources,file))break;
      sources[file]=await fetchYaml(new URL(file,url));
      result=await compile(sources,name);
    }
    if(id!==generation)return;
    if(!result.error)setSource(key,value,!frame.hidden);
    await display(result,name,async()=>sources??=await libraryFiles(value));
  }catch(error){
    if(id===generation)$('notice').textContent=whyUnopened(error);
  }finally{
    if(id===generation)stopLoading();
  }
}
// The frames of a dance as the build packs them: each dancer's x, y and facing by their changes
// from frame to frame, in hundredths, and the hands where they change.
function unpackFrames({counts,tracks,hands}){
  const followed=changes=>{let at=0;return changes.map(change=>(at+=change)/100);};
  const places=tracks.map(track=>track.map(followed)),holds=new Map(hands);
  let held=[];
  return counts.map((count,k)=>{
    held=holds.get(k)??held;
    return {count,poses:places.map(([x,y,facing])=>[x[k],y[k],facing[k]]),hands:held};
  });
}
// A small plan of the set as it stands at the start: squares for men, dots for women.
function setGlyph(plan){
  const mark={
    men:(x,y)=>`<rect x="${x-2.6}" y="${y-2.6}" width="5.2" height="5.2" rx=".8"/>`,
    women:(x,y)=>`<circle cx="${x}" cy="${y}" r="2.9"/>`,
  };
  const marks=plan.map(([role,x,y])=>mark[role](x,y)).join('');
  return `<svg class="plan" viewBox="0 0 30 30" fill="currentColor" aria-hidden="true">${marks}</svg>`;
}
const NOTE='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 17.5V5l10-2v12.5"/><circle cx="6.5" cy="17.5" r="2.5"/><circle cx="16.5" cy="15.5" r="2.5"/></svg>';
// The dances under the shape of their set, the shapes in the order the library of formations gives
// them, and each shape's dances by title without a leading article.
function libraryGroups(){
  const entries=Object.entries(catalog).sort(([,a],[,b])=>a.order-b.order || byTitle(a.title,b.title));
  return Object.entries(Object.groupBy(entries,([,{group}])=>group));
}
const detailOf=({label,couples,units,author})=>[label,`${couples} ${units}`,author].filter(Boolean).join(', ');
const searchedIn=(slug,{title,formation,label,group,couples,units,author,tune,aliases=[]})=>
  plain([slug,title,formation.replaceAll('-',' '),label,group,`${couples} ${units}`,author,tune,...aliases].join(' '));
const linkTo=slug=>hosted?scorePath(slug):'?score='+encodeURIComponent(slug);
// The book opens the dances over the one that is open, which goes on until another is chosen.
const switcher=/** @type {HTMLDialogElement} */($('switcher'));
const dancePicker=listPicker(switcher,{draw:drawDances,pick:goTo});
const isOpen=row=>danceAddress(new URL(row.href))===danceAddress();
function danceRow(slug,entry){
  const row=document.createElement('a'),words=document.createElement('span'),played=document.createElement('small');
  const name=document.createElement('b'),detail=document.createElement('small');
  row.id='dance-'+slug;
  row.setAttribute('role','option');
  row.tabIndex=-1;
  row.href=linkTo(slug);
  row.dataset.slug=slug;
  row.setAttribute('aria-selected',String(isOpen(row)));
  name.textContent=entry.title;
  detail.textContent=detailOf(entry);
  words.append(name,detail);
  played.className='played';
  if(entry.tune){
    played.innerHTML=NOTE;
    played.dataset.hint='Tune: '+entry.tune;
    played.setAttribute('aria-label',played.dataset.hint);
  }else played.textContent='No tune';
  row.innerHTML=setGlyph(entry.plan);
  row.append(words,played);
  return row;
}
function linkRow(address){
  const row=document.createElement('a');
  row.id='dance-link';
  row.setAttribute('role','option');
  row.tabIndex=-1;
  row.dataset.url=row.textContent=address;
  return row;
}
function drawDances(){
  $('switcher-said').textContent='';
  going++;
  const typed=dancePicker.typed(),words=dancePicker.words();
  if(typed.includes('://'))return dancePicker.fill([['',[linkRow(typed)]]],undefined,'');
  if(!catalog)return dancePicker.fill([],undefined,message('app.library-failed'));
  /** @type {[string,HTMLAnchorElement[]][]} */
  const groups=libraryGroups().map(([heading,entries])=>[heading,entries
    .filter(([slug,entry])=>words.every(word=>searchedIn(slug,entry).includes(word))).map(([slug,entry])=>danceRow(slug,entry))]);
  const rows=groups.flatMap(([,rows])=>rows),starts=({dataset})=>plain(catalog[dataset.slug].title).startsWith(words.join(' '));
  dancePicker.fill(groups.filter(([,rows])=>rows.length),words.length?rows.find(starts):rows.find(isOpen),message('app.no-matches'));
}
// Typing or closing the list gives up on a link that is still being looked at.
let going=0;
async function goTo(row){
  const {slug,url}=row.dataset,turn=++going;
  // A link that does not work says why here, where it can be put right.
  if(url)try{
    $('switcher-said').textContent=message('tune.checking');
    await fetchYaml(linked(url));
    if(turn!==going)return;
  }catch(error){
    if(turn===going)$('switcher-said').textContent=whyUnopened(error);
    return;
  }
  switcher.close();
  if(slug && isOpen(row) || !await mayLeave())return;
  stopEditing();
  if(slug)openScore('score',slug);
  else openScore('url',url);
}
// The player has the keys again, unless they were the editor's.
switcher.onclose=()=>{
  // Word that it closed comes a little late, when it can already be open again.
  if(switcher.open)return;
  going++;
  if(!leaving.open && !editor.contains(document.activeElement))frame.contentWindow.focus();
};
$('browse').onclick=()=>dancePicker.open();
Object.assign($('to-library'),{href:libraryAddress});
$('to-library').onclick=async event=>{
  if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
  event.preventDefault();
  switcher.close();
  if(!await mayLeave())return;
  stopEditing();
  toLibrary();
};
async function setupLibrary(){
  // Back and forward move between the library and a dance like any two pages.
  onpopstate=()=>{if(!wentBack())location.reload();};
  // What is typed into the search is a link when it has a scheme.
  const link=()=>{
    const typed=$('filter').value.trim();
    return /^[a-z]+:\/\//i.test(typed)?typed:null;
  };
  $('search').onsubmit=event=>{
    event.preventDefault();
    if(link())openScore('url',link());
  };
  const query=new URLSearchParams(location.search);
  const score=hosted?document.documentElement.dataset.score:query.get('score');
  // The dance does not wait for the library's list.
  const opening=score?openScore('score',score,hosted?document.title:undefined)
    :query.has('url')?openScore('url',query.get('url'))
    :restoreDance(query.get('dance'));
  // A link can go on to edit a copy of its dance, unless another has been opened meanwhile.
  const asked=danceAddress();
  if(query.get('edit')==='1')opening.then(()=>{if(opened && !editing && danceAddress()===asked)editCopy();});
  if(!generation)document.documentElement.classList.remove('opening');
  try{
    if(hosted){
      const response=await fetch('dances/index.json',{cache:'no-cache',signal:AbortSignal.timeout(10000)});
      if(!response.ok)throw Error();
      catalog=await response.json();
    }
  }catch{
    $('status').textContent=message('app.library-failed');
    $('filter').oninput=()=>{$('go').hidden=!link();};
    return;
  }
  if(switcher.open)drawDances();
  for(const [heading,entries] of libraryGroups()){
    const title=document.createElement('h3');
    title.textContent=heading;
    $('scores').append(title,...entries.map(([slug,entry])=>cardOf(slug,entry)));
  }
  function cardOf(slug,entry){
    const row=document.createElement('div');
    const play=document.createElement('a');
    const name=document.createElement('b');
    name.textContent=entry.title;
    play.setAttribute('aria-label',entry.title);
    play.setAttribute('aria-description',entry.tune?`Tune: ${entry.tune}`:'No tune');
    const detail=document.createElement('small');
    detail.textContent=detailOf(entry);
    const words=document.createElement('span');
    // Every card says what the dance is played to, or that it has no tune of its own.
    const tune=document.createElement('small');
    tune.className='played';
    tune.classList.toggle('none',!entry.tune);
    tune.innerHTML=NOTE;
    tune.append(entry.tune||'No tune');
    words.append(name,detail,tune);
    // A wide page shows each dance as a card with a still of its defining moment.
    play.innerHTML=`<span class="thumb">${entry.thumb||''}</span>`+setGlyph(entry.plan);
    play.append(words);
    row.dataset.search=searchedIn(slug,entry);
    play.href=linkTo(slug);
    play.onclick=event=>{
      if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
      event.preventDefault();
      openScore('score',slug);
    };
    row.append(play);
    for(const name of entry.files){
      const source=document.createElement('a');
      source.href=hosted?'dances/'+encodeURIComponent(name):
        'data:application/yaml;charset=utf-8,'+encodeURIComponent(embedded.files[name]);
      source.download=name;
      // The dance's own file is the plain download; a figure library it brings along is named.
      if(name===slug+'.dance.yaml'){
        source.innerHTML='<svg viewBox="0 0 24 24"><path d="M12 4v11m-5-5 5 5 5-5M5 20h14"/></svg>';
        source.dataset.hint='Download dance spec';
      }else{
        source.textContent='Figures';
        source.className='figures';
        source.dataset.hint='Download figure library';
      }
      source.setAttribute('aria-label','Download '+name);
      row.append(source);
    }
    return row;
  }
  function filterScores(){
    const words=plain($('filter').value).trim().split(/\s+/);
    const rows=[...$('scores').querySelectorAll('div')];
    for(const row of rows)row.hidden=!words.every(word=>row.dataset.search.includes(word));
    // A heading shows while any dance under it does.
    for(const heading of $('scores').querySelectorAll('h3')){
      let shown=false;
      for(let row=/** @type {HTMLElement} */(heading.nextElementSibling);row && row.tagName==='DIV';row=/** @type {HTMLElement} */(row.nextElementSibling))shown||=!row.hidden;
      heading.hidden=!shown;
    }
    $('go').hidden=!link();
    $('status').textContent=link()||rows.some(row=>!row.hidden)?'':message('app.no-matches');
    pick(rows.find(row=>!row.hidden));
  }
  // One dance is picked for the keyboard: the first match, until the arrows move it.
  const shownRows=()=>[...$('scores').querySelectorAll('div:not([hidden])')];
  function pick(row){
    $('scores').querySelector('.picked')?.classList.remove('picked');
    row?.classList.add('picked');
    row?.scrollIntoView({block:'nearest'});
  }
  // Up and down go to the nearest dance in the row above or below, left and right to the
  // one before or after.
  function movePick(key){
    const rows=shownRows(),from=$('scores').querySelector('.picked');
    if(!from)return pick(rows[0]);
    if(key==='ArrowLeft'||key==='ArrowRight')return pick(rows[rows.indexOf(from)+(key==='ArrowRight'?1:-1)]??from);
    const way=key==='ArrowDown'?1:-1,box=from.getBoundingClientRect();
    const beyond=rows.map(row=>/** @type {const} */([row,row.getBoundingClientRect()])).filter(([,{top}])=>way*(top-box.top)>4);
    const near=Math.min(...beyond.map(([,{top}])=>way*top));
    const [to]=beyond.filter(([,{top}])=>way*top<near+4)
      .sort(([,a],[,b])=>Math.abs(a.left-box.left)-Math.abs(b.left-box.left))[0]??[from];
    pick(to);
  }
  // The library is worked from the keyboard wherever the focus is, and typing searches.
  document.addEventListener('keydown',event=>{
    const {key,target}=event,filter=$('filter'),typing=target.matches('input,textarea');
    if($('welcome').hidden||$('loading').open||event.ctrlKey||event.metaKey||event.altKey)return;
    if(key==='ArrowDown'||key==='ArrowUp'||(key==='ArrowLeft'||key==='ArrowRight')&&!(typing&&target.value)){
      if(typing&&target!==filter)return;
      event.preventDefault();
      movePick(key);
    }else if(key==='Enter'&&!link()&&(target===filter||target===document.body)){
      event.preventDefault();
      $('scores').querySelector('.picked a')?.click();
    }else if(key==='Escape'&&filter.value){
      filter.value='';
      filterScores();
      filter.focus();
    }else if(!typing&&(key==='/'||key.length===1&&key!==' ')){
      // The key itself is typed into the search, except the one that only goes there.
      if(key==='/')event.preventDefault();
      filter.focus();
    }
  });
  $('filter').oninput=filterScores;
  filterScores();
  // Searching is the likeliest way to start. A touch screen would raise its keyboard.
  if(!$('welcome').hidden&&matchMedia('(hover:hover) and (pointer:fine)').matches)$('filter').focus({preventScroll:true});
}
async function restoreDance(name) {
  if(!name)return;
  const id=++generation;
  startLoading();
  startCompiler();
  try {
    const saved=await savedDance(name);
    if(generation!==id)return;
    if(saved?.handles) {
      const files=await Promise.all(saved.handles.map(h=>h.getFile())).catch(()=>null);
      if(files){
        if(generation===id)await openFiles(files,saved.handles);
        return;
      }
    }
    if(saved?.sources) {
      const result=await compile(saved.sources,name);
      if(generation!==id)return;
      await display(result,'Saved copy · '+name,async()=>saved.sources,name);
      if(saved.handles){
        reconnect.hidden=false;
        reconnect.onclick=async ()=>{
          try {
            const access=await Promise.all(saved.handles.map(h=>h.requestPermission()));
            if(access.every(status=>status==='granted'))return restoreDance(name);
          } catch {
            // The file may have moved.
          }
          $('notice').textContent=message('app.select-again');
        };
      }
      return;
    }
  } catch {
    // Permission can expire or the file may have moved. The picker can reconnect it.
  } finally {
    if(generation===id)stopLoading();
  }
  if(generation===id){
    $('welcome-title').hidden=$('hint').hidden=false;
    $('requested').textContent=name;
  }
}
async function openFiles(files, handles) {
  if (!files.length) return;
  // A dance opened over the editor takes its place.
  if(!await mayLeave())return;
  stopEditing();
  const id = ++generation;
  const name=files.find(f=>/\.dance\.ya?ml$/.test(f.name))?.name || files[0].name;
  startLoading();
  startCompiler();
  try {
    const entries = await Promise.all(files.map(async f=>[f.name,await f.text()]));
    if(generation!==id)return;
    const sources=Object.fromEntries(entries);
    const result=await compile(sources,name);
    if(generation!==id)return;
    if(!result.error)await linkDance(name,{handles,sources},id);
    if(generation===id)await display(result,name,async()=>sources);
  } catch {
    if (generation === id) $('notice').textContent = message('app.open-failed');
  } finally {
    if(generation===id)stopLoading();
  }
}
$('choose').onclick=async ()=>{
  if(!window.showOpenFilePicker)return $('files').click();
  try {
    // No filter by type: systems disagree about what a .dance.yaml file is, and one that
    // does not know leaves it unselectable. What is opened is checked as it is read.
    const handles=await showOpenFilePicker({multiple:true});
    await openFiles(await Promise.all(handles.map(h=>h.getFile())),handles);
  } catch(error) {
    if(error.name!=='AbortError')$('files').click();
  }
};
$('files').onchange=()=>{openFiles([...$('files').files]);$('files').value='';};
function acceptDrop(doc) {
  doc.ondragover=e=>e.preventDefault();
  doc.ondrop=async e=>{
    e.preventDefault();
    const files=[...e.dataTransfer.files];
    const items=[...e.dataTransfer.items].filter(item=>item.kind==='file');
    const handles=items[0]?.getAsFileSystemHandle
      ?await Promise.all(items.map(item=>item.getAsFileSystemHandle())).catch(()=>null):null;
    openFiles(files,handles?.every(h=>h?.kind==='file')?handles:null);
  };
}
acceptDrop(document);
// A key pressed while the focus is out here still works the player.
document.addEventListener('keydown',event=>{
  // Keys typed into the editor are the editor's. From its list, the player still answers to its
  // letters, but not to the keys that go from place to place.
  if(event.defaultPrevented || switcher.open)return;
  if(event.target.closest?.('#editor') &&
    (!event.target.matches('.grip,#editor') || /^(Arrow|Home|End|Page)/.test(event.key)))return;
  if(editing && event.key==='Escape')return fold();
  if(!frame.hidden && frame.contentWindow.dancescore?.pressed(event))event.preventDefault();
});
frame.onload=()=>{
  const doc=frame.contentDocument;
  // The player takes the keys, unless they are already going to the editor.
  // A list opened while the dance was on its way keeps them, and now marks this dance.
  if(switcher.open)drawDances();
  else if(!editor.contains(document.activeElement))frame.contentWindow.focus();
  // While a dance is edited, Escape folds the open move wherever the focus is.
  frame.contentWindow.addEventListener('keydown',wholeDanceKeys,true);
  frame.contentWindow.addEventListener('keydown',event=>{
    if(!editing || event.key!=='Escape')return;
    event.preventDefault();
    event.stopPropagation();
    fold();
  },true);
  frame.contentWindow.addEventListener('scrubbed',showScrubbed);
  frame.contentWindow.addEventListener('dancing',({detail})=>markDanced(detail));
  markDanced(null);
  fileTools.querySelector('#browse').hidden=false;
  // Move the same controls and their file access handlers into the player's header.
  doc.querySelector('header')?.prepend(fileTools);
  acceptDrop(doc);
  document.title=doc.title;
};
