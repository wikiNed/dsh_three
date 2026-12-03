import io
F = r"E:\Codex\threejs_real\ds41\webgpu\index.html"
s = io.open(F, encoding="utf-8").read()
s = s.replace("  const g = new THREE.Group();\n  for (const m of meshes) { ROOT.remove(m); g.add(m); }",
              "  const g = new THREE.Group();\n  g.name = name;\n  for (const m of meshes) { ROOT.remove(m); g.add(m); }", 1)
s = s.replace("window.__wgpu.THREE = THREE;",
              "window.__wgpu.THREE = THREE;\nwindow.__wgpu.MOVABLES = MOVABLES;\nwindow.__wgpu.bakeGI = bakeGI;", 1)
io.open(F, "w", encoding="utf-8", newline="").write(s)
print("ok", len(s))
