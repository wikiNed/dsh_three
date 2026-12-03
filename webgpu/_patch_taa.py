import io

F = 'index.html'
s = io.open(F, encoding='utf-8').read()
n = 0

# 1) TSL import 追加 velocity
old = """  screenUV, smoothstep, texture, uv, positionWorld, normalWorld, diffuseContribution, BRDF_Lambert
} from 'three/tsl';"""
new = """  screenUV, smoothstep, texture, uv, positionWorld, normalWorld, diffuseContribution, BRDF_Lambert,
  velocity
} from 'three/tsl';"""
assert old in s, 'tsl import'
s = s.replace(old, new, 1)
n += 1

# 2) import traa
old = "import { smaa } from 'three/addons/tsl/display/SMAANode.js';"
assert old in s, 'smaa import'
s = s.replace(old, old + "\nimport { traa } from 'three/addons/tsl/display/TRAANode.js';", 1)
n += 1

# 3) 关闭 MSAA
old = "const renderer = new THREE.WebGPURenderer({ antialias: true, alpha: false });"
new = """// antialias 必须关闭：TRAA 内部维护 HalfFloat 历史缓冲，MSAA 的多重采样
// 会让历史帧与当前帧的采样位置对不上，产生重影
const renderer = new THREE.WebGPURenderer({ antialias: false, alpha: false });"""
assert old in s, 'renderer'
s = s.replace(old, new, 1)
n += 1

# 4) 插入 TRAA 节点
old = """const scenePass = pass(scene, camera);
const baseColor = scenePass.getTextureNode('output');
const sceneDepth = scenePass.getTextureNode('depth');
"""
new = """const scenePass = pass(scene, camera);
const baseColor = scenePass.getTextureNode('output');
const sceneDepth = scenePass.getTextureNode('depth');

// TRAA（Temporal Reprojection Anti-Aliasing）：每帧把投影矩阵按 32 点 Halton 序列
// 抖动一个像素内的亚像素偏移，再用运动矢量把上一帧结果重投影回当前帧，按时域累积。
// 累积十几帧后等效于超采样，同时解决墙与天花板交线处 1-2px 的走样亮线、
// 地板与窗框边缘的锯齿。这是 UE5 里 TSR 的同族做法。
const NOPOST_TAA = QS.has('notaa');
const taaNode = NOPOST_TAA ? null : traa(baseColor, sceneDepth, velocity, camera);
const taaColor = taaNode ? taaNode.getTextureNode() : baseColor;
"""
assert old in s, 'scenePass block'
s = s.replace(old, new, 1)
n += 1

# 5) 链首换成 TAA 结果
old = "let finalNode = baseColor;"
assert old in s, 'finalNode init'
s = s.replace(old, "let finalNode = taaColor;", 1)
n += 1

# 6) bloom 采样 TAA 之后的图
old = "if (!NOPOST.bloom) finalNode = finalNode.add(bloom(baseColor, 0.20, 0.62, 2.6));"
new = """// bloom 采样 TAA 之后的图，否则光晕不参与时域累积，会逐帧闪烁
if (!NOPOST.bloom) finalNode = finalNode.add(bloom(taaColor, 0.20, 0.62, 2.6));"""
assert old in s, 'bloom'
s = s.replace(old, new, 1)
n += 1

# 7) 去掉 SMAA
old = "if (!NOPOST.smaa) finalNode = smaa(finalNode);\n"
new = """// SMAA 已被 TRAA 取代：TRAA 的时域累积质量明显高于单帧 SMAA，
// 两者叠加只会让边缘发糊。?nosmaa 保留给对照实验
"""
assert old in s, 'smaa call'
s = s.replace(old, new, 1)
n += 1

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('patched', n, 'edits')
