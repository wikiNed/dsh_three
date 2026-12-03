import io
F = r"E:\Codex\threejs_real\ds41\webgpu\index.html"
s = io.open(F, encoding="utf-8").read()

# 1. 加一个不并发触发重烘的入口
old = "let giDirty = false;"
new = """let giDirty = false;
let giBakePending = false;
/** 拖动中每帧都可以重新烘；4.2ms/次（warm），用 pending 标志防止并发提交 */
async function kickBake(tag) {
  if (giBakePending) return;
  giBakePending = true;
  try { await bakeGI(tag); } finally { giBakePending = false; }
}"""
assert old in s
s = s.replace(old, new, 1)

# 2. onPointerUp 里改用 kickBake（避免和 animate 竞争）
old2 = """  if (giDirty) {
    giDirty = false;
    const t0 = performance.now();
    await bakeGI('drag:' + name);
    console.log('[gi] rebaked after moving ' + name + ' in ' + (performance.now() - t0).toFixed(0) + 'ms');
  }"""
new2 = """  if (giDirty) {
    giDirty = false;
    await kickBake('drag:' + name);
    console.log('[gi] rebaked after moving ' + name);
  }"""
assert old2 in s
s = s.replace(old2, new2, 1)

# 3. 主循环里实时重烘
old3 = """  controls.update();
  if (!debugCam) clampCamera();
  postProcessing.render();"""
new3 = """  controls.update();
  if (!debugCam) clampCamera();
  // 拖动中实时重烘 GI：4.2ms 一次，远低于一帧预算，所以拖到哪间接光就跟到哪
  if (giDirty && !giBakePending) { giDirty = false; kickBake('drag'); }
  postProcessing.render();"""
assert old3 in s
s = s.replace(old3, new3, 1)

io.open(F, "w", encoding="utf-8", newline="").write(s)
print("ok", len(s))
