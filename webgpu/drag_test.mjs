// 拖拽 + GI 重烘验证：拖动沙发后检查 ①Group 位移 ②GI AABB 同步 ③重烘耗时
import puppeteer from 'puppeteer-core';

const CHROME = process.env.CHROME || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = process.env.URL || 'file:///E:/Codex/threejs_real/ds41/webgpu/index.html';
const W = +(process.env.W || 1280);
const H = +(process.env.H || 720);
const TARGET = process.env.TARGET || '沙发';

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: 'new',
  args: [
    '--no-sandbox', '--disable-dev-shm-usage', '--enable-unsafe-webgpu',
    '--enable-features=Vulkan', '--use-angle=d3d11', '--hide-scrollbars',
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
  await page.waitForFunction(() => window.__wgpu && window.__wgpu.ready, { timeout: 45000 });
  await new Promise((r) => setTimeout(r, 800));

  const before = await page.evaluate((name) => {
    const { MOVABLES, camera, THREE } = window.__wgpu;
    const e = MOVABLES.find((m) => m.name === name);
    if (!e) return { error: 'not found: ' + name, names: MOVABLES.map(m => m.name) };
    const bb = new THREE.Box3().setFromObject(e.group);
    const c = bb.getCenter(new THREE.Vector3());
    const world = [c.x, c.y, c.z];
    c.project(camera);
    return {
      x: (c.x * 0.5 + 0.5) * innerWidth,
      y: (-c.y * 0.5 + 0.5) * innerHeight,
      world, pos: [e.group.position.x, e.group.position.z],
      boxes: e.boxIdx,
    };
  }, TARGET);

  if (before.error) { console.log('ERROR ' + before.error + ' | available: ' + before.names); process.exit(1); }

  await page.screenshot({ path: 'drag_before.png' });
  console.log('before: screen=(' + before.x.toFixed(0) + ',' + before.y.toFixed(0) + ') world=' + before.world.map(v => v.toFixed(2)) + ' groupPos=[' + before.pos.map(v => v.toFixed(2)) + '] aabb=' + before.boxes);

  // 抓取探针场里这组 AABB 的原始值
  const aabb0 = await page.evaluate((idxList) => {
    const { THREE } = window.__wgpu;
    return idxList.map((i) => (window.__giProbe ? window.__giProbe(i) : null));
  }, before.boxes);

  // 拖动：向右下拖 140px，同时统计拖动期间的帧率
  const f0 = await page.evaluate(() => window.__wgpu.frames);
  const tD = Date.now();
  await page.mouse.move(before.x, before.y);
  await page.mouse.down();
  for (let i = 1; i <= 24; i++) {
    await page.mouse.move(before.x + i * 6, before.y + i * 1.2);
    await new Promise((r) => setTimeout(r, 16));
  }
  await page.mouse.up();
  const f1 = await page.evaluate(() => window.__wgpu.frames);
  const fps = (f1 - f0) / ((Date.now() - tD) / 1000);
  console.log('drag fps = ' + fps.toFixed(1) + '  (' + (f1 - f0) + ' frames in ' + (Date.now() - tD) + 'ms)');

  // 等重烘完成（console 里会出现 rebaked 日志）
  await new Promise((r) => setTimeout(r, 2500));
  await page.screenshot({ path: 'drag_after.png' });

  const after = await page.evaluate((name) => {
    const { MOVABLES } = window.__wgpu;
    const e = MOVABLES.find((m) => m.name === name);
    return { pos: [e.group.position.x, e.group.position.z] };
  }, TARGET);

  const moved = Math.abs(after.pos[0] - before.pos[0]) + Math.abs(after.pos[1] - before.pos[1]);
  console.log('after : groupPos=[' + after.pos.map(v => v.toFixed(2)) + ']  moved=' + moved.toFixed(3) + 'm');

  const rebake = logs.filter((l) => /rebaked|bake#/.test(l));
  console.log('\n--- GI ---\n' + (rebake.join('\n') || '(no rebake log)'));
  const bad = logs.filter((l) => /\[error\]|\[pageerror\]/.test(l));
  if (bad.length) console.log('\n--- errors ---\n' + bad.slice(0, 10).join('\n'));

  console.log('\nRESULT: ' + (moved > 0.05 ? 'PASS drag' : 'FAIL drag') + ' · ' + (rebake.filter(l => /bake#/.test(l)).length > 1 ? 'PASS rebake x' + (rebake.filter(l => /bake#/.test(l)).length - 1) : 'FAIL rebake') + ' · ' + (Date.now() - t0) + 'ms');
} finally {
  await browser.close();
}
