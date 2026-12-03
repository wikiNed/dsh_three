import io, re

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# 1) import RoundedBoxGeometry
old_imp = "import { OrbitControls } from 'three/addons/controls/OrbitControls.js';"
assert old_imp in s
s = s.replace(old_imp, old_imp + "\nimport { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';", 1)

# 2) rbox + addBookRow（放在 box() 之前）
anchor = 'function box(w, h, d, x, y, z, mat, cast = true, recv = true) {'
assert anchor in s
tools = """// 圆角盒：所有带锐边的家具都用它，倒角才能接住高光
function rbox(w, h, d, r = 0.006, seg = 3) {
  return new RoundedBoxGeometry(w, h, d, seg, Math.min(r, Math.min(w, h, d) * 0.49));
}

// 一排书：宽度/高度/倾角随机，末尾按概率叠一小摞平放的书
function addBookRow(parent, xStart, xEnd, yBase, zCenter, depth, r) {
  let x = xStart;
  let guard = 0;
  while (x < xEnd - 0.028 && guard++ < 80) {
    const w = 0.020 + r() * 0.032;
    const h = 0.190 + r() * 0.110;
    const d = depth * (0.72 + r() * 0.24);
    if (x + w > xEnd) break;
    const m = new THREE.Mesh(rbox(w, h, d, 0.0012, 1), BOOK_MATS[Math.floor(r() * BOOK_MATS.length)]);
    const lean = r() < 0.12 ? (r() - 0.5) * 0.22 : 0;
    m.position.set(x + w / 2, yBase + h / 2 + Math.abs(Math.sin(lean)) * w * 0.5, zCenter + (r() - 0.5) * 0.012);
    m.rotation.z = lean;
    m.castShadow = true;
    m.receiveShadow = true;
    parent.add(m);
    x += w + 0.0018 + r() * 0.004;
  }
  if (r() < 0.45) {
    const sw = 0.20 + r() * 0.05;
    const sd = 0.15 + r() * 0.04;
    let yy = yBase;
    for (let i = 0; i < 3; i++) {
      const th = (0.055 + r() * 0.03) * (0.8 + r() * 0.5);
      const b = new THREE.Mesh(rbox(sw * (1 - i * 0.05), th, sd, 0.0015, 1), BOOK_MATS[Math.floor(r() * BOOK_MATS.length)]);
      b.position.set(x + sw / 2 + 0.01, yy + th / 2, zCenter + (r() - 0.5) * 0.01);
      b.rotation.y = (r() - 0.5) * 0.12;
      b.castShadow = true;
      b.receiveShadow = true;
      parent.add(b);
      yy += th;
    }
  }
}

"""
s = s.replace(anchor, tools + anchor, 1)

# 3) BOOK_MATS（放在 M.lamp 相关赋值之后）
anchor2 = "M.lamp.emissive = new THREE.Color(0xffcf9a);\nM.lamp.emissiveIntensity = 3.0;"
assert anchor2 in s
books = anchor2 + """

// 书脊配色：10 种低饱和度的旧书色，全部走 GIMaterial 以便接受间接光
const BOOK_MATS = [
  0x6d3f2c, 0x2f3c48, 0x7d6a50, 0x44543f, 0x8a5341,
  0x2b2f35, 0x8e7d64, 0x6b4149, 0x55636a, 0x9a8260,
].map((c) => new GIMaterial({ color: c, roughness: 0.72, metalness: 0.0 }));"""
s = s.replace(anchor2, books, 1)

# 4) 书架加书（隔层放，避免过于整齐）
pat = re.compile(r"for \(let i = 1; i <= 4; i\+\+\) \{\n  box\(2\.10, 0\.035, 0\.34, 1\.80, i \* 0\.47, -2\.80, M\.wood\);\n\}")
m = pat.search(s)
assert m, 'shelf loop not found'
fill = m.group(0) + """

// 书架放书：隔层摆放（第 1/2/4 层），留出空层才像真的在用
{
  const rBook = makeRandom(31337);
  const LEVEL_Y = [0.070, 0.490, 0.960, 1.430, 1.900];
  [0, 1, 3].forEach((k) => {
    addBookRow(ROOT, 0.78, 2.82, LEVEL_Y[k], -2.80, 0.30, rBook);
  });
}"""
s = s[:m.start()] + fill + s[m.end():]

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK', len(s))
