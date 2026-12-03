import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# 1) TSL import 增补
old = """  min, max, abs, select, sign, dot, mix, clamp as clampN, floor, sqrt, cos, sin,
  positionWorld, normalWorld, diffuseContribution, BRDF_Lambert
} from 'three/tsl';"""
new = """  min, max, abs, select, sign, dot, mix, clamp as clampN, floor, sqrt, cos, sin,
  screenUV, smoothstep, positionWorld, normalWorld, diffuseContribution, BRDF_Lambert
} from 'three/tsl';"""
assert old in s, 'tsl import not found'
s = s.replace(old, new, 1)

# 2) film import
old2 = "import { godrays } from 'three/addons/tsl/display/GodraysNode.js';"
assert old2 in s
s = s.replace(old2, old2 + "\nimport { film } from 'three/addons/tsl/display/FilmNode.js';", 1)

# 3) 后处理链：暗角 + 胶片颗粒
old3 = """let finalNode = baseColor.add(bloom(baseColor, 0.20, 0.62, 2.6));
finalNode = finalNode.add(godraysColor.mul(0.30));
finalNode = smaa(finalNode);"""
assert old3 in s, 'chain not found'
new3 = """let finalNode = baseColor.add(bloom(baseColor, 0.20, 0.62, 2.6));
finalNode = finalNode.add(godraysColor.mul(0.30));

// 暗角：屏幕中心 1.0，边缘压到 0.58。这层是"照片感"最廉价也最有效的一步
const vignette = float(1.0).sub(smoothstep(0.34, 0.88, screenUV.sub(0.5).length()).mul(0.42));
finalNode = finalNode.mul(vignette);

// 胶片颗粒：强度 0.045，接近 35mm 胶片在中等感光度下的噪声
finalNode = film(finalNode, float(0.045));

finalNode = smaa(finalNode);"""
s = s.replace(old3, new3, 1)

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK', len(s))
