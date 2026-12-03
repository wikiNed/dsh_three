# TSL 后处理链技术验证 · three r187 · WebGPU

> 目标：在 three **r187**（TSL 已与 r160 时代教程差别巨大的版本）上用纯 TSL 节点搭一条完整的
> 后处理链，并**用像素级证据**证明每一项真的生效，而不是"看起来像"。
>
> 全部代码在 `proto_postfx.html`（单文件、零构建、`file://` 直接打开），
> 自动验收在 `proto_postfx.mjs`（puppeteer-core + Edge 158 + 零依赖 PNG 解码）。

---

## 0. 结论速览

| # | 需求 | r187 结论 | 实现 |
|---|------|-----------|------|
| 1 | 场景 pass | ✅ `PostProcessing` **已改名** `RenderPipeline`（旧名仍可用，1 条 deprecation warn） | `pass(scene, camera)` |
| 2 | Bloom | ✅ 内置 `bloom()`，在 **addons**（不在 `three/tsl` 主包） | `bloom(node, strength, radius, threshold)` |
| 3 | 景深 | ✅ **r187 有内置 `dof()`**（`DepthOfFieldNode`），无需自写 CoC | `dof(color, viewZ, focus, focal, bokeh)` |
| 4 | 自定义全屏 raymarch | ✅ 自写 `class extends Node` + `RenderTarget` + `NodeMaterial` + `QuadMesh` | `VolumetricShaftsNode`，30 步循环 |
| 5 | 调色 pass | ✅ 全 TSL 节点：S 曲线 / split toning / 暗角 / 颗粒 | `Fn(() => ...)()` |
| 6 | 输出链路 | ✅ ACES + sRGB **只做一次**，用探针像素证明 | `outputColorTransform=false` + `renderOutput(...)` |

自动验收：**15 / 15 PASS**，控制台 **0 error / 1 条预期 warn**，1280×720 @ 60fps。

> 三条资深开发者最可能踩的坑，先放在最前面：
> 1. `bloom / dof / godrays / film` **都不在 `three/tsl` 里**，在 `examples/jsm/tsl/display/*`。
> 2. `RendererUtils.resetRendererState(renderer, null)` **会崩**——第二个参数必须是 `undefined` 才会走默认值 `{}`。
> 3. `PostProcessing` 在 r183 起被 `RenderPipeline` 取代，**构造时不报错**，只在渲染时 warn 一次。

---

## 1. 环境与运行

```
Windows / Edge 158：C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
three：0.187.0（unpkg CDN）
```

`file://` 下 `isSecureContext === true`，WebGPU **可直接用**，无需本地 http server。

```bash
# 单文件验证页：直接用 Edge 打开
"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" "E:\Codex\threejs_real\ds41\webgpu\proto_postfx.html"

# 自动验收（截图 + 像素断言 + 控制台采集）
cd E:\Codex\threejs_real\ds41\webgpu
node proto_postfx.mjs
```

importmap（三条，注意 `three/addons/` 这条是**必须**的）：

```html
<script type="importmap">
{
  "imports": {
    "three/webgpu": "https://unpkg.com/three@0.187.0/build/three.webgpu.js",
    "three/tsl":    "https://unpkg.com/three@0.187.0/build/three.tsl.js",
    "three/addons/": "https://unpkg.com/three@0.187.0/examples/jsm/"
  }
}
</script>
```

addons 的 `BloomNode.js` / `DepthOfFieldNode.js` 内部就是 `import ... from 'three/webgpu'` +
`from 'three/tsl'`，所以这三条映射必须同时存在，否则模块解析失败（报错信息是
`Failed to resolve module specifier "three/tsl"`）。

**Chrome 120 不可用**：其 Tint 不支持 r187 生成的 `@interpolate(flat, either)`，页面直接黑屏/崩溃。
必须 Edge 158。

---

## 2. 六项逐项实现

### 2.1 场景 pass：`PostProcessing` + `pass()`

r187 的 `PostProcessing` 是 `RenderPipeline` 的**已废弃子类**：

```js
// three/webgpu 内部（r187）
class PostProcessing extends RenderPipeline {
  constructor( renderer ) {
    warnOnce( 'PostProcessing: "PostProcessing" has been renamed to "RenderPipeline". ' +
      'Please update your code to use "THREE.RenderPipeline" instead.' );
    super( renderer );
  }
}
```

所以两种写法等价，**推荐新名**：

```js
const pipeline = new THREE.RenderPipeline( renderer );  // r183+ 新名
// const pipeline = new THREE.PostProcessing( renderer ); // 旧名，能用，warn 一次
pipeline.outputNode = graded;
pipeline.render();        // ← 替代 renderer.render(scene, camera)
```

`pass()` 拿纹理（**这是 r187 与老教程差异最大的一处**）：

```js
const scenePass  = pass( scene, camera );
const sceneColor = scenePass.getTextureNode( 'output' ); // 线性 HDR 颜色（HalfFloat）
const sceneDepth = scenePass.getTextureNode( 'depth' );  // 深度纹理（DepthTexture）
const sceneViewZ = scenePass.getViewZNode( 'depth' );    // 视空间 z（负值，dof 要这个）
```

⚠️ 老教程里的 `scenePass.getTexture('depth')` 返回的是 **Texture 对象**，不是节点；
在 TSL 图里要传 `getTextureNode(...)`。二者在 r187 都存在：

| 方法 | 返回 | 用途 |
|------|------|------|
| `getTexture(name)` | `Texture` | 传给别的 API（如 `texture(someTexture)`） |
| `getTextureNode(name)` | `TextureNode` | **直接进 TSL 图** |
| `getViewZNode(name)` | `Node<float>` | 视空间深度（`dof()` 需要） |

`PassNode` 实测完整方法表：`setResolutionScale / getResolutionScale / setResolution / getResolution /
setLayers / getLayers / setMRT / getMRT / getTexture / getPreviousTexture / getTextureNode /
getPreviousTextureNode / getViewZNode / getLinearDepthNode / setup / setSize / setScissor / setViewport`。

### 2.2 Bloom：内置 `BloomNode`

```js
import { bloom } from 'three/addons/tsl/display/BloomNode.js';

const bloomPass = bloom( sceneColor, 0.55, 0.32, 0.72 );
//                             ↑node      ↑strength ↑radius ↑threshold
```

实测签名（`BloomNode.js`）：

```js
export const bloom = ( node, strength, radius, threshold ) =>
  new BloomNode( nodeObject( node ), strength, radius, threshold );
```

参数传 `number` 时会被自动包成 `uniform`，因此**运行时可调**：

```js
bloomPass.strength.value  = 0.9;   // 强度
bloomPass.radius.value    = 0.5;   // 半径（0..1 比例）
bloomPass.threshold.value = 0.8;   // 亮度阈值
```

其它可用参数：`bloomPass.smoothWidth.value`（默认 0.01）、
`bloomPass.bloomTintColors`（5 × `Vector3`，控制各级 mip 的色调）、
`bloomPass.setResolutionScale( 0.5 )`（默认半分辨率，5 级 mip，kernel `[6,10,14,18,22]`）。

合成方式就是**加色**（BloomNode 是 `vec4` 节点，但 `.rgb` 才是有效内容）：

```js
const composite = Fn( () => dofPass.rgb.add( bloomPass.rgb.mul( uBloomMix ) ) )();
```

### 2.3 景深：r187 **有内置 `dof()`**

不用自己写 CoC。`DepthOfFieldNode.js`：

```js
import { dof } from 'three/addons/tsl/display/DepthOfFieldNode.js';

const uFocus = uniform( 9.6 );  // 焦点平面距离（世界单位，沿相机视线方向）
const uFocal = uniform( 3.2 );  // 焦深范围：物体偏离焦平面多远后"完全失焦"
const uBokeh = uniform( 9.5 );  // 最大模糊半径（像素）

const dofPass = dof( sceneColor, sceneViewZ, uFocus, uFocal, uBokeh );
```

实测签名：

```js
export const dof = ( node, viewZNode, focusDistance = 1, focalLength = 1, bokehScale = 1 ) =>
  new DepthOfFieldNode( convertToTexture( node ), nodeObject( viewZNode ),
    nodeObject( focusDistance ), nodeObject( focalLength ), nodeObject( bokehScale ) );
```

内部 CoC 逻辑（读源码确认，可作为自己写的参考）：

```js
const signedDist = viewZNode.negate().sub( focusDistanceNode );   // 正=焦后，负=焦前
const CoC = smoothstep( 0, focalLengthNode, abs( signedDist ) );
```

然后 near/far 两个域分别用 **Vogel disk**（`goldenAngle = 2.399963229728653`）做 64/16 tap，
半分辨率计算，最后 `mix(beauty, far, blendFar)` → `mix(result, near, blendNear)` 合成。

⚠️ 三个参数必须是 **node**（`uniform(...)`），传普通 number 也能跑但没有运行时可调性。
⚠️ `viewZNode` 必须是 `scenePass.getViewZNode('depth')`；把深度纹理直接传进去会得到"全屏虚化"。

**如果确实要自己写 CoC**（内置不满足需求时），最小可用形态如下（本项目未启用，内置已足够；
此片段按内置算法改写，逻辑等价，未单独跑通，作为参考骨架）：

```js
const simpleCoC = Fn( () => {
  const depth = sceneDepth.sample( uv() ).r;
  const vz = projectionDepth( depth, cameraNear, cameraFar );   // 0..1 → 视空间深度
  const coc = smoothstep( 0, uFocal, abs( vz.negate().sub( uFocus ) ) ).mul( uBokeh );
  const color = sceneColor.sample( uv() ).rgb;
  const sum = vec3( 0 ).toVar();
  const total = float( 0 ).toVar();
  Loop( 9, ( { i } ) => {                                       // 9-tap 环形
    const a = float( i ).div( 9 ).mul( Math.PI * 2 );
    const off = vec2( cos( a ), sin( a ) ).mul( coc ).div( screenSize );
    sum.addAssign( sceneColor.sample( uv().add( off ) ).rgb );
    total.addAssign( 1 );
  } );
  return vec4( sum.div( total ), 1 );
} )();
```

### 2.4 ★ 自定义全屏 raymarch pass（体积光 / god rays）

r187 **自带** `GodraysNode`（`three/addons/tsl/display/GodraysNode.js`，基于 shadow map 的径向散射），
但本项目按任务要求**从零自写**一个基于深度重建体积密度场的 raymarch pass ——
这样既验证了"自定义 pass 全链路"，也验证了"深度纹理 → 世界位置"这条最容易出错的管线。

#### 2.4.1 自定义全屏 pass 的生命周期（照 `GodraysNode` 抄，这是唯一正路）

自定义 pass = 一个 `Node` 子类，自己持有一个半分辨率 `RenderTarget`，
每帧在 `updateBefore()` 里用一个 `QuadMesh + NodeMaterial` 把它渲染出来，
再把那张纹理当节点返回给后处理图：

```js
const _shaftQuad = new THREE.QuadMesh();
let _shaftRendererState;                    // ★ 注意：必须是 undefined，见坑 1
const _shaftSize = new THREE.Vector2();

class VolumetricShaftsNode extends THREE.Node {

  static get type() { return 'VolumetricShaftsNode'; }

  constructor( depthNode, camera, options = {} ) {
    super( 'vec4' );

    this.updateBeforeType = THREE.NodeUpdateType.FRAME;   // 每帧、且在场景 pass 之前执行

    this.depthNode = depthNode;
    this.camera = camera;
    this.steps = options.steps ?? 32;
    this.resolutionScale = options.resolutionScale ?? 0.5;

    // ---- 自定义 pass 三件套 ----
    this._rt = new THREE.RenderTarget( 1, 1, { type: THREE.HalfFloatType, depthBuffer: false } );
    this._material = new THREE.NodeMaterial();
    this._textureNode = passTexture( this, this._rt.texture );

    // ---- uniforms（矩阵用 uniform(new Matrix4()) 持有，每帧 copy）----
    this._cameraMatrixWorld      = uniform( new THREE.Matrix4() );
    this._cameraProjectionInverse = uniform( new THREE.Matrix4() );
    this._cameraPosition         = uniform( new THREE.Vector3() );
    this._cameraNear = reference( 'near', 'float', camera );  // ★ 直接绑定相机属性
    this._cameraFar  = reference( 'far',  'float', camera );
  }

  getTextureNode() { return this._textureNode; }

  setSize( width, height ) {
    const s = this.resolutionScale;
    this._rt.setSize( Math.max( 1, Math.round( width * s ) ),
                      Math.max( 1, Math.round( height * s ) ) );
  }

  updateBefore( frame ) {                    // 每帧自动调用

    const renderer = frame.renderer;

    // ★★ 必须保存/恢复 renderer 状态，否则会污染场景 pass
    _shaftRendererState = THREE.RendererUtils.resetRendererState( renderer, _shaftRendererState );

    const size = renderer.getDrawingBufferSize( _shaftSize );
    this.setSize( size.x, size.y );

    // ★ 自定义 pass 在场景 pass 之前执行 → 相机矩阵要显式刷新
    this.camera.updateMatrixWorld();
    this._cameraMatrixWorld.value.copy( this.camera.matrixWorld );
    this._cameraProjectionInverse.value.copy( this.camera.projectionMatrixInverse );
    this._cameraPosition.value.setFromMatrixPosition( this.camera.matrixWorld );

    _shaftQuad.material = this._material;
    _shaftQuad.name = 'VolumetricShafts';

    renderer.setRenderTarget( this._rt );
    _shaftQuad.render( renderer );
    renderer.setRenderTarget( null );

    THREE.RendererUtils.restoreRendererState( renderer, _shaftRendererState );
  }

  setup( builder ) {                         // TSL 图构建（只跑一次）

    const shafts = Fn( () => { /* 见 2.4.2 */ } );

    this._material.contextNode = context( builder.getSharedContext() );
    this._material.fragmentNode = shafts();
    this._material.needsUpdate = true;

    return this._textureNode;                // ★ 把 RT 纹理接回主图
  }

  dispose() { super.dispose(); this._rt.dispose(); this._material.dispose(); }
}
```

#### 2.4.2 深度纹理 → 世界位置（r187 的实际 API）

这是最容易写错的一步。r187 的正确链路是
**`depthTexture` → `projectionDepth()` → `getViewPosition()` → `cameraMatrixWorld`**：

```js
const uvNode   = uv();                                     // 自定义 pass 里 uv() 就是屏幕 UV
const rawDepth = this.depthNode.sample( uvNode ).r;        // 0..1（非 reverse-Z 时近=0）
const projDepth = projectionDepth( rawDepth, this._cameraNear, this._cameraFar );
const viewPosition = getViewPosition( uvNode, projDepth, this._cameraProjectionInverse );
const worldPosition = this._cameraMatrixWorld.mul( vec4( viewPosition.xyz, 1.0 ) ).xyz;
```

实测源码（`build/three.tsl.js`）：

```js
// getViewPosition：注意 depth 参数就是"0..1 的原始深度"，函数内部自己乘 2 减 1
export const getViewPosition = Fn( ( [ screenPosition, depth, projectionMatrixInverse ], builder ) => {
  let clipSpacePosition;
  if ( builder.renderer.coordinateSystem === WebGPUCoordinateSystem ||
       builder.renderer.reversedDepthBuffer === true ) {
    screenPosition = vec2( screenPosition.x, screenPosition.y.oneMinus() ).mul( 2 ).sub( 1 );
    clipSpacePosition = vec4( vec3( screenPosition, depth ), 1.0 );
  } else {
    clipSpacePosition = vec4( vec3( screenPosition.x, screenPosition.y.oneMinus(), depth ).mul( 2 ).sub( 1 ), 1.0 );
  }
  const viewSpacePosition = vec4( projectionMatrixInverse.mul( clipSpacePosition ) );
  return viewSpacePosition.xyz.div( viewSpacePosition.w );
} );

// projectionDepth：非 logarithmicDepth 时**原样返回**
export const projectionDepth = /* 只在 logarithmicDepthBuffer=true 时做 log→perspective 转换 */;
```

关键点：
- `uv()` 在片元里是屏幕 UV（下左原点 0..1，与 `screenUV` 数值一致）。
- 不要自己写 `depth * 2 - 1`，`getViewPosition` 内部已经处理了（且处理了 WebGPU 坐标翻转）。
- `cameraNear/Far` 用 `reference('near','float',camera)` 绑定，比 `uniform(camera.near)` 更省心（自动同步）。
- 得到 `worldPosition` 后，`length(worldPosition - cameraPosition)` 就是"该像素的可见距离"，
  用它当 raymarch 的步进上限，光柱就会被遮挡物正确截断（本项目里 hero 球把光柱切开的证据）。

#### 2.4.3 TSL 里的 raymarch 循环

```js
const camPos   = this._cameraPosition;
const rayVec   = worldPosition.sub( camPos );
const rayLength = length( rayVec );
const rayDir   = normalize( rayVec );

const jitter = interleavedGradientNoise( screenCoordinate );   // 抖动起点，消除分层条带
const travel = min( rayLength, this.maxDistance );             // 不穿透遮挡物
const stepLen = travel.div( float( this.steps ) );

const accum = float( 0 ).toVar();

Loop( this.steps, ( { i } ) => {                     // ★ Loop(n, ({i}) => {...}) 形式

  const t = float( i ).add( jitter ).mul( stepLen ).toConst();
  const p = camPos.add( rayDir.mul( t ) ).toConst();

  const d = this._shaftDensity( p, this._shafts[ 0 ] )
    .add( this._shaftDensity( p, this._shafts[ 1 ] ) )
    .add( this._shaftDensity( p, this._shafts[ 2 ] ) );

  const turb = sin( p.x.mul( 2.3 ).add( p.y.mul( 1.1 ) ).add( this.uTime.mul( 0.35 ) ) )
    .mul( sin( p.z.mul( 1.9 ).sub( p.y.mul( 0.8 ) ).add( this.uTime.mul( -0.27 ) ) ) )
    .mul( 0.32 ).add( 0.68 );

  const floorFade = smoothstep( float( 0.05 ), float( 0.75 ), p.y );

  accum.addAssign( d.mul( turb ).mul( floorFade ).mul( stepLen ) );

} );

const illum = accum.mul( this.density ).mul( this.intensity );
return vec4( illum.mul( this.tint ), 1.0 );
```

单根光柱的密度场（解析式，比 3D 噪声便宜且形态可控）：

```js
_shaftDensity( p, s ) {
  const rel   = p.sub( vec3( s.o.x, s.o.y, s.o.z ) );
  const dir   = vec3( s.d.x, s.d.y, s.d.z );
  const along = dot( rel, dir );                        // 沿柱轴距离
  const perp  = length( rel.sub( dir.mul( along ) ) );  // 到轴的垂距

  // 径向：实心核心 + 柔和光晕
  const core = float( 1.0 ).sub( smoothstep( float( s.r * 0.72 ), float( s.r ), perp ) );
  const halo = float( 1.0 ).sub( smoothstep( float( s.r ), float( s.r * 2.4 ), perp ) ).mul( 0.16 );

  // 轴向：起点淡入 + 末端淡出
  const axial = smoothstep( float( 0.0 ), float( 1.1 ), along )
    .mul( float( 1.0 ).sub( smoothstep( float( s.h * 0.55 ), float( s.h ), along ) ) );

  // 百叶窗：沿轴周期性明暗 → 一束束光带（云隙光）
  const slat = smoothstep( 0.12, 0.88,
    sin( along.mul( 5.4 ).add( float( s.phase ) ) ).mul( 0.5 ).add( 0.5 ) );

  return core.add( halo ).mul( axial ).mul( slat.mul( 0.72 ).add( 0.28 ) );
}
```

`Loop` 在 r187 的两种写法（实测）：

```js
Loop( count, ( { i } ) => { ... } );                                   // 0..count-1
Loop( { start: 0, end: 8, type: 'int', condition: '<' }, ( { i } ) => { ... } );
// Break() / Continue() 可用；参数由 nodeArray(params, 'int') 统一转换
```

#### 2.4.4 合成回画面

```js
const shaftsColor = shaftsPass.getTextureNode();
const composite = Fn( () => dofPass.rgb
  .add( bloomPass.rgb.mul( uBloomMix ) )
  .add( shaftsColor.rgb.mul( uShaftMix ) )   // 加色层（半分辨率、HalfFloat，已是场景线性域）
)();
```

体积光结果在**场景线性 HDR 域**（光照值的积分），所以直接 add，不要先 tonemap。

### 2.5 自定义调色 pass（全 TSL）

r187 里有成熟的内置 `FilmNode`（`three/addons/tsl/display/FilmNode.js`：颗粒 + 暗角 + 扫描线），
但本项目按要求**手写**，并且**放在 tonemap + sRGB 编码之后**（显示空间调色，这是行业常规）：

```js
const graded = Fn( () => {

  // 唯一的一次 tone mapping + sRGB 编码
  const encoded = renderOutput( composite, THREE.ACESFilmicToneMapping, THREE.SRGBColorSpace );
  const rgb = encoded.rgb.toVar();

  // --- S 曲线（三次 smoothstep 多项式 t²(3-2t)，柔和对比）---
  const t = rgb.clamp( 0.0, 1.0 ).toVar();
  const sCurve = t.mul( t ).mul( t.mul( -2.0 ).add( 3.0 ) );
  rgb.assign( mix( t, sCurve, uSCurve ) );

  // --- split toning：暗部染冷、亮部染暖 ---
  const lum = luminance( rgb ).toVar();
  const shadowMask = float( 1.0 ).sub( smoothstep( 0.0, 0.58, lum ) );
  const highMask   = smoothstep( 0.42, 1.0, lum );
  rgb.addAssign( uShadowTint.mul( shadowMask ).mul( uSplit ) );   // uShadowTint = Color(0.020, 0.045, 0.115)
  rgb.addAssign( uHighTint.mul( highMask ).mul( uSplit ) );       // uHighTint   = Color(0.115, 0.055, -0.030)

  // --- 暗角 ---
  const centered = screenUV.sub( 0.5 ).mul( vec2( uAspect, 1.0 ) );
  const vig = float( 1.0 ).sub( smoothstep( uVigInner, uVigOuter, length( centered ) ) );
  rgb.mulAssign( float( 1.0 ).sub( uVigAmount.mul( float( 1.0 ).sub( vig ) ) ) );

  // --- 胶片颗粒（IGN 白噪声，逐帧变化）---
  const grainSeed = screenCoordinate.add( vec2( uTime.mul( 311.7 ), uTime.mul( 137.3 ) ) );
  const grain = interleavedGradientNoise( grainSeed ).sub( 0.5 );
  rgb.addAssign( grain.mul( uGrain ) );

  return vec4( rgb.clamp( 0.0, 1.0 ), 1.0 );
} )();
```

要点：
- **颗粒必须在 tonemap 之后**加（在线性域加会随曝光变化，且会被 tonemap 压缩）。
- 暗角的 `smoothstep(inner, outer, r)` 要保证 `inner < outer`（顺序反了在 GLSL/WGSL 里是未定义行为）。
- `interleavedGradientNoise(p)` 实测源码：`fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))))`，
  参数是 `vec2`，返回 `float`；**不要传 `vec3`**（会报类型不匹配）。
- 用统一的 `uTime` 驱动颗粒/湍流，而不是内建 `time`——这样能"冻结帧"做 A/B 差分（见 §5）。
- `luminance()` 是 TSL 内置（返回 `float`），等价于 `dot(rgb, vec3(0.2126, 0.7152, 0.0722))`。

### 2.6 输出链路：ACES + sRGB 只做一次

r187 的 `RenderPipeline` 默认 `outputColorTransform = true`：它会在渲染最后自动
`renderOutput(outputNode, context.toneMapping, context.outputColorSpace)`
（`context.toneMapping` 就是 `renderer.toneMapping`）。
内部细节（实测源码）：

```js
// RenderOutputNode.setup({ context })
const toneMapping = ( this._toneMapping !== null ? this._toneMapping : context.toneMapping ) || NoToneMapping;
const outputColorSpace = ( this.outputColorSpace !== null ? this.outputColorSpace : context.outputColorSpace ) || NoColorSpace;
// 流程：unpremultiplyAlpha → toneMapping → workingToColorSpace → premultiplyAlpha
```

因此有两条**互斥**的正确路线：

**路线 A（默认，最省心）**：不在 outputNode 里调 `renderOutput`，只设：
```js
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.outputColorSpace = THREE.SRGBColorSpace;
pipeline.outputNode = hdrComposite;   // 线性 HDR，交给 pipeline 自动 tonemap
```
此时调色只能放在 tonemap **之前**（HDR 域）。

**路线 B（本项目采用，能在显示空间调色）**：手动接管输出变换：
```js
pipeline.outputColorTransform = false;   // ★ 关掉自动变换
pipeline.outputNode = graded;            // graded 内部已 renderOutput(..., ACES, sRGB)
```

**双重 tonemap 的判定证据**：页面把 HDR 值 4.0 的纯色（R=G=B=4）灌进合成链，用一个全屏探针
（`uProbeMode = 2`）读出最终像素。

| 情况 | 期望 8bit 值 |
|------|--------------|
| 正确（ACES + sRGB 各一次） | **250** （精确 249.57） |
| 错误（输出变换被做两次） | 224.82 → **225** |
| 实测 | **[250,250,250]**，Δ = 0.43 |

JS 侧复刻 ACES 用于算期望值（幂等推导，不含任何 GPU）：

```js
// ACES input/output 矩阵 + RRTAndODTFit + sRGB OETF
function rrtOdtFit( v ) {
  const a = v * ( v + 0.0245786 ) - 0.000090537;
  const b = v * ( 0.983729 * v + 0.4329510 ) + 0.238081;
  return a / b;
}
```

> 若实测是 225 而不是 250，说明 `outputColorTransform` 没关——那是最常见的"画面偏灰/对比度发闷"的元凶。

---

## 3. r187 API 速查表（全部实测，非猜测）

`three/webgpu` 导出 **637** 个符号，`three/tsl` 导出 **819** 个符号（`r187`）。
校验方式：把 `build/*.js` 与 `three.core.js` 下载到本地，在 node 里 `await import()` 后 `Object.keys()`——
**不要用正则解析 export 语句**，会漏（见坑 6）。

| 名称 | 位置 | 实测签名 / 说明 |
|------|------|-----------------|
| `RenderPipeline` | webgpu | `new RenderPipeline(renderer)`；`.outputNode`、`.outputColorTransform`、`.render()` |
| `PostProcessing` | webgpu | `class extends RenderPipeline`，**deprecated since r183** |
| `pass` | tsl | `pass(scene, camera, options?)` → `PassNode` |
| `passTexture` | tsl | `passTexture(passNode, texture)` → `PassTextureNode` |
| `texture` | tsl | `texture(tex, uv?)` |
| `getViewPosition` | tsl | `(screenPosition, depth01, projectionMatrixInverse)` → view space xyz |
| `projectionDepth` | tsl | `(depth01, near, far)`；非 log depth 时原样返回 |
| `renderOutput` | tsl | `(colorNode, toneMapping?, outputColorSpace?)` → `RenderOutputNode` |
| `toneMapping` | tsl | `toneMapping(node, THREE.ACESFilmicToneMapping)` |
| `Loop` | tsl | `Loop(n, ({i}) => {})` 或 `Loop({start,end,type,condition}, cb)` |
| `If` / `select` | tsl | `If(cond, thenCb).Else(elseCb)` / `select(cond, a, b)` |
| `Fn` | tsl | `Fn(([args], builder) => {...})`，必须调用 `()` 求值 |
| `uniform` / `uniformArray` / `reference` | tsl | `uniform(value)`；`reference('near','float',camera)` |
| `uv` / `screenUV` / `screenCoordinate` / `screenSize` | tsl | 屏幕 UV / 像素坐标 / 分辨率 |
| `interleavedGradientNoise` | tsl | `(vec2)` → `float`，`fract(52.98…*fract(dot(p,…)))` |
| `vogelDiskSample` | tsl | `(sampleIndex, samplesCount, phi)` → `vec2`，goldenAngle 2.399963… |
| `luminance` / `saturation` / `vibrance` | tsl | 颜色工具，`luminance(vec3)` → float |
| `mrt` / `MRTNode` | tsl | 多渲染目标（本项目的 god rays 不需要） |
| `NodeMaterial` / `QuadMesh` | webgpu | 自定义全屏 pass 的载体 |
| `RendererUtils.resetRendererState / restoreRendererState` | webgpu | 自定义 pass 里保存/恢复 renderer 状态 |
| `NodeUpdateType.FRAME` | webgpu | `{NONE:'none', FRAME:'frame', RENDER:'render', OBJECT:'object'}` |
| `PCFShadowMap` | webgpu | 值 `1`；**`PCFSoftShadowMap` 已移除** |
| `ACESFilmicToneMapping` | webgpu | 值 `4` |
| `SRGBColorSpace` | webgpu | `'srgb'` |
| `bloom` | **addons** `tsl/display/BloomNode.js` | `(node, strength, radius, threshold)` |
| `dof` | **addons** `tsl/display/DepthOfFieldNode.js` | `(node, viewZNode, focusDistance, focalLength, bokehScale)` |
| `godrays` | **addons** `tsl/display/GodraysNode.js` | `(depthNode, camera, light)`（本项目未用，但可作为参考实现） |
| `film` | **addons** `tsl/display/FilmNode.js` | `(inputNode, intensity)` 颗粒+暗角+扫描线 |
| `gaussianBlur` | **addons** `tsl/display/GaussianBlurNode.js` | `(node, direction, sigma, steps, resolution)` |

r187 `examples/jsm/tsl/display/` 下共 **51** 个后处理节点（含 `SSRNode / SSAONode / SSGINode /
GTAONode / FXAANode / SMAANode / Lut3DNode / MotionBlur / OutlineNode / BilateralBlurNode / CRT / Sepia /
SharpenNode / LensflareNode …`），需要时直接引。

---

## 4. 踩坑清单（每一条都真实踩到了）

1. **`resetRendererState(renderer, null)` 会让页面直接白屏**
   报错：`TypeError: Cannot set properties of null (setting 'toneMapping') at saveRendererState`。
   原因：`function saveRendererState( renderer, state = {} )` 的默认参数**只在 `state === undefined` 时生效**。
   模块级变量必须写成 `let _rendererState;`（**不能**写 `= null`）。这是从 `GodraysNode` 抄骨架时最容易抄错的一行。

2. **`PostProcessing` 已改名**：r183 起 `PostProcessing extends RenderPipeline` 并 deprecation warn。
   功能正常，warn 只出现一次。要"零 warn"就自己改叫 `RenderPipeline`。

3. **`bloom / dof / godrays / film` 不在 `three/tsl` 主包里**，在 `examples/jsm/tsl/display/*`。
   需要 importmap 第三条 `three/addons/` → unpkg `examples/jsm/`。

4. **`getTexture('depth')` ≠ `getTextureNode('depth')`**：前者返回 `Texture`，后者返回节点。
   TSL 图里混用会得到 `undefined` 采样或类型错误。

5. **`PCFSoftShadowMap` 在 r187 已移除**，用 `PCFShadowMap`（否则阴影不显示/报错）。

6. **TSL 导出名不要查教程/用正则解析 build 文件**：r187 的 `three.tsl.js` 只有 1 条
   `export { ... }`（在 4 万行处），正则很容易漏掉 `uv` 这类短名。
   正确做法是本地 `await import('file:///.../three.tsl.js')` 然后 `Object.keys()`。

7. **`Clock` 在 r187 已弃用**（`THREE.Clock: This module has been deprecated`），换 `performance.now()`。

8. **自定义 pass 的 `updateBefore` 是在场景渲染调用链内部触发的**
   （实测栈：`_renderObjectDirect → updateBefore`），因此首帧时它拿到的是**上一帧**的深度图，
   会有 1 帧滞后。相机静止时不可见；相机快速运动时需要接受这点（官方 `GodraysNode` 同样如此）。

9. **`NodeMaterial.fragmentNode` 必须连 `contextNode`**：
   `this._material.contextNode = context( builder.getSharedContext() )`，否则 TSL 图无法共享渲染上下文。

10. **半分辨率 pass 在强对比边缘会有轻微块感**（本项目 `resolutionScale = 0.5`）。
    要更锐利就提到 0.75/1.0，代价是 raymarch 像素数翻倍。

11. **Windows PowerShell 写文件的两个坑**（做自动验收脚本时踩到）：
    - `node -e "..."` 里带嵌套引号的字符串替换在 pwsh 下引号会被吞 → `SyntaxError: missing ) after argument list`。
    - `Set-Content -Encoding UTF8` 会写入 **BOM**，导致 `node --check` 报
      `SyntaxError: Invalid or unexpected token`（文件开头变成 `﻿#!/usr/bin/env node`）。
    - 结论：批量改文件用编辑器 API（`fs.writeFileSync(p, s, 'utf8')` 于一个临时 `.cjs`），
      不要用 PowerShell 内联 node。
    - 同理 `Get-Content $f -Raw` **不带 `-Encoding UTF8`** 会按 GBK 解码 UTF-8 中文注释，
      中文被吞后还会把下一行粘过来，产生假的语法错误。

12. **`select` 与 `mix` 都能做遮罩，但语义不同**：`select(boolNode, a, b)` 是布尔选择（用于探针开关），
    `mix(a, b, floatNode)` 是插值（用于效果强度）。探针遮罩一开始用 `mix` 写会导致半强度色块，
    断言失败。

---

## 5. 自动验收方法论（为什么这些数字可信）

图"看着有光晕"不算证据。`proto_postfx.mjs` 用**差分 + 绝对像素断言**两条腿走：

### 5.1 可冻结的 A/B 差分

页面暴露 `window.__postfx.api`：

```js
api.freeze( true )        // 冻结时间 → 场景动画/颗粒/湍流全部静止
api.bloom( 0 ) / api.shafts( 0 ) / api.bokeh( 0 ) / api.vig( 0 ) / api.grain( 0 ) / api.split( 0 )
api.probe( 0 | 1 | 2 )
api.read()                // 读回当前所有参数（断言"确实改到了"）
api.bloomUniform( 'strength', 0.9 )   // 直接改 BloomNode 的 uniform
```

冻结后连拍两帧，`meanAbsDiff = 0.0047 / 255` —— 这就是**噪声基线**。
任何效果的"关闭 vs 开启"差分只要远大于它，就证明该效果真的改动了像素：

| 对比 | meanAbsDiff | 相对基线 |
|------|-------------|----------|
| 噪声基线（两帧全同） | 0.0047 | 1× |
| bloom 关 | 5.40 | 540× |
| shafts 关 | 11.13 | 1113× |
| dof 关 | 16.77 | 1677× |
| 暗角关 | 11.69 | 1169× |
| 颗粒关 | 3.40 | 340× |
| S 曲线+split 关 | 3.69 | 369× |

### 5.2 绝对像素断言（不依赖差分）

- **暗角**：中心亮度 **85.13** vs 四角 **26.40**，比值 **3.22**。
- **景深**：高梯度像素占比（阈值 16/255）在"背景墙区域" `R_WALL=[0.15,0.10,0.85,0.40]`
  上 关=**32.61%** → 开=**27.04%**（**1.21×**），平均梯度 18.16 → 16.46。
  > 只看全图平均梯度只有 +3.8% 的差别（大面积平滑区稀释），所以必须限定到有细节的区域 + 数边缘像素。
- **双重 tonemap**：全屏探针像素 **[250,250,250]** vs 单次变换期望 **249.57**（Δ 0.43），
  二次变换值 **224.82**（Δ 25.18）——差 25 个灰阶，不会误判。
- **颗粒**：关闭时 diff 3.40（且冻结两帧 diff 0.0047 → 说明颗粒是唯一逐帧噪声源）。
- **参数恢复**：所有 A/B 完成后恢复参数，终图 vs 首图 diff = 0.0169，证明 `api.read()` 里的值确实生效。

### 5.3 零依赖 PNG 解码

`proto_postfx.mjs` 用 Node 内置 `zlib.inflateSync` 自己解 PNG（支持 5 种 unfilter + RGB/RGBA/灰度），
不引入 sharp/jimp 之类的依赖。解析出来的像素用于上面所有指标。

### 5.4 控制台采集

`page.on('console')` 收 `log/warn/error`，`page.on('pageerror')` 收未捕获异常；
断言 **console error = 0**、pageerror = 0。产物 `shots/postfx/report.json` 里同时保存原始日志。

---

## 6. 可复用片段（直接拷）

### 6.1 最小可用的 TSL 后处理骨架

```js
import * as THREE from 'three/webgpu';
import { pass, Fn, uniform, vec4, renderOutput, screenUV, smoothstep, float } from 'three/tsl';
import { bloom } from 'three/addons/tsl/display/BloomNode.js';
import { dof } from 'three/addons/tsl/display/DepthOfFieldNode.js';

const renderer = new THREE.WebGPURenderer( { antialias: false } );
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.outputColorSpace = THREE.SRGBColorSpace;
await renderer.init();

const scenePass  = pass( scene, camera );
const color      = scenePass.getTextureNode( 'output' );
const viewZ      = scenePass.getViewZNode( 'depth' );

const bloomPass = bloom( color, 0.55, 0.32, 0.72 );
const dofPass   = dof( color, viewZ, uniform( 9.6 ), uniform( 3.2 ), uniform( 9.5 ) );

const output = Fn( () => {
  const hdr = dofPass.rgb.add( bloomPass.rgb );
  const c = renderOutput( vec4( hdr, 1.0 ), THREE.ACESFilmicToneMapping, THREE.SRGBColorSpace );
  return vec4( c.rgb, 1.0 );
} )();

const pipeline = new THREE.RenderPipeline( renderer );
pipeline.outputColorTransform = false;
pipeline.outputNode = output;
renderer.setAnimationLoop( () => pipeline.render() );
```

### 6.2 自定义全屏 pass 模板（任意效果）

把 §2.4.1 的 `VolumetricShaftsNode` 换成你的 `fn()` 即可：`ctor( uniforms + RenderTarget + NodeMaterial )`、
`setSize`、`updateBefore`（reset → setRenderTarget → QuadMesh.render → restore）、
`setup`（`contextNode` + `fragmentNode` + `needsUpdate` + `return passTexture`）。

### 6.3 深度重建世界位置（一行版）

```js
const worldPos = cameraWorldMatrix.mul( vec4(
  getViewPosition( uv(), projectionDepth( depthTex.sample( uv() ).r, cameraNear, cameraFar ),
                   cameraProjectionMatrixInverse ).xyz, 1.0 ) ).xyz;
```

---

## 7. 文件清单

| 文件 | 说明 |
|------|------|
| `proto_postfx.html` | 单文件验证页（656 行）：场景 + 6 项后处理 + HUD + 自动验收 API |
| `proto_postfx.mjs` | 截图/验收脚本（530 行）：Edge 158 + 零依赖 PNG 解码 + 15 项断言 |
| `shots/postfx/00_main.png` | 主画面 |
| `shots/postfx/02_probe_fullscreen.png` | 无双重 tonemap 探针（全屏 [250,250,250]） |
| `shots/postfx/03_bloom_off.png` … `08_grade_off.png` | 各效果关闭的 A/B 对照 |
| `shots/postfx/09_final.png` | 交付主图（bloom + dof + 体积光 + 暗角 + 颗粒 + split toning 全开） |
| `shots/postfx/report.json` | 15 项断言结果 + 控制台原文 |

**最终画面里应该能同时看到**：中央金属球周围的高光光晕（bloom）、
远处背景墙网格被虚化而近处地面网格锐利（dof）、
三根从画面上方斜向下打来且被球体截断的青色光柱（raymarch 体积光，带百叶窗条纹）、
四角明显压暗（暗角）、细密噪点（颗粒）、暗部偏蓝亮部偏暖（split toning）。
