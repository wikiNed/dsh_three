import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()
n = 0

def sub(a, b):
    global s, n
    if a not in s:
        print('SKIP:', a[:60].replace('\n', '\\n')); return
    s = s.replace(a, b, 1); n += 1

# 1) 叶片纹理接回来（之前对照实验设成了 null，忘了还原，所以叶子成了绿色矩形）
sub("""  leaf:   new GIMaterial({
    map: null, color: 0x3d7a34, side: THREE.DoubleSide, transparent: true, alphaTest: 0.45,
    roughness: 0.62, metalness: 0.0,
  }),""",
"""  leaf:   new GIMaterial({
    map: TEX.leaf, side: THREE.DoubleSide, transparent: true, alphaTest: 0.45,
    roughness: 0.62, metalness: 0.0,
  }),""")

# 2) 后处理逐段可关：用来定位画面里那圈白色虚线到底是哪一段引入的
sub("const godraysPass = godrays(sceneDepth, camera, sun);",
"""const NOPOST = {
  bloom: QS.has('nobloom'),
  god:   QS.has('nogod'),
  film:  QS.has('nofilm'),
  smaa:  QS.has('nosmaa'),
};
const godraysPass = godrays(sceneDepth, camera, sun);""")

sub("let finalNode = baseColor.add(bloom(baseColor, 0.20, 0.62, 2.6));",
    "let finalNode = baseColor;\nif (!NOPOST.bloom) finalNode = finalNode.add(bloom(baseColor, 0.20, 0.62, 2.6));")
sub("finalNode = finalNode.add(godraysColor.mul(0.30));",
    "if (!NOPOST.god) finalNode = finalNode.add(godraysColor.mul(0.30));")
sub("finalNode = film(finalNode, float(0.012));",
    "if (!NOPOST.film) finalNode = film(finalNode, float(0.012));")
sub("finalNode = smaa(finalNode);\n// finalNode = smaa(finalNode);",
    "if (!NOPOST.smaa) finalNode = smaa(finalNode);")

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('applied', n, 'edits')
