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
  const signatures=[];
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
        if(kind===9 && force && channel!==9){
          const note={start:tick,end:null,pitch,force:force/127};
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
  const notes=played.map(({start,end,...rest})=>({...rest,start:(start-zero)/ticks,end:(end-zero)/ticks}))
    .sort((a,b)=>a.start-b.start);
  return {notes,beats:Math.max(...notes.map(({end})=>end))};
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
// Notes are given to the sound clock a little ahead, as the metronome's ticks are. The tune
// starts at count one, its upbeat in the lead-in before,, stops with the dance, and is silent once it has run out.
function playAhead(){
  if(!tune||!playing||exporting||audio?.state!=='running'){
    if(sung!==null)hush();
    sung=null;
    return;
  }
  const rate=dance.tempo/60*speed,ahead=Math.min(time+.12*rate,dance['duration-counts']);
  // After a jump the tune picks up from the new count.
  if(sung===null||time<heard||time>heard+1){hush();sung=time-.1;}
  heard=time;
  const last=dance['duration-counts'];
  for(const note of tune.notes){
    if(note.start>ahead)break;
    if(note.start<=sung||note.start>=last)continue;
    sing(note,audio.currentTime+Math.max(0,note.start-time)/rate,(Math.min(note.end,last)-note.start)/rate);
  }
  sung=Math.max(sung,ahead);
}
const musicKey=$('music'),tuneFile=$('tune');
function markMusic(name){
  musicKey.setAttribute('aria-pressed',Boolean(tune));
  musicKey.title=tune?`Stop the music: ${name}`:'Play a MIDI file with the dance';
}
markMusic();
musicKey.onclick=()=>{
  if(!tune){tuneFile.click();return;}
  tune=null;
  markMusic();
};
tuneFile.onchange=async()=>{
  const [file]=tuneFile.files;
  tuneFile.value='';
  if(!file)return;
  const status=$('export-status');
  try{
    tune=readTune(new Uint8Array(await file.arrayBuffer()),dance.tempo);
    status.classList.remove('error');
    status.textContent=`Playing ${file.name}.`;
    markMusic(file.name);
    wakeSound();
  }catch(error){
    status.classList.add('error');
    status.textContent=`Could not play ${file.name}: ${error.message}.`;
  }
};
