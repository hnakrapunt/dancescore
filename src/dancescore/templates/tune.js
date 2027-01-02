// Reading tunes, for the player and the editor alike.
// The dance sets the pace, so a file's own tempo only helps to find its beat.
// The markers a file can carry. The beats before count one are the lead-in. The notes from the
// pick-up on, at the end of the tune, lead back to count one when the tune goes round again.
const COUNT_ONE='Count one',PICK_UP='Pick-up';
const compound=(beats,note)=>note>=8 && beats>3 && beats%3===0;
// The notes of a standard MIDI file, with its `measure`, timed in beats from its first whole bar, so the notes of
// an upbeat come before beat zero. Percussion is left out.
function readTune(bytes,tempo){
  const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  const tag=at=>String.fromCharCode(...bytes.subarray(at,at+4));
  if(tag(0)!=='MThd')throw new Error(message('tune.another-file'));
  const division=view.getUint16(12);
  if(division&0x8000)throw new Error(message('tune.film-frames'));
  const played=[];
  const signatures=[],volumes=[],bends=[];
  const marked=new Map();
  let quarter=null,length=0;
  for(let at=8+view.getUint32(4);at+8<=bytes.length;){
    const end=Math.min(bytes.length,at+8+view.getUint32(at+4)),isTrack=tag(at)==='MTrk';
    at+=8;
    const number=()=>{let value=0,byte;do{byte=bytes[at++];value=value*128+(byte&127);}while(byte&128);return value;};
    const held=new Map();
    const release=(key,tick)=>{
      const note=held.get(key);
      if(note){note.end=tick;held.delete(key);}
    };
    // How far a channel's bend reaches, in semitones, and which of its settings is being given.
    const reach=new Map(),setting=new Map();
    let tick=0,status=0;
    while(isTrack && at<end){
      tick+=number();
      if(bytes[at]&128)status=bytes[at++];
      if(status===0xff){
        const kind=bytes[at++],length=number();
        if(kind===0x51)quarter??=view.getUint32(at-1)&0xffffff;
        if(kind===6){
          const name=String.fromCharCode(...bytes.subarray(at,at+length)).trim().toLowerCase();
          if(!marked.has(name))marked.set(name,tick);
        }
        if(kind===0x58)signatures.push({tick,beats:bytes[at],note:2**bytes[at+1]});
        at+=length;
      }else if(status===0xf0||status===0xf7)at+=number();
      else{
        const kind=status>>4,channel=status&15,pitch=bytes[at],key=channel*128+pitch;
        at+=kind===12||kind===13?1:2;
        const force=bytes[at-1];
        if(kind===8||kind===9)release(key,tick);
        if(kind===11 && pitch===7)volumes.push({tick,channel,level:(force/100)**2});
        if(kind===11 && (pitch===100||pitch===101))setting.set(channel,{...setting.get(channel),[pitch]:force});
        const {100:fine,101:coarse}=setting.get(channel)??{};
        if(kind===11 && pitch===6 && fine===0 && coarse===0)reach.set(channel,force);
        if(kind===14)bends.push({tick,channel,by:(force*128+pitch-8192)/8192*(reach.get(channel)??2)});
        if(kind===9 && force && channel!==9){
          const note={start:tick,end:null,pitch,channel,force:force/127};
          held.set(key,note);
          played.push(note);
        }
      }
    }
    for(const key of [...held.keys()])release(key,tick);
    length=Math.max(length,tick);
    at=end;
  }
  if(!played.length)throw new Error(message('tune.no-notes'));
  // The tune's signature is the one it spends longest in. A short bar of another before it is an upbeat.
  signatures.sort((a,b)=>a.tick-b.tick);
  if(signatures[0]?.tick!==0)signatures.unshift({tick:0,beats:4,note:4});
  const lasting=new Map();
  signatures.forEach(({tick,beats,note},index)=>lasting.set(`${beats}/${note}`,
    (lasting.get(`${beats}/${note}`)??0)+(signatures[index+1]?.tick??Math.max(length,tick+1))-tick));
  const [main]=[...lasting].reduce((best,next)=>next[1]>best[1]?next:best);
  const {tick:first,beats,note}=signatures.find(({beats,note})=>`${beats}/${note}`===main);
  const zero=first<division*4/note*beats?first:0;
  // The beat is the signature's own note, and a dotted one in jig time.
  const jig=compound(beats,note),beat=division*4/note*(jig?3:1);
  const beatOf=(name,otherwise)=>marked.has(name.toLowerCase())?(marked.get(name.toLowerCase())-zero)/beat:otherwise;
  const measure={bar:jig?beats/3:beats,beats:(Math.max(...played.map(({end})=>end))-zero)/beat,lead:beatOf(COUNT_ONE,0),
    pace:6e7/(quarter??5e5)*division/beat,halves:beats%2===0 && !jig};
  const {steps,bar,lead,beats:lasts}=danced(measure,tempo),ticks=beat*steps;
  // A channel's volume setting scales its notes: 100, the usual setting, leaves them as they are.
  volumes.sort((a,b)=>a.tick-b.tick);
  const volume=({start,channel})=>volumes.findLast(set=>set.channel===channel && set.tick<=start)?.level??1;
  // Where a note's pitch is bent, in semitones, from its start and as it sounds.
  bends.sort((a,b)=>a.tick-b.tick);
  const bent=({start,end,channel})=>{
    const own=bends.filter(bend=>bend.channel===channel && bend.tick<end),before=own.findLastIndex(({tick})=>tick<=start);
    const heard=own.slice(Math.max(0,before)).map(({tick,by})=>({at:(Math.max(start,tick)-zero)/ticks,by}));
    return heard.some(({by})=>by)?heard:[];
  };
  const notes=played.map(({start,end,channel,force,pitch})=>
    ({pitch,force:force*volume({start,channel}),start:(start-zero)/ticks,end:(end-zero)/ticks,bends:bent({start,end,channel})}))
    .sort((a,b)=>a.start-b.start);
  return {notes,beats:lasts,bar,lead,again:beatOf(PICK_UP,Infinity)/steps,zero,ticks,measure};
}
// A tune's measure at the tempo of a dance. One written in two or four may be danced one step to
// two of its beats: its own pace tells which is nearer the dance.
function danced({bar,beats,lead,pace,halves},tempo){
  const far=steps=>Math.abs(Math.log(pace/steps/tempo)),steps=halves && far(2)<far(1)?2:1;
  return {steps,bar:bar/steps,beats:beats/steps,lead:lead/steps};
}
// How many counts a tune lasts before it goes round again: whole bars from count one's beat.
const periodOf=({bar,beats},lead)=>bar*Math.max(1,Math.ceil((beats-lead-.05)/bar));
// How a tune goes with a dance. It fits when it lasts a whole number of rounds, or a round a
// whole number of times through it. Any other comes apart from the dance as the two go round.
// `round` and `beat` are the counts in a round of the dance, and in a bar. One whose bars go
// against the dance's `clashes` with it, which is further off than a different length.
/** @returns {{warned?:string,noted?:string,clashes?:boolean}} */
function fitOf(tune,lead,{round,beat}){
  const goes=(long,short)=>{const times=long/short;return times>.99 && Math.abs(times-Math.round(times))<.01?Math.round(times):0;};
  const lasts=periodOf(tune,lead),counts=+lasts.toFixed(2),rounds=goes(lasts,round),laps=goes(round,lasts);
  // Bars go together when one is so many of the other: two in one of four, but never two and three.
  const bar=+tune.bar.toFixed(2);
  if(!goes(bar,beat) && !goes(beat,bar))
    return {clashes:true,warned:rounds||laps?message('tune.meter',{counts,bar,beat}):message('tune.meter-and-round',{counts,bar,round,beat})};
  return rounds===1?{noted:message('tune.one-round',{counts})}
    :rounds?{noted:message('tune.rounds',{counts,rounds})}
    :laps?{noted:message('tune.laps',{counts,laps})}
    :{warned:message('tune.mismatch',{counts,round})};
}
// Those that clash come last, and the shortest first.
const nearestFirst=(a,b)=>Number(Boolean(a.clashes))-Number(Boolean(b.clashes)) || byTitle(a.warned??'',b.warned??'');
// The app and the player have error classes of their own, so an error is told by its name.
const whyNot=error=>error.name==='TypeError'?message('tune.blocked')
  :error.name==='TimeoutError'?message('tune.slow')
  :error.name==='RangeError'?message('tune.not-midi')
  :error.cause==='server'?message('tune.unanswered',{reason:error.message})
  :message('tune.unplayable',{reason:error.message});
const isAddress=text=>/^https:\/\/[^\s/]+\/\S+$/.test(text);
// A tune that is not in the library, by its address.
const fetchLinked=async url=>{
  if(!isAddress(url))throw Error(message('tune.unknown'));
  return fetchTune(url);
};
async function fetchTune(url){
  const response=await fetch(url,{credentials:'omit',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(15000)});
  if(!response.ok)throw new Error(message('tune.status',{status:response.status}),{cause:'server'});
  const bytes=new Uint8Array(await response.arrayBuffer());
  if(bytes.length>4e6)throw new Error(message('tune.too-big'));
  return bytes;
}
// What a tune is called by its address.
const fileOf=url=>URL.parse(url)?.pathname.split('/').filter(Boolean).at(-1)??url;
