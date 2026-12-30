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
  if(how.choices){
    const select=make('select');
    const all=how.choices.includes(shown)||shown===undefined||shown===null?how.choices:[shown,...how.choices];
    for(const choice of all)select.append(make('option',{value:JSON.stringify(choice),textContent:words(choice),selected:choice===shown}));
    select.onchange=()=>put(JSON.parse(select.value));
    return select;
  }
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
const row=(label,field)=>make('label',{},make('span',{textContent:label}),field);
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
  const general=[
    row('Title',control(fields.title,dance.title,value=>{if(value)dance.title=value;changed();})),
    row('Formation',control(fields.formation,dance.formation,value=>{
      setField('formation',value);
      // A formation of one size has no size to choose.
      if(allowed.formations[formationOf()].couples)delete dance.couples;
      changed({rebuild:true});
    })),
    row(formation.units==='threes'?'Lines of three':'Couples',formation.couples
      ?make('input',{value:formation.couples,disabled:true})
      :control({...fields.couples,default:4,least:Math.max(fields.couples.least,formation.fewest)},dance.couples,
        value=>{setField('couples',value);changed();})),
    row('Rounds',control(fields.repeats,dance.repeats,value=>{setField('repeats',value);changed();})),
    row('Tempo',control(fields.tempo,dance.tempo,value=>{setField('tempo',value);changed();})),
    row('Counts per bar',control(fields['counts-per-bar'],dance['counts-per-bar'],value=>{setField('counts-per-bar',value);changed();})),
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
    const moved=(list,from,to)=>list.splice(to,0,...list.splice(from,1));
    const head=make('header',{},label,make('small',{}),
      make('button',{className:'icon',textContent:'↑',title:'Move section up',disabled:!s,onclick:()=>{moved(dance.sections,s,s-1);changed({rebuild:true});}}),
      make('button',{className:'icon',textContent:'↓',title:'Move section down',disabled:s===dance.sections.length-1,onclick:()=>{moved(dance.sections,s,s+1);changed({rebuild:true});}}),
      make('button',{className:'icon',textContent:'×',title:'Remove section',disabled:dance.sections.length===1,onclick:()=>{dance.sections.splice(s,1);changed({rebuild:true});}}));
    const moves=steps.map((step,k)=>{
      const at=index++,figure=figureOf(step),changes=changesOf(step),known=allowed.figures[figure];
      const pick=control({choices:names,default:null},figure,value=>{
        // A different figure starts from its own defaults.
        steps[k]=value;
        edited({rebuild:true,at});
      });
      pick.setAttribute('aria-label','Move');
      pick.title=known?.description??'';
      const move=make('div',{className:'move'+(at===editing.at?' at':'')},make('div',{},pick,
        make('button',{className:'icon',textContent:'↑',title:'Move up',disabled:!k,onclick:()=>{moved(steps,k,k-1);edited({rebuild:true,at:at-1});}}),
        make('button',{className:'icon',textContent:'↓',title:'Move down',disabled:k===steps.length-1,onclick:()=>{moved(steps,k,k+1);edited({rebuild:true,at:at+1});}}),
        make('button',{className:'icon',textContent:'×',title:'Remove move',disabled:steps.length===1,onclick:()=>{steps.splice(k,1);edited({rebuild:true});}})));
      for(const [key,how] of Object.entries(known?.parameters??{})){
        // Nothing to choose where only one value is allowed.
        if(how.choices?.length===1)continue;
        move.append(row(words(key),control(how,changes[key],value=>{
          const next={...changesOf(steps[k])};
          if(value===undefined)delete next[key];
          else next[key]=value;
          steps[k]=stepOf(figure,next);
          edited({at});
        })));
      }
      // Working on a move shows it in the player.
      move.addEventListener('focusin',()=>{
        if(editing.at===at)return;
        editing.at=at;
        editor.querySelector('.move.at')?.classList.remove('at');
        move.classList.add('at');
        showMove();
      });
      return move;
    });
    const add=make('button',{className:'plain',textContent:'Add move',onclick:()=>{
      steps.push(names.includes('wait')?'wait':names[0]);
      edited({rebuild:true,at:index});
    }});
    return make('div',{className:'section'},head,...moves,make('div',{className:'add'},add));
  });
  const addSection=make('button',{className:'plain',textContent:'Add section',onclick:()=>{
    dance.sections.push({label:'New section',sequence:[names.includes('wait')?'wait':names[0]]});
    changed({rebuild:true});
  }});
  const said=$('editor-error')?.textContent??'';
  top.append(make('p',{id:'editor-error',role:'status',textContent:said}));
  editor.replaceChildren(top,...general,
    make('h2',{textContent:'Sections'}),...sections,make('div',{className:'add'},addSection));
  editor.scrollTop=scroll;
  showLengths();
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
  const error=$('editor-error');
  // A dance that cannot be danced says why, and the player keeps the last one that could.
  // One that only fails to end where it must is shown anyway, as a single round.
  // The compiler names the file and line, which an editor has no use for.
  const said=(result.error??result.unfinished??'').replace(/^\S+?:\d+:\d+: /,'');
  if(error)error.textContent=said;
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
  const read=await ask({edit:{do:'read',files,name}});
  if(read.error)return void($('notice').textContent=read.error);
  const dance=read.document;
  // A dance written as one run of figures is edited as one section.
  if(!dance.sections){
    dance.sections=[{label:'A',sequence:dance.sequence}];
    delete dance.sequence;
  }
  editing={document:dance,head:read.head,allowed:read.allowed,files,name,at:null,dirty:false,good:null};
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
      const handle=await showSaveFilePicker({suggestedName:name,
        types:[{description:'Dance spec',accept:{'application/yaml':['.yaml']}}]});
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
    if(error.name!=='AbortError')$('editor-error').textContent='Could not save the dance.';
  }
}
editButton.onclick=async()=>{
  const {files,file}=opened;
  startEditing({...await files()},file);
};
$('new').onclick=async()=>{
  const id=++generation;
  startLoading();
  try{
    await startEditing({'new-dance.dance.yaml':STARTER},'new-dance.dance.yaml');
  }finally{
    if(id===generation)stopLoading();
  }
};
addEventListener('beforeunload',event=>{if(editing?.dirty)event.preventDefault();});
