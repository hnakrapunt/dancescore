// Escape closes the topmost thing that is open, and nothing else. A browser in a full-screen window
// leaves it on an Escape that the page has not taken, so the page takes every one.
{
  const isEscape=event=>event.key==='Escape' && !event.isComposing;
  window.addEventListener('keydown',event=>{
    if(!isEscape(event))return;
    const menu=/** @type {HTMLElement} */([...document.querySelectorAll(':popover-open')].findLast(open=>/** @type {HTMLElement} */(open).popover==='auto'));
    const dialog=/** @type {HTMLDialogElement} */([...document.querySelectorAll('dialog[open]')].at(-1));
    if(!menu && !dialog)return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if(menu)menu.hidePopover();
    // A dialog that must stay open says so, as it can to the browser.
    else if(dialog.dispatchEvent(new Event('cancel',{cancelable:true})))dialog.close();
  },true);
  window.addEventListener('keydown',event=>{if(isEscape(event))event.preventDefault();});
}
