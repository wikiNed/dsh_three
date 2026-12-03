import io

F = 'index.html'
s = io.open(F, encoding='utf-8').read()

# three/tsl 导出的 velocity 不是 TextureNode，没有 .load()。
# 官方示例用的是 pass 节点的 velocity 输出。
old = "const taaNode = NOPOST_TAA ? null : traa(baseColor, sceneDepth, velocity, camera);"
new = """const sceneVelocity = scenePass.getTextureNode('velocity');
const taaNode = NOPOST_TAA ? null : traa(baseColor, sceneDepth, sceneVelocity, camera);"""
assert old in s, 'taa construct'
s = s.replace(old, new, 1)

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('ok')
