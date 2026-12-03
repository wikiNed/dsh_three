import io
import re
import sys

NEW = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(NEW, encoding='utf-8').read()

# --- 1. 渲染器初始化后：aniso + 生成纹理 ---
anchor = "app.appendChild(renderer.domElement);"
if anchor not in s:
    print('ERROR: anchor missing'); sys.exit(1)
s = s.replace(anchor, anchor + """

// 纹理各向异性（WebGPU 后端的 capabilities 未必有 getMaxAnisotropy，兜底 8）
let aniso = 8;
try { aniso = renderer.capabilities?.getMaxAnisotropy?.() ?? 8; } catch (_) { aniso = 8; }

// 生成全部程序化纹理（分帧让出主线程）
setProgress(0.10, 'weaving floorboards');
await buildAllTextures();
setProgress(0.32, 'materials');""", 1)

# --- 2. 材质改用程序化贴图 ---
old_mat = re.search(r"const M = \{\n(?:.*?\n)*?\};\n", s)
if not old_mat:
    print('ERROR: material block not found'); sys.exit(1)

new_mat = """const M = {
  floor: new THREE.MeshStandardNodeMaterial({
    map: TEX.floor.map, roughnessMap: TEX.floor.roughnessMap, normalMap: TEX.floor.normalMap,
    roughness: 1.0, metalness: 0.0, envMapIntensity: 0.55,
  }),
  wall: new THREE.MeshStandardNodeMaterial({
    map: TEX.wall.map, roughnessMap: TEX.wall.roughnessMap, normalMap: TEX.wall.normalMap,
    roughness: 1.0, metalness: 0.0, envMapIntensity: 0.35,
  }),
  ceil: new THREE.MeshStandardNodeMaterial({
    map: TEX.wall.map, roughness: 1.0, metalness: 0.0, color: 0xd2ccc2, envMapIntensity: 0.30,
  }),
  wood: new THREE.MeshStandardNodeMaterial({
    map: TEX.walnut.map, roughnessMap: TEX.walnut.roughnessMap, normalMap: TEX.walnut.normalMap,
    roughness: 1.0, metalness: 0.0,
  }),
  fabric: new THREE.MeshStandardNodeMaterial({
    map: TEX.fabric.map, roughnessMap: TEX.fabric.roughnessMap, normalMap: TEX.fabric.normalMap,
    roughness: 1.0, metalness: 0.0,
  }),
  dark: new THREE.MeshStandardNodeMaterial({ color: 0x3a3630, roughness: 0.72, metalness: 0.18 }),
  metal: new THREE.MeshStandardNodeMaterial({
    map: TEX.metal.map, roughnessMap: TEX.metal.roughnessMap, normalMap: TEX.metal.normalMap,
    roughness: 1.0, metalness: 1.0,
  }),
  sky: new THREE.MeshStandardNodeMaterial({ color: 0xffffff, roughness: 1.0, metalness: 0.0 }),
  lamp: new THREE.MeshStandardNodeMaterial({ color: 0xe4d8c0, roughness: 0.9, metalness: 0.0 }),
};
"""
s = s[:old_mat.start()] + new_mat + s[old_mat.end():]

io.open(NEW, 'w', encoding='utf-8', newline='').write(s)
print('patched, size', len(s))
