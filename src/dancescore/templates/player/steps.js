function toggle(){
  if(time>=dance['duration-counts'])lapOn();
  if(time>=dance['duration-counts'] || (stoppingAt!==null && time===stoppingAt)){time=0;stoppingAt=null;}
  playing=!playing;
  if(playing)wakeSound();
  if(playing && stoppingAt===null)stoppingAt=(Math.floor(Math.max(0,time)/cycle)+1)*cycle;
  if(!playing)time=wholeCount(time);
  markPlay();
  last=null;draw();
}
// What a press does now.
function markPlay(){
  $('play').setAttribute('aria-label',playing?'Pause':'Play');
  $('play').dataset.hint=playing?'Pause':'Play';
}
$('play').onclick=toggle;
slider.oninput=()=>{
  const value=Number(slider.value),base=roundStart();
  seek(base+value);
  if(value===Number(slider.max) && !playing){stoppingAt=base+cycle;draw();}
  if(timeline.classList.contains('show-count'))showCurrentHint();
};
$('restart').onclick=()=>{wearing=home();lapped=0;seek(firstCount);};
function previousMove(){
  const {start,counts}=dance.events[activeIndex];
  const nearStart=time-start<Math.min(2,counts/2);
  seek(Math.ceil(nearStart?(dance.events[activeIndex-1]?.start??firstCount):start));
}
// Seek to a move. Without looping, the end of the form stops on its final count.
function goTo(count){
  // Past the last move, a looping dance goes round again.
  if(looping && count>=dance['duration-counts']){lapOn();count-=dance['duration-counts'];}
  const end=roundStart()+cycle;
  seek(count);
  if(!looping && count>=end){
    time=Math.ceil(end);stoppingAt=end;playing=false;
    markPlay();
    draw();
  }
}
function nextTarget(){
  const wrap=looping && activeIndex===dance.events.length-1;
  return time<0?0:wrap?dance['duration-counts']:Math.ceil(dance.events[activeIndex+1]?.start??endCount);
}
const nextMove=()=>goTo(nextTarget());
const atEnd=()=>!playing && stoppingAt!==null && time>=stoppingAt;
const pageKey=()=>time<0?'ready':atEnd()?'end':activeIndex;
