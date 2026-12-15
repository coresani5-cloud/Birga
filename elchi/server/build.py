"""Elchi: statik fayllar + API -> bitta Cloudflare Worker (dist/worker.js).
Ishlatish:  python3 elchi/server/build.py   (keyin: cd elchi/server && npx wrangler deploy)"""
import os, base64, json
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MT = {'.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
      '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json'}
SKIP_DIRS = {'server'}
files = {}
for d, dirs, fs in os.walk(ROOT):
    dirs[:] = [x for x in dirs if not (d == ROOT and x in SKIP_DIRS)]
    for f in fs:
        ext = os.path.splitext(f)[1].lower()
        if ext not in MT: continue
        p = os.path.join(d, f); rel = '/' + os.path.relpath(p, ROOT).replace(os.sep, '/')
        files[rel] = [MT[ext], base64.b64encode(open(p, 'rb').read()).decode()]
os.makedirs(os.path.join(HERE, 'dist'), exist_ok=True)
api = open(os.path.join(HERE, 'api.js'), encoding='utf-8').read()
out = os.path.join(HERE, 'dist', 'worker.js')
open(out, 'w', encoding='utf-8').write('const STATIC = ' + json.dumps(files) + ';\n' + api)
print(f'{len(files)} fayl, {os.path.getsize(out) // 1024} KB -> {out}')
