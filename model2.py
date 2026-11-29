"""Tail-first tick model (matches the redstone sequencer order).
 per tick:  TH = EL or GROW (captured at tick start)
   1. if not TH: tail moves along HD[LS-1]; old tail cell O cleared
   2. food placed (if no food anywhere) at scan cell if empty
   3. head moves along DirL ; EAT/COLL/WALL evaluated (O already without old tail)
   4. PHS: H<-Hm ; O|=H ; F&=~H
   5. push DirL into HD ; if TH: LS+=1 (cap M-1) ; GROW=0 ; EL=EAT
"""
import random
DIRS = {'N': (0, -1), 'S': (0, 1), 'E': (1, 0), 'W': (-1, 0)}

class Snake2:
    def __init__(self, n=4, m=8, seed_cell=(0, 1)):
        self.n, self.m, self.seed = n, m, seed_cell
        self.restart()
    def cells(self): return [(x, y) for y in range(self.n) for x in range(self.n)]
    def restart(self):
        z = lambda: {c: 0 for c in self.cells()}
        self.H, self.T, self.O, self.F = z(), z(), z(), z()
        s = self.seed
        self.H[s] = self.T[s] = self.O[s] = 1
        self.dirreg = 'E'; self.HD = ['E'] * self.m; self.LS = 0
        self.EL = 0; self.GROW = 1; self.gameover = False; self.score = 0; self.ticks = 0
    def move(self, tok, d):
        dx, dy = DIRS[d]; out = {c: 0 for c in self.cells()}
        for (x, y), v in tok.items():
            if v and (x+dx, y+dy) in out: out[(x+dx, y+dy)] = 1
        return out
    def tick(self, scan):
        if self.gameover: return
        dirl = self.dirreg
        TH = (self.EL or self.GROW) and self.LS < self.m - 1
        if not TH:
            tdir = self.HD[self.LS - 1]
            for c in self.cells():
                if self.T[c]: self.O[c] = 0
            self.T = self.move(self.T, tdir)
        if not any(self.F.values()) and scan is not None and not self.O[scan]:
            self.F[scan] = 1
        Hm = self.move(self.H, dirl)
        eat = any(Hm[c] and self.F[c] for c in self.cells())
        coll = any(Hm[c] and self.O[c] for c in self.cells())
        wall = not any(Hm.values())
        if coll or wall: self.gameover = True
        self.H = Hm
        for c in self.cells():
            if self.H[c]: self.O[c] = 1; self.F[c] = 0
        self.HD = [dirl] + self.HD[:-1]
        if TH: self.LS += 1
        self.GROW = 0
        self.EL = 1 if eat else 0
        if eat: self.score += 1
        self.ticks += 1
        return eat, coll, wall
    def show(self):
        return '\n'.join(''.join('H' if self.H[(x, y)] else 'T' if self.T[(x, y)] else 'o' if self.O[(x, y)]
                                 else '*' if self.F[(x, y)] else '.' for x in range(self.n)) for y in range(self.n))

def reference(n, m, inputs, scans, seed):
    from collections import deque
    body = deque([seed]); d = 'E'; food = None; hold = 1; score = 0
    for inp, sc in zip(inputs, scans):
        if inp: d = inp
        if not hold: body.pop()
        if food is None and sc is not None and sc not in body: food = sc
        hx, hy = body[0]; dx, dy = DIRS[d]; nh = (hx+dx, hy+dy)
        if not (0 <= nh[0] < n and 0 <= nh[1] < n) or nh in body:
            yield None; return
        body.appendleft(nh)
        eat = nh == food
        if eat: score += 1; food = None
        hold = 1 if (eat and len(body) < m) else 0
        yield set(body), food, score

if __name__ == '__main__':
    rng = random.Random(3); n, m = 4, 8; bad = 0
    for g in range(4000):
        s = Snake2(n, m); L = 60
        inputs = [rng.choice([None, None, 'N', 'S', 'E', 'W']) for _ in range(L)]
        scans = [rng.choice(s.cells()) for _ in range(L)]
        ref = list(reference(n, m, inputs, scans, s.seed))
        for t in range(L):
            if inputs[t]: s.dirreg = inputs[t]
            s.tick(scans[t])
            if t >= len(ref): break
            if ref[t] is None:
                if not s.gameover: bad += 1; print('miss over', g, t)
                break
            body, food, score = ref[t]
            simbody = {c for c in s.cells() if s.O[c]}
            fl = [c for c in s.cells() if s.F[c]]
            if simbody != body or fl != ([food] if food else []) or s.score != score or s.gameover:
                bad += 1; print('mismatch', g, t); print(s.show()); print(body, food, score); break
    print('mismatches', bad)
