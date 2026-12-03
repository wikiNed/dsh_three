// P1 验证：three r187 WebGPU 骨架（真实 GPU，不能走 SwiftShader）
import puppeteer from 'puppeteer-core';

const CHROME = process.env.CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const URL = process.env.URL || 'file:///E:/Codex/threejs_real/ds41/p1_test.html';
const OUT = process.env.OUT || 'p1_probe.png';
const W = +(process.env.W || 1280);
const H = +(process.env.H || 720);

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

  let state = null;
  try {
    await page.waitForFunction(
      () => window.__p1 && (window.__p1.ok === true || window.__p1.stage === 'error'),
      { timeout: 45000 }
    );
    state = await page.evaluate(() => ({
      ok: window.__p1.ok,
      stage: window.__p1.stage,
      error: window.__p1.error || null,
      out: document.getElementById('out').textContent,
      err: document.getElementById('err').textContent,
    }));
  } catch (e) {
    state = { timedOut: true, msg: String(e) };
  }

  // 多等几帧，确保画布已出图
  await new Promise((r) => setTimeout(r, 1200));
  await page.screenshot({ path: OUT });

  console.log('status: ' + (state.ok ? 'ok' : 'FAILED') + ' after ' + (Date.now() - t0) + ' ms');
  if (state.out) console.log('\n--- page ---\n' + state.out);
  if (state.err) console.log('\n--- errbox ---\n' + state.err);
  if (state.timedOut) console.log('\n--- timeout --- ' + state.msg);
  if (logs.length) console.log('\n--- console ---\n' + logs.slice(0, 40).join('\n'));
  console.log('\nsaved ' + OUT);
} finally {
  await browser.close();
}
