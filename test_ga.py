"""Gate-array test: AND/NOR gate, RS latch (feedback), D-latch, drum timing.
usage: python3 test_ga.py [game]"""
import sys
from sim import *
import art, gatearray, check

GAME = 'game' in sys.argv
w = World()
ga = gatearray.GateArray(u0=0, label='t')
for i, n in enumerate(['A', 'B', 'S', 'R', 'D', 'E', 'GO']):
    ga.input(n, row=2 * i)
ga.gate('AND', [('A', '-'), ('B', '-')], nor=True)            # A and B
ga.rs('Q', [('S', '+')], [('R', '+')])
ga.dlatch('DL', ('D', '+'), ('E', '+'), nor=True)
ga.drum('DR')
ga.gate('DR', [('GO', '+')])
ga.gate('P1', [('DR', '+', 20)])
ga.gate('P2', [('DR', '+', 45)])
ga.gate('P3', [('DR', '+', 80)])
outs = ['AND', 'Q', 'DL', 'P1', 'P2', 'P3']
ga.place()
for n in outs: ga.output(n, to_u=ga.u1 + 2)
ga.assign_rows(); ga.build(w, art.Frame())
print('u1', ga.u1, 'rows', {n: (ga.nets[n].row, ga.nets[n].wrow) for n in ga.nets})
IN = {}
for n in ['A', 'B', 'S', 'R', 'D', 'E', 'GO']:
    r = ga.nets[n].row
    p = (ga.u0 - 1, -1, r); w.solid(p, 'white_concrete', 'in:' + n); w.solid((ga.u0 - 1, -2, r), 'stone')
    IN[n] = p
OUT = {}
for n in outs:
    r = ga.nets[n].row; u = ga.u1 + 3
    w.lamp((u, -1, r), 'out:' + n); w.solid((u, -2, r), 'stone'); OUT[n] = (u, -1, r)
w.finalize()
print('blocks', len(w.b), 'mixed nets', check.net_labels(w)[:5])
w.settle_initial()
if GAME:
    import mctest
    T = mctest.Diff(w)
    setin = lambda n, v: T.set_input(IN[n], v); run = T.step
else:
    T = None
    def setin(n, v): w.swap(IN[n], Block('rblock') if v else Block('solid', 'white_concrete'))
    run = w.run
o = lambda n: w.b[OUT[n]].lit
bad = 0
def expect(n, v, msg):
    global bad
    ok = o(n) == v; bad += not ok
    print(f'{msg:28s} {n}={o(n)} {"OK" if ok else "BAD"}')
run(80)
for a in (0, 1):
    for b in (0, 1):
        setin('A', a); setin('B', b); run(60); expect('AND', bool(a and b), f'A={a} B={b}')
setin('S', 1); run(40); setin('S', 0); run(60); expect('Q', True, 'after set')
setin('R', 1); run(40); setin('R', 0); run(60); expect('Q', False, 'after reset')
setin('D', 1); setin('E', 1); run(40); setin('E', 0); run(10); setin('D', 0); run(60); expect('DL', True, 'latched 1')
setin('E', 1); run(40); setin('E', 0); run(60); expect('DL', False, 'latched 0')
if T: T.diff(label='mid')
# drum: measure first-on times of P1..P3 (in redstone ticks after GO)
seen = {}
def hook(wd):
    for n in ('P1', 'P2', 'P3'):
        if n not in seen and wd.b[OUT[n]].lit: seen[n] = (wd.time - t0) / 2
t0 = w.time
if T:
    setin('GO', 1); run(32); setin('GO', 0); run(300)
else:
    w.swap(IN['GO'], Block('rblock')); w.run(32, hook=hook)
    w.swap(IN['GO'], Block('solid', 'white_concrete')); w.run(300, hook=hook)
    print('drum arrival (rt)', seen, 'diffs', seen.get('P2', 0) - seen.get('P1', 0), seen.get('P3', 0) - seen.get('P2', 0))
if T: T.diff(label='end'); T.close()
print('errors', bad, 'burnouts', w.burnouts[:3])
