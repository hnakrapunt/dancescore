// A dance exports as a GIF or as an MP4 video. Frames come from the player's own drawing, so
// movement, colors and paths match playback. Each one is posed, copied and put back before the
// browser paints, so the visible player never moves.
// GIF frame rate and size steps, best first. A GIF uses the first step that fits its size budget.
// Smooth motion matters more than size, so the picture shrinks before the frame rate drops.
// GIF timing is in hundredths of a second: these rates give every frame the same delay.
const gifPlans=[[20,640],[20,480],[20,400],[20,320],[100/6,320],[12.5,320],[12.5,280],[10,280]];
const gifColors=32,gifWholeBytes=24e6,gifFormBytes=5e6,exportLongest=600;
// List who dances each track on every pass through the rounds until all of them are home again.
function exportPasses(){
  const passes=[home()];
  // A finish that is not an exchange of places, or a cycle that runs too long, exports one pass.
  if(!handOn)return passes;
  const limit=exportLongest*exportSpeed*dance.tempo/60/dance['duration-counts'];
  for(;;){
    const last=passes.at(-1),next=handOn.map((_,track)=>last[handOn.indexOf(track)]);
    if(next.every((dancer,track)=>dancer===track))return passes;
    if(passes.push(next)>limit)return [home()];
  }
}
// Every export is the same picture of its dance, whatever the player shows: the whole set with
// the band on the left and the paths drawn, in the dark theme, at double speed, for the whole
// dance. The floor is laid out that way only while a frame is copied.
const exportSpeed=2;
let exportBounds;
function exportView(run){
  const root=document.documentElement.style,kept={bounds,focused,pathsVisible,scheme:root.colorScheme};
  try{
    bounds=exportBounds??=floorBounds(false);
    focused=false;
    pathsVisible=true;
    root.colorScheme='dark';
    layoutFloor(true);
    updatePaths();
    return run();
  }finally{
    ({bounds,focused,pathsVisible}=kept);
    root.colorScheme=kept.scheme;
    layoutFloor();
    updatePaths();
  }
}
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
// The floor as an export shows it: a canvas that is painted with any count of the whole dance.
function exportFloor(signal){
  const span=dance['duration-counts'];
  const passes=exportPasses();
  const start=0,counts=span*passes.length;
  const seconds=counts*60/dance.tempo/exportSpeed;
  const canvas=document.createElement('canvas');
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  const [floorWidth,floorHeight,background]=exportView(()=>[svg.viewBox.baseVal.width,
    svg.viewBox.baseVal.height,getComputedStyle(document.documentElement).backgroundColor]);
  const properties=['fill','stroke','stroke-width','stroke-linecap','stroke-linejoin',
    'stroke-dasharray','opacity','visibility','display','font-family','font-size','font-weight',
    'text-anchor','paint-order','vector-effect'];
  function copyFloor(count){
    const pass=Math.floor(count/span),now=time,worn=wearing;
    try{return exportView(()=>{
      exporting=true;
      time=count-pass*span;
      // A dancer who has changed places keeps their own color, and number in a circle, on the next pass.
      wearing=passes[pass%passes.length];
      // Ribbons begin and end empty, so the loop closes on a clear floor.
      poseFloor(dance.events[eventAt(time)],start,start+span);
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
    });}finally{
      exporting=false;
      time=now;
      wearing=worn;
      poseFloor(lastEvent);
    }
  }
  return {canvas,ctx,start,counts,seconds,whole:counts>cycle,
    // The longer side is so many pixels, and both sides a multiple of `step`.
    resize(longest,step=1){
      const scale=longest/Math.max(floorWidth,floorHeight);
      canvas.width=Math.max(step,Math.round(floorWidth*scale/step)*step);
      canvas.height=Math.max(step,Math.round(floorHeight*scale/step)*step);
    },
    async paint(count){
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
    }};
}
let rendering=false;
/** @param {{fps?:number,width?:number,onProgress?:(done:number)=>void,signal?:AbortSignal}} options */
async function renderGif({fps=20,width=640,onProgress=()=>{},signal}={}){
  if(rendering)throw Error(message('player.rendering'));
  fps=Math.max(1,Math.min(30,fps));
  width=Math.max(160,Math.min(960,width));
  const floor=exportFloor(signal),{canvas,ctx,start,counts,seconds}=floor;
  const budget=(floor.whole?gifWholeBytes:gifFormBytes)*.9;
  const plans=[[fps,width],...gifPlans].map(([rate,size])=>[Math.min(rate,fps),Math.min(size,width)])
    .filter(([rate,size],i,all)=>!i || rate!==all[i-1][0] || size!==all[i-1][1]);
  async function paint(count){
    await floor.paint(count);
    return ctx.getImageData(0,0,canvas.width,canvas.height).data;
  }
  // Sample the export to choose its colors and estimate its size at one frame rate and width.
  async function plan([rate,size]){
    floor.resize(size);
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
  rendering=true;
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
  }finally{rendering=false;}
}
// An MP4 holds the same frames as video: 30 a second, the longer side 1280. The browser's own
// encoder compresses them, as H.264 where it has that and as VP9 otherwise.
const videoRate=30,videoLongest=1280,videoBitsPerPixel=.08,videoKeyEvery=60;
const videoCodecs=['avc1.640028','avc1.4d0028','avc1.42001f','vp09.00.31.08'];
/** @returns {VideoEncoderConfig} */
const videoConfig=(codec,width,height,rate=videoRate)=>({codec,width,height,framerate:rate,
  bitrate:Math.round(width*height*rate*videoBitsPerPixel),
  ...(codec.startsWith('avc1') && {avc:/** @type {const} */({format:'avc'})})});
async function videoCodec(width,height,codecs=videoCodecs){
  if(typeof VideoEncoder==='undefined')return null;
  for(const codec of codecs){
    try{if((await VideoEncoder.isConfigSupported(videoConfig(codec,width,height))).supported)return codec;}catch{}
  }
  return null;
}
// An MP4 file is a tree of boxes: a length, a four-letter name and the contents. Numbers are big-endian.
const be32=n=>[n>>>24,n>>>16&255,n>>>8&255,n&255],be16=n=>[n>>>8&255,n&255];
const letters=text=>[...text].map(letter=>letter.charCodeAt());
function mp4Box(name,...parts){
  const out=new Uint8Array(8+parts.reduce((size,part)=>size+part.length,0));
  out.set([...be32(out.length),...letters(name)]);
  let at=8;
  for(const part of parts){out.set(part,at);at+=part.length;}
  return out;
}
const mp4Full=(name,flags,...parts)=>mp4Box(name,be32(flags),...parts);
// One video track whose samples lie end to end in one chunk, described before the data so a
// player can start at once. Every sample lasts one frame.
function mp4File({codec,description,fullRange,width,height,rate,samples}){
  const scale=rate*1000,tick=1000,duration=samples.length*tick;
  const matrix=[0x10000,0,0,0,0x10000,0,0,0,0x40000000].flatMap(be32);
  const [,profile,level,depth]=codec.split('.').map(Number);
  const setup=codec.startsWith('avc1')?mp4Box('avcC',description)
    // 4:2:0 color in the BT.709 space.
    :mp4Full('vpcC',1<<24,[profile,level,depth<<4|1<<1|fullRange,1,1,1,0,0]);
  const entry=mp4Box(codec.slice(0,4),[0,0,0,0,0,0,0,1],new Uint8Array(16),be16(width),be16(height),
    be32(0x480000),be32(0x480000),be32(0),be16(1),new Uint8Array(32),be16(24),be16(0xffff),setup);
  const keys=samples.flatMap(({key},i)=>key?[i+1]:[]);
  const table=offset=>mp4Box('stbl',
    mp4Full('stsd',0,be32(1),entry),
    mp4Full('stts',0,be32(1),be32(samples.length),be32(tick)),
    mp4Full('stss',0,be32(keys.length),keys.flatMap(be32)),
    mp4Full('stsc',0,be32(1),be32(1),be32(samples.length),be32(1)),
    mp4Full('stsz',0,be32(0),be32(samples.length),samples.flatMap(({data})=>be32(data.length))),
    mp4Full('stco',0,be32(1),be32(offset)));
  const head=offset=>[
    mp4Box('ftyp',letters('isom'),be32(512),letters('isomiso2'+(codec.startsWith('avc1')?'avc1':'')+'mp41')),
    mp4Box('moov',
      mp4Full('mvhd',0,be32(0),be32(0),be32(scale),be32(duration),be32(0x10000),be16(0x100),
        new Uint8Array(10),matrix,new Uint8Array(24),be32(2)),
      mp4Box('trak',
        mp4Full('tkhd',3,be32(0),be32(0),be32(1),be32(0),be32(duration),new Uint8Array(16),matrix,
          be32(width<<16),be32(height<<16)),
        mp4Box('mdia',
          mp4Full('mdhd',0,be32(0),be32(0),be32(scale),be32(duration),be16(0x55c4),be16(0)),
          mp4Full('hdlr',0,be32(0),letters('vide'),new Uint8Array(12),letters('VideoHandler\0')),
          mp4Box('minf',
            mp4Full('vmhd',1,new Uint8Array(8)),
            mp4Box('dinf',mp4Full('dref',0,be32(1),mp4Full('url ',1))),
            table(offset)))))];
  // The table's size does not depend on where the data starts, so lay it out once to find that.
  const before=head(0).reduce((size,part)=>size+part.length,0)+8;
  const bytes=samples.reduce((size,{data})=>size+data.length,0);
  return new Blob([...head(before),new Uint8Array([...be32(bytes+8),...letters('mdat')]),
    ...samples.map(({data})=>data)],{type:'video/mp4'});
}
/** @param {{codecs?:string[],longest?:number,rate?:number,onProgress?:(done:number)=>void,signal?:AbortSignal}} options */
async function renderVideo({codecs=videoCodecs,longest=videoLongest,rate=videoRate,onProgress=()=>{},signal}={}){
  if(rendering)throw Error(message('player.rendering'));
  const floor=exportFloor(signal),{canvas,start,counts,seconds}=floor;
  // H.264 takes only even sizes.
  floor.resize(longest,2);
  const codec=await videoCodec(canvas.width,canvas.height,codecs);
  if(!codec)throw Error(message('player.no-video'));
  const frames=Math.max(1,Math.round(seconds*rate)),samples=[];
  const pause=()=>new Promise(resolve=>setTimeout(resolve,0));
  let description,fullRange=0,failure;
  const encoder=new VideoEncoder({
    // Chunks arrive in the order they play: these encoders do not reorder frames.
    output(chunk,meta){
      const config=meta?.decoderConfig;
      const setup=config?.description;
      if(setup)description=ArrayBuffer.isView(setup)?new Uint8Array(setup.buffer,setup.byteOffset,setup.byteLength):new Uint8Array(setup);
      if(config?.colorSpace)fullRange=Number(Boolean(config.colorSpace.fullRange));
      const data=new Uint8Array(chunk.byteLength);
      chunk.copyTo(data);
      samples.push({data,key:chunk.type==='key'});
    },
    error(error){failure=error;},
  });
  rendering=true;
  try{
    encoder.configure(videoConfig(codec,canvas.width,canvas.height,rate));
    for(let i=0;i<frames;i++){
      await floor.paint(start+i*counts/frames);
      if(failure)throw failure;
      const frame=new VideoFrame(canvas,{timestamp:Math.round(i*1e6/rate),duration:Math.round(1e6/rate)});
      encoder.encode(frame,{keyFrame:i%videoKeyEvery===0});
      frame.close();
      onProgress((i+1)/frames);
      // Let the page breathe, and the encoder keep up.
      if(i%4===0)await pause();
      while(encoder.encodeQueueSize>8)await pause();
    }
    await encoder.flush();
    if(failure)throw failure;
    signal?.throwIfAborted();
    return mp4File({codec,description,fullRange,width:canvas.width,height:canvas.height,rate,samples});
  }finally{
    rendering=false;
    if(encoder.state!=='closed')encoder.close();
  }
}
// The Save key opens a menu of the kinds of file. While one renders the key cancels it.
// The dance's own spec is saved as written, under its own name, when the page has it.
let specOf=null;
const kinds={
  spec:{name:'Dance spec',type:'application/yaml',render:async()=>{
    const {name,text}=await specOf();
    return new File([text],name,{type:'application/yaml'});
  }},
  gif:{name:'GIF',type:'image/gif',render:options=>renderGif(options)},
  mp4:{name:'MP4',type:'video/mp4',render:options=>renderVideo(options)},
};
let exportController,readyFile=null;
const exportButton=$('export'),exportMenu=$('export-menu'),exportPercent=$('export-percent'),exportStatus=$('export-status');
const exportItems=()=>[...exportMenu.querySelectorAll('button:not([hidden])')];
const exportFile=(data,{name,type})=>new File([data],
  (dance.title.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'dance')+'.'+name.toLowerCase(),{type});
// A touch device that can hand a file to other apps shares the export. Elsewhere it downloads.
const shares=matchMedia('(pointer:coarse)').matches && Boolean(navigator.canShare?.({files:[exportFile('',kinds.gif)]}));
exportButton.toggleAttribute('data-share',shares);
// A browser with no video encoder offers the GIF alone.
videoCodec(videoLongest,videoLongest*9/16).then(codec=>{exportMenu.querySelector('[value=mp4]').hidden=!codec;});
function labelExport(){
  const label=exportController?`Cancel ${exportController.kind.name} export`:readyFile?`Share ${readyFile.kind.name}`:'Save a GIF, video or the dance spec';
  exportButton.setAttribute('aria-label',label);
  exportButton.dataset.hint=label;
  exportButton.toggleAttribute('data-ready',Boolean(readyFile));
  exportButton.setAttribute('aria-expanded',exportMenu.matches(':popover-open'));
  exportButton.dataset.caption=readyFile?'Share':'Save';
}
labelExport();
function download(file,{name}){
  const url=URL.createObjectURL(file);
  const link=document.createElement('a');
  link.href=url;
  link.download=file.name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),60000);
  exportStatus.textContent=message('player.downloading',{name});
}
async function share(file,kind){
  // A device may share pictures but not video.
  if(!navigator.canShare?.({files:[file]}))return download(file,kind);
  try{
    await navigator.share({files:[file],title:dance.title});
    exportStatus.textContent=message('player.shared',{name:kind.name});
  }catch(error){
    if(error.name==='AbortError')exportStatus.textContent=message('player.not-shared',{name:kind.name});
    else download(file,kind);
  }
}
async function save(kind){
  if(exportController || !kind)return;
  readyFile=null;
  exportController=Object.assign(new AbortController(),{kind});
  exportButton.dataset.exporting='';
  labelExport();
  // The key names what is being made beside how far along it is.
  exportPercent.textContent=`${kind.name} 0%`;
  exportStatus.classList.remove('error');
  exportStatus.textContent=message('player.preparing',{name:kind.name});
  try{
    const made=await kind.render({
      signal:exportController.signal,
      onProgress:value=>{
        exportPercent.textContent=`${kind.name} ${Math.round(value*100)}%`;
        exportButton.style.setProperty('--progress',value);
      },
    }),file=made instanceof File?made:exportFile(made,kind);
    exportController.signal.throwIfAborted();
    if(!shares)download(file,kind);
    // A browser opens the share sheet only in answer to a tap. A file that took longer
    // than a tap lasts waits on the button for the next one.
    else if(navigator.userActivation?.isActive)await share(file,kind);
    else{
      readyFile={file,kind};
      exportStatus.textContent=message('player.ready',{name:kind.name});
    }
  }catch(error){
    if(error.name==='AbortError')exportStatus.textContent=message('player.canceled',{name:kind.name});
    else{
      exportStatus.classList.add('error');
      exportStatus.textContent=message('player.export-failed',{name:kind.name});
    }
  }finally{
    delete exportButton.dataset.exporting;
    exportPercent.textContent='';
    exportButton.style.removeProperty('--progress');
    exportController=null;
    labelExport();
  }
}
// The keyboard saves either kind directly, and cancels or shares as the key would. A kind the
// browser cannot make is not offered.
function saveAs(name){
  if(!exportButton.checkVisibility()&&!inSheet(exportButton))return;
  if(exportController || readyFile)exportButton.click();
  else if(!exportMenu.querySelector(`[value=${name}]`).hidden)save(kinds[name]);
}
exportButton.onclick=()=>{
  if(exportController)return exportController.abort();
  if(readyFile){
    const {file,kind}=readyFile;
    readyFile=null;
    labelExport();
    return share(file,kind);
  }
  const box=exportButton.getBoundingClientRect();
  exportMenu.style.setProperty('--key-right',Math.max(8,innerWidth-box.right)+'px');
  exportMenu.style.bottom=(innerHeight-box.top+6)+'px';
  exportMenu.togglePopover();
};
exportMenu.addEventListener('toggle',event=>{
  labelExport();
  if(event.newState==='open')exportItems()[0].focus();
});
exportMenu.addEventListener('click',event=>{
  const item=/** @type {Element} */(event.target).closest('button');
  if(!item)return;
  // Laid out in the More sheet, the kinds are not a menu to close.
  if(exportMenu.matches(':popover-open')){
    exportMenu.hidePopover();
    exportButton.focus();
  }
  save(kinds[item.value]);
});
exportMenu.addEventListener('keydown',event=>{
  const items=exportItems(),index=items.indexOf(/** @type {Found} */(document.activeElement));
  const forward=(index+1)%items.length,back=(index+items.length-1)%items.length;
  const jump={ArrowDown:forward,ArrowUp:back,ArrowRight:forward,ArrowLeft:back,Home:0,End:items.length-1};
  if(!Object.hasOwn(jump,event.key))return;
  event.preventDefault();
  items[jump[event.key]].focus();
});
