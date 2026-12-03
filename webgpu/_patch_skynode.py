import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()

# 1) TSL import 增加 texture / uv
old = "  screenUV, smoothstep, positionWorld, normalWorld, diffuseContribution, BRDF_Lambert"
new = "  screenUV, smoothstep, texture, uv, positionWorld, normalWorld, diffuseContribution, BRDF_Lambert"
assert old in s, 'tsl import line not found'
s = s.replace(old, new, 1)

# 2) M.sky 改用 emissiveNode（emissiveMap 在 NodeMaterial 里不会自动接到 emissiveNode）
old_sky = """  sky:    new GIMaterial({
    color: 0x000000,
    emissive: new THREE.Color(0xffffff),
    emissiveMap: null,
    emissiveIntensity: 0.62,
    roughness: 1.0, metalness: 0.0,
  }),"""
assert old_sky in s, 'sky material not found'
new_sky = """  // 窗外天空：直接给 emissiveNode 采样程序化天空纹理。
  // 用 emissiveMap 属性在这里不会生效（NodeMaterial 不会把它翻译成 emissiveNode），
  // 之前窗户一直是一块发光纯白就是这个原因。
  sky:    new GIMaterial({
    color: 0x000000,
    emissiveNode: texture(TEX.sky, uv()).rgb.mul(1.30),
    roughness: 1.0, metalness: 0.0,
  }),"""
s = s.replace(old_sky, new_sky, 1)

# 3) 去掉会覆盖 emissiveIntensity 的旧赋值
old_line = "M.sky.emissiveIntensity = 0.62;   // "
i = s.find(old_line)
if i > 0:
    j = s.find('\n', i)
    s = s[:i] + '// 天空亮度已由 emissiveNode 内部乘数控制' + s[j:]

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('OK', len(s))
