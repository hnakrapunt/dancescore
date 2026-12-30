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
  if(typeof shown==='string' && how.formula && !how.choices?.includes(shown)){
    // A formula of the set's size stays a formula. The compiler says whether it holds.
    const input=make('input',{value:shown,spellcheck:false,title:'A number, or a formula of couples'});
    input.onchange=()=>{
      const text=input.value.trim(),number=Number(text);
      if(!text)input.value=shown;
      else put(text!=='' && !Number.isNaN(number)?number:text);
    };
    return input;
  }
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
    let number=Number(input.value);
    if(input.value===''||Number.isNaN(number))return void(input.value=shown??'');
    if(how.step)number=Math.round(number/how.step)*how.step;
    if(how.least!=null)number=Math.max(how.least,number);
    if(how.most!=null)number=Math.min(how.most,number);
    input.value=number;
    put(number);
  };
  return input;
}
// A choice among the values allowed: the one chosen, and on focus the list of them all, which
// typing narrows. Nothing but a value from the list can be chosen.
function chooser(choices,shown,pick,picture){
  const input=make('input',{value:words(shown??''),spellcheck:false,autocomplete:'off'});
  const list=make('ul',{hidden:true});
  const box=make('span',{className:'chooser'},input,list);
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
// A move or a section is put in a new place by dragging its grip, or with the arrow keys on it.
// `to` is the place it goes before, in the order as it stands.
function place(kind,from,to){
  const {sections}=editing.document;
  if(kind==='section'){
    if(to.s===from.s || to.s===from.s+1)return false;
    sections.splice(to.s-(to.s>from.s),0,...sections.splice(from.s,1));
    changed({rebuild:true});
    return {s:to.s-(to.s>from.s)};
  }
  const source=sections[from.s],target=sections[to.s],same=from.s===to.s;
  // A section keeps at least one move.
  if(same?(to.k===from.k || to.k===from.k+1):source.sequence.length===1)return false;
  const k=to.k-(same && to.k>from.k);
  target.sequence.splice(k,0,...source.sequence.splice(from.k,1));
  // Neither section is the length it was said to be.
  delete source.counts;
  delete target.counts;
  const at=sections.slice(0,to.s).reduce((sum,section)=>sum+section.sequence.length,0)+k;
  changed({rebuild:true,at});
  return {s:to.s,k};
}
function grip(kind,from){
  const handle=make('button',{className:'grip',textContent:'⠿',title:'Drag to reorder'});
  handle.setAttribute('aria-label',`Reorder ${kind}: drag, or use the up and down arrows`);
  const all=()=>[...editor.querySelectorAll('.'+kind)];
  // After a move by keyboard the grip keeps the focus, to move again.
  const settle=put=>put && all().find(({where})=>where.s===put.s && where.k===put.k)?.querySelector('.grip').focus();
  handle.onkeydown=({key})=>{
    if(key!=='ArrowUp' && key!=='ArrowDown')return;
    const {sections}=editing.document,up=key==='ArrowUp',{s,k}=from;
    if(kind==='section')return settle(place(kind,from,{s:up?Math.max(0,s-1):Math.min(sections.length,s+2)}));
    const last=sections[s].sequence.length-1;
    const to=up?(k?{s,k:k-1}:s?{s:s-1,k:sections[s-1].sequence.length}:null)
      :(k<last?{s,k:k+2}:s<sections.length-1?{s:s+1,k:0}:null);
    if(to)settle(place(kind,from,to));
  };
  handle.onpointerdown=event=>{
    if(event.button)return;
    event.preventDefault();
    handle.setPointerCapture(event.pointerId);
    const item=handle.closest('.'+kind),line=make('div',{className:'drop'});
    let to=null;
    item.classList.add('dragging');
    handle.onpointermove=({clientY})=>{
      // The gaps a thing can go into: before each one, and after the last of each list.
      const items=all().filter(other=>other!==line);
      const gaps=items.flatMap(other=>{
        const box=other.getBoundingClientRect(),{s,k}=other.where;
        const ends=kind==='section'?s===items.length-1:k===editing.document.sections[s].sequence.length-1;
        return [{other,y:box.top,to:other.where},
          ...(ends?[{other,after:true,y:box.bottom,to:kind==='section'?{s:s+1}:{s,k:k+1}}]:[])];
      });
      const near=gaps.reduce((best,gap)=>Math.abs(gap.y-clientY)<Math.abs(best.y-clientY)?gap:best);
      near.other[near.after?'after':'before'](line);
      to=near.to;
      // Near the editor's top or bottom edge, the list scrolls under the pointer.
      const view=editor.getBoundingClientRect();
      if(clientY<view.top+48)editor.scrollTop-=14;
      else if(clientY>view.bottom-48)editor.scrollTop+=14;
    };
    handle.onpointerup=handle.onpointercancel=({type})=>{
      handle.onpointermove=handle.onpointerup=handle.onpointercancel=null;
      item.classList.remove('dragging');
      line.remove();
      if(type==='pointerup' && to)place(kind,from,to);
    };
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
  (field.matches('input,select')?field:field.querySelector('input')).setAttribute('aria-label',label);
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
  else editing.document[key]=value;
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
    const label=make('input',{value:section.label,'aria-label':'Section name'});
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
      const move=make('div',{className:'move'+(at===editing.at?' at':'')},make('div',{},grip('move',{s,k}),iconOf(figure),pick,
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
  editor.replaceChildren(top,...general,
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
