// The edge of the bandstand is a keyboard, low on the left. Each note of the tune lights its own
// spot as it is struck, and fades. Pressing the stand opens the list of tunes, as the Tune key does.
const LOWEST=36,HIGHEST=84,edge={from:6,length:92};
const spots=Array.from({length:HIGHEST-LOWEST+1},(_,index,step=edge.length/(HIGHEST-LOWEST+1))=>{
  const spot=document.createElementNS(ns,'rect');
  const at={x:edge.from+(index-.6)*step,y:19.3,width:2.2*step,height:2.2,rx:1.1};
  for(const [name,value] of Object.entries(at))spot.setAttribute(name,String(value));
  bandstand.querySelector('.keys').append(spot);
  return spot;
});
// How brightly each key is lit at this time: most as its note is struck, less while it is held.
function litKeys(){
  const lit=new Map();
  if(!tune||muted||!playing||exporting)return lit;
  const period=periodOf(tune,lead),lap=Math.max(0,Math.floor(time/period)),at=time-lap*period+lead;
  const stops=looping?Infinity:stoppingAt??roundEnd();
  for(const {pitch,start,end} of tune.notes){
    if(start>at)break;
    // The lead-in is played once, and the pick-up only on the way into another time through.
    if(lap && start<lead || start>tune.again-.01 && (lap+1)*period>stops-.01)continue;
    const light=Math.max(0,1-(at-start)/.6)**2*.7+(at<end?.3:0),key=Math.min(HIGHEST,Math.max(LOWEST,pitch))-LOWEST;
    if(light>(lit.get(key)??0))lit.set(key,light);
  }
  return lit;
}
function showBand(){
  const lit=litKeys();
  spots.forEach((spot,key)=>{spot.style.opacity=(lit.get(key)??0).toFixed(2);});
}
bandstand.addEventListener('click',()=>{if(!tuneKey.hidden)tuneKey.click();});
