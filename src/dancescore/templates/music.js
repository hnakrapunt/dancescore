// Music: a MIDI file of the listener's own, played so that each of its beats falls on a count.
// The dance sets the pace, so the file's own tempo only helps to find its beat.
const compound=(beats,note)=>note>=8 && beats>3 && beats%3===0;
// The notes of a standard MIDI file, timed in beats from its first whole bar, so the notes of
// an upbeat come before beat zero. Percussion is left out.
function readTune(bytes,tempo){
  const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  const tag=at=>String.fromCharCode(...bytes.subarray(at,at+4));
  if(tag(0)!=='MThd')throw new Error('not a MIDI file');
  const division=view.getUint16(12);
  if(division&0x8000)throw new Error('timed in film frames, not beats');
  const played=[];
  const signatures=[],volumes=[];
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
    let tick=0,status=0;
    while(isTrack && at<end){
      tick+=number();
      if(bytes[at]&128)status=bytes[at++];
      if(status===0xff){
        const kind=bytes[at++],length=number();
        if(kind===0x51)quarter??=view.getUint32(at-1)&0xffffff;
        if(kind===0x58)signatures.push({tick,beats:bytes[at],note:2**bytes[at+1]});
        at+=length;
      }else if(status===0xf0||status===0xf7)at+=number();
      else{
        const kind=status>>4,channel=status&15,pitch=bytes[at],key=channel*128+pitch;
        at+=kind===12||kind===13?1:2;
        const force=bytes[at-1];
        if(kind===8||kind===9)release(key,tick);
        if(kind===11 && pitch===7)volumes.push({tick,channel,level:(force/100)**2});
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
  if(!played.length)throw new Error('no notes in it');
  // The tune's signature is the one it spends longest in. A short bar of another before it is an upbeat.
  signatures.sort((a,b)=>a.tick-b.tick);
  if(signatures[0]?.tick!==0)signatures.unshift({tick:0,beats:4,note:4});
  const lasting=new Map();
  signatures.forEach(({tick,beats,note},index)=>lasting.set(`${beats}/${note}`,
    (lasting.get(`${beats}/${note}`)??0)+(signatures[index+1]?.tick??Math.max(length,tick+1))-tick));
  const [main]=[...lasting].reduce((best,next)=>next[1]>best[1]?next:best);
  const {tick:first,beats,note}=signatures.find(({beats,note})=>`${beats}/${note}`===main);
  const zero=first<division*4/note*beats?first:0;
  // The beat is the signature's own note, and a dotted one in jig time. A tune written in two or
  // four may be danced one step to two of those notes: the file's tempo tells which is nearer the dance.
  let ticks=division*4/note*(compound(beats,note)?3:1);
  const pace=6e7/(quarter??5e5)*division/ticks;
  const far=scale=>Math.abs(Math.log(pace/scale/tempo));
  if(beats%2===0 && !compound(beats,note) && far(2)<far(1))ticks*=2;
  // A channel's volume setting scales its notes: 100, the usual setting, leaves them as they are.
  volumes.sort((a,b)=>a.tick-b.tick);
  const volume=({start,channel})=>volumes.findLast(set=>set.channel===channel && set.tick<=start)?.level??1;
  const notes=played.map(({start,end,channel,force,pitch})=>
    ({pitch,force:force*volume({start,channel}),start:(start-zero)/ticks,end:(end-zero)/ticks}))
    .sort((a,b)=>a.start-b.start);
  return {notes,beats:Math.max(...notes.map(({end})=>end)),bar:division*4/note*beats/ticks};
}
let tune=null,sung=null,heard=0;
const voices=new Set();
function hush(){
  for(const {tone,level} of voices){
    level.gain.cancelScheduledValues(audio.currentTime);
    level.gain.setTargetAtTime(0,audio.currentTime,.015);
    tone.stop(audio.currentTime+.1);
  }
  voices.clear();
}
function sing({pitch,force},when,length){
  const tone=audio.createOscillator(),level=audio.createGain(),voice={tone,level},loud=.16*force;
  tone.type='triangle';
  tone.frequency.value=440*2**((pitch-69)/12);
  level.gain.setValueAtTime(0,when);
  level.gain.linearRampToValueAtTime(loud,when+.008);
  level.gain.setTargetAtTime(loud*.55,when+.008,.12);
  level.gain.setTargetAtTime(0,when+length,.025);
  tone.connect(level).connect(audio.destination);
  tone.start(when);
  tone.stop(when+length+.15);
  tone.onended=()=>voices.delete(voice);
  voices.add(voice);
}
// Notes are given to the sound clock a little ahead, as the metronome's ticks are. The tune's
// lead-in beats and its upbeat sound before count one. A tune shorter than the dance goes round
// again from count one's beat, in whole bars and without the upbeat, and it stops with the dance.
const tunePeriod=()=>tune.bar*Math.max(1,Math.ceil((tune.beats-lead-.05)/tune.bar));
function playAhead(){
  if(!tune||muted||!playing||exporting||audio?.state!=='running'){
    if(sung!==null)hush();
    sung=null;
    return;
  }
  const rate=dance.tempo/60*speed,last=dance['duration-counts'],ahead=Math.min(time+.12*rate,last);
  // After a jump the tune picks up from the new count.
  if(sung===null||time<heard||time>heard+1){hush();sung=time-.1;}
  heard=time;
  const period=tunePeriod();
  for(let lap=Math.max(0,Math.floor(sung/period));!lap||lap*period<=ahead;lap++){
    for(const note of tune.notes){
      const start=note.start-lead+lap*period;
      if(start>ahead)break;
      if(start<=sung||start>=last||(lap && note.start<lead))continue;
      sing(note,audio.currentTime+Math.max(0,start-time)/rate,(Math.min(start+note.end-note.start,last)-start)/rate);
    }
  }
  sung=Math.max(sung,ahead);
}
// The Music key opens its menu: the file to play, how many of the tune's beats come before
// count one, and a mute. The dance's lead-in grows to hold those beats. With a tune chosen,
// the key on the keyboard mutes and unmutes it.
const musicKey=$('music'),tuneFile=$('tune'),musicMenu=$('music-menu'),leads=[...musicMenu.querySelectorAll('[role=menuitemradio]')];
let lead=0,tuneName='',muted=false;
function markMusic(){
  musicKey.setAttribute('aria-pressed',Boolean(tune)&&!muted);
  musicKey.setAttribute('aria-expanded',musicMenu.matches(':popover-open'));
  musicKey.title=tune?`Music${muted?', muted':''}: ${tuneName}`:'Play a MIDI file with the dance';
  $('choose-tune').textContent=tune?tuneName:'Choose a MIDI file';
  $('mute-tune').hidden=!tune;
  $('mute-tune').textContent=muted?'Unmute':'Mute';
  for(const item of leads)item.setAttribute('aria-checked',Number(item.value)===lead);
  const atStart=time<=firstCount;
  firstCount=-Math.ceil(Math.max(dance['preroll-counts'],tune&&!muted?lead-tune.notes[0].start:0));
  if(atStart||time<firstCount)seek(firstCount);
}
markMusic();
musicKey.onclick=()=>{
  const box=musicKey.getBoundingClientRect();
  musicMenu.style.setProperty('--key-right',Math.max(8,innerWidth-box.right)+'px');
  musicMenu.style.bottom=(innerHeight-box.top+6)+'px';
  musicMenu.togglePopover();
};
musicMenu.addEventListener('toggle',event=>{
  markMusic();
  if(event.newState==='open')(tune?leads.find(item=>Number(item.value)===lead):$('choose-tune')).focus();
});
musicMenu.addEventListener('click',event=>{
  const item=event.target.closest('button');
  if(!item)return;
  if(item.value==='choose')tuneFile.click();
  else if(item.value==='mute')muted=!muted;
  else lead=Number(item.value);
  musicMenu.hidePopover();
  markMusic();
  musicKey.focus();
});
const muteMusic=()=>{
  if(!tune){musicKey.click();return;}
  muted=!muted;
  markMusic();
};
musicMenu.addEventListener('keydown',event=>{
  const items=[...musicMenu.querySelectorAll('button')],index=items.indexOf(document.activeElement);
  const forward=(index+1)%items.length,back=(index+items.length-1)%items.length;
  const jump={ArrowDown:forward,ArrowUp:back,ArrowRight:forward,ArrowLeft:back,Home:0,End:items.length-1};
  if(!Object.hasOwn(jump,event.key))return;
  event.preventDefault();
  items[jump[event.key]].focus();
});
tuneFile.onchange=async()=>{
  const [file]=tuneFile.files;
  tuneFile.value='';
  if(!file)return;
  const status=$('export-status');
  try{
    tune=readTune(new Uint8Array(await file.arrayBuffer()),dance.tempo);
    tuneName=file.name;
    muted=false;
    status.classList.remove('error');
    status.textContent=`Playing ${file.name}.`;
    markMusic();
    wakeSound();
  }catch(error){
    status.classList.add('error');
    status.textContent=`Could not play ${file.name}: ${error.message}.`;
  }
};
