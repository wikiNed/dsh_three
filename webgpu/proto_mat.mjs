// PROTO_MAT 截图：three r187 WebGPU NodeMaterial 材质验证（真实 GPU，edge 158）
// 改自 shoot_p1.mjs：目标页 proto_mat.html，状态机 window.__mat
import puppeteer from 'puppeteer-core';

const CHROME = process.env.CHROME || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = process.env.URL || 'file:///E:/Codex/threejs_real/ds41/webgpu/proto_mat.html';
const OUT = process.env.OUT || 'E:/Codex/threejs_real/ds41/webgpu/proto_mat.png';
const W = +(process.env.W || 1600);
const H = +(process.env.H || 900);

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
    '--force-device-scale-factor=1',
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

  await page.goto(URL, { waitUntil: 'load', timeout: 60000 });

  let state = null;
  try {
    await page.waitForFunction(
      () => window.__mat && (window.__mat.ok === true || window.__mat.stage === 'error'),
      { timeout: 90000 }
    );
    state = await page.evaluate(() => ({
      ok: window.__mat.ok,
      stage: window.__mat.stage,
      error: window.__mat.error || null,
      frames: window.__mat.frames,
      report: window.__mat.report || '',
      features: window.__mat.features || null,
      err: document.getElementById('err').textContent,
    }));
  } catch (e) {
    state = { timedOut: true, msg: String(e) };
    try {
      state.partial = await page.evaluate(() => ({
        stage: window.__mat && window.__mat.stage,
        error: window.__mat && window.__mat.error,
        hud: document.getElementById('hud').textContent.slice(-800),
      }));
    } catch (_) { /* ignore */ }
  }

  // 多等几帧，确保贴图/阴影/ACES 全部稳定
  await new Promise((r) => setTimeout(r, 1500));
  await page.screenshot({ path: OUT });

  // 三张局部特写（用页面内投影探针算屏幕矩形）
  const clips = [
    ['row', 'proto_mat_row.png'],
    ['chips', 'proto_mat_chips.png'],
    ['curtain', 'proto_mat_curtain.png'],
  ];
  const extra = [];
  for (const [key, file] of clips) {
    try {
      const clip = await page.evaluate((k) => window.__mat.probe[k](), key);
      if (!clip || clip.width < 8 || clip.height < 8) { extra.push(file + ': skip (rect too small)'); continue; }
      const path = OUT.replace(/[^/\\]+$/, file);
      await page.screenshot({ path, clip });
      extra.push(path + '  ' + clip.width + 'x' + clip.height + ' @' + clip.x + ',' + clip.y);
    } catch (e) {
      extra.push(file + ': FAILED ' + e.message);
    }
  }

  // 附加证据：把 emissiveNode 的透射强度临时置 0（同一个 shader，只改 uniform），
  // 拍一张"没有背光透射"的窗帘特写，和上面那张形成对照
  try {
    const clip = await page.evaluate(() => window.__mat.probe.curtain());
    const prev = await page.evaluate(async () => {
      const u = window.__mat.dbg.uBackStrength;
      const keep = u.value;
      u.value = 0.0;
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      return keep;
    });
    await new Promise((r) => setTimeout(r, 320));
    const path = OUT.replace(/[^/\\]+$/, 'proto_mat_curtain_off.png');
    await page.screenshot({ path, clip });
    await page.evaluate(async (keep) => {
      window.__mat.dbg.uBackStrength.value = keep;
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    }, prev);
    extra.push(path + '  (uBackStrength=0 对照：只剩漫反射+高光+环境)');
  } catch (e) {
    extra.push('curtain_off: FAILED ' + e.message);
  }

  console.log('status: ' + (state.ok ? 'ok' : 'FAILED') + ' after ' + (Date.now() - t0) + ' ms');
  if (state.frames !== undefined) console.log('frames: ' + state.frames + ' · stage=' + state.stage);
  if (state.report) console.log('\n--- page report ---\n' + state.report);
  if (state.err) console.log('\n--- errbox ---\n' + state.err);
  if (state.error) console.log('\n--- page error ---\n' + state.error);
  if (state.timedOut) console.log('\n--- timeout --- ' + state.msg + '\n' + JSON.stringify(state.partial, null, 2));
  if (logs.length) console.log('\n--- console ---\n' + logs.slice(0, 60).join('\n'));
  else console.log('\n--- console --- (empty: 无任何 console 输出/警告)');
  if (extra.length) console.log('\n--- clips ---\n' + extra.join('\n'));
  console.log('\nsaved ' + OUT);
} finally {
  await browser.close();
}
