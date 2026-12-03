import puppeteer from 'puppeteer-core';

const CHROME = process.env.CHROME || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = process.env.URL || 'file:///E:/Codex/threejs_real/ds41/webgpu/probe_api.html';
const OUT = process.env.OUT || 'probe_api.json';

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: 'new',
  args: [
    '--no-sandbox', '--disable-dev-shm-usage',
    '--enable-unsafe-webgpu', '--enable-features=Vulkan',
    '--use-angle=d3d11', '--hide-scrollbars',
  ],
});
const page = await browser.newPage();
const logs = [];
page.on('console', m => logs.push('[' + m.type() + '] ' + m.text()));
page.on('pageerror', e => logs.push('[pageerror] ' + e.message));

await page.goto(URL, { waitUntil: 'load', timeout: 60000 });
await page.waitForFunction(() => window.__probe && window.__probe.done, { timeout: 60000 }).catch(() => {});
const data = await page.evaluate(() => window.__probe || null);
const title = await page.title();

const fs = await import('node:fs');
fs.writeFileSync(OUT, JSON.stringify({ title, data, logs }, null, 2), 'utf8');
console.log('title:', title);
if (data) console.log(data.out.join('\n\n'));
console.log('--- logs ---');
console.log(logs.join('\n'));
await browser.close();
