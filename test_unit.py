"""Test one register row (bidirectional or ring) in sim (and optionally Paper).
usage: python3 test_unit.py [n] [bidir|ring] [mirror] [game]"""
import sys, random
from sim import *
import art, unit, check

n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
kind = sys.argv[2] if len(sys.argv) > 2 else 'bidir'
MIRROR = 'mirror' in sys.argv
GAME = 'game' in sys.argv
CONST = 1

w = World()
fr = art.Frame(0, 0, mirror=MIRROR)
built, holes = unit.register_row(w, fr, n, 'H', const_k=CONST, kind=kind, anyout=(kind == 'bidir'))
art.floor(w, fr, -4, n * unit.PITCH + 3, -3, 15, holes)
# column lines with an output lamp at the end
for k in range(n):
    u = k * unit.PITCH + unit.LINE_U
    unit.column_line(w, fr, u, 12, 18, joins=(13,), label=f'col{k}')
    w.lamp(fr.P(u, 3, 19), f'OUT{k}'); w.glass(fr.P(u, 2, 19))
# lane inputs (west end, u0-1) and the ANY output lamp
IN = {}
for name, v in unit.ROWS.items():
    if name in built and name not in ('Elink', 'Wlink', 'ANY'):
        p = fr.P(-5, -1, v); w.solid(p, 'white_concrete', 'in:' + name); IN[name] = p
        w.solid(fr.P(-5, -2, v), 'stone')
if 'ANY' in built:
    p = fr.P(-5, -1, unit.ROWS['ANY']); w.lamp(p, 'ANYOUT'); w.solid(fr.P(-5, -2, unit.ROWS['ANY']), 'stone')
w.finalize()
hz = [h for h in check.hazards(w)]
nl = check.net_labels(w)
print('blocks', len(w.b), 'hazards', len(hz), 'mixed nets', len(nl))
for x in nl[:10]: print('  mixed', x)
w.settle_initial()

if GAME:
    import mctest
    T = mctest.Diff(w)
    def setin(name, v): T.set_input(IN[name], v)
    def run(gt): T.step(gt)
else:
    T = None
    def setin(name, v):
        w.swap(IN[name], Block('rblock', 'redstone_block') if v else Block('solid', 'white_concrete'))
    def run(gt): w.run(gt)

# idle levels: nRST high (no reset), sel high to observe
setin('nRST', True); setin('sel', True); run(40)

def pulse(name, width=8):
    setin(name, True); run(2 * width); setin(name, False); run(2 * 6)

def clock():
    pulse('phi1'); pulse('phi2'); run(2 * 25)

def outputs():
    return [w.b[w_pos].lit for w_pos in [fr.P(k * unit.PITCH + unit.LINE_U, 3, 19) for k in range(n)]]

def reset():
    setin('P', False); setin('M', False); run(10)
    setin('nRST', False); run(20)
    clock()
    setin('nRST', True); run(20)

reset()
pos = CONST
bad = 0
o = outputs(); exp = [k == pos for k in range(n)]
print('after reset', o, 'OK' if o == exp else 'BAD'); bad += o != exp
rng = random.Random(1)
seq = ['P', 'P', 'M', 'M', 'M', 'P', 'P', 'P', 'P'] if kind == 'bidir' else ['ring'] * (n + 2)
for s in seq:
    if kind == 'ring':
        setin('P', True); setin('M', True); run(10); clock(); pos = (pos + 1) % n
    else:
        setin(s, True); run(10); clock(); setin(s, False); run(10)
        pos = pos + (1 if s == 'P' else -1)
        if pos >= n or pos < 0: pos = None
    o = outputs()
    exp = [k == pos for k in range(n)]
    ok = o == exp
    bad += not ok
    anyo = w.b[fr.P(-5, -1, unit.ROWS['ANY'])].lit if 'ANY' in built else None
    print(s, 'pos', pos, o, 'OK' if ok else 'BAD', 'any', anyo)
    if T: T.diff(label=f'{s}{pos}')
setin('sel', False); run(40)
o = outputs(); print('sel off', o, 'OK' if not any(o) else 'BAD'); bad += any(o)
if T: T.diff(label='final'); T.close()
print('errors', bad, 'burnouts', w.burnouts[:3])
