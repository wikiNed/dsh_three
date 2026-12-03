// 一次性诊断：窗帘 emissiveNode 透射项贡献 + 参数扫描（uBack / 布底色）
// 用法: cd E:\Codex\threejs_real\ds41 && node webgpu\_probe_curtain.mjs
import puppeteer from 'puppeteer-core';
import fs from 'node:fs';
import zlib from 'node:zlib';

const CHROME = process.env.CHROME || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = process.env.URL || 'file:///E:/Codex/threejs_real/ds41/webgpu/proto_mat.html';
const DIR = 'E:/Codex/threejs_real/ds41/webgpu/';

/* ---------- 极简 PNG 解码（8bit RGB/RGBA 非隔行） ---------- */
function decodePNG(buf) {
  let p = 8, w = 0, h = 0, bd = 0, ct = 0, inter = 0;
  const idat = [];
  while (p < buf.length) {
    const len = buf.readUInt32BE(p); const type = buf.toString('ascii', p + 4, p + 8);
    const data = buf.subarray(p + 8, p + 8 + len);
    if (type === 'IHDR') { w = data.readUInt32BE(0); h = data.readUInt32BE(4); bd = data[8]; ct = data[9]; inter = data[12]; }
    else if (type === 'IDAT') idat.push(data);
    else if (type === 'IEND') break;
    p += 12 + len;
  }
  if (bd !== 8 || inter !== 0) throw new Error('unsupported png bd=' + bd + ' interlace=' + inter);
  const ch = ct === 6 ? 4 : ct === 2 ? 3 : ct === 0 ? 1 : -1;
  if (ch < 0) throw new Error('unsupported colorType ' + ct);
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = w * ch;
  const out = Buffer.alloc(stride * h);
  for (let y = 0; y < h; y++) {
    const f = raw[y * (stride + 1)];
    const src = y * (stride + 1) + 1;
    const dst = y * stride;
    for (let x = 0; x < stride; x++) {
      const rawV = raw[src + x];
      const a = x >= ch ? out[dst + x - ch] : 0;
      const b = y > 0 ? out[dst - stride + x] : 0;
      const c = x >= ch && y > 0 ? out[dst - stride + x - ch] : 0;
      let v;
      if (f === 0) v = rawV;
      else if (f === 1) v = rawV + a;
      else if (f === 2) v = rawV + b;
      else if (f === 3) v = rawV + ((a + b) >> 1);
      else { const pp = a + b - c; const pa = Math.abs(pp - a), pb = Math.abs(pp - b), pc = Math.abs(pp - c); v = rawV + (pa <= pb && pa <= pc ? a : pb <= pc ? b : c); }
      out[dst + x] = v & 255;
    }
  }
  const rgb = (x, y) => { const i = y * stride + x * ch; return [out[i] / 255, out[i + 1] / 255, out[i + 2] / 255]; };
  const lum = (x, y) => { const i = y * stride + x * ch; return (0.2126 * out[i] + 0.7152 * out[i + 1] + 0.0722 * out[i + 2]) / 255; };
  return { w, h, rgb, lum };
}

const st = (a) => { const s = a.slice().sort((x, y) => x - y); const q = (p) => s[Math.min(s.length - 1, Math.floor(p * (s.length - 1)))]; return { mean: a.reduce((x, y) => x + y, 0) / a.length, p05: q(0.05), p50: q(0.5), p95: q(0.95), min: s[0], max: s[s.length - 1] }; };

function profileOf(img, fr = { x0: 0.05, x1: 0.95, y0: 0.12, y1: 0.90 }) {
  const x0 = Math.round(img.w * fr.x0), x1 = Math.round(img.w * fr.x1), y0 = Math.round(img.h * fr.y0), y1 = Math.round(img.h * fr.y1);
  const all = []; const prof = []; const rgb = [0, 0, 0];
  for (let x = x0; x < x1; x++) { let s = 0, n = 0; for (let y = y0; y < y1; y += 2) { const l = img.lum(x, y); s += l; n++; all.push(l); const c = img.rgb(x, y); rgb[0] += c[0]; rgb[1] += c[1]; rgb[2] += c[2]; } prof.push(s / n); }
  return { all, prof, rgb: rgb.map((v) => v / (all.length)) };
}

const browser = await puppeteer.launch({
  executablePath: CHROME, headless: 'new',
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--enable-unsafe-webgpu', '--enable-features=Vulkan', '--use-angle=d3d11', '--hide-scrollbars', '--force-device-scale-factor=1', '--window-size=1600,900']
});
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1600, height: 900, deviceScaleFactor: 1 });
  const logs = [];
  page.on('console', (m) => logs.push('[' + m.type() + '] ' + m.text()));
  await page.goto(URL, { waitUntil: 'load', timeout: 60000 });
  await page.waitForFunction(() => window.__mat && (window.__mat.ok === true || window.__mat.stage === 'error'), { timeout: 90000 });
  const rect = await page.evaluate(() => window.__mat.probe.curtain());
  console.log('curtain clip: ' + JSON.stringify(rect));

  async function shot(uBack, color, file) {
    await page.evaluate(async ([s, c]) => {
      const d = window.__mat.dbg;
      d.uBackStrength.value = s;
      d.curtainMat.color.setHex(c);
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    }, [uBack, color]);
    await new Promise((r) => setTimeout(r, 260));
    const path = DIR + file;
    await page.screenshot({ path, clip: rect });
    const img = decodePNG(fs.readFileSync(path));
    const { all, prof, rgb } = profileOf(img);
    const S = st(all), P = st(prof);
    const B = [];
    for (let i = 0; i < 64; i++) { const a = Math.floor(i * prof.length / 64), b = Math.floor((i + 1) * prof.length / 64); B.push(prof.slice(a, b).reduce((s, v) => s + v, 0) / (b - a)); }
    const mx = Math.max(...B), mn = Math.min(...B);
    let peaks = 0;
    for (let i = 2; i < B.length - 2; i++) if (B[i] > B[i - 2] && B[i] > B[i + 2] && B[i] > mx * 0.35) peaks++;
    console.log(`\n== uBack=${uBack} color=#${color.toString(16).padStart(6, '0')}  (${file}) ==`);
    console.log(`  mean=${S.mean.toFixed(3)} p05=${S.p05.toFixed(3)} p50=${S.p50.toFixed(3)} p95=${S.p95.toFixed(3)}   RGB≈(${rgb.map((v) => v.toFixed(3)).join(', ')})`);
    console.log(`  column-profile min=${mn.toFixed(3)} max=${mx.toFixed(3)} band-contrast=${(mx / Math.max(mn, 1e-4)).toFixed(2)} peaks=${peaks}`);
    console.log('  ' + B.map((v) => ' .:-=+*#%@'[Math.min(9, Math.round((v - mn) / Math.max(mx - mn, 1e-4) * 9))]).join(''));
    return S;
  }

  const base = await shot(0.0, 0x3a352b, '_probe_back0.png');
  console.log('\n[uBack=0 baseline] mean=' + base.mean.toFixed(3) + ' p50=' + base.p50.toFixed(3));
  await shot(1.7, 0x3a352b, '_probe_back17.png');
  await shot(1.0, 0x14120e, '_probe_sweep_a.png');
  await shot(0.85, 0x1c1913, '_probe_sweep_b.png');
  await shot(1.2, 0x2a2620, '_probe_sweep_c.png');
  if (logs.length) console.log('\n--- console ---\n' + logs.slice(0, 12).join('\n'));
} finally {
  await browser.close();
}
