"""Plant + Python protocol vs reference Snake.  usage: python3 test_plant.py N moves L seed"""
import sys, random, time
from collections import deque
import plant_driver as pd

N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
MOVES = int(sys.argv[2]) if len(sys.argv) > 2 else 20
L = int(sys.argv[3]) if len(sys.argv) > 3 else 120
SEED = int(sys.argv[4]) if len(sys.argv) > 4 else 1
rng = random.Random(SEED)
t0 = time.time()
dr = pd.Driver(N)
print('built', len(dr.w.b), 'blocks', round(time.time() - t0, 1), 's')


class Ref:
    def __init__(self):
        y0 = N // 2 - 1
        self.body = deque([(2, y0), (1, y0), (0, y0)])     # head first
        self.dirs = {(0, y0): 'E', (1, y0): 'E'}
        self.S = (1, y0); self.food = None; self.score = 0
    def search(self):
        tries = 0
        while True:
            sx, sy = self.S
            if sy < N and (sx, sy) not in self.body:
                self.food = (sx, sy); return tries
            self.S = ((sx + 1) % N, (sy + 1) % (N + 1)); tries += 1
    def move(self, d):
        hx, hy = self.body[0]; dx, dy = pd.DIRS[d]
        nh = (hx + dx, hy + dy)
        self.dirs[(hx, hy)] = d
        eat = nh == self.food
        if not eat:
            t = self.body.pop(); self.dirs.pop(t, None)
        if not (0 <= nh[0] < N and 0 <= nh[1] < N): return 'wall'
        if nh in self.body: return 'coll'
        self.body.appendleft(nh)
        if eat: self.food = None; self.score += 1
        return 'eat' if eat else 'ok'
    def expected(self):
        b = {(c, r): (0, 0, 0) for c in range(N) for r in range(N)}
        for p in self.body:
            if p == self.body[0]: b[p] = (1, 0, 0)
            else: b[p] = (1,) + pd.ENC[self.dirs[p]]
        if self.food: b[self.food] = (0, 1, 0)
        return b


def show(b):
    rows = []
    for r in range(N):
        rows.append(''.join('#' if b[(c, r)][0] else ('*' if b[(c, r)][1] else '.') for c in range(N)))
    return '\n'.join(rows)


errors = 0
dr.restart(L); ref = Ref()
tr = dr.place_food(L); rt = ref.search()
cur = 'E'
for m in range(MOVES):
    got = dr.board(); exp = ref.expected()
    if got != exp:
        errors += 1
        print('MISMATCH before move', m); print(show(got)); print('expected'); print(show(exp))
        bad = [(k, got[k], exp[k]) for k in got if got[k] != exp[k]]; print(bad[:8]); break
    hx, hy = ref.body[0]
    opts = [d for d in 'NSEW' if d != pd.OPP[cur]]
    safe = [d for d in opts if 0 <= hx + pd.DIRS[d][0] < N and 0 <= hy + pd.DIRS[d][1] < N
            and (hx + pd.DIRS[d][0], hy + pd.DIRS[d][1]) not in list(ref.body)[:-1]]
    if safe and ref.food and rng.random() < 0.8:
        fx, fy = ref.food
        d = min(safe, key=lambda d: abs(hx + pd.DIRS[d][0] - fx) + abs(hy + pd.DIRS[d][1] - fy) + rng.random() * 0.5)
    else:
        d = rng.choice(safe) if safe and rng.random() < 0.97 else rng.choice(opts)
    cur = d
    eat, coll, wall = dr.tick(d, L)
    res = ref.move(d)
    exp_end = res in ('wall', 'coll')
    got_end = coll or wall
    print(f'move {m} {d} plant eat={eat} coll={coll} wall={wall} | ref {res} score {ref.score} t={dr.t_rt}rt')
    if got_end != exp_end or (res == 'eat') != bool(eat):
        errors += 1; print('OUTCOME MISMATCH'); break
    if exp_end:
        print('game over; restart'); dr.restart(L); ref = Ref(); cur = 'E'
        dr.place_food(L); ref.search(); continue
    if res == 'eat':
        dr.place_food(L); ref.search()
print('errors', errors, 'burnouts', dr.w.burnouts[:3], 'sim', round(time.time() - t0, 1), 's')
