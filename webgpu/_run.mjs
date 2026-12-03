// 通用 runner：加载页面 -> 等 window.__done -> 打印日志/结果 -> 可选截图
// 用法: node _run.mjs <url|file.html> [out.png] [timeoutMs]
import puppeteer from 'puppeteer-core';
import path from 'node:path';
import fs from 'node:fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
let url = process.argv[2] || 'file:///E:/Codex/threejs_real/ds41/webgpu/_t1_compute.html';
if (!/^[a-z]+:\/\//i.test(url)) url = 'file:///' + path.resolve(url).replace(/\\/g, '/');
const outPng = process.argv[3] || '';
const TIMEOUT = +(process.argv[4] || 90000);

const browser = await puppeteer.launch({
  executablePath: EDGE,
  headless: 'new',
  args: [
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--enable-unsafe-webgpu',
    '--enable-features=Vulkan',
    '--use-angle=d3d11',
    '--hide-scrollbars',
    '--window-size=1280,800',
  ],
});

const t0 = Date.now();
let exitCode = 0;
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1 });

  const logs = [];
  page.on('console', (m) => logs.push('[' + m.type() + '] ' + m.text()));
  page.on('pageerror', (e) => logs.push('[pageerror] ' + e.message));
  page.on('requestfailed', (r) => logs.push('[requestfailed] ' + r.url() + ' ' + (r.failure()?.errorText || '')));

  await page.goto(url, { waitUntil: 'load', timeout: 60000 });

  let result = null;
  try {
    await page.waitForFunction(() => window.__done === true, { timeout: TIMEOUT, polling: 100 });
    result = await page.evaluate(() => window.__result || null);
  } catch (e) {
    result = { ok: false, timedOut: true, msg: String(e) };
  }

  // 额外等待（动画帧稳定/画布出图）
  await new Promise((r) => setTimeout(r, outPng ? 1500 : 200));
  if (outPng) await page.screenshot({ path: outPng });

  console.log('=== status: ' + (result && result.ok ? 'OK' : 'FAILED') + '  (' + (Date.now() - t0) + ' ms) ===');
  if (result && result.log) console.log('\n--- page log ---\n' + result.log.join('\n'));
  else console.log('\n--- result ---\n' + JSON.stringify(result, null, 2));
  if (result && !result.ok) {
    console.log('\n--- full result ---\n' + JSON.stringify(result, null, 2));
    exitCode = 1;
  }
  if (logs.length) console.log('\n--- console (' + logs.length + ') ---\n' + logs.slice(0, 60).join('\n'));
  if (outPng) console.log('\nsaved ' + outPng + ' (' + fs.statSync(outPng).size + ' bytes)');
} finally {
  await browser.close();
}
process.exit(exitCode);
