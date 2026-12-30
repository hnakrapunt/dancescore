function frameAt(t){const frames=dance.frames;let lo=0,hi=frames.length-1;while(lo<hi){const mid=Math.ceil((lo+hi)/2);if(frames[mid].count<=t)lo=mid;else hi=mid-1;}const a=frames[lo],b=frames[Math.min(lo+1,frames.length-1)],u=Math.max(0,Math.min(1,(t-a.count)/(b.count-a.count||1)));return {poses:a.poses.map((p,i)=>p.map((v,k)=>v+(b.poses[i][k]-v)*u)),hands:a.hands};}
// The compiled dance moves at one steady pace and turns corners in an instant. Blurring it
// over a third of a count each way eases every start, stop and change of direction.
const easeSpan=.35,easeTaps=[[-1,1],[-.5,2],[0,3],[.5,2],[1,1]].map(([at,weight])=>[at*easeSpan,weight/9]);
// Going round again is eased like any other join: past the end, the average reads on into
// the start of whoever begins where this dancer finishes, and after a lap it reads back.
function poseAt(t){
  const frame=frameAt(t);
  if(reducedMotion.matches)return frame;
  const span=dance['duration-counts'],on=handOn && (looping || exporting),back=on && (lapped || exporting);
  // A facing read from the other end is taken the short way round from this one.
  const near=(value,to)=>to+((value-to+180)%360+360)%360-180;
  // Over the last sample of the dance each dancer comes round to face as the next one begins.
  const [before,final]=dance.frames.slice(-2),begin=dance.frames[0].poses;
  const closing=when=>{
    const poses=frameAt(when).poses,share=Math.max(0,(when-before.count)/(final.count-before.count));
    return i=>poses[i].with(2,poses[i][2]+share*(near(begin[handOn[i]][2],final.poses[i][2])-final.poses[i][2]));
  };
  const reading=when=>{
    if(when>span && on){const poses=frameAt(when-span).poses;return i=>poses[handOn[i]];}
    if(when<0 && t>=0 && back){const pose=closing(when+span);return i=>pose(handOn.indexOf(i));}
    if(on)return closing(when);
    const poses=frameAt(when).poses;
    return i=>poses[i];
  };
  /** @type {[(i:number)=>number[],number][]} */
  const taps=easeTaps.map(([at,weight])=>[reading(t+at),weight]);
  return {...frame,poses:frame.poses.map((own,i)=>{
    /** @type {[number[],number][]} */
    const read=taps.map(([pose,weight])=>[pose(i),weight]);
    return own.map((value,k)=>read.reduce((sum,[pose,weight])=>sum+(k===2?near(pose[2],value):pose[k])*weight,0));
  })};
}
// One pass through the compiled rounds can leave the dancers in one another's starting places.
// `handOn[track]` is the track that starts where this one finishes, when every track has one.
const handOn=(()=>{
  const start=dance.frames[0].poses,finish=dance.frames.at(-1).poses;
  const next=finish.map(([x,y],i)=>start.findIndex(([x0,y0],j)=>
    Math.hypot(x-x0,y-y0)<.5 && dance.dancers[j].role===dance.dancers[i].role));
  return next.includes(-1) || new Set(next).size<next.length?null:next;
})();
const home=()=>dance.dancers.map((_,track)=>track);
// The dancer on each track. Going round again, everyone carries on from where they
// finished, so a loop never sends them back to their first places.
let wearing=home(),lapped=0;
function lapOn(){
  lapped++;
  if(handOn)wearing=handOn.map((_,track)=>wearing[handOn.indexOf(track)]);
}
// A circle or mixer numbers each dancer's own couple, so the number travels with the dancer.
// A longways number is the place danced this round, so it stays with the track.
const ownNumbers=dance.places.every(round=>round.every((place,i)=>place===dance.dancers[i].couple));
function drawDancers(frame,round=Math.min(dance.events.at(-1).round,Math.floor(Math.max(0,time)/cycle)+1)){
  nodes.forEach(({g,body,label},i)=>{
    if(!included(i))return;
    const [x,y,angle]=frame.poses[i];
    const who=ownNumbers?wearing[i]:i;
    const place=placeOf(round,who),number=place<0?'':String(place+1);
    if(label.textContent!==number)label.textContent=number;
    g.setAttribute('transform',`translate(${x} ${y}) scale(${bounds.dancerScale})`);
    body.setAttribute('transform',`rotate(${angle})`);
    tint(i,colorOf(dance.dancers[wearing[i]],round,who));
  });
  // An arm runs from the shoulder of the hand given, just inside the body's edge.
  const shoulder=([x,y,angle],hand)=>{
    const reach=(hand==='left'?-15:15)*bounds.dancerScale,turn=angle*Math.PI/180;
    return [x+reach*Math.cos(turn),y+reach*Math.sin(turn)];
  };
  hands.replaceChildren();
  raised.replaceChildren();
  hands.style.strokeWidth=raised.style.strokeWidth=1.7*bounds.dancerScale;
  // A raised hold names which of its two dancers, if either, is under it. The other stays
  // on top of their own arm.
  const above=new Set(frame.hands.flatMap(([a,b,,,under])=>under?[a,b].filter(i=>!under.includes(i)):[]));
  const order=[...above].sort().join();
  if(order!==raised.dataset.above){
    raised.dataset.above=order;
    raised.before(...nodes.filter((_,i)=>!above.has(i)).map(({g})=>g));
    raised.after(...nodes.filter((_,i)=>above.has(i)).map(({g})=>g));
  }
  for(const hold of frame.hands){
    const [a,b,ah,bh,up]=hold,layer=up?raised:hands;
    if(!included(a)||!included(b))continue;
    const [x1,y1]=shoulder(frame.poses[a],ah),[x2,y2]=shoulder(frame.poses[b],bh);
    // Each arm reaches half the way to the other, and they meet as one line.
    const half=reached(hold)/2;
    if(half>=.5){el('line',{x1,y1,x2,y2},layer);continue;}
    el('line',{x1,y1,x2:x1+(x2-x1)*half,y2:y1+(y2-y1)*half},layer);
    el('line',{x1:x2,y1:y2,x2:x2+(x1-x2)*half,y2:y2+(y1-y2)*half},layer);
  }
}
function draw(){
  const complete=!playing && stoppingAt!==null && time>=stoppingAt;
  const index=eventAt(complete?stoppingAt-.0001:time), event=dance.events[index];
  showSet(event.round);
  const f=poseAt(time);
  showBeat();
  drawDancers(f,event.round);
  const leadIn=time<0;
  let leaving=null;
  if(event!==lastEvent||lastReady!==leadIn){
    // While the dance plays, the reel rolls on by itself as each move begins.
    const onward=lastEvent && !leadIn && index===(lastReady?0:(activeIndex+1)%dance.events.length);
    if(playing && onward && !turn && !drag && !reducedMotion.matches)leaving=pageCopy();
    showPaths(event);
    const figure=$('figure'),earlier=$('earlier'),before=nameBefore(index);
    arrange(livePage,leadIn);
    earlier.textContent=before;
    earlier.setAttribute('aria-label','Back to '+before);
    earlier.disabled=!before;
    figure.textContent=nameOf(event);
    figure.setAttribute('aria-label','Restart '+nameOf(event));
    $('teaching').textContent=event.teaching;
    highlight(activeIndex,'active',false);
    activeIndex=index;
    highlight(index,'active',true);
    lastEvent=event;
    lastReady=leadIn;
  }
  backKey.disabled=time<=firstCount;
  nextKey.disabled=!stepTarget(1);
  const moveTiming=drawMoveMeter(event,drawCue());
  if(leaving){
    openTurn(-1,leaving);
    place(1);
    settle();
  }
  drawPaths(f.poses);
  showTrails(f.poses);
  showIdle(index);
  $('progress').textContent=complete?'Complete':'Current move';
  const elapsed=time-(event.round-1)*cycle;
  const current=Math.min(roundCounts,1+Math.floor(elapsed));
  $('position').hidden=time<0;
  currentCount.textContent=String(current);
  const formTime=stoppingAt!==null && time===stoppingAt?cycle:Math.max(0,time-roundStart());
  slider.value=String(Math.floor(formTime));
  const sliderText=time<0?'Lead-in':
    [roundLabel(event),nameOf(event),`count ${current} of ${roundCounts}`,moveTiming].filter(Boolean).join(', ');
  if(slider.getAttribute('aria-valuetext')!==sliderText)slider.setAttribute('aria-valuetext',sliderText);
  strip.style.setProperty('--played',100*Math.min(1,formTime/cycle)+'%');
  syncLink();
}
