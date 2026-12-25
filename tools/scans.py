#!/usr/bin/env python3
"""GRiM scans: brings free photo-scanned pieces (CC0, from polyhaven.com) for the game's maps
and puts them on your GitHub, where the game build picks them up. Costs nothing.
Needs only Python and gh (Termux: pkg install python gh). Stop it any time and run it again: it goes on.
"""
import hashlib, json, os, subprocess, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

API = os.environ.get('PH_API', 'https://api.polyhaven.com')
REPO, TAG = 'azmoskaii-droid/grim-res', 'maps-src'
OUT = os.path.join(os.path.expanduser('~'), 'GRiM-Scans')
UA = {'User-Agent': 'GRiM-game-maps/1.0 (github.com/azmoskaii-droid; one-time download for a personal game)'}
BIG = 25e6      # one model heavier than this is left out: too much for a phone game

MODELS_2K = 'gothic_statue large_castle_door large_iron_gate modular_fort_01 dead_tree_trunk dead_tree_trunk_02 lion_head horse_statue_01'.split()
MODELS_1K = '''marble_bust_01 concrete_cat_statue treasure_chest kite_shield ornate_war_hammer ornate_medieval_mace antique_estoc
lantern_chandelier_01 wooden_lantern_01 brass_candleholders wooden_candlestick Chandelier_02 stone_fire_pit wooden_barrels_01
brass_vase_03 antique_ceramic_vase_01 dead_quiver_trunk dead_quiver_branch_01 tree_stump_01 tree_stump_02
root_cluster_01 root_cluster_02 pine_roots island_tree_01 fir_sapling_medium fern_02 moss_01 
rock_face_01 rock_07 boulder_01 rock_moss_set_01 rock_moss_set_02 namaqualand_boulder_02 namaqualand_boulder_06
namaqualand_cliff_01 namaqualand_cliff_02 coast_rocks_01 coast_rocks_05 coastal_cliff_01 moon_rock_01 moon_rock_05 moon_rock_07 '''.split()
# surfaces: the first name that exists in each group is taken
SURFACES = '''mud_forest  forest_leaves_04  brown_mud_leaves_01  medieval_blocks_03  medieval_blocks_06
snow_02  snow_04  sand_01  coast_sand_05  red_sand  mud_cracked_dry_03  moon_meteor_01
castle_wall_slates|castle_brick_07  castle_brick_01|castle_brick_02_red  rock_wall_08|rock_wall_02  burned_ground_01|aerial_rocks_02  marble_01|marble_mosaic_tiles  bark_brown_02|bark_willow
rusty_metal_02|rust_coarse_01  grassy_cobblestone|cobblestone_floor_04  aerial_rocks_04|rocky_terrain_02'''.split()


def get(url, tries=6, missing=None):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                b = r.read(); n = r.headers.get('Content-Length')
                if n and int(n) != len(b): raise OSError('cut off')
                return b
        except urllib.error.HTTPError as e:
            if e.code in (400, 404): return missing
            err = e
        except OSError as e: err = e
        time.sleep(min(30, 2 ** i))
    raise SystemExit(f'\nNo connection ({err}). Run it again, it goes on from here.')


def plan(x):                            # -> name, [(path, url, size, md5)] or why not
    kind, names, res = x
    for n in names.split('|'):
        raw = get(f'{API}/files/{n}', missing=b'')
        try: f = json.loads(raw)
        except ValueError: continue
        L = []
        try:
            if kind == 'm':
                g = f['gltf'][res]['gltf']; L = [(f'models/{n}/{n}.gltf', g)] + [(f'models/{n}/{p}', q) for p, q in g['include'].items()]
            else:
                for k, s, r in (('Diffuse', 'c', res), ('nor_gl', 'n', '1k'), ('arm', 'm', '1k')):
                    if k in f: L.append((f'surfaces/{n}_{s}.jpg', f[k][r]['jpg']))
        except (KeyError, TypeError): continue
        L = [(p, q['url'], q.get('size', 0), q.get('md5')) for p, q in L if '..' not in p]
        if L: return n, L
    return names, None


def fetch(x):
    p, url, size, md5 = x; to = os.path.join(OUT, *p.split('/'))
    if os.path.exists(to) and (not size or os.path.getsize(to) == size): return size
    b = get(url)
    if b is None: return -1
    if md5 and hashlib.md5(b).hexdigest() != md5:
        b = get(url)
        if hashlib.md5(b).hexdigest() != md5: return -1
    os.makedirs(os.path.dirname(to), exist_ok=True)
    with open(to + '.part', 'wb') as f: f.write(b)
    os.replace(to + '.part', to); return len(b)


def main():
    want = [('m', n, '2k') for n in MODELS_2K] + [('m', n, '1k') for n in MODELS_1K] + [('s', n, '2k') for n in SURFACES]
    print('Asking polyhaven.com about %d pieces...' % len(want), flush=True)
    with ThreadPoolExecutor(6) as ex: got = list(ex.map(plan, want))
    files, n = [], 0
    for name, L in got:
        if not L: print('   not found:', name); continue
        s = sum(x[2] for x in L)
        if s > BIG: print('   too heavy:', name, '%.0f MB' % (s / 1e6)); continue
        files += L; n += 1
    if not files: sys.exit('Nothing found.')
    total = sum(x[2] for x in files); need = sum(x[2] for x in files if not os.path.exists(os.path.join(OUT, *x[0].split('/'))))
    print('\n  %d pieces, %.0f MB (still to download: %.0f MB). Price: 0' % (n, total / 1e6, need / 1e6))
    print('  They go to your PUBLIC page github.com/%s. Uses about %.0f MB of internet, down and up.' % (REPO, (need + total) / 1e6))
    if not os.environ.get('GITHUB_ACTIONS') and input('  Type YES to start: ').strip().upper() != 'YES': sys.exit('  Nothing was downloaded.')
    t0, done, bad = time.time(), 0, []
    with ThreadPoolExecutor(4) as ex:
        for x, r in zip(files, ex.map(fetch, files)):
            if r < 0: bad.append(x[0])
            else: done += r
            print('\r  %5.0f of %.0f MB   ' % (done / 1e6, total / 1e6), end='', flush=True)
    print('\n  Downloaded in %d min.' % ((time.time() - t0) / 60 + 1))
    if bad: print('  Failed:', ', '.join(bad))
    z = os.path.join(OUT, 'scans.zip')
    with zipfile.ZipFile(z + '.new', 'w', zipfile.ZIP_STORED) as f:
        for p, *_ in files:
            q = os.path.join(OUT, *p.split('/'))
            if os.path.exists(q): f.write(q, p)
    os.replace(z + '.new', z); print('  Uploading %.0f MB to GitHub, keep Termux open...' % (os.path.getsize(z) / 1e6), flush=True)
    try:
        if subprocess.run(['gh', 'release', 'view', TAG, '-R', REPO], capture_output=True).returncode:
            subprocess.run(['gh', 'release', 'create', TAG, '-R', REPO, '-t', 'Map pieces', '-n', 'Free scans (CC0) from polyhaven.com', '--latest=false'], check=True)
        subprocess.run(['gh', 'release', 'upload', TAG, z, '-R', REPO, '--clobber'], check=True)
    except FileNotFoundError: sys.exit('gh is missing: pkg install gh, then run this again.')
    except subprocess.CalledProcessError: sys.exit('The upload stopped. Run this again: only the upload is repeated.')
    print('\n  ALL DONE. Tell Claude: scans uploaded')


if __name__ == '__main__':
    try: main()
    except KeyboardInterrupt: print('\n  Stopped. Run it again, it goes on from here.')
    except EOFError: print()
