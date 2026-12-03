import io
import re
import sys

src = sys.argv[1] if len(sys.argv) > 1 else 'index.html'
out = sys.argv[2] if len(sys.argv) > 2 else '_chk.mjs'

h = io.open(src, encoding='utf-8').read()
m = re.search(r'<script type="module">([\s\S]*?)</script>', h)
if not m:
    print('NO MODULE SCRIPT FOUND')
    raise SystemExit(1)
io.open(out, 'w', encoding='utf-8', newline='\n').write(m.group(1))
print('extracted', len(m.group(1)), 'chars ->', out)
