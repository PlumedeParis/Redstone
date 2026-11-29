import sys, random, os
from grid2 import *
from model import Snake, DIRS

N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
SEED = (0, 1)
w = World()
f, tiles = build_board(w, N, seed_cell=SEED)
levers = {}
CONTROL_NAMES = sorted(set(n for n in LANES.values() if n not in BUS))
for r in range(N):
    for lz, name in LANES.items():
        if name in BUS: continue
        z = r*TD + lz
        w.solid((LANE_X0-2, -1, z), 'stone'); w.solid((LANE_X0-2, -2, z), 'stone'); w.solid((LANE_X0-1, -2, z), 'stone')
        levers[(r, lz)] = w.lever((LANE_X0-1, -1, z), attach=W)
    # per-row ring lane driven by a lever (test harness only)
    zr = r*TD + RING_Z
    build_ring_row(w, zr, 0, N, LANE_X0, N*TW - 1)
    w.solid((LANE_X0-2, -4, zr), 'stone'); w.solid((LANE_X0-2, -5, zr), 'stone'); w.solid((LANE_X0-1, -5, zr), 'stone')
    levers[(r, 'RING')] = w.lever((LANE_X0-1, -4, zr), attach=W)
w.finalize()
print('blocks', len(w.b), 'comps', len(w.comps), 'dust', len(w.dusts))
w.shuffle = bool(int(os.environ.get('SHUF', '0')))
w.settle_initial()
print('burnouts', w.burnouts[:3])

def setlane(name, v, rows=None):
    for r in (rows if rows is not None else range(N)):
        for lz, nm in LANES.items():
            if nm == name: w.set_lever((LANE_X0-1, -1, r*TD + lz), v)

def setring(r, v): w.set_lever((LANE_X0-1, -4, r*TD + RING_Z), v)

def bus(name):
    return any(w.on((LANE_X0, -1, r*TD + LANE_Z_OF(name))) for r in range(N))
def LANE_Z_OF(name): return [z for z, n in LANES.items() if n == name][0]

def cellstate():
    st = {}
    for (c, r) in tiles:
        ox, oz = c*TW, r*TD
        st[(c, r)] = dict(H=w.b[(ox+13, 1, oz+14)].powered, Hm=w.b[(ox+13, 1, oz+16)].powered,
                          T=w.b[(ox+13, 1, oz+20)].powered, O=w.on((ox+18, 1, oz+34)), F=w.on((ox+25, 1, oz+36)))
    return st

def show(st):
    return '\n'.join(''.join(('H' if st[(c, r)]['H'] else 'T' if st[(c, r)]['T'] else 'o' if st[(c, r)]['O']
                               else '*' if st[(c, r)]['F'] else '.') for c in range(N)) for r in range(N))

PW = int(os.environ.get('PW', '12')); GAP = int(os.environ.get('GAP', '12'))
def pulse(name, pw=None):
    setlane(name, True); w.run((pw or PW)*2); setlane(name, False); w.run(GAP*2)

setlane('NR', True); w.run(200)
def restart():
    setlane('NR', False); w.run(40)
    for p in ('PHM', 'PHS', 'PTM', 'PTS'): pulse(p)
    setlane('NR', True); w.run(40)
restart()
print('after restart'); print(show(cellstate()))

MD = {'N': 'MDN', 'S': 'MDS', 'E': 'MDE', 'W': 'MDW'}
def tick(m, d):
    m.dirreg = d
    tdir = ([d] + m.HD)[m.LS]
    grow = m.force_grow
    setlane(MD[d], True); w.run(4)
    pulse('PHM')
    eat = bus('EAT')
    setlane(MD[d], False); w.run(4)
    if not (eat or grow):
        setlane(MD[tdir], True); w.run(4)
        pulse('PTM'); pulse('PTS', 4)
        setlane(MD[tdir], False); w.run(4)
    coll = bus('COLL')
    pulse('PHS', 4)
    anyh = any(v['H'] for v in cellstate().values())
    m.tick(None)
    return eat, anyh, coll

def place_food(c, r):
    ox, oz = c*TW, r*TD
    nscan = (ox+RING_X, 1, oz+RING_Z); pfp = (ox+24, 0, oz+38)
    t0 = w.time; setring(r, True); w.run(8); setring(r, False)
    while not w.b[nscan].lit is False or w.b[nscan].lit: 
        w.run(1)
        if not w.b[nscan].lit: break
    dr = w.time - t0
    w.run(300)
    t1 = w.time; setlane('PFP', True)
    while w.b[pfp].lit: w.run(1)
    dp = w.time - t1
    setlane('PFP', False); w.run(100)
    setring(r, True); w.run(8); setring(r, False)
    w.run(dr - dp + 2 - 8)
    setlane('PFP', True); w.run(4); setlane('PFP', False); w.run(200)
