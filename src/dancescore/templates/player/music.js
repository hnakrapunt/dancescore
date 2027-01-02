// Music: the dance's own MIDI file, played so that each of its beats falls on a count.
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
function sing({pitch,force,start,bends},when,length,rate){
  const tone=audio.createOscillator(),level=audio.createGain(),voice={tone,level},loud=.16*force;
  tone.type='triangle';
  tone.frequency.value=440*2**((pitch-69)/12);
  for(const {at,by} of bends)tone.detune.setValueAtTime(by*100,when+(at-start)/rate);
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
// again from count one's beat, in whole bars and without the lead-in, and it stops with the dance.
// The pick-up at its end is played only on the way into another time through.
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
  const period=periodOf(tune,lead),stops=looping?Infinity:stoppingAt??roundEnd();
  for(let lap=Math.max(0,Math.floor(sung/period));!lap||lap*period<=ahead;lap++){
    for(const note of tune.notes){
      const start=note.start-lead+lap*period;
      if(start>ahead)break;
      if(start<=sung||start>=last||(lap && note.start<lead))continue;
      if(note.start>tune.again-.01 && (lap+1)*period>stops-.01)continue;
      sing(note,audio.currentTime+Math.max(0,start-time)/rate,(Math.min(start+note.end-note.start,last)-start)/rate,rate);
    }
  }
  sung=Math.max(sung,ahead);
}
// The Mute key, and M on the keyboard, mute and unmute the dance's tune. The key is named by what
// pressing it does, so it is not a switch that is pressed. The dance's lead-in
// grows to hold the beats of the tune that come before count one. A listener who mutes the
// music stays without it from dance to dance.
const musicKey=$('music');
let lead=0,tuneName='',muted=false;
try{muted=host.localStorage.getItem('dancescore.music')==='off';}catch{}
function markMusic(){
  musicKey.disabled=!tune;
  musicKey.dataset.on=String(Boolean(tune)&&!muted);
  musicKey.dataset.caption=tune&&muted?'Unmute':'Mute';
  musicKey.dataset.hint=tune?`${muted?'Unmute':'Mute'} ${tuneName}`:message('player.no-music');
  musicKey.setAttribute('aria-label',musicKey.dataset.hint);
  bandstand.classList.toggle('empty',!tune);
  const atStart=time<=firstCount;
  firstCount=-Math.ceil(Math.max(dance['preroll-counts'],tune&&!muted?lead-tune.notes[0].start:0));
  if(atStart||time<firstCount)seek(firstCount);
}
markMusic();
const muteMusic=()=>{
  if(!tune)return;
  muted=!muted;
  try{host.localStorage.setItem('dancescore.music',muted?'off':'on');}catch{}
  markMusic();
  wakeSound();
};
musicKey.onclick=muteMusic;
// The app gives the player a tune from the library, and any other is fetched from its address.
// It plays unless the listener has muted the music. The last one asked for is the one that is
// taken, and the answer says whether this was. Without one there is no music.
let tuneTurn=0;
/** @param {{title:string,url?:string,data?:any,'lead-in'?:number}|null} from */
async function takeTune(from){
  const turn=++tuneTurn,data=from && (await from.data??await fetchLinked(from.url));
  const next=from && readTune(typeof data==='string'?Uint8Array.from(atob(data),letter=>letter.charCodeAt(0)):data,dance.tempo);
  if(turn!==tuneTurn)return false;
  hush();
  sung=null;
  tune=next;
  tuneName=from?.title??'';
  lead=from?from['lead-in']??next.lead:0;
  markMusic();
  tellAbout(tuneName);
  return true;
}
function sayTune(text){
  const status=$('export-status');
  status.classList.toggle('error',Boolean(text));
  status.textContent=text;
}
const ownTune=()=>takeTune(music).catch(error=>sayTune(message('player.tune-failed',{title:music.title,reason:error.message})));
if(music)ownTune();
