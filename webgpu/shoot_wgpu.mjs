// WebGPU 通用截图脚本：Edge 158 + 真实 GPU（SwiftShader 不支持 WebGPU）
import puppeteer from 'puppeteer-core';

const CHROME = process.env.CHROME || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = process.env.URL || 'file:///E:/Codex/threejs_real/ds41/webgpu/index.html';
const OUT = process.env.OUT || 'wgpu_shot.png';
const W = +(process.env.W || 1280);
const H = +(process.env.H || 720);
const WAIT_FRAMES = +(process.env.FRAMES || 0);

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: 'new',
  args: [
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--enable-unsafe-webgpu',
    '--enable-features=Vulkan',
    '--use-angle=d3d11',
    '--hide-scrollbars',
    '--window-size=' + W + ',' + H,
  ],
});

const t0 = Date.now();
try {
  const page = await browser.newPage();
  await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });

  const logs = [];
  page.on('console', (m) => logs.push('[' + m.type() + '] ' + m.text()));
  page.on('pageerror', (e) => logs.push('[pageerror] ' + e.message));

  await page.goto(URL, { waitUntil: 'load', timeout: 45000 });

  let info = null;
  try {
    await page.waitForFunction(
      () => (window.__wgpu && window.__wgpu.ready) || (window.__p1 && window.__p1.ok)
           || (window.__proto && window.__proto.ready)
           || document.title.endsWith('_READY') || document.title.endsWith('_DONE'),
      { timeout: 45000 }
    );
    info = await page.evaluate(() => ({
      title: document.title,
      frames: window.__wgpu?.frames ?? window.__p1?.frames ?? null,
      stage: window.__wgpu?.stage ?? window.__p1?.stage ?? null,
      error: window.__wgpu?.error ?? window.__p1?.error ?? null,
      errbox: document.getElementById('err')?.textContent || '',
    }));
  } catch (e) {
    info = { timedOut: true, msg: String(e) };
  }

  if (WAIT_FRAMES > 0) {
    await new Promise((r) => setTimeout(r, WAIT_FRAMES * 17));
  } else {
    await new Promise((r) => setTimeout(r, 900));
  }

  await page.screenshot({ path: OUT });

  console.log('status: ' + (info.timedOut ? 'TIMEOUT' : 'ok') + ' after ' + (Date.now() - t0) + ' ms');
  if (info.title) console.log('title: ' + info.title + ' · frames: ' + info.frames + ' · stage: ' + info.stage);
  if (info.error) console.log('ERROR: ' + info.error);
  if (info.errbox) console.log('errbox: ' + info.errbox);
  if (info.timedOut) console.log('timeout: ' + info.msg);
  const bad = logs.filter((l) => /\[error\]|\[pageerror\]|\[warn\]/.test(l));
  if (bad.length) console.log('\n--- problems ---\n' + bad.slice(0, 25).join('\n'));
  const good = logs.filter((l) => /\[log\]|\[info\]/.test(l));
  if (good.length) console.log('\n--- logs ---\n' + good.slice(0, 15).join('\n'));
  console.log('\nsaved ' + OUT);
} finally {
  await browser.close();
}
