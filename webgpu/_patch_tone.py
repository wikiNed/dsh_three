import io, re

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# 1) 环境光强度：1.35 是当初环境贴图"太暗"时补上来的，现在拼着材质默认 envMapIntensity=1.0
#    已经过强，导致墙面/沙发/地毯整体发白
old_env = 'scene.environmentIntensity = 1.35;'
assert old_env in s, 'environmentIntensity not found'
s = s.replace(old_env, 'scene.environmentIntensity = 0.62;', 1)

# 2) 布料基础色 196/186/170 -> 150/140/124（真实布艺沙发的 sRGB 区间）
old_fab = """    out.r = clamp(196 * lum, 0, 255);
    out.g = clamp(186 * lum, 0, 255);
    out.b = clamp(170 * lum, 0, 255);"""
assert old_fab in s, 'fabric colors not found'
new_fab = """    out.r = clamp(150 * lum, 0, 255);
    out.g = clamp(140 * lum, 0, 255);
    out.b = clamp(124 * lum, 0, 255);"""
s = s.replace(old_fab, new_fab, 1)

# 3) 地毯基础色 176/168/154 -> 138/128/112
old_rug = None
i = s.find('function buildRugTexture')
j = s.find('function buildWalnutTexture')
seg = s[i:j]
m = re.search(r"out\.r = clamp\(176 \* lum, 0, 255\);\s*out\.g = clamp\(168 \* lum, 0, 255\);\s*out\.b = clamp\(154 \* lum, 0, 255\);", seg)
if m:
    seg2 = seg.replace(m.group(0),
        "out.r = clamp(138 * lum, 0, 255);\n    out.g = clamp(128 * lum, 0, 255);\n    out.b = clamp(112 * lum, 0, 255);", 1)
    s = s[:i] + seg2 + s[j:]
    print('rug colors patched')
else:
    print('WARN: rug colors pattern not matched')
    print(seg[:600])

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK', len(s))
