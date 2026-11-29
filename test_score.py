"""score unit standalone: INC pulses -> digits; RSTP; WIN at the target (sim, optional Paper)"""
import sys, time
from sim import *
import score, art
N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
COUNT = int(sys.argv[2]) if len(sys.argv) > 2 else 15
w = World()
ext = {'INC': 600, 'RSTP': 602, 'WIN': 604, 'LOSE': [8 + 200, 10 + 200], 'WINL': [8 + 200, 10 + 200]}
# panels share rows in this bench (no lanes for them)
sc = score.Score(N, x0=0, z0=200)
ext['LOSE'] = [200 + 2]; ext['WINL'] = [200 + 2]
sc.build(w, ext)
ga = sc.ga
IN = {}
for n in ('INC', 'RSTP'):
    z = ga.nets[n].row; p = (ga.u0 - 1, -1, z); w.solid(p, 'white_concrete', 'in:' + n); w.solid((ga.u0 - 1, -2, z), 'stone'); IN[n] = p
zw = ga.nets['WIN'].row
# panel tap lanes need a source: put stone under the panel taps
for (x, z) in sc.panel_taps['LOSE'] + sc.panel_taps['WINL']:
    if (x, -1, z) not in w.b: w.solid((x, -1, z), 'stone')
w.finalize()
pts = ga.init_points(w, art.Frame())
w.settle_initial(max_gt=50)
for p in pts: w.swap(p, Block('rblock'))
w.run(20000, until_idle=True)
for p in pts: w.swap(p, Block('air')); del w.b[p]
w.run(20000, until_idle=True)
print('blocks', len(w.b), 'GA width', ga.u1 - ga.u0)
def pulse(n, rt=32):
    w.swap(IN[n], Block('rblock')); w.run(2 * rt); w.swap(IN[n], Block('solid', 'white_concrete'))
def read_digit(dig):
    lit = {}
    for p, b in w.b.items():
        if b.kind == 'lamp' and b.label and b.label.startswith(dig + '.'):
            s = b.label.split('.')[1]
            lit.setdefault(s, []).append(b.lit)
    segs = ''.join(sorted(s for s, v in lit.items() if all(v)))
    partial = [s for s, v in lit.items() if any(v) and not all(v)]
    return segs, partial
INV = {''.join(sorted(v)): k for k, v in score.GLYPH.items()}
def value():
    out = []
    for dig in ('H', 'T', 'U'):
        segs, partial = read_digit(dig)
        if partial: return f'PARTIAL {dig} {partial}'
        if dig == 'H': out.append('1' if segs == 'bc' else ('' if segs == '' else '?' + segs))
        else: out.append(str(INV.get(segs, '' if segs == '' else '?' + segs)))
    return ''.join(out)
pulse('RSTP'); w.run(2 * 600)
bad = 0
target = score.target_score(N)
print('after reset', value(), 'WIN', w.on((ga.u0 - 1 if False else ga.nets['WIN'].row and (ga.nets['WIN']._pu - 1), -1, zw)))
for i in range(1, COUNT + 1):
    pulse('INC'); w.run(2 * 600)
    v = value(); exp = str(i)
    winv = w.on((ga.nets['WIN']._pu - 1, -1, zw))
    ok = v == exp and (winv == (i == target))
    bad += not ok
    print(i, v, 'WIN' if winv else '', 'OK' if ok else 'BAD')
print('errors', bad, 'burnouts', w.burnouts[:3])
