"""Gate-array compiler: netlist -> redstone on the lane fabric.

Signals are lanes (y=-1) running along u; gadgets sit at y=1 in columns.
Gadgets (origin g, local u offsets):
  GATE  out = OR / NOR of literals.  input literal on row r: tap K(g,r);
        '+' literal: wall torch (g+1,r) ; '-' literal: repeater (g+1,r).
        collector dust column u=g+2 ; per output row: rep (g+3,r) ->
        OR: J(g+4,r) injection   NOR: block (g+4,r) + wall torch (g+5,r) injection
  DLATCH  data tap K(g,rd) -> DR(g+1,rd) -> X(g+2,rd)  [X = NOT data]
        enable tap K(g+1,re) + repeater column at u=g+1 locking DR from the side
        X -> rep (g+3,rd) -> column u=g+4 -> rep (g+5,ro) -> J(g+6) / block+torch(g+6,g+7)
        stores NOT(data): output OR gives NOT(d), NOR gives d.  en high = transparent.
  DRUM  a lane made only of repeaters whose delays are chosen so that each tap sees
        the pulse at a requested time (redstone ticks after injection).
Columns flow one way: every gadget's output rows are all below (down) or all above
(up) its input rows.  Row assignment is automatic (interval colouring) unless fixed.
"""
import math
from collections import defaultdict
from sim import *
import art


class Net:
    def __init__(self, name):
        self.name = name; self.producer = None; self.taps = []   # (u, gadget)
        self.row = None; self.wrow = None; self.fixed = None; self.wfixed = None
        self.out_to = None          # east output port: extend lane to this u
        self.src_u = None           # input port: lane starts here
        self.drum = False; self.times = {}   # tap u -> time
        self.lower = -10**9; self.upper = 10**9


class Gadget:
    def __init__(self, kind, out, ins, nor=False, en=None, label=None):
        self.kind, self.out, self.ins, self.nor, self.en = kind, out, ins, nor, en
        self.g = None; self.label = label or out
        self.dir = None


class GateArray:
    def __init__(self, u0=0, label='ga'):
        self.u0 = u0; self.nets = {}; self.gads = []; self.label = label
        self.gap = 1; self.spacers = {}

    def net(self, n):
        if n not in self.nets: self.nets[n] = Net(n)
        return self.nets[n]

    # ---------------- netlist API ----------------
    def input(self, name, row, u=None):
        n = self.net(name); n.fixed = row; n.src_u = self.u0 if u is None else u; n.producer = 'IN'
    def output(self, name, row=None, to_u=None, wrow=None):
        n = self.net(name); n.out_to = to_u
        if row is not None: n.fixed = row
        if wrow is not None: n.wfixed = wrow
    def drum(self, name):
        self.net(name).drum = True
    def gate(self, out, ins, nor=False, label=None):
        """ins: list of (net, '+'|'-') or (net, '+', time) for drum taps"""
        gd = Gadget('gate', out, ins, nor, label=label); self.gads.append(gd)
        assert self.net(out).producer is None, f'net {out} has two producers'
        self.net(out).producer = gd
        return out
    def dlatch(self, out, d, en, nor=True, label=None):
        """d: (net, '+'); en: (net, '+') or drum (net,'+',time). out = d (nor=True) when latched"""
        gd = Gadget('dlatch', out, [d], nor, en=en, label=label); self.gads.append(gd)
        assert self.net(out).producer is None, f'net {out} has two producers'
        self.net(out).producer = gd
        return out
    def space(self, n):
        """force n empty columns before the next gadget"""
        self.spacers[len(self.gads)] = self.spacers.get(len(self.gads), 0) + n
    def rs(self, q, set_, reset, nq=None):
        """RS latch from two NOR gates.  set_/reset: lists of literals.  returns q"""
        nq = nq or ('n' + q)
        self.gate(nq, list(set_) + [(q, '+')], nor=True, label=nq)
        self.gate(q, list(reset) + [(nq, '+')], nor=True, label=q)
        return q

    # ---------------- geometry of gadgets ----------------
    @staticmethod
    def width(gd):
        if gd.kind == 'gate': return 6 if gd.nor else 5
        return 8 if gd.nor else 7
    @staticmethod
    def out_u(gd):
        if gd.kind == 'gate': return gd.g + (5 if gd.nor else 4)
        return gd.g + (7 if gd.nor else 6)
    def in_taps(self, gd):
        """[(net, u, pol, time)]"""
        out = []
        if gd.kind == 'gate':
            for lit in gd.ins:
                out.append((lit[0], gd.g, lit[1], lit[2] if len(lit) > 2 else None))
        else:
            d = gd.ins[0]
            out.append((d[0], gd.g, d[1], d[2] if len(d) > 2 else None))
            e = gd.en
            out.append((e[0], gd.g + 1, e[1], e[2] if len(e) > 2 else None))
        return out

    # ---------------- placement ----------------
    def place(self):
        cur = self.u0 + 2
        last_drum = {}       # drum net -> (u, time)
        for i, gd in enumerate(self.gads):
            cur += self.spacers.get(i, 0)
            gd.g = cur
            dts = [(n, u - gd.g, t) for (n, u, pol, t) in self.in_taps(gd) if t is not None]
            for (n, off, t) in dts:
                net = self.nets[n]
                if n in last_drum: lu, lt = last_drum[n]
                else:
                    if not (isinstance(net.producer, Gadget) and net.producer.g is not None):
                        raise ValueError(f'drum {n} producer must be placed before its taps')
                    lu, lt = self.out_u(net.producer), 0
                dt = t - lt
                if dt <= 0: raise ValueError(f'drum {n}: time {t} not after {lt} at {gd.label}')
                umin = lu + 1 + math.ceil(dt / 4)
                gd.g = max(gd.g, umin - off)
            for (n, off, t) in dts:
                lu, lt = last_drum.get(n, (self.out_u(self.nets[n].producer), 0))
                u = gd.g + off
                if u - lu - 1 > t - lt:
                    raise ValueError(f'drum {n}: tap at {gd.label} too far for dt={t-lt} (cells {u-lu-1})')
                last_drum[n] = (u, t)
            cur = gd.g + self.width(gd) + 1 + self.gap
        self.u1 = cur + 2
        # taps
        for gd in self.gads:
            for (n, u, pol, t) in self.in_taps(gd):
                net = self.net(n)
                net.taps.append((u, gd, pol))
                if t is not None:
                    if not net.drum: raise ValueError(f'time on non-drum net {n}')
                    net.times[u] = t
        for n, net in self.nets.items():
            if net.producer is None: raise ValueError(f'net {n} has no producer')

    # ---------------- segments ----------------
    def segments(self, net):
        """(east_span or None, west_span or None) with producer injection u"""
        pu = net.src_u if net.producer == 'IN' else self.out_u(net.producer)
        east = [u for (u, g, p) in net.taps if u > pu]
        west = [u for (u, g, p) in net.taps if u < pu]
        e = None; wsp = None
        eend = max(east) if east else None
        if net.out_to is not None: eend = max(eend or pu, net.out_to)
        if eend is not None: e = (pu, eend)
        if west: wsp = (min(west), pu)
        if net.producer == 'IN' and west: raise ValueError(f'input {net.name} tapped west of source')
        return pu, e, wsp

    # ---------------- rows ----------------
    def assign_rows(self, reserved=()):
        occ = defaultdict(list)      # row -> [(a,b)]
        def free(r, a, b):
            for (x, y) in occ[r]:
                if not (b + 1 < x or a - 1 > y): return False
            return True
        def take(r, a, b): occ[r].append((a, b))
        for r, a, b in reserved: take(r, a, b)
        # fixed rows first
        for net in self.nets.values():
            pu, e, wsp = self.segments(net)
            net._pu, net._e, net._w = pu, e, wsp
            if net.fixed is not None and e:
                if not free(net.fixed, *e): raise ValueError(f'fixed row clash {net.name}')
                take(net.fixed, *e); net.row = net.fixed
            if net.wfixed is not None and wsp:
                if not free(net.wfixed, *wsp): raise ValueError(f'fixed row clash {net.name}')
                take(net.wfixed, *wsp); net.wrow = net.wfixed
            if net.fixed is not None and not e and wsp and net.wfixed is None:
                if not free(net.fixed, *wsp): raise ValueError(f'fixed row clash {net.name}')
                take(net.fixed, *wsp); net.wrow = net.fixed
        def rows_of(n, u):
            net = self.nets[n]
            return net.row if u > net._pu else net.wrow
        for gd in self.gads:
            net = self.nets[gd.out]
            inrows = []; pending = []
            for (n, u, pol, t) in self.in_taps(gd):
                r = rows_of(n, u)
                (inrows if r is not None else pending).append(r if r is not None else n)
            # data row for dlatch output column
            if gd.kind == 'dlatch':
                rd = rows_of(gd.ins[0][0], gd.g)
                ref_lo = ref_hi = rd
                if rd is None: raise ValueError(f'dlatch {gd.label}: data row unknown (feedback)')
            else:
                ref_lo = min(inrows) if inrows else None; ref_hi = max(inrows) if inrows else None
            need = []
            if net._e and net.row is None: need.append(('e', net._e))
            if net._w and net.wrow is None: need.append(('w', net._w))
            fixed_rows = [r for r in (net.row if net._e else None, net.wrow if net._w else None) if r is not None]
            # direction
            if pending or (fixed_rows and ref_lo is not None and all(r < ref_lo for r in fixed_rows)):
                gd.dir = -1
            else:
                gd.dir = +1
            if fixed_rows and ref_lo is not None:
                if gd.dir > 0 and not all(r > ref_hi for r in fixed_rows):
                    if all(r < ref_lo for r in fixed_rows): gd.dir = -1
                    else: raise ValueError(f'{gd.label}: fixed output rows straddle inputs')
            for kind, (a, b) in need:
                lo = max(net.lower, (ref_hi if gd.dir > 0 else -10**9))
                hi = min(net.upper, (ref_lo if gd.dir < 0 else 10**9))
                if gd.dir > 0:
                    r = (lo + 2) if lo > -10**8 else 0
                    r += r % 2
                    if fixed_rows: r = max(r, max(fixed_rows) + 2) if False else r
                    while not free(r, a, b) or r <= net.lower: r += 2
                else:
                    r = (hi - 2) if hi < 10**8 else 0
                    r -= r % 2
                    while not free(r, a, b) or r >= net.upper: r -= 2
                take(r, a, b)
                if kind == 'e': net.row = r
                else: net.wrow = r
            outr = [r for r in (net.row if net._e else None, net.wrow if net._w else None) if r is not None]
            for n in pending:
                other = self.nets[n]
                other.lower = max(other.lower, max(outr)) if gd.dir < 0 else other.lower
        # inputs whose rows are still unknown get checked
        for gd in self.gads:
            for (n, u, pol, t) in self.in_taps(gd):
                if rows_of(n, u) is None: raise ValueError(f'unassigned row {n}')
        self.occ = occ

    # ---------------- build ----------------
    def build(self, w, fr, v_floor=None):
        L = lambda u, v, y=1: fr.P(u, y, v)
        D = fr.D
        RT, DN, UPd = (1, 0, 0), (0, 0, 1), (0, 0, -1)
        events = defaultdict(list)       # row -> [(u, kind)]
        def rows_of(n, u):
            net = self.nets[n]
            return net.row if u > net._pu else net.wrow
        def tap(u, v, lab):
            events[v].append((u, 'tap', lab))
            w.torch(L(u, v, 0), 'tap:' + lab); w.solid(L(u, v), 'lime_concrete', lab)
        def inj_block(u, v, lab):
            events[v].append((u, 'inj', lab))
            w.dust(L(u, v, 0), 'inj:' + lab); w.solid(L(u, v), 'white_concrete', lab)
        def inj_torch(u, v, lab):
            events[v].append((u, 'inj', lab))
            w.dust(L(u, v, 0), 'inj:' + lab); w.wtorch(L(u, v), D(RT), lab)
        def column(u, rows_in, rows_out, d, lab, start=None):
            """dust column at u from the input side to the outputs, repeaters toward d"""
            allr = list(rows_in) + list(rows_out)
            if d > 0: top, bot = min(allr), max(rows_out)
            else: top, bot = max(allr), min(rows_out)
            io = set(allr)
            v = top; run = 0
            vs = list(range(top, bot + d, d))
            for i, v in enumerate(vs):
                if v not in io and run >= 12 and i + 1 < len(vs):
                    w.rep(L(u, v), D((0, 0, d)), 1, lab + '.cR'); run = 0
                else:
                    w.dust(L(u, v), lab + '.col'); run += 1
        for gd in self.gads:
            g = gd.g; lab = f'{self.label}.{gd.label}'
            net = self.nets[gd.out]
            outr = [r for r in ((net.row if net._e else None), (net.wrow if net._w else None)) if r is not None]
            if gd.kind == 'gate':
                inr = []
                for (n, u, pol, t) in self.in_taps(gd):
                    r = rows_of(n, u); inr.append(r)
                    tap(g, r, f'{lab}.K.{n}')
                    if pol == '+': w.wtorch(L(g + 1, r), D(RT), f'{lab}.T.{n}')
                    else: w.rep(L(g + 1, r), D(RT), 1, f'{lab}.R.{n}')
                column(g + 2, inr, outr, gd.dir, lab)
                for r in outr:
                    w.rep(L(g + 3, r), D(RT), 1, f'{lab}.o')
                    if gd.nor:
                        w.solid(L(g + 4, r), 'white_concrete', f'{lab}.Q'); inj_torch(g + 5, r, f'{lab}.out')
                    else:
                        inj_block(g + 4, r, f'{lab}.out')
            else:
                dn = gd.ins[0][0]; rd = rows_of(dn, g)
                en = gd.en[0]; re_ = rows_of(en, g + 1)
                assert gd.ins[0][1] == '+' and gd.en[1] == '+'
                tap(g, rd, f'{lab}.Kd')
                w.rep(L(g + 1, rd), D(RT), 1, f'{lab}.DR')
                w.solid(L(g + 2, rd), 'white_concrete', f'{lab}.X')
                tap(g + 1, re_, f'{lab}.Ke')
                s = 1 if rd > re_ else -1
                for v in range(re_ + s, rd, s):
                    w.rep(L(g + 1, v), D((0, 0, s)), 1, f'{lab}.LR')
                w.rep(L(g + 3, rd), D(RT), 1, f'{lab}.xo')
                if any((r - rd) * gd.dir <= 0 for r in outr):
                    gd.dir = 1 if all(r > rd for r in outr) else -1
                    if not (all(r > rd for r in outr) or all(r < rd for r in outr)):
                        raise ValueError(f'{gd.label}: outputs straddle data row')
                column(g + 4, [rd], outr, gd.dir, lab)
                for r in outr:
                    w.rep(L(g + 5, r), D(RT), 1, f'{lab}.o')
                    if gd.nor:
                        w.solid(L(g + 6, r), 'white_concrete', f'{lab}.Q'); inj_torch(g + 7, r, f'{lab}.out')
                    else:
                        inj_block(g + 6, r, f'{lab}.out')
        # ---- lanes ----
        self.lanes_built = {}
        for n, net in self.nets.items():
            for span, row, dirn in ((net._e, net.row, +1), (net._w, net.wrow, -1)):
                if span is None: continue
                a, b = span
                evs = [(u, k) for (u, k, lb) in events[row] if a <= u <= b]
                if net.drum and dirn > 0:
                    self._build_drum(w, fr, net, row, a, b, evs)
                else:
                    art.build_lane(w, fr, row, evs, dirn, a, b, segments=[(a, b)], label=f'{self.label}:{n}')
                self.lanes_built[(n, dirn)] = (row, a, b)
        # ---- floor ----
        holes = set()
        for v, evs in events.items():
            for (u, k, lb) in evs:
                p = L(u, v, 0); holes.add((p[0], p[2]))
        rows = [r for net in self.nets.values() for r in (net.row, net.wrow) if r is not None]
        self.vmin, self.vmax = min(rows) - 2, max(rows) + 2
        art.floor(w, fr, self.u0, self.u1, self.vmin, self.vmax, holes)
        self.holes = holes

    def _build_drum(self, w, fr, net, row, a, b, evs):
        """all-repeater lane with delays meeting net.times (relative to injection at a)"""
        evu = {u for u, k in evs}
        d = fr.D((1, 0, 0))
        targets = sorted(net.times.items())
        t_at = {a: 0}
        prev_u, prev_t = a, 0
        delays = {}
        for (u, t) in targets:
            cells = [x for x in range(prev_u + 1, u) if x not in evu]
            n = len(cells); dt = t - prev_t
            if not (n <= dt <= 4 * n):
                raise ValueError(f'drum {net.name}: cannot make dt={dt} with {n} repeaters before u={u}')
            base, extra = divmod(dt, n)
            for i, x in enumerate(cells):
                delays[x] = base + (1 if i < extra else 0)
            prev_u, prev_t = u, t
        for x in range(a, b + 1):
            p = fr.P(x, -1, row)
            if x in evu: w.solid(p, 'lime_concrete', f'{self.label}:{net.name}P')
            else: w.rep(p, d, max(1, min(4, delays.get(x, 1))), f'{self.label}:{net.name}R')
            w.solid(fr.P(x, -2, row), 'stone')

    def compile(self, w, fr, reserved=()):
        self.place(); self.assign_rows(reserved); self.build(w, fr)
        return self
