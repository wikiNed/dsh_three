import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# 1) 新增叶片材质
old_leaf = "  lamp:   new GIMaterial({ color: 0xd8cbb0, roughness: 0.9,  metalness: 0.0 }),"
assert old_leaf in s
s = s.replace(old_leaf, old_leaf + """
  // 叶片：用程序化叶形贴图 + alphaTest。双面是因为叶片是单层平面
  leaf:   new GIMaterial({
    map: TEX.leaf, side: THREE.DoubleSide, transparent: true, alphaTest: 0.45,
    roughness: 0.62, metalness: 0.0,
  }),""", 1)

# 2) 绿植：盒子花盆 -> 圆柱陶瓷盆，白色方片叶 -> 螺旋排布的叶形平面
old_plant = """const plantParts = [box(0.30, 0.30, 0.30, 3.10, 0.15, 1.05, M.dark)];
for (let i = 0; i < 7; i++) {
  const leaf = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.55, 0.22), M.fabric);
  const a = (i / 7) * Math.PI * 2;
  leaf.position.set(3.10 + Math.cos(a) * 0.12, 0.55 + i * 0.03, 1.05 + Math.sin(a) * 0.12);
  leaf.rotation.set(0.2 * Math.cos(a), a, 0.25 * Math.sin(a));
  leaf.castShadow = true;
  ROOT.add(leaf);
  plantParts.push(leaf);
}"""
assert old_plant in s, 'plant block not found'
new_plant = """// 花盆：收口圆柱，比盒子更像真实花器
const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.13, 0.32, 28), M.dark);
pot.position.set(3.10, 0.16, 1.05);
pot.castShadow = true; pot.receiveShadow = true;
const plantParts = [pot];

// 叶片：单层平面 + 黄金角螺旋，向外张开并逐层抬高
const LEAF_N = 18;
for (let i = 0; i < LEAF_N; i++) {
  const leaf = new THREE.Mesh(new THREE.PlaneGeometry(0.11, 0.46), M.leaf);
  const a = i * 2.39996323;                 // 黄金角，避免叶片规则成圈
  const t = i / LEAF_N;
  const r = 0.03 + t * 0.24;
  const h = 0.34 + t * 0.62;
  leaf.position.set(3.10 + Math.cos(a) * r, h, 1.05 + Math.sin(a) * r);
  leaf.rotation.set(0.62 + t * 0.30, a, 0.30 * Math.sin(a * 1.7));
  leaf.castShadow = true;
  ROOT.add(leaf);
  plantParts.push(leaf);
}"""
s = s.replace(old_plant, new_plant, 1)

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK', len(s))
