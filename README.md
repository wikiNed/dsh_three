# 写实室内场景 · Three.js 单文件实时渲染

![预览](docs/preview.jpg)

一个**单 HTML 文件**的 WebGL2 实时渲染场景：极简客厅，午后低角度阳光斜射入室，空气中有可见的尘埃与光柱。不加载任何外部模型、贴图或图片——所有材质纹理都在运行时用 Canvas 2D 与自定义噪声程序化生成。

## 运行

直接双击 `index.html` 即可（`file://` 协议下正常工作，无需构建、无需服务器）。

首次打开会有几秒的加载过程（程序化纹理生成 + 辐照度探针烘焙），左下角显示进度。

## 操作

| 操作 | 效果 |
|---|---|
| 左键拖拽 | 环绕旋转 |
| 滚轮 | 推拉 |
| 右键拖拽 | 平移 |
| `1` – `5` | 切换预设机位 |
| `h` | 隐藏提示文字 |

也可以直接用 URL 参数指定机位：

```
index.html?cam=-2.95,1.62,2.72&look=0.72,1.30,-0.85
```

## 技术要点

**渲染管线**
`WebGL2` + `ACESFilmicToneMapping` + sRGB 输出 + `PCFSoftShadowMap`，后处理链：
`RenderPass → SSGIPass → BokehPass → VolumetricLightPass → UnrealBloomPass → OutputPass → FilmShader`

**体积光**
不用 three 自带的阴影贴图做 raymarch（r160 的 PCFSoft 把深度打包进 RGBA，无法稳定解包），而是额外渲染一张**正交线性深度图**。窗格结构不靠采样撞出来，而是用**解析几何**在窗户平面上切出 3×2 玻璃与窗框——否则 38mm 的竖梃在 32 步跨 9m 的 march 里会被整体跳过，光柱糊成一团。

**辐照度探针（间接光）**
WebGL2 + GLSL1 拿不到 `sampler3D`，所以把 17×11×13 的场摊平成一张 2D 图集，shader 里手动做 8 点三线性插值。CPU 端用 slab 求交做**三次反弹**烘焙（直接光 → 一次反弹 → 两次反弹），约 2.5 秒。这套东西是背光墙面不再是死灰的关键。

**SSGI**
屏幕空间 8 方向 × 6 步，半分辨率 + 9-tap 上采样。渗色只取 **<0.30m 的贴脸命中**——远处命中属于别的物体被直射光照亮，采回来就是漏光。

**SHADER 注入**
窗帘透光与探针 GI 都通过 `onBeforeCompile` 改写 `MeshStandardMaterial` 的 chunk，不替换整个材质。窗帘用 `dot(N, L) > 0` 判断背光（`SUN_DIR` 是光传播方向，不是指向太阳），双面材质还必须按 `gl_FrontFacing` 翻转法线。

## 文件

| 文件 | 说明 |
|---|---|
| `index.html` | 全部内容：噪声库、程序化纹理、场景搭建、光照、后处理、机器人 |
| `shoot.mjs` | 无头截图脚本（puppeteer-core + 本机 Chrome） |
| `package.json` | 只依赖 `puppeteer-core`，用于截图验证 |
| `_extract.py` | 从 HTML 抽出 module 脚本，配合 `node --check` 做语法检查 |

## 已知取舍

- 没有真正的多次弹射光线追踪，间接光是探针场的一次近似
- 几何密度远低于 Nanite 级别，细节靠倒角与程序化微观法线撑
- 场景完全静态，阴影贴图与探针只烘焙一次后冻结
