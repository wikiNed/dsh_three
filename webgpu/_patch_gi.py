import io, re, sys

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# ---------- 1. TSL imports ----------
old_imp = "import { pass } from 'three/tsl';"
new_imp = """import {
  pass, Fn, int, instanceIndex, storage, uniform, vec4, vec3, float, Loop,
  min, max, abs, select, sign, dot, mix, clamp, floor, sqrt, cos, sin,
  positionWorld, normalWorld, diffuseContribution, BRDF_Lambert
} from 'three/tsl';"""
assert old_imp in s, 'tsl import anchor missing'
s = s.replace(old_imp, new_imp, 1)

# ---------- 2. GI module, inserted right before the material block ----------
anchor = """setProgress(0.96, '生成纹理');
await buildAllTextures();
setProgress(1.0, '材质');

const M = {"""
assert anchor in s, 'material anchor missing'

GI = r"""
/* ============================================================
   1c. GPU 辐照度探针场 —— r187 ComputeNode 实时 GI
   每个探针 = 一条 compute invocation；3 轮 dispatch 迭代出
   「直接光 + 2 次间接反弹」。材质侧在 indirectDiffuse 里叠加。
   ============================================================ */
const GI = {
  GX: 10, GY: 6, GZ: 8, NUM_DIRS: 128, BOUNCE: 3, WG: 64,
  MIN: [-3.75, 0.40, -2.72], MAX: [3.75, 2.85, 2.72],
  SUN_POS: [10.8, 4.35, 7.9], SUN_TARGET: [0, 1.05, 0],
  SUN_COLOR: [1.0, 0.84, 0.63], SUN_I: 4.2,
  SKY_UP: [0.55, 0.70, 0.95], SKY_DN: [0.10, 0.09, 0.08], SKY_I: 0.85,
  MIN_HIT_T: 0.06, GAIN: 1.0,
};
const NPROBE = GI.GX * GI.GY * GI.GZ;
const GOLDEN = Math.PI * (3 - Math.sqrt(5));
const PSTEP = [
  (GI.MAX[0] - GI.MIN[0]) / (GI.GX - 1),
  (GI.MAX[1] - GI.MIN[1]) / (GI.GY - 1),
  (GI.MAX[2] - GI.MIN[2]) / (GI.GZ - 1),
];

// 场景 AABB：同时是 compute 的求交体。必须与可见几何严格一致，
// 否则会出现"看得见但挡不住光"或反之的漏光。
const GI_BOXES = [
  { name: 'floor',      min: [-4.303, -0.200, -3.153], max: [ 4.303,  0.000,  3.153], color: 0x8f6b4a },
  { name: 'ceil',       min: [-4.303,  3.100, -3.153], max: [ 4.303,  3.300,  3.153], color: 0xd8d2c8 },
  { name: 'wallW',      min: [-4.200,  0.000, -3.156], max: [-4.000,  3.212,  3.156], color: 0xb9b2a4 },
  { name: 'wallN',      min: [-4.306,  0.000, -3.200], max: [ 4.306,  3.212, -3.000], color: 0xb9b2a4 },
  { name: 'wallS',      min: [-4.306,  0.000,  3.000], max: [ 4.306,  3.212,  3.200], color: 0xb9b2a4 },
  { name: 'wallE-low',  min: [ 4.000,  0.000, -3.156], max: [ 4.200,  0.926,  3.156], color: 0xb9b2a4 },
  { name: 'wallE-high', min: [ 4.000,  2.620, -3.156], max: [ 4.200,  3.006,  3.156], color: 0xb9b2a4 },
  { name: 'wallE-n',    min: [ 4.000,  0.914, -3.000], max: [ 4.200,  2.626, -1.550], color: 0xb9b2a4 },
  { name: 'wallE-s',    min: [ 4.000,  0.914,  1.550], max: [ 4.200,  2.626,  3.000], color: 0xb9b2a4 },
  { name: 'sofaSeat',   min: [-3.075,  0.130, -1.580], max: [-0.725,  0.470, -0.660], color: 0x8e8371 },
  { name: 'sofaBack',   min: [-3.075,  0.360, -1.620], max: [-0.725,  0.880, -1.460], color: 0x8e8371 },
  { name: 'sofaArmL',   min: [-3.080,  0.450, -1.580], max: [-2.920,  0.750, -0.660], color: 0x8e8371 },
  { name: 'sofaArmR',   min: [-0.880,  0.450, -1.580], max: [-0.720,  0.750, -0.660], color: 0x8e8371 },
  { name: 'tableTop',   min: [-2.550,  0.415,  0.060], max: [-1.250,  0.465,  0.780], color: 0x6b4a30 },
  { name: 'tableBase',  min: [-2.500,  0.020,  0.110], max: [-1.300,  0.420,  0.730], color: 0x3a3630 },
  { name: 'shelfBack',  min: [ 0.690,  0.000, -2.990], max: [ 2.910,  2.380, -2.950], color: 0x3a3630 },
  { name: 'shelfWood',  min: [ 0.690,  0.000, -2.950], max: [ 2.910,  2.380, -2.620], color: 0x6b4a30 },
  { name: 'lampShade',  min: [-0.790,  1.470, -2.540], max: [-0.310,  1.770, -2.060], color: 0xe4d8c0 },
  { name: 'sideTable',  min: [-2.680,  0.000,  0.070], max: [-2.220,  0.485,  0.530], color: 0x6b4a30 },
  { name: 'tableShade', min: [-2.610,  0.500,  0.140], max: [-2.290,  0.700,  0.460], color: 0xe4d8c0 },
  { name: 'plantPot',   min: [ 2.950,  0.000,  0.900], max: [ 3.250,  0.300,  1.200], color: 0x3a3630 },
];
const GI_BOXN = GI_BOXES.length;

const bufGI_A = new THREE.StorageBufferAttribute(new Float32Array(NPROBE * 4), 4);
const bufGI_B = new THREE.StorageBufferAttribute(new Float32Array(NPROBE * 4), 4);
const giReadA  = storage(bufGI_A, 'vec4').toReadOnly();
const giWriteA = storage(bufGI_A, 'vec4');
const giReadB  = storage(bufGI_B, 'vec4').toReadOnly();
const giWriteB = storage(bufGI_B, 'vec4');

const uBMin = [], uBMax = [], uBAlb = [];
for (const b of GI_BOXES) {
  uBMin.push(uniform(new THREE.Vector4(b.min[0], b.min[1], b.min[2], 0)));
  uBMax.push(uniform(new THREE.Vector4(b.max[0], b.max[1], b.max[2], 0)));
  const c = new THREE.Color(b.color);
  uBAlb.push(uniform(new THREE.Vector4(c.r, c.g, c.b, 0)));
}
const uSunDir = uniform(new THREE.Vector3(...GI.SUN_POS).sub(new THREE.Vector3(...GI.SUN_TARGET)).normalize());
const uSunCol = uniform(new THREE.Vector3(...GI.SUN_COLOR).multiplyScalar(GI.SUN_I));
const uSkyUp  = uniform(new THREE.Vector3(...GI.SKY_UP).multiplyScalar(GI.SKY_I));
const uSkyDn  = uniform(new THREE.Vector3(...GI.SKY_DN).multiplyScalar(GI.SKY_I));
const uGIOn   = uniform(1.0);
const uGIGain = uniform(GI.GAIN);
if (QS.has('nogi')) uGIOn.value = 0.0;

const TINY = vec3(1e-7, 1e-7, 1e-7);
const BIGF = float(1e9);

/** 最近命中：JS 展开 GI_BOXN 次 AABB slab 求交 */
function buildClosestHit(ro, rd) {
  const inv = vec3(1, 1, 1).div(rd.add(TINY));
  const tBest = BIGF.toVar('tBest');
  const nBest = vec3(0, 1, 0).toVar('nBest');
  const aBest = vec3(0).toVar('aBest');
  for (let i = 0; i < GI_BOXN; i++) {
    const bmin = uBMin[i].xyz, bmax = uBMax[i].xyz, alb = uBAlb[i].xyz;
    const t0 = bmin.sub(ro).mul(inv), t1 = bmax.sub(ro).mul(inv);
    const lo = min(t0, t1), hi = max(t0, t1);
    const tNear = max(max(lo.x, lo.y), lo.z);
    const tFar  = min(min(hi.x, hi.y), hi.z);
    const ok = tFar.greaterThanEqual(max(tNear, 0.0)).and(tFar.greaterThan(0.0));
    const tHit = select(ok, select(tNear.greaterThan(0.0), tNear, tFar), BIGF);
    const closer = tHit.lessThan(tBest);
    const hp   = ro.add(rd.mul(tHit));
    const cen  = bmin.add(bmax).mul(0.5);
    const half = max(bmax.sub(bmin).mul(0.5), vec3(1e-4, 1e-4, 1e-4));
    const q    = hp.sub(cen).div(half);
    const aq   = abs(q);
    const mx   = max(max(aq.x, aq.y), aq.z);
    const nrm  = vec3(
      select(aq.x.equal(mx), sign(q.x), float(0.0)),
      select(aq.y.equal(mx), sign(q.y), float(0.0)),
      select(aq.z.equal(mx), sign(q.z), float(0.0))
    );
    tBest.assign(select(closer, tHit, tBest));
    nBest.assign(select(closer, nrm,  nBest));
    aBest.assign(select(closer, alb,  aBest));
  }
  return { t: tBest, n: nBest, alb: aBest };
}

/** 朝太阳方向的任意命中测试 */
function buildOccluded(ro, rd) {
  const inv = vec3(1, 1, 1).div(rd.add(TINY));
  const occ = float(0.0).toVar('occ');
  for (let i = 0; i < GI_BOXN; i++) {
    const bmin = uBMin[i].xyz, bmax = uBMax[i].xyz;
    const t0 = bmin.sub(ro).mul(inv), t1 = bmax.sub(ro).mul(inv);
    const lo = min(t0, t1), hi = max(t0, t1);
    const tNear = max(max(lo.x, lo.y), lo.z);
    const tFar  = min(min(hi.x, hi.y), hi.z);
    const ok = tFar.greaterThanEqual(max(tNear, 1e-4)).and(tFar.greaterThan(1e-4));
    occ.assign(max(occ, select(ok, float(1.0), float(0.0))));
  }
  return occ;
}

/** 三线性采样探针场（compute 与 fragment 通用） */
function buildSampleFlux(field, p) {
  const g = vec3(
    p.x.sub(GI.MIN[0]).div(PSTEP[0]),
    p.y.sub(GI.MIN[1]).div(PSTEP[1]),
    p.z.sub(GI.MIN[2]).div(PSTEP[2])
  );
  const gc = clamp(g, vec3(0.0), vec3(GI.GX - 1, GI.GY - 1, GI.GZ - 1));
  const f  = gc.sub(floor(gc)).toVar('f');
  const ix = min(int(floor(gc.x)), GI.GX - 2);
  const iy = min(int(floor(gc.y)), GI.GY - 2);
  const iz = min(int(floor(gc.z)), GI.GZ - 2);
  const SX = GI.GX, SXY = GI.GX * GI.GY;
  const i000 = ix.add(iy.mul(SX)).add(iz.mul(SXY));
  const c000 = field.element(i000).xyz;
  const c100 = field.element(i000.add(1)).xyz;
  const c010 = field.element(i000.add(SX)).xyz;
  const c110 = field.element(i000.add(SX).add(1)).xyz;
  const c001 = field.element(i000.add(SXY)).xyz;
  const c101 = field.element(i000.add(SXY).add(1)).xyz;
  const c011 = field.element(i000.add(SXY).add(SX)).xyz;
  const c111 = field.element(i000.add(SXY).add(SX).add(1)).xyz;
  const c00 = mix(c000, c100, f.x), c10 = mix(c010, c110, f.x);
  const c01 = mix(c001, c101, f.x), c11 = mix(c011, c111, f.x);
  return mix(mix(c00, c10, f.y), mix(c01, c11, f.y), f.z).toVar('sampFlux');
}

function buildComputeKernel(inField, outField) {
  return Fn(() => {
    const pid = int(instanceIndex);
    const ix = pid.mod(GI.GX);
    const iy = pid.div(GI.GX).mod(GI.GY);
    const iz = pid.div(GI.GX * GI.GY);
    const wp = vec3(
      float(ix).mul(PSTEP[0]).add(GI.MIN[0]),
      float(iy).mul(PSTEP[1]).add(GI.MIN[1]),
      float(iz).mul(PSTEP[2]).add(GI.MIN[2])
    );
    const prevE = buildSampleFlux(inField, wp).mul(0.25);
    const flux = vec3(0.0).toVar('flux');
    const wgt = float(4.0 * Math.PI / GI.NUM_DIRS);
    const invPi = float(1.0 / Math.PI);
    Loop(GI.NUM_DIRS, ({ i }) => {
      const fi = float(i).add(0.5);
      const yy = float(1.0).sub(fi.mul(2.0 / GI.NUM_DIRS));
      const rr = sqrt(max(float(1.0).sub(yy.mul(yy)), float(0.0)));
      const phi = fi.mul(GOLDEN);
      const dir = vec3(cos(phi).mul(rr), yy, sin(phi).mul(rr));
      const hit = buildClosestHit(wp, dir);
      const dist = hit.t;
      const seesSurface = dist.lessThan(1e8).and(dist.greaterThan(GI.MIN_HIT_T));
      const ndl = max(dot(hit.n, uSunDir), float(0.0));
      const hp  = wp.add(dir.mul(dist));
      const occ = buildOccluded(hp.add(hit.n.mul(0.03)), uSunDir);
      const sunE = uSunCol.mul(ndl).mul(occ.oneMinus());
      const surfL = hit.alb.mul(sunE.add(prevE)).mul(invPi);
      const skyL  = mix(uSkyDn, uSkyUp, yy.mul(0.5).add(0.5).clamp());
      const Li = select(seesSurface, surfL, skyL);
      flux.addAssign(Li.mul(wgt));
    });
    outField.element(pid).assign(vec4(flux, 1.0));
  })();
}

const kernelGI_AB = buildComputeKernel(giReadA, giWriteB).compute(NPROBE, [GI.WG]);
const kernelGI_BA = buildComputeKernel(giReadB, giWriteA).compute(NPROBE, [GI.WG]);

function buildResetKernel(outField) {
  return Fn(() => {
    outField.element(int(instanceIndex)).assign(vec4(0.0, 0.0, 0.0, 0.0));
  })().compute(NPROBE, [GI.WG]);
}
const kernelGI_rstA = buildResetKernel(giWriteA);
const kernelGI_rstB = buildResetKernel(giWriteB);

/** 材质侧采样点：沿法线抬高 5cm，避免落在盒面上被 clamp 到边界 */
const giSamplePos = positionWorld.add(normalWorld.mul(0.05));
const giFlux = buildSampleFlux(giReadB, giSamplePos);
const giIrr  = giFlux.mul(0.25).mul(uGIGain);

class GILightingModel extends THREE.PhysicalLightingModel {
  indirectDiffuse(builder) {
    super.indirectDiffuse(builder);
    const { reflectedLight } = builder.context;
    const lambert = BRDF_Lambert({ diffuseColor: diffuseContribution });
    reflectedLight.indirectDiffuse.addAssign(vec4(lambert.mul(giIrr).mul(uGIOn), 0.0));
  }
}
/** 必须用材质子类：覆盖实例方法时 setupLightingModel 不会进原型链 */
class GIMaterial extends THREE.MeshStandardNodeMaterial {
  setupLightingModel() { return new GILightingModel(); }
}

let giBakes = 0;
async function bakeGI(tag) {
  const t0 = performance.now();
  await renderer.computeAsync(kernelGI_rstA);
  await renderer.computeAsync(kernelGI_rstB);
  await renderer.computeAsync(kernelGI_AB);
  await renderer.computeAsync(kernelGI_BA);
  await renderer.computeAsync(kernelGI_AB);
  await renderer.backend.device.queue.onSubmittedWorkDone();
  giBakes++;
  console.log('[gi] bake#' + giBakes + (tag ? ' ' + tag : '') + ' ' + (performance.now() - t0).toFixed(1) + 'ms · probes=' + NPROBE + ' boxes=' + GI_BOXN);
}
window.__bakeGI = bakeGI;

setProgress(0.96, '生成纹理');
await buildAllTextures();
setProgress(1.0, '材质');

const M = {"""

s = s.replace(anchor, GI, 1)

# ---------- 3. materials -> GIMaterial ----------
n_mat = s.count('new THREE.MeshStandardNodeMaterial(')
s = s.replace('new THREE.MeshStandardNodeMaterial(', 'new GIMaterial(')
print('materials converted:', n_mat)

# ---------- 4. bake before first frame ----------
old_done = "setProgress(1.0, '完成');\nawait nextFrame();"
new_done = """setProgress(1.0, '完成');
await nextFrame();

setProgress(0.98, '烘焙 GI 探针');
await nextFrame();
await bakeGI('init');"""
assert old_done in s
s = s.replace(old_done, new_done, 1)

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK size', len(s))
