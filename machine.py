"""Whole-machine geometry: board + coordinate units + select wires + trunks.

World axes: x east, z south.  Board cell (c,r) at x=16c, z=16r.
North of the board, register rows (all lanes run along x, fed from the west):
    SY TY HY ALLY  |turn band|  SX TX HX ALLX   board
X rows drive the overhead column lines (x = 16c+8).  Y rows drive overhead lines
(x = 16k+12) that turn west in the turn band, run south along x = XW+3k and drop
into row k's R lane (descender).  SY has N+1 stages; the extra (dummy) stage's wire
feeds the bO bus so that the extra scan row always reads "occupied".
Row-lane trunks (y=-5) run along z west of the board; branches rise to y=-1.
"""
from sim import *
import art, unit, ram
from fabric import Fab, line

XU = -8                  # x where every unit lane starts (controller side)
XW = -45                 # x of the first west vertical of the Y wires
TRUNK_X = {'STB': -48, 'dO': -43, 'dD0': -38, 'dD1': -33, 'bO': -28, 'bD0': -23, 'bD1': -18}
CTRL_TRUNKS = ('STB', 'dO', 'dD0', 'dD1')
BUS_TRUNKS = ('bO', 'bD0', 'bD1')
DUMMY_Z = -2


class Plant:
    def __init__(self, N, display=False, under=True):
        self.N = N; self.display = display
        self.under = under          # controller below: trunk tops are fed / read from underneath
        self.y0 = N // 2 - 1
        self.ALLX_z = -4
        self.oHX = -20; self.oTX = -38; self.oSX = -56
        self.zT0 = -60 - 2 * max(N, 10) - 2
        self.ALLY_z = self.zT0 - 4
        self.oHY = self.ALLY_z - 16; self.oTY = self.oHY - 18; self.oSY = self.oTY - 18
        self.ztop = self.oSY - 4
        self.lanes = {}          # (row, lane) -> (z, xstart)  inputs from controller
        self.outs = {}           # name -> (z, x) signals coming back to the controller

    # ---------------------------------------------------------------
    def trunk_rows(self):
        """rows (z) in the turn band where trunks meet the controller"""
        z = self.zT0 + 2
        return {'STB': z, 'dO': z + 2, 'dD0': z + 4, 'dD1': z + 6, 'bO': z + 8, 'bD0': z + 10, 'bD1': z + 12}

    def build(self, w):
        N = self.N
        TR = self.trunk_rows()
        # ---------- board ----------
        f = Fab(w)
        for r in range(N):
            for c in range(N):
                ram.build_cell(w, f, 16 * c, 16 * r, tag=f'c{c}r{r}.')
                if self.display: ram.build_display(w, 16 * c, 16 * r, tag=f'c{c}r{r}.')
        for x in range(0, 16 * N):
            for z in range(0, 16 * N):
                if (x, z) in f.floor_holes: continue
                if (x, 0, z) not in w.b: w.solid((x, 0, z), 'smooth_stone')
        for r in range(N):
            for lz, name in ram.LANES.items():
                z = 16 * r + lz
                ev = sorted(x for (x, k) in f.lane_events.get(z, []))
                if name == 'R':
                    xa = XW + 3 * r + 3
                    evs = {x: 'tap' for x in ev}; evs[xa] = 'inj'
                    self._lane_events(w, z, evs, +1, xa, 16 * N - 1)
                else:
                    ram.build_lane(w, z, ev, name in ram.BUS, -2, 16 * N - 1)
        # ---------- unit rows ----------
        rows = [('SY', self.oSY, 'ring', N + 1, self.y0, 3), ('TY', self.oTY, 'bidir', N, self.y0, 3),
                ('HY', self.oHY, 'bidir', N, self.y0, 3),
                ('SX', self.oSX, 'ring', N, 1, -1), ('TX', self.oTX, 'bidir', N, 0, -1),
                ('HX', self.oHX, 'bidir', N, 2, -1)]
        for name, oz, kind, n, const, ox in rows:
            fr = art.Frame(ox, oz)
            built, h = unit.register_row(w, fr, n, name, const_k=const, kind=kind,
                                         u0=XU - ox, u1=n * unit.PITCH + 3, anyout=(name[0] == 'H'))
            for lane in built:
                v = unit.ROWS[lane]
                if lane in ('Elink', 'Wlink'): continue
                if lane == 'ANY': self.outs['ANY' + name[1]] = (oz + v, XU); continue
                self.lanes[(name, lane)] = (oz + v, XU)
            art.floor(w, fr, XU - ox, n * unit.PITCH + 3, -3, 15, h)
        for name, zz, ox in (('ALLY', self.ALLY_z, 3), ('ALLX', self.ALLX_z, -1)):
            fr = art.Frame(ox, zz)
            lanes = art.Lanes()
            for k in range(N):
                unit.all_stage(w, fr.sub(k * unit.PITCH, 0), lanes, k, name)
            evs = []
            for (u, kd, lab) in lanes.ev[0]:
                k = int(lab[len(name):].split('.')[0]); evs.append((k * unit.PITCH + u, kd))
            art.build_lane(w, fr, 0, evs, +1, XU - ox, N * unit.PITCH + 3, label=name)
            self.lanes[(name, 'nALL')] = (zz, XU)
            h = set()
            for (u, kd) in evs:
                p = fr.P(u, 0, 0); h.add((p[0], p[2]))
            art.floor(w, fr, XU - ox, N * unit.PITCH + 3, -1, 1, h)
        # ---------- X column lines ----------
        for c in range(N):
            x = 16 * c + 8
            joins = [(x, z) for z in (self.oSX + 13, self.oTX + 13, self.oHX + 13, self.ALLX_z)]
            self._line(w, [(x, self.oSX + 13), (x, 16 * N - 1)], joins, f'colX{c}')
        # ---------- Y wires ----------
        for k in range(N + 1):
            x = 16 * k + 12
            zk = self.zT0 + 2 * k
            xv = XW + 3 * k if k < N else -9
            jz = [self.oSY + 13] + ([self.oTY + 13, self.oHY + 13, self.ALLY_z] if k < N else [])
            joins = [(x, z) for z in jz]
            zend = 16 * k + 2 if k < N else DUMMY_Z
            self._line(w, [(x, self.oSY + 13), (x, zk), (xv, zk), (xv, zend)], joins, f'Y{k}',
                       end_solid=True)
            self._descender(w, xv, zend, +1 if k < N else -1)
        # dummy lane: west to the bO trunk at y=-1 then junction
        xa = -9 - 3
        xt = TRUNK_X['bO']
        self._lane_events(w, DUMMY_Z, {xa: 'inj'}, -1, xt + 8, xa)
        self._bus_junction(w, xt, DUMMY_Z, xt + 8)
        # ---------- trunks ----------
        lanez = {v: k for k, v in ram.LANES.items()}
        for name in CTRL_TRUNKS:
            xt = TRUNK_X[name]
            zs = [16 * r + lanez[name] for r in range(N)]
            self._trunk(w, xt, TR[name], zs[-1], +1, branch_z=zs)
            for z in zs: self._ctrl_branch(w, xt, z)
            if self.under:
                self.lanes[('TRUNK', name)] = (TR[name], xt - 1)
            else:
                self._ctrl_top(w, xt, TR[name])
                self.lanes[('TRUNK', name)] = (TR[name], xt - 5)
        for name in BUS_TRUNKS:
            xt = TRUNK_X[name]
            zs = [16 * r + lanez[name] for r in range(N)]
            self._trunk(w, xt, TR[name], zs[-1], -1, branch_z=zs + ([DUMMY_Z] if name == 'bO' else []))
            for z in zs: self._bus_branch(w, xt, z)
            if self.under:
                self.outs[name] = (TR[name], xt)
            else:
                self._bus_top(w, xt, TR[name])
                self.outs[name] = (TR[name], xt - 5)
        return self

    # ---------------------------------------------------------------
    def _lane_events(self, w, z, events, d, xa, xb):
        evs = [(x, k) for x, k in events.items()]
        return art.build_lane(w, art.Frame(), z, evs, d, xa, xb, segments=[(xa, xb)], label=f'L{z}')

    def _line(self, w, pts, joins, label, end_solid=False, maxrun=13):
        """overhead dust (y=3, glass y=2) along a polyline; repeaters keep strength.
        existing solid supports at y=2 (cell taps) are kept."""
        path = []
        for i in range(len(pts) - 1):
            seg = line(pts[i], pts[i + 1])
            if path: seg = seg[1:]
            path += seg
        joins = set(joins)
        run = 99
        n = len(path)
        for i, (x, z) in enumerate(path):
            p2, p3 = (x, 2, z), (x, 3, z)
            last = i == n - 1
            sup = w.kind(p2) == 'solid'
            nxt = path[i + 1] if not last else None
            prv = path[i - 1] if i > 0 else None
            straight = prv is not None and nxt is not None and (prv[0] == nxt[0] or prv[1] == nxt[1])
            if not sup:
                if last and end_solid: w.solid(p2, 'gray_concrete', label + 'end')
                else: w.glass(p2)
            if (x, z) in joins: run = 0
            can_rep = straight and not sup and (x, z) not in joins
            want = run >= maxrun or (prv is not None and prv in joins)
            if want and can_rep:
                w.rep(p3, (nxt[0] - x, 0, nxt[1] - z), 1, label + 'R'); run = 0
            else:
                w.dust(p3, label); run += 1
            if run > 14: raise ValueError(f'line {label}: no repeater possible near {(x, z)}')

    def _descender(self, w, x, z, d):
        """overhead line ends on a solid at (x,2,z): NOT -> NOT -> lane source at y=-1"""
        D = (d, 0, 0)
        w.wtorch((x + d, 2, z), D, f'desc{z}.t1')
        w.dust((x + d, 1, z), f'desc{z}.n')
        w.solid((x + d, 0, z), 'stone'); w.solid((x + 2 * d, 0, z), 'stone')
        w.solid((x + 2 * d, 1, z), 'white_concrete', f'desc{z}.Q')
        w.wtorch((x + 3 * d, 1, z), D, f'desc{z}.t2')
        w.dust((x + 3 * d, 0, z), f'inj:desc{z}')

    def _trunk(self, w, x, z0, z1, d, branch_z=(), maxrun=13):
        """dust trunk at (x,-5,z) for z0..z1; d=+1 flows south (fed at z0), -1 flows north
        (ends at z0).  repeaters placed as late as possible (never next to a branch)."""
        bz = set(branch_z)
        zs = list(range(z0, z1 + 1)) if d > 0 else list(range(z1, z0 - 1, -1))
        allowed = [0 < i < len(zs) - 2 and z not in bz and (z + 1) not in bz and (z - 1) not in bz
                   for i, z in enumerate(zs)]
        reps = set(); last = 0 if d > 0 else -99
        i = 0
        # first repeater soon after the feed (feed strength unknown)
        if d > 0:
            for j in range(2, len(zs)):
                if allowed[j]: reps.add(j); last = j; break
        else:
            last = 0
        while True:
            # furthest allowed position within maxrun of last
            cand = [j for j in range(last + 1, min(len(zs), last + maxrun + 1)) if allowed[j]]
            if last + maxrun >= len(zs) - 1 and d > 0: break
            if not cand:
                if last + maxrun >= len(zs): break
                raise ValueError(f'trunk {x}: no repeater possible after z={zs[last]}')
            j = cand[-1]; reps.add(j); last = j
            if last + maxrun >= len(zs) - 1: 
                if d < 0:
                    # make sure a repeater sits close to the top (end of a north trunk)
                    near = [k for k in range(len(zs) - 4, len(zs) - 1) if allowed[k] and k > last]
                    if near: reps.add(near[0])
                break
        for i, z in enumerate(zs):
            p = (x, -5, z)
            w.solid((x, -6, z), 'stone')
            if i in reps: w.rep(p, (0, 0, d), 1, f'trunk{x}R')
            else: w.dust(p, f'trunk{x}')

    def _ctrl_top(self, w, xt, z):
        """controller lane (y=-1) ends with a repeater at xt-5 -> stairs down to the trunk top"""
        lab = f'tt{xt}'
        for i, y in enumerate((-1, -2, -3, -4)):
            x = xt - 4 + i
            w.solid((x, y - 1, z), 'stone'); w.dust((x, y, z), lab)

    def _bus_top(self, w, xt, z):
        """trunk top (xt,-5,z) -> stairs up going west -> controller input lane at xt-5"""
        lab = f'bt{xt}'
        for i, y in enumerate((-4, -3, -2, -1)):
            x = xt - 1 - i
            w.solid((x, y - 1, z), 'stone'); w.dust((x, y, z), lab)

    def _ctrl_branch(self, w, xt, z):
        """trunk (xt,-5,z) -> rep -> stair up to y=-3 -> east -> stair up to y=-1 at x=-3"""
        lab = f'br{xt}.{z}'
        w.rep((xt + 1, -5, z), E, 1, lab); w.solid((xt + 1, -6, z), 'stone')
        w.dust((xt + 2, -5, z), lab); w.solid((xt + 2, -6, z), 'stone')
        w.solid((xt + 3, -5, z), 'stone'); w.dust((xt + 3, -4, z), lab)
        w.solid((xt + 4, -4, z), 'stone'); w.dust((xt + 4, -3, z), lab)
        run = 1
        for x in range(xt + 5, -5):
            w.solid((x, -4, z), 'stone')
            if run >= 12: w.rep((x, -3, z), E, 1, lab + 'R'); run = 0
            else: w.dust((x, -3, z), lab); run += 1
        w.solid((-5, -3, z), 'stone'); w.dust((-5, -2, z), lab)
        w.solid((-4, -2, z), 'stone'); w.dust((-4, -1, z), lab)
        w.solid((-3, -2, z), 'stone'); w.rep((-3, -1, z), E, 1, lab + 'R')

    def _bus_branch(self, w, xt, z):
        """board bus lane ends at x=-2 (flowing west): stairs down to y=-3, west, into trunk"""
        lab = f'bb{xt}.{z}'
        w.solid((-3, -2, z), 'stone'); w.dust((-3, -1, z), lab)
        w.solid((-4, -3, z), 'stone'); w.dust((-4, -2, z), lab)
        w.solid((-5, -4, z), 'stone'); w.dust((-5, -3, z), lab)
        run = 12
        for x in range(-6, xt + 4, -1):
            w.solid((x, -4, z), 'stone')
            if run >= 12: w.rep((x, -3, z), W, 1, lab + 'R'); run = 0
            else: w.dust((x, -3, z), lab); run += 1
        self._bus_junction(w, xt, z, None)

    def _bus_junction(self, w, xt, z, lane_end_x):
        """from y=-3 (or from a y=-1 lane whose west end is lane_end_x) down into trunk xt"""
        lab = f'bj{xt}.{z}'
        if lane_end_x is not None:
            e = lane_end_x
            w.solid((e - 1, -2, z), 'stone'); w.dust((e - 1, -1, z), lab)
            w.solid((e - 2, -3, z), 'stone'); w.dust((e - 2, -2, z), lab)
            w.solid((e - 3, -4, z), 'stone'); w.dust((e - 3, -3, z), lab)
            for x in range(e - 4, xt + 4, -1):
                w.solid((x, -4, z), 'stone'); w.dust((x, -3, z), lab)
        w.solid((xt + 4, -4, z), 'stone'); w.dust((xt + 4, -3, z), lab)
        w.solid((xt + 3, -5, z), 'stone'); w.dust((xt + 3, -4, z), lab)
        w.solid((xt + 2, -6, z), 'stone'); w.dust((xt + 2, -5, z), lab)
        w.solid((xt + 1, -6, z), 'stone'); w.rep((xt + 1, -5, z), W, 1, lab + 'R')
