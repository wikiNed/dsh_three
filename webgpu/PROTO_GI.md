# three.js r187 · WebGPU Compute Shader 动态辐照度探针场

> 结论：**r187 的 `ComputeNode` 完全够做实时 GI 探针烘焙**。8×6×8 = 384 探针、每探针 128 条 fibonacci 方向射线、对 8 个 AABB 做 slab 求交 + 太阳阴影射线，**3 轮 dispatch（直接光 + 2 次间接反弹）单帧 GPU 时间 ≈ 2.2 ms**（首帧编译另计 ≈ 290–430 ms）。完全重烘（含 GPU 回读）总计 **≈ 6 ms**，移动物体后重新 dispatch 的视觉变化即时可见。

运行环境：Edge 158.0.4370.45（headless）+ WebGPU，three 0.187.0（unpkg importmap），`file://` 直开。

---

## 1. 怎么跑

```bash
cd E:/Codex/threejs_real/ds41/webgpu

# 交互页面（用 Edge 打开）
"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" proto_gi.html

# 自动化验收：截 5 张图 + 打印耗时/指标/console
node proto_gi.mjs                 # 输出到 ./shots/
node proto_gi.mjs ./my_shots      # 自定义输出目录
```

页面交互：
- `GI: ON/OFF` 切换是否把探针场叠加到 indirect diffuse（**比的就是这个开关**）
- `移动盒子` 把红盒 A 移到右侧并**立即重烘探针场**（= 动态性验证）
- `重新烘焙` 只重烘
- URL 加 `?debug` 会把生成的 WGSL 存进 `window.__shaders`（便于排查内核）

页面暴露给脚本的自动化接口：

```js
window.__api = {
  setGI(bool),            // 开关 GI
  moveBoxA('move'|'reset'),// 移动/复位红盒（内部会 bake）
  rebake(),               // 重新 bake 一次（3 轮 dispatch + 回读）
  bench(n),               // 纯 dispatch 计时（不含回读）
  measure(),              // 离屏渲染 + GPU 回读 → { avg, darkRatio, maxLum, grid9 }
  setDebugGI(bool),       // 把探针辐照度当 emissive 输出（关掉直射光）
  stats(), report(), boxes(), readField(), sampleGI()
};
```

---

## 2. 验收证据

### 2.1 截图（`proto_gi.mjs` 产出，1600×900）

| 图 | 说明 |
|---|---|
| `shots/01_gi_off.png` | **GI OFF**：只有 1 盏方向光，墙角/背光面/阴影区全黑 |
| `shots/02_gi_on.png` | **GI ON**：同一机位，暗部被探针场的间接光照亮（橙墙反射、地面反弹） |
| `shots/03_gi_moved_on.png` | 红盒移到右侧后**重新 dispatch**，GI 开启 → 红盒在蓝墙上投出红色 bounce light |
| `shots/04_gi_moved_off.png` | 对照组：同样位移 + GI OFF（证明变化来自 GI 场，不只是几何位移） |
| `shots/05_gi_field_only.png` | 关掉直射光、只把探针辐照度当 emissive 输出 → 直接看到场的空间分布 |

### 2.2 数值（离屏渲染 + `readRenderTargetPixelsAsync` 回读，线性亮度）

| 状态 | avg 亮度 | darkRatio（L<0.02 的像素占比） | maxLum |
|---|---|---|---|
| GI OFF | 0.2045 | **37.8 %** | 0.669 |
| GI ON | 0.4060 | **0 %** | 1.121 |
| GI ON + 红盒移动 | 0.3828 | 0 % | 1.069 |
| GI OFF + 红盒移动 | 0.1913 | 37.98 % | 0.669 |

- **开 GI：平均亮度 ×1.99，纯黑像素从 37.8 % → 0 %**（暗部被完全点亮）
- **移动盒子：avg −0.023、分区域最大差 −0.118**（右下角区域，即红盒反射落点），且 GI ON 与 GI OFF 的位移响应不同（−0.023 vs −0.013），证明是场的变化而非单纯几何位移

---

## 3. r187 实测 API（全部在 Edge 158 上跑通）

> r160→r187 期间 compute API 改动很大，以下都是**在 `three@0.187.0/build/three.webgpu.js` + `three.tsl.js` 源码里逐条核对并实测**的。

### 3.1 import

```html
<script type="importmap">
{ "imports": {
  "three/webgpu": "https://unpkg.com/three@0.187.0/build/three.webgpu.js",
  "three/tsl":    "https://unpkg.com/three@0.187.0/build/three.tsl.js"
} }
</script>
```

`three.webgpu` 会 re-export `three.tsl` 的全部符号，但 **`uniformArray` 不在 `THREE` 命名空间里**，必须从 `three/tsl` 单独 import。

### 3.2 创建 & 执行 compute

```js
import * as THREE from 'three/webgpu';
import { Fn, int, instanceIndex, storage, vec4, Loop, uniform } from 'three/tsl';

// ① StorageBufferAttribute：每项 4 个 float（vec4）
const bufA = new THREE.StorageBufferAttribute(new Float32Array(NPROBE * 4), 4);
const bufB = new THREE.StorageBufferAttribute(new Float32Array(NPROBE * 4), 4);

// ② 读 / 写节点必须是两个独立对象（见 §6 坑 1）
const fieldA_read  = storage(bufA, 'vec4').toReadOnly();
const fieldA_write = storage(bufA, 'vec4');            // 默认 READ_WRITE

// ③ 内核：Fn(() => {...}) 必须立即调用 ()
const kernel = Fn( () => {
  const i = int( instanceIndex );                       // 全局 invocation 索引
  fieldA_write.element( i ).assign( vec4( 1.0, 2.0, 3.0, 1.0 ) );
} )().compute( NPROBE, [ 64 ] );                        // (总线程数, [workgroupSize])

// ④ 执行：computeAsync 只 submit，不 await GPU
await renderer.computeAsync( kernel );
```

方法链形式也等价（`Fn` 已被 `addMethodChaining('compute', ...)` 挂上）：

```js
const kernel = Fn( () => { ... } )().compute( NPROBE, [64] );
```

### 3.3 读回

```js
// buffer → ArrayBuffer（offset/count 必须是 4 的倍数）
const ab = await renderer.getArrayBufferAsync( bufB );
const f  = new Float32Array( ab );

// 渲染目标 → Float32Array（FloatType RT）
const px = await renderer.readRenderTargetPixelsAsync( rt, 0, 0, w, h );
```

### 3.4 计时

```js
// (a) CPU 提交时间：computeAsync 只入队，所以这个值很小（实测 0.2–0.4 ms / 3 dispatches）
let t0 = performance.now();
await renderer.computeAsync(kA); await renderer.computeAsync(kB); await renderer.computeAsync(kA);
const submitMs = performance.now() - t0;

// (b) GPU 完成（队列围栏）
await renderer.backend.device.queue.onSubmittedWorkDone();
// 或一次性回读（getArrayBufferAsync 本身就会强制同步）

// (c) 真实 GPU 时间：three 内置 TimestampQuery 支持
const renderer = new THREE.WebGPURenderer({ trackTimestamp: true });
await renderer.resolveTimestampsAsync('compute');
const gpuMs = renderer.info.compute.timestamp;   // ms
```

Edge 158 上 `timestamp-query` **可用**（`renderer.backend.trackTimestamp === true`），拿到 **3 dispatches ≈ 2.2 ms / 单 pass ≈ 0.56 ms**。

### 3.5 其它实测可用的 TSL 符号

`Loop(N, ({i}) => {})`、`Loop({start,end,name:'j'}, ({j}) => {})`（嵌套可用）、`If / Break / Continue`、`min / max / abs / clamp / mix / select / floor / sqrt / cos / sin / sign / dot`、`const a = x.toVar('name')`、`vec3/vec4/float/int`、`instanceIndex`、`uniform`、`uniformArray`（**需从 `three/tsl` 取**）、`positionWorld`、`normalWorld`、`diffuseContribution`、`BRDF_Lambert`。

---

## 4. 探针场设计

### 4.1 布局

```js
GX=8, GY=6, GZ=8                    // 384 探针
PROBE_MIN = [-3.15, 0.55, -3.15]    // 覆盖房间内部空腔
PROBE_MAX = [ 3.15, 4.30,  3.15]
NUM_DIRS  = 128                     // fibonacci sphere
BOUNCE_ROUNDS = 3                   // A→B, B→A, A→B
```

探针线性索引 `pid = ix + iy*GX + iz*GX*GY`。

### 4.2 场景 = 8 个 AABB（同时驱动可见 mesh 和 raycast）

```js
{ name:'floor',      min:[-4.6,-0.30,-4.6], max:[4.6, 0.0, 4.6], color:0xcfc7b6 }
{ name:'wall-back',  min:[-4.6, 0.0,-4.6],  max:[4.6, 5.2,-4.0], color:0xeae5dc }
{ name:'wall-left',  min:[-4.6, 0.0,-4.6],  max:[-4.0,5.2, 4.6], color:0xc9603a }
{ name:'wall-right', min:[ 4.0, 0.0,-4.6],  max:[ 4.6,5.2, 4.6], color:0x3f6fbf }
{ name:'wall-front', min:[-4.6, 0.0, 4.0],  max:[4.6, 0.14,4.6], color:0xd8d3c9 }  // 矮踢脚，让相机看进房间
{ name:'box-A',      min:[-2.20,0.0,-2.10], max:[-0.80,1.70,-0.70], color:0xd93a26 } // 动态
{ name:'box-B',      min:[ 0.80,0.0,-0.60], max:[ 1.00,2.80, 1.60], color:0xf0ede6 }
{ name:'box-C',      min:[ 1.40,0.0,-3.40], max:[ 2.50,0.80,-2.30], color:0xdfe4ee }
```

**同一份数组同时生成 `BoxGeometry` mesh 和 compute 的 uniform**，保证"看得见的几何"与"投射的几何"严格一致：

```js
const uBMin = [], uBMax = [], uBAlb = [];
for (let i = 0; i < BOX_COUNT; i++) {
  uBMin.push(uniform(new THREE.Vector4()));
  uBMax.push(uniform(new THREE.Vector4()));
  uBAlb.push(uniform(new THREE.Vector4()));
}
function syncBoxUniforms() { /* 把 boxes[i] 写进 uniform，移动后调用一次即可 */ }
```

`uniform` 的 updateType 是 RENDER，`computeAsync` 内部会先 `updateBeforeForCompute`，所以**改完 uniform 直接 dispatch 即可，不需要额外 render 一次**。

### 4.3 slab raycast（JS 展开，不用 Loop）

```js
const TINY = vec3(1e-7, 1e-7, 1e-7);

function buildClosestHit( ro, rd ) {
  const inv = vec3(1,1,1).div( rd.add( TINY ) );      // 防 0 → ±Inf/NaN
  const tBest = BIG.toVar('tBest');                    // BIG = float(1e9)
  const nBest = vec3(0,1,0).toVar('nBest');
  const aBest = vec3(0).toVar('aBest');

  for ( let i = 0; i < BOX_COUNT; i ++ ) {             // JS 静态展开 8 次
    const bmin = uBMin[i].xyz, bmax = uBMax[i].xyz, alb = uBAlb[i].xyz;
    const t0 = bmin.sub(ro).mul(inv), t1 = bmax.sub(ro).mul(inv);
    const lo = min(t0,t1), hi = max(t0,t1);
    const tNear = max( max(lo.x,lo.y), lo.z );
    const tFar  = min( min(hi.x,hi.y), hi.z );
    const ok = tFar.greaterThanEqual( max(tNear,0.0) ).and( tFar.greaterThan(0.0) );
    const tHit = select( ok, select( tNear.greaterThan(0.0), tNear, tFar ), BIG );

    const closer = tHit.lessThan( tBest );
    // 命中面法线：命中点相对盒中心按半尺寸归一化后，最大分量的轴向
    const hp = ro.add( rd.mul(tHit) );
    const cen = bmin.add(bmax).mul(0.5);
    const half = max( bmax.sub(bmin).mul(0.5), vec3(1e-4,1e-4,1e-4) );
    const q = hp.sub(cen).div(half);
    const aq = abs(q);
    const mx = max( max(aq.x,aq.y), aq.z );
    const nrm = vec3(
      select( aq.x.equal(mx), sign(q.x), float(0) ),
      select( aq.y.equal(mx), sign(q.y), float(0) ),
      select( aq.z.equal(mx), sign(q.z), float(0) )
    );

    tBest.assign( select(closer, tHit, tBest) );
    nBest.assign( select(closer, nrm,  nBest) );
    aBest.assign( select(closer, alb,  aBest) );
  }
  return { t: tBest, n: nBest, alb: aBest };
}
```

> `select(cond, a, b)` 是**三元运算**（两个分支都会被求值），所以里面不能依赖"只在命中时才合法"的量（比如 `tHit` 已经先夹到 `BIG`，避免 `Inf` 参与后续运算）。

### 4.4 内核

```js
function buildComputeKernel( inField, outField ) {
  return Fn( () => {
    const pid = int( instanceIndex );
    const ix = pid.mod(CFG.GX);
    const iy = pid.div(CFG.GX).mod(CFG.GY);
    const iz = pid.div(CFG.GX * CFG.GY);
    const wp = vec3( /* 探针世界坐标 */ );

    // 上一轮场 → 探针点的入射辐照度（均匀环境 E = π·L，flux 定义见 4.5）
    const prevE = buildSampleFlux( inField, wp ).mul( 0.25 );

    const flux = vec3(0).toVar('flux');
    const wgt = float( 4.0 * Math.PI / CFG.NUM_DIRS );
    const invPi = float( 1.0 / Math.PI );

    Loop( CFG.NUM_DIRS, ( { i } ) => {
      // fibonacci 球面均匀方向
      const fi = float(i).add(0.5);
      const yy = float(1).sub( fi.mul( 2.0 / CFG.NUM_DIRS ) );   // y ∈ (-1, 1)
      const rr = sqrt( max( float(1).sub( yy.mul(yy) ), float(0) ) );
      const phi = fi.mul( GOLDEN_ANGLE );
      const dir = vec3( cos(phi).mul(rr), yy, sin(phi).mul(rr) );

      const hit  = buildClosestHit( wp, dir );
      const dist = hit.t;
      const seesSurface = dist.lessThan(1e8).and( dist.greaterThan(CFG.MIN_HIT_T) );

      // 直射光 + 太阳遮挡
      const ndl  = max( dot( hit.n, uSunDir ), float(0) );
      const hp   = wp.add( dir.mul(dist) );
      const occ  = buildOccluded( hp.add( hit.n.mul(0.03) ), uSunDir );   // 沿法线挪 3cm 防自遮挡
      const sunE = uSunCol.mul( ndl ).mul( occ.oneMinus() );

      // 表面 outgoing radiance = albedo/π · (E_direct + E_indirect_prev)
      const surfL = hit.alb.mul( sunE.add( prevE ) ).mul( invPi );

      // 未命中 → 天空渐变
      const skyL = mix( uSkyDn, uSkyUp, yy.mul(0.5).add(0.5).clamp() );

      flux.addAssign( select( seesSurface, surfL, skyL ).mul( wgt ) );
    } );

    outField.element( pid ).assign( vec4( flux, 1.0 ) );
  } )().compute( NPROBE, [ CFG.WG_SIZE ] );
}

const kernelAB = buildComputeKernel( fieldA_read, fieldB_write );  // A → B
const kernelBA = buildComputeKernel( fieldB_read, fieldA_write );  // B → A
```

### 4.5 为什么存储的是 flux 而不是 irradiance

每个探针存的是

```
flux  = (4π/N) · Σ L_i          （L_i = 方向 i 上的入射辐亮度）
E     = flux / 4                 （因为 ∫dω = 4π，除以 4 即在均匀环境下 E = π·L）
```

写材质时 `L_out = albedo/π · E = albedo/(4π) · flux`，与 three 的 Lambert BRDF 严格对齐（`BRDF_Lambert = diffuseColor/π`）。

### 4.6 多轮 / 多次反弹

```
round 0:  A(全0) → B    = direct + sky
round 1:  B       → A    = direct + sky + bounce(L0)
round 2:  A       → B    = direct + sky + bounce(L1)     ← 最终场
```

每轮之间 `await renderer.computeAsync(...)`，后一轮通过 `inField` 读前一轮的场 —— 这就是"可迭代"的证明（`probeFlux avg` 会随轮数上升并趋于稳定）。

> **每次 bake 前必须清零两个 buffer**，否则连跑多次相当于累加反弹次数（实测连跑两次 bake，probeFlux avg 从 4.22 漂到 4.64）。清零用 1 个极小的 reset kernel：

```js
const kernelResetA = Fn( () => {
  fieldA_write.element( int(instanceIndex) ).assign( vec4(0) );
} )().compute( NPROBE, [64] );
```

---

## 5. 材质集成：把场加进 `MeshStandardNodeMaterial` 的 indirect diffuse

### 5.1 做法（LightingModel 子类 + Material 子类）

```js
import { BRDF_Lambert, diffuseContribution, positionWorld, normalWorld } from 'three/tsl';

// ① 三线性采样（同一个 buildSampleFlux，CPU 侧算好网格坐标，全静态展开）
const giSamplePos = positionWorld.add( normalWorld.mul( 0.05 ) );   // 沿法线抬高，避免落在盒面上
const giFlux      = buildSampleFlux( gpuFieldRead, giSamplePos );
const giIrradiance = giFlux.mul( 0.25 ).mul( uGIGain );            // E = flux/4

// ② 自定义 LightingModel：先让 three 算完它自己的 indirect（这里其实只有 ambient，没有）
class GILightingModel extends THREE.PhysicalLightingModel {
  indirectDiffuse( builder ) {
    super.indirectDiffuse( builder );
    const { reflectedLight } = builder.context;
    const lambert = BRDF_Lambert( { diffuseColor: diffuseContribution } );  // = albedo/π
    reflectedLight.indirectDiffuse.addAssign(
      vec4( lambert.mul( giIrradiance ).mul( uGIOn ), 0.0 )
    );
  }
}

// ③ 一定要用「材质子类」，不要覆盖实例方法（见 §6 坑 2）
class GIMaterial extends THREE.MeshStandardNodeMaterial {
  setupLightingModel() { return new GILightingModel(); }
}

const mat = new GIMaterial( { color, roughness: 0.88, metalness: 0 } );
mat.emissiveNode = giIrradiance.mul( uDebugGI ).mul( 0.25 );  // 可选：仅用于可视化调试
```

### 5.2 关键源码依据

- `PhysicalLightingModel.indirectDiffuse()` 内部就是
  `reflectedLight.indirectDiffuse.addAssign( BRDF_Lambert({diffuseColor: diffuseContribution}) )` —— 和我们添加的形式完全一致，所以**能量关系天然对齐**。
- `reflectedLight.indirectDiffuse` 是 `vec4`，所以外面要包 `vec4(..., 0.0)`。
- `setupLightingModel()` 在材质首次 build 时调用一次，返回实例给 NodeBuilder 消费。

---

## 6. 踩坑清单（都是实际撞到的）

1. **`storage()` 的读写必须是两个独立节点。**
   `StorageBufferNode.toReadOnly()` 是**原地 `setAccess()`**（返回 `this`，不是 clone），而且**没有 `toWriteOnly()`**。所以：
   ```js
   const read  = storage(buf, 'vec4').toReadOnly();  // 独立对象
   const write = storage(buf, 'vec4');               // 独立对象（默认 READ_WRITE）
   ```

2. **`setupLightingModel` 要写在类上，不要覆盖实例方法。**
   早期用 `mat.setupLightingModel = () => new GILightingModel()` 时，LightingModel 一次都没被调用（画面与 GI OFF 完全一致，`avg` 精确相同）。改成 `class GIMaterial extends MeshStandardNodeMaterial { setupLightingModel() {...} }` 后立刻生效 —— 实测 `GILightingModel.indirectDiffuse` 对每个材质各调用一次。

3. **`Fn(() => {...})` 必须立即调用。**
   `Fn` 返回一个 thunk，不调用的话报 `"Fn()" was declared but not invoked`。正确写法：`Fn( () => {...} )().compute(N, [64])`。

4. **`Loop` 的循环变量要传 name 才能在内层区分。**
   嵌套循环用 `Loop( { start: 0, end: N, name: 'j', type: 'int' }, ({ j }) => {...} )`，否则内层变量名冲突。

5. **`select(a, b, c)` 两个分支都会求值。**
   所以 `tHit` 必须先 `select(ok, ..., BIG)` 夹住，别把 `Inf`/`NaN` 带进后续运算。逆向除法的 `1/rd` 要用 `rd + 1e-7` 保护。

6. **不要把 `uniform` 数组用于"每盒一组参数 + 动态索引"。**
   `uniformArray` 的 `.element(idx)` 在 compute 里索引动态量可以，但 padding/类型推导坑多；**8 个盒子用 24 个独立 `uniform(vec4)` + JS 展开循环**更稳，代码也更快（无边界检查）。

7. **`computeAsync()` 不等待 GPU。**
   要做"dispatch → 立刻用于渲染"的时序保证，要么 `await renderer.computeAsync()`（内部只 submit），要么显式 `await renderer.backend.device.queue.onSubmittedWorkDone()` / `getArrayBufferAsync()`。本页 bake 里用了围栏计时，并把 readback 也放在同一次调用里。

8. **首帧编译 ≈ 290–430 ms。**
   3 个 compute pipeline（含 8 盒展开的 kernel）+ 材质 shader 全部要现场编译。**必须在启动时先 warm-up 一次再计时**，否则会被当成 kernel 太慢。本页启动流程：`bake()`（记录为 `stats.compileMs`）→ `bench(5)` → 再 `bake()` 出最终画面。

9. **`renderer.info.compute.timestamp` 是"自上次 resolve 以来"的累计值。**
   要测"3 次 dispatch"就在 3 次之后再 `resolveTimestampsAsync('compute')`；要测单 pass 就每次 dispatch 后都 resolve。数值上 3 dispatches ≈ 2.2 ms、单 pass ≈ 0.56 ms，和 fence 计时（3.0 ms）自洽。

10. **探针网格要比房间小一圈。**
    探针正好落在墙面/地板内部时，所有方向射线都从盒内射出（`tNear < 0`），会被判成"命中 t≈0"→ 全黑或全亮。本页用 `PROBE_MIN y = 0.55`（地板顶面 0.0 之上）、`±3.15`（墙面 ±4.0 之内），并用 `MIN_HIT_T = 0.06` 把过近命中当作"穿透"。

11. **`Fn` 里用 `toVar()` 命名变量，不要和模块级变量重名。**
    否则 WGSL 生成器会把重名的自动改写成 `flux_1` 并打 warning（不影响功能，但控制台不干净）。

12. **PCFSoftShadowMap 在 r187 已移除**，用 `THREE.PCFShadowMap`；`shadow.radius` 配合 PCF 可软化阴影边界。

---

## 7. 性能（Edge 158 headless，1600×900，384 探针 × 128 方向 × 8 AABB × 3 轮）

| 项目 | 数据 |
|---|---|
| 首次 bake（含 pipeline 编译） | **287–432 ms**（冷启动，波动取决于驱动缓存） |
| 单轮 kernel GPU 时间（timestamp） | **≈ 0.56 ms** |
| 3 轮 dispatch（直接光 + 2 次反弹）GPU 时间 | **≈ 2.2 ms**（bench 5 次中位：fence 3.0 ms / min 2.5 ms） |
| CPU 提交 3 次 dispatch | **0.2–0.5 ms** |
| 场回读 `getArrayBufferAsync` | **2.6–4.6 ms** |
| 完整一次重烘（3 dispatch + fence + 回读） | **≈ 6–8 ms** |
| 移动盒子 → 重新烘焙 → 画面更新 | 一次 `moveBoxA()` 内完成，视觉即时 |

> 也就是说：**在 60 fps 预算（16.7 ms）内完全可以做"每帧或隔帧全量重烘"**。若要更省，可以降 `NUM_DIRS` 到 64（≈减半）、或只对移动物体周围 1/8 的探针做局部更新（`compute` 的 `dispatchSize` 可以直接传 `[x,y,z]` 三维 dispatch）。

---

## 8. 可复用片段（复制即可用）

### 8.1 TSL slab raycast（N 个 AABB，JS 展开）

见 §4.3 `buildClosestHit` —— 完整可复制，`uBMin/uBMax/uBAlb` 是 `uniform(Vector4)` 数组。

### 8.2 三线性探针采样（compute 与 fragment 通用）

见 §4.6 `buildSampleFlux` —— 只需要 `field.element(intIdx)` 能读 `vec4`，在 compute kernel 和片元着色器里都能用（r187 实测 fragment 里读 `storage(...).toReadOnly()` 正常）。

### 8.3 最小 compute 骨架

```js
import { Fn, int, instanceIndex, storage, vec4 } from 'three/tsl';
import * as THREE from 'three/webgpu';

const buf = new THREE.StorageBufferAttribute(new Float32Array(N * 4), 4);
const kernels = {
  write: Fn( () => {
    storage(buf, 'vec4').element( int(instanceIndex) ).assign( vec4(1, 2, 3, 1) );
  } )().compute( N, [64] ),
};
await renderer.computeAsync( kernels.write );
const ab = await renderer.getArrayBufferAsync( buf );   // 强制同步
const f = new Float32Array( ab );
```

### 8.4 把自定义光照叠加到 MeshStandardNodeMaterial

见 §5.1：`PhysicalLightingModel` 子类 + `MeshStandardNodeMaterial` 子类。

---

## 9. 局限 / 下一步

- **探针分辨率低（~0.9 m 间距）** → 近场漏光、硬边。可上 DDGI 风格的**八面体深度图 + 可见性 test**，或提高分辨率并按需分块 dispatch。
- **低效路径**：所有探针每帧全量重烘，未做时域累积（`blend` 系数可加到 `prevE` 上）；未做 irradiance 的时间滤波。
- **材质侧每像素做 8 次 storage buffer 读**：在本场景完全没问题，但探针数再大建议改成 `StorageTexture` 2D atlas + 硬件三线性（或手动 `textureLoad`）。
- **未做镜面 GI**（只有 diffuse）；`reflectedLight.indirectSpecular` 同理可注入。
- 阴影/遮挡用硬 AABB，因此可见几何必须与 AABB 严格一致（本页这样做了）；若要任意网格，需要换成 BVH 或在 compute 里遍历三角。

---

## 10. 文件清单

| 文件 | 说明 |
|---|---|
| `proto_gi.html` | 单文件验证页（TSL compute + 探针场 + 材质注入 + HUD + 自动化接口） |
| `proto_gi.mjs` | Puppeteer 截图/验收脚本（5 张图 + 指标 + console 抓取） |
| `PROTO_GI.md` | 本文档 |
| `shots/01..05_*.png` | 验收截图 |
| `shots/proto_gi_report.json` | 完整机器可读报告（env / timing / metrics / shots / console） |
| `_t1_compute.html` | 最小 compute 冒烟测试（写固定值 / 两轮迭代 / uniform） |
| `_t2_compute.html` | `uniformArray` / fragment 读 storage / 嵌套 Loop 测试 |
| `_run.mjs` | 通用 runner（加载页面 → 等 `window.__done` → 打印 → 可选截图） |
