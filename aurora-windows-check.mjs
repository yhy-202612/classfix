import { writeFile } from 'node:fs/promises';
import { spawn } from 'node:child_process';
import { once } from 'node:events';

const [, , file, prefix, rawWidth, rawHeight, quality] = process.argv;
const width = Number(rawWidth), height = Number(rawHeight);
const endpoint = 'http://127.0.0.1:18736';
const tab = (await (await fetch(endpoint + '/json/list')).json()).find(item => item.type === 'page');
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  ws.addEventListener('open', resolve, { once: true });
  ws.addEventListener('error', reject, { once: true });
});
let id = 0;
const pending = new Map();
const errors = [];
ws.addEventListener('message', event => {
  const msg = JSON.parse(event.data);
  if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails);
  if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
    errors.push(msg.params.args.map(arg => arg.description ?? arg.value));
  }
  if (!pending.has(msg.id)) return;
  const [resolve, reject] = pending.get(msg.id);
  pending.delete(msg.id);
  if (msg.error) reject(msg.error);
  else resolve(msg.result);
});
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    pending.set(++id, [resolve, reject]);
    ws.send(JSON.stringify({ id, method, params }));
  });
}
async function evalPage(expression) {
  const {result, exceptionDetails} = await send('Runtime.evaluate', { expression, returnByValue: true });
  if (exceptionDetails) throw Error(JSON.stringify(exceptionDetails));
  return result.value;
}
await send('Page.enable');
await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', {
  width, height, deviceScaleFactor: 1, mobile: false, screenWidth: width, screenHeight: height,
});

await send('Page.addScriptToEvaluateOnNewDocument',{source:`
window.stamps=[];
const draw=WebGL2RenderingContext.prototype.drawElements;
WebGL2RenderingContext.prototype.drawElements=function(...args){window.stamps.push(performance.now());return draw.apply(this,args);};
`});
await send('Page.navigate',{url:file});
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
await wait(17000);
await evalPage('stamps.length=0');
await wait(10000);
const s=await evalPage(`({t:stamps, size:[innerWidth,innerHeight,sky.width,sky.height],assets:[document.querySelector('#stars').naturalWidth],error:!document.querySelector('#error').hidden})`);
const d=s.t.slice(1).map((t,n)=>t-s.t[n]).sort((a,b)=>a-b);
const gpu = await evalPage(`(() => {
  const gl=sky.getContext('webgl2'), ext=gl.getExtension('WEBGL_debug_renderer_info');
  return [ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),gl.getError()];
})()`);
const report={gpu,size:s.size,assets:s.assets,meanFps:(s.t.length-1)*1000/(s.t.at(-1)-s.t[0]),p50Ms:d[d.length>>1],p95Ms:d[Math.floor(d.length*.95)],errors};
console.log(report);
if(!d.length||s.error||errors.length)throw Error('Benchmark failed');
await writeFile(prefix+'.json',JSON.stringify(report));
await evalPage("livelyPropertyListener('resolution',1)");
await send('Emulation.setDeviceMetricsOverride',{width:3840,height:2160,deviceScaleFactor:1,mobile:false});
await wait(2200);
const dims=await evalPage('[sky.width,sky.height]');
if(dims[0]!==3840||dims[1]!==2160)throw Error('4K resolution test failed');
const data=await send('Page.captureScreenshot',{format:'jpeg',quality:93});
await writeFile('windows.jpg',Buffer.from(data.data,'base64'));
console.log('Native 4K frame captured successfully.');
ws.close();
