const notes=$('notes');
// The dance's tune: as the app gives it from the library of tunes, or by its address alone.
const music=dance.music??(dance.tune?{title:fileOf(dance.tune),url:dance.tune,'lead-in':dance['lead-in']}:null);
const about={...(music?{tune:music.title}:{}),...dance.source};
$('info').hidden=!Object.keys(about).length;
const named={url:'Source',aliases:'Also called'};
notes.querySelector('.source').replaceChildren(...Object.entries(about).flatMap(([key,value])=>{
  const name=document.createElement('dt'),said=document.createElement('dd');
  name.textContent=named[key]??key[0].toUpperCase()+key.slice(1);
  said.textContent=key==='aliases'?value.join(', '):value;
  // Only a web address becomes a link, by the name of its site.
  if(key==='url' && /^https?:\/\//.test(value)){
    const link=document.createElement('a');
    Object.assign(link,{href:value,target:'_blank',rel:'noreferrer',
      textContent:(URL.parse(value)?.hostname??value).replace(/^www\./,'')+' ↗'});
    said.replaceChildren(link);
  }
  return [name,said];
}));
$('info').onclick=()=>notes.showModal();
$('close').onclick=()=>notes.close();
