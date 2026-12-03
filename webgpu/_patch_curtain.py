import io, re

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# 1) 插入 makeCurtainGeometry（放在 box() 定义之前）
anchor = 'function box(w, h, d, x, y, z, mat, cast = true, recv = true) {'
assert anchor in s, 'box() not found'
fn = """// 窗帘几何：平面按正弦褶皱做顶点位移，再在两侧收拢（从 WebGL 版移植）
// folds 是褶皱数、amp 是褶皱振幅、seed 让两块窗帘的褶皱相位错开
function makeCurtainGeometry(w, h, segX, segY, folds, amp, seed) {
  const geo = new THREE.PlaneGeometry(w, h, segX, segY);
  const pos = geo.attributes.position;
  const v = new THREE.Vector3();
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    const u = (v.x / w) + 0.5;
    const t = (v.y / h) + 0.5;
    const fold = Math.sin(u * Math.PI * 2 * folds + seed) * amp;
    const fold2 = Math.sin(u * Math.PI * 2 * folds * 2.35 + 1.7 + seed) * amp * 0.35;
    const droop = Math.pow(1.0 - t, 1.6) * 0.02 * Math.sin(u * 23.0);
    pos.setZ(i, fold + fold2 + droop);
    const gather = smooth(0.0, 0.06, u) * smooth(1.0, 0.94, u);
    pos.setX(i, v.x * (0.86 + 0.14 * gather));
  }
  geo.computeVertexNormals();
  return geo;
}

"""
s = s.replace(anchor, fn + anchor, 1)

# 2) 在绿植 regroup 之后加窗帘
pat = re.compile(r"regroup\('[^']*', plantParts, \[20\]\);\n")
m = pat.search(s)
assert m, 'plant regroup not found'
curtain = """
/* ---- 窗帘：窗两侧收拢的布帘 + 金属杆 ---- */
{
  const railMat = M.metal;
  const rail = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 4.6, 16), railMat);
  rail.rotation.x = Math.PI / 2;
  rail.position.set(INNER.x1 - 0.20, 2.88, 0.05);
  rail.castShadow = true;
  ROOT.add(rail);
  [-2.25, 2.35].forEach((z) => {
    const knob = new THREE.Mesh(new THREE.SphereGeometry(0.026, 16, 12), railMat);
    knob.position.set(INNER.x1 - 0.20, 2.88, z);
    knob.castShadow = true;
    ROOT.add(knob);
  });

  // 窗帘用布料的副本，并单独提高纹理重复次数（褶皱上要看得见织纹）
  const curtainMat = M.fabric.clone();
  if (curtainMat.map) {
    curtainMat.map = curtainMat.map.clone();
    curtainMat.map.wrapS = curtainMat.map.wrapT = THREE.RepeatWrapping;
    curtainMat.map.repeat.set(3.2, 6.0);
    curtainMat.map.needsUpdate = true;
  }

  const mkCurtain = (z, w, foldSeed) => {
    const h = 2.84;
    const geo = makeCurtainGeometry(w, h, 40, 24, 3.0, 0.055, foldSeed);
    const mesh = new THREE.Mesh(geo, curtainMat);
    mesh.rotation.y = -Math.PI / 2;
    mesh.position.set(INNER.x1 - 0.235, h / 2 + 0.03, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    ROOT.add(mesh);
  };
  mkCurtain(-2.36, 0.52, 0.6);
  mkCurtain(1.56, 0.34, 2.3);
}

"""
s = s[:m.end()] + curtain + s[m.end():]

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK', len(s))
