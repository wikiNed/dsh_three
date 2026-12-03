import io
import re
import sys

OLD = r'E:\Codex\threejs_real\ds41\index.html'
NEW = r'E:\Codex\threejs_real\ds41\webgpu\index.html'

old_lines = io.open(OLD, encoding='utf-8').read().split('\n')
# 旧文件：83..861 行（1-based）＝ 噪声库 + 所有纹理构建函数 + TEX + buildAllTextures
block = '\n'.join(old_lines[82:861])

# 去掉与新文件重复的定义（progressBar / stageLabel / setProgress / nextFrame）
block = re.sub(
    r"const progressBar = document\.querySelector\('#bar i'\);\s*\n"
    r"const stageLabel = document\.querySelector\('#stage'\);\s*\n"
    r"function setProgress\(p, label\) \{[\s\S]*?\n\}\s*\n"
    r"const nextFrame = \(\) => new Promise\(\(res\) => requestAnimationFrame\(\(\) => setTimeout\(res, 0\)\)\);\s*\n",
    "", block)

if 'function setProgress' in block:
    print('WARN: setProgress 未完全剥离')
if 'async function buildAllTextures' not in block:
    print('ERROR: buildAllTextures 缺失')
    sys.exit(1)

new = io.open(NEW, encoding='utf-8').read()
marker = '/* ============================================================\n   2. 材质（NodeMaterial）'
if marker not in new:
    print('ERROR: marker not found')
    sys.exit(1)

header = """/* ============================================================
   1b. 程序化纹理（从 WebGL 版原样移植；CanvasTexture / DataTexture 在 WebGPU 后端通用）
   ============================================================ */

"""
new = new.replace(marker, header + block + '\n\n' + marker, 1)
io.open(NEW, 'w', encoding='utf-8', newline='').write(new)
print('merged. new size', len(new), 'block size', len(block))
