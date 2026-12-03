import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()
n = 0
def sub(a, b):
    global s, n
    assert a in s, 'NOT FOUND: ' + a[:70]
    s = s.replace(a, b, 1); n += 1

# ---------- A6 天花板/地板必须比墙更宽，否则墙顶与天花板边缘之间留一圈通缝 ----------
# 原来天花板 ROOM.w + EPS (8.606)，墙是 ROOM.w + EPS*2 (8.612)，天花板反而窄 6mm，
# 一圈 3mm 的缝正对窗外天空板 —— 画面上就是沿天花板与墙交线的一条金色亮边
sub("const floorMesh = box(ROOM.w + EPS, 0.2, ROOM.d + EPS, 0, -0.1, 0, M.floor, false, true);",
    "// 尺寸取 EPS*6：必须比墙（ROOM.w + EPS*2）更宽，否则边缘留缝，阳光会从缝里漏进来\nconst floorMesh = box(ROOM.w + EPS * 6, 0.2, ROOM.d + EPS * 6, 0, -0.1, 0, M.floor, false, true);")
sub("const ceilMesh = box(ROOM.w + EPS, 0.2, ROOM.d + EPS, 0, ROOM.h + 0.1, 0, M.ceil, true, true);",
    "const ceilMesh = box(ROOM.w + EPS * 6, 0.2, ROOM.d + EPS * 6, 0, ROOM.h + 0.1, 0, M.ceil, true, true);")

# ---------- A7 地毯用专用短绒纹理（现在借的是沙发布，54 根线铺 3.4m = 6cm 一道） ----------
sub("""  // 窗框：白漆木。原来用 M.dark（0x3a3630）在逆光下压成纯黑，像剪影
  frame:  new GIMaterial({ color: 0xd9d3c6, roughness: 0.52, metalness: 0.0 }),""",
"""  // 窗框：白漆木。原来用 M.dark（0x3a3630）在逆光下压成纯黑，像剪影
  frame:  new GIMaterial({ color: 0xd9d3c6, roughness: 0.52, metalness: 0.0 }),
  // 地毯：短绒专用纹理。直接借沙发布会把 54 根编织线铺满 3.4m，
  // 每 6cm 一根，看起来是白色网格而不是地毯
  rug:    new GIMaterial({
    map: TEX.rug.map, roughnessMap: TEX.rug.roughnessMap,
    normalMap: TEX.rug.normalMap, roughness: 1.0, metalness: 0.0,
    color: 0xe8e2d6,
  }),""")

sub("box(3.4, 0.016, 2.2, -1.85, 0.008, -0.35, M.fabric, false, true);",
    "box(3.4, 0.016, 2.2, -1.85, 0.008, -0.35, M.rug, false, true);")

# ---------- A8 探针在 y 方向只有 6 层，地板与墙面上出现每 0.49m 一条的横向亮带 ----------
sub("  GX: 10, GY: 6, GZ: 8,",
    "  GX: 10, GY: 10, GZ: 8,   // GY 只有 6 层时探针间距 0.49m，地板上会看到横向分层亮带")

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('applied', n, 'edits')
