import re, io, sys

path = sys.argv[1] if len(sys.argv) > 1 else 'index.html'
out = sys.argv[2] if len(sys.argv) > 2 else '_check.mjs'

src = io.open(path, encoding='utf-8').read()
m = re.search(r'<script type="module">(.*?)</script>', src, re.S)
if not m:
    print('NO MODULE SCRIPT FOUND')
    sys.exit(1)

io.open(out, 'w', encoding='utf-8').write(m.group(1))
print('extracted', len(m.group(1)), 'chars ->', out)
