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
  return py.runPython('from dancescore.preview import open_json\nopen_json');
}
const ready = start();
self.onmessage = async ({data}) => {
  try {
    const compile = await ready;
    self.postMessage(JSON.parse(compile(JSON.stringify(data))));
  } catch (error) {
    self.postMessage({error:String(error)});
  }
};
