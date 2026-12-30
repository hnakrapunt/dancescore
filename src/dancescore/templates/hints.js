// What a control does, in the page's own type, once the mouse has rested on it a moment.
// It lies over everything, dialogs too, and keeps clear of the control and the page's edges.
{
  const hint=document.createElement('div');
  let on=null,soon;
  hint.className='control-hint';
  hint.popover='manual';
  hint.setAttribute('aria-hidden','true');
  document.body.append(hint);
  const hide=()=>{
    clearTimeout(soon);
    on=null;
    if(hint.matches(':popover-open'))hint.hidePopover();
  };
  const show=()=>{
    if(!on?.isConnected)return hide();
    hint.textContent=on.dataset.hint;
    hint.showPopover();
    const at=on.getBoundingClientRect(),{width,height}=hint.getBoundingClientRect(),gap=6;
    const below=at.bottom+gap+height<innerHeight-gap;
    hint.style.left=Math.max(gap,Math.min(innerWidth-width-gap,at.left+(at.width-width)/2))+'px';
    hint.style.top=(below?at.bottom+gap:at.top-gap-height)+'px';
  };
  document.addEventListener('pointerover',({target,pointerType})=>{
    const next=pointerType==='mouse'?/** @type {HTMLElement} */(target).closest?.('[data-hint]')??null:null;
    if(next===on)return;
    hide();
    on=next;
    if(on?.dataset.hint)soon=setTimeout(show,500);
  });
  document.documentElement.addEventListener('pointerleave',hide);
  for(const kind of ['pointerdown','keydown','scroll','wheel'])document.addEventListener(kind,hide,{capture:true,passive:true});
}
