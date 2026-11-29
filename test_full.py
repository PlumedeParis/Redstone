"""Full machine (controller + plant) vs reference Snake.
usage: python3 test_full.py N moves seed [trace]"""
import sys, random, time
from collections import deque
from sim import *
import machine_full, plant_driver as pd, ram

N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
MOVES = int(sys.argv[2]) if len(sys.argv) > 2 else 10
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
TRACE = 'trace' in sys.argv
LDP = 'ldpress' in sys.argv     # presses at random times around the direction-latch moment
HAM = 'ham' in sys.argv          # 4x4: follow a Hamiltonian cycle (always wins)
HAMC = [(0, 1), (1, 1), (2, 1), (2, 2), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3), (3, 3), (3, 2), (3, 1),
        (3, 0), (2, 0), (1, 0), (0, 0)]
rng = random.Random(SEED)
t0 = time.time()
w, plant, ga, T = machine_full.build(N)
# buttons on the player platform
IN = {b: w.platform.button_pos(b) for b in machine_full.BUTTONS}
w.finalize(); machine_full.settle(w, ga)
print('built', len(w.b), 'blocks', round(time.time() - t0, 1), 's; controller width', ga.u1 - ga.u0)
pos = {}
for p, b in w.b.items():
    if b.label and b.label.startswith('ctl.') and b.label.endswith('.out'):
        pos[b.label[4:-4]] = p
status = {'LOSE': pos['LOSE'], 'RUN': pos['RUN']}
on = lambda n: w.on(pos[n])

# port probes: controller side of every plant lane
probes = {}
for key, (z, x) in plant.lanes.items():
    probes[key] = (x, -5, z) if key[0] == 'TRUNK' else (x - 1, -1, z)     # tower top torches
events = []
last = {k: w.on(p) for k, p in probes.items()}
def hook(wd):
    for k, p in probes.items():
        v = wd.on(p)
        if v != last[k]:
            last[k] = v; events.append((wd.time // 2, k, v))

def press(b, rt=10):
    dev.append((w.time // 2, 'PRESS ' + b, True))
    w.press(IN[b]); w.run(2 * rt, hook=hook if TRACE else None)

def run_until(cond, maxrt, step=4):
    for i in range(0, maxrt, step):
        w.run(2 * step, hook=hook if TRACE else None)
        if cond(): return i
    return None


OPP = pd.OPP

class Ref:
    def __init__(self):
        y0 = N // 2 - 1
        self.body = deque([(2, y0), (1, y0), (0, y0)])
        self.dirs = {(0, y0): 'E', (1, y0): 'E'}
        self.S = (1, y0); self.food = None; self.score = 0; self.fn = True; self.dead = False
        self.won = False
    def stepS(self):
        sx, sy = self.S; self.S = ((sx + 1) % N, (sy + 1) % (N + 1))
    def search(self):
        while True:
            sx, sy = self.S
            if sy < N and (sx, sy) not in self.body:
                self.food = (sx, sy); self.fn = False; return
            self.stepS()
    def move(self, d):
        self.stepS()
        hx, hy = self.body[0]; dx, dy = pd.DIRS[d]; nh = (hx + dx, hy + dy)
        self.dirs[(hx, hy)] = d
        eat = nh == self.food
        if not eat:
            t = self.body.pop(); self.dirs.pop(t, None)
        if not (0 <= nh[0] < N and 0 <= nh[1] < N) or nh in self.body:
            self.dead = True; return 'dead'
        self.body.appendleft(nh)
        if eat: self.food = None; self.score += 1; self.fn = True
        if len(self.body) == N * N:
            self.won = True; return 'WIN'
        if self.fn: self.search()
        return 'eat' if eat else 'ok'
    def expected(self):
        b = {(c, r): (0, 0, 0) for c in range(N) for r in range(N)}
        for p in self.body:
            b[p] = (1, 0, 0) if p == self.body[0] else (1,) + pd.ENC[self.dirs[p]]
        if self.food: b[self.food] = (0, 1, 0)
        return b

import score as _score
DIGL = {}
for p, b in w.b.items():
    if b.kind == 'lamp' and b.label and b.label[:2] in ('H.', 'T.', 'U.'):
        DIGL.setdefault(b.label[0], {}).setdefault(b.label.split('.')[1], []).append(p)
INV = {''.join(sorted(v)): k for k, v in _score.GLYPH.items()}
def score_value():
    out = []
    for dig in ('H', 'T', 'U'):
        segs = ''.join(sorted(s for s, ps in DIGL.get(dig, {}).items() if all(w.on(q) for q in ps)))
        if any(any(w.on(q) for q in ps) and not all(w.on(q) for q in ps) for ps in DIGL.get(dig, {}).values()):
            return 'PARTIAL'
        if dig == 'H': out.append('1' if segs == 'bc' else ('' if segs == '' else '?'))
        else: out.append(str(INV.get(segs, '' if segs == '' else '?')))
    return ''.join(out)
def board():
    out = {}
    for r in range(N):
        for c in range(N):
            out[(c, r)] = tuple(int(w.on((16 * c + 6, 1, 16 * r + zb))) for zb in ram.BITS.values())
    return out
def show(b):
    return '\n'.join(''.join('#' if b[(c, r)][0] else ('*' if b[(c, r)][1] else '.') for c in range(N)) for r in range(N))

errors = 0; games = 0; wins = 0
PORT = {k: p for k, p in probes.items()}
plast = {k: w.on(p) for k, p in PORT.items()}
pev = []            # (rt, key, value)
DBG = ['DLnone', 'NONEL', 'LD2', 'aN', 'aS', 'aE', 'aW', 'aNd', 'aSd', 'aEd', 'aWd', 'W1M', 'W3M', 'R3M', 'stbA', 'stbC', 'RCSTB', 'RR3STB', 'ndO', 'ndD1', 'w1d0', 'ALLM', 'RSTM', 'TK1', 'WIN', 'WINev', 'WINL', 'nWINL', 'INC', 'ENDA', 'LD', 'DLE', 'DLN', 'DLS', 'DLW', 'DE', 'DN', 'DS', 'DW', 'P1H', 'P2H', 'DLYr', 'DLXr', 'HYM', 'HYP', 'phi1HY', 'phi2HY', 'BUSY', 'RDIR', 'IDLE', 'RUN', 'TK2go', 'ENDany', 'TD0L', 'TD1L', 'TXr', 'TYr', 'P1T', 'P2T', 'SELT', 'selT', 'SRCH', 'OCCL', 'FDMs', 'FDM', 'FSTB', 'STB', 'SUCC', 'START_s', 'START', 'sf1', 'sf2', 'RETRY', 'SELS', 'ndD0', 'selS']
dlast = {n: False for n in DBG}
dev = []
allp = []
TOK = {}
for p, b in w.b.items():
    if b.label and b.kind == 'solid' and b.label.endswith('.S') and b.label[:2] in ('HX', 'HY', 'TX', 'TY', 'SX', 'SY'):
        TOK[p] = b.label[:-2]
tlast = {p: False for p in TOK}
def phook(wd):
    for p in TOK:
        v = wd.on(p)
        if v != tlast[p]: tlast[p] = v; dev.append((wd.time // 2, TOK[p], v))
    for n in DBG:
        if n in pos:
            v = wd.on(pos[n])
            if v != dlast[n]: dlast[n] = v; dev.append((wd.time // 2, n, v))
    for k, p in PORT.items():
        v = wd.on(p)
        if v != plast[k]: plast[k] = v; pev.append((wd.time // 2, k, v)); allp.append((wd.time // 2, k, v))
def check_ports():
    """data/sel stable around every STB pulse; P/M/nRST stable around phi pulses"""
    bad = []
    def segs(key):
        out = []; on_t = None
        for (t, k, v) in pev:
            if k != key: continue
            if v: on_t = t
            elif on_t is not None: out.append((on_t, t)); on_t = None
        return out
    def changes(key, a, b): return [t for (t, k, v) in pev if k == key and a <= t <= b]
    M = 6
    for (a, b) in segs(('TRUNK', 'STB')):
        for d in ('dO', 'dD0', 'dD1'):
            c = changes(('TRUNK', d), a - M, b + M)
            if c:
                prev = [t for (t, k, v) in pev if k == ('TRUNK', d) and t < a - M][-1:]
                bad.append(f'data {d} changes {c} near STB {a}-{b} (previous change {prev})')
        for r in ('HX', 'HY', 'TX', 'TY', 'SX', 'SY', 'ALLX', 'ALLY'):
            for l in ('sel', 'nALL'):
                if (r, l) in PORT:
                    c = changes((r, l), a - 40, b + 40)
                    if c: bad.append(f'{r}.{l} changes {c} near STB {a}-{b}')
    for r in ('HX', 'HY', 'TX', 'TY', 'SX', 'SY'):
        p1 = segs((r, 'phi1')); p2 = segs((r, 'phi2'))
        for (a, b) in p1:
            nxt = [s for s in p2 if s[0] >= a]
            if not nxt: continue
            c2a, c2b = nxt[0]
            if c2a <= b: bad.append(f'{r} phi1 {a}-{b} overlaps phi2 {c2a}-{c2b}')
            for l in ('P', 'M', 'nRST'):
                if (r, l) in PORT:
                    c = changes((r, l), a - M, c2b + M)
                    if c: bad.append(f'{r}.{l} changes {c} during clock {a}-{c2b}')
    pev.clear()
    return bad
start_seen = [False]
dev_mark = [0]
import collections
def edge(wd):
    v = wd.on(pos['START'])
    r = v and not start_seen[0]; start_seen[0] = v
    return r
def wait_start(maxrt):
    for i in range(maxrt):
        w.run(2, hook=phook)
        if edge(w): return i
    return None

t_last = time.time()
press('BR'); ref = Ref(); cur = 'E'; nxt = 'E'
moves = 0
import copy
def mhead():
    xs = [int(n[2:]) for p, n in TOK.items() if n.startswith('HX') and w.on(p)]
    ys = [int(n[2:]) for p, n in TOK.items() if n.startswith('HY') and w.on(p)]
    return (xs[0], ys[0]) if len(xs) == 1 and len(ys) == 1 else ('bad', xs, ys)
if LDP:
    # each step: press a random direction at START + k (k in 0..220 rt, around the latch
    # moment).  The press may take effect this step or the next; either is accepted.
    pend = None
    recent = []          # directions pressed in the last two steps
    fresh = True         # first START after a restart: nothing to check yet
    while moves < MOVES:
        dt = wait_start(200000)
        cands = list(dict.fromkeys([cur] + [p for p in recent if p]))
        if dt is None:
            outs = []
            for c in cands:
                r2 = copy.deepcopy(ref); outs.append(r2.move(c))
            if 'dead' in outs and (w.on(status['LOSE']) or not w.on(status['RUN'])):
                print('game over (legit, candidates', cands, outs, ')'); games += 1
                press('BR'); ref = Ref(); cur = 'E'; recent = []; fresh = True; continue
            errors += 1; print('UNEXPECTED STOP', cands, outs, mhead())
            t1 = w.time // 2
            for e in dev:
                if e[1][:2] not in ('TX', 'TY', 'SX', 'SY') and e[1] not in ('STB', 'ndD0', 'ndO', 'ndD1'): print('  ', e)
            break
        if not fresh:
            w.run(2 * 20)
            h = mhead(); used = None
            for c in cands:
                r2 = copy.deepcopy(ref); res = r2.move(c)
                if res != 'dead' and r2.body[0] == h: used = c; ref = r2; break
            if used is None:
                errors += 1; print('HEAD MISMATCH', h, 'cands', cands, 'ref head', ref.body[0]); break
            cur_next = used
            w.run(2 * 130, hook=phook)
            got = board(); exp = ref.expected()
            if got != exp:
                errors += 1; print('MISMATCH at move', moves); print(show(got)); print('expected'); print(show(exp)); break
            if score_value() != str(ref.score):
                errors += 1; print('SCORE MISMATCH', score_value(), ref.score); break
            moves += 1
            print(f'move {moves} used {used} (cands {cands}) score {ref.score} tick {dt}rt', flush=True)
            cur = cur_next
        fresh = False
        # press for the coming steps at a random moment near the latch
        d = rng.choice('NSEW')
        k = rng.randrange(0, 220)
        w.run(2 * k)
        press('B' + d)
        recent = (recent + [d])[-2:]
        # the press is accepted against the latched direction; if it lands after this
        # step's latch, it applies next step; both are candidates at the next START
    print('errors', errors, 'games', games, 'burnouts', w.burnouts[:3]); sys.exit(0)
while moves < MOVES:
    dt = wait_start(200000)
    if dt is None and ref.won:
        w.run(2 * 300)
        got = board(); exp = ref.expected(); sv = score_value()
        ok = got == exp and sv == str(ref.score) and on('WINL') and not on('LOSE')
        print('WIN reached:', 'OK' if ok else 'BAD', 'score', sv, 'WINL', on('WINL'), 'LOSE', on('LOSE'))
        if not ok:
            errors += 1; print(show(got))
            t1 = w.time // 2
            for e in dev:
                if e[0] > t1 - 8000 and e[1][:2] not in ('TX', 'TY', 'SX', 'SY', 'HX', 'HY') and e[1] not in ('STB', 'ndD0'): print('  ', e)
            break
        games += 1; wins += 1
        press('BR'); ref = Ref(); cur = 'E'; nxt = 'E'; continue
    if dt is not None and ref.won:
        errors += 1; print('controller continued after WIN'); break
    if dt is None:
        if w.on(status['LOSE']) or not w.on(status['RUN']):
            if not ref.dead:
                errors += 1; print('UNEXPECTED STOP'); print(show(board()))
                print({n: int(on(n)) for n in ('O1L', 'C3L', 'EATL', 'WALLL', 'TD0L', 'TD1L', 'LOSE', 'RUN', 'FN') if n in pos})
                print('ref body', list(ref.body), 'food', ref.food, 'last move', cur)
                t1 = w.time // 2
                cnt = {}
                for e in dev:
                    if e[1][:2] in ('TX', 'TY', 'SX', 'SY') or e[1] in ('STB', 'ndD0'): continue
                    cnt[e[1]] = cnt.get(e[1], 0) + 1
                    if e[0] > t1 - 20000 and cnt[e[1]] < 400 and (e[1] not in ('DE', 'DN') or cnt[e[1]] < 200): print('  ', e)
                for name in ('HX', 'HY', 'TX', 'TY'):
                    vals = sorted((int(b.label[2:].split('.')[0]), int(w.on(p))) for p, b in w.b.items()
                                  if b.label and b.label.startswith(name) and b.label.endswith('.S') and b.kind == 'solid')
                    print(name, [k for k, v in vals if v])
                break
            print('game over, restarting'); games += 1
            press('BR'); ref = Ref(); cur = 'E'; nxt = 'E'; continue
        errors += 1; print('NO START'); break
    if ref.dead:
        errors += 1; print('controller continued after death'); break
    by = collections.defaultdict(list)
    for e in dev[dev_mark[0]:]:
        if not e[1].startswith('PRESS') and e[1][:2] not in ('TX', 'TY', 'SX', 'SY', 'HX', 'HY'): by[e[1]].append(e[0])
    dev_mark[0] = len(dev)
    ring = {k: len(ts) for k, ts in by.items() if any(ts[i + 5] - ts[i] < 100 for i in range(len(ts) - 5))}
    if ring:
        errors += 1; print('RINGING', ring); break
    pb = check_ports()
    if pb:
        print('PORT TIMING:', *pb[:6], sep='\n  ')
        import re as _re
        tt = [int(x) for x in _re.findall(r'near STB (\d+)-', ' '.join(pb))]
        for e in dev:
            if any(abs(e[0] - a) < 160 for a in tt) and e[1][:2] not in ('TX', 'TY', 'SX', 'SY', 'HX', 'HY'):
                print('    T', e)
    if moves > 0 or games > 0:
        w.run(2 * 150, hook=phook)
        got = board(); exp = ref.expected()
        sv = score_value()
        if sv != str(ref.score):
            errors += 1; print('SCORE MISMATCH', sv, 'expected', ref.score)
        if got != exp:
            errors += 1; print('MISMATCH at move', moves); print(show(got)); print('expected'); print(show(exp))
            print([(k, got[k], exp[k]) for k in got if got[k] != exp[k]][:6])
            t1 = w.time // 2
            for e in dev:
                if e[0] > t1 - 4000: print('  ', e)
            pe = [e for e in allp if e[0] > t1 - 4000]
            for e in pe: print('  P', e)
            break
    else:
        w.run(2 * 150, hook=phook)
    # this tick moves in direction nxt (latched at +8)
    cur = nxt
    res = ref.move(cur)
    # choose the next direction and press it now (after LD)
    hx, hy = ref.body[0]
    opts = [d for d in 'NSEW' if d != OPP[cur]]
    safe = [d for d in opts if 0 <= hx + pd.DIRS[d][0] < N and 0 <= hy + pd.DIRS[d][1] < N
            and (hx + pd.DIRS[d][0], hy + pd.DIRS[d][1]) not in list(ref.body)[:-1]]
    if HAM:
        cyc = HAMC
        i = cyc.index((hx, hy)); nx_, ny_ = cyc[(i + 1) % len(cyc)]
        d = [k for k, v in pd.DIRS.items() if (hx + v[0], hy + v[1]) == (nx_, ny_)][0]
    elif safe and ref.food and rng.random() < 0.8:
        fx, fy = ref.food
        d = min(safe, key=lambda d: abs(hx + pd.DIRS[d][0] - fx) + abs(hy + pd.DIRS[d][1] - fy) + rng.random() * 0.5)
    elif rng.random() < 0.1:
        d = rng.choice('NSEW')           # includes reverse presses (must be ignored)
    else:
        d = rng.choice(safe) if safe else rng.choice(opts)
    if d != cur:
        press('B' + d)
    nxt = d if d != OPP[cur] else cur
    moves += 1
    print(f'move {moves} {cur} -> {res} score {ref.score} wall {round(time.time()-t_last,1)}s tick {dt}rt', flush=True)
    t_last = time.time()
print('errors', errors, 'games', games, 'wins', wins, 'burnouts', w.burnouts[:3])
