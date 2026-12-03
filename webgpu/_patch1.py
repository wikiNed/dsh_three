import io

p = 'index.html'
s = io.open(p, encoding='utf-8').read()
orig = len(s)

# 1) 移除后面重复的 QS 定义
s = s.replace("""// 调试开关
const QS = new URLSearchParams(location.search);
if (QS.has('nosky')) skyPlate.visible = false;""",
"""if (QS.has('nosky')) skyPlate.visible = false;""")

# 2) 天花板 → 具名变量 + noceil
s = s.replace("box(ROOM.w + EPS, 0.2, ROOM.d + EPS, 0, ROOM.h + 0.1, 0, M.ceil, true, true);",
"const ceilMesh = box(ROOM.w + EPS, 0.2, ROOM.d + EPS, 0, ROOM.h + 0.1, 0, M.ceil, true, true);\n"
"if (QS.has('noceil')) ceilMesh.visible = false;")

# 3) 地板 → 具名变量 + nofloor
s = s.replace("box(ROOM.w + EPS, 0.2, ROOM.d + EPS, 0, -0.1, 0, M.floor, false, true);",
"const floorMesh = box(ROOM.w + EPS, 0.2, ROOM.d + EPS, 0, -0.1, 0, M.floor, false, true);\n"
"if (QS.has('nofloor')) floorMesh.visible = false;")

# 4) 太阳可关
s = s.replace("scene.add(sun);\nscene.add(sun.target);",
"scene.add(sun);\nscene.add(sun.target);\nif (QS.has('nosun')) sun.intensity = 0;")

# 5) 家具组：用 fbox 把家具都装进 FURN，?nofurn 可整体隐藏
s = s.replace("setProgress(0.35, '摆放家具');",
"setProgress(0.35, '摆放家具');\n"
"const FURN = new THREE.Group();\n"
"ROOT.add(FURN);\n"
"if (QS.has('nofurn')) FURN.visible = false;\n"
"const fbox = (w, h, d, x, y, z, mat) => { const m = box(w, h, d, x, y, z, mat); ROOT.remove(m); FURN.add(m); return m; };")

io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('patched', orig, '->', len(s))
