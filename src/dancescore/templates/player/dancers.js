// One color dresses a dancer, the path ahead and the ribbon behind.
function tint(i,color){
  const {body,label}=nodes[i];
  inks[i]=color;
  body.setAttribute('fill',color);
  label.classList.toggle('dark',darkInk[color]);
  ribbons[i].group.setAttribute('stroke',color);
  ghostNodes[i].style.color=color;
  for(const {path,head} of remainingPaths.filter(track=>track.i===i)){
    path.setAttribute('stroke',color);
    head.setAttribute('fill',color);
  }
}
// Each dancer trails a short ribbon: a fifth of a body wide just behind it, thinning to
// nothing two counts back. It shows the direction of travel and stays under the paths ahead.
const trails=el('g',{id:'trails','stroke-linecap':'round'},scene);
tracks.before(trails);
const ribbonCounts=2,ribbonSteps=12,ribbonWidth=7;
// A ribbon is a run of round-ended strokes. Its group blends them as one shape.
const ribbons=dance.dancers.map((_,i)=>{
  const group=el('g',{opacity:.36,stroke:inks[i]},trails);
  return {group,strokes:Array.from({length:ribbonSteps},()=>el('line',{},group))};
});
// A ribbon covers no time before `since` and is drawn in by `until`,
// so a loop over that span starts and ends with a clear floor.
function showTrails(poses,since=0,until=Infinity){
  const reach=Math.min(ribbonCounts,time-since,until-time);
  const visible=pathsVisible && !reducedMotion.matches && reach>0;
  trails.style.display=visible?'':'none';
  if(!visible)return;
  const past=Array.from({length:ribbonSteps+1},(_,k)=>k?frameAt(time-k*reach/ribbonSteps).poses:poses);
  const width=k=>ribbonWidth*bounds.dancerScale*(1-(k+.5)/ribbonSteps)**1.2;
  ribbons.forEach(({strokes},i)=>{
    if(!included(i))return;
    strokes.forEach((stroke,k)=>{
      const [x1,y1]=past[k][i],[x2,y2]=past[k+1][i];
      const moved=Math.hypot(x2-x1,y2-y1)>.05;
      for(const [name,value] of [['x1',x1],['y1',y1],['x2',x2],['y2',y2]])stroke.setAttribute(name,value.toFixed(2));
      stroke.setAttribute('stroke-width',moved?width(k).toFixed(2):0);
    });
  });
}
// Dancers who stand out of a move are paler than those who dance it: washed toward the
// floor's color, and still solid, so nothing shows through them.
function showIdle(index){
  const {start}=dance.events[index],now=moversOf(index);
  const before=index && lively()?moversOf(index-1):now;
  const settled=lively()?easeOut((time-start)/settleCounts):1;
  const level=(moving,i)=>!moving.size || moving.has(i)?1:idleShade;
  nodes.forEach(({body,label},i)=>{
    const strength=level(before,i)+(level(now,i)-level(before,i))*settled;
    const wash=color=>strength<1?`color-mix(in srgb,${color} ${Math.round(100*strength)}%,var(--bg))`:'';
    body.style.fill=wash(inks[i]);
    body.style.stroke=wash('light-dark(#352633,#eadbc9)');
    label.style.opacity=strength<1?(.35+.65*strength).toFixed(2):'';
    // A dancer at full strength carries no styling of its own.
    for(const node of [body,label])if(!node.getAttribute('style'))node.removeAttribute('style');
  });
}
// How far two arms have reached toward each other: out as hands are taken, back as they let go.
const frameStep=dance.frames[1].count-dance.frames[0].count;
function reached(hold){
  if(!lively())return 1;
  const key=hold.slice(0,4).join(),held=t=>frameAt(t).hands.some(other=>other.slice(0,4).join()===key);
  const steps=Math.ceil(armCounts/frameStep),part=(time/frameStep%1+1)%1;
  const run=way=>{let n=0;while(n<steps && held(time+way*(n+1)*frameStep))n++;return n;};
  const since=(run(-1)+part)*frameStep,left=(run(1)+1-part)*frameStep;
  return easeOut(Math.min(since,left)/armCounts);
}
// Arms are drawn in the bodies' own outline, so a hold reads as one shape.
const hands=el('g',{id:'hands','stroke-linecap':'round'},scene);
function dancer(parent,d){
  const g=el('g',{'data-dancer':d.id},parent);
  const body=el('g',{class:'dancer-body',fill:palette[d.couple%palette.length]},g);
  el('circle',{cx:0,cy:-11,r:8},body);
  if(d.role==='men')el('rect',{x:-18,y:-11,width:36,height:22,rx:1},body);
  else el('ellipse',{cx:0,cy:0,rx:18,ry:11},body);
  // The shape already tells men from women, so the label carries only the couple's number.
  return {g,body,label:el('text',{x:0,y:5.7,class:'dancer-label'},g)};
}
const nodes=dance.dancers.map(d=>dancer(scene,d));
// Hands held up, in an arch or for a turn under them, are drawn over whoever is under them:
// over every dancer but the ones whose arms they are, who are moved above them meanwhile.
const raised=el('g',{id:'raised','stroke-linecap':'round'},scene);
// A landing place is the dancer's own shape in four layers: glow, rim, a cover that hides
// the lines inside, and a tint.
const ghostNodes=dance.dancers.map(d=>{
  const g=el('g',{},ghosts);
  for(const layer of ['rim','cover']){
    const part=el('g',{class:layer},g);
    el('circle',{cx:0,cy:-11,r:8},part);
    if(d.role==='men')el('rect',{x:-18,y:-11,width:36,height:22,rx:1},part);
    else el('ellipse',{cx:0,cy:0,rx:18,ry:11},part);
  }
  return g;
});
function showSet(round){
  const group=focused?firstSets[round-1]:null;
  // Center a hands four, easing back to its real position as the third row joins.
  if(group?.size===4 && firstSets.length>1 && !reducedMotion.matches){
    const start=(round-1)*cycle;
    const enter=round===1?1:ease(time-start);
    const exit=round===firstSets.length?1:ease(start+cycle-time);
    const rows=dance.frames[0].poses;
    scene.setAttribute('transform',`translate(0 ${(rows[2][1]-rows[0][1])*.5*enter*exit})`);
  }else scene.removeAttribute('transform');
  if(group===visibleSet)return;
  visibleSet=group;
  nodes.forEach(({g},i)=>{
    g.style.display=included(i)?'':'none';
    ribbons[i].group.style.display=g.style.display;
  });
  const units=(group?`${group.size/unitSize} of `:'')+dance.dancers.length/unitSize;
  $('meta').textContent=[dance.formation.replaceAll('-',' '),`${units} ${unitName}`,
    Number.isInteger(cycle)?cycle+' counts':'',dance.tempo+' counts/min'].filter(Boolean).join(' · ');
}
