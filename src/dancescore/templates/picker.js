// A box with a search over a list to choose from. The focus stays in the search. One row is marked:
// the best match as words are typed, until the arrows or the mouse move the mark. Enter or a press
// takes the marked row.
/** Letters without their accents, apostrophes or case, for a search to compare. */
const plain=text=>text.normalize('NFD').replace(/[\p{M}'’]/gu,'').toLowerCase();
// Titles are listed by their first word that is not an article, and numbers by their size.
const filed=title=>plain(title.replace(/^(?:(?:the|an?|la|les?) |l['’])/i,''));
const byTitle=(a,b)=>filed(a).localeCompare(filed(b),'en',{numeric:true});
/**
 * @param {HTMLDialogElement} dialog
 * @param {{draw:()=>void,pick:(row:HTMLElement)=>void}} does
 */
function listPicker(dialog,{draw,pick}){
  const search=dialog.querySelector('input'),list=/** @type {HTMLElement} */(dialog.querySelector('[role=listbox]'));
  /** @type {HTMLElement[]} */
  let shown=[];
  /** @type {HTMLElement|null} */
  let marked=null,moved=false;
  function mark(row){
    marked?.classList.remove('at');
    marked=row??null;
    marked?.classList.add('at');
    marked?.scrollIntoView({block:'nearest'});
    if(marked)search.setAttribute('aria-activedescendant',marked.id);
    else search.removeAttribute('aria-activedescendant');
  }
  const rowAt=target=>/** @type {HTMLElement} */(/** @type {Element} */(target).closest('[role=option]'));
  search.oninput=()=>{moved=false;draw();};
  list.onclick=event=>{
    const row=rowAt(event.target);
    // A row that is a link can still be opened in a tab of its own.
    if(!row || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)return;
    event.preventDefault();
    pick(row);
  };
  // The list moves under a mouse that is still, which does not take the mark.
  list.onpointermove=({target,pointerType,movementX,movementY})=>{
    const row=rowAt(target);
    if(!row || pointerType!=='mouse' || !(movementX||movementY) || row===marked)return;
    moved=true;
    mark(row);
  };
  // A press beside the search leaves the typing where it is.
  dialog.onmousedown=event=>{if(event.target!==search && event.target!==list)event.preventDefault();};
  /** @type {HTMLElement} */(dialog.querySelector('[aria-label=Close]')).onclick=()=>dialog.close();
  dialog.onkeydown=event=>{
    const {key,target}=event;
    if(event.isComposing)return;
    // Tab goes round what is in the box, and not out to the page under it.
    if(key==='Tab'){
      const stops=/** @type {HTMLElement[]} */([...dialog.querySelectorAll('input,button,a:not([role])')]).filter(stop=>stop.checkVisibility());
      const from=stops.indexOf(/** @type {HTMLElement} */(target)),way=event.shiftKey?-1:1;
      event.preventDefault();
      return stops[(Math.max(from,way<0?0:-1)+way+stops.length)%stops.length].focus();
    }
    if(/** @type {Element} */(target).matches('button,a:not([role])'))return;
    // Typing goes to the search from anywhere in the box.
    if(target!==search && key.length===1 && !event.metaKey && !event.ctrlKey)return search.focus();
    if(key==='Enter'){if(marked)pick(marked);}
    else if(key==='ArrowDown'||key==='ArrowUp'){
      moved=true;
      mark(shown[Math.max(0,Math.min(shown.length-1,shown.indexOf(marked)+(key==='ArrowDown'?1:-1)))]);
    }else return;
    event.preventDefault();
  };
  // Turning a phone or a new size of window keeps the mark in view.
  new ResizeObserver(()=>marked?.scrollIntoView({block:'nearest'})).observe(list);
  return {
    typed:()=>search.value.trim(),
    words:()=>plain(search.value).split(/\s+/).filter(Boolean),
    /**
     * Rows under their headings, the one to mark unless the mark has been moved, and what to say of none.
     * @param {[string,HTMLElement[]][]} groups
     * @param {HTMLElement|undefined} best
     * @param {string} none
     */
    fill(groups,best,none){
      shown=groups.flatMap(([,rows])=>rows);
      list.replaceChildren(...groups.flatMap(([heading,rows])=>[
        ...(heading?[Object.assign(document.createElement('h3'),{role:'presentation',textContent:heading})]:[]),...rows]));
      if(!shown.length)list.append(Object.assign(document.createElement('p'),{textContent:none}));
      mark(moved && shown.includes(marked)?marked:best??shown[0]);
    },
    open(){
      search.value='';
      moved=false;
      dialog.showModal();
      draw();
      // A touch screen would raise its keyboard over the list.
      (matchMedia('(hover:hover) and (pointer:fine)').matches?search:list).focus({preventScroll:true});
      marked?.scrollIntoView({block:'center'});
    },
  };
}
