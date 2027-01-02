// The app's own reader of tunes, for the tools here.
import {readFileSync} from 'node:fs';

const source=readFileSync(new URL('../src/dancescore/templates/tune.js',import.meta.url),'utf8');
export const {readTune,COUNT_ONE}=new Function(source+';return {readTune,COUNT_ONE};')();
