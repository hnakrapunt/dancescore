// What each tune comes to, by its file, for the library to say without the tune being read:
//   node tools/measure_tunes.mjs <file.mid>…
import {readFileSync} from 'node:fs';
import {basename} from 'node:path';
import {readTune} from './reader.mjs';

const measures=process.argv.slice(2).map(path=>[basename(path),readTune(new Uint8Array(readFileSync(path)),120).measure]);
console.log(JSON.stringify(Object.fromEntries(measures)));
