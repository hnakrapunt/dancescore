// Every control has a key, and the keys work wherever the focus is: a button that was just
// clicked does not take Space for itself. Where a video player has a key for the same
// thing, it is that key.
// A switch folded into the More sheet still answers its shortcut. For Speed or Save, whose
// choices are laid out in the sheet, the shortcut opens the sheet at them.
const inSheet=key=>key.parentElement===moreMenu&&!key.hidden;
function reach(key){
  if(!key)return false;
  if(!inSheet(key))return key.checkVisibility();
  const choices=key.nextElementSibling;
  if(key.classList.contains('busy')||!choices?.classList.contains('row'))return true;
  if(!moreMenu.matches(':popover-open'))moreMenu.showPopover();
  (choices.querySelector('[aria-checked=true]')??choices.querySelector('button:not([hidden])')).focus();
  return false;
}
const press=id=>()=>reach($(id))&&$(id).click();
const stepSpeed=way=>()=>{
  const speeds=[...$('speed-menu').querySelectorAll('button')];
  speeds[speeds.findIndex(item=>item.getAttribute('aria-checked')==='true')+way]?.click();
};
const tenth=part=>seek(Math.round(roundStart()+cycle*part/10));
const shortcuts=[
  {keys:[' ','k'],shown:'Space or K',does:'Play or pause',run:toggle,on:'play'},
  {keys:['ArrowLeft'],shown:'←',does:'Back one count',run:()=>seek(time-1)},
  {keys:['ArrowRight'],shown:'→',does:'Forward one count',run:()=>seek(time+1)},
  {keys:['ArrowUp','j'],shown:'↑ or J',does:'Previous move',run:()=>turnPage(-1,previousMove),on:'previous'},
  {keys:['ArrowDown','l'],shown:'↓ or L',does:'Next move',run:()=>turnPage(1,nextMove),on:'next'},
  {keys:['Home','0'],shown:'Home or 0',does:'Restart',run:press('restart'),on:'restart'},
  {keys:[...'123456789'],shown:'1 to 9',does:'Jump to tenths of the form',run:key=>tenth(Number(key))},
  {keys:['<'],shown:'<',does:'Slower',run:stepSpeed(-1)},
  {keys:['>'],shown:'>',does:'Faster',run:stepSpeed(1)},
  {keys:['r'],shown:'R',does:'Repeat: loop the dance',run:press('loop'),on:'loop'},
  {keys:['p'],shown:'P',does:'Show or hide paths',run:press('paths'),on:'paths'},
  {keys:['m'],shown:'M',does:'Mute or unmute the music',run:()=>muteMusic(),on:'music'},
  {keys:['b'],shown:'B',does:'Beat: the metronome',run:press('metronome'),on:'metronome'},
  {keys:['c'],shown:'C',does:'Choose a tune',run:press('tune'),on:'tune'},
  {keys:['f'],shown:'F',does:'Focus on the first set',run:press('focus'),on:'focus'},
  {keys:['g'],shown:'G',does:'Save a GIF',run:()=>saveAs('gif'),on:'export'},
  {keys:['v'],shown:'V',does:'Save an MP4 video',run:()=>saveAs('mp4')},
  {keys:['t'],shown:'T',does:'Color theme',run:press('theme'),on:'theme'},
  {keys:['i'],shown:'I',does:'Source and notes',run:press('info'),on:'info'},
  {keys:['/'],shown:'/',does:'Choose a dance',run:press('browse')},
  {keys:['?'],shown:'?',does:'Show these keys',run:press('show-keys'),on:'show-keys'},
];
const keysDialog=$('keys');
// The page that opened the dance can have keys of its own, which are listed before these.
let offered=[];
function listKeys(){
  keysDialog.querySelector('dl').replaceChildren(...[...offered,...shortcuts].flatMap(({shown,does})=>
    [Object.assign(document.createElement('dt'),{textContent:shown}),Object.assign(document.createElement('dd'),{textContent:does})]));
}
listKeys();
$('show-keys').onclick=()=>keysDialog.showModal();
keysDialog.querySelector('button').onclick=()=>keysDialog.close();
for(const {keys,on} of shortcuts)if(on)$(on).setAttribute('aria-keyshortcuts',
  keys.map(key=>key===' '?'Space':key.length===1?key.toUpperCase():key).join(' '));
// Says whether the key was one of ours. The app passes on keys pressed outside this page.
function pressed(event){
  const {target}=event,key=event.key.length===1?event.key.toLowerCase():event.key;
  if(event.ctrlKey||event.metaKey||event.altKey||!$('outdated').hidden)return false;
  // An open dialog or menu keeps its own keys, and so does anything typed into.
  if(document.querySelector('dialog[open],:popover-open'))return false;
  if(target.isContentEditable||target.tagName==='TEXTAREA'||target.tagName==='SELECT'
    ||target.tagName==='INPUT'&&target.type!=='range')return false;
  // The timeline moves with its own arrow keys while it has the focus.
  if(target===slider&&slider.onkeydown&&/^(Arrow|Home|End|Page)/.test(key))return false;
  const shortcut=[...shortcuts,...offered].find(({keys})=>keys?.includes(key));
  if(!shortcut)return false;
  shortcut.run(key);
  return true;
}
document.addEventListener('keydown',event=>{if(pressed(event))event.preventDefault();});
