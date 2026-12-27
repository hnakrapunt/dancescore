// The browser and CLI use this renderer, so movement, colors and paths match playback.
async function renderGif({fps=20,width=640,onProgress=()=>{},signal}={}){
  if(exporting)throw Error('A GIF is already being rendered.');
  fps=Math.max(1,Math.min(30,fps));
  width=Math.max(160,Math.min(960,width));
  const saved={time,playing,stoppingAt};
  const start=(dance.events[activeIndex].round-1)*cycle;
  const seconds=cycle*60/dance.tempo;
  const frames=Math.ceil(seconds*fps);
  const output=gifenc.GIFEncoder();
  const canvas=document.createElement('canvas');
  const view=svg.viewBox.baseVal;
  const scale=width/Math.max(view.width,view.height);
  canvas.width=Math.max(1,Math.round(view.width*scale));
  canvas.height=Math.max(1,Math.round(view.height*scale));
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  const background=getComputedStyle(document.documentElement).backgroundColor;
  const properties=['fill','stroke','stroke-width','stroke-linecap','stroke-linejoin',
    'stroke-dasharray','opacity','visibility','display','font-family','font-size','font-weight',
    'text-anchor','paint-order','vector-effect'];
  let palette;
  playing=false;
  exporting=true;
  document.documentElement.classList.add('exporting');
  try{
    for(let i=0;i<frames;i++){
      signal?.throwIfAborted();
      time=start+i*seconds/frames*dance.tempo/60;
      draw();
      const clone=svg.cloneNode(true);
      const originals=[svg,...svg.querySelectorAll('*')];
      const copies=[clone,...clone.querySelectorAll('*')];
      originals.forEach((node,j)=>{
        const style=getComputedStyle(node);
        for(const key of properties)copies[j].style.setProperty(key,style.getPropertyValue(key));
        if(node.classList.contains('dancer-label'))copies[j].style.transform=style.transform;
      });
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
      const rgba=ctx.getImageData(0,0,canvas.width,canvas.height).data;
      palette??=gifenc.quantize(rgba,256);
      const indexed=gifenc.applyPalette(rgba,palette);
      // GIF delays are hundredths of a second. Round cumulative times to avoid drift.
      const delay=10*(Math.round((i+1)*seconds/frames*100)-Math.round(i*seconds/frames*100));
      output.writeFrame(indexed,canvas.width,canvas.height,{palette,delay,repeat:0});
      onProgress((i+1)/frames);
      if(i%4===0)await new Promise(resolve=>setTimeout(resolve,0));
    }
    output.finish();
    return new Blob([output.bytes()],{type:'image/gif'});
  }finally{
    exporting=false;
    document.documentElement.classList.remove('exporting');
    ({time,playing,stoppingAt}=saved);
    last=null;
    lastEvent=null;
    draw();
  }
}
let exportController,gifURL;
const exportButton=$('export-gif'),cancelExport=$('export-cancel'),exportProgress=$('export-progress');
function cancelGif(){exportController?.abort();}
cancelExport.onclick=cancelGif;
options.addEventListener('cancel',cancelGif);
options.addEventListener('close',cancelGif);
exportButton.onclick=async()=>{
  exportController=new AbortController();
  const controls=[exportButton,$('colors'),$('paths')];
  controls.forEach(control=>control.disabled=true);
  exportProgress.hidden=false;
  cancelExport.hidden=false;
  $('gif-download').hidden=true;
  $('export-status').textContent='Rendering one form…';
  try{
    const gif=await renderGif({
      signal:exportController.signal,
      onProgress:value=>{exportProgress.value=value;},
    });
    if(gifURL)URL.revokeObjectURL(gifURL);
    gifURL=URL.createObjectURL(gif);
    const link=$('gif-download');
    link.href=gifURL;
    link.download=dance.title.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')+'.gif';
    link.hidden=false;
    $('export-status').textContent='One form, ready to save.';
  }catch(error){
    $('export-status').textContent=error.name==='AbortError'?'Export canceled.':'Could not export GIF. '+error.message;
  }finally{
    controls.forEach(control=>control.disabled=false);
    exportProgress.hidden=true;
    cancelExport.hidden=true;
    exportController=null;
  }
};
