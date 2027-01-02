// The editor: a dance is changed as data, through controls that offer only what its libraries
// allow, and every change is compiled and shown in the player beside it.
/** @type {Editing|null} */
let editing=null;
let previewing=0,choosing=0,previewSoon;
const editor=/** @type {HTMLElement} */($('editor'));
const STARTER=`format: dancescore/0.1
title: New dance
formation: two-couple-proper
sections:
  - label: A
    sequence:
      - circle-left
      - circle-right
`;
const words=name=>String(name).replaceAll('-',' ');
const slugOf=title=>title.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'dance';
/** @template {keyof HTMLElementTagNameMap} K
    @param {K} tag
    @param {{hint?:string,[name:string]:any}} props
    @param {(Node|string)[]} children
    @returns {HTMLElementTagNameMap[K]} */
function make(tag,{hint,...props}={},...children){
  const node=Object.assign(document.createElement(tag),props);
  if(hint)node.dataset.hint=hint;
  node.append(...children);
  return node;
}
// A figure in a sequence is its name alone, or its name with the parameters it changes.
// The editor's own icons, all drawn in one square, so they line up with one another.
const ICONS={remove:'M7 7l10 10M17 7L7 17',fold:'M6 15l6-6 6 6',more:'M6 9l6 6 6-6',add:'M12 5v14M5 12h14',
  reset:'M5 5v5h5M5.5 10a7 7 0 1 1-.5 4',undo:'M9 5L4 10l5 5M4 10h10a5 5 0 0 1 0 10h-3',redo:'M15 5l5 5-5 5M20 10H10a5 5 0 0 0 0 10h3',
  grip:'M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01'};
function drawn(path,className){
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  const line=document.createElementNS(svg.namespaceURI,'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  svg.classList.add(className);
  line.setAttribute('d',path);
  svg.append(line);
  return svg;
}
const icon=name=>drawn(ICONS[name],'glyph');
const figureOf=step=>typeof step==='string'?step:Object.keys(step)[0];
const changesOf=step=>typeof step==='string'?{}:step[figureOf(step)]??{};
const stepOf=(figure,changes)=>Object.keys(changes).length?{[figure]:changes}:figure;
// One control for one value. Unset, it shows the default, and set back to the default it is
// unset again, so the dance says only what it changes. `limits` are those of its list of choices.
function control(how,value,set,limits){
  const shown=value??how.default;
  const put=next=>set(same(next,how.default)?undefined:next);
  if(how.ways)return varying(how,shown,put);
  if(how.choices)return chooser(how.choices,shown,put,{limits});
  if(how.text){
    const input=make('input',{value:shown??''});
    input.onchange=()=>{
      if(input.value.trim())put(input.value.trim());
      else input.value=shown??'';
    };
    return input;
  }
  const input=make('input',{type:'number',value:shown??'',inputMode:'decimal'});
  if(how.least!=null)input.min=how.least;
  if(how.most!=null)input.max=how.most;
  input.step=how.step??'any';
  // Whatever is typed becomes the nearest value that is allowed.
  input.onchange=()=>{
    if(input.value===''||Number.isNaN(Number(input.value)))return void(input.value=shown??'');
    input.value=String(nearest(how,Number(input.value)));
    put(Number(input.value));
  };
  return input;
}
function nearest(how,number){
  if(how.step)number=Math.round(number/how.step)*how.step;
  return Math.min(how.most??Infinity,Math.max(how.least??-Infinity,number));
}
// How many are in the set, and what a value that depends on that comes to. What fills a phrase
// depends on the moves before it, so it comes to nothing by itself.
const setSize=()=>editing.allowed.formations[formationOf()].couples??editing.document.couples??4;
const amountOf=value=>value==='couples'?setSize()
  :typeof value!=='object'?value
  :'fill' in value?null
  :value['per-couple']*setSize()+(value.plus??0);
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const unitOf=()=>editing.allowed.formations[formationOf()].units==='threes'?'line':'couple';
// A value in words, for a button's name.
const inWords=value=>value==='couples'?`one per ${unitOf()}`
  :value===null || typeof value!=='object'?words(value)
  :'fill' in value?`fill ${value.fill}`
  :`${value['per-couple']} per ${unitOf()}${value.plus?` ${value.plus<0?'−':'+'} ${Math.abs(value.plus)}`:''}`;
// A number that can depend on the dance: a menu says how it is set, and a field takes each number
// that way needs. Setting it another way keeps what it comes to.
function varying(how,shown,put){
  const box=make('span',{className:'varying'});
  let value=shown;
  const wayOf=()=>typeof value==='object'?Object.keys(how.ways).find(way=>way in value):value==='couples'?'couples':'fixed';
  const names={fixed:how.ways.couples?'in all':'counts',couples:`one per ${unitOf()}`,'per-couple':`per ${unitOf()}`,fill:'to fill'};
  const take=next=>{value=next;put(next);};
  // What is taken away or added keeps the whole within what is allowed.
  const perCouple=(each,plus)=>{
    const most=how.ways['per-couple'];
    each=nearest(most['per-couple'],each);
    plus=Math.min(how.most-each*setSize(),Math.max(how.least-each*setSize(),nearest(most.plus,plus)));
    return {'per-couple':each,...(plus?{plus}:{})};
  };
  const change=way=>{
    const now=amountOf(value)??(typeof how.default==='number'?how.default:4);
    if(way==='fixed')take(nearest(how,now));
    if(way==='couples')take('couples');
    if(way==='per-couple'){
      const each=Math.max(1,Math.round(now/setSize()));
      take(perCouple(each,now-each*setSize()));
    }
    // Eight bars make a phrase.
    if(way==='fill')take({fill:nearest(how.ways.fill.fill,8*(editing.document['counts-per-bar']??2))});
    draw();
    // What was chosen is said, and its list stays closed.
    box.querySelector('.chooser').rest();
  };
  const number=(limits,held,set)=>control({...limits,default:undefined,ways:undefined},held,next=>{
    set(next);
    // Redrawn once the focus has moved on, and given back where it went.
    setTimeout(()=>{
      const at=[...box.querySelectorAll('input')].indexOf(/** @type {Found} */(document.activeElement));
      draw();
      if(at>=0)box.querySelectorAll('input')[at]?.focus();
    });
  });
  const draw=()=>{
    const label=box.querySelector('input')?.ariaLabel,way=wayOf();
    const menu=chooser(['fixed',...Object.keys(how.ways)],way,change,{name:way=>names[way]??''});
    menu.querySelector('input').ariaLabel='Set by';
    const comes=make('small');
    comes.tell=()=>{comes.textContent=`= ${amountOf(value)} with ${setSize()} ${unitOf()}s`;};
    comes.className='comes';
    const first=way==='couples'?make('input',{disabled:true,value:setSize()})
      :way==='fixed'?number(how,value,take)
      :way==='fill'?number(how.ways.fill.fill,value.fill,fill=>take({fill}))
      :number(how.ways['per-couple']['per-couple'],value['per-couple'],each=>take(perCouple(each,value.plus??0)));
    if(first instanceof HTMLInputElement && way==='couples')first.tell=()=>{first.value=String(setSize());};
    if(first.tell)first.classList.add('comes');
    if(label)first.ariaLabel=label;
    box.replaceChildren(first,menu);
    if(way==='per-couple'){
      const plus=number(how.ways['per-couple'].plus,value.plus??0,next=>take(perCouple(value['per-couple'],next)));
      plus.ariaLabel='Plus';
      comes.tell();
      box.append(make('span',{className:'plus'},make('span',{textContent:'plus',ariaHidden:'true'}),plus,comes));
    }
    if(way==='fill')box.append(make('small',{textContent:message('editor.fills',{counts:value.fill})}));
  };
  draw();
  return box;
}
// What the compiler says, with figures and formations by the names the editor gives them.
const readable=text=>text.replace(/[a-z0-9]+(-[a-z0-9]+)+/g,name=>
  name in editing.allowed.figures || name in editing.allowed.formations?words(name):name)
  .replace(/^./,letter=>letter.toUpperCase());
// A press under way, until its click has been given out. Closing a list can shorten the editor and
// slide it under the pointer, so one that closes for a press waits, or the press would be lost.
// A grip needs no click: the list is out of the way before anything is dragged.
/** @type {Promise<void>} */
let pressing=null;
document.addEventListener('pointerdown',({target})=>{
  if(/** @type {HTMLElement} */(target).closest('.grip'))return;
  pressing=new Promise(resolve=>{
    const over=()=>setTimeout(()=>{pressing=null;resolve();});
    for(const kind of ['pointerup','pointercancel'])document.addEventListener(kind,over,{once:true,capture:true});
  });
},true);
// A choice among the values allowed: the one chosen, and on focus the list of them all, which
// typing narrows. Nothing but a value from the list can be chosen.
// `limits` may say that some are `refused` here, or `warned` of what they would break. Those come
// last, each with its reason, and one that is refused cannot be chosen. Others may be `noted`.
// With `address`, any https address can be given too: it says the same of one, once it is checked,
// and `turnedDown` hears why one that was typed and left cannot be used.
// With `folds`, only those with nothing wrong are listed, until the rest are asked for or searched
// for. It gives the words that ask for them, and those to show until the limits are known.
/** @param {string[]} choices
    @param {string} shown
    @param {(choice:string)=>void} pick
    @param {{picture?:(choice:string)=>Node,limits?:()=>Promise<any>,name?:(choice:string)=>string,
    address?:(url:string)=>Promise<any>,turnedDown?:(why:string)=>void,
    folds?:{others:(count:number)=>string,waiting:string}}} how */
function chooser(choices,shown,pick,{picture,limits,name=words,address,turnedDown,folds}={}){
  const input=make('input',{value:name(shown??''),spellcheck:false,autocomplete:'off'});
  // A list that scrolls would be a stop of its own for Tab, and be gone once it was reached.
  const list=make('ul',{hidden:true,tabIndex:-1});
  // The picture lies inside the field, so pressing it opens the list as the words do.
  const box=make('span',{className:'chooser'},...(picture?[picture(shown)]:[]),input,icon('more'),list);
  input.setAttribute('role','combobox');
  // A short list needs no search, so a phone keeps its keyboard away.
  if(choices.length<9 && !address)input.inputMode='none';
  input.setAttribute('aria-autocomplete','list');
  input.setAttribute('aria-expanded','false');
  list.setAttribute('role','listbox');
  let found=[],at=-1,refused={},warned={},noted={},soon,waiting=Boolean(folds),unfolded=false,folded=0;
  const checked={},given=text=>address && /^[a-z]+:\/\/./i.test(text.trim())?text.trim():null;
  const check=url=>checked[url]?.done??(checked[url]={refused:message('tune.checking'),done:address(url).then(said=>(checked[url]={...said,done:Promise.resolve(said)}))}).done;
  const mark=()=>list.querySelectorAll('[role=option]').forEach((item,k)=>{
    item.classList.toggle('at',k===at);
    if(k===at)item.scrollIntoView({block:'nearest'});
  });
  // The nearest matches come first: the very words, then names that begin with them.
  const rank=(name,text)=>name===text?0:name.startsWith(text)?1:2;
  const open=text=>{
    const terms=text.toLowerCase().split(/\s+/).filter(Boolean);
    const url=given(text),of=choice=>checked[choice]??{refused:refused[choice],warned:warned[choice],noted:noted[choice]};
    found=url?[url]:choices.filter(choice=>terms.every(term=>name(choice).toLowerCase().includes(term)));
    if(terms.length)found.sort((a,b)=>rank(name(a).toLowerCase(),terms.join(' '))-rank(name(b).toLowerCase(),terms.join(' ')));
    clearTimeout(soon);
    // An address is checked once it has stopped changing.
    if(url && !checked[url])soon=setTimeout(()=>check(url).then(()=>{if(!list.hidden && given(input.value)===url)open(url);}),400);
    const standing=choice=>of(choice).refused?2:of(choice).warned?1:0;
    // What is wrong with a choice is said once, over all the choices it is true of.
    const wrong=choice=>readable(of(choice).refused??of(choice).warned??'');
    found=[0,1,2].flatMap(kind=>{
      const alike=found.filter(choice=>standing(choice)===kind);
      // The reasons come in the order they were given.
      const reasons=new Set([...Object.keys(warned).filter(choice=>alike.includes(choice)),...alike].map(wrong));
      return [...reasons].flatMap(reason=>alike.filter(choice=>wrong(choice)===reason));
    });
    if(waiting && !url)found=found.filter(choice=>choice===shown);
    const fitting=found.filter(choice=>!standing(choice) || choice===shown);
    const folding=folds && !url && !terms.length && !unfolded && found.some(choice=>!standing(choice));
    folded=folding?found.length-fitting.length:0;
    if(folding)found=fitting;
    list.replaceChildren(...found.flatMap((choice,k)=>{
      const {refused:no,noted:also}=of(choice),reason=wrong(choice),kind=['','warned','refused'][standing(choice)];
      const item=make('li',{className:kind},...(picture?[picture(choice)]:[]),
        make('span',{},name(choice),...(also && !reason?[make('small',{textContent:also})]:[])));
      if(no)item.setAttribute('aria-disabled','true');
      if(reason)item.setAttribute('aria-description',reason);
      item.setAttribute('role','option');
      item.setAttribute('aria-selected',String(choice===shown));
      // The press chooses before the field can lose its focus.
      item.onpointerdown=event=>{event.preventDefault();choose(choice);};
      return reason && (!k || wrong(found[k-1])!==reason)?[make('li',{className:`reason ${kind}`,role:'presentation',textContent:reason}),item]:[item];
    }));
    if(folded){
      const more=make('li',{className:'others',role:'option',textContent:folds.others(folded)});
      more.onpointerdown=event=>{event.preventDefault();unfold();};
      list.append(more);
    }
    if(!found.length)list.append(make('li',{className:'none',textContent:waiting?folds.waiting:message('editor.no-choices')}));
    if(address && !url)list.append(make('li',{className:'none',textContent:message('editor.paste-address')}));
    at=terms.length?0:found.indexOf(shown);
    list.hidden=false;
    input.setAttribute('aria-expanded','true');
    mark();
    list.scrollIntoView({block:'nearest'});
  };
  // The first of those that were folded away takes the mark.
  const unfold=()=>{
    unfolded=true;
    const before=found.length;
    open('');
    at=before;
    mark();
    list.scrollTop=/** @type {HTMLElement} */(list.querySelector('.reason')).offsetTop;
  };
  const close=()=>{
    list.hidden=true;
    unfolded=false;
    input.setAttribute('aria-expanded','false');
    input.value=name(shown??'');
  };
  // An address that is typed and then left, or entered, is taken once it has been checked.
  const take=async url=>{
    close();
    if(url===shown)return;
    input.value=url;
    const said=await check(url);
    if(!input.isConnected || input.value!==url)return;
    if(said.refused)turnedDown(said.refused);
    else choose(url);
  };
  const choose=choice=>{
    if((checked[choice]??{refused:refused[choice]}).refused)return;
    const changed=choice!==shown;
    shown=choice;
    close();
    if(changed)pick(choice);
  };
  // The focus can be put here without opening the list.
  let resting=false;
  box.choose=choose;
  box.rest=()=>{
    resting=true;
    input.focus();
    resting=false;
  };
  input.onfocus=async()=>{
    input.select();
    if(resting)return;
    open('');
    const said=await limits?.().catch(()=>null);
    if(!said || said.error){if(!waiting)return;}
    else ({refused={},warned={},noted={}}=said);
    waiting=false;
    // The list is put in its new order, unless it was closed or something in it is being chosen.
    if(!list.hidden)open(input.value===name(shown??'')?'':input.value);
  };
  // A press on the field opens its list, and another closes it, unless a search is being typed.
  let pressed=false;
  input.onpointerdown=()=>{pressed=!list.hidden && input.value===name(shown??'');};
  // A press on text that is selected would drop the selection after the click, so it is dropped before.
  input.onmousedown=()=>{if(list.hidden)input.setSelectionRange(0,0);};
  input.onclick=()=>{
    if(list.hidden){
      input.select();
      open('');
    }else if(pressed)close();
  };
  input.oninput=()=>open(input.value);
  input.onblur=()=>{
    const url=!list.hidden && given(input.value);
    if(url)take(url);
    else if(pressing)pressing.then(()=>{if(document.activeElement!==input)close();});
    else if(!list.hidden)close();
  };
  input.onkeydown=event=>{
    const {key}=event;
    if(key==='ArrowDown'||key==='ArrowUp'){
      event.preventDefault();
      if(list.hidden)return open('');
      at=Math.min(found.length-(folded?0:1),Math.max(0,at+(key==='ArrowDown'?1:-1)));
      mark();
    }else if(key==='Enter'&&!list.hidden){
      event.preventDefault();
      if(given(input.value))take(given(input.value));
      else if(folded && at===found.length)unfold();
      else if(found[at]!==undefined)choose(found[at]);
    }else if(key==='Escape'&&!list.hidden){
      event.preventDefault();
      close();
    }
  };
  return box;
}
// Puts a move or a section where `to` says it ends up.
function place(kind,from,to){
  const {sections}=editing.document;
  if(to.s===from.s && to.k===from.k)return false;
  if(kind==='section'){
    sections.splice(to.s,0,...sections.splice(from.s,1));
    changed({rebuild:true});
    return to;
  }
  const source=sections[from.s],target=sections[to.s];
  // A section keeps at least one move.
  if(source!==target && source.sequence.length===1)return false;
  target.sequence.splice(to.k,0,...source.sequence.splice(from.k,1));
  // Neither section is the length it was said to be.
  delete source.counts;
  delete target.counts;
  changed({rebuild:true,at:indexOf(to)});
  return to;
}
// Where a move stands among all the moves of the dance.
/** @param {Place} place */
const indexOf=({s,k})=>editing.document.sections.slice(0,s).reduce((sum,{sequence})=>sum+sequence.length,k);
// The list is worked from the keyboard by its lines, a section's heading or a move. The grip of
// a line holds the focus for it.
/** @param {Place} place */
function focusLine({s,k}){
  const line=[...editor.querySelectorAll('.section,.move')].find(({where})=>where.s===s && where.k===k);
  // Where it is gone, its section or the last one stands for it.
  if(!line)return k===undefined?focusLine({s:editing.document.sections.length-1}):focusLine({s});
  line.querySelector('.grip').focus({preventScroll:true});
  (k===undefined?line.firstElementChild:line).scrollIntoView({block:'nearest'});
}
// To the list from elsewhere: the move being worked on, or the first.
function focusList(){
  if(editor.classList.contains('watching'))watch(false);
  focusLine(editor.querySelector('.move.at')?.where??{s:0,k:0});
}
// The arrows work the side that has the focus, the list or the dance, and never both.
function switchSides(){
  if(editor.contains(document.activeElement))frame.contentWindow.focus();
  else focusList();
}
/** @param {Place} to */
function addMove(to){
  const names=figuresFor(formationOf()),section=editing.document.sections[to.s];
  section.sequence.splice(to.k,0,names.includes('wait')?'wait':names[0]);
  delete section.counts;
  changed({rebuild:true,at:indexOf(to)});
  // What to add is chosen at once.
  editor.querySelector('.move.at .chooser input').focus();
}
// A dance keeps at least one section, and a section one move.
/** @param {Place} place */
function removeLine({s,k}){
  const {sections}=editing.document,from=k===undefined?sections:sections[s].sequence;
  if(from.length===1)return;
  // The move being worked on stays open, unless it is what goes.
  const {at}=editing,first=indexOf({s,k:k??0}),after=first+(k===undefined?sections[s].sequence.length:1);
  const still=at===null || at<first?at:at<after?null:at-(after-first);
  from.splice(k??s,1);
  if(k!==undefined)delete sections[s].counts;
  changed({rebuild:true,at:still});
  focusLine(k===undefined?{s:Math.min(s,from.length-1)}:{s,k:Math.min(k,from.length-1)});
}
// One place up or down. A move goes on into the next section.
/** @param {Place} place */
function shift({s,k},way){
  const {sections}=editing.document,next=sections[s+way];
  const to=k!==undefined && sections[s].sequence[k+way]?{s,k:k+way}
    :!next?null
    :k===undefined?{s:s+way}
    :{s:s+way,k:way<0?next.sequence.length:0};
  if(to && place(k===undefined?'section':'move',{s,k},to))focusLine(to);
}
function lineKeys(event){
  const {key,target,altKey}=event;
  if(event.ctrlKey || event.metaKey || !target.matches('.grip'))return;
  const line=target.closest('.move,.section'),{where}=line,{s,k}=where;
  const way={ArrowUp:-1,ArrowDown:1}[key];
  const step=()=>{
    const lines=[...editor.querySelectorAll('.section,.move')],to=lines[lines.indexOf(line)+way]?.where;
    if(to)focusLine(to);
  };
  const run=way?(altKey?()=>shift(where,way):step)
    :altKey?null
    :key==='Enter'?()=>line.querySelector('input').focus()
    :key==='a' || key==='A'?()=>addMove({s,k:k===undefined?0:k+1})
    :key==='Delete' || key==='Backspace'?()=>removeLine(where):null;
  if(!run)return;
  event.preventDefault();
  run();
}
const APPLE=/Mac|iPhone|iPad/.test(navigator.platform),withKey=key=>APPLE?`⌘${key}`:`Ctrl+${key}`;
const REDO=APPLE?'⇧⌘Z':'Ctrl+Shift+Z',ALT=APPLE?'⌥':'Alt+';
const LIBRARY_KEY={keys:['h'],shown:'H',does:'Go to library page',run:()=>$('to-library').click()};
const EDIT_KEYS=[{keys:['e'],shown:'E',does:'Edit a copy',run:()=>editButton.click()},LIBRARY_KEY];
const LIST_KEYS=[
  {keys:['e'],shown:'E',does:'Switch between the list and the dance',run:switchSides},
  {shown:'↑ ↓ in the list',does:'Go along the moves'},
  {shown:'Enter in the list',does:'Open a move, or rename a section'},
  {shown:'A in the list',does:'Add a move below'},
  {shown:'Delete in the list',does:'Remove a move or a section'},
  {shown:`${ALT}↑ ${ALT}↓ in the list`,does:'Move it up or down'},
  {shown:'Esc in the list',does:'Close the open move'},
  {shown:withKey('Z'),does:`Undo, or redo with ${REDO}`},
  {shown:withKey('S'),does:'Save file'},
  LIBRARY_KEY,
];
// Whether an open dance can be edited, or is being, and the keys that go with it.
// The player can play a dance to any tune of the library. One being edited has its tune in the editor.
async function offerTunes(page){
  if(editing)return page.dancescore?.offerTunes(null);
  const known=await tunes().catch(()=>null);
  if(known && !editing && page===frame.contentWindow)page.dancescore?.offerTunes({tunes:known,bytesOf});
}
function offerEditing(){
  editButton.hidden=!opened || Boolean(editing);
  frame.contentWindow.dancescore?.offerKeys(editing?LIST_KEYS:opened?EDIT_KEYS:[LIBRARY_KEY]);
  offerTunes(frame.contentWindow);
}
// Text being typed has the browser's own undo, until it is taken or is back to what it was. The
// browser would go on to undo what was typed in other fields.
let typing=false,untyped='';
editor.addEventListener('input',({target})=>{typing=target.value!==untyped;});
for(const kind of /** @type {const} */(['change','focusin','focusout']))editor.addEventListener(kind,({target})=>{typing=false;untyped=target.value;});
// Saving and undoing work wherever the focus is.
function wholeDanceKeys(event){
  const key=event.key.toLowerCase();
  if(!editing || loading.open || leaving.open || switcher.open || event.altKey || !(event.ctrlKey || event.metaKey))return;
  const back=key==='z' && !event.shiftKey,again=key==='z' && event.shiftKey || key==='y' && event.ctrlKey;
  if(key!=='s' && !((back || again) && !typing))return;
  event.preventDefault();
  if(key!=='s')return undo(back?'past':'future');
  // What was being typed is taken, and saved with the rest.
  const field=/** @type {HTMLElement} */(document.activeElement);
  if(editor.contains(field) && field.matches('input,textarea')){
    field.blur();
    (field.closest('.move')?.querySelector('.grip')??field).focus();
  }
  if(!event.repeat)saveDance();
}
document.addEventListener('keydown',wholeDanceKeys,true);
// Back to how the dance was before a change, or on again.
function undo(from){
  const was=editing[from].pop();
  if(!was)return;
  editing[from==='past'?'future':'past'].push(editing.written);
  editing.written=was;
  editing.document=JSON.parse(was);
  changed({rebuild:true,at:null});
}
// A grip lifts its move or section to follow the pointer. One gap, the size of what was lifted,
// shows where it will land, and is its own place until it has passed a neighbor.
function lift(kind,from,handle,event){
  /** @type {HTMLElement} */(document.activeElement)?.blur(); // What was being typed is taken before anything moves.
  const item=handle.closest('.'+kind),grabbed=event.clientY-item.getBoundingClientRect().top;
  const {left,width,height}=item.getBoundingClientRect(),{margin}=getComputedStyle(item);
  const gap=make('div',{className:'gap'});
  Object.assign(gap.style,{height:height+'px',margin});
  item.before(gap);
  item.classList.add('lifted');
  Object.assign(item.style,{left:left+'px',width:width+'px'});
  // What it can pass: other sections, or other moves and the headings between them.
  const alone=kind==='move' && editing.document.sections[from.s].sequence.length===1;
  const others=alone?[]:[...editor.querySelectorAll(kind==='section'?'.section':'.section>header,.move')]
    .filter(other=>other!==item).slice(kind==='section'?0:1);
  const middle=other=>{const {top,height}=other.getBoundingClientRect();return top+height/2;};
  const above=other=>Boolean(gap.compareDocumentPosition(other)&Node.DOCUMENT_POSITION_PRECEDING);
  let pointer=event.clientY,frameId;
  const step=()=>{
    // Near the editor's top or bottom edge, the list scrolls under the pointer.
    const view=editor.getBoundingClientRect();
    if(pointer<view.top+56)editor.scrollTop-=8;
    else if(pointer>view.bottom-40)editor.scrollTop+=8;
    const top=pointer-grabbed;
    item.style.top=top+'px';
    for(let n=0;n<others.length;n++){
      const before=others.filter(above).at(-1),after=others.find(other=>!above(other));
      if(after && top+height>middle(after))after.after(gap);
      else if(before && top<middle(before)){
        // Up past a heading is the end of the section before it.
        if(before.matches('header'))before.parentElement.previousElementSibling.querySelector('.add').before(gap);
        else before.before(gap);
      }else break;
    }
    frameId=requestAnimationFrame(step);
  };
  const drop=keep=>{
    cancelAnimationFrame(frameId);
    handle.onpointermove=handle.onpointerup=handle.onpointercancel=null;
    removeEventListener('keydown',cancel,true);
    const section=gap.closest('.section');
    const s=kind==='section'?others.filter(above).length:section.where.s;
    const to=kind==='section'?{s}:{s,k:[...section.querySelectorAll('.move')].filter(move=>move!==item && above(move)).length};
    gap.remove();
    item.classList.remove('lifted');
    for(const name of ['left','width','top'])item.style[name]='';
    // Moved or only pressed, its line has the keys.
    focusLine(keep && place(kind,from,to) || from);
    if(kind==='section')editor.querySelectorAll('.section')[keep?s:from.s].scrollIntoView({block:'nearest'});
  };
  const cancel=event=>{
    if(event.key!=='Escape')return;
    event.preventDefault();
    event.stopPropagation();
    drop(false);
  };
  handle.setPointerCapture(event.pointerId);
  handle.onpointermove=({clientY})=>{pointer=clientY;};
  handle.onpointerup=({clientY})=>{
    pointer=clientY;
    cancelAnimationFrame(frameId);
    step();
    drop(true);
  };
  handle.onpointercancel=()=>drop(false);
  addEventListener('keydown',cancel,true);
  step();
}
function grip(kind,from,name){
  const handle=make('button',{className:'grip',hint:`Drag to reorder, or press ${ALT}↑ or ${ALT}↓`},icon('grip'));
  handle.setAttribute('aria-label',`${name}: ${kind}. Enter opens it, and ${APPLE?'Option':'Alt'} with an arrow key moves it.`);
  handle.onpointerdown=event=>{
    if(event.button)return;
    event.preventDefault();
    lift(kind,from,handle,event);
  };
  return handle;
}
// A named control for a value that has a default, which a changed value can be set back to.
function setting(label,how,value,set,limits){
  const reset=make('button',{className:'icon reset',hint:`Reset to ${inWords(how.default)}`},icon('reset'));
  reset.setAttribute('aria-label',`Reset ${label} to ${inWords(how.default)}`);
  // The button keeps its place when there is nothing to reset, so nothing moves.
  const show=now=>{reset.style.visibility=now===undefined || same(now,how.default)?'hidden':'visible';};
  const line=row(label,control(how,value,next=>{show(next);set(next);},limits));
  reset.onclick=()=>{
    set(undefined);
    drawEditor();
  };
  show(value);
  line.append(reset);
  return line;
}
// The library's icon for a figure, drawn as a line.
const iconOf=figure=>drawn(editing.allowed.figures[figure]?.icon??'','move-icon');
// A named control. The name is the control's own, so a list of choices is no part of it.
function row(label,field){
  (field.matches('input,textarea')?field:field.querySelector('input')).setAttribute('aria-label',label);
  return make('div',{className:'row'},make('span',{textContent:label,ariaHidden:'true'}),field);
}
// The one that was open folds, and this one stays where it is as it opens.
function unfold(move,at){
  const top=move.getBoundingClientRect().top;
  editing.at=at;
  editor.querySelector('.move.at')?.classList.remove('at');
  move.classList.add('at');
  editor.scrollTop+=move.getBoundingClientRect().top-top;
}
// A press on the player's timeline opens the move danced there, and brings it into view.
function showScrubbed(){
  const moves=editor.querySelectorAll('.move'),{good,shown}=editing??{};
  // While the player keeps an earlier version of the dance, its moves may be other ones.
  if(!good || shown!==moves.length)return;
  const at=frame.contentWindow.dancescore.move??0;
  unfold(moves[at],at);
  moves[at].scrollIntoView({block:'nearest'});
}
// The move being worked on goes back to a line. Its grip takes the focus, so the keys go on from there.
function fold(){
  const move=editor.querySelector('.move.at');
  if(!move || !editing)return;
  const inside=move.contains(document.activeElement);
  if(inside)/** @type {HTMLElement} */(document.activeElement).blur();
  move.classList.remove('at');
  editing.at=null;
  if(inside)move.querySelector('.grip').focus({preventScroll:true});
}
// Escape folds it, once any open list has closed, and so does a press anywhere else in the editor.
editor.addEventListener('keydown',event=>{
  if(!editing || event.defaultPrevented)return;
  // A press beside the lines leaves the focus on the list as a whole.
  if(event.target===editor && /^Arrow/.test(event.key)){
    event.preventDefault();
    return focusList();
  }
  if(event.key!=='Escape')return lineKeys(event);
  // From the name of a section, back to its line.
  if(event.target.matches('.section>header input'))focusLine(event.target.closest('.section').where);
  fold();
});
editor.addEventListener('click',({target})=>{
  if(editing && !dismissed && target.isConnected && !target.closest('.move,button'))fold();
});
// A press beside an open list closes the list and does no more.
let dismissed=false;
editor.addEventListener('pointerdown',({target})=>{
  const list=editor.querySelector('.chooser ul:not([hidden])');
  dismissed=Boolean(list && !list.parentNode.contains(target));
},true);
// What a move changes from its defaults, in a few words. Its counts are shown on their own.
function inShort(figure,changes){
  const known=editing.allowed.figures[figure]?.parameters??{};
  // The library has words for most settings. Any other goes by its name and value.
  const said=(key,value)=>known[key]?.says[known[key].choices?.indexOf(value)];
  return Object.entries(changes).filter(([key])=>key!=='counts')
    .map(([key,value])=>said(key,value)??(value===true?words(key):value===false?`no ${words(key)}`
      :`${words(known[key]?.title??key)} ${inWords(value)}`)).join(', ');
}
// The figures a formation can dance, by name.
function figuresFor(formation){
  return Object.entries(editing.allowed.figures)
    .filter(([,{formations}])=>formations.includes(formation))
    .map(([name])=>name).sort();
}
// The fewest a set can have, for a formation and the moves of the dance.
const fewestIn=formation=>Math.max(editing.allowed.formations[formation].fewest,
  ...stepsOf().map(step=>editing.allowed.figures[figureOf(step)]?.fewest??1));
const stepsOf=()=>editing.document.sections.flatMap(({sequence})=>sequence);
const formationOf=()=>editing.document.formation??editing.allowed.fields.formation.default;
/** @param {{rebuild?:boolean,at?:number|null}} how */
function changed({rebuild=false,at}={}){
  const now=JSON.stringify(editing.document);
  if(now!==editing.written){
    editing.past.push(editing.written);
    editing.future=[];
    editing.written=now;
  }
  editing.dirty=true;
  holdBack();
  tellKept();
  if(at!==undefined)editing.at=at;
  // Until there is a preview of it, the player has the dance as it was, whose moves may be other
  // ones. A preview still being made is of that dance too.
  editing.shown=null;
  ++previewing;
  markDanced(null);
  if(rebuild){
    // What was said may be about something that has moved.
    editing.said={};
    drawEditor();
  }else showLengths();
  clearTimeout(previewSoon);
  previewSoon=setTimeout(preview,250);
}
function setField(key,value){
  if(value===undefined)delete editing.document[key];
  else setIn(editing.document,key,value);
}
// A setting the dance did not have goes before its sections, as dances are written.
function setIn(document,key,value){
  const {sections}=document,added=!(key in document);
  document[key]=value;
  if(!added)return;
  delete document.sections;
  document.sections=sections;
}
/** What a tune comes to beside the dance.
    @returns {Promise<Measured>} */
async function measure(url,given){
  const {document:dance,allowed,round}=editing;
  const tune=readTune(await bytesOf(url),dance.tempo??allowed.fields.tempo.default),lead=given??tune.lead;
  return {marked:tune.lead,lead,...fitOf(tune,lead,{round,beat:dance['counts-per-bar']??allowed.fields['counts-per-bar'].default})};
}
const checkTune=async url=>isAddress(url)?measure(url).catch(error=>({refused:whyNot(error)})):{refused:message('tune.not-https')};
// The dance's tune: the address of a MIDI file, chosen from the library by its title or pasted.
function tuneField(){
  const {document:dance,allowed,tunes}=editing,box=make('div',{className:'tune'});
  const said=make('small',{className:'tune-said',role:'status'}),beats=make('div');
  // A tune from elsewhere may not say where count one falls, or be wrong about it.
  const drawBeats=marked=>{
    if(beats.contains(document.activeElement))return;
    beats.replaceChildren();
    if(marked===undefined || tunes[dance.tune])return;
    beats.append(setting('Lead-in beats',{...allowed.fields['lead-in'],default:marked},dance['lead-in'],value=>{setField('lead-in',value);changed();}));
    /** @type {HTMLElement} */(beats.firstElementChild).dataset.key='lead-in';
  };
  const name=url=>url?tunes[url]?.title??url:'';
  const known=Object.keys(tunes).sort((a,b)=>byTitle(name(a),name(b)));
  const pick=chooser(known,dance.tune??'',url=>{
    setField('tune',url||undefined);
    // The beats before count one belong to the tune they were given for.
    setField('lead-in',undefined);
    changed();
  },{name,address:checkTune,folds:{others:count=>message('tune.others',{count}),waiting:message('tune.matching')},
    limits:async()=>{
      const all=await Promise.all(known.map(async url=>[url,await checkTune(url)]));
      const by=kind=>Object.fromEntries(all.filter(([,said])=>said[kind]).sort(([,a],[,b])=>nearestFirst(a,b)).map(([url,said])=>[url,said[kind]]));
      return {refused:by('refused'),warned:by('warned'),noted:by('noted')};
    },
    turnedDown:why=>{
      said.className='tune-said off';
      said.textContent=message('tune.kept',{reason:why});
    }});
  const clear=make('button',{className:'icon clear',hint:'Clear tune',ariaLabel:'Clear tune',onclick:()=>{
    pick.choose('');
    pick.rest();
  }},icon('remove'));
  pick.querySelector('input').placeholder='Choose a tune';
  pick.append(clear);
  let telling=0;
  box.tell=async()=>{
    const turn=++telling,tune=dance.tune;
    clear.hidden=!tune;
    const {refused,warned,noted,lead,marked}=tune?await measure(tune,dance['lead-in']).catch(error=>/** @type {Measured} */({refused:whyNot(error)})):{};
    if(turn!==telling)return;
    said.className='tune-said'+(refused||warned?' off':'');
    said.textContent=[refused??warned??noted??'',lead && tunes[tune]?message('tune.lead-in',{beats:lead}):''].filter(Boolean).join(', ');
    drawBeats(marked);
  };
  const line=row('Tune',pick);
  line.dataset.key='tune';
  box.append(line,said,beats);
  return box;
}
// What is written about the dance: free text, any of it left out when empty.
function about(){
  const names={url:'Link'},{document:dance,allowed}=editing;
  const rows=Object.entries(allowed.source).map(([key,kind])=>{
    const long=kind==='list' || key==='notes',held=dance.source?.[key];
    const field=make(long?'textarea':'input',{...long && {rows:2},value:kind==='list'?(held??[]).join('\n'):held??''});
    if(kind==='list')field.placeholder='One on each line';
    field.onchange=()=>{
      const lines=field.value.split('\n').map(line=>line.trim()).filter(Boolean);
      const value=kind==='list'?lines:field.value.trim(),source={...dance.source};
      if(value.length)source[key]=value;
      else delete source[key];
      setField('source',Object.keys(source).length?source:undefined);
      changed();
    };
    return row(names[key]??key[0].toUpperCase()+words(key).slice(1),field);
  });
  const section=make('details',{className:'about',open:Boolean(editing.about)},make('summary',{},icon('more'),make('b',{textContent:'About the dance'})),...rows);
  section.ontoggle=()=>{editing.about=section.open;};
  return section;
}
function drawEditor(){
  const {document:dance,allowed}=editing,formation=allowed.formations[formationOf()];
  const scroll=editor.scrollTop,focused=editor.contains(document.activeElement) && document.activeElement!==editor?document.activeElement:null;
  const line=focused?.closest('.move,.section')?.where;
  const top=make('div',{className:'bar'},
    make('div',{className:'whose'},make('b',{textContent:editing.copy?'Editing a copy':'New dance'}),make('small',{id:'kept',role:'status'})),
    make('button',{id:'undo',className:'icon',hint:`Undo (${withKey('Z')})`,ariaLabel:'Undo',onclick:()=>undo('past')},icon('undo')),
    make('button',{id:'redo',className:'icon',hint:`Redo (${REDO})`,ariaLabel:'Redo',onclick:()=>undo('future')},icon('redo')),
    make('button',{className:'plain switch',onclick:()=>watch(!editor.classList.contains('watching'))}),
    make('button',{textContent:'Save',ariaLabel:'Save file',hint:`Save file (${withKey('S')})`,onclick:saveDance}),
    make('button',{className:'plain',textContent:'Close',onclick:closeEditor}));
  const fields=allowed.fields;
  const size=formation.units==='threes'?'Lines of three':'Couples';
  const title=row('Title',control(fields.title,dance.title,value=>{if(value)dance.title=value;changed();}));
  const general=[
    setting('Formation',fields.formation,dance.formation,value=>{
      setField('formation',value);
      // A formation of one size has no size to choose.
      const {couples}=allowed.formations[formationOf()],fewest=fewestIn(formationOf());
      if(couples)delete dance.couples;
      else if((dance.couples??4)<fewest)setField('couples',fewest);
      changed({rebuild:true});
    },async()=>({warned:Object.fromEntries(Object.keys(allowed.formations).flatMap(name=>{
      const without=[...new Set(stepsOf().map(figureOf))].filter(figure=>!allowed.figures[figure]?.formations.includes(name));
      return without.length && name!==formationOf()?[[name,missing(without)]]:[];
    }))})),
    formation.couples
      ?row(size,make('input',{value:formation.couples,disabled:true}))
      :setting(size,{...fields.couples,default:4,least:Math.max(fields.couples.least,fewestIn(formationOf()))},dance.couples,
        value=>{
          setField('couples',value);
          // What depends on the size of the set says what it now comes to.
          for(const node of editor.querySelectorAll('.comes'))node.tell();
          changed();
        }),
    setting('Rounds',fields.repeats,dance.repeats,value=>{setField('repeats',value);changed();}),
    setting('Tempo',fields.tempo,dance.tempo,value=>{setField('tempo',value);changed();}),
    setting('Counts per bar',fields['counts-per-bar'],dance['counts-per-bar'],value=>{setField('counts-per-bar',value);changed();}),
  ];
  title.dataset.key='title';
  ['formation','couples','repeats','tempo','counts-per-bar'].forEach((key,k)=>{general[k].dataset.key=key;});
  // Settled once, these fold to a line that says what they are.
  const gist=make('span',{className:'gist'});
  const settings=make('details',{className:'settings',open:editing.settings},
    make('summary',{},icon('more'),make('b',{textContent:'Settings'}),gist),...general);
  const sumUp=()=>{
    const couples=setSize(),rounds=amountOf(dance.repeats??fields.repeats.default);
    gist.textContent=`${words(formationOf())}, ${couples} ${unitOf()}s, ${rounds} round${rounds===1?'':'s'}, tempo ${dance.tempo??fields.tempo.default}`;
  };
  settings.ontoggle=()=>{editing.settings=settings.open;sumUp();};
  sumUp();
  const names=figuresFor(formationOf());
  let index=0;
  const sections=dance.sections.map((section,s)=>{
    const steps=section.sequence;
    // A section's stated length was a check on what it held. Once that changes, it goes.
    const edited=(options={})=>{delete section.counts;changed(options);};
    const label=make('input',{value:section.label,ariaLabel:'Section name'});
    label.onchange=()=>{
      if(label.value.trim())section.label=label.value.trim();
      else label.value=section.label;
      changed();
    };
    const head=make('header',{},grip('section',{s},section.label),label,make('small',{}),
      make('button',{className:'icon',hint:'Remove section',ariaLabel:'Remove section',disabled:dance.sections.length===1,onclick:()=>removeLine({s})},icon('remove')));
    const moves=steps.map((step,k)=>{
      const at=index++,figure=figureOf(step),changes=changesOf(step),known=allowed.figures[figure];
      const pick=chooser(names,figure,value=>{
        // A different figure starts from its own defaults.
        steps[k]=value;
        edited({rebuild:true,at});
      },{picture:iconOf,limits:()=>{
        const turn=++choosing;
        return ask({edit:{do:'choices',document:dance,files:editing.files,place:[s,k]}},()=>turn!==choosing);
      }});
      pick.querySelector('input').setAttribute('aria-label','Move');
      // At rest a move is one line: its name, whatever it changes, and its counts.
      const changesLine=make('span',{className:'changes'});
      const tell=()=>{changesLine.textContent=inShort(figure,changesOf(steps[k]));};
      tell();
      const move=make('div',{className:'move'+(at===editing.at?' at':'')},make('div',{},grip('move',{s,k},words(figure)),make('div',{className:'named'},pick,changesLine),make('span',{className:'length'}),
        make('button',{className:'icon fold',hint:'Fold (Esc)',ariaLabel:'Fold move',onclick:()=>fold()},icon('fold')),
        make('button',{className:'icon',hint:'Remove move',ariaLabel:'Remove move',disabled:steps.length===1,onclick:()=>removeLine({s,k})},icon('remove'))));
      const values=make('div',{className:'values'});
      // What the move is, for as long as it is being worked on.
      if(known?.description)move.append(make('p',{className:'what',textContent:known.description}));
      move.append(values);
      for(const [key,how] of Object.entries(known?.parameters??{})){
        // Nothing to choose where only one value is allowed.
        if(how.choices?.length===1)continue;
        const line=setting(words(how.title),how,changes[key],value=>{
          const next={...changesOf(steps[k])};
          if(value===undefined)delete next[key];
          else next[key]=value;
          steps[k]=stepOf(figure,next);
          tell();
          edited({at});
        },how.choices && (async()=>{
          const turn=++choosing,options=how.choices.map(value=>{
            const {[key]:_,...others}=changesOf(steps[k]);
            return stepOf(figure,same(value,how.default)?others:{...others,[key]:value});
          });
          const {refused={},warned={}}=await ask({edit:{do:'choices',document:dance,files:editing.files,place:[s,k],options}},()=>turn!==choosing);
          const ofValues=said=>Object.fromEntries(Object.entries(said).map(([n,why])=>[how.choices[n],why]));
          return {refused:ofValues(refused),warned:ofValues(warned)};
        }));
        line.dataset.key=key;
        values.append(line);
      }
      // Every move the formation does not have says so, though the compiler stops at the first.
      if(!names.includes(figure))complain(move,message('editor.not-in-formation',{formation:words(formationOf())}),'lasting');
      // Working on a move shows it in the player.
      const work=()=>{
        if(move.classList.contains('at'))return;
        unfold(move,at);
        showMove();
      };
      // Its buttons and its grip do their own work and leave it as it is.
      move.addEventListener('focusin',({target})=>{if(!target.closest('button'))work();});
      move.addEventListener('click',({target})=>{
        if(target.closest('button'))return;
        // The line of an open move, away from its name, folds it again.
        if(move.classList.contains('at') && !dismissed && move.firstChild.contains(target) && !target.closest('.chooser'))fold();
        else work();
        // A press on the line, away from its fields, leaves the keys with the list.
        if(!target.closest('input,textarea,.chooser'))move.querySelector('.grip').focus({preventScroll:true});
      });
      move.where={s,k};
      return move;
    });
    const add=make('button',{onclick:()=>addMove({s,k:steps.length})},icon('add'),'Add move');
    return Object.assign(make('div',{className:'section'},head,...moves,make('div',{className:'add'},add)),{where:{s}});
  });
  const addSection=make('button',{onclick:()=>{
    dance.sections.push({label:'New section',sequence:[names.includes('wait')?'wait':names[0]]});
    changed({rebuild:true});
  }},icon('add'),'Add section');
  // What the compiler says stays in view at the foot of the editor, and moves nothing.
  const said=make('p',{id:'editor-error',role:'status'});
  editor.replaceChildren(top,title,tuneField(),settings,about(),
    make('h2',{textContent:'Sections'}),...sections,make('div',{className:'add'},addSection),said);
  say(editing.said);
  watch(editor.classList.contains('watching'));
  tellKept();
  markDanced(editing.danced);
  editor.scrollTop=scroll;
  editor.onscroll=pointOut;
  // The focus stays on the line it was in, and otherwise at the settings.
  if(line)focusLine(line);
  else if(focused)editor.querySelector('.settings summary').focus({preventScroll:true});
  // On a phone that shows the dance, the lines are out of sight.
  if(focused && !editor.contains(document.activeElement))editor.focus({preventScroll:true});
  showLengths();
}
// The moves a formation does not have, the first two by name.
const missing=names=>{
  const moves=names.slice(0,2).map(words).join(', '),more=names.length-2;
  return more>0?message('editor.without-more',{moves,more}):message('editor.without',{moves});
};
// A problem is said where it is: under the value, the move or the setting it is about, or after
// the last move where the round does not end as it must.
function complain(node,text,kind=''){
  node.classList.add('wrong');
  node.append(make('div',{className:`problem ${kind}`,textContent:text}));
}
// Moves that would finish the round, each a press away.
async function offerWays(id){
  const was=editing,{document:dance,files}=was;
  const {ways=[]}=await ask({edit:{do:'finishes',document:dance,files}},()=>id!==previewing).catch(()=>/** @type {Answer} */({}));
  const problem=placeOf(['end'])?.querySelector('.problem');
  if(id!==previewing || editing!==was || !problem)return;
  problem.append(make('span',{className:'ways'},
    make('b',{textContent:ways.length?message('editor.ways'):message('editor.no-ways')}),
    ...ways.map(({moves,counts})=>make('button',{className:'plain',onclick:()=>{
      const section=dance.sections.at(-1);
      section.sequence.push(...moves);
      delete section.counts;
      changed({rebuild:true});
    }},...moves.map(step=>make('span',{},iconOf(figureOf(step)),
      [words(figureOf(step)),inShort(figureOf(step),changesOf(step))].filter(Boolean).join(', '))),make('small',{textContent:counts})))));
  pointOut();
}
/** @param {any[]} at */
function placeOf([part,s,,k,key]=[]){
  if(part==='end')return [...editor.querySelectorAll('.section>.add')].at(-1);
  if(part!=='sections')return part?[...editor.querySelectorAll('.row')].find(({dataset,parentElement})=>dataset.key===part && !parentElement.matches('.values')):null;
  const section=editor.querySelectorAll('.section')[s],move=section?.querySelectorAll('.move')[k];
  return (key && move?.querySelector(`.row[data-key="${key}"]`))??move??section;
}
// What the compiler said of the dance: why it cannot be danced, what it still lacks, or a note
// on its calls. What has no place of its own is said at the foot of the editor.
/** @param {Said} said */
function say({text='',at=[],wrong=false,note=false}={}){
  const line=$('editor-error');
  if(!line)return;
  for(const old of editor.querySelectorAll('.problem:not(.lasting)')){
    old.parentElement.classList.remove('wrong');
    old.remove();
  }
  const place=text && !note?placeOf(at):null;
  // A move already marked as foreign to the formation needs no second reason.
  if(place?.closest('details'))place.closest('details').open=true;
  if(place && !place.querySelector(':scope>.lasting'))complain(place,text);
  line.textContent=place?'':text;
  line.className=wrong?'wrong':note?'note':'';
  pointOut();
}
// A problem out of sight has a button at the foot of the editor that goes to it.
function pointOut(){
  const line=$('editor-error'),problem=editor.querySelector('.problem');
  if(!line || (line.textContent && !line.querySelector('button')))return;
  const view=editor.getBoundingClientRect(),box=problem?.getBoundingClientRect();
  const away=box && (box.bottom<view.top+48 || box.top>view.bottom-8);
  if(Boolean(away)===Boolean(line.querySelector('button')))return;
  line.replaceChildren(...(away?[make('button',{className:'plain',textContent:'Show what needs a change',
    onclick:()=>problem.scrollIntoView({block:'center'})})]:[]));
}
// The length of each section and move, added up from the dance as it stands.
function showLengths(){
  const {document:dance,allowed}=editing;
  const sections=editor.querySelectorAll('.section>header small'),lines=editor.querySelectorAll('.move .length');
  let count=0,at=0;
  dance.sections.forEach(({sequence},s)=>{
    const start=count;
    for(const step of sequence){
      const began=count,own=changesOf(step).counts;
      for(const counts of own===undefined?allowed.figures[figureOf(step)]?.lengths??[]:[own]){
        // What fills a phrase is what the round has left of it.
        count+=amountOf(counts)??(counts.fill-count%counts.fill)%counts.fill;
      }
      lines[at++].textContent=String(count-began);
    }
    sections[s].textContent=`${count-start} counts`;
  });
  editing.round=count;
  editor.querySelector('.tune').tell();
}
// The count at which the move being worked on begins in the first round.
// While the dance plays, the move being danced has a mark at the edge of its line. Nothing else
// about the list changes, so it can be worked on meanwhile.
function markDanced(danced){
  if(!editing)return;
  editing.danced=danced;
  const moves=editor.querySelectorAll('.move'),same=editing.good && editing.shown===moves.length;
  moves.forEach((move,k)=>move.classList.toggle('danced',same && k===danced));
}
function countOfMove(){
  const {good,at}=editing;
  return good?.events.find(({round,move})=>round===1 && move===at)?.start??null;
}
function showMove(){
  const count=countOfMove();
  if(count!==null)frame.contentWindow.dancescore?.seek(count);
}
async function written(){
  const {document:dance,head}=editing;
  return (await ask({edit:{do:'write',document:dance,head}})).text;
}
async function preview(){
  const id=++previewing,was=editing,count=was.document.sections.reduce((sum,{sequence})=>sum+sequence.length,0);
  const text=await written(),files={...was.files,[was.name]:text};
  const result=await ask({edit:{do:'preview',files}},()=>id!==previewing);
  if(id!==previewing || editing!==was)return;
  // A dance that cannot be danced says why, and the player stops at the last one that could.
  // One that only fails to end where it must is shown anyway, as a single round.
  // It is shown at the move it is about, so it needs only the reason, and the round if not the first.
  const reason=readable(result.plain??result.error??result.unfinished??'');
  const said=result.round>1?message('editor.in-round',{round:result.round,reason}):reason;
  was.said={text:said||(result.warnings??[]).map(readable).join('\n'),at:said?result.at:[],wrong:Boolean(result.error),note:!said};
  say(was.said);
  tellKept();
  if(result.error)return frame.contentWindow.dancescore?.outdate();
  if(was.said.at?.[0]==='end')offerWays(id);
  const held=frame.hidden?null:frame.contentWindow.dancescore?.time;
  was.good=result.dance;
  await display(result,was.name,async()=>files);
  if(id!==previewing)return;
  was.shown=count;
  const from=countOfMove()??held;
  if(from!=null)frame.contentWindow.dancescore?.seek(Math.max(0,Math.floor(from)));
}
// Whether what has been written is in a file yet.
function tellKept(){
  const {copy,dirty,saved,past,future}=editing;
  for(const [id,steps] of /** @type {const} */([['undo',past],['redo',future]]))if($(id))$(id).disabled=!steps.length;
  const kept=editing.said.at?.length?message('editor.saved-unfinished',{name:saved}):message('editor.saved',{name:saved});
  $('kept')?.replaceChildren(!dirty && saved?kept:!dirty && copy?message('editor.unchanged'):message('editor.not-saved'));
}
// Where there is no room for both, the list and the dance take turns on the screen.
function watch(on){
  editor.classList.toggle('watching',on);
  const button=editor.querySelector('.switch');
  if(button)button.textContent=on?'Moves':'Preview';
  // The move gone to in the player is there to be worked on.
  if(!on)editor.querySelector('.move.at')?.scrollIntoView({block:'nearest'});
  if(!on && button?.offsetParent)frame.contentDocument?.querySelector('#play[aria-label="Pause"]')?.click();
}
// A copy of a dance, from its files, opens in the editor. The original is not touched.
async function startEditing(files,name,copy=false){
  // What closing the editor goes back to: the dance as it was, until a file is saved.
  const before=copy?{dance:frame.dance,name:$('name').textContent,...opened}:null;
  startCompiler();
  $('notice').textContent='';
  // The editor's place shows at once that it is on its way: the compiler can take a while to start.
  editButton.hidden=true;
  editor.hidden=false;
  editor.replaceChildren(make('div',{className:'starting'},loading.querySelector('.emblem').cloneNode(true),
    make('p',{role:'status',textContent:message('editor.opening')})));
  const read=await ask({edit:{do:'read',files,name}}).catch(()=>/** @type {Answer} */({error:message('editor.failed')}));
  if(read.error){
    editor.hidden=true;
    editor.replaceChildren();
    editButton.hidden=!opened;
    return void($('notice').textContent=read.error);
  }
  const dance=read.document,known=await tunes().catch(()=>({}));
  // A dance written as one run of figures is edited as one section.
  if(!dance.sections){
    dance.sections=[{label:'A',sequence:dance.sequence}];
    delete dance.sequence;
  }
  editing={document:dance,tunes:known,head:read.head,allowed:read.allowed,files,name,copy,before,saved:null,at:null,dirty:false,past:[],future:[],written:JSON.stringify(dance),good:null,said:{},settings:name==='new-dance.dance.yaml'};
  if(copy)linkEditing(true);
  offerEditing();
  editor.hidden=false;
  drawEditor();
  focusList();
  await preview();
}
// Whether what is being edited can be left: it is in a file, is saved to one now, or is given up.
const leaving=/** @type {HTMLDialogElement} */($('leave'));
async function mayLeave(){
  if(!editing?.dirty)return true;
  if(leaving.open)return false;
  $('leave-title').textContent=message('editor.leave',{title:editing.document.title||'this dance'});
  leaving.returnValue='stay';
  leaving.showModal();
  // Word that it closed comes a little late, when it can already be open and asking again.
  await new Promise(resolve=>{leaving.onclose=()=>{if(!leaving.open)resolve();};});
  if(leaving.returnValue==='save')await saveDance();
  return leaving.returnValue==='discard' || !editing?.dirty;
}
// The keys in the dialog are its own, and not the editor's or the player's.
leaving.onkeydown=event=>event.stopPropagation();
// Back cannot be stopped, so a dance with changes has an entry of its own in the history to go
// back from, where there is still time to ask.
let backHeld=false;
function holdBack(){
  if(backHeld)return;
  history.pushState(null,'',location.href);
  backHeld=true;
}
/** Take a step back from that entry, if that is what it was: on past it, once the dance may be left. */
function wentBack(){
  if(!backHeld)return false;
  backHeld=false;
  if(!editing?.dirty)history.back();
  else{
    holdBack();
    mayLeave().then(may=>{
      if(!may)return;
      backHeld=false;
      const {before}=editing;
      putAway();
      // A new dance was begun on the library's own page, and goes back there by itself.
      if(before)history.go(-2);
    });
  }
  return true;
}
function stopEditing(){
  clearTimeout(previewSoon);
  previewing++;
  choosing++;
  editing=null;
  linkEditing(false);
  editor.classList.remove('watching');
  editor.hidden=true;
  editor.replaceChildren();
  offerEditing();
}
// Closing shows what was last saved or, with nothing saved, the dance that was copied. A new
// dance never saved leaves nothing to show but the library.
async function closeEditor(){
  if(await mayLeave())await putAway();
}
async function putAway(){
  const {before,dirty}=editing;
  stopEditing();
  if(!before)toLibrary();
  else if(dirty)await display({dance:before.dance,warnings:[]},before.name,before.files,before.file);
}
async function saveDance(){
  const was=editing,text=await written(),slug=slugOf(was.document.title)+'.dance.yaml';
  let name=slug;
  try{
    if(window.showSaveFilePicker){
      const handle=await showSaveFilePicker({suggestedName:name});
      const writable=await handle.createWritable();
      await writable.write(text);
      await writable.close();
      name=handle.name;
    }else{
      const url=URL.createObjectURL(new File([text],name,{type:'application/yaml'}));
      make('a',{href:url,download:name}).click();
      setTimeout(()=>URL.revokeObjectURL(url),60000);
    }
    was.dirty=false;
    was.saved=name;
    const files={...was.files,[was.name]:text};
    was.before={dance:was.good,name,files:async()=>files,file:was.name};
    if(editing===was)tellKept();
  }catch(error){
    if(error.name!=='AbortError')say({text:message('editor.save-failed'),wrong:true});
  }
}
async function editCopy(){
  const {files,file}=opened;
  await startEditing({...await files()},file,true);
}
editButton.onclick=editCopy;
editButton.setAttribute('aria-keyshortcuts','E');
$('new').onclick=async()=>{
  const id=++generation;
  startLoading();
  $('loading-name').textContent='New dance';
  try{
    await startEditing({'new-dance.dance.yaml':STARTER},'new-dance.dance.yaml');
  }finally{
    if(id===generation)stopLoading();
  }
  if(editing)focusList();
};
// Closing the tab, reloading and going to another address are the browser's to ask about.
addEventListener('beforeunload',event=>{if(editing?.dirty)event.preventDefault();});
