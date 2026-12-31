// Writes a tune's title and where its count one falls into its MIDI file, so that the file says
// all the library needs to know of it:
//   node tools/mark_tune.mjs <file.mid> <title> <beats before count one> <counts per minute of its dance>
import {readFileSync,writeFileSync} from 'node:fs';

const reader=readFileSync(new URL('../src/dancescore/templates/tune.js',import.meta.url),'utf8');
const {readTune,COUNT_ONE}=new Function(reader+';return {readTune,COUNT_ONE};')();
const [path,title,beats,tempo]=process.argv.slice(2);
if(!(title && beats>=0 && tempo>0))throw new Error('Give a file, its title, its beats before count one, and the tempo of its dance.');
if(Buffer.byteLength(title)>127)throw new Error('Give a title of at most 127 bytes.');

const varlen=value=>{
  const bytes=[value&127];
  while(value>>=7)bytes.unshift(value&127|128);
  return Buffer.from(bytes);
};
const trackOf=(...parts)=>{
  const events=Buffer.concat(parts),head=Buffer.from('MTrk\0\0\0\0','latin1');
  head.writeUInt32BE(events.length,4);
  return Buffer.concat([head,events]);
};
// The marker has a track of its own, which leaves the others as they were written.
const markerAt=tick=>trackOf(varlen(tick),Buffer.from([0xff,6,COUNT_ONE.length]),Buffer.from(COUNT_ONE),Buffer.from([0,0xff,0x2f,0]));
// The title opens the first track, in place of any name already there.
const NAME=Buffer.from([0,0xff,3]);
const titled=track=>{
  const events=track.subarray(8),named=events.subarray(0,3).equals(NAME) && events[3]<128;
  return trackOf(NAME,Buffer.from([Buffer.byteLength(title)]),Buffer.from(title),events.subarray(named?4+events[3]:0));
};
const file=readFileSync(path),{zero,ticks}=readTune(new Uint8Array(file),Number(tempo));
const start=8+file.readUInt32BE(4),tracks=[];
for(let at=start;at+8<=file.length;at+=8+file.readUInt32BE(at+4))tracks.push(file.subarray(at,at+8+file.readUInt32BE(at+4)));
// Marked again, it keeps only the new marker.
const [first,...others]=tracks.filter(track=>track.length>40 || !track.includes(COUNT_ONE));
const kept=[titled(first),...others,markerAt(Math.round(zero+beats*ticks))];
const header=Buffer.from(file.subarray(0,start));
header.writeUInt16BE(1,8);
header.writeUInt16BE(kept.length,10);
writeFileSync(path,Buffer.concat([header,...kept]));
console.log(`${path}: ${title}, count one after ${readTune(new Uint8Array(readFileSync(path)),Number(tempo)).lead} beats`);
