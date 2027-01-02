const $=id=>document.getElementById(id);
// The app hands the player its compiled dance. A page that stands alone carries the dance itself.
/** @type {Dance} */
const dance=frameElement?.dance?structuredClone(frameElement.dance):JSON.parse($('dance').textContent);
// Everything from the dance reaches the page as text, never as markup.
document.title=dance.title;
document.querySelector('h1').textContent=dance.title;
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
const ns='http://www.w3.org/2000/svg';
const svg=$('floor');
const host=window.frameElement?.id==='player'?parent:window;
const loader=host.document.getElementById('loading');
const prefs=new URLSearchParams(host.location.search);
// The arrows, Home and End go along the items of a menu, and round from one end to the other.
/** @param {()=>Found[]} itemsOf */
const goAlong=itemsOf=>event=>{
  const items=itemsOf(),index=items.indexOf(/** @type {Found} */(document.activeElement));
  const forward=(index+1)%items.length,back=(index+items.length-1)%items.length;
  const jump={ArrowDown:forward,ArrowUp:back,ArrowRight:forward,ArrowLeft:back,Home:0,End:items.length-1};
  if(!Object.hasOwn(jump,event.key))return;
  event.preventDefault();
  items[jump[event.key]].focus();
};
function choiceMenu(id,initial,change,{above=false}={}){
  const trigger=$(id),menu=$(trigger.getAttribute('popovertarget'));
  const items=[...menu.querySelectorAll('button')];
  let selected=items.find(item=>item.value===initial)??items.find(item=>item.getAttribute('aria-checked')==='true');
  function mark(item){
    selected=item;
    // The markup checks the default, which a link may have overridden.
    for(const other of items)other.setAttribute('aria-checked',other===item);
    trigger.setAttribute('aria-description',item.textContent);
    const label=trigger.querySelector('span');
    if(label)label.textContent=item.textContent;
  }
  mark(selected);
  function positionMenu(){
    const box=trigger.getBoundingClientRect();
    const offset=above?innerHeight-box.top:box.bottom;
    menu.style.setProperty('--key-right',Math.max(8,innerWidth-box.right)+'px');
    menu.style[above?'bottom':'top']=(offset+6)+'px';
    menu.style.maxHeight=(innerHeight-offset-14)+'px';
  }
  menu.addEventListener('beforetoggle',event=>{
    const open=event.newState==='open';
    trigger.setAttribute('aria-expanded',open);
    if(open)positionMenu();
  });
  menu.addEventListener('toggle',event=>{
    if(event.newState==='open')selected.focus();
  });
  menu.addEventListener('click',event=>{
    const item=/** @type {Element} */(event.target).closest('button');
    if(!item)return;
    mark(item);
    change(item.value);
    // Laid out in the More sheet, the choices stay where they are.
    if(!menu.matches(':popover-open'))return;
    menu.hidePopover();
    trigger.focus();
  });
  trigger.addEventListener('keydown',event=>{
    if(!['ArrowDown','ArrowUp'].includes(event.key))return;
    event.preventDefault();
    menu.showPopover({source:trigger});
  });
  menu.addEventListener('keydown',goAlong(()=>items));
  menu.addEventListener('focusout',event=>{
    if(event.relatedTarget && !menu.contains(/** @type {Node} */(event.relatedTarget)) && menu.matches(':popover-open'))menu.hidePopover();
  });
  window.addEventListener('resize',()=>{
    if(menu.matches(':popover-open'))positionMenu();
  });
  return selected.value;
}
let preference=host.document.documentElement.style.colorScheme;
if(host===window){
  try{preference=localStorage.getItem('dancescore.theme');}catch{}
}
let pathsVisible=prefs.get('paths')!=='0';
document.documentElement.style.colorScheme=choiceMenu('theme',preference,value=>{
  document.documentElement.style.colorScheme=host.document.documentElement.style.colorScheme=value;
  try{
    if(value==='light dark')host.localStorage.removeItem('dancescore.theme');
    else host.localStorage.setItem('dancescore.theme',value);
  }catch{} // Keep the current selection for this session.
});
