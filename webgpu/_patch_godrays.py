import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# 1) import
old_imp = "import { smaa } from 'three/addons/tsl/display/SMAANode.js';"
assert old_imp in s
s = s.replace(old_imp, old_imp + "\nimport { godrays } from 'three/addons/tsl/display/GodraysNode.js';", 1)

# 2) 后处理链加体积光
old_chain = """const scenePass = pass(scene, camera);
const baseColor = scenePass.getTextureNode('output');
let finalNode = baseColor.add(bloom(baseColor, 0.20, 0.62, 2.6));
finalNode = smaa(finalNode);"""
assert old_chain in s, 'post chain not found'
new_chain = """const scenePass = pass(scene, camera);
const baseColor = scenePass.getTextureNode('output');
const sceneDepth = scenePass.getTextureNode('depth');

// 体积光：屏幕空间 raymarch，沿太阳方向积分空气散射。
// 前提是完整阴影链路（renderer.shadowMap.enabled、物体 cast/receive、主光 castShadow）
const godraysPass = godrays(sceneDepth, camera, sun);
const godraysColor = godraysPass.getTextureNode();

let finalNode = baseColor.add(bloom(baseColor, 0.20, 0.62, 2.6));
finalNode = finalNode.add(godraysColor.mul(0.85));
finalNode = smaa(finalNode);"""
s = s.replace(old_chain, new_chain, 1)

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK', len(s))
