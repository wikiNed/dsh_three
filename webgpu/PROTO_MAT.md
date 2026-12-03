# three r187 · WebGPU NodeMaterial 材质能力验证（PROTO_MAT）

> 目标：在 `three@0.187.0` 的 **WebGPU** 渲染器上，把旧 WebGL 版的材质做法（Canvas 程序化贴图 + `onBeforeCompile` 注入 GLSL）**原样迁移到 NodeMaterial/TSL**，并核实 r187 里五个自定义入口的真实写法。
>
> 本文所有结论都来自实跑源码（`three.webgpu.js` / `three.tsl.js` 的 r187.0 构建产物）+ 浏览器实测，不是凭记忆。

---

## 0. TL;DR

| 能力 | r187 写法 | 结论 |
|---|---|---|
| Canvas 贴图上 `map` | `mat.map = tex`，`tex.colorSpace = SRGBColorSpace` | ✅ 自动解码；**会自动乘 `material.color`** |
| 数据贴图 `normalMap/roughnessMap/metalnessMap/aoMap` | `tex.colorSpace = NoColorSpace` | ✅ 采样通道固定：rough=`.g`、metal=`.b`、ao=`.r` |
| `repeat` / `wrap` | `tex.repeat.set(x,y)`、`tex.wrapS/T = RepeatWrapping` | ✅ 直接在 Texture 上设即可 |
| `colorNode` | `mat.colorNode = <vec4/vec3 node>` | ✅ 完全替换漫反射底色，光照/高光仍由标准 PBR 计算 |
| `normalNode` | `mat.normalNode = normalMap( texture( t ), scale )` | ✅ **必须是视空间法线** |
| `emissiveNode` | `mat.emissiveNode = Fn( () => ... )()` | ✅ 在 `setupLighting` 里**加到 outgoingLight 之后**，早于 tonemapping |
| `positionNode` | `mat.positionNode = positionLocal.add(...)` | ✅ 顶点位移；**法线不会自动重算** |
| `fragmentNode` | `mat.fragmentNode = Fn( () => vec4 )()` | ✅ 整体接管片元输出（无内置光照），仍会被 tonemapping |
| 旧 `onBeforeCompile` 背光透射 | `emissiveNode` 纯节点实现 | ✅ 完全等价，见 §5 |
| 双面法线翻转 | 不用手写：`normalView` 已内含 `negateOnBackSide()` | ✅ `side = DoubleSide` 即正确 |
| `PCFSoftShadowMap` | 已移除 → 自动回退 `PCFShadowMap` | ⚠️ 有 warning |
| per-material `envMapIntensity` | 只有材质自己有 `envMap` 才生效 | ⚠️ 否则读 `scene.environmentIntensity` |

---

## 1. 环境与最小脚手架

### 1.1 浏览器

必须用**新版 Edge/Chrome**（实测 `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`，版本 158）：

- r187 生成的 WGSL 里有 `@interpolate(flat, either)`，**Chrome 120 的 Tint 不认**（报 shader 编译错）。
- 新版 Edge 在 `file://` 协议下 **WebGPU 可用**（不需要起 http server），Chrome 的 WebGPU 也不强制 https。

### 1.2 importmap

```html
<script type="importmap">
{
  "imports": {
    "three/webgpu": "https://unpkg.com/three@0.187.0/build/three.webgpu.js",
    "three/tsl":    "https://unpkg.com/three@0.187.0/build/three.tsl.js"
  }
}
</script>
<script type="module">
import * as THREE from 'three/webgpu';
import {
  Fn, uniform, texture, uv, normalMap,
  color, vec2, vec3, vec4, float,
  positionLocal, normalLocal, normalView, time,
  cameraViewMatrix, smoothstep, mix, pow, max, sin, dot, length,
} from 'three/tsl';
</script>
```

> `three/tsl` 是**独立 bundle**，必须单独映射；`three/webgpu` 不会把 TSL 挂到 `THREE` 上（`THREE.TSL` 只是命名空间对象，节点函数要从 `three/tsl` import）。

### 1.3 Renderer 初始化（实跑版本）

```js
const renderer = new THREE.WebGPURenderer( { antialias: true } );
renderer.setPixelRatio( Math.min( devicePixelRatio, 2 ) );
renderer.setSize( innerWidth, innerHeight );
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.98;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;   // PCFSoftShadowMap 在 r187 已移除，见 §7
await renderer.init();                           // ⚠️ 必须 await，之后才有 backend
document.body.appendChild( renderer.domElement );
```

**关键认知：** r187 里 tone mapping 不在材质里做。渲染器把场景渲进线性 HDR 的 render target，最后再用一个全屏 quad 统一做 `renderOutput( renderer.toneMapping, renderer.currentColorSpace )`：

```js
// three.webgpu.js（r187）约 18715 行
output = texture( outputTarget, screenUV ).renderOutput( renderer.toneMapping, renderer.currentColorSpace );
```

所以**材质节点的输出（含 emissiveNode / fragmentNode）天然在 tonemapping 之前** —— 这正是旧 GLSL `gl_FragColor.rgb += ...` 的注入时机。§5 的等价性就建立在这上面。

---

## 2. CanvasTexture 接入

### 2.1 规则表（照做即可）

| 用途 | 属性 | `colorSpace` | 采样通道 | 备注 |
|---|---|---|---|---|
| 基础色 | `mat.map` | `THREE.SRGBColorSpace` | `.rgb` | 自动 `× material.color`、`× materialColor`（顶点色） |
| 法线 | `mat.normalMap` | `THREE.NoColorSpace` | 切线空间 `.xyz`（RGB 打包，默认 `NormalRGPacking` 取 `.xy`） | `normalScale` 是 vec2 |
| 粗糙度 | `mat.roughnessMap` | `THREE.NoColorSpace` | **`.g`** | 与 `material.roughness` 相乘 |
| 金属度 | `mat.metalnessMap` | `THREE.NoColorSpace` | **`.b`** | 与 `material.metalness` 相乘 |
| 环境光遮蔽 | `mat.aoMap` | `THREE.NoColorSpace` | **`.r`** | `ao = 1 - (1-r) * aoMapIntensity` |
| 自发光/遮罩等 | — | 视用途 | — | 需要发光色用 `emissiveNode` 更方便 |

```js
const tex = new THREE.CanvasTexture( canvas );
tex.colorSpace = THREE.SRGBColorSpace;      // 颜色贴图
tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
tex.repeat.set( 2, 1 );                     // UV 放大 2 倍
tex.anisotropy = Math.min( 8, renderer.getMaxAnisotropy() );
tex.needsUpdate = true;                     // Canvas 内容变了才需要
```

### 2.2 内部机制（r187 源码，`three.tsl.js`）

`material.map` 不是由 `colorNode` 接的，而是走 `MaterialNode.COLOR`：

```js
// three.tsl.js Class MaterialNode.setup()，MaterialNode.COLOR 分支（约 22410 行）
const colorNode = material.color !== undefined ? this.getColor( scope ) : vec3();
let node;
if ( material.map && material.map.isTexture === true ) {
  node = colorNode.mul( this.getTexture( 'map' ) );   // ← color × map
} else {
  node = colorNode;
}
```

- `getTexture( 'map' )` 返回 `texture( material.map )`，`TextureNode` 内部按 `texture.colorSpace` 决定是否做 `colorSpaceToWorking`（这就是为什么数据图必须是 `NoColorSpace`：否则会被当 sRGB 反解码）。
- 环境光遮蔽在 `setupAmbientOcclusion()` 里自动接入：`if ( aoNode === null && builder.material.aoMap ) aoNode = materialAO;`，所以**只要设了 `material.aoMap` 就生效**，不需要 `aoNode`。
- 反过来，一旦你设了 `colorNode`，`MaterialNode.COLOR` 就被整段替换（`setupDiffuseColor` 里是 `let colorNode = this.colorNode ? vec4( this.colorNode ) : materialColor;`），**`map` 和 `color` 都不会再自动参与** —— 需要自己乘：

```js
// ✅ 用 colorNode 时手动组合贴图
mat.colorNode = texture( myColorTex ).rgb.mul( color( 0x88a0b8 ) );
```

### 2.3 可复用：程序化贴图工具链

```js
function clamp01( v ) { return v < 0 ? 0 : v > 1 ? 1 : v; }
function clamp255( v ) { return v < 0 ? 0 : v > 255 ? 255 : v | 0; }

function canvas2d( size ) {
  const c = document.createElement( 'canvas' );
  c.width = c.height = size;
  return [ c, c.getContext( '2d', { willReadFrequently: true } ) ];
}

/** 高度图 → 切线空间法线图（Sobel 差分，Y 轴按 OpenGL/three 约定） */
function heightToNormal( heightCanvas, strength ) {
  const size = heightCanvas.width;
  const src = heightCanvas.getContext( '2d', { willReadFrequently: true } )
    .getImageData( 0, 0, size, size ).data;
  const [ out, octx ] = canvas2d( size );
  const img = octx.createImageData( size, size );
  const lum = ( x, y ) => {
    const X = ( x + size ) % size, Y = ( y + size ) % size;
    return src[ ( Y * size + X ) * 4 ] / 255;      // 高度存在 R 通道
  };
  for ( let y = 0; y < size; y ++ ) {
    for ( let x = 0; x < size; x ++ ) {
      const dx = ( lum( x + 1, y ) - lum( x - 1, y ) ) * strength;
      const dy = ( lum( x, y + 1 ) - lum( x, y - 1 ) ) * strength;
      let nx = - dx, ny = dy, nz = 1.0;
      const l = Math.hypot( nx, ny, nz );
      nx /= l; ny /= l; nz /= l;
      const i = ( y * size + x ) * 4;
      img.data[ i ]     = clamp255( ( nx * 0.5 + 0.5 ) * 255 );
      img.data[ i + 1 ] = clamp255( ( ny * 0.5 + 0.5 ) * 255 );
      img.data[ i + 2 ] = clamp255( ( nz * 0.5 + 0.5 ) * 255 );
      img.data[ i + 3 ] = 255;
    }
  }
  octx.putImageData( img, 0, 0 );
  return out;
}

/**
 * 一次生成 color / normal / roughness / ao 四张画布。
 * @param {(x:number,y:number,size:number)=>{c:number[],h:number,r:number,ao:number}} fn
 */
function buildMaps( size, fn, normalStrength = 1.0 ) {
  const [ colorC, colorX ] = canvas2d( size );
  const [ heightC, heightX ] = canvas2d( size );
  const [ roughC, roughX ] = canvas2d( size );
  const [ aoC, aoX ] = canvas2d( size );
  const colorI = colorX.createImageData( size, size );
  const heightI = heightX.createImageData( size, size );
  const roughI = roughX.createImageData( size, size );
  const aoI = aoX.createImageData( size, size );
  for ( let y = 0; y < size; y ++ ) {
    for ( let x = 0; x < size; x ++ ) {
      const o = fn( x, y, size );
      const i = ( y * size + x ) * 4;
      colorI.data[ i ] = clamp255( o.c[ 0 ] ); /* g,b 同理 */ colorI.data[ i + 3 ] = 255;
      const hv = clamp255( clamp01( o.h ) * 255 );
      heightI.data[ i ] = heightI.data[ i + 1 ] = heightI.data[ i + 2 ] = hv; heightI.data[ i + 3 ] = 255;
      /** roughness 必须写进 **G 通道**，R/B 随便填 */
      roughI.data[ i ] = roughI.data[ i + 1 ] = roughI.data[ i + 2 ] = clamp255( clamp01( o.r ) * 255 );
      roughI.data[ i + 3 ] = 255;
      aoI.data[ i ] = aoI.data[ i + 1 ] = aoI.data[ i + 2 ] = clamp255( clamp01( o.ao ) * 255 );
      aoI.data[ i + 3 ] = 255;
    }
  }
  colorX.putImageData( colorI, 0, 0 );
  heightX.putImageData( heightI, 0, 0 );
  roughX.putImageData( roughI, 0, 0 );
  aoX.putImageData( aoI, 0, 0 );
  return { color: colorC, height: heightC, rough: roughC, ao: aoC, normal: heightToNormal( heightC, normalStrength ) };
}

function mkTex( canvas, { srgb = false, rx = 1, ry = 1, clamp = false } = {} ) {
  const t = new THREE.CanvasTexture( canvas );
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.wrapS = t.wrapT = clamp ? THREE.ClampToEdgeWrapping : THREE.RepeatWrapping;
  t.repeat.set( rx, ry );
  t.anisotropy = Math.min( 8, renderer.getMaxAnisotropy() );
  return t;
}
```

> 灰度图写 R=G=B 三通道即可：`roughnessMap` 读 `.g`、`aoMap` 读 `.r`，都能拿到同一个值。

### 2.4 贴图接法的实测验证

页面里六个材质球全部走 `map + normalMap + roughnessMap + aoMap`，然后用 `type:'...'` 探针回读：

```
map         colorSpace="srgb"  wrapS=1000 wrapT=1000 repeat=2×1     // 1000 = THREE.RepeatWrapping
normalMap   colorSpace="" (=THREE.NoColorSpace)  scale=1.15
roughnessMap colorSpace="" → 采样 .g × material.roughness=1
aoMap       colorSpace="" → 采样 .r, intensity=1
```

肉眼验证：木球有年轮 + 钝高光；布球哑光有织纹；金属球强拉丝高光；玻璃球透射；陶瓷球 clearcoat 硬高光；纸球低反光发白 —— 粗糙度/法线差异清楚。`repeat` 也直接体现：窗帘把同一张布料贴图 `repeat(6,5)` 铺满 3.2×3.0m 的布。

---

## 3. NodeMaterial 五个自定义入口 —— 真实语义与写法

r187 的 `NodeMaterial` 在编译片元阶段时会按分支决定用哪些节点（`three.tsl.js` `NodeMaterial#setupFragNode`）：

```js
if ( this.fragmentNode === null ) {
  this.setupDiffuseColor( builder );     // ← colorNode / materialColor / opacity / alphaTest
  this.setupAmbientOcclusion( builder ); // ← aoNode / material.aoMap
  this.setupVariants( builder );         // ← metalness/roughness/emissive 等 PBR 参数
  const outgoingLightNode = this.setupLighting( builder );  // ← 光照 + emissiveNode
  const basicOutput = vec4( outgoingLightNode, diffuseColor.a ).max( 0 );
  resultNode = this.setupOutput( builder, basicOutput );    // ← fog / premultipliedAlpha
  // …MSR/MRT…
} else {
  // fragmentNode 存在：上面整套全部跳过
  resultNode = this.setupOutput( builder, this.fragmentNode );
}
```

### 3.1 `colorNode` —— 替换漫反射底色

```js
const m = new THREE.MeshStandardNodeMaterial( { roughness: 0.34, metalness: 0.05 } );
const stripes = smoothstep( float( - 0.45 ), float( 0.45 ), sin( uv().y.mul( 56.55 ) ) );
m.colorNode = mix( color( 0x14486e ), color( 0xffc46b ), stripes );
```

- 生效位置：`setupDiffuseColor()` 的 `diffuseColor`，之后照常走 BRDF。
- **会顶掉 `map` 与 `material.color`**（见 §2.2），要两者共存就自己乘。
- `uv()` 是 fragment 可用节点；`uv().y` 是 0..1 的 v。
- 也可以用 `texture( t )` 直接当 colorNode（等于自建 map 通道）。

### 3.2 `normalNode` —— ⚠️ 必须是**视空间**法线

```js
const dimpleTex = mkTex( tDimple.normal );          // ⚠️ texture() 只接受 THREE.Texture
const m = new THREE.MeshStandardNodeMaterial( { color: 0xcfd6dd, roughness: 0.40, metalness: 0.30 } );
m.normalNode = normalMap( texture( dimpleTex ), vec2( 1.6, 1.6 ) );
```

- 生效位置：`SetupNormal` / `NodeMaterial#setupNormal() { return this.normalNode ? vec3( this.normalNode ) : materialNormal; }`，随后进入光照（视空间）。
- `normalMap( node, scaleNode )` 是 TSL 的 `NormalMapNode`：内部做 `unpackNormal(.xy)` → `vec3(normal.xy*scale, normal.z)` → `TBNViewMatrix.mul(...).normalize()`，**输出已经是视空间**，直接赋给 `normalNode` 就对了。
- 若要手写法线：先算出**物体/局部空间**法线，再 `transformNormalToView( n )`。
- 不要给 `normalNode` 传世界空间法线（`normalWorld`），否则光照会整体错位。

### 3.3 `emissiveNode` —— 加到 outgoingLight，**早于 tonemapping**

```js
const m = new THREE.MeshStandardNodeMaterial( { color: 0x0a0e14, roughness: 0.4 } );
const rings = pow( max( sin( positionLocal.y.mul( 26.0 ).sub( time.mul( 2.4 ) ) ), float( 0.0 ) ), float( 6.0 ) );
m.emissiveNode = vec3( 0.12, 0.85, 1.0 ).mul( rings ).mul( 3.0 );
```

源码位置（`NodeMaterial#setupLighting`）：

```js
let outgoingLightNode = this.setupOutgoingLight( builder );
if ( lightsNode && ... ) outgoingLightNode = lightingContext( ... );   // 全部光照
// EMISSIVE
if ( ( emissiveNode && emissiveNode.isNode === true ) || ( material.emissive && ... ) ) {
  emissive.assign( vec3( emissiveNode ? emissiveNode : materialEmissive ) );
  outgoingLightNode = outgoingLightNode.add( emissive );               // ← 直接相加
}
return outgoingLightNode;
```

要点：

1. 它是**加法**（等价 `gl_FragColor.rgb +=`），不是替换，也不是自发光材质。
2. `emissiveNode` 存在时**不会**乘 `material.emissiveIntensity`，强度写进节点里。
3. 位置在全场景光照之后、`setupOutput` 之前；而 `setupOutput` 只做 fog/预乘 alpha，tonemapping 在渲染器最后的 output pass —— 所以**注入点 = 旧 GLSL 在 tonemapping 之前**，完全等价。
4. 因为不参与着色，写多亮就是多亮（受 tonemapping 压缩），适合做透光/自发光/灯带。

### 3.4 `positionNode` —— 顶点位移，**法线不会自动重算**

```js
const m = new THREE.MeshStandardNodeMaterial( { color: 0x8fa9c8, roughness: 0.48 } );
const lumps = sin( positionLocal.x.mul( 31.0 ) )
  .mul( sin( positionLocal.y.mul( 27.0 ) ) )
  .mul( sin( positionLocal.z.mul( 35.0 ) ) );
m.positionNode = positionLocal.add( normalLocal.mul( lumps.mul( 0.030 ) ) );
```

- 生效在**顶点阶段**（`setupPosition`），`positionLocal` 会被重新 assign。
- 法线/切线**不会**根据位移重算 —— 高光会"停在旧法线"上。这正是上面这个 chip 想演示的坑：要正确，得用位移场的梯度自己算 `normalNode`（或用顶点属性派生法线）。
- 注意坐标系：`positionLocal` 是物体局部空间；`normalLocal` 也是。不要混 `positionWorld`。
- 在 fragment 里同样能读 `positionLocal`（它是 varying，颜色/透光会用到，见 §5）。

### 3.5 `fragmentNode` —— 整体接管片元

```js
const m = new THREE.MeshStandardNodeMaterial( { roughness: 0.5 } );
m.fragmentNode = Fn( () => {
  const d = length( positionLocal.xz );
  const plasma = sin( d.mul( 26.0 ).sub( time.mul( 2.0 ) ) ).mul( 0.5 ).add( 0.5 );
  const base = mix( vec3( 0.02, 0.05, 0.10 ), vec3( 0.15, 0.75, 0.95 ), plasma );
  const fres = pow( max( float( 1.0 ).sub( max( dot( normalView, positionViewDirection ), float( 0.0 ) ) ), float( 0.0 ) ), float( 2.0 ) );
  return vec4( base.add( vec3( 1.0, 0.45, 0.20 ).mul( fres ) ), 1.0 );
} )();
```

- **整套 PBR 被跳过**：没有光照、没有 fog（`setupOutput` 只做被 `this.fog` 控制的部分，且这里没走 fog 参数）、没有 metalness/roughness 差异。适合做纯程序化/后效风格。
- 返回值必须是 `vec4`（或 `outputStructNode`）；`Fn()` 定义后**要调用** `Fn( () => {...} )()` 拿到 `FunctionCallNode`。
- 仍然会被渲染器最后的 tonemapping + 色彩空间转换处理，所以颜色写线性值。
- ⚠️ 用了 `fragmentNode` 就别指望 `emissiveNode`/`colorNode` 生效。

### 3.6 入口优先级 / 互斥表

| 组合 | 结果 |
|---|---|
| `fragmentNode` 存在 | 其它全部被跳过（只有 fog/预乘 alpha 还会套） |
| `colorNode` 存在 | `map` 与 `material.color` 被忽略（`MaterialNode.COLOR` 不再参与） |
| `normalNode` 存在 | `material.normalMap/bumpMap` 不再参与（`setupNormal` 直接返回它） |
| `emissiveNode` 存在 | `material.emissive/emissiveIntensity` 不再参与 |
| `aoNode` 为 null 且有 `material.aoMap` | 自动用 `materialAO`（`setupAmbientOcclusion`） |
| `positionNode` 存在 | 顶点位置被替换；法线不重算 |

---

## 4. 双面渲染与法线翻转 —— r187 已经帮你翻好了

旧 WebGL 版必须手写：

```glsl
vec3 N = normalize( vNormal ) * ( gl_FrontFacing ? 1.0 : -1.0 );
```

r187 里**不需要**。`normalView` 的构建（`three.tsl.js` 约 17791 行）：

```js
const normalView = Fn( ( builder ) => {
  let node;
  if ( builder.subBuildFn === 'NORMAL' || builder.subBuildFn === 'VERTEX' ) {
    node = normalViewGeometry;
    if ( builder.isFlatShading() !== true ) node = negateOnBackSide( node );  // ← DoubleSide 乘 faceDirection
  } else {
    node = builder.context.setupNormal().context( { getUV: null, getTextureLevel: null } );
  }
  return node;
} )().toVar( 'normalView' );
```

`negateOnBackSide`（约 17664 行）：

```js
const negateOnBackSide = Fn( ( [ vector ], { material } ) => {
  const side = material.side;
  if ( side === BackSide ) vector = vector.mul( - 1 );
  else if ( side === DoubleSide ) vector = vector.mul( faceDirection );  // float(frontFacing)*2-1
  return vector;
} );
```

结论与写法：

```js
mat.side = THREE.DoubleSide;
// 直接用 normalView 就等于旧版的"前/背面自动翻转"
// 旧名 directionToFaceDirection() 自 r185 起弃用，改名 negateOnBackSide()
```

- `material.normalMap` 走 `NormalMapNode` → `TBNViewMatrix`（T/B/N 都来自已翻转的 `normalView`），所以**双面也自动正确**。
- **只有自己写 `normalNode` 时**需要手动翻：`mat.normalNode = negateOnBackSide( myViewSpaceNormal );`（否则背面法线朝内，光照反向）。
- `flatShading` 时不做翻转（面法线由几何导数算，天然朝外）。

---

## 5. 窗帘透光（核心）：用节点 1:1 重写旧 GLSL

### 5.1 旧代码与节点对照

| 旧 GLSL（`onBeforeCompile`） | r187 NodeMaterial |
|---|---|
| `vec3 N = normalize(vNormal) * (gl_FrontFacing ? 1.0 : -1.0);` | `normalView`（已内含翻转，直接当视空间 N） |
| `vec3 L = normalize((viewMatrix * vec4(normalize(uSunDir), 0.0)).xyz);` | `cameraViewMatrix.mul( vec4( uSunDir, 0.0 ) ).xyz.normalize()` |
| `float back = pow(max(0.0, dot(N, L)), 1.7);` | `pow( max( dot( normalView, L ), float( 0.0 ) ), float( 1.7 ) )` |
| `float thin = smoothstep(-0.020, 0.062, vFoldZ);` | `smoothstep( float( -0.020 ), float( 0.062 ), positionLocal.z )` |
| `gl_FragColor.rgb += uCurtainBack * back * (0.22 + 0.78*thin) * vec3(1.00,0.86,0.66);` | `mat.emissiveNode = uTint.mul( uBackStrength ).mul( back ).mul( atten )` |
| 注入时机：`tonemapping_fragment` 之前 | `emissiveNode` 加到 `outgoingLight`，tonemapping 在渲染器 output pass，天然更早 ✅ |

### 5.2 为什么 `vFoldZ` 能直接用 `positionLocal.z`

窗帘几何在**建模时**就把褶皱写进了顶点 z（`PlaneGeometry` 的 z 位移），范围正好对齐旧 shader 的 `smoothstep(-0.020, 0.062, ...)`：

```js
const curtainGeo = new THREE.PlaneGeometry( w, h, 200, 56 );
const pos = curtainGeo.attributes.position;
for ( let i = 0; i < pos.count; i ++ ) {
  const x = pos.getX( i ), y = pos.getY( i );
  const u = ( x + w / 2 ) / w, v = ( y + h / 2 ) / h;
  const wave = Math.sin( u * Math.PI * 2 * 6.0 + 0.6 * Math.sin( u * Math.PI * 2 * 2.5 ) + 0.25 * Math.sin( v * Math.PI * 2 * 1.5 ) );
  pos.setZ( i, 0.021 + 0.041 * wave );     // → z ∈ [-0.020, 0.062]
}
pos.needsUpdate = true;
curtainGeo.computeVertexNormals();
```

- `positionLocal` 是 varying：顶点阶段写入，**fragment 阶段可读**（所以 emissiveNode 能拿它算 thin）。这是旧版要单独传 varying 的 `vFoldZ` 在 TSL 里的替代，**不需要再声明 varying**。
- 褶皱方向：`wave` 的 6 个周期 → 6 条竖向褶皱 → 6 条明暗透射带（实测剖面上有 13 个局部峰 = 6 个周期两侧斜面，符合 `back` 与 `thin` 反相叠加的预期）。

### 5.3 完整可复用代码

```js
import * as THREE from 'three/webgpu';
import {
  Fn, uniform, vec4, vec3, float, cameraViewMatrix,
  normalView, positionLocal, smoothstep, pow, max, dot,
} from 'three/tsl';

// 太阳的"传播方向"（世界空间）：direction = normalize(target - position)
const sunDirWorld = new THREE.Vector3().subVectors( sunTarget, sunPosition ).normalize();

const uSunDir     = uniform( sunDirWorld.clone() );                       // vec3
const uBackStrength = uniform( 1.15 );                                    // 透射强度
const uTint       = uniform( new THREE.Vector3( 1.00, 0.86, 0.66 ) );     // 暖色（线性）

const mat = new THREE.MeshStandardNodeMaterial( {
  color: 0x241f18,          // 布料底色压暗：夜里让透射成为主光
  roughness: 0.96,
  metalness: 0.0,
  side: THREE.DoubleSide,   // 双面 → normalView 自动翻面
} );
mat.map = clothColorTex;    // SRGBColorSpace
mat.normalMap = clothNormalTex;
mat.normalScale = new THREE.Vector2( 0.8, 0.8 );

mat.emissiveNode = Fn( () => {

  // 1) N：视空间法线（DoubleSide 下已乘 faceDirection = float(frontFacing)*2-1）
  const N = normalView;

  // 2) L：世界空间传播方向 → 视空间（等价旧 shader 的 viewMatrix 变换）
  const L = cameraViewMatrix.mul( vec4( uSunDir, 0.0 ) ).xyz.normalize();

  // 3) back：同向 = 正对背光
  const back = pow( max( dot( N, L ), float( 0.0 ) ), float( 1.7 ) );

  // 4) thin：褶皱凸起处更薄（positionLocal.z 在 fragment 可读）
  const thin = smoothstep( float( - 0.020 ), float( 0.062 ), positionLocal.z );

  // 5) 衰减：凹谷 0.22，凸起 1.0
  const atten = float( 0.22 ).add( thin.mul( float( 0.78 ) ) );

  return uTint.mul( uBackStrength ).mul( back ).mul( atten );

} )();   // ⚠️ Fn 定义后要调用

const curtain = new THREE.Mesh( curtainGeo, mat );
curtain.castShadow = false;     // 透光布不投影（否则会在地上投一块死黑）
curtain.receiveShadow = true;
```

调参经验（实测扫过 `uBack ∈ {0, 1.0, 1.15, 1.7}` 与 4 种底色）：

| 参数 | 建议 | 原因 |
|---|---|---|
| 布底色 `color` | 0x241f18（近黑暖褐） | 底色一亮，漫反射就把 emissive 冲淡成"奶油平布" |
| `uBackStrength` | 1.0 ~ 1.3 | 再高会糊成一片白光，褶皱带消失 |
| `sunDir` | 侧后上方斜掠（如 (0.77,-0.21,0.60)） | 正对时整片 back≈1，分不出褶皱；斜掠时 back 随法线变化 5× 以上 |
| `uTint` | (1.00, 0.86, 0.66) | 旧版暖色；可换 (1.0,0.72,0.42) 更"落日" |

### 5.4 量化证据（截图脚本自动跑的对照）

`proto_mat.mjs` 会：读 `uBackStrength.value` → 置 0 → 等 2 帧 → 拍同机位图 → 还原。于是同机位有两张：

- `proto_mat_curtain.png`（uBack=1.15）：布料被暖光透亮，6 条褶皱上亮下暗，明暗差 ~4×；
- `proto_mat_curtain_off.png`（uBack=0）：只剩漫反射+高光+环境，整片暗褐，褶皱几乎不可见。

这组对照直接证明：**画面里的"暖光透射"100% 来自 `emissiveNode`，不是灯光/贴图巧合**。

### 5.5 常见错误

1. ❌ 把 `emissiveNode` 写成 `mat.emissiveNode = Fn( () => {...} )`（忘了调用）→ 节点不会被求值/报类型错。
2. ❌ 用 `normalWorld` 当 N、却用视空间的 L → 点积错乱，透射方向反。
3. ❌ 把 `uSunDir` 当成"光来的方向"（sunPosition-target）→ 背光判断整个反过来；旧 shader 的 `uSunDir` 是**传播方向**（照进来的方向），必须 `target - position`。
4. ❌ 忘了 `castShadow = false` → 双面布投出实心黑影，透光感全毁。
5. ❌ 用 `material.emissive` 想表达透光 → 那是均匀自发光，没有法线/厚度项，看起来像发光塑料。

---

## 6. 周边能力实测

### 6.1 玻璃 `transmission`（MeshPhysicalNodeMaterial）

```js
const glass = new THREE.MeshPhysicalNodeMaterial( {
  color: 0xffffff, metalness: 0, roughness: 0.04,
  transmission: 1.0, thickness: 0.16, ior: 1.45,
  attenuationColor: new THREE.Color( 0xf0fbff ), attenuationDistance: 6.0,
  transparent: false,
} );
glass.normalMap = glassNormalTex;   // 轻微表面扰动，别太强否则像磨砂塑料
glass.normalScale = new THREE.Vector2( 0.35, 0.35 );
```

r187 的折射**不是**用 env 近似，而是采样**视口纹理**（真实场景色，含背后物体）：

```js
// three.webgpu.js 约 2016-2030 行
const viewportBackSideTexture = viewportMipTexture();
const viewportFrontSideTexture = viewportOpaqueMipTexture();
const getTransmissionSample = Fn( ( [ fragCoord, roughness, ior ], { material } ) => {
  const vTexture = material.side === BackSide ? viewportBackSideTexture : viewportFrontSideTexture;
  ...
} );
```

实测：把玻璃球背后的色卡其中一条换成**黑白棋盘**，球里能清楚看到放大/扭曲的棋盘 → 证明采样的是场景而不是纯环境。`material.backdropNode` 在 r187 只影响"是否进透明队列"（渲染器 9394/9426 行判断 `material.transmission > 0 || material.backdropNode.isNode`），**不影响着色**。

### 6.2 `envMapIntensity` 的坑

```js
// three.tsl.js 约 21116 行
const materialEnvIntensity = /*@__PURE__*/ Fn( ( { material } ) => {
  return material.envMap ? material.envMapIntensity : sceneEnvironmentIntensity;
} );
```

→ **材质没挂 `envMap` 时，`material.envMapIntensity` 完全无效**，只能改 `scene.environmentIntensity`（全局）或给材质单独挂 envMap。PMREM 环境用 `PMREMGenerator.fromScene()` 生成后挂 `scene.environment` 即可。

### 6.3 阴影

```js
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;   // r187 只有 Basic/PCF/VSM
```

`THREE.PCFSoftShadowMap` 常量已被移除（传进去会 `warn` 并回退到 `PCFShadowMap`）。验证：`renderer.shadowMap.type === 1`（PCFShadowMap）。

### 6.4 环境光 / PMREM

```js
const pmrem = new THREE.PMREMGenerator( renderer );
const envRT = pmrem.fromScene( envScene, 0.02 );   // envScene 里放几块发光板即可
scene.environment = envRT.texture;
scene.background = null;                            // 背景自己用大盒子/纯色
```

`PMREMGenerator.fromScene()` 在 WebGPU 后端可用（实测无报错、金属球有环境反射）。

---

## 7. 踩坑清单

1. **`texture( x )` 只接受 `THREE.Texture`**。传 Canvas 会 `error`：`THREE.TSL: \`texture( value )\` function expects a valid instance of THREE.Texture().` —— 先 `new CanvasTexture(canvas)`。
2. **`normalNode` 必须是视空间法线**。用它时 `material.normalMap` 失效；想要贴图就走 `normalMap( texture(t), scale )`。
3. **自己写 `normalNode` + `DoubleSide` 要手动 `negateOnBackSide()`**（`normalView` 自动翻，自定义节点不会）。
4. **`colorNode` 会顶掉 `material.map` 和 `material.color`**；两者共存请自己 `texture(t).mul(color)`。
5. **`fragmentNode` 会跳过全部 PBR**（光照/贴图/雾），只剩 tonemapping+色彩空间。
6. **`positionNode` 不重算法线**，必须自己算或接受错误的镜面。
7. **`Fn(() => ...)` 一定要调用**：`mat.emissiveNode = Fn( () => {...} )()`。
8. **r187 没有 `PCFSoftShadowMap`**，且会给 warning。
9. **`material.envMapIntensity` 无 envMap 无效**（读 `scene.environmentIntensity`）。
10. **`directionToFaceDirection()` 自 r185 改名 `negateOnBackSide()`**（旧名只是 warnOnce 包装）。
11. **`aoMap` 不需要 `uv1`**：设置 `material.aoMap` 后 `setupAmbientOcclusion` 自动接 `materialAO`（走默认 uv 通道）。
12. **dev 分支源码 ≠ npm 构建**：GitHub `dev` 的 `src/materials/nodes/NodeMaterial.js` 缺 map 通道逻辑（那部分编译进了 `MaterialNode`），查 API 请以 `build/three.tsl.js` 构建产物为准。
13. **`positionLocal` 在 fragment 可读**（varying），旧版要自己传的 varying 现在不必了。
14. **Edge vs Chrome**：r187 WGSL 含 `@interpolate(flat, either)`，老 Chrome 的 Tint 编译失败。
15. **`uSunDir` 语义**：旧 shader 里是"光传播方向"（= target - position）；写成太阳位置方向会导致背光判断整体反相。

---

## 8. 复现与验收

```powershell
cd E:\Codex\threejs_real\ds41
node webgpu\proto_mat.mjs
```

脚本用 `puppeteer-core` + Edge（`--enable-unsafe-webgpu --enable-features=Vulkan --use-angle=d3d11`），等页面 `window.__mat.ok === true` 再截图，并读取 `window.__mat`：

```
status: ok after 7868 ms
frames: 11 · stage=done

--- page report ---
three r187 · backend=WebGPU ✓ · toneMapping=ACESFilmic
[1] CanvasTexture 接入（NodeMaterial 按 texture.colorSpace 自动解码）
    map         colorSpace="srgb"  wrapS=1000 wrapT=1000 repeat=2×1
    normalMap   colorSpace="" (=THREE.NoColorSpace)  scale=1.15
    roughnessMap colorSpace="" → 采样 .g × material.roughness=1
    aoMap       colorSpace="" → 采样 .r, intensity=1
[2] NodeMaterial 自定义入口（构建后非空 = 被编译进 WGSL）
    colorNode=OK  normalNode=OK  emissiveNode=OK  positionNode=OK  fragmentNode=OK
[3] 双面 + 背光透射（窗帘，纯节点，无 onBeforeCompile）
    curtain.side=2 (DoubleSide=2)  normalView 自动内含 negateOnBackSide()/faceDirection
    uSunDir(世界传播方向)=(0.772, -0.212, 0.599)  uBack=1.15
[4] 其它实测
    glass = MeshPhysicalNodeMaterial transmission=1 thickness=0.16 ior=1.45
            → 折射来源是 viewportOpaqueMipTexture（真实场景色），不是 env
    shadowMap.type=1 (PCFShadowMap=1)  PCFSoftShadowMap 已移除
    console.error 次数 = 0  ·  STATE.error=null
```

验收点：

- [x] **无 console error**（页面把 `console.error` 劫持计数，report 里 `console.error 次数 = 0`）；
- [x] **6 种材质差异可见**：木（年轮+钝高光）/ 布（哑光织纹）/ 金属（强拉丝高光）/ 玻璃（透射+折射棋盘）/ 陶瓷（clearcoat 硬高光）/ 纸（低反光）；
- [x] **窗帘背光透射**：`uBack` on/off 同机位对照图；
- [x] 五个入口各自一个 chip，全部编译成功（`colorNode/normalNode/emissiveNode/positionNode/fragmentNode`）。

产物：

| 文件 | 说明 |
|---|---|
| `proto_mat.html` | 单文件页面（约 900 行）：程序化贴图 + 6 材质球 + 5 入口 chip + 窗帘透射 + 色卡灯箱 + 探针 |
| `proto_mat.mjs` | 截图脚本（Edge headless，正片 1 张 + 3 张特写 + 1 张 uBack=0 对照） |
| `proto_mat.png` | 1600×900 正片 |
| `proto_mat_row.png` | 六材质球特写 |
| `proto_mat_chips.png` | 五入口 chip 特写 |
| `proto_mat_curtain.png` / `proto_mat_curtain_off.png` | 窗帘透射 on/off 同机位对照 |
| `_run_last.txt` | 最近一次完整控制台输出 |

---

## 9. 最小可复制模板（从空页面到"能跑材质"）

```html
<!DOCTYPE html><html><head><meta charset="utf-8">
<style>body{margin:0;background:#0d1014;overflow:hidden}</style>
<script type="importmap">{"imports":{
  "three/webgpu":"https://unpkg.com/three@0.187.0/build/three.webgpu.js",
  "three/tsl":"https://unpkg.com/three@0.187.0/build/three.tsl.js"}}</script>
</head><body><script type="module">
import * as THREE from 'three/webgpu';
import { color, float, positionLocal, normalView, smoothstep, pow, max, dot, cameraViewMatrix,
         Fn, uniform, vec4, vec3 } from 'three/tsl';

const renderer = new THREE.WebGPURenderer( { antialias: true } );
renderer.setSize( innerWidth, innerHeight );
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
await renderer.init();
document.body.appendChild( renderer.domElement );

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera( 36, innerWidth / innerHeight, 0.1, 100 );
camera.position.set( 0, 2, 8 ); camera.lookAt( 0, 1, 0 );

scene.add( new THREE.HemisphereLight( 0xbfd4ff, 0x201a14, 0.6 ) );
const sun = new THREE.DirectionalLight( 0xfff3dd, 2.4 );
sun.position.set( -3, 6, 4 ); sun.castShadow = true;
sun.shadow.mapSize.set( 2048, 2048 );
scene.add( sun );

const mesh = new THREE.Mesh( new THREE.SphereGeometry( 1, 128, 96 ), buildMaterial() );
mesh.position.y = 1; mesh.castShadow = mesh.receiveShadow = true;
scene.add( mesh );
scene.add( new THREE.Mesh( new THREE.PlaneGeometry( 30, 30 ), new THREE.MeshStandardNodeMaterial( { color: 0x1a1e24, roughness: 0.9 } ) ) );
scene.children.at( - 1 ).rotation.x = - Math.PI / 2;
renderer.setAnimationLoop( () => renderer.render( scene, camera ) );
window.__ready = true;
</script></body></html>
```

`buildMaterial()` 换成 §2/§3/§5 里任意写法即可。
