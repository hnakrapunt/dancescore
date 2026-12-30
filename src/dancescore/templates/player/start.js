function tick(now){
  tickAhead();
  playAhead();
  if(playing && last!==null && !loader?.open){
    if(stoppingAt===null)stoppingAt=(Math.floor(Math.max(0,time)/cycle)+1)*cycle;
    time+=(now-last)/1000*dance.tempo/60*speed;
    if(time>=stoppingAt){
      if(looping){
        if(time>=dance['duration-counts']){time%=dance['duration-counts'];lapOn();}
        stoppingAt=(Math.floor(time/cycle)+1)*cycle;
      }else{
        time=Math.ceil(stoppingAt);
        playing=false;
        $('play').setAttribute('aria-label','Play');
      }
    }
    draw();
  }
  last=now;
  requestAnimationFrame(tick);
}
draw();
requestAnimationFrame(tick);
// Deterministic background export and browser verification hook.
window.dancescore={dance,seek,pressed,get time(){return time;},get move(){return dance.events[activeIndex]?.move;},get ticked(){return ticked;},
  get tune(){return tune;},get sung(){return sung;},get first(){return firstCount;},get voices(){return voices.size;},
  // The page that opened the dance can hand over its spec, which then joins the Save menu.
  offerKeys(keys){offered=keys;listKeys();},
  offerSpec(read){specOf=read;exportMenu.querySelector('[value=spec]').hidden=false;}};
