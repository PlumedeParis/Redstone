"""Board RAM cell (v3) and 12x12 board.

Each cell stores 3 bits in repeater-lock latches:
   O  (occupied)   D0, D1 (direction to the next segment toward the head)
   E=00 S=01 W=10 N=11.  Food = (O=0, D0=1).
Addressing: row select R (lane, y=-1) AND column select C (overhead dust, y=3).
Writing: while STB is high every *selected* cell copies the data lanes.
Reading: the selected cell drives the bO/bD0/bD1 bus lanes (west-flowing).

Lane rows (local z, y=-1):  0 STB  2 R  4 dO  6 bO  8 dD0  10 bD0  12 dD1  14 bD1
Data lanes carry the INVERTED value (a tap inverts once, the latch stores the true bit).

Local layout (y=1), a = 4:
  lock source L (2,0) tap(STB) + nSEL repeater -> lock column dust x=2
  stub dust (3,zb-2) -> rep (4,zb-2)E -> F block (5,zb-2) -> LR (5,zb-1)S  locks DR
  K tap (4,zb) -> DR (5,zb)E -> X (6,zb) -> CMP subtract (6,zb+1)S -> J (6,zb+2) -> bus inj
  nSEL column dust x=8 (z 4..13) -> side reps (7,zb+1)W into comparators
  S block (8,2): tap(R) -> powered = NOT(R) OR NOT(C) = nSEL
  column line overhead x=8 y=3; tap: solid (8,2,2), wall torch (9,2,2)E, dust (9,1,2) -> S
"""
from fabric import *

PX, PZ = 16, 16
LANES = {0: 'STB', 2: 'R', 4: 'dO', 6: 'bO', 8: 'dD0', 10: 'bD0', 12: 'dD1', 14: 'bD1'}
BUS = {'bO', 'bD0', 'bD1'}
BITS = {'O': 4, 'D0': 8, 'D1': 12}
COL_X = 8            # overhead column line x (local)
COL_TAP_Z = 2


class T:
    """placement helper with a local origin"""
    def __init__(self, w, f, ox, oz):
        self.w, self.f, self.ox, self.oz = w, f, ox, oz
    def P(self, x, y, z): return (self.ox + x, y, self.oz + z)
    def blk(self, x, z, lab=None, mat='white_concrete', y=1): return self.w.solid(self.P(x, y, z), mat, lab)
    def rep(self, x, z, d, delay=1, lab=None, y=1): return self.w.rep(self.P(x, y, z), d, delay, lab)
    def cmp(self, x, z, d, lab=None, mode='subtract', y=1): return self.w.cmp(self.P(x, y, z), d, lab, mode)
    def dust(self, x, z, lab=None, y=1): return self.w.dust(self.P(x, y, z), lab)
    def wt(self, x, z, fc, lab=None, y=1): return self.w.wtorch(self.P(x, y, z), fc, lab)
    def torch(self, x, z, lab=None, y=1): return self.w.torch(self.P(x, y, z), lab)
    def tap(self, x, z, lab=None): return self.f.tap(self.ox + x, self.oz + z, lab)
    def inj_block(self, x, z, lab=None): return self.f.inj_block(self.ox + x, self.oz + z, lab)
    def dline(self, pts, lab=None, y=1):
        for (x, z) in pts: self.dust(x, z, lab, y)


def build_cell(w, f, ox, oz, tag='', display=None):
    t = T(w, f, ox, oz)
    a = 4
    # ---- select:  S powered <=> not selected ----
    t.tap(8, 2, f'{tag}S')
    w.solid(t.P(COL_X, 2, COL_TAP_Z), 'gray_concrete', f'{tag}Csup')     # column support (powered by column dust)
    t.wt(9, 2, E, f'{tag}nC', y=2)                                           # NOT C
    t.dust(9, 2, f'{tag}nC')                                                 # -> S
    t.rep(8, 3, S, lab=f'{tag}nSEL')
    t.dline(line((8, 4), (8, 13)), f'{tag}nSEL')
    t.rep(8, 1, N, lab=f'{tag}nSELL')
    t.dline(line((8, 0), (4, 0)), f'{tag}nSELL')
    t.rep(3, 0, W, lab=f'{tag}nSELL')
    # ---- lock source: L powered <=> not(STB) or not selected ----
    t.tap(2, 0, f'{tag}L')
    t.dline(line((2, 1), (2, 10)), f'{tag}LK')
    for name, zb in BITS.items():
        lb = f'{tag}{name}'
        t.dust(3, zb - 2, f'{tag}LK')
        t.rep(4, zb - 2, E, lab=f'{lb}.lk')
        t.blk(5, zb - 2, f'{lb}.F')
        t.rep(5, zb - 1, S, lab=f'{lb}.LR')
        t.tap(a, zb, f'{lb}.K')
        t.rep(5, zb, E, lab=f'{lb}.DR')
        t.blk(6, zb, f'{lb}.X')
        t.cmp(6, zb + 1, S, f'{lb}.CMP')
        t.inj_block(6, zb + 2, f'{lb}.J')
        t.rep(7, zb + 1, W, lab=f'{lb}.side')
    return t


def build_lane(w, z, events, bus, xa, xb, maxrun=14):
    """one lane at y=-1 (z fixed) from xa..xb.  events: {x: 'tap'|'inj'|'src'}"""
    kind = {}
    for x in events: kind[x] = 'P'
    step = -1 if bus else 1
    for x in events:
        rx = x - step
        if kind.get(rx) == 'P': raise ValueError(f'lane z={z}: adjacent events at {x}')
        if xa <= rx <= xb: kind[rx] = 'R'
        if bus:
            dx = x + step
            if kind.get(dx) == 'P': raise ValueError(f'lane z={z}: adjacent events at {x}')
            if xa <= dx <= xb: kind[dx] = 'R'
    order = list(range(xa, xb + 1)) if not bus else list(range(xb, xa - 1, -1))
    run = 0
    for i, x in enumerate(order):
        if x in kind:
            run = 0; continue
        run += 1
        nxt = order[i+1] if i+1 < len(order) else None
        if run > maxrun and (nxt is None or kind.get(nxt) != 'P'):
            kind[x] = 'R'; run = 0; continue
        kind[x] = 'D'
    d = W if bus else E
    for x, k in kind.items():
        if k == 'P': w.solid((x, -1, z), 'lime_concrete', 'laneP')
        elif k == 'R': w.rep((x, -1, z), d, 1, 'laneR')
        else: w.dust((x, -1, z), 'lane')
        w.solid((x, -2, z), 'stone')
    return kind


def build_column(w, x, z0, z1, maxrun=14, label='col'):
    """overhead column dust at (x,3,z) flowing +z from z0..z1, glass supports; the cell
    tap supports (solid) are placed by cells.  repeaters inserted to keep strength."""
    run = 0
    for z in range(z0, z1 + 1):
        p2 = (x, 2, z)
        tapsup = w.kind(p2) == 'solid'
        if not tapsup and run >= maxrun and w.kind((x, 2, z + 1)) != 'solid':
            w.glass(p2); w.rep((x, 3, z), S, 1, label + 'R'); run = 0; continue
        if not tapsup: w.glass(p2)
        w.dust((x, 3, z), label)
        run += 1


def build_board(w, nx, ny, x0=0, z0=0, display=None, lane_x0=None, lane_x1=None, col_z0=None):
    f = Fab(w)
    cells = {}
    for r in range(ny):
        for c in range(nx):
            cells[(c, r)] = build_cell(w, f, x0 + c*PX, z0 + r*PZ, tag=f'c{c}r{r}.', display=display)
    xa = x0 - 2 if lane_x0 is None else lane_x0
    xb = x0 + nx*PX - 1 if lane_x1 is None else lane_x1
    for x in range(x0, x0 + nx*PX):
        for z in range(z0, z0 + ny*PZ):
            if (x, z) in f.floor_holes: continue
            p = (x, 0, z)
            if p not in w.b: w.solid(p, 'smooth_stone')
    lanes = {}
    for r in range(ny):
        for lz, name in LANES.items():
            z = z0 + r*PZ + lz
            ev = sorted(x for (x, k) in f.lane_events.get(z, []))
            lanes[(name, r)] = (z, build_lane(w, z, ev, name in BUS, xa, xb))
    cz0 = z0 - 2 if col_z0 is None else col_z0
    for c in range(nx):
        build_column(w, x0 + c*PX + COL_X, cz0, z0 + ny*PZ - 1, label=f'col{c}')
    return f, cells, lanes


# ---------------------------------------------------------------- display
DISP_LATTICE = (2, 6, 10)


def build_display(w, ox, oz, tag=''):
    """lamp pixel above a cell.  O lights a 3x3 grid of lamp diamonds, (O or D0) lights the
    centre diamond only (food).  Lamps at y=8.
    tower: X block (y=1) -> torch y2 -> block y3 -> torch y4 -> block y5 (= bit)
    distribution at y=5: repeater chain through 9 'P' blocks; above each P: torch y6, block
    B y7 with four wall torches (y7) lighting the lamps above them and their neighbours."""
    P = lambda x, y, z: (ox + x, y, oz + z)
    t = tag
    for (x, z) in ((6, 4), (6, 8)):        # X_O and X_D0
        w.torch(P(x, 2, z), f'{t}tw{z}.t2'); w.solid(P(x, 3, z), 'gray_concrete', f'{t}tw{z}.b3')
        w.torch(P(x, 4, z), f'{t}tw{z}.t4'); w.solid(P(x, 5, z), 'gray_concrete', f'{t}tw{z}.b5')
    def rep(x, z, d, lab):
        w.glass(P(x, 4, z)); w.rep(P(x, 5, z), d, 1, f'{t}{lab}')
    L = DISP_LATTICE
    for bx in L:
        for bz in L:
            w.solid(P(bx, 5, bz), 'gray_concrete', f'{t}P{bx}{bz}')
    # O: tower -> P(6,2) -> ring through the 8 outer P blocks
    rep(6, 3, N, 'dO')
    for x in (5, 4, 3): rep(x, 2, W, 'dO')
    for z in (3, 4, 5, 7, 8, 9): rep(2, z, S, 'dO')
    for x in (3, 4, 5, 7, 8, 9): rep(x, 10, E, 'dO')
    for z in (9, 8, 7, 5, 4, 3): rep(10, z, N, 'dO')
    # centre: from P(2,6) (O) and from the D0 tower
    for x in (3, 4, 5): rep(x, 6, E, 'dC')
    rep(6, 7, N, 'dD')
    lit = set()
    for bx in L:
        for bz in L:
            w.torch(P(bx, 6, bz), f'{t}E{bx}{bz}.t')
            w.solid(P(bx, 7, bz), 'black_concrete', f'{t}E{bx}{bz}.B')
            for d in HOR:
                w.wtorch(P(bx + d[0], 7, bz + d[2]), d, f'{t}E{bx}{bz}.w')
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    if abs(dx) + abs(dz) <= 2: lit.add((bx + dx, bz + dz))
    for bx in L:
        for bz in L: lit.discard((bx, bz)); w.solid(P(bx, 8, bz), 'black_concrete', f'{t}hole')
    for (x, z) in sorted(lit):
        w.lamp(P(x, 8, z), f'{t}L')
