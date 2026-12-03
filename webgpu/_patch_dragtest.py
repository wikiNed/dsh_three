import io
F = r"E:\Codex\threejs_real\ds41\webgpu\drag_test.mjs"
s = io.open(F, encoding="utf-8").read()
s = s.replace("""  // 拖动：向右下拖 140px
  await page.mouse.move(before.x, before.y);
  await page.mouse.down();
  for (let i = 1; i <= 14; i++) {
    await page.mouse.move(before.x + i * 10, before.y + i * 2);
    await new Promise((r) => setTimeout(r, 18));
  }
  await page.mouse.up();""",
"""  // 拖动：向右下拖 140px，同时统计拖动期间的帧率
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
  console.log('drag fps = ' + fps.toFixed(1) + '  (' + (f1 - f0) + ' frames in ' + (Date.now() - tD) + 'ms)');""", 1)
s = s.replace("(rebake.some(l => /rebaked/.test(l)) ? 'PASS rebake' : 'FAIL rebake')",
              "(rebake.filter(l => /bake#/.test(l)).length > 1 ? 'PASS rebake x' + (rebake.filter(l => /bake#/.test(l)).length - 1) : 'FAIL rebake')", 1)
io.open(F, "w", encoding="utf-8", newline="").write(s)
print("ok")
