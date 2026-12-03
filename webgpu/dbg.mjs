import puppeteer from 'puppeteer-core';

const CHROME = process.env.CHROME || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = process.env.URL || 'file:///E:/Codex/threejs_real/ds41/webgpu/index.html';

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: 'new',
  args: [
    '--no-sandbox', '--disable-dev-shm-usage',
    '--enable-unsafe-webgpu', '--enable-features=Vulkan', '--use-angle=d3d11',
    '--hide-scrollbars', '--window-size=900,600',
  ],
});
const page = await browser.newPage();
await page.setViewport({ width: 900, height: 600 });
page.on('pageerror', (e) => console.log('[pageerror]', e.message));
await page.goto(URL, { waitUntil: 'load', timeout: 45000 });
await page.waitForFunction(() => window.__wgpu && window.__wgpu.ready, { timeout: 45000 });
await new Promise((r) => setTimeout(r, 600));

const info = await page.evaluate(() => {
  const T = window.__wgpu.TEX || {};
  const M = window.__wgpu.M || {};
  const desc = (v) => {
    if (!v) return String(v);
    if (v.isTexture) return 'Tex ' + (v.image?.width || '?') + 'x' + (v.image?.height || '?') + ' cs=' + v.colorSpace;
    if (v.map) return 'Set(map:' + (v.map.isTexture ? 'tex' : typeof v.map) + ')';
    return Object.keys(v).slice(0, 6).join(',');
  };
  const out = { _order: 'TEX' };
  for (const k of Object.keys(T)) out[k] = desc(T[k]);
  out._order = 'M';
  for (const k of ['floor', 'wall', 'fabric', 'wood', 'leaf', 'sky', 'lamp']) {
    const m = M[k];
    if (!m) { out['M.' + k] = 'MISSING'; continue; }
    out['M.' + k] = {
      map: !!m.map, emissiveMap: !!m.emissiveMap,
      color: m.color ? m.color.getHexString() : null,
      emissive: m.emissive ? m.emissive.getHexString() : null,
      emissiveIntensity: m.emissiveIntensity,
      alphaTest: m.alphaTest, transparent: m.transparent,
      side: m.side, opacity: m.opacity,
    };
  }
  return out;
});
console.log(JSON.stringify(info, null, 1));
await browser.close();
