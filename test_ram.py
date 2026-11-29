"""Write/read test of the RAM board, driven directly at the lane / column inputs.
usage: python3 test_ram.py [nx ny] [game]"""
import sys, random
from sim import *
import ram

nx = int(sys.argv[1]) if len(sys.argv) > 1 else 2
ny = int(sys.argv[2]) if len(sys.argv) > 2 else 2
GAME = 'game' in sys.argv

w = World()
XA = -2
f, cells, lanes = ram.build_board(w, nx, ny, 0, 0, lane_x0=XA)
IN = {}
for (name, r), (z, kind) in lanes.items():
    if name in ram.BUS:
        w.lamp((XA - 1, -1, z), f'out:{name}{r}'); IN[('out', name, r)] = (XA - 1, -1, z)
        w.solid((XA - 1, -2, z), 'stone')
    else:
        w.solid((XA - 1, -1, z), 'white_concrete', f'in:{name}{r}'); IN[(name, r)] = (XA - 1, -1, z)
        w.solid((XA - 1, -2, z), 'stone')
for c in range(nx):
    x = c * ram.PX + ram.COL_X
    p = (x, 3, -3)
    w.solid(p, 'white_concrete', f'in:C{c}'); IN[('C', c)] = p
w.finalize()
import check
hz = check.hazards(w)
print('hazards', len(hz)); [print('  ', h) for h in hz[:20]]
nl = check.net_labels(w)
print('mixed nets', len(nl)); [print('  ', n) for n in nl[:20]]
w.settle_initial()
print('blocks', len(w.b), 'burnouts', w.burnouts)

if GAME:
    import mctest
    T = mctest.Diff(w)
    def setin(p, v): T.set_input(p, v)
    def run(gt): T.step(gt)
else:
    T = None
    def setin(p, v):
        w.swap(p, Block('rblock', 'redstone_block') if v else Block('solid', 'white_concrete'))
    def run(gt): w.run(gt)

state = {}
for (name, r) in [k for k in IN if k[0] != 'out' and k[0] != 'C']:
    state[(name, r)] = False

def lane(name, r, v):
    setin(IN[(name, r)], v)

def select(c, r, v):
    lane('R', r, v); setin(IN[('C', c)], v)

def write(c, r, O, D0, D1):
    for rr in range(ny):
        lane('dO', rr, not O); lane('dD0', rr, not D0); lane('dD1', rr, not D1)
    select(c, r, True); run(80)
    for rr in range(ny): lane('STB', rr, True)
    run(16)
    for rr in range(ny): lane('STB', rr, False)
    run(16)
    select(c, r, False); run(60)

def read(c, r):
    select(c, r, True); run(100)
    v = tuple(w.b[IN[('out', b, r)]].lit for b in ('bO', 'bD0', 'bD1'))
    others = [w.b[IN[('out', b, rr)]].lit for rr in range(ny) if rr != r for b in ('bO', 'bD0', 'bD1')]
    select(c, r, False); run(60)
    return v, any(others)

def clear_all():
    for rr in range(ny):
        lane('dO', rr, True); lane('dD0', rr, True); lane('dD1', rr, True); lane('R', rr, True)
    for c in range(nx): setin(IN[('C', c)], True)
    run(80)
    for rr in range(ny): lane('STB', rr, True)
    run(16)
    for rr in range(ny): lane('STB', rr, False)
    run(16)
    for rr in range(ny): lane('R', rr, False)
    for c in range(nx): setin(IN[('C', c)], False)
    run(60)
clear_all()
if T: T.diff(label='after clear')
rng = random.Random(5)
model = {(c, r): (0, 0, 0) for c in range(nx) for r in range(ny)}
bad = 0
for it in range(int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 12):
    c, r = rng.randrange(nx), rng.randrange(ny)
    if rng.random() < 0.5:
        v = tuple(rng.randrange(2) for _ in range(3))
        write(c, r, *v); model[(c, r)] = v
        print('write', (c, r), v)
    else:
        got, leak = read(c, r)
        ok = got == tuple(bool(x) for x in model[(c, r)]) and not leak
        bad += not ok
        print('read ', (c, r), got, 'expect', model[(c, r)], 'OK' if ok else 'BAD', 'leak' if leak else '')
    if T and it % 3 == 2:
        T.diff(label=f'it{it}')
# full readback
for (c, r), v in model.items():
    got, leak = read(c, r)
    ok = got == tuple(bool(x) for x in v) and not leak
    bad += not ok
    if not ok: print('final read', (c, r), got, v, 'BAD')
if T: T.diff(label='final'); T.close()
print('errors', bad, 'burnouts', w.burnouts[:3])
