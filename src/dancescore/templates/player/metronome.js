// The metronome ticks on every count, higher on the first of a bar, and the bandstand lights
// with it. Ticks are given to the sound clock a little ahead, so they land on the count
// whatever the screen is doing.
try{metronome=host.localStorage.getItem('dancescore.metronome')==='1';}catch{}
const perBar=dance['counts-per-bar'];
const downbeat=count=>((count%perBar)+perBar)%perBar===0;
function wakeSound(){
  if(!metronome&&!tune)return;
  try{
    audio??=new (window.AudioContext||window.webkitAudioContext)();
    if(audio.state==='suspended')audio.resume();
  }catch{} // No sound here: the bandstand still shows the beat.
}
function click(count,when){
  const tone=audio.createOscillator(),level=audio.createGain(),strong=downbeat(count);
  tone.frequency.value=strong?1568:1047;
  level.gain.setValueAtTime(strong?.5:.28,when);
  level.gain.exponentialRampToValueAtTime(.001,when+.05);
  tone.connect(level).connect(audio.destination);
  tone.start(when);
  tone.stop(when+.06);
}
function tickAhead(){
  if(!metronome||!playing){ticked=-Infinity;return;}
  const rate=dance.tempo/60*speed,ahead=time+.12*rate;
  // After a jump back, as when the dance goes round again, the counts start over.
  if(ticked>ahead+.5)ticked=Math.ceil(time)-1;
  for(let count=Math.ceil(time-1e-6);count<=ahead;count++){
    if(count<=ticked)continue;
    ticked=count;
    if(audio?.state==='running')click(count,audio.currentTime+Math.max(0,count-time)/rate);
  }
}
function showBeat(){
  const beating=metronome && playing && !exporting,since=time-Math.floor(time);
  bandstand.style.setProperty('--pulse',beating?((1-since)**3*(downbeat(Math.floor(time))?1:.55)).toFixed(3):0);
  showBand();
}
function markMetronome(){
  $('metronome').setAttribute('aria-pressed',metronome);
  $('metronome').dataset.hint=metronome?'Stop the metronome':'Start the metronome';
}
markMetronome();
$('metronome').onclick=()=>{
  metronome=!metronome;
  try{host.localStorage.setItem('dancescore.metronome',metronome?'1':'0');}catch{}
  markMetronome();
  wakeSound();
  showBeat();
};
