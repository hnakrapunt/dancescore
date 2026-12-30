// The move panel is a reel of pages, one per move, in dance order from top to bottom.
// A step lands on the neighboring page: +1 is the next move, -1 the one before.
function stepTarget(side){
  if(side>0){
    const count=nextTarget(),finish=!looping && count>=roundStart()+cycle;
    return finish && atEnd()?null:{count,finish};
  }
  if(time<0)return null;
  const event=dance.events[atEnd()?activeIndex:activeIndex-1];
  return {count:Math.ceil(event?.start??firstCount),finish:false};
}
const nameBefore=index=>index>0?nameOf(dance.events[index-1]):'';
// What the panel will read after a step, to show under the finger before it is taken.
function pageAt({count,finish}){
  if(looping)count%=dance['duration-counts'];
  const index=finish?activeIndex:eventAt(count),event=dance.events[index];
  const form=Math.max(0,Math.min(dance['duration-counts']-cycle,Math.floor(count/cycle)*cycle));
  const {nextMove}=finish?{}:callAt(count,index,form+cycle);
  return {leadIn:count<0,earlier:nameBefore(index),figure:nameOf(event),teaching:event.teaching,
    upcoming:nextMove?nameOf(nextMove):''};
}
const instructions=document.querySelector('.instructions'),livePage=$('page');
const backKey=$('previous'),nextKey=$('next');
// A page has three lines, each holding a move's name: the move before, the current move and the next.
const linesOf=page=>['.earlier','.movement','.cue'].map(name=>page.querySelector(name));
const nameOn=line=>line.querySelector('.instruction')??line;
const rest=page=>linesOf(page).forEach(({style})=>{style.translate=style.scale=style.opacity='';});
// Where the name on each line of a page sits at rest, and the size of its type.
const measure=page=>{
  const {top}=page.getBoundingClientRect();
  return linesOf(page).map(line=>{
    const name=nameOn(line).getBoundingClientRect().top;
    // The line turns about its name, so the name alone decides where it lands.
    line.style.setProperty('--name-top',name-line.getBoundingClientRect().top+'px');
    return {line,shown:line.getClientRects().length>0,top:name-top,size:parseFloat(getComputedStyle(line).fontSize)};
  });
};
// While a move changes, `turn.ghost` is the other page, one step along the reel on `side`,
// and `shift` is how far the reel has rolled: 0 shows the live page and -side the other.
let turn=null,settling=0;
// Before the first move there is no current move: its instruction sits under the upcoming name.
function arrange(page,leadIn){
  const teaching=page.querySelector('.teaching');
  const home=page.querySelector(leadIn?'.cue':'.movement');
  page.classList.toggle('lead-in',leadIn);
  if(teaching.parentElement!==home)home.append(teaching);
}
// Write a page's words, with no call under way.
function fill(page,{leadIn,earlier,figure,teaching,upcoming,words=''}){
  arrange(page,leadIn);
  page.querySelector('.earlier').textContent=earlier;
  page.querySelector('.figure').textContent=figure;
  page.querySelector('.teaching').textContent=teaching;
  page.querySelector('.cue-text').textContent=upcoming;
  const spoken=page.querySelector('.spoken-call');
  spoken.textContent=words;
  spoken.hidden=!words;
  page.querySelector('.count').hidden=true;
  const cue=page.querySelector('.cue');
  delete cue.dataset.phase;
  for(const mark of ['data-calling-preview','data-called'])cue.removeAttribute(mark);
}
function pageCopy(view){
  const copy=livePage.cloneNode(true);
  copy.classList.add('ghost');
  copy.inert=true;
  copy.setAttribute('aria-hidden','true');
  copy.style.translate='';
  rest(copy);
  for(const node of [copy,...copy.querySelectorAll('[id]')])node.removeAttribute('id');
  if(view)fill(copy,view);
  return copy;
}
// Every page the dance can show, at its fullest: each move with its instruction, and under the
// next move's name the words of its call when they differ from the name.
function reelViews(){
  const called=i=>{
    const {silent,text}=prompts[i],name=nameOf(dance.events[i]);
    return !silent && spokenWords(text)!==spokenWords(name)?text:'';
  };
  const first=dance.events[0];
  const views=[
    {leadIn:true,earlier:'',figure:'',teaching:first.teaching,upcoming:nameOf(first),words:called(0)},
    ...dance.events.map((event,i)=>{
      const next=(i+1)%dance.events.length;
      return {leadIn:false,earlier:'',figure:nameOf(event),teaching:event.teaching,
        upcoming:nameOf(dance.events[next]),words:called(next)};
    }),
  ];
  return [...new Map(views.map(view=>[JSON.stringify(view),view])).values()];
}
function fitReel(){
  const probe=pageCopy();
  probe.classList.replace('ghost','sizing');
  livePage.after(probe);
  const tallest=Math.max(...reelViews().map(view=>{
    fill(probe,view);
    return probe.offsetHeight;
  }));
  probe.remove();
  instructions.style.setProperty('--reel',tallest+'px');
}
// The floor's box does not depend on the panel's height, so a fit cannot set off another.
new ResizeObserver(fitReel).observe(document.querySelector('.floor'));
document.fonts.ready.then(fitReel);
function place(shift){
  turn.shift=shift;
  const {side,live,other,row}=turn;
  // With nowhere to turn to, the whole page gives a little.
  if(!other){
    livePage.style.translate=`0 ${shift*row}px`;
    return;
  }
  const along=Math.max(0,Math.min(1,-shift*side));
  // A name travels to the place its move holds on the other page, changing size on the way,
  // and fades as its counterpart there appears. A line with no counterpart leaves the reel.
  const carry=({line,top,size},to,progress,away)=>{
    const end=to?.shown?to:{top:top+away*row/2,size};
    line.style.translate=`0 ${(end.top-top)*progress}px`;
    line.style.scale=1+(end.size/size-1)*progress;
    line.style.opacity=1-progress;
  };
  live.forEach((from,i)=>carry(from,other[i-side],along,-side));
  other.forEach((from,i)=>carry(from,live[i+side],1-along,side));
}
function openTurn(side,ghost,target=null){
  closeTurn();
  if(ghost)livePage.after(ghost);
  // One swipe reaches five lines of the current name, however the lines fall.
  turn={side,ghost,target,shift:0,row:5*parseFloat(getComputedStyle(instructions).fontSize),
    live:measure(livePage),other:ghost?measure(ghost):null};
  instructions.classList.toggle('turning',!reducedMotion.matches);
}
function closeTurn(){
  cancelAnimationFrame(settling);
  turn?.ghost?.remove();
  turn=null;
  livePage.style.translate='';
  rest(livePage);
  instructions.classList.remove('turning');
}
// Coast to rest from wherever the reel is, starting at the finger's speed in px/ms.
function settle(speed=0){
  const from=turn.shift,distance=Math.abs(from)*turn.row;
  const duration=Math.max(150,Math.min(340,1.6*distance/Math.max(.5,speed)));
  let began;
  cancelAnimationFrame(settling);
  settling=requestAnimationFrame(function frame(now){
    began??=now;
    const left=1-Math.min(1,(now-began)/duration);
    place(from*left**3);
    if(left)settling=requestAnimationFrame(frame);
    else closeTurn();
  });
}
// Run a navigation. When it lands on another page, roll that page in from `side`.
function turnPage(side,navigate,{from=0,speed=0}={}){
  const key=pageKey(),leaving=reducedMotion.matches?null:pageCopy();
  closeTurn();
  navigate();
  if(!leaving || pageKey()===key)return;
  openTurn(-side,leaving);
  place(from+side);
  settle(speed);
}
// Past halfway the page turns, and so does a flick. Flicking back cancels.
// `pull` is in rows, `along` in px/ms toward the turn.
const shouldTurn=(pull,along)=>along>-.15 && (pull>=.5 || (pull>=.22 && along>=.35));
backKey.onclick=()=>turnPage(-1,previousMove);
nextKey.onclick=()=>turnPage(1,nextMove);
$('earlier').onclick=()=>{
  const target=stepTarget(-1);
  if(target)turnPage(-1,()=>goTo(target.count));
};
$('figure').onclick=()=>seek(Math.ceil(dance.events[activeIndex].start));
$('cue').onclick=()=>{
  if(cueTarget!==null)turnPage(1,()=>goTo(Math.ceil(cueTarget)));
};
let drag=null,swiped=false;
// The panel owns its touches: no browser pan may cancel a swipe that starts on the text.
instructions.addEventListener('touchmove',e=>e.preventDefault(),{passive:false});
// A swipe is not a tap: swallow the click its release may raise.
instructions.addEventListener('click',e=>{
  if(!swiped || e.detail===0)return;
  swiped=false;
  e.stopPropagation();
},true);
instructions.onpointerdown=e=>{
  swiped=false;
  if(!e.isPrimary || e.pointerType==='mouse')return;
  // A swipe steps from the move on show when the finger landed, even if the dance moves on meanwhile.
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,down:e.clientY,tracking:false,samples:[[e.timeStamp,e.clientY]],
    targets:new Map([-1,1].map(side=>[side,stepTarget(side)]))};
};
instructions.onpointermove=e=>{
  if(drag?.id!==e.pointerId)return;
  drag.samples=[...drag.samples.filter(([at])=>e.timeStamp-at<100),[e.timeStamp,e.clientY]];
  const dx=e.clientX-drag.x;
  if(!drag.tracking){
    const dy=e.clientY-drag.y;
    if(Math.abs(dx)>12 && Math.abs(dx)>Math.abs(dy)){drag=null;return;}
    if(Math.abs(dy)<6 || Math.abs(dy)<Math.abs(dx)*1.2)return;
    // Measure from here, so the names start under the finger without a jump.
    drag.tracking=true;
    drag.y=e.clientY-Math.sign(dy);
    instructions.setPointerCapture(e.pointerId);
    closeTurn();
  }
  const dy=e.clientY-drag.y;
  if(!dy)return;
  const side=dy<0?1:-1;
  if(turn?.side!==side){
    const target=drag.targets.get(side);
    openTurn(side,target && !reducedMotion.matches?pageCopy(pageAt(target)):null,target);
  }
  // Follow the finger for one row. With nowhere to go, resist.
  const pull=Math.abs(dy)/turn.row;
  const rows=turn.target?Math.min(1,pull):.2*(1-Math.exp(-1.5*pull));
  if(!reducedMotion.matches)place(-side*rows);
};
function endDrag(e){
  if(drag?.id!==e.pointerId)return;
  const {tracking,down,samples}=drag;
  drag=null;
  swiped=tracking;
  if(!tracking || !turn)return;
  // Judge the whole gesture from where the finger landed, at its speed over the last tenth of a second.
  const [began,from]=samples.find(([at])=>e.timeStamp-at<100)??[e.timeStamp,e.clientY];
  const velocity=e.timeStamp>began?(e.clientY-from)/(e.timeStamp-began):0;
  const {side,target,shift,row}=turn,speed=Math.abs(velocity);
  const pull=Math.max(0,-side*(e.clientY-down))/row;
  if(e.type==='pointerup' && target && shouldTurn(pull,-side*velocity)){
    turnPage(side,()=>goTo(target.count),{from:shift,speed});
    try{navigator.vibrate?.(8);}catch{} // A light tick where the device offers one.
  }else if(reducedMotion.matches)closeTurn();
  else settle(speed);
}
document.addEventListener('pointerup',endDrag);
document.addEventListener('pointercancel',endDrag);
