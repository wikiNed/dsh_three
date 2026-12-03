import io
F = r"E:\Codex\threejs_real\ds41\webgpu\index.html"
s = io.open(F, encoding="utf-8").read()
s = s.replace("dot, mix, clamp, floor,", "dot, mix, clamp as clampN, floor,", 1)
s = s.replace("const gc = clamp(g, vec3(0.0), vec3(GI.GX - 1, GI.GY - 1, GI.GZ - 1));",
              "const gc = clampN(g, vec3(0.0), vec3(GI.GX - 1, GI.GY - 1, GI.GZ - 1));", 1)
s = s.replace("yy.mul(0.5).add(0.5).clamp()", "clampN(yy.mul(0.5).add(0.5), 0.0, 1.0)", 1)
io.open(F, "w", encoding="utf-8", newline="").write(s)
print("ok", len(s))
