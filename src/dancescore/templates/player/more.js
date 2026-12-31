// Where the strip is too narrow for every key at a thumb's width, it keeps the keys that move
// through the dance: Restart, Back, Play and Next. The settings fold into the More key's sheet:
// the switches with the Tune key, and the list of keys, then the speeds and the kinds of file each in a row, in place of the Speed and
// Save keys and the menus they open. While a file is being made or waits to be shared, the
// Save key shows in the sheet in place of the kinds, and the More key is lit.
const moreKey=$('more'),moreMenu=$('more-menu');
// Music and its tune stay together, with the beat, and loop with the paths.
const sound=['music','tune','metronome'].map($),view=['loop','paths'].map($);
const [speedKey,speedMenu,saveKey,saveMenu]=['speed','speed-menu','export','export-menu'].map($);
const keysKey=$('show-keys');
const narrow=matchMedia('(max-width:520px)');
function foldKeys(){
  const sheet=narrow.matches;
  if(!sheet && moreMenu.matches(':popover-open'))moreMenu.hidePopover();
  // A menu in the sheet is a row of it, and anywhere else pops up from its key.
  for(const menu of [speedMenu,saveMenu]){
    menu.classList.toggle('row',sheet);
    menu.toggleAttribute('popover',!sheet);
  }
  if(sheet)return moreMenu.append(...sound,...view,keysKey,speedKey,speedMenu,saveKey,saveMenu);
  document.querySelector('.tools').append(keysKey);
  $('restart').before(...sound);
  moreKey.before(...view,speedKey,speedMenu,saveKey,saveMenu);
}
narrow.addEventListener('change',foldKeys);
foldKeys();
// With the sheet closed, the More key says what the Save key would: the file being made and
// how far along it is, then that it is ready to share.
function showSaving(){
  const making=$('export-percent').textContent,ready=saveKey.dataset.caption==='Share';
  saveKey.classList.toggle('busy',Boolean(making)||ready);
  moreKey.toggleAttribute('data-busy',Boolean(making)||ready);
  moreKey.dataset.caption=making||(ready?'Share':'More');
}
new MutationObserver(showSaving).observe(saveKey,
  {attributeFilter:['data-exporting','data-caption'],childList:true,characterData:true,subtree:true});
showSaving();
moreMenu.addEventListener('beforetoggle',event=>{
  const open=event.newState==='open';
  moreKey.setAttribute('aria-expanded',open);
  // The sheet sits clear of the strip's tallest key, Play.
  if(open)moreMenu.style.bottom=(innerHeight-$('play').getBoundingClientRect().top+8)+'px';
});
