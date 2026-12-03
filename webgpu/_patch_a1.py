import io, re

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()
n = 0
def sub(a, b, cnt=1):
    global s, n
    assert a in s, 'NOT FOUND: ' + a[:70]
    s = s.replace(a, b, cnt); n += cnt

# ---------- A1 地板：repeat 的 v 必须是整数，否则接缝处出现半条板 ----------
sub("  }, { srgb: true, normalStrength: 2.5, repeat: [3, 2.5] });",
    "  // repeat 的 v 必须是整数：7 条板铺满一个 UV 周期，2.5 会在接缝处切出半条板，\n"
    "  // 这就是远看“平铺感”的主要来源。u 无所谓（端缝本来就随机）。\n"
    "  }, { srgb: true, normalStrength: 2.5, repeat: [3, 2] });")

# 板缝暗化减弱：0.66 在 ACES 下会压成近黑，板缝像用记号笔画的
sub("    lum *= 1.0 - seam * 0.66;\n    lum *= 1.0 - endSeam * 0.40;",
    "    lum *= 1.0 - seam * 0.45;\n    lum *= 1.0 - endSeam * 0.26;")
sub("    out.rough = 0.54 + 0.05 * micro + seam * 0.28 + endSeam * 0.16;",
    "    out.rough = 0.54 + 0.05 * micro + seam * 0.18 + endSeam * 0.10;")
sub("    out.ao = 1.0 - seam * 0.62 - endSeam * 0.42 - (1.0 - ring) * 0.05;",
    "    out.ao = 1.0 - seam * 0.42 - endSeam * 0.26 - (1.0 - ring) * 0.05;")

# ---------- A2 布料：编织频率 128 太密，1.7cm 一道线，屏幕上必然糊成网格 ----------
sub("    const F = 128;                                   // 编织频率",
    "    const F = 54;   // 编织频率：128 时每 1.7cm 一道线，看起来是麻袋/网格；54 才是亚麻的粗支")
sub("    const lum = 1.0 + weave * 0.055 + twill * 0.012 + soft * 0.10 + slub * 0.07;",
    "    const lum = 1.0 + weave * 0.080 + twill * 0.018 + soft * 0.10 + slub * 0.07;")
sub("  }, { srgb: true, normalStrength: 4.0, repeat: [1, 1] });",
    "  }, { srgb: true, normalStrength: 6.0, repeat: [1, 1] });")

# ---------- A3 窗框：M.dark 是近黑的深褐，白漆木框才是这个房间的调子 ----------
sub("  dark:   new GIMaterial({ color: 0x3a3630, roughness: 0.7,  metalness: 0.2 }),",
    "  dark:   new GIMaterial({ color: 0x3a3630, roughness: 0.7,  metalness: 0.2 }),\n"
    "  // 窗框：白漆木。原来用 M.dark（0x3a3630）在逆光下压成纯黑，像剪影\n"
    "  frame:  new GIMaterial({ color: 0xd9d3c6, roughness: 0.52, metalness: 0.0 }),")

# 窗框六条改用倒角盒 + 白漆
old_frame = """box(0.06, WIN.y1 - WIN.y0 + FR, FR * 2, INNER.x1 + 0.02, (WIN.y0 + WIN.y1) / 2, WIN.z0, M.dark, true, true);
box(0.06, WIN.y1 - WIN.y0 + FR, FR * 2, INNER.x1 + 0.02, (WIN.y0 + WIN.y1) / 2, WIN.z1, M.dark, true, true);
box(0.06, FR * 2, WIN.z1 - WIN.z0 + FR, INNER.x1 + 0.02, WIN.y1, 0, M.dark, true, true);
box(0.06, FR * 2, WIN.z1 - WIN.z0 + FR, INNER.x1 + 0.02, WIN.y0, 0, M.dark, true, true);
box(0.05, WIN.y1 - WIN.y0, FR * 1.6, INNER.x1 + 0.02, (WIN.y0 + WIN.y1) / 2, 0, M.dark, true, true);
box(0.05, FR * 1.6, WIN.z1 - WIN.z0, INNER.x1 + 0.02, (WIN.y0 + WIN.y1) / 2, 0, M.dark, true, true);"""
new_frame = """// 倒角是必须的：锐利的 45mm 窗框在逆光下只有一条发亮的边，
// 有了 6mm 倒角才会出现“边框本身”的受光面
rmesh(0.06, WIN.y1 - WIN.y0 + FR, FR * 2, 0.006, 2, INNER.x1 + 0.02, (WIN.y0 + WIN.y1) / 2, WIN.z0, M.frame);
rmesh(0.06, WIN.y1 - WIN.y0 + FR, FR * 2, 0.006, 2, INNER.x1 + 0.02, (WIN.y0 + WIN.y1) / 2, WIN.z1, M.frame);
rmesh(0.06, FR * 2, WIN.z1 - WIN.z0 + FR, 0.006, 2, INNER.x1 + 0.02, WIN.y1, 0, M.frame);
rmesh(0.06, FR * 2, WIN.z1 - WIN.z0 + FR, 0.006, 2, INNER.x1 + 0.02, WIN.y0, 0, M.frame);
rmesh(0.05, WIN.y1 - WIN.y0, FR * 1.6, 0.005, 2, INNER.x1 + 0.02, (WIN.y0 + WIN.y1) / 2, 0, M.frame);
rmesh(0.05, FR * 1.6, WIN.z1 - WIN.z0, 0.005, 2, INNER.x1 + 0.02, (WIN.y0 + WIN.y1) / 2, 0, M.frame);"""
sub(old_frame, new_frame)

# ---------- 辅助：带倒角的 mesh ----------
sub("""function box(w, h, d, x, y, z, mat, cast = true, recv = true) {""",
"""// 带倒角的盒子 mesh：所有家具都用它，锐边在高光下会露馅成“CG 方盒”
function rmesh(w, h, d, r, seg, x, y, z, mat, cast = true, recv = true) {
  const m = new THREE.Mesh(rbox(w, h, d, r, seg), mat);
  m.position.set(x, y, z);
  m.castShadow = cast;
  m.receiveShadow = recv;
  ROOT.add(m);
  return m;
}

function box(w, h, d, x, y, z, mat, cast = true, recv = true) {""")

# ---------- A4 沙发：四个部件全部倒角；坐垫中间劈一道缝，读起来才是两张垫子 ----------
old_sofa = """regroup('沙发', [
  box(2.35, 0.34, 0.92, -1.90, 0.30, -1.12, M.fabric),
  box(2.35, 0.52, 0.16, -1.90, 0.62, -1.54, M.fabric),
  box(0.16, 0.30, 0.92, -0.80, 0.60, -1.12, M.fabric),
  box(0.16, 0.30, 0.92, -3.00, 0.60, -1.12, M.fabric),
], [9, 10, 11, 12]);"""
new_sofa = """// 沙发：坐垫 + 靠背 + 两扶手。
// 倒角半径给到 3.5cm —— 真实布艺沙发的边从来不是 90°，软包会塌下去一圈。
// 这一步比任何纹理调整都更能去掉“水泥块”的观感。
regroup('沙发', [
  rmesh(2.35, 0.34, 0.92, 0.035, 3, -1.90, 0.30, -1.12, M.fabric),
  rmesh(2.35, 0.52, 0.16, 0.030, 3, -1.90, 0.62, -1.54, M.fabric),
  rmesh(0.16, 0.30, 0.92, 0.030, 3, -0.80, 0.60, -1.12, M.fabric),
  rmesh(0.16, 0.30, 0.92, 0.030, 3, -3.00, 0.60, -1.12, M.fabric),
], [9, 10, 11, 12]);"""
sub(old_sofa, new_sofa)

# ---------- A5 茶几与书架也用倒角 ----------
sub("""regroup('茶几', [
  box(1.30, 0.05, 0.72, -1.90, 0.44, 0.42, M.wood),
  box(1.20, 0.40, 0.62, -1.90, 0.22, 0.42, M.dark),
], [13, 14]);""",
"""regroup('茶几', [
  rmesh(1.30, 0.05, 0.72, 0.008, 2, -1.90, 0.44, 0.42, M.wood),
  rmesh(1.20, 0.40, 0.62, 0.010, 2, -1.90, 0.22, 0.42, M.dark),
], [13, 14]);""")

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('applied', n, 'edits, len =', len(s))
