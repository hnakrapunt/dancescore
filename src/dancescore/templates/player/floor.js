const palette=__PALETTE__;
const colorMode=dance.appearance?.['color-by'];
// A light body takes a dark number and a dark body a light one, whichever contrasts more.
const darkInk=Object.fromEntries([...palette,'#788887'].map(color=>{
  const [r,g,b]=[1,3,5].map(i=>parseInt(color.slice(i,i+2),16)/255)
    .map(c=>c<=.04045?c/12.92:((c+.055)/1.055)**2.4);
  return [color,.2126*r+.7152*g+.0722*b>.21];
}));
// A couple's place in its set this round, as a caller numbers it: 0 for the ones,
// 1 for the twos, and -1 while waiting out.
const placeOf=(round,index)=>dance.places[round-1][index];
function colorOf(d,round,index){
  if(colorMode==='role')return palette[d.role==='men'?0:1];
  if(colorMode==='position'){
    const slot=placeOf(round,index);
    return slot<0?'#788887':palette[slot%palette.length];
  }
  return palette[d.couple%palette.length];
}
function el(tag,attrs={},parent=svg){const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);parent.appendChild(e);return e;}
const cycle=dance['cycle-counts'];
const longways=dance.dancers.length>4 && dance.lengthwise;
// Dancers stand in couples, or in lines of three.
const unitSize=dance.dancers.filter(d=>d.couple===0).length,unitName=dance.units;
const focusButton=$('focus');
focusButton.hidden=!longways || dance.dancers.length<=3*unitSize || !dance['longways-groups'].length;
let focused=!focusButton.hidden && prefs.get('focus')==='1';
const firstSets=focusButton.hidden?[]:dance['longways-groups'].map(groups=>
  new Set(groups[0].length===unitSize?[...groups[0],...groups[1]]:groups[0]));
let visibleSet;
const included=i=>!visibleSet || visibleSet.has(i);
const stage=svg.parentElement,bandstand=stage.querySelector('.band');
const windowPath=el('path',{},el('clipPath',{id:'floor-window'}));
const orientation=el('g',{},el('g',{'clip-path':'url(#floor-window)'}));
const scene=el('g',{},orientation);
let bounds;
// Use one scale for an entire play-through. Never crop a cast or a waiting crossover.
function floorBounds(focused){
  let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
  for(const frame of dance.frames){
    const group=focused?firstSets[Math.min(firstSets.length-1,Math.floor(frame.count/cycle))]:null;
    for(const i of group??frame.poses.keys()){
      const [x,y]=frame.poses[i];
      minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y);
    }
  }
  const cx=(minX+maxX)/2, cy=(minY+maxY)/2;
  let reachX=(maxX-minX)/2, reachY=(maxY-minY)/2;
  if(!longways){
    for(const frame of dance.frames)for(const [x,y] of frame.poses)
      reachX=reachY=Math.max(reachX,reachY,Math.hypot(x-cx,y-cy));
  }
  return {cx,cy,reachX,reachY};
}
function fitFloor(){
  focusButton.setAttribute('aria-pressed',focused);
  focusButton.dataset.hint=focused?`Show all ${unitName}`:'Focus on first set';
  bounds=floorBounds(focused);
  layoutFloor();
}
// A dancer's own reach from its center at scale 1: a shoulder corner and its outline.
const dancerReach=23;
// A GIF always has the band on the left. The player turns a long set that way where it fits better.
function layoutFloor(bandLeft=false){
  const {cx,cy,reachX,reachY}=bounds;
  const width=stage.clientWidth,height=stage.clientHeight,band=bandstand.clientHeight;
  // Allow for the bandstand above, or on the left with matching space on the right.
  const fit=margin=>{
    const w=reachX+margin,h=reachY+margin;
    const upright=Math.min(width/(2*w),(height-band-4)/(2*h));
    const sideways=Math.min((width-2*band-4)/(2*h),(height-6)/(2*w));
    const left=bandLeft || longways && sideways>upright;
    return {left,margin,scale:Math.max(.001,left?sideways:upright)};
  };
  // Dancers are always twice life size, the size the figures are laid out for: at their
  // closest they touch, at 76 units apart, and never overlap.
  const dancerScale=2;
  const {left,margin,scale}=fit(dancerReach*dancerScale+6);
  let w=reachX+margin,h=reachY+margin;
  stage.classList.toggle('band-left',left);
  svg.setAttribute('aria-label','Dancers viewed from above, band at the '+(left?'left':'top'));
  if(left){
    orientation.setAttribute('transform',`rotate(-90 ${cx} ${cy})`);
    [w,h]=[h,w];
  }else orientation.removeAttribute('transform');
  svg.setAttribute('viewBox',`${cx-w} ${cy-h} ${2*w} ${2*h}`);
  bounds.left=left;
  bounds.scale=scale;
  bounds.dancerScale=dancerScale;
  if(left)stage.style.setProperty('--band-x',`${width/2-w*scale-band/2-1}px`);
  const radius=longways?margin:w;
  const arc=`A${radius} ${radius} 0 0 1`;
  const d=`M0 ${-h} H${w-radius} ${arc} ${w} ${radius-h}
    V${h-radius} ${arc} ${w-radius} ${h} H${radius-w} ${arc} ${-w} ${h-radius}
    V${radius-h} ${arc} ${radius-w} ${-h} Z`;
  windowPath.setAttribute('d',d);
  windowPath.setAttribute('transform',`translate(${cx} ${cy})`);
}
// The floor owns touch gestures so the document cannot bounce or pinch-zoom.
stage.addEventListener('touchmove',e=>e.preventDefault(),{passive:false});
document.addEventListener('wheel',e=>{if(e.ctrlKey || e.metaKey)e.preventDefault();},{passive:false});
document.addEventListener('gesturestart',e=>e.preventDefault(),{passive:false});
fitFloor();
focusButton.onclick=()=>{
  focused=!focused;
  fitFloor();
  lastEvent=null;
  draw();
};
new ResizeObserver(()=>{layoutFloor();draw();}).observe(stage);
