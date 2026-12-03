import puppeteer from 'puppeteer-core';
import fs from 'node:fs';

const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const URL = process.env.URL || 'http://127.0.0.1:8765/index.html';
const OUT = process.env.OUT || 'shot.png';
const W = Number(process.env.W || 1100);
const H = Number(process.env.H || 620);

const logs = [];
const errors = [];

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  protocolTimeout: 600000,
  args: [
    '--no-sandbox',
    '--disable-gpu-sandbox',
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader',
    '--disable-dev-shm-usage',
    '--hide-scrollbars',
    `--window-size=${W},${H}`,
  ],
});

const page = await browser.newPage();
await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });

page.on('console', (m) => {
  const t = m.type();
  const text = `[${t}] ${m.text()}`;
  logs.push(text);
  if (t === 'error' || t === 'warning') console.log(text);
});
page.on('pageerror', (e) => {
  errors.push(String(e));
  console.log('PAGEERROR: ' + String(e));
});
page.on('requestfailed', (r) => {
  console.log('REQFAIL: ' + r.url() + ' :: ' + (r.failure()?.errorText || ''));
});

const t0 = Date.now();
await page.goto(URL, { waitUntil: 'domcontentloaded', timeout: 120000 });
console.log('dom loaded in', Date.now() - t0, 'ms');

let status = 'timeout';
try {
  status = await page.waitForFunction(
    () => {
      const l = document.getElementById('loader');
      if (!l) return 'ok';
      const s = document.getElementById('stage');
      if (s && String(s.textContent).startsWith('ERROR')) return 'err';
      return false;
    },
    { timeout: 420000, polling: 400 }
  ).then((h) => h.jsonValue());
} catch (e) {
  status = 'timeout';
}

console.log('status:', status, 'after', Date.now() - t0, 'ms');

if (status !== 'ok') {
  const txt = await page.evaluate(() => {
    const s = document.getElementById('stage');
    return s ? s.textContent : '(no stage)';
  }).catch(() => '(eval failed)');
  console.log('stage text:', txt);
}

// 让动画跑几帧
try {
  await page.evaluate(
    () =>
      new Promise((res) => {
        let n = 0;
        const tick = () => {
          if (++n >= 4) return res();
          requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      })
  );
} catch (e) {
  console.log('frame wait failed', String(e));
}

const info = await page.evaluate(() => {
  const r = window.__renderer || null;
  const gl = document.querySelector('canvas')?.getContext?.('webgl2');
  return {
    canvas: !!document.querySelector('canvas'),
    stage: document.getElementById('stage')?.textContent || null,
  };
}).catch((e) => ({ err: String(e) }));
console.log('page info:', JSON.stringify(info));

await page.screenshot({ path: OUT, type: 'png' });
console.log('saved', OUT, fs.existsSync(OUT) ? fs.statSync(OUT).size : 'missing');

console.log('--- console log (last 30) ---');
console.log(logs.slice(-30).join('\n'));
console.log('--- errors ---');
console.log(errors.join('\n') || '(none)');

await browser.close();
