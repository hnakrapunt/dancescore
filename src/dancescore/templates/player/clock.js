// Playback is continuous. Navigation uses the start of the current count.
let firstCount=-Math.ceil(dance['preroll-counts']);
const endCount=Math.ceil(dance['duration-counts']);
const formEvents=dance.events.filter(e=>e.round===1);
// Every move is announced, in every round. A round after the calls fade, or a dance without
// calls, keeps the first round's timing and stays silent: the move is marked with no words to say.
const formCues=dance.cues.filter(c=>c.round===1);
const prompts=dance.events.map(event=>{
  const called=dance.cues.find(c=>c['action-start']===event.start);
  if(called)return called;
  const offset=event.start-(event.round-1)*cycle;
  const model=formCues.find(c=>Math.abs(c['action-start']-offset)<1e-6);
  const lead=model?model['action-start']-model.start:2;
  return {start:event.start-lead,'action-start':event.start,text:'',round:event.round,silent:true};
});
const loopCues=prompts.concat(prompts.filter(c=>c.round===1).map(c=>({...c,start:c.start+dance['duration-counts'],
  'action-start':c['action-start']+dance['duration-counts']})));
const roundStart=()=>Math.max(0,Math.min(dance['duration-counts']-cycle,
  Math.floor((stoppingAt!==null && time===stoppingAt && !playing?time-.0001:time)/cycle)*cycle));
let stoppingAt=null;
const roundEnd=()=>(Math.floor(Math.max(0,time)/cycle)+1)*cycle;
const wholeCount=n=>Math.max(firstCount,Math.min(endCount,Math.floor(n)));
let time=firstCount;
let playing=false,last=null,metronome=false,audio=null,ticked=-Infinity;
let speed=Number(choiceMenu('speed',prefs.get('speed'),value=>{speed=Number(value);markSpeed();syncLink();},{above:true}));
// Like a switch that is on, the speed key takes the accent while it changes the playback.
const markSpeed=()=>$('speed').toggleAttribute('data-changed',speed!==1);
markSpeed();
let looping=prefs.get('loop')!=='0';
const roundLabel=event=>looping && event.round>1?`Round ${event.round}`:'';
function updateLoop(){
  $('loop').setAttribute('aria-pressed',looping);
  $('loop').dataset.hint=looping?'Stop after this form':'Loop dance';
}
updateLoop();
$('loop').onclick=()=>{
  looping=!looping;
  updateLoop();
  preview();
  draw();
};
const slider=$('scrub');
slider.min='0';slider.max=String(Math.ceil(cycle));
const roundCounts=Math.ceil(cycle);
const currentCount=$('current-count'),totalCount=$('total-count');
currentCount.style.minWidth=String(roundCounts).length+'ch';
totalCount.textContent=' / '+roundCounts;
let linkedState;
// The tune chosen in place of the dance's own: its name in the library of tunes, or its address.
let linkedTune=prefs.get('tune')??'';
function syncLink(){
  // The link carries only the settings that differ from their defaults.
  const state=[['speed',speed,1],['loop',Number(looping),1],['paths',Number(pathsVisible),1],['focus',Number(focused),0],['tune',linkedTune,'']]
    .filter(([,value,usual])=>value!==usual).map(([name,value])=>[String(name),String(value)]);
  const key=JSON.stringify(state);
  if(key===linkedState)return;
  linkedState=key;
  const url=new URL(host.location.href);
  const source=[...url.searchParams].filter(([key])=>['score','url','dance','edit'].includes(key));
  url.search=new URLSearchParams([...source,...state]).toString();
  if(url.href!==host.location.href){
    try{host.history.replaceState(null,'',url);}
    catch(error){
      // Some browsers limit history updates during rapid scrubbing.
      if(error.name!=='SecurityError')throw error;
    }
  }
}
function seek(count){
  if(!Number.isFinite(count))return;
  time=wholeCount(count);
  stoppingAt=null;
  last=null;
  draw();
}
