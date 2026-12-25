# Runs on GitHub's machines: brings the chosen Sketchfab models, checks their licence, makes them light enough for a phone,
# and attaches them to the release "maps-src" with the names of the people who made them.
import json, os, shutil, subprocess, sys, time, urllib.error, urllib.request, zipfile
API = os.environ.get('SF_API', 'https://api.sketchfab.com/v3'); TOKEN = os.environ.get('SKETCHFAB_TOKEN', '').strip(); REPO = os.environ.get('GITHUB_REPOSITORY', ''); TAG = 'maps-src'
L = '''chapel 993a5bada2bd4f34846051f497eb38b3 150
stonegate bb1b8cefb79b45b3b3c771cc0c61bcd7 120
courtyard 11474bc1b25b475486b58536cd20c90f 120
bridge 57fa861b90ff4793bccf7930a43c8bd0 100
aqueduct 4944acabd2c44767a03ba2620891393b 100
watchtower c6e5072e29e0400180edf5df7e116080 120
altar dd050c5403da41f4b8c73d424d2763dc 50
monolith b704ecaec4fd4215a775baef7d64924a 50
angel 8fff9ed7a72540459963df7cd5511983 80
gibbet 31e6d3cd091e42d798cab305e61caaf1 40
bell 1915f2adff39491bac88c0cdd6054927 30
edfu 64e62a4e7a5e4786a193745efec2ca17 0
egypttemple c46e7c4460ab4bea9628823a037068ed 0
egypttemples ab516f7795684d6683188680dcb100ee 0
egyptstatue 223b17c1ae274a93b87cde56c150166a 60
egyptcolumn 57d3d0ac7bbd407e973671198e737dc3 0
throne 83ccfc1c656644278655b113f4083700 80
fortress a85aaf8a8aad4b79a789a6045437c9e9 200
cathedral b3828aba2b4f438db23355dc25c2599e 200'''
FREE = ('CC Attribution', 'CC0 Public Domain')          # may be sold inside a game; nothing else is taken

def get(url, auth=True, to=None):
    for i in range(6):
        try:
            h = {'User-Agent': 'grim-maps/1.0'}
            if auth: h['Authorization'] = 'Token ' + TOKEN
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=180) as r:
                if to is None: return json.loads(r.read())
                with open(to, 'wb') as f: shutil.copyfileobj(r, f, 1 << 20)
                n = r.headers.get('Content-Length')
                if n and int(n) != os.path.getsize(to): raise OSError('cut off')
                return
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500: time.sleep(max(float(e.headers.get('Retry-After') or 0), 15 * (i + 1))); err = e; continue
            raise RuntimeError(f'HTTP {e.code}')
        except OSError as e: err = e; time.sleep(3 * (i + 1))
    raise RuntimeError(str(err))

def tris(f):
    import struct
    b = open(f, 'rb'); b.seek(12); n = struct.unpack('<I', b.read(4))[0]; b.read(4); j = json.loads(b.read(n)); A = j['accessors']
    return sum((A[p['indices']] if 'indices' in p else A[p['attributes']['POSITION']])['count'] // 3 for m in j['meshes'] for p in m['primitives'])

def one(name, uid, kt):
    m = get(f'{API}/models/{uid}'); lic = (m.get('license') or {}).get('label', '?')
    if lic not in FREE: raise RuntimeError('licence is ' + lic)
    d = get(f'{API}/models/{uid}/download'); src = f'work/{name}.glb'
    if 'glb' in d: get(d['glb']['url'], False, src)
    else:
        get(d['gltf']['url'], False, f'work/{name}.zip')
        with zipfile.ZipFile(f'work/{name}.zip') as z: z.extractall(f'work/{name}')
        subprocess.run(['gltf-transform', 'copy', f'work/{name}/scene.gltf', src], check=True)
    n = tris(src); r = 1.0 if not kt else min(1.0, kt * 1000 / n); out = f'done/{name}.glb'; cmd = ['gltf-transform', 'optimize', src, out, '--compress', 'false', '--texture-compress', 'webp', '--texture-size', '2048', '--palette', 'false', '--instance', 'false']
    cmd += ['--simplify', 'false'] if r >= 1 else ['--simplify-ratio', '%.5f' % r, '--simplify-error', '0.01']
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL); os.remove(src)
    u = m['user']; return {'title': m['name'], 'by': u.get('displayName') or u.get('username'), 'page': m.get('viewerUrl'), 'licence': lic, 'tris': [n, tris(out)], 'mb': round(os.path.getsize(out) / 1e6, 1)}

def gh(*a, **k): return subprocess.run(['gh', *a, '-R', REPO], **k)
os.makedirs('work', exist_ok=True); os.makedirs('done', exist_ok=True); S = {}
if gh('release', 'view', TAG, capture_output=True).returncode: gh('release', 'create', TAG, '-t', 'Map pieces', '-n', 'Source pieces for the maps. Credits are in models.json', '--latest=false', check=True)
for x in L.splitlines():
    name, uid, kt = x.split()
    try: S[name] = one(name, uid, int(kt)); gh('release', 'upload', TAG, f'done/{name}.glb', '--clobber', check=True); print('OK  ', name, S[name], flush=True)
    except Exception as e: S[name] = {'error': str(e).replace(TOKEN or '\0', '***')[:200]}; print('FAIL', name, S[name], flush=True)
    json.dump(S, open('models.json', 'w'), indent=1, ensure_ascii=False)
gh('release', 'upload', TAG, 'models.json', '--clobber', check=True); ok = sum('error' not in v for v in S.values()); print(f'{ok} of {len(S)} models ready')
sys.exit(0 if ok else 1)
