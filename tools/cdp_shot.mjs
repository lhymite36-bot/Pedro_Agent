// Screenshot a WebGL / three.js page with a real headless browser over the DevTools protocol.
// Waits until the page has drawn enough frames (window.__frames) or a timeout, then saves a PNG.
// usage: node cdp_shot.mjs <browser.exe> <url> <out.png> [width] [height] [minFrames] [timeoutMs] [extraFlag...]
import { spawn } from 'node:child_process';
import { writeFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [browser, url, out, w = '1280', h = '720', minFrames = '30', timeoutMs = '45000', ...extra] = process.argv.slice(2);
const profile = mkdtempSync(join(tmpdir(), 'pbshot-'));
const proc = spawn(browser, ['--headless=new', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--remote-debugging-port=0', '--user-data-dir=' + profile, '--window-size=' + w + ',' + h, '--hide-scrollbars',
  '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', ...extra, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const fail = (m) => { console.log(JSON.stringify({ ok: false, error: m })); try { proc.kill(); } catch {} process.exit(1); };
setTimeout(() => fail('timed out'), Number(timeoutMs) + 20000);

let buf = '';
const wsUrl = await new Promise((res) => proc.stderr.on('data', (d) => {
  buf += d; const m = buf.match(/DevTools listening on (ws:\/\/\S+)/); if (m) res(m[1]);
}));
const port = new URL(wsUrl).port;
const targets = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json();
const page = targets.find((t) => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0; const waiting = new Map(); const logs = [];
ws.addEventListener('message', (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && waiting.has(msg.id)) { waiting.get(msg.id)(msg); waiting.delete(msg.id); }
  if (msg.method === 'Runtime.exceptionThrown') logs.push('ERROR ' + (msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text));
  if (msg.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(msg.params.type))
    logs.push(msg.params.type + ' ' + msg.params.args.map((a) => a.value ?? a.description ?? '').join(' '));
});
const send = (method, params = {}) => new Promise((r) => { const n = ++id; waiting.set(n, r); ws.send(JSON.stringify({ id: n, method, params })); });
await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: Number(w), height: Number(h), deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url });
const start = Date.now(); let frames = 0;
while (Date.now() - start < Number(timeoutMs)) {
  const r = await send('Runtime.evaluate', { expression: 'window.__frames || 0', returnByValue: true });
  frames = r.result?.result?.value || 0;
  if (frames >= Number(minFrames)) break;
  await new Promise((r) => setTimeout(r, 250));
}
const shot = await send('Page.captureScreenshot', { format: 'png' });
writeFileSync(out, Buffer.from(shot.result.data, 'base64'));
console.log(JSON.stringify({ ok: true, frames, seconds: (Date.now() - start) / 1000, logs: logs.slice(0, 20) }));
ws.close(); proc.kill(); process.exit(0);
