let lastEvent=null,lastReady=null,cueTarget=null;
// Ease against the dance clock so a seek or a pause always gives the same frame.
function ease(t){
  t=Math.max(0,Math.min(1,t));
  return t*t*(3-2*t);
}
// Each count lifts the outgoing number and settles its successor, and the color warms toward the move.
function countDown(card,digit,left,lead){
  const motion=!reducedMotion.matches;
  const age=Math.ceil(left)-left;
  const enter=motion && Math.ceil(left)<lead?1-ease(age/.22):0;
  const leave=motion?ease((age-.8)/.2):0;
  digit.style.transform=`translateY(${(enter-leave)*.14}em) scale(${1-.12*(enter+leave)})`;
  digit.style.opacity=1-.42*enter-.7*leave;
  const boundary=left>2?2:1;
  card.style.setProperty('--warmth',motion?ease(1-(left-boundary)/.3)*100+'%':'0%');
}
// The call being spoken and the move that follows, for any count of a form ending at `end`.
function callAt(count,index,end){
  const cues=looping?loopCues:prompts.filter(c=>c['action-start']<end);
  const nextEvent=dance.events[count<0?0:index+1];
  const nextStart=nextEvent?.start??dance['duration-counts'];
  const nextMove=looping?(nextEvent??dance.events[0]):nextStart<end?nextEvent:null;
  // Prefer the nearest movement when authored call windows overlap.
  const current=cues.find(c=>c.start<=count && count<c['action-start'])
    ??cues.findLast(c=>c['action-start']<=count);
  const upcoming=nextMove?cues.find(c=>c['action-start']===nextStart):null;
  const elapsed=current?count-current['action-start']:Infinity;
  return {current,upcoming,elapsed,nextMove,nextStart,speaking:elapsed<0?current:null};
}
// The beats of the lead-in, the first of each bar larger, light one by one until the dance
// starts. They are its countdown, so a call made meanwhile has its label beside them and no number.
const beatRow=$('lead-in-beats');
function drawLeadIn(){
  const beats=-firstCount,bar=dance['counts-per-bar'];
  if(beatRow.children.length!==beats){
    beatRow.style.setProperty('--beats',beats);
    beatRow.replaceChildren(...Array.from({length:beats},(_,k)=>
      Object.assign(document.createElement('i'),{className:(beats-k)%bar===0?'downbeat':''})));
  }
  // At rest before the start no beat has sounded.
  const at=playing||time>firstCount?Math.floor(time)-firstCount:-1;
  [...beatRow.children].forEach((beat,k)=>{
    beat.classList.toggle('lit',k<=at);
    // A beat swells as it lights and settles before the next, by the dance clock.
    /** @type {HTMLElement} */(beat).style.scale=k===at && !reducedMotion.matches?String(1+.45*(1-ease((time-Math.floor(time))/.7))):'';
  });
}
function drawCue(){
  drawLeadIn();
  const {upcoming,elapsed,nextMove,nextStart,speaking}=
    callAt(time,activeIndex,stoppingAt??roundStart()+cycle);
  const badge=$('beat'),digit=$('digit'),card=livePage.querySelector('.cue');
  const wording=nextMove?nameOf(nextMove):'';
  cueTarget=nextMove?nextStart:null;
  const prompt=$('cue');
  const promptText=$('cue-text');
  if(promptText.textContent!==wording){
    promptText.textContent=wording;
    prompt.setAttribute('aria-label',wording?'Jump to '+wording:'Upcoming move');
  }
  prompt.disabled=cueTarget===null;
  const spoken=$('spoken-call');
  // What the list shows depends on the place in the dance alone, playing or paused.
  const calling=speaking;
  const called=calling && !speaking.silent;
  const words=called && spokenWords(speaking.text)!==spokenWords(wording)?speaking.text:'';
  if(spoken.textContent!==words)spoken.textContent=words;
  spoken.hidden=!words;
  // The frame goes round the move that the call announces.
  card.toggleAttribute('data-calling-preview',Boolean(calling && speaking['action-start']===cueTarget));
  card.toggleAttribute('data-called',Boolean(called));
  const cueStatus=called?'Call now':'Next move';
  if($('cue-label').textContent!==cueStatus)$('cue-label').textContent=cueStatus;
  $('lead-in-label').textContent=called?cueStatus:'Lead-in';
  badge.hidden=!calling || time<0;
  if(!speaking){
    delete card.dataset.phase;
    return upcoming;
  }
  // Count down to the move. When it begins, the reel rolls on and the name takes the current place.
  const left=-elapsed,label=String(Math.ceil(left));
  if(digit.textContent!==label)digit.textContent=label;
  const phase=left>2?'lead':left>1?'ready':'set';
  if(card.dataset.phase!==phase)card.dataset.phase=phase;
  countDown(card,digit,left,speaking['action-start']-speaking.start);
  return speaking;
}
const moveMeter=$('move-meter'),moveCells=$('move-cells'),callMark=$('call-mark');
let meterEvent,meterStep,currentCell;
function drawMoveMeter(event,next){
  moveMeter.hidden=time<0;
  if(moveMeter.hidden)return '';
  const countWidth=stripWidth/cycle;
  const step=countWidth*event.counts<12?event.counts:countWidth<5 || event.counts>32?4:1;
  if(meterEvent!==event || meterStep!==step){
    meterEvent=event;
    meterStep=step;
    parts[activeIndex%parts.length].append(moveMeter);
    moveCells.replaceChildren();
    for(let start=0;start<event.counts;start+=step){
      const cell=document.createElement('span');
      cell.className='move-cell';
      if(step===1 && start>0 && start%4===0)cell.classList.add('group-start');
      cell.style.setProperty('--start',start);
      cell.style.setProperty('--counts',Math.min(step,event.counts-start));
      moveCells.append(cell);
    }
  }
  const elapsed=Math.min(event.counts,Math.max(0,time-event.start));
  const shown=reducedMotion.matches && elapsed<event.counts?Math.floor(elapsed):elapsed;
  moveMeter.style.setProperty('--elapsed',shown);
  const cell=elapsed<event.counts?moveCells.children[Math.floor(elapsed/step)]:undefined;
  if(cell!==currentCell){
    currentCell?.classList.remove('current');
    cell?.classList.add('current');
    currentCell=cell;
  }
  const entry=next?.start-event.start;
  const marked=!next?.silent && elapsed<event.counts && entry>=0 && entry<event.counts;
  callMark.hidden=!marked;
  if(marked){
    callMark.style.setProperty('--entry',`${100*entry/event.counts}%`);
    callMark.classList.toggle('due',time>=next.start);
  }
  const until=marked?Math.ceil(next.start-time):0;
  const status=elapsed>=event.counts?'move complete':
    `move count ${1+Math.floor(elapsed)} of ${Math.ceil(event.counts)}`;
  return until>0?`${status}, call in ${until} ${until===1?'count':'counts'}`:
    marked?`${status}, call now`:status;
}
