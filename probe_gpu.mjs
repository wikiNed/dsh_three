// WebGPU 环境探针：用本机 Chrome + 真实 GPU（不能走 SwiftShader）
import puppeteer from 'puppeteer-core';

const CHROME = process.env.CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const URL = process.env.URL || 'file:///E:/Codex/threejs_real/ds41/webgpu_probe.html';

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
  ],
});

try {
  const page = await browser.newPage();
  const logs = [];
  page.on('console', (m) => logs.push('[' + m.type() + '] ' + m.text()));
  page.on('pageerror', (e) => logs.push('[pageerror] ' + e.message));

  await page.goto(URL, { waitUntil: 'load', timeout: 30000 });
  await page.waitForFunction(
    () => document.getElementById('out') && /RESULT:/.test(document.getElementById('out').textContent),
    { timeout: 30000 }
  );
  const txt = await page.evaluate(() => document.getElementById('out').textContent);
  console.log(txt);
  if (logs.length) console.log('\n--- console ---\n' + logs.join('\n'));
} finally {
  await browser.close();
}
