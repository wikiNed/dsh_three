import io
F = r"E:\Codex\threejs_real\ds41\webgpu\index.html"
s = io.open(F, encoding="utf-8").read()

old = """/** 拖动中每帧都可以重新烘；4.2ms/次（warm），用 pending 标志防止并发提交 */
async function kickBake(tag) {
  if (giBakePending) return;
  giBakePending = true;
  try { await bakeGI(tag); } finally { giBakePending = false; }
}"""
new = """/** 拖动中每帧重烘：只提交 dispatch，不等待 GPU 完成。
    单次 GPU 计算约 4ms，远低于一帧预算，队列不会堆积；
    如果在这里 await onSubmittedWorkDone，主线程每帧会被拖住 10ms。 */
function kickBake() {
  renderer.computeAsync(kernelGI_rstA);
  renderer.computeAsync(kernelGI_rstB);
  renderer.computeAsync(kernelGI_AB);
  renderer.computeAsync(kernelGI_BA);
  renderer.computeAsync(kernelGI_AB);
}"""
assert old in s
s = s.replace(old, new, 1)

s = s.replace("  if (giDirty) {\n    giDirty = false;\n    await kickBake('drag:' + name);\n    console.log('[gi] rebaked after moving ' + name);\n  }",
              "  if (giDirty) {\n    giDirty = false;\n    kickBake();\n    console.log('[gi] rebaked after moving ' + name);\n  }", 1)
s = s.replace("  if (giDirty && !giBakePending) { giDirty = false; kickBake('drag'); }",
              "  if (giDirty) { giDirty = false; kickBake(); }", 1)

io.open(F, "w", encoding="utf-8", newline="").write(s)
print("ok", len(s))
