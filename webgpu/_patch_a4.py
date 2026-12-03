import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()
n = 0

def sub(a, b):
    global s, n
    if a not in s:
        print('SKIP (not found):', a[:60].replace('\n', '\\n'))
        return False
    s = s.replace(a, b, 1)
    n += 1
    return True

# 1) 新材质 M.trim
sub("""  frame:  new GIMaterial({ color: 0xd9d3c6, roughness: 0.52, metalness: 0.0 }),""",
    """  frame:  new GIMaterial({ color: 0xd9d3c6, roughness: 0.52, metalness: 0.0 }),
  trim:   new GIMaterial({ color: 0xe4ded2, roughness: 0.78, metalness: 0.0 }),""")

# 2) 石膏线 + 踢脚线
TRIM = '''// 石膏线（墙顶）与踢脚线（墙脚）。
// 一是写实：真实房间这两条线几乎必然存在。
// 二是它们盖住了墙面与天花板/地板之间那条亚像素接触线——在掠射角下那里
// 会泛出一条 1px 宽的锯齿状暖色亮边（凹角处菲涅尔的正常表现），非常扎眼。
{
  const TT = 0.020, TH = 0.070;
  const CX = (INNER.x0 + INNER.x1) / 2;
  const CZ = (INNER.z0 + INNER.z1) / 2;
  const LX = ROOM.w, LZ = ROOM.d;
  const cy = ROOM.h - TH / 2;
  rmesh(LX, TH, TT, 0.004, 2, CX, cy, INNER.z0 + TT / 2, M.trim, false, true);
  rmesh(LX, TH, TT, 0.004, 2, CX, cy, INNER.z1 - TT / 2, M.trim, false, true);
  rmesh(TT, TH, LZ, 0.004, 2, INNER.x0 + TT / 2, cy, CZ, M.trim, false, true);
  rmesh(TT, TH, LZ, 0.004, 2, INNER.x1 - TT / 2, cy, CZ, M.trim, false, true);

  const bT = 0.016, bH = 0.090, by = bH / 2;
  rmesh(LX, bH, bT, 0.004, 2, CX, by, INNER.z0 + bT / 2, M.trim, false, true);
  rmesh(LX, bH, bT, 0.004, 2, CX, by, INNER.z1 - bT / 2, M.trim, false, true);
  rmesh(bT, bH, LZ, 0.004, 2, INNER.x0 + bT / 2, by, CZ, M.trim, false, true);
  rmesh(bT, bH, LZ, 0.004, 2, INNER.x1 - bT / 2, by, CZ, M.trim, false, true);
}

// 窗外天空（自发光大面）'''
sub('// 窗外天空（自发光大面）', TRIM)

# 3) 叶片缩小
sub('new THREE.PlaneGeometry(0.11, 0.46)', 'new THREE.PlaneGeometry(0.075, 0.30)')

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('applied', n, 'edits, len =', len(s))
