# 写实室内场景 · Three.js 实时渲染

极简客厅，午后低角度阳光斜射入室，空气中有可见的尘埃与光柱。
不加载任何外部模型、贴图或图片——所有材质纹理都在运行时用 Canvas 2D 与自定义噪声程序化生成。

仓库里有两个独立版本：**WebGL2 单文件版**（静态镜头，画质打磨更久）与 **WebGPU 版**（可拖动家具，实时全局光照）。

---

## WebGPU 版（推荐）

![预览](docs/preview-webgpu.jpg)

`webgpu/index.html` —— three.js **r187** + `WebGPURenderer`（TSL 节点材质）。

### 它比 WebGL 版多了什么

| | WebGL2 版 | WebGPU 版 |
|---|---|---|
| 间接光 | CPU 烘焙的静态辐照度探针（2.5 s，冻结） | **compute shader 实时 GI**，单轮 0.56 ms |
| 家具 | 完全静态 | **可拖动**，AABB 与探针同步增量重烘 |
| 抗锯齿 | SMAA + MSAA | SSAA 1.75× 超采样 |
| 体积光 | 手写 raymarch + 正交深度图 | 官方 `GodraysNode` |
| 材质 | `MeshStandardMaterial` + `onBeforeCompile` | `MeshStandardNodeMaterial` 子类 + TSL |

拖动沙发时整间屋子的暖色反弹光会跟着动 —— 这是 compute GI 每帧重烘出来的，不是预烘焙的光照贴图。
实测：拖动期间 **60.6 fps**，每次重烘 4.2 ms（非阻塞提交，不等 GPU 围栏）。

### 运行要求

需要支持 WebGPU 的浏览器：**Edge 130+ / Chrome 130+ / Safari 26+**。
双击 `webgpu/index.html` 即可（`file://` 下可用），但首屏要从 CDN 拉 three r187，需要联网。

### 操作

| 操作 | 效果 |
|---|---|
| 左键拖拽空白 | 环绕旋转 |
| 左键拖拽家具 | 移动家具（沙发 / 茶几 / 绿植） |
| 滚轮 | 推拉 |
| 右键拖拽 | 平移 |
| `1` – `5` | 切换预设机位 |
| `h` | 隐藏提示文字 |

URL 参数：`?cam=x,y,z&look=x,y,z` 指定机位；调试开关 `?nogi ?noshadow ?noenv ?nosky ?nobloom ?nogod ?nofilm ?nosmaa` 等。

---

## WebGL2 版

![预览](docs/preview.jpg)

`index.html` —— **单个 HTML 文件**，双击即开，无需构建、无需服务器。

首次打开有几秒加载过程（程序化纹理 + 辐照度探针烘焙），左下角显示进度。

### 技术要点

**后处理链**
`RenderPass → SSGIPass → BokehPass → VolumetricLightPass → UnrealBloomPass → OutputPass → FilmShader`

**体积光**
不用 three 自带的阴影贴图做 raymarch（r160 的 PCFSoft 把深度打包进 RGBA，无法稳定解包），而是额外渲染一张**正交线性深度图**。窗格结构不靠采样撞出来，而是用**解析几何**在窗户平面上切出 3×2 玻璃与窗框——否则 38 mm 的竖梃在 32 步跨 9 m 的 march 里会被整体跳过，光柱糊成一团。

**辐照度探针（间接光）**
WebGL2 + GLSL1 拿不到 `sampler3D`，所以把 17×11×13 的场摊平成一张 2D 图集，shader 里手动做 8 点三线性插值。CPU 端用 slab 求交做**三次反弹**烘焙（直接光 → 一次反弹 → 两次反弹），约 2.5 秒。这是背光墙面不再是死灰的关键。

**SSGI**
屏幕空间 8 方向 × 6 步，半分辨率 + 9-tap 上采样。渗色只取 **<0.30 m 的贴脸命中**——远处命中属于别的物体被直射光照亮，采回来就是漏光。

**Shader 注入**
窗帘透光与探针 GI 都通过 `onBeforeCompile` 改写 `MeshStandardMaterial` 的 chunk，不替换整个材质。窗帘用 `dot(N, L) > 0` 判断背光（`SUN_DIR` 是光传播方向，不是指向太阳），双面材质还必须按 `gl_FrontFacing` 翻转法线。

---

## 文件

| 路径 | 说明 |
|---|---|
| `index.html` | WebGL2 版全部内容 |
| `webgpu/index.html` | WebGPU 版全部内容（约 1500 行，含 TSL 着色与 compute kernel） |
| `shoot.mjs` | WebGL 版无头截图（puppeteer-core + SwiftShader） |
| `webgpu/shoot_wgpu.mjs` | WebGPU 版无头截图（需真实 GPU + Edge/Chrome） |
| `webgpu/drag_test.mjs` | 家具拖拽的自动化验收 |
| `webgpu/PROTO_GI.md` | compute GI 的 API 调研与踩坑记录 |
| `webgpu/PROTO_MAT.md` | r187 节点材质迁移笔记 |
| `webgpu/PROTO_POSTFX.md` | TSL 后处理节点调研 |
| `_extract.py` | 从 HTML 抽出 module 脚本，配合 `node --check` 做语法检查 |
| `archive/` | 开发过程中的历史备份 |

## 已知取舍

- 间接光是**探针 + compute 的一次反弹近似**，不是路径追踪；多次反弹靠 3 轮迭代逼近
- 几何密度远低于 Nanite 级别，细节靠倒角与程序化微观法线撑
- 动态阴影仍是一张 4096 阴影图，家具移动时只做增量重烘，没有完整的虚拟阴影贴图
- TAA 未接入：r187 的 `TRAANode` 需要 velocity MRT，与自定义 `LightingModel` 的材质组合目前不兼容，改用 SSAA 超采样
