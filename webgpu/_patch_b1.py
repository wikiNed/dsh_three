import io, re

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()
n = 0
def sub(a, b, must=True):
    global s, n
    if a not in s:
        if must: raise SystemExit('NOT FOUND: ' + a[:80])
        return
    s = s.replace(a, b, 1); n += 1

# ---------- B1 环境光：0.36 时天花板与背光墙几乎是纯黑，真实室内白天不会这样 ----------
m = re.search(r'scene\.environmentIntensity = ([0-9.]+);', s)
assert m
sub(m.group(0), 'scene.environmentIntensity = 0.58;')

# ---------- B2 GI 增益：探针加了一档层数后单层能量略降，补回来 ----------
sub("  MIN_HIT_T: 0.06, GAIN: 1.55,", "  MIN_HIT_T: 0.06, GAIN: 1.80,")

# ---------- B3 曝光略提，把暗部从死黑拉起来 ----------
sub("renderer.toneMappingExposure = 0.72;", "renderer.toneMappingExposure = 0.78;")

# ---------- B4 天空：提高饱和度，现在偏"阴天灰白" ----------
sub("  SKY_UP: [0.55, 0.70, 0.95], SKY_DN: [0.10, 0.09, 0.08], SKY_I: 0.85,",
    "  SKY_UP: [0.42, 0.62, 1.00], SKY_DN: [0.12, 0.11, 0.10], SKY_I: 0.95,")

# ---------- B5 地板：整体明度稍抬，避免背光区成了黑褐色 ----------
sub("    let lum = 0.70 + 0.042 * ring + 0.035 * figure + 0.035 * streak - 0.030 * pores * (1.0 - ring)",
    "    let lum = 0.76 + 0.038 * ring + 0.030 * figure + 0.030 * streak - 0.026 * pores * (1.0 - ring)")

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('applied', n, 'edits')
