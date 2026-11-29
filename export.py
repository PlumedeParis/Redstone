"""Build the 12x12 machine, settle it, and write the deliverables:
   deliverables/RedstoneSnake_12x12/      Minecraft Java 1.21.11 world save (DataVersion 4671)
   deliverables/RedstoneSnake_12x12.zip
   deliverables/blueprint_overview.png    top-down map of every subsystem
   deliverables/blueprint_cell.png        one board cell, layer by layer
   deliverables/bill_of_materials.md
usage: python3 export.py [N]"""
import os, sys, shutil, collections, json, time
from PIL import Image, ImageDraw, ImageFont
from sim import *
import machine_full, mcworld, mctest

N = int(sys.argv[1]) if len(sys.argv) > 1 else 12
OFF = (0, 64, 0)                 # sim y=0 -> world y=64 (void world, bottom at -64)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'deliverables')
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
w, plant, ga, T = machine_full.build(N, display=True)
w.finalize(); machine_full.settle(w, ga)
print('settled', len(w.b), 'blocks', round(time.time() - t0), 's', flush=True)
pf = w.platform

# ---------------- world save ----------------
name = f'RedstoneSnake_{N}x{N}'
wd = os.path.join(OUT, name)
chunks = mcworld.build_chunks(w, OFF)
spawn = (pf.x0 + OFF[0], 51 + OFF[1], pf.z0 + 6 + OFF[2])
mctest.deploy(chunks, wd, spawn=spawn, for_delivery=True, name=f'Redstone Snake {N}x{N}')
# read back and compare every block
blocks, ticks = mcworld.read_regions(os.path.join(wd, 'region'))
bad = mcworld.compare(w, OFF, blocks, ('power',))
print('readback mismatches', len(bad), 'pending ticks in save', len(ticks) if ticks else 0)
assert not bad
zp = shutil.make_archive(os.path.join(OUT, name), 'zip', OUT, name)
print('zip', zp, round(os.path.getsize(zp) / 1e6, 1), 'MB')

# ---------------- geometry / simulation distance ----------------
xs = [p[0] for p in w.b]; zs = [p[2] for p in w.b]; ys = [p[1] for p in w.b]
bbox = (min(xs), max(xs), min(ys) + OFF[1], max(ys) + OFF[1], min(zs), max(zs))
pcx, pcz = spawn[0] >> 4, spawn[2] >> 4
cheb = max(max(abs((x >> 4) - pcx) for x in (bbox[0], bbox[1])), max(abs((z >> 4) - pcz) for z in (bbox[4], bbox[5])))
info = {'N': N, 'blocks': len(w.b), 'bbox_x': bbox[:2], 'bbox_y': bbox[2:4], 'bbox_z': bbox[4:],
        'spawn': spawn, 'max_chunk_distance_from_spawn': cheb,
        'buttons_world': {b: [pf.button_pos(b)[0] + OFF[0], pf.button_pos(b)[1] + OFF[1], pf.button_pos(b)[2] + OFF[2]] for b in pf.btn}}
json.dump(info, open(os.path.join(OUT, 'machine_info.json'), 'w'), indent=1)
print(info)

# ---------------- bill of materials ----------------
bom = collections.Counter()
for p, b in w.b.items():
    nm, props = mcworld.block_state(w, p, b)
    bom[nm.replace('minecraft:', '')] += 1
def section(pred):
    c = collections.Counter()
    for p, b in w.b.items():
        if pred(p, b): c[mcworld.block_state(w, p, b)[0].replace('minecraft:', '')] += 1
    return c
def sub(p, b):
    lab = b.label or ''
    if p[1] <= -8: return 'controller (underground gate array)'
    if lab.startswith(('pf:', 'btn:')) or (p[1] >= 40 and abs(p[0] - pf.x0) <= 12 and -8 <= p[2] - pf.z0 <= 11):
        return 'player platform + button columns'
    if lab.startswith(('scr', 'H.', 'T.', 'U.', 'LOSE', 'WINL', 'SU', 'ST', 'SH')) or (p[2] >= 200 and p[0] >= -2): return 'score counter, digits, status panels'
    if 0 <= p[0] < 16 * N and 0 <= p[2] < 16 * N: return 'board RAM + lamp display'
    return 'coordinate units, select wiring, trunks'
subs = collections.defaultdict(collections.Counter)
for p, b in w.b.items():
    subs[sub(p, b)][mcworld.block_state(w, p, b)[0].replace('minecraft:', '')] += 1
with open(os.path.join(OUT, 'bill_of_materials.md'), 'w') as f:
    f.write(f'# Bill of materials ({N}x{N} machine)\n\n')
    f.write(f'Total blocks: **{len(w.b):,}** (every one is a vanilla block; no command blocks).\n\n')
    f.write('| block | count |\n|---|---:|\n')
    for k, v in bom.most_common(): f.write(f'| {k} | {v:,} |\n')
    f.write('\n## By subsystem\n')
    for s, c in sorted(subs.items()):
        f.write(f'\n### {s} ({sum(c.values()):,} blocks)\n\n| block | count |\n|---|---:|\n')
        for k, v in c.most_common(): f.write(f'| {k} | {v:,} |\n')
print('bom written')

# ---------------- blueprint: overview ----------------
COL = {'controller (underground gate array)': (70, 110, 200), 'player platform + button columns': (230, 120, 30),
       'score counter, digits, status panels': (60, 170, 80), 'board RAM + lamp display': (200, 60, 60),
       'coordinate units, select wiring, trunks': (150, 90, 190)}
X0, X1, Z0, Z1 = bbox[0] - 10, bbox[1] + 10, bbox[4] - 10, bbox[5] + 10
top = {}
for p, b in w.b.items():
    s = sub(p, b)
    k = (p[0], p[2])
    pri = 0 if s.startswith('controller') else 1
    if s.startswith('player'): pri = 2
    if k not in top or pri >= top[k][0]: top[k] = (pri, s)
W_, H_ = X1 - X0 + 1, Z1 - Z0 + 1
img = Image.new('RGB', (W_, H_ + 140), (250, 250, 247))
px = img.load()
for (x, z), (pri, s) in top.items():
    c = COL[s]
    if pri == 0: c = tuple(int(v * 0.55 + 250 * 0.45) for v in c)
    px[x - X0, z - Z0] = c
d = ImageDraw.Draw(img)
try: font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 14)
except Exception: font = ImageFont.load_default()
y = H_ + 8
d.text((8, y), f'Redstone Snake {N}x{N} - top view (north up, 1 px = 1 block, x {X0}..{X1}, z {Z0}..{Z1})', fill=(0, 0, 0), font=font)
for i, (s, c) in enumerate(COL.items()):
    yy = y + 22 + 20 * i; xx = 8
    d.rectangle([xx, yy, xx + 12, yy + 12], fill=c); d.text((xx + 18, yy - 2), s + (' (world y 51..56, under everything)' if s.startswith('controller') else ''), fill=(0, 0, 0), font=font)
sx, sz = spawn[0] - X0, spawn[2] - Z0
d.ellipse([sx - 5, sz - 5, sx + 5, sz + 5], outline=(0, 0, 0), width=2)
d.text((sx + 8, sz - 8), 'player / buttons', fill=(0, 0, 0), font=font)
img.save(os.path.join(OUT, 'blueprint_overview.png'))

# ---------------- blueprint: one cell, per layer ----------------
CC = {'dust': (220, 20, 20), 'rep': (150, 60, 200), 'cmp': (60, 60, 60), 'torch': (255, 160, 0),
      'wtorch': (255, 190, 60), 'lamp': (255, 235, 140), 'glass': (180, 220, 235)}
def ccol(b):
    if b.kind in CC: return CC[b.kind]
    m = b.mat or ''
    if 'lime' in m: return (110, 200, 60)
    if 'black' in m: return (30, 30, 30)
    if 'gray' in m: return (128, 128, 128)
    if 'stone' in m: return (170, 170, 170)
    return (225, 225, 225)
S = 22; layers = list(range(-2, 9))
cell = Image.new('RGB', (len(layers) * (16 * S + 20) + 20, 16 * S + 70), (250, 250, 247))
d = ImageDraw.Draw(cell)
for i, yl in enumerate(layers):
    ox = 20 + i * (16 * S + 20)
    d.text((ox, 6), f'y = {yl} (world {yl + OFF[1]})', fill=(0, 0, 0), font=font)
    for x in range(16):
        for z in range(16):
            b = w.b.get((16 + x, yl, 16 + z))         # cell (1,1)
            r = [ox + x * S, 30 + z * S, ox + x * S + S - 2, 30 + z * S + S - 2]
            if b is None: d.rectangle(r, outline=(225, 225, 225)); continue
            d.rectangle(r, fill=ccol(b))
            if b.kind in ('rep', 'cmp', 'wtorch'):
                dx, _, dz = b.out
                cx, cz = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                d.line([cx, cz, cx + dx * S // 2.5, cz + dz * S // 2.5], fill=(255, 255, 255), width=3)
d.text((20, 16 * S + 40), 'board cell (1,1): red dust, purple repeater (white tick = output side), dark comparator, '
       'orange torch, green lane tap, yellow lamp, light blue glass', fill=(0, 0, 0), font=font)
cell.save(os.path.join(OUT, 'blueprint_cell.png'))
print('done', round(time.time() - t0), 's')
