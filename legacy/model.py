"""Logic-level model of the redstone Snake, phase-accurate.

Per cell state:  Hm, H (head master/slave), Tm, T (tail master/slave), O (occupied), F (food)
Global:          dir register, history FIFO HD[0..M-1], length one-hot LS, score, gameover

Tick phases (identical order to the redstone sequencer):
  1. DirL <- DirReg ; push DirL into history? (done at end)  ; MD lines = DirL
  2. PHM : Hm <- OR_neighbours( Tok_n AND MD toward me ), Tok = H (head token)
  3. sample EAT = OR(Hm & F), ANYH = OR(Hm)
  4. if not EAT: PTM: O(tail) cleared (Tok=T), Tm <- moved tail ; PTS : T <- Tm
  5. sample COLL = OR(Hm & O) ; gameover if COLL or not ANYH
  6. PHS : H <- Hm ; O |= H ; F &= ~H
  7. history shift (HD[0] <- DirL) ; if EAT: LS shift, score+1
  8. PFP : if no food anywhere: food at scanner cell if not O
"""
import random
DIRS = {'N': (0, -1), 'S': (0, 1), 'E': (1, 0), 'W': (-1, 0)}

class Snake:
    def __init__(self, n=4, m=8, seed_cell=(0, 1)):
        self.n = n; self.m = m; self.seed = seed_cell
        self.restart()

    def cells(self):
        return [(x, y) for y in range(self.n) for x in range(self.n)]

    def restart(self, first_dir='E'):
        n = self.n
        z = lambda: {c: 0 for c in self.cells()}
        self.Hm, self.H, self.Tm, self.T, self.O, self.F = z(), z(), z(), z(), z(), z()
        s = self.seed
        self.Hm[s] = self.H[s] = self.Tm[s] = self.T[s] = 1
        self.O[s] = 1
        self.dirreg = first_dir
        self.HD = ['E'] * self.m
        self.LS = 0            # index of length-1 (one-hot position)
        self.score = 0
        self.gameover = False
        self.force_grow = True # first tick after restart grows (length 1 -> 2)
        self.ticks = 0

    def move(self, tok, d):
        dx, dy = DIRS[d]
        out = {c: 0 for c in self.cells()}
        for (x, y), v in tok.items():
            if v:
                t = (x + dx, y + dy)
                if t in out: out[t] = 1
        return out

    def tick(self, scan_cell):
        if self.gameover: return
        dirl = self.dirreg
        self.Hm = self.move(self.H, dirl)
        eat = any(self.Hm[c] and self.F[c] for c in self.cells())
        anyh = any(self.Hm.values())
        grow = eat or self.force_grow
        if not grow:
            tdir = self.HD[self.LS - 1] if self.LS >= 1 else None
            # tail direction is history entry LS-1 *after* this tick's push; equivalently
            # before the push it is HD[LS-1] where HD[0] is the newest pushed so far.
            tdir = ([dirl] + self.HD)[self.LS]
            for c in self.cells():
                if self.T[c]: self.O[c] = 0
            self.Tm = self.move(self.T, tdir)
            self.T = dict(self.Tm)
        coll = any(self.Hm[c] and self.O[c] for c in self.cells())
        if coll or not anyh:
            self.gameover = True
        # PHS
        self.H = dict(self.Hm)
        for c in self.cells():
            if self.H[c]:
                self.O[c] = 1; self.F[c] = 0
        # history / length
        self.HD = [dirl] + self.HD[:-1]
        if grow:
            if self.LS < self.m - 1: self.LS += 1
            if eat: self.score += 1
        self.force_grow = False
        # food placement
        if not any(self.F.values()):
            if scan_cell is not None and not self.O[scan_cell]:
                self.F[scan_cell] = 1
        self.food_pos = [c for c in self.cells() if self.F[c]]
        self.ticks += 1

    def snake_cells(self):
        return {c for c in self.cells() if self.O[c]}

    def show(self):
        rows = []
        for y in range(self.n):
            r = ''
            for x in range(self.n):
                c = (x, y)
                r += 'H' if self.H[c] else ('T' if self.T[c] else ('o' if self.O[c] else ('*' if self.F[c] else '.')))
            rows.append(r)
        return '\n'.join(rows)


def reference_game(n, inputs, scans, seed, m):
    """straightforward snake using a deque, for cross-checking"""
    from collections import deque
    body = deque([seed]); d = 'E'; food = None; ate_last = False; grow_pending = 1; score = 0; over = False
    hist = []
    for t, (inp, sc) in enumerate(zip(inputs, scans)):
        if over: break
        if inp: d = inp
        hx, hy = body[0]; dx, dy = DIRS[d]; nh = (hx+dx, hy+dy)
        if not (0 <= nh[0] < n and 0 <= nh[1] < n):
            over = True; break
        eat = (nh == food)
        if grow_pending or eat:
            if eat: score += 1; food = None
            grow_pending = 0
            if eat and len(body) >= m: pass
        else:
            body.pop()
        if nh in body:
            over = True; break
        body.appendleft(nh)
        hist.append(set(body))
        if food is None and sc is not None and sc not in body:
            food = sc
        ate_last = eat
        yield set(body), food, score, over
    if over:
        yield None, food, score, True


if __name__ == '__main__':
    rng = random.Random(5)
    n, m = 4, 16
    mismatches = 0
    for game in range(3000):
        s = Snake(n, m)
        inputs = []; scans = []
        L = 60
        for t in range(L):
            inputs.append(rng.choice([None, None, None, 'N', 'S', 'E', 'W']))
            scans.append(rng.choice(s.cells()))
        ref = list(reference_game(n, inputs, scans, s.seed, m))
        for t in range(L):
            if inputs[t]: s.dirreg = inputs[t]
            s.tick(scans[t])
            if t >= len(ref): break
            body, food, score, over = ref[t]
            if over:
                if not s.gameover:
                    mismatches += 1; print('miss over', game, t)
                break
            fl = [c for c in s.cells() if s.F[c]]
            ok = (s.snake_cells() == body and fl == ([food] if food else []) and s.score == score
                  and not s.gameover)
            if not ok:
                mismatches += 1
                print('mismatch game', game, 't', t); print(s.show()); print(body, food, score)
                break
    print('mismatches', mismatches)
