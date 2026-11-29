import sys, random, time
from grid import *
from model import Snake, DIRS

N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
SEED = (0, 1)
w = World()
f, tiles, ends = build_board(w, N, seed_cell=SEED)
CONTROL = [n for n in LANES.values() if n not in BUS]
levers = {}
for r in range(N):
    for lz, name in LANES.items():
        if name in BUS: continue
        z = r*TD + lz
        w.solid((LANE_X0-2, -1, z), 'stone'); w.solid((LANE_X0-2, -2, z), 'stone')
        w.solid((LANE_X0-1, -2, z), 'stone')
        levers[(r, name)] = w.lever((LANE_X0-1, -1, z), attach=W)
t0 = time.time()
w.finalize()
print('blocks', len(w.b), 'comps', len(w.comps), 'dust', len(w.dusts))
w.settle_initial()
print('settled', time.time()-t0, 'burnouts', w.burnouts[:3])

def setlane(name, v, rows=None):
    for r in (rows if rows is not None else range(N)):
        w.set_lever((LANE_X0-1, -1, r*TD + LANE_Z[name]), v)

def bus(name):
    return any(w.on((LANE_X0, -1, r*TD + LANE_Z[name])) for r in range(N))

def cellstate():
    st = {}
    for (c, r) in tiles:
        ox, oz = c*TW, r*TD
        st[(c, r)] = dict(
            H=w.b[(ox+13, 1, oz+14)].powered, Hm=w.b[(ox+13, 1, oz+16)].powered,
            T=w.b[(ox+13, 1, oz+20)].powered, Tm=w.b[(ox+13, 1, oz+18)].powered,
            O=w.on((ox+18, 1, oz+24)), F=w.on((ox+25, 1, oz+24)))
    return st

def show(st):
    out = []
    for r in range(N):
        row = ''
        for c in range(N):
            s = st[(c, r)]
            row += ('H' if s['H'] else 'T' if s['T'] else 'o' if s['O'] else '*' if s['F'] else '.')
        out.append(row)
    return '\n'.join(out)

PW = 30   # pulse width (redstone ticks)
GAP = 30
def pulse(name):
    setlane(name, True); w.run(PW*2); setlane(name, False); w.run(GAP*2)

# initial: NR on (R=0), all others off
setlane('NR', True); w.run(200)
# ---- restart ----
setlane('NR', False); w.run(60)
for p in ('PHM', 'PHS', 'PTM', 'PTS'): pulse(p)
setlane('NR', True); w.run(60)
print('after restart'); print(show(cellstate()))

m = Snake(N, 16, seed_cell=SEED)
DIRL = {'N': 'MDN', 'S': 'MDS', 'E': 'MDE', 'W': 'MDW'}
def tick(d):
    m.dirreg = d
    # model tail dir before tick
    tdir = ([d] + m.HD)[m.LS]
    grow = m.force_grow
    setlane(DIRL[d], True); w.run(10)
    pulse('PHM')
    setlane(DIRL[d], False); w.run(10)
    eat = bus('EAT')
    if not (eat or grow):
        setlane(DIRL[tdir], True); w.run(10)
        pulse('PTM'); pulse('PTS')
        setlane(DIRL[tdir], False); w.run(10)
    coll = bus('COLL')
    pulse('PHS')
    anyh = bus('ANYH')
    m.tick(None)
    return eat, anyh, coll

def place_food(c, r):
    ox, oz = c*TW, r*TD
    nscan = (ox+23, 1, oz+30); pfptorch = (ox+23, 0, oz+28)
    # measure ring delay
    t0 = w.time; setlane('RING', True, [r]); w.run(8); setlane('RING', False, [r])
    while w.on(nscan): w.run(1)
    dr = w.time - t0
    w.run(400)
    t1 = w.time; setlane('PFP', True)
    while w.b[pfptorch].lit: w.run(1)
    dp = w.time - t1
    setlane('PFP', False); w.run(100)
    T = w.time; setlane('RING', True, [r]); w.run(8); setlane('RING', False, [r])
    w.run(dr - dp + 2 - 8)
    setlane('PFP', True); w.run(4); setlane('PFP', False); w.run(300)

def food_cells():
    st = cellstate(); return sorted(k for k, v in st.items() if v['F'])

moves = sys.argv[2] if len(sys.argv) > 2 else 'EESSWN'
for d in moves:
    if d == 'F':
        tgt = (int(sys.argv[3]), int(sys.argv[4]))
        place_food(*tgt)
        print('food now at', food_cells(), 'anyf', bus('ANYF'))
        m.F[tgt] = 1
        continue
    eat, anyh, coll = tick(d)
    st = cellstate()
    got = show(st); exp = m.show().replace('*', '.')
    # model show uses (x,y); same layout
    print(f'move {d}: eat={eat} anyh={anyh} coll={coll} model_over={m.gameover}')
    print(got)
    if got != exp:
        print('EXPECTED'); print(exp)
print('burnouts', w.burnouts[:5], 'time', w.time)
