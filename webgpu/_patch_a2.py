import io

F = r'E:\Codex\threejs_real\ds41\webgpu\index.html'
s = io.open(F, encoding='utf-8').read()
n = 0
def sub(a, b):
    global s, n
    assert a in s, 'NOT FOUND: ' + a[:70]
    s = s.replace(a, b, 1); n += 1

# ---------- 布料斜纹：sign() 的硬边进了高度场 = 满屏斜条纹 ----------
sub("""    const twill = Math.sign(Math.sin((u * 0.8 + v) * Math.PI * 2 * F * 0.25));""",
"""    // 斜纹必须用连续的正弦。原来写的是 Math.sign(...)，产生 ±1 的硬跳变，
    // 这个硬边一旦进 out.h 就会被法线图放大成满屏斜条纹 —— 沙发和地毯上那层
    // “灯芯绒”就是这么来的，和织法本身无关。
    const twill = Math.sin((u * 0.8 + v) * Math.PI * 2 * F * 0.25);""")

sub("    const lum = 1.0 + weave * 0.080 + twill * 0.018 + soft * 0.10 + slub * 0.07;",
    "    const lum = 1.0 + weave * 0.080 + twill * 0.010 + soft * 0.10 + slub * 0.07;")

sub("    out.h = 0.5 + weave * 0.28 + twill * 0.06 + slub * 0.12;",
    "    out.h = 0.5 + weave * 0.26 + twill * 0.02 + slub * 0.12;")

sub("  }, { srgb: true, normalStrength: 6.0, repeat: [1, 1] });",
    "  }, { srgb: true, normalStrength: 5.0, repeat: [1, 1] });")

# ---------- 墙面：grain 频率 128 在 512 贴图上贴着 Nyquist，必然走样 ----------
sub("    const grain = fbm(u, v, 128, 2, 0.5, 907) - 0.5;",
    "    const grain = fbm(u, v, 72, 2, 0.5, 907) - 0.5;   // 128 贴着 Nyquist，会在墙上走样成横纹")

io.open(F, 'w', encoding='utf-8', newline='').write(s)
print('applied', n, 'edits')
