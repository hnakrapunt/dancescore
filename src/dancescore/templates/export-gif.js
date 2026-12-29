// Frames come from the player's own drawing, so movement, colors and paths match playback.
// Each one is posed, copied and put back before the browser paints, so the visible player never moves.
// Frame rate and size steps, best first. An export uses the first step that fits its size budget.
// Smooth motion matters more than size, so the picture shrinks before the frame rate drops.
// GIF timing is in hundredths of a second: these rates give every frame the same delay.
const gifPlans=[[20,640],[20,480],[20,400],[20,320],[100/6,320],[12.5,320],[12.5,280],[10,280]];
const gifColors=32,gifWholeBytes=24e6,gifFormBytes=5e6,gifLongest=600;
// List who dances each track on every pass through the rounds until all of them are home again.
function gifPasses(){
  const passes=[home()];
  // A finish that is not an exchange of places, or a cycle that runs too long, exports one pass.
  if(!handOn)return passes;
  const limit=gifLongest*speed*dance.tempo/60/dance['duration-counts'];
  for(;;){
    const last=passes.at(-1),next=handOn.map((_,track)=>last[handOn.indexOf(track)]);
    if(next.every((dancer,track)=>dancer===track))return passes;
    if(passes.push(next)>limit)return [home()];
  }
}
// A dance that repeats exports whole while looping is on, and one form otherwise.
const gifScope=()=>{
  const repeats=dance['duration-counts']>cycle || gifPasses().length>1;
  const whole=looping && repeats;
  return {whole,label:'Save GIF'+(repeats?whole?' of the whole dance':' of this form':'')};
};
// Later frames repaint only what changed, cropped to the changed area.
function gifChange(previous,next,width,clear){
  let top=Infinity,left=width,right=-1,bottom=-1;
  for(let p=0;p<next.length;p++)if(next[p]!==previous[p]){
    const x=p%width,y=(p-x)/width;
    top=Math.min(top,y);bottom=y;left=Math.min(left,x);right=Math.max(right,x);
  }
  if(right<0)return null;
  const size=[right-left+1,bottom-top+1],pixels=new Uint8Array(size[0]*size[1]);
  let run=clear;
  // An unchanged pixel may show through or be repainted. Continue the current run where possible.
  for(let y=0,i=0;y<size[1];y++)for(let x=0,p=(top+y)*width+left;x<size[0];x++,p++,i++)
    pixels[i]=run=next[p]!==previous[p] || next[p]===run?next[p]:clear;
  return {pixels,left,top,size};
}
function writeGifChange(output,{pixels,left,top,size},options){
  const at=output.bytesView().length;
  output.writeFrame(pixels,...size,{...options,transparent:true,dispose:1});
  // gifenc places frames at the origin. The position follows the 8-byte control block and separator.
  const bytes=new DataView(output.buffer);
  bytes.setUint16(at+9,left,true);
  bytes.setUint16(at+11,top,true);
}
// The floor's part of draw(), at the current count.
function poseFloor(event,since,until){
  const frame=poseAt(time);
  showSet(event.round);
  drawDancers(frame,event.round);
  showPaths(event);
  drawPaths(frame.poses);
  showTrails(frame.poses,since,until);
  showIdle(dance.events.indexOf(event));
}
const gifLook=()=>[svg.getAttribute('viewBox'),stage.className,bounds.dancerScale,focused,pathsVisible,
  getComputedStyle(document.documentElement).backgroundColor].join();
let gifRendering=false;
async function renderGif({fps=20,width=640,onProgress=()=>{},signal}={}){
  if(gifRendering)throw Error('A GIF is already being rendered.');
  fps=Math.max(1,Math.min(30,fps));
  width=Math.max(160,Math.min(960,width));
  const {whole}=gifScope();
  const span=dance['duration-counts'];
  const passes=whole?gifPasses():[home()];
  const start=whole?0:(dance.events[activeIndex].round-1)*cycle;
  const counts=whole?span*passes.length:cycle;
  // The GIF runs at the playback speed set when it starts.
  const seconds=counts*60/dance.tempo/speed;
  const budget=(counts>cycle?gifWholeBytes:gifFormBytes)*.9;
  const plans=[[fps,width],...gifPlans].map(([rate,size])=>[Math.min(rate,fps),Math.min(size,width)])
    .filter(([rate,size],i,all)=>!i || rate!==all[i-1][0] || size!==all[i-1][1]);
  const canvas=document.createElement('canvas');
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  const {width:floorWidth,height:floorHeight}=svg.viewBox.baseVal;
  const background=getComputedStyle(document.documentElement).backgroundColor;
  const look=gifLook();
  const properties=['fill','stroke','stroke-width','stroke-linecap','stroke-linejoin',
    'stroke-dasharray','opacity','visibility','display','font-family','font-size','font-weight',
    'text-anchor','paint-order','vector-effect'];
  function copyFloor(count){
    // Colors, paths and framing are fixed when the export starts.
    if(gifLook()!==look)throw new DOMException('The view changed during the export.','InvalidStateError');
    const pass=whole?Math.floor(count/span):0,now=time,worn=wearing;
    try{
      exporting=true;
      time=count-pass*span;
      // A dancer who has changed places keeps their own color, and number in a circle, on the next pass.
      wearing=passes[pass%passes.length];
      // Ribbons begin and end empty, so the loop closes on a clear floor.
      poseFloor(dance.events[eventAt(time)],start,start+(whole?span:cycle));
      const clone=svg.cloneNode(true);
      const originals=[svg,...svg.querySelectorAll('*')];
      const copies=[clone,...clone.querySelectorAll('*')];
      originals.forEach((node,j)=>{
        // A ribbon's strokes carry their whole look as attributes.
        if(node.parentNode?.parentNode===trails)return;
        const style=getComputedStyle(node);
        for(const key of properties)copies[j].style.setProperty(key,style.getPropertyValue(key));
        if(node.classList.contains('dancer-label'))copies[j].style.transform=style.transform;
      });
      return clone;
    }finally{
      exporting=false;
      time=now;
      wearing=worn;
      poseFloor(lastEvent);
    }
  }
  async function paint(count){
    signal?.throwIfAborted();
    const clone=copyFloor(count);
    clone.style.cssText='display:block';
    clone.setAttribute('xmlns',ns);
    clone.setAttribute('width',canvas.width);
    clone.setAttribute('height',canvas.height);
    const url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)],{type:'image/svg+xml'}));
    try{
      const image=new Image();
      image.src=url;
      await image.decode();
      ctx.fillStyle=background;
      ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(image,0,0,canvas.width,canvas.height);
    }finally{URL.revokeObjectURL(url);}
    return ctx.getImageData(0,0,canvas.width,canvas.height).data;
  }
  // Sample the export to choose its colors and estimate its size at one frame rate and width.
  async function plan([rate,size]){
    const scale=size/Math.max(floorWidth,floorHeight);
    canvas.width=Math.max(1,Math.round(floorWidth*scale));
    canvas.height=Math.max(1,Math.round(floorHeight*scale));
    const frames=Math.ceil(seconds*rate),step=counts/frames;
    const sample=(k,spread)=>start+step*Math.floor(frames*(k+.37)/spread);
    const shades=Math.min(6,frames),colors=new Uint8Array(shades*canvas.width*canvas.height*4);
    for(let k=0;k<shades;k++)colors.set(await paint(sample(k,shades)),k*colors.length/shades);
    // Keep the last palette slot for pixels that show through from the frame before.
    const palette=gifenc.quantize(colors,gifColors-1);
    const options={transparentIndex:palette.length,colorDepth:Math.max(2,Math.ceil(Math.log2(palette.length+1)))};
    const index=async count=>gifenc.applyPalette(await paint(count),palette);
    const probe=gifenc.GIFEncoder();
    probe.writeFrame(await index(start),canvas.width,canvas.height,{...options,palette});
    const opening=probe.bytesView().length,spread=Math.min(24,frames);
    for(let k=0;k<spread;k++){
      const at=sample(k,spread);
      const change=gifChange(await index(at),await index(at+step),canvas.width,palette.length);
      if(change)writeGifChange(probe,change,options);
    }
    const bytes=opening+(probe.bytesView().length-opening)/spread*(frames-1);
    return {rate,size,frames,step,palette,options,bytes};
  }
  gifRendering=true;
  try{
    let chosen;
    for(const [i,[rate,size]] of plans.entries()){
      // Skip steps that the last measurement already puts well over budget.
      const likely=chosen?chosen.bytes*rate/chosen.rate*(size/chosen.size)**1.3:0;
      if(likely>budget*1.25 && i<plans.length-1)continue;
      chosen=await plan([rate,size]);
      if(chosen.bytes<=budget)break;
    }
    const {frames,step,palette,options}=chosen;
    const output=gifenc.GIFEncoder();
    let previous,pending;
    for(let i=0;i<frames;i++){
      const indexed=gifenc.applyPalette(await paint(start+i*step),palette);
      // GIF delays are hundredths of a second. Round cumulative times to avoid drift.
      const delay=10*(Math.round((i+1)*seconds/frames*100)-Math.round(i*seconds/frames*100));
      const change=previous && gifChange(previous,indexed,canvas.width,palette.length);
      // A frame that repeats the one before only extends its delay.
      if(previous && !change)pending.delay+=delay;
      else{
        pending?.write();
        pending={delay,write(){
          if(change)writeGifChange(output,change,{...options,delay:this.delay});
          else output.writeFrame(indexed,canvas.width,canvas.height,{...options,palette,delay:this.delay,repeat:0,dispose:1});
        }};
      }
      previous=indexed;
      onProgress((i+1)/frames);
      if(i%4===0)await new Promise(resolve=>setTimeout(resolve,0));
    }
    pending.write();
    output.finish();
    return new Blob([output.bytes()],{type:'image/gif'});
  }finally{gifRendering=false;}
}
let exportController,readyGif=null;
const exportButton=$('export-gif'),exportPercent=$('export-percent'),exportStatus=$('export-status');
// A touch device that can hand a file to other apps shares the GIF. Elsewhere it downloads.
const gifFile=gif=>new File([gif],
  (dance.title.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'dance')+'.gif',{type:'image/gif'});
const sharesGif=matchMedia('(pointer:coarse)').matches && Boolean(navigator.canShare?.({files:[gifFile('')]}));
exportButton.toggleAttribute('data-share',sharesGif);
// Everything a finished GIF depends on. One made before any of it changed is not shared.
const gifMade=()=>[gifLook(),speed,looping,gifScope().whole || dance.events[activeIndex].round].join();
function labelExport(){
  const label=exportController?'Cancel GIF export':readyGif?'Share GIF':gifScope().label;
  exportButton.setAttribute('aria-label',label);
  exportButton.title=label;
  exportButton.toggleAttribute('data-ready',Boolean(readyGif));
  exportButton.dataset.caption=readyGif?'Share':'GIF';
}
labelExport();
// The loop button's own handler runs first, so this reads the new setting.
$('loop').addEventListener('click',labelExport);
function downloadGif(gif){
  const file=gifFile(gif),url=URL.createObjectURL(file);
  const link=document.createElement('a');
  link.href=url;
  link.download=file.name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),60000);
  exportStatus.textContent='GIF download started.';
}
async function shareGif(gif){
  try{
    await navigator.share({files:[gifFile(gif)],title:dance.title});
    exportStatus.textContent='GIF shared.';
  }catch(error){
    if(error.name==='AbortError')exportStatus.textContent='GIF not shared.';
    else downloadGif(gif);
  }
}
exportButton.onclick=async()=>{
  if(exportController){
    exportController.abort();
    return;
  }
  if(readyGif){
    const {gif,made}=readyGif;
    readyGif=null;
    labelExport();
    if(made===gifMade())return shareGif(gif);
  }
  exportController=new AbortController();
  exportButton.dataset.exporting='';
  labelExport();
  exportPercent.textContent='0%';
  exportStatus.classList.remove('error');
  exportStatus.textContent='Preparing GIF.';
  try{
    const made=gifMade();
    const gif=await renderGif({
      signal:exportController.signal,
      onProgress:value=>{
        exportPercent.textContent=Math.round(value*100)+'%';
        exportButton.style.setProperty('--progress',value);
      },
    });
    exportController.signal.throwIfAborted();
    if(!sharesGif)downloadGif(gif);
    // A browser opens the share sheet only in answer to a tap. A GIF that took longer
    // than a tap lasts waits on the button for the next one.
    else if(navigator.userActivation?.isActive)await shareGif(gif);
    else{
      readyGif={gif,made};
      exportStatus.textContent='GIF ready to share.';
    }
  }catch(error){
    if(error.name==='AbortError')exportStatus.textContent='GIF export canceled.';
    else{
      exportStatus.classList.add('error');
      exportStatus.textContent=error.name==='InvalidStateError'?
        'The view changed, so the GIF was canceled. Save it again.':'Could not save GIF. Try again.';
    }
  }finally{
    delete exportButton.dataset.exporting;
    exportPercent.textContent='';
    exportButton.style.removeProperty('--progress');
    exportController=null;
    labelExport();
  }
};
