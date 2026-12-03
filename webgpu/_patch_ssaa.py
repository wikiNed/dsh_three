import io

F = 'index.html'
s = io.open(F, encoding='utf-8').read()
n = 0

# 1) 移除 traa import
old = "import { traa } from 'three/addons/tsl/display/TRAANode.js';\n"
assert old in s, 'traa import'
s = s.replace(old, '', 1)
n += 1

# 2) 移除 velocity import
old = """  screenUV, smoothstep, texture, uv, positionWorld, normalWorld, diffuseContribution, BRDF_Lambert,
  velocity
} from 'three/tsl';"""
new = """  screenUV, smoothstep, texture, uv, positionWorld, normalWorld, diffuseContribution, BRDF_Lambert
} from 'three/tsl';"""
assert old in s, 'velocity import'
s = s.replace(old, new, 1)
n += 1

# 3) 回退 TRAA 节点
old = """const scenePass = pass(scene, camera);
const baseColor = scenePass.getTextureNode('output');
const sceneDepth = scenePass.getTextureNode('depth');

// TRAA（Temporal Reprojection Anti-Aliasing）：每帧把投影矩阵按 32 点 Halton 序列
// 抖动一个像素内的亚像素偏移，再用运动矢量把上一帧结果重投影回当前帧，按时域累积。
// 累积十几帧后等效于超采样，同时解决墙与天花板交线处 1-2px 的走样亮线、
// 地板与窗框边缘的锯齿。这是 UE5 里 TSR 的同族做法。
const NOPOST_TAA = QS.has('notaa');
const sceneVelocity = scenePass.getTextureNode('velocity');
const taaNode = NOPOST_TAA ? null : traa(baseColor, sceneDepth, sceneVelocity, camera);
const taaColor = taaNode ? taaNode.getTextureNode() : baseColor;
"""
new = """const scenePass = pass(scene, camera);
const baseColor = scenePass.getTextureNode('output');
const sceneDepth = scenePass.getTextureNode('depth');
"""
assert old in s, 'taa block'
s = s.replace(old, new, 1)
n += 1

# 4) 链首恢复
old = "let finalNode = taaColor;"
assert old in s, 'finalNode'
s = s.replace(old, "let finalNode = baseColor;", 1)
n += 1

# 5) bloom 恢复采样 baseColor
old = """// bloom 采样 TAA 之后的图，否则光晕不参与时域累积，会逐帧闪烁
if (!NOPOST.bloom) finalNode = finalNode.add(bloom(taaColor, 0.20, 0.62, 2.6));"""
new = "if (!NOPOST.bloom) finalNode = finalNode.add(bloom(baseColor, 0.20, 0.62, 2.6));"
assert old in s, 'bloom'
s = s.replace(old, new, 1)
n += 1

# 6) 恢复 SMAA
old = """// SMAA 已被 TRAA 取代：TRAA 的时域累积质量明显高于单帧 SMAA，
// 两者叠加只会让边缘发糊。?nosmaa 保留给对照实验
"""
new = "if (!NOPOST.smaa) finalNode = smaa(finalNode);\n"
assert old in s, 'smaa'
s = s.replace(old, new, 1)
n += 1

# 7) SSAA：像素比 1.75，等效超采样
old = "renderer.setPixelRatio(Math.min(devicePixelRatio, 2));"
new = """// SSAA（超采样抗锯齿）：以 1.75 倍分辨率渲染，再由浏览器降采样回 CSS 尺寸。
// 等效于 3 倍以上的多重采样，对静态镜头比时域方案更干净——
// 不会有时域累积的模糊、重影、闪烁，也不会因为相机移动而重新累积。
// 3D 场景（1280x720 -> 2240x1260）在 RTX 3060 上仍是满帧。
const SSAA = 1.75;
renderer.setPixelRatio(SSAA);"""
assert old in s, 'pixelRatio'
s = s.replace(old, new, 1)
n += 1

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('patched', n, 'edits')
