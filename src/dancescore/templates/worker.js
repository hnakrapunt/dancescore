// Serve the runtime's asset requests from this worker's bundle, including its wheels.
function bytes(text) {
  return Uint8Array.from(atob(text), c => c.charCodeAt(0));
}
self.fetch = async url => {
  const name = new URL(url).pathname.split('/').pop();
  if (!Object.hasOwn(assets, name)) throw Error('Missing embedded asset: ' + name);
  const type = name.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream';
  return new Response(bytes(assets[name]), {headers:{'Content-Type':type}});
};
async function start() {
  const py = await loadPyodide({
    indexURL:'https://dancescore.invalid/', packageBaseUrl:'https://dancescore.invalid/',
    lockFileContents:JSON.stringify(lock),
    packages:['ruamel-yaml','jsonschema']
  });
  py.unpackArchive(bytes(app),'zip');
  // One function compiles a selection of files. The other reads and writes a dance for editing.
  return ['preview import open_json\nopen_json','editor import edit_json\nedit_json']
    .map(line=>py.runPython('from dancescore.'+line));
}
const ready = start();
self.onmessage = async ({data}) => {
  try {
    const [compile, edit] = await ready;
    self.postMessage({working:true});
    // A selection maps file names to text, so only a request to edit holds anything else.
    const answer = typeof data.edit === 'object' ? edit(JSON.stringify(data.edit)) : compile(JSON.stringify(data));
    self.postMessage(JSON.parse(answer));
  } catch (error) {
    self.postMessage({error:String(error)});
  }
};
