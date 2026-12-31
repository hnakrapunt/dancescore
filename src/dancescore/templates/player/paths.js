// Under everything else on the floor: where each dancer will finish the move.
const ghosts=el('g',{id:'ghosts'},scene);
const tracks=el('g',{id:'tracks','stroke-linecap':'round','stroke-linejoin':'round'},scene);
// The color each dancer wears now. It also draws the path ahead and the ribbon behind.
const inks=dance.dancers.map(d=>palette[d.couple%palette.length]);
let pathFrames=[],remainingPaths=[],landings=new Map();
// How many times round a track winds, one way or the other.
function laps(points){
  const steps=points.filter((p,k)=>!k || Math.hypot(p[0]-points[k-1][0],p[1]-points[k-1][1])>.5);
  let turned=0;
  for(let k=2;k<steps.length;k++){
    const bend=Math.atan2(steps[k][1]-steps[k-1][1],steps[k][0]-steps[k-1][0])
      -Math.atan2(steps[k-1][1]-steps[k-2][1],steps[k-1][0]-steps[k-2][0]);
    turned+=bend-2*Math.PI*Math.round(bend/(2*Math.PI));
  }
  return Math.abs(turned)/(2*Math.PI);
}
// Small flourishes mark the moves while the dance plays or is exported. They follow the dance's
// own clock, so a GIF shows them too. A paused floor is the plain diagram.
let exporting=false;
const lively=()=>(playing || exporting) && !reducedMotion.matches;
const easeOut=t=>1-(1-Math.min(1,Math.max(0,t)))**3;
// A new move's paths are drawn out from the dancers, then tipped with their arrowheads. Arms
// reach out as hands are taken and draw back as they let go. Dancers standing out of a move
// are paler, changing over as it begins.
// Every path is drawn at the one speed, so a longer one takes longer.
const shootCounts=.4,shootSpeed=480,tipCounts=.2,armCounts=.375,settleCounts=.5,idleShade=.5;
// The dancers who take part in a move, as the compiler lists them.
const moversOf=index=>new Set(dance.events[index].dancing);
function updatePaths(){
  $('paths').setAttribute('aria-pressed',pathsVisible);
  $('paths').dataset.hint=pathsVisible?'Hide paths':'Show paths';
  tracks.style.display=ghosts.style.display=pathsVisible?'':'none';
}
updatePaths();
$('paths').onclick=()=>{
  pathsVisible=!pathsVisible;
  updatePaths();
  // Hidden paths are left undrawn, so start the move's paths afresh either way.
  lastEvent=null;
  draw();
};
reducedMotion.addEventListener('change',draw);
function showPaths(event){
  tracks.replaceChildren();
  // Dancers whose movement carries on past the move, as a couple crossing over while they
  // wait or one dancing on through a sequence, show its whole path, and where they finish it.
  // Everyone else's ends where the move does.
  const end=event.start+event.counts;
  const until=new Map((event.onward??[]).flatMap(({dancers,until})=>dancers.map(i=>[i,until])));
  pathFrames=dance.frames.filter(f=>f.count>=event.start&&f.count<=Math.max(end,...until.values()));
  const rest=dance.dancers.map((_,i)=>pathFrames.findLast(f=>f.count<=(until.get(i)??end)).poses[i]);
  pathFrames=pathFrames.map(f=>f.count<=end?f:{...f,poses:f.poses.map((pose,i)=>f.count<=(until.get(i)??end)?pose:rest[i])});
  remainingPaths=[];
  const index=dance.events.indexOf(event),before=dance.events[index-1];
  const carried=before?.round===event.round?(before.onward??[]).flatMap(({dancers})=>dancers):[];
  const dancing=moversOf(index);
  dance.dancers.forEach((_,i)=>{
    // A dancer who only steps aside for the others has no path of their own.
    if(!included(i) || !dancing.has(i))return;
    const points=pathFrames.map(f=>f.poses[i].slice(0,2).join(','));
    if(points.some(p=>p!==points[0]))remainingPaths.push({i,carried:carried.includes(i),
      path:el('polyline',{fill:'none',stroke:inks[i]},tracks),head:el('path',{fill:inks[i]},tracks)});
  });
  // The compiler settles who follows whom along a line and where each of their paths ends,
  // frame by frame, so a path never comes and goes while the move is danced. Every other
  // path runs to its end.
  const following=new Map((event.paths??[]).map(path=>[path.dancer,path]));
  for(const track of remainingPaths){
    const {leaders=[],cut}=following.get(track.i)??{};
    track.leaders=leaders;
    track.cut=cut??pathFrames.map(()=>pathFrames.length-1);
    // One who goes round and round, as in a swing.
    track.wound=laps(pathFrames.map(f=>f.poses[track.i]))>1.25;
  }
  // A dancer who winds round to finish the move somewhere else, or facing another way, is
  // shown where: their path runs to their partner, as in any turn, and not to where they
  // finish. Any other path shows where it ends by itself.
  const starts=pathFrames[0].poses,ends=pathFrames.at(-1).poses;
  landings=new Map(remainingPaths.filter(({i,wound})=>
    wound && (Math.hypot(ends[i][0]-starts[i][0],ends[i][1]-starts[i][1])>20
    || Math.abs(((ends[i][2]-starts[i][2])%360+540)%360-180)>60)).map(track=>[track.i,track]));
  ghostNodes.forEach((ghost,i)=>{
    const [x,y,angle]=ends[i];
    ghost.setAttribute('display',landings.has(i)?'inline':'none');
    // Unseen until the paths are drawn, so hidden paths leave nothing behind.
    ghost.setAttribute('opacity',0);
    ghost.setAttribute('transform',`translate(${x} ${y}) scale(${bounds.dancerScale}) rotate(${angle})`);
  });
}
// The distance still to go from each point of a track.
function remaining(points){
  const left=new Float64Array(points.length);
  for(let k=points.length-2;k>=0;k--)
    left[k]=left[k+1]+Math.hypot(points[k+1][0]-points[k][0],points[k+1][1]-points[k][1]);
  return left;
}
// For each frame of the move, how far along a dancer's track their path ends. A path that
// runs to the dancer in front stops short of them, with room for its arrowhead, and the room
// closes up as the path runs on to its own end. However the end is set, it gathers speed
// gently, from no slower than its dancer walks: it may stop at once, as when it meets the one
// in front, but never lurches forward. A longer, faster track gathers speed sooner.
function tipsOf(track){
  const points=pathFrames.map(f=>f.poses[track.i]),left=remaining(points),last=points.length-1;
  const along=k=>{
    const base=Math.min(last,Math.floor(k)),next=Math.min(last,base+1);
    return left[0]-(left[base]+(left[next]-left[base])*(k-base));
  };
  const room=17*bounds.dancerScale,surge=Math.max(.5,.15*left[0]/last);
  let pace=0;
  track.scale=bounds.dancerScale;
  track.length=left[0];
  track.tips=[];
  track.cut.forEach((cut,t)=>{
    const wanted=along(cut)-room*Math.min(1,(last-cut)/6),was=track.tips[t-1];
    // It keeps at least a frame ahead of its dancer, and never gains on them by a whole stretch.
    const walked=along(t)-along(t-1);
    const tip=t<2?wanted:Math.min(wanted,Math.max(was+Math.min(Math.max(pace,walked)+surge,walked+30),along(t+1)));
    pace=t?Math.max(0,tip-was):0;
    track.tips.push(tip);
  });
}
// Where each dancer goes in the rest of this move: a dashed line to an arrowhead.
function drawPaths(poses){
  if(!pathsVisible)return;
  const coming=pathFrames.filter(f=>f.count>Math.max(time,pathFrames[0].count));
  const width=3.4*bounds.dancerScale,size=7*bounds.dancerScale;
  tracks.setAttribute('stroke-width',width);
  tracks.setAttribute('stroke-dasharray',`${width*.6} ${width*2.2}`);
  // The frame at or before now. The points ahead are the dancer, then the frames after it.
  const at=pathFrames.length-coming.length-1;
  // A move that follows a lead-in has shown its paths already.
  const since=time-pathFrames[0].count;
  const shoots=lively() && since>=0 && (pathFrames[0].count>0 || firstCount>=0);
  const growing=shoots?easeOut(since/shootCounts):1;
  const next=pathFrames[at+1],between=next?Math.min(1,Math.max(0,(time-pathFrames[at].count)/(next.count-pathFrames[at].count))):0;
  const shot=shoots?since*shootSpeed:Infinity;
  for(const track of remainingPaths){
    const {i,path,head}=track;
    // A path carried on from the move before is already drawn.
    const ahead=[poses[i],...coming.map(f=>f.poses[i])].map(p=>p.slice(0,2));
    const left=remaining(ahead),end=ahead.length-1;
    // How far along the whole track the path ends, moving smoothly between the frames.
    if(track.scale!==bounds.dancerScale)tipsOf(track);
    const tipNow=track.tips[at]+((track.tips[at+1]??track.tips[at])-track.tips[at])*between;
    const follows=tipNow<track.length-1e-6,whole=tipNow-(track.length-left[0]);
    // While the path shoots out it ends part of the way along, at a point between two frames.
    const reach=track.carried?Infinity:shot,grown=reach>=whole;
    // Once the line is drawn its arrowhead grows on the end.
    const tipped=reach===Infinity?1:easeOut((since-whole/shootSpeed)/tipCounts);
    const drawn=Math.max(0,Math.min(whole,reach)),partial=!grown || follows;
    const reaches=ahead.findIndex((_,k)=>k && left[0]-left[k]>=drawn);
    const past=partial && reaches>0?reaches:end;
    // At the end of a move nothing is left ahead of the dancer.
    const before=Math.max(0,past-1),step=left[before]-left[past];
    const part=partial && step?(drawn-(left[0]-left[before]))/step:1;
    const tip=ahead[past].map((v,k)=>ahead[before][k]+(v-ahead[before][k])*part);
    // Listed from the far end, so the dashes stay still while the dancer uses them up.
    const shown=[tip,...ahead.slice(0,past).reverse()];
    const [x,y]=shown[0],back=whole>0 && grown && shown.find(([px,py])=>Math.hypot(px-x,py-y)>2);
    path.setAttribute('points',shown.map(p=>p.join(',')).join(' '));
    path.setAttribute('stroke-dashoffset',left[0]-drawn);
    path.style.visibility=coming.length && whole>0?'':'hidden';
    head.style.visibility=coming.length && back?'':'hidden';
    if(!back)continue;
    // The arrowhead shrinks away as its dancer arrives.
    const gap=Math.hypot(x-back[0],y-back[1]),near=size*Math.min(1,drawn/(4*size))*tipped;
    const dx=(x-back[0])/gap*near,dy=(y-back[1])/gap*near;
    head.setAttribute('d',`M${x+dx*.8} ${y+dy*.8}L${x-dx*.5-dy*.62} ${y-dy*.5+dx*.62}L${x-dx*.5+dy*.62} ${y-dy*.5-dx*.62}Z`);
  }
  // A landing place appears with the move's paths, stays as it is, and fades as its dancer
  // arrives for the last time: by how far they have yet to travel, not how near they are,
  // so swinging past it changes nothing. It lies under the dancers, so anyone else who
  // stands on it covers it.
  for(const [i,{carried}] of landings){
    const away=remaining([poses[i],...coming.map(f=>f.poses[i])].map(p=>p.slice(0,2)))[0];
    ghostNodes[i].setAttribute('opacity',coming.length?(carried?1:growing)*Math.min(1,away/60):0);
  }
}
