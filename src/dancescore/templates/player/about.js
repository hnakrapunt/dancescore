const notes=$('notes');
// The dance's tune: as the app gives it from the library of tunes, or by its address alone.
const music=dance.music??(dance.tune?{title:fileOf(dance.tune),url:dance.tune,'lead-in':dance['lead-in']}:null);
const about={...(music?{tune:music.title}:{}),...dance.source};
$('info').hidden=!Object.keys(about).length;
// Only a web address becomes a link.
notes.querySelector('.source').replaceChildren(...Object.entries(about).flatMap(([key,value],i)=>{
  /** @type {string|HTMLAnchorElement} */
  let part=key[0].toUpperCase()+key.slice(1)+' · '+value;
  if(key==='notes')part=value;
  else if(key==='aliases')part='Also called '+value.join(', ');
  else if(key==='url' && /^https?:\/\//.test(value)){
    part=document.createElement('a');
    Object.assign(part,{href:value,target:'_blank',rel:'noreferrer',textContent:'Source ↗'});
  }
  return i?[' · ',part]:[part];
}));
$('info').onclick=()=>notes.showModal();
$('close').onclick=()=>notes.close();
