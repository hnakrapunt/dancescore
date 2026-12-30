const strip=$('strip'), hint=$('hint'), timeline=$('timeline');
let stripWidth=strip.clientWidth;
new ResizeObserver(([entry])=>{
  if(stripWidth===entry.contentRect.width)return;
  stripWidth=entry.contentRect.width;
  draw();
}).observe(strip);
// A move goes by its call, the words a caller says for it. A move with nothing to say goes by its figure's name.
const nameOf=e=>e.call || e.figure.replaceAll('-',' ').replace(/^./,c=>c.toUpperCase());
const spokenWords=text=>text.toLowerCase().replace(/[\p{P}\s]+/gu,' ').trim();
const eventAt=count=>Math.max(0,dance.events.findLastIndex(e=>e.start<=count));
let activeIndex=0, previewIndex;
let scrubPointer=null,countTimer,previewWithCount;
const sections=new Map(dance.sections.map(s=>[s.start,s]));
const parts=formEvents.map(e=>{
  const section=sections.get(e.start);
  if(section){
    const group=document.createElement('div');
    group.className='section'+(section.start===0?' round':'');
    group.style.flex=String(section.counts);
    const label=document.createElement('span');
    label.className='caption';
    label.textContent=section.label==='Dance'?'':section.label;
    group.append(label);
    strip.append(group);
  }
  const part=document.createElement('i');
  part.className='part';
  part.style.flex=String(e.counts);
  strip.lastElementChild.append(part);
  return part;
});
function highlight(index,kind,on){
  if(index==null)return;
  index%=formEvents.length;
  parts[index].classList.toggle(kind,on);
  if(kind==='active')parts[index].parentElement.classList.toggle(kind,on);
}
function preview(index){
  highlight(previewIndex,'preview',false);
  previewIndex=index;
  highlight(index,'preview',true);
  hint.hidden=true;
}
function showTimelineHint(index,clientX){
  const withCount=timeline.classList.contains('show-count');
  if(previewIndex!==index || hint.hidden || previewWithCount!==withCount){
    previewWithCount=withCount;
    preview(index);
    const e=dance.events[index];
    $('before').textContent=e && index>0?nameOf(dance.events[index-1]):'';
    $('after').textContent=e && dance.events[index+1]?nameOf(dance.events[index+1]):'';
    $('preview').textContent=e?[roundLabel(e),e.section==='Dance'?'':e.section,nameOf(e),
      !withCount && Number.isInteger(e.counts)?`${e.counts} ${e.counts===1?'count':'counts'}`:''].filter(Boolean).join(' · '):'Lead-in';
    hint.hidden=false;
  }
  const width=hint.offsetWidth;
  const x=clientX-slider.getBoundingClientRect().left;
  hint.style.setProperty('--hint-x',Math.max(0,Math.min(slider.clientWidth-width,x-width/2))+'px');
}
function showCurrentHint(){
  const bounds=strip.getBoundingClientRect();
  showTimelineHint(time<0?null:activeIndex,bounds.left+bounds.width*Number(slider.value)/Number(slider.max));
}
function endScrubHint(){
  clearTimeout(countTimer);
  timeline.classList.remove('show-count');
  preview();
}
slider.onpointermove=pointer=>{
  if(timeline.classList.contains('show-count'))return;
  const bounds=strip.getBoundingClientRect();
  const offset=(pointer.clientX-bounds.left)/bounds.width;
  const count=roundStart()+Math.max(0,Math.min(Math.ceil(cycle)-1,Math.round(offset*cycle)));
  showTimelineHint(eventAt(count),pointer.clientX);
};
slider.onpointerleave=()=>{if(!timeline.classList.contains('show-count'))preview();};
slider.onpointerdown=event=>{
  if(event.button!==0)return;
  clearTimeout(countTimer);
  scrubPointer=event.pointerId;
  timeline.classList.add('show-count');
  showCurrentHint();
};
function endPointerScrub(event){
  if(event.pointerId!==scrubPointer)return;
  scrubPointer=null;
  endScrubHint();
  // The page that opened the dance may want to show what was gone to.
  if(event.type==='pointerup')window.dispatchEvent(new Event('scrubbed'));
}
document.addEventListener('pointerup',endPointerScrub,true);
document.addEventListener('pointercancel',endPointerScrub,true);
slider.onkeydown=event=>{
  if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End','PageUp','PageDown'].includes(event.key))return;
  clearTimeout(countTimer);
  timeline.classList.add('show-count');
  showCurrentHint();
  countTimer=setTimeout(endScrubHint,900);
};
slider.onblur=()=>{if(scrubPointer===null)endScrubHint();};
