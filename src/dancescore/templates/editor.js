// The editor: a dance is changed as data, through controls that offer only what its libraries
// allow, and every change is compiled and shown in the player beside it.
let editing=null,previewing=0,previewSoon;
const editor=$('editor');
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
function make(tag,props={},...children){
  const node=Object.assign(document.createElement(tag),props);
  node.append(...children);
  return node;
}
// A figure in a sequence is its name alone, or its name with the parameters it changes.
const figureOf=step=>typeof step==='string'?step:Object.keys(step)[0];
const changesOf=step=>typeof step==='string'?{}:step[figureOf(step)]??{};
const stepOf=(figure,changes)=>Object.keys(changes).length?{[figure]:changes}:figure;
// One control for one value. Unset, it shows the default, and set back to the default it is
// unset again, so the dance says only what it changes.
function control(how,value,set){
  const shown=value??how.default;
  const put=next=>set(next===how.default?undefined:next);
  if(how.formula)return expression(how,shown,put);
  if(how.choices)return chooser(how.choices,shown,put);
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
    input.value=nearest(how,Number(input.value));
    put(Number(input.value));
  };
  return input;
}
function nearest(how,number){
  if(how.step)number=Math.round(number/how.step)*how.step;
  return Math.min(how.most??Infinity,Math.max(how.least??-Infinity,number));
}
// How many are in the set, which a formula calls `couples`.
const setSize=()=>editing.allowed.formations[formationOf()].couples??editing.document.couples??4;
// A number, or a formula of the set's size. As it is written its parts are colored, names are
// suggested, and the compiler says what it comes to. One that does not hold is not used.
function expression(how,shown,put){
  const known=editing.allowed.formula;
  const input=make('input',{value:shown??'',spellcheck:false,autocomplete:'off'});
  const paint=make('code'),list=make('ul'),verdict=make('p');
  const panel=make('div',{className:'panel',hidden:true},list,verdict);
  const box=make('span',{className:'chooser expression'},paint,input,panel);
  paint.setAttribute('aria-hidden','true');
  input.setAttribute('role','combobox');
  input.setAttribute('aria-autocomplete','list');
  input.setAttribute('aria-expanded','false');
  list.setAttribute('role','listbox');
  verdict.setAttribute('role','status');
  let held=String(shown??''),found=[],at=-1,judged={},asked=0;
  const isNumber=text=>text!=='' && !Number.isNaN(Number(text));
  const color=()=>{
    const parts=input.value.match(/[A-Za-z_]\w*|\d*\.?\d+|\s+|./g)??[];
    paint.replaceChildren(...parts.map((part,k)=>{
      const call=parts.slice(k+1).find(next=>next.trim())==='(';
      const kind=/^\d|^\./.test(part)?'number':/^\w/.test(part)?(known[part+(call?'(':'')]?(call?'call':'name'):'other'):'sign';
      return make('span',{className:kind,textContent:part});
    }));
    paint.scrollLeft=input.scrollLeft;
  };
  // The word being written, and whether a value could go where the caret is.
  const word=()=>input.value.slice(0,input.selectionStart).match(/[A-Za-z_]\w*$/)?.[0]??'';
  const open=()=>input.selectionStart!==input.selectionEnd || /(^|[-+*/%(,])\s*$/.test(input.value.slice(0,input.selectionStart));
  const mark=()=>[...list.children].forEach((item,k)=>{
    item.classList.toggle('at',k===at);
    item.setAttribute('aria-selected',String(k===at));
  });
  const suggest=()=>{
    const begun=word();
    found=Object.keys(known).filter(name=>begun?name.startsWith(begun) && name!==begun:name==='couples' && open());
    list.replaceChildren(...found.map(name=>{
      const item=make('li',{},make('b',{textContent:name.replace('(','(…)')}),
        make('small',{textContent:name==='couples'?`${known[name]}, now ${setSize()}`:known[name]}));
      item.setAttribute('role','option');
      item.onpointerdown=event=>{event.preventDefault();take(name);};
      return item;
    }));
    at=begun && found.length?0:-1;
    mark();
    panel.hidden=false;
    input.setAttribute('aria-expanded',String(found.length>0));
  };
  const take=name=>{
    const from=input.selectionStart===input.selectionEnd?input.selectionStart-word().length:input.selectionStart;
    input.setRangeText(name,from,input.selectionEnd,'end');
    input.focus();
    input.oninput();
  };
  const tell=()=>{
    const {error,value}=judged;
    verdict.className=error?'wrong':'';
    verdict.textContent=error??(value===undefined?'Working it out…'
      :value===0?`Comes to 0 with ${setSize()} in the set, which leaves this move out`
      :`Comes to ${value} with ${setSize()} in the set`);
  };
  async function judge(){
    const text=input.value.trim(),id=++asked;
    if(judged.text===text && judged.size===setSize() && !judged.waiting)return judged;
    judged={text,size:setSize(),waiting:true};
    if(isNumber(text) || !text){
      judged={text,size:setSize(),value:Number(text)};
      verdict.className='';
      const range=`from ${how.least} to ${how.most}, or a formula of couples`;
      verdict.textContent=`A number ${range}`;
      return judged;
    }
    tell();
    const said=await ask({edit:{do:'work-out',text,couples:setSize(),how}});
    const mine={text,size:setSize(),...said};
    if(id===asked){judged=mine;tell();}
    return mine;
  }
  async function commit(){
    const text=input.value.trim();
    if(text===held)return void(input.value=held);
    if(!text || isNumber(text)){
      const value=text?nearest(how,Number(text)):null;
      if(value!==null)held=String(value);
      input.value=held;
      box.classList.remove('wrong');
      color();
      if(value!==null)put(value);
      return;
    }
    const said=judged.text===text && !judged.waiting?judged:await judge();
    if(input.value.trim()!==text || !input.isConnected)return;
    box.classList.toggle('wrong',Boolean(said.error));
    input.setAttribute('aria-invalid',String(Boolean(said.error)));
    if(said.error)return say({text:`${text}: ${said.error}. Until it holds, ${held} is used.`,wrong:true});
    held=text;
    put(text);
  }
  input.oninput=()=>{color();suggest();judge();};
  input.onscroll=()=>{paint.scrollLeft=input.scrollLeft;};
  input.onfocus=()=>{input.select();suggest();judge();};
  input.onclick=suggest;
  input.onkeyup=({key})=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(key))suggest();};
  input.onblur=()=>{panel.hidden=true;input.setAttribute('aria-expanded','false');commit();};
  input.onkeydown=event=>{
    const {key}=event,way=key==='ArrowDown'?1:key==='ArrowUp'?-1:0;
    if(way && isNumber(input.value.trim())){
      // The arrows step a plain number, as in any number field.
      event.preventDefault();
      input.value=nearest(how,Number(input.value)+way*(how.step??1));
      input.oninput();
      commit();
    }else if(way && found.length && !panel.hidden){
      event.preventDefault();
      at=Math.min(found.length-1,Math.max(0,at+way));
      mark();
    }else if((key==='Enter'||key==='Tab') && at>=0 && !panel.hidden){
      event.preventDefault();
      take(found[at]);
    }else if(key==='Enter')commit();
    else if(key==='Escape' && !panel.hidden){
      event.preventDefault();
      panel.hidden=true;
    }
  };
  color();
  return box;
}
// A choice among the values allowed: the one chosen, and on focus the list of them all, which
// typing narrows. Nothing but a value from the list can be chosen.
function chooser(choices,shown,pick,picture){
  const input=make('input',{value:words(shown??''),spellcheck:false,autocomplete:'off'});
  const list=make('ul',{hidden:true});
  // The picture lies inside the field, so pressing it opens the list as the words do.
  const box=make('span',{className:'chooser'},...(picture?[picture(shown)]:[]),input,list);
  input.setAttribute('role','combobox');
  input.setAttribute('aria-autocomplete','list');
  input.setAttribute('aria-expanded','false');
  list.setAttribute('role','listbox');
  let found=[],at=-1;
  const mark=()=>[...list.children].forEach((item,k)=>{
    item.classList.toggle('at',k===at);
    if(k===at)item.scrollIntoView({block:'nearest'});
  });
  // The nearest matches come first: the very words, then names that begin with them.
  const rank=(name,text)=>name===text?0:name.startsWith(text)?1:2;
  const open=text=>{
    const terms=text.toLowerCase().split(/\s+/).filter(Boolean);
    found=choices.filter(choice=>terms.every(term=>words(choice).toLowerCase().includes(term)));
    if(terms.length)found.sort((a,b)=>rank(words(a).toLowerCase(),terms.join(' '))-rank(words(b).toLowerCase(),terms.join(' ')));
    list.replaceChildren(...found.map(choice=>{
      const item=make('li',{},...(picture?[picture(choice)]:[]),words(choice));
      item.setAttribute('role','option');
      item.setAttribute('aria-selected',String(choice===shown));
      // The press chooses before the field can lose its focus.
      item.onpointerdown=event=>{event.preventDefault();choose(choice);};
      return item;
    }));
    if(!found.length)list.append(make('li',{className:'none',textContent:'Nothing by that name'}));
    at=terms.length?0:found.indexOf(shown);
    list.hidden=false;
    input.setAttribute('aria-expanded','true');
    mark();
    list.scrollIntoView({block:'nearest'});
  };
  const close=()=>{
    list.hidden=true;
    input.setAttribute('aria-expanded','false');
    input.value=words(shown??'');
  };
  const choose=choice=>{
    const changed=choice!==shown;
    shown=choice;
    close();
    if(changed)pick(choice);
  };
  input.onfocus=()=>{input.select();open('');};
  input.onpointerup=()=>{if(list.hidden)open('');};
  input.oninput=()=>open(input.value);
  input.onblur=close;
  input.onkeydown=event=>{
    const {key}=event;
    if(key==='ArrowDown'||key==='ArrowUp'){
      event.preventDefault();
      if(list.hidden)return open('');
      at=Math.min(found.length-1,Math.max(0,at+(key==='ArrowDown'?1:-1)));
      mark();
    }else if(key==='Enter'&&!list.hidden){
      event.preventDefault();
      if(found[at]!==undefined)choose(found[at]);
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
  const at=sections.slice(0,to.s).reduce((sum,section)=>sum+section.sequence.length,0)+to.k;
  changed({rebuild:true,at});
  return to;
}
// A grip lifts its move or section to follow the pointer. One gap, the size of what was lifted,
// shows where it will land, and is its own place until it has passed a neighbor.
function lift(kind,from,handle,event){
  document.activeElement?.blur(); // What was being typed is taken before anything moves.
  const item=handle.closest('.'+kind),grabbed=event.clientY-item.getBoundingClientRect().top;
  // Whole sections are sorted by their headings alone, which are quicker to pass.
  if(kind==='section')editor.classList.add('sorting');
  const {left,width,height}=item.getBoundingClientRect(),{margin}=getComputedStyle(item);
  const gap=make('div',{className:'gap'}),room=make('div');
  Object.assign(gap.style,{height:height+'px',margin});
  item.before(gap);
  item.classList.add('lifted');
  Object.assign(item.style,{left:left+'px',width:width+'px'});
  // Folding the sections moves them, so the gap is brought back under the pointer.
  const astray=gap.getBoundingClientRect().top-(event.clientY-grabbed);
  if(Math.abs(astray)>1){
    room.style.height=editor.clientHeight+'px';
    editor.append(room);
    editor.scrollTop+=astray;
    const short=event.clientY-grabbed-gap.getBoundingClientRect().top;
    if(short>1)editor.style.paddingTop=parseFloat(getComputedStyle(editor).paddingTop)+short+'px';
  }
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
    editor.classList.remove('sorting');
    for(const name of ['left','width','top'])item.style[name]='';
    editor.style.paddingTop='';
    room.remove();
    if(keep)place(kind,from,to);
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
function grip(kind,from){
  const handle=make('button',{className:'grip',textContent:'⠿',title:'Drag to reorder'});
  handle.setAttribute('aria-label',`Reorder ${kind}: drag, or use the up and down arrows`);
  handle.onkeydown=event=>{
    const {key}=event;
    if(key!=='ArrowUp' && key!=='ArrowDown')return;
    event.preventDefault();
    const {sections}=editing.document,up=key==='ArrowUp',{s,k}=from;
    const next=s+(up?-1:1),within=k+(up?-1:1);
    const to=kind==='move' && sections[s].sequence[within]?{s,k:within}
      :!sections[next]?null
      :kind==='section'?{s:next}
      :{s:next,k:up?sections[next].sequence.length:0};
    // The grip keeps the focus, to move again.
    if(to && place(kind,from,to))[...editor.querySelectorAll('.'+kind)]
      .find(({where})=>where.s===to.s && where.k===to.k)?.querySelector('.grip').focus();
  };
  handle.onpointerdown=event=>{
    if(event.button)return;
    event.preventDefault();
    lift(kind,from,handle,event);
  };
  return handle;
}
// A named control for a value that has a default, which a changed value can be set back to.
function setting(label,how,value,set){
  const reset=make('button',{className:'icon reset',textContent:'↺',title:`Reset to ${words(how.default)}`});
  reset.setAttribute('aria-label',`Reset ${label} to ${words(how.default)}`);
  // The button keeps its place when there is nothing to reset, so nothing moves.
  const show=now=>{reset.style.visibility=now===undefined || now===how.default?'hidden':'visible';};
  const line=row(label,control(how,value,next=>{show(next);set(next);}));
  reset.onclick=()=>{
    set(undefined);
    drawEditor();
  };
  show(value);
  line.append(reset);
  return line;
}
// The library's icon for a figure, drawn as a line.
function iconOf(figure){
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  const path=document.createElementNS(svg.namespaceURI,'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  svg.classList.add('move-icon');
  path.setAttribute('d',editing.allowed.figures[figure]?.icon??'');
  svg.append(path);
  return svg;
}
// A named control. The name is the control's own, so a list of choices is no part of it.
function row(label,field){
  (field.matches('input,textarea')?field:field.querySelector('input')).setAttribute('aria-label',label);
  return make('div',{className:'row'},make('span',{textContent:label,ariaHidden:'true'}),field);
}
// The figures a formation can dance, by name.
function figuresFor(formation){
  return Object.entries(editing.allowed.figures)
    .filter(([,{formations}])=>!formations || formations.includes(formation))
    .map(([name])=>name).sort();
}
const formationOf=()=>editing.document.formation??editing.allowed.fields.formation.default;
function changed({rebuild=false,at}={}){
  editing.dirty=true;
  if(at!==undefined)editing.at=at;
  if(rebuild)drawEditor();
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
// What is written about the dance: free text, any of it left out when empty.
function about(){
  const names={url:'Link'},{document:dance,allowed}=editing;
  const rows=Object.entries(allowed.source).map(([key,kind])=>{
    const long=kind==='list' || key==='notes',held=dance.source?.[key];
    const field=make(long?'textarea':'input',{value:kind==='list'?(held??[]).join('\n'):held??''});
    if(long)field.rows=2;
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
  const section=make('details',{className:'about',open:Boolean(editing.about)},make('summary',{textContent:'About the dance'}),...rows);
  section.ontoggle=()=>{editing.about=section.open;};
  return section;
}
function drawEditor(){
  const {document:dance,allowed}=editing,formation=allowed.formations[formationOf()];
  const scroll=editor.scrollTop;
  const save=make('button',{textContent:'Save',onclick:saveDance});
  const done=make('button',{className:'plain',textContent:'Done',onclick:stopEditing});
  const top=make('div',{className:'bar'},make('b',{textContent:'Editing'}),save,done);
  const fields=allowed.fields;
  const size=formation.units==='threes'?'Lines of three':'Couples';
  const general=[
    row('Title',control(fields.title,dance.title,value=>{if(value)dance.title=value;changed();})),
    setting('Formation',fields.formation,dance.formation,value=>{
      setField('formation',value);
      // A formation of one size has no size to choose.
      if(allowed.formations[formationOf()].couples)delete dance.couples;
      changed({rebuild:true});
    }),
    formation.couples
      ?row(size,make('input',{value:formation.couples,disabled:true}))
      :setting(size,{...fields.couples,default:4,least:Math.max(fields.couples.least,formation.fewest)},dance.couples,
        value=>{setField('couples',value);changed();}),
    setting('Rounds',fields.repeats,dance.repeats,value=>{setField('repeats',value);changed();}),
    setting('Tempo',fields.tempo,dance.tempo,value=>{setField('tempo',value);changed();}),
    setting('Counts per bar',fields['counts-per-bar'],dance['counts-per-bar'],value=>{setField('counts-per-bar',value);changed();}),
  ];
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
    const head=make('header',{},grip('section',{s}),label,make('small',{}),
      make('button',{className:'icon',textContent:'×',title:'Remove section',disabled:dance.sections.length===1,onclick:()=>{dance.sections.splice(s,1);changed({rebuild:true});}}));
    const moves=steps.map((step,k)=>{
      const at=index++,figure=figureOf(step),changes=changesOf(step),known=allowed.figures[figure];
      const pick=chooser(names,figure,value=>{
        // A different figure starts from its own defaults.
        steps[k]=value;
        edited({rebuild:true,at});
      },iconOf);
      pick.querySelector('input').setAttribute('aria-label','Move');
      pick.title=known?.description??'';
      const move=make('div',{className:'move'+(at===editing.at?' at':'')},make('div',{},grip('move',{s,k}),pick,
        make('button',{className:'icon',textContent:'×',title:'Remove move',disabled:steps.length===1,onclick:()=>{steps.splice(k,1);edited({rebuild:true});}})));
      for(const [key,how] of Object.entries(known?.parameters??{})){
        // Nothing to choose where only one value is allowed.
        if(how.choices?.length===1)continue;
        move.append(setting(words(key),how,changes[key],value=>{
          const next={...changesOf(steps[k])};
          if(value===undefined)delete next[key];
          else next[key]=value;
          steps[k]=stepOf(figure,next);
          edited({at});
        }));
      }
      // Working on a move shows it in the player.
      move.addEventListener('focusin',()=>{
        if(editing.at===at)return;
        editing.at=at;
        editor.querySelector('.move.at')?.classList.remove('at');
        move.classList.add('at');
        showMove();
      });
      move.where={s,k};
      return move;
    });
    const add=make('button',{className:'plain',textContent:'Add move',onclick:()=>{
      steps.push(names.includes('wait')?'wait':names[0]);
      edited({rebuild:true,at:index});
    }});
    return Object.assign(make('div',{className:'section'},head,...moves,make('div',{className:'add'},add)),{where:{s}});
  });
  const addSection=make('button',{className:'plain',textContent:'Add section',onclick:()=>{
    dance.sections.push({label:'New section',sequence:[names.includes('wait')?'wait':names[0]]});
    changed({rebuild:true});
  }});
  // What the compiler says stays in view at the foot of the editor, and moves nothing.
  const said=make('p',{id:'editor-error',role:'status'});
  editor.replaceChildren(top,...general,about(),
    make('h2',{textContent:'Sections'}),...sections,make('div',{className:'add'},addSection),said);
  say(editing.said);
  editor.scrollTop=scroll;
  showLengths();
}
// What the compiler said of the dance: why it cannot be danced, what it still lacks, or a
// note on its calls. A move it names is marked.
function say({text='',wrong=false,note=false}={}){
  const line=$('editor-error');
  if(!line)return;
  line.textContent=text;
  line.className=wrong?'wrong':note?'note':'';
  editor.querySelector('.move.wrong')?.classList.remove('wrong');
  const [,label,figure]=wrong&&text.match(/^Round \d+, (.+?), ([a-z0-9-]+): /)||[];
  if(!figure)return;
  const section=editing.document.sections.findIndex(section=>section.label===label);
  const move=editing.document.sections[section]?.sequence.findIndex(step=>figureOf(step)===figure);
  editor.querySelectorAll('.section')[section]?.querySelectorAll('.move')[move]?.classList.add('wrong');
}
// Each section's length, as the compiler last worked it out.
function showLengths(){
  const lengths=editing.good?.sections??[];
  editor.querySelectorAll('.section>header small').forEach((small,s)=>{
    small.textContent=lengths[s]?`${lengths[s].counts} counts`:'';
  });
}
// The count at which the move being worked on begins in the first round.
function countOfMove(){
  const {document:dance,allowed,good,at}=editing;
  if(!good || at==null)return null;
  const before=dance.sections.flatMap(section=>section.sequence).slice(0,at)
    .reduce((sum,step)=>sum+(allowed.figures[figureOf(step)]?.moves??1),0);
  return good.events[before]?.start??null;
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
  const id=++previewing,was=editing;
  const text=await written(),files={...was.files,[was.name]:text};
  const result=await ask({edit:{do:'preview',files}});
  if(id!==previewing || editing!==was)return;
  // A dance that cannot be danced says why, and the player keeps the last one that could.
  // One that only fails to end where it must is shown anyway, as a single round.
  // The compiler names the file and line, which an editor has no use for.
  const said=(result.error??result.unfinished??'').replace(/^\S+?:\d+:\d+: /,'');
  was.said={text:said||(result.warnings??[]).join('\n'),wrong:Boolean(result.error),note:!said};
  say(was.said);
  if(result.error)return;
  const held=frame.hidden?null:frame.contentWindow.dancescore?.time;
  was.good=result.dance;
  await display(result,was.name,async()=>files);
  if(id!==previewing)return;
  showLengths();
  const count=countOfMove()??held;
  if(count!=null)frame.contentWindow.dancescore?.seek(Math.max(0,Math.floor(count)));
}
// A copy of a dance, from its files, opens in the editor. The original is not touched.
async function startEditing(files,name){
  startCompiler();
  $('notice').textContent='';
  // The editor's place shows at once that it is on its way: the compiler can take a while to start.
  editButton.hidden=true;
  editor.hidden=false;
  editor.replaceChildren(make('p',{className:'starting',role:'status',textContent:'Opening the editor…'}));
  const read=await ask({edit:{do:'read',files,name}}).catch(()=>({error:'Could not open the editor in this browser.'}));
  if(read.error){
    editor.hidden=true;
    editor.replaceChildren();
    editButton.hidden=!opened;
    return void($('notice').textContent=read.error);
  }
  const dance=read.document;
  // A dance written as one run of figures is edited as one section.
  if(!dance.sections){
    dance.sections=[{label:'A',sequence:dance.sequence}];
    delete dance.sequence;
  }
  editing={document:dance,head:read.head,allowed:read.allowed,files,name,at:null,dirty:false,good:null,said:{}};
  editButton.hidden=true;
  editor.hidden=false;
  drawEditor();
  await preview();
}
function stopEditing(){
  if(editing?.dirty && !confirm('Leave the editor? Changes you have not saved will be lost.'))return false;
  clearTimeout(previewSoon);
  editing=null;
  editor.hidden=true;
  editor.replaceChildren();
  editButton.hidden=!opened;
  return true;
}
async function saveDance(){
  const was=editing,text=await written(),name=slugOf(was.document.title)+'.dance.yaml';
  try{
    if(window.showSaveFilePicker){
      const handle=await showSaveFilePicker({suggestedName:name});
      const writable=await handle.createWritable();
      await writable.write(text);
      await writable.close();
    }else{
      const url=URL.createObjectURL(new File([text],name,{type:'application/yaml'}));
      make('a',{href:url,download:name}).click();
      setTimeout(()=>URL.revokeObjectURL(url),60000);
    }
    was.dirty=false;
  }catch(error){
    if(error.name!=='AbortError')say({text:'Could not save the dance.',wrong:true});
  }
}
editButton.onclick=async()=>{
  const {files,file}=opened;
  startEditing({...await files()},file);
};
$('new').onclick=async()=>{
  const id=++generation;
  startLoading();
  $('loading-name').textContent='New dance';
  try{
    await startEditing({'new-dance.dance.yaml':STARTER},'new-dance.dance.yaml');
  }finally{
    if(id===generation)stopLoading();
  }
};
addEventListener('beforeunload',event=>{if(editing?.dirty)event.preventDefault();});
