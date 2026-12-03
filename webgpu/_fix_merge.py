import io
import re
import sys

OLD = r'E:\Codex\threejs_real\ds41\index.html'
NEW = r'E:\Codex\threejs_real\ds41\webgpu\index.html'

APIRE = re.compile(r'^const renderer')

old_txt = io.open(OLD, encoding='utf-8').read()
old_lines = old_txt.split('\n')

# --- 1. 精确找到 buildAllTextures 的结束（大括号配对） ---
start_idx = old_txt.index('async function buildAllTextures()')
lb = old_txt.index('{', start_idx)
depth = 0
j = lb
while j < len(old_txt):
    c = old_txt[j]
    if c == '{':
        depth += 1
    elif c == '}':
        depth -= 1
        if depth == 0:
            break
    j += 1
end_idx = j + 1
# 转到行号
end_line = old_txt[:end_idx].count('\n') + 1     # 1-based
print('buildAllTextures: lines %d..%d' % (start_idx, end_line))

# 块：83 行 .. end_line
block = '\n'.join(old_lines[82:end_line])

# 剥离重复定义
block = re.sub(
    r"const progressBar = document\.querySelector\('#bar i'\);\s*\n"
    r"const stageLabel = document\.querySelector\('#stage'\);\s*\n"
    r"function setProgress\(p, label\) \{[\s\S]*?\n\}\s*\n"
    r"const nextFrame = \(\) => new Promise\(\(res\) => requestAnimationFrame\(\(\) => setTimeout\(res, 0\)\)\);",
    "", block)

bad = [l for l in block.split('\n') if APIRE.match(l)]
print('leftover renderer lines:', len(bad), bad[:3])
if bad:
    print('ERROR: block still contains renderer init')
    sys.exit(1)

# --- 2. 清掉新文件里上一次错误插入的内容 ---
new = io.open(NEW, encoding='utf-8').read()
a = new.index('/* ============================================================\n   1b. 程序化纹理')
b = new.index('/* ============================================================\n   2. 材质（NodeMaterial）')
new = new[:a] + new[b:]
print('removed bad insert:', b - a, 'chars')

# --- 3. 重新插入 ---
marker = '/* ============================================================\n   2. 材质（NodeMaterial）'
header = """/* ============================================================
   1b. 程序化纹理 —— 从 WebGL 版原样移植
   CanvasTexture / DataTexture 在 WebGPU 后端通用，不需要改写
   ============================================================ */

"""
new = new.replace(marker, header + block + '\n\n' + marker, 1)
io.open(NEW, 'w', encoding='utf-8', newline='').write(new)
print('merged. size', len(new))
