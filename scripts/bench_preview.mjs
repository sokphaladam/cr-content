// Preview benchmark: playback and scrubbing in the running editor, over the Chrome DevTools protocol.
//
// Desktop app (WebView2), from the project root:
//   PowerShell:  $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS="--remote-debugging-port=9444"; npm run dev
//   then:        node scripts/bench_preview.mjs 9444 "<draft title>" 0 120 362
// A browser works too (start Chrome/Edge with --remote-debugging-port=9444 on http://localhost:3000).
//
// Opens the draft, plays 8 s from each start (a real input click, so audio may play), then scrubs 61 small steps.
// Prints the GPU renderer, frames per second, script time, dropped video frames, how far the playhead moved, and
// seeks per scrub. Results so far: docs/CR-CONTENT-NVIDIA-GPU-ACCELERATION-IMPLEMENTATION.md section 14.
const [port, title, ...starts] = process.argv.slice(2);
const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = list.find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0;
const waiting = new Map();
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); } };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const run = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400)); return r.result?.result?.value; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// a trusted click (counts as a user gesture, so audio may play)
async function click(selector) {
  const box = await run(`(() => { const e = document.querySelector(${JSON.stringify(selector)}); if (!e) return null; e.scrollIntoView({block: "center"}); const r = e.getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2}; })()`);
  if (!box) return false;
  for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: box.x, y: box.y, button: "left", clickCount: 1 });
  return true;
}
const setPos = (s) => run(`(() => { const r = document.querySelector('input[aria-label="Position in the video"]'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(r, '${s}'); r.dispatchEvent(new Event('input', {bubbles: true})); })()`);

const out = {};
out.renderer = await run(`(() => { const gl = document.createElement('canvas').getContext('webgl2'); if (!gl) return 'no webgl2'; const x = gl.getExtension('WEBGL_debug_renderer_info'); return x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); })()`);
out.userAgent = await run("navigator.userAgent.match(/Edg\\/[\\d.]+/)?.[0]");

// open the draft
for (let i = 0; i < 20 && !(await run(`!!document.querySelector('input[aria-label="Position in the video"]')`)); i++) {
  await run(`(() => { const lib = document.querySelector('button[aria-label="Library"]'); if (![...document.querySelectorAll('button')].some(b => b.textContent.includes(${JSON.stringify(title)}))) lib?.click(); [...document.querySelectorAll('button')].find(b => b.textContent.includes(${JSON.stringify(title)}))?.click(); })()`);
  await sleep(2000);
}
for (let i = 0; i < 60 && !(await run(`/Drag the captions/.test(document.body.innerText)`)); i++) await sleep(1000);
await sleep(3000);

// playback: frames, script time in long frames, dropped video frames, how far the playhead moved
for (const start of starts.length ? starts : ["0"]) {
  await setPos(start);
  await sleep(1500);
  await run(`window.__m = {n: 0, script: 0, long: 0, q: [...document.querySelectorAll('video')].map(v => v.getVideoPlaybackQuality())}; window.__po = new PerformanceObserver(l => { for (const e of l.getEntries()) { window.__m.long += e.duration; for (const s of e.scripts || []) window.__m.script += s.duration; } }); window.__po.observe({type: 'long-animation-frame'}); (function t() { window.__m.n++; window.__m.raf = requestAnimationFrame(t); })(); 1`);
  await click('button[aria-label="Play preview"]');
  await sleep(8000);
  const r = await run(`(() => { cancelAnimationFrame(window.__m.raf); window.__po.disconnect(); const vids = [...document.querySelectorAll('video')].filter(v => !v.src.includes('#t=')); const q = vids.map(v => v.getVideoPlaybackQuality()); return {fps: Math.round(window.__m.n / 8), scriptMs: Math.round(window.__m.script), longFrameMs: Math.round(window.__m.long), at: +document.querySelector('input[aria-label="Position in the video"]').value, videoFrames: q.reduce((a, x) => a + x.totalVideoFrames, 0), dropped: q.reduce((a, x) => a + x.droppedVideoFrames, 0), proxy: vids.some(v => v.src.includes('/proxies/'))}; })()`);
  await click('button[aria-label="Pause preview"]');
  out[`play@${start}`] = { ...r, advanced: +(r.at - Number(start)).toFixed(1) };
  await sleep(800);
}

// scrub: 61 small moves 50 ms apart, counting the video's own seeks and how long each took
const base = Number(starts[0] ?? 0);
await run(`(() => { const v = [...document.querySelectorAll('video')].filter(v => !v.src.includes('#t='))[0]; window.__s = {n: 0, times: [], t0: 0}; v.addEventListener('seeking', () => { window.__s.n++; window.__s.t0 = performance.now(); }); v.addEventListener('seeked', () => window.__s.times.push(performance.now() - window.__s.t0)); })()`);
for (let k = 0; k <= 60; k++) { await setPos((base + k * 0.25).toFixed(2)); await sleep(50); }
await sleep(1500);
out.scrub = await run(`(() => { const t = window.__s.times.sort((a, b) => a - b); return {moves: 61, seeks: window.__s.n, avgMs: Math.round(t.reduce((a, b) => a + b, 0) / (t.length || 1)), worstMs: Math.round(t[t.length - 1] ?? 0), settledAt: +[...document.querySelectorAll('video')].filter(v => !v.src.includes('#t='))[0].currentTime.toFixed(2)}; })()`);
console.log(JSON.stringify(out, null, 1));
ws.close();
