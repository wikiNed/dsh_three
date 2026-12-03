import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# ---------- 1. 家具段重构：把沙发 / 茶几 / 绿植各收进一个 Group ----------
old = """// 沙发：坐垫 + 靠背 + 两扶手
box(2.35, 0.34, 0.92, -1.90, 0.30, -1.12, M.fabric);
box(2.35, 0.52, 0.16, -1.90, 0.62, -1.54, M.fabric);
box(0.16, 0.30, 0.92, -0.80, 0.60, -1.12, M.fabric);
box(0.16, 0.30, 0.92, -3.00, 0.60, -1.12, M.fabric);

// 茶几
box(1.30, 0.05, 0.72, -1.90, 0.44, 0.42, M.wood);
box(1.20, 0.40, 0.62, -1.90, 0.22, 0.42, M.dark);"""

new = """/* 可拖拽家具：每个家具一个 Group。
   拖动时 Group 整体平移，同时把 GI 探针场里对应的 AABB 一起平移并重烘，
   否则会出现"家具挪走了、地上的影子光斑还留在原地"的错位。 */
const MOVABLES = [];
function regroup(name, meshes, boxIdx) {
  const g = new THREE.Group();
  for (const m of meshes) { ROOT.remove(m); g.add(m); }
  ROOT.add(g);
  const base = boxIdx.map(i => ({
    min: GI_BOXES[i].min.slice(), max: GI_BOXES[i].max.slice(),
  }));
  const e = { name, group: g, boxIdx, base };
  MOVABLES.push(e);
  return e;
}

// 沙发：坐垫 + 靠背 + 两扶手
regroup('沙发', [
  box(2.35, 0.34, 0.92, -1.90, 0.30, -1.12, M.fabric),
  box(2.35, 0.52, 0.16, -1.90, 0.62, -1.54, M.fabric),
  box(0.16, 0.30, 0.92, -0.80, 0.60, -1.12, M.fabric),
  box(0.16, 0.30, 0.92, -3.00, 0.60, -1.12, M.fabric),
], [9, 10, 11, 12]);

// 茶几
regroup('茶几', [
  box(1.30, 0.05, 0.72, -1.90, 0.44, 0.42, M.wood),
  box(1.20, 0.40, 0.62, -1.90, 0.22, 0.42, M.dark),
], [13, 14]);"""

assert old in s, 'sofa/table block not found'
s = s.replace(old, new, 1)

# ---------- 2. 绿植也收进 Group ----------
old2 = """// 一盆绿植
box(0.30, 0.30, 0.30, 3.10, 0.15, 1.05, M.dark);
for (let i = 0; i < 7; i++) {
  const leaf = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.55, 0.22), M.fabric);
  const a = (i / 7) * Math.PI * 2;
  leaf.position.set(3.10 + Math.cos(a) * 0.12, 0.55 + i * 0.03, 1.05 + Math.sin(a) * 0.12);
  leaf.rotation.set(0.2 * Math.cos(a), a, 0.25 * Math.sin(a));
  leaf.castShadow = true;
  ROOT.add(leaf);
}"""

new2 = """// 一盆绿植
const plantParts = [box(0.30, 0.30, 0.30, 3.10, 0.15, 1.05, M.dark)];
for (let i = 0; i < 7; i++) {
  const leaf = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.55, 0.22), M.fabric);
  const a = (i / 7) * Math.PI * 2;
  leaf.position.set(3.10 + Math.cos(a) * 0.12, 0.55 + i * 0.03, 1.05 + Math.sin(a) * 0.12);
  leaf.rotation.set(0.2 * Math.cos(a), a, 0.25 * Math.sin(a));
  leaf.castShadow = true;
  ROOT.add(leaf);
  plantParts.push(leaf);
}
regroup('绿植', plantParts, [20]);"""

assert old2 in s, 'plant block not found'
s = s.replace(old2, new2, 1)

# ---------- 3. 拖拽交互，插在相机控制段之后 ----------
anchor = """/* ============================================================
   7. 后处理（TSL 节点链）
   ============================================================ */"""
assert anchor in s

drag = """/* ============================================================
   6b. 家具拖拽 —— 左键拖动家具，松手后重烘 GI
   拖动过程中不重烘（单次 3 轮约 30–60ms，逐帧会掉帧），
   松手时统一烘一次；阴影贴图是逐帧更新的，所以拖动时影子会跟着走。
   ============================================================ */
const raycaster = new THREE.Raycaster();
const pointerNDC = new THREE.Vector2();
const dragPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
const hitPoint = new THREE.Vector3();
let dragging = null;
let dragStartHit = new THREE.Vector3();
let dragStartPos = new THREE.Vector3();
let giDirty = false;
const ROOM_BOUND = { x0: -3.6, x1: 3.6, z0: -2.6, z1: 2.6 };

function pointerFromEvent(ev) {
  pointerNDC.set(
    (ev.clientX / innerWidth) * 2 - 1,
    -(ev.clientY / innerHeight) * 2 + 1
  );
  raycaster.setFromCamera(pointerNDC, camera);
}

/** 把某个可动家具的 AABB 按位移平移到探针场里 */
function syncBoxes(entry, dx, dz) {
  entry.boxIdx.forEach((bi, k) => {
    const b = GI_BOXES[bi];
    const b0 = entry.base[k];
    b.min[0] = b0.min[0] + dx; b.max[0] = b0.max[0] + dx;
    b.min[2] = b0.min[2] + dz; b.max[2] = b0.max[2] + dz;
    uBMin[bi].value.set(b.min[0], b.min[1], b.min[2], 0.0);
    uBMax[bi].value.set(b.max[0], b.max[1], b.max[2], 0.0);
  });
}

function onPointerDown(ev) {
  if (ev.button !== 0) return;
  pointerFromEvent(ev);
  const hit = raycaster.intersectObjects(MOVABLES.map(e => e.group), true)[0];
  if (!hit) return;
  let node = hit.object;
  while (node && !MOVABLES.some(e => e.group === node)) node = node.parent;
  if (!node) return;
  dragging = MOVABLES.find(e => e.group === node);
  dragPlane.constant = 0;
  raycaster.ray.intersectPlane(dragPlane, dragStartHit);
  dragStartPos.copy(dragging.group.position);
  controls.enabled = false;
  document.body.style.cursor = 'grabbing';
  ev.preventDefault();
}

function onPointerMove(ev) {
  if (!dragging) return;
  pointerFromEvent(ev);
  if (!raycaster.ray.intersectPlane(dragPlane, hitPoint)) return;
  let nx = dragStartPos.x + (hitPoint.x - dragStartHit.x);
  let nz = dragStartPos.z + (hitPoint.z - dragStartHit.z);
  // 夹在房间里，别把沙发拖进墙里
  nx = Math.min(ROOM_BOUND.x1, Math.max(ROOM_BOUND.x0, nx));
  nz = Math.min(ROOM_BOUND.z1, Math.max(ROOM_BOUND.z0, nz));
  dragging.group.position.set(nx, 0, nz);
  syncBoxes(dragging, nx, nz);
  giDirty = true;
}

async function onPointerUp() {
  if (!dragging) return;
  const name = dragging.name;
  dragging = null;
  controls.enabled = true;
  document.body.style.cursor = '';
  if (giDirty) {
    giDirty = false;
    const t0 = performance.now();
    await bakeGI('drag:' + name);
    console.log('[gi] rebaked after moving ' + name + ' in ' + (performance.now() - t0).toFixed(0) + 'ms');
  }
}

renderer.domElement.addEventListener('pointerdown', onPointerDown);
addEventListener('pointermove', onPointerMove);
addEventListener('pointerup', onPointerUp);
addEventListener('pointercancel', onPointerUp);

/* ============================================================
   7. 后处理（TSL 节点链）
   ============================================================ */"""

s = s.replace(anchor, drag, 1)

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK', len(s))
