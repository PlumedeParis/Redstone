"""Gate-array compiler: netlist -> redstone on the lane fabric.

Signals are lanes (y=-1) running along u; gadgets sit at y=1 in columns.
GATE (origin g):  out = OR / NOR of literals
   input literal on row r: tap K(g,r);  '+' literal: wall torch (g+1,r);  '-' literal: repeater (g+1,r)
   column A (u=g+2): collects all inputs into the collector row rc (repeaters point toward rc)
   rep (g+3,rc) -> column B (u=g+4): distributes from rc to every output row (both directions)
   per output row: rep (g+5,r) -> OR: J(g+6,r) injection | NOR: block (g+6,r) + wall torch (g+7,r) injection
DLATCH (origin g): data tap K(g,rd) -> DR (g+1,rd) -> X (g+2,rd)   [X = NOT data]
   enable tap K(g+1,re); repeater column at u=g+1 from re to the side of DR (lock)
   X -> rep (g+3,rd) -> column B (u=g+4) -> outputs as above.   transparent while en high.
   output NOR -> data, OR -> NOT data.
DRUM: a lane whose repeater delays put the pulse at each tap at a requested time.
Rows are assigned automatically (interval colouring) unless fixed.
"""
import math
from collections import defaultdict
from sim import *
import art

MAXRUN = 12


class Net:
    def __init__(self, name):
        self.name = name; self.producer = None; self.taps = []
        self.row = None; self.wrow = None; self.fixed = None; self.wfixed = None
        self.extra = []            # extra fixed east rows (fan-out copies)
        self.out_to = None         # east port: extend the east segment to this u
        self.src_u = None; self.src_dir = +1   # inputs
        self.drum = False; self.times = {}
        self.end_rep = False


class Gadget:
    def __init__(self, kind, out, ins, nor=False, en=None, label=None):
        self.kind, self.out, self.ins, self.nor, self.en = kind, out, ins, nor, en
        self.g = None; self.label = label or out


class GateArray:
    DRUM_SLACK = 48

    def __init__(self, u0=0, label='ga'):
        self.u0 = u0; self.nets = {}; self.gads = []; self.label = label
        self.gap = 1; self.spacers = {}

    def net(self, n):
        if n not in self.nets: self.nets[n] = Net(n)
        return self.nets[n]

    # ---------------- netlist API ----------------
    def input(self, name, row, u=None, d=+1):
        n = self.net(name); n.fixed = row; n.producer = 'IN'; n.src_dir = d
        n.src_u = (self.u0 if u is None else u)
    def output(self, name, row=None, to_u=None, extra=(), end_rep=True):
        n = self.net(name); n.out_to = to_u; n.end_rep = end_rep
        if row is not None: n.fixed = row
        n.extra = list(extra)
    def drum(self, name): self.net(name).drum = True
    def gate(self, out, ins, nor=False, label=None, also=()):
        """also: extra output nets driven by the same gadget (e.g. drum copies)"""
        gd = Gadget('gate', out, ins, nor, label=label); self.gads.append(gd)
        gd.also = list(also)
        for o in [out] + gd.also:
            assert self.net(o).producer is None, f'net {o} has two producers'
            self.net(o).producer = gd
        return out
    def dlatch(self, out, d, en, nor=True, label=None):
        gd = Gadget('dlatch', out, [d], nor, en=en, label=label); self.gads.append(gd)
        assert self.net(out).producer is None, f'net {out} has two producers'
        self.net(out).producer = gd
        return out
    def space(self, n): self.spacers[len(self.gads)] = self.spacers.get(len(self.gads), 0) + n
    def rs(self, q, set_, reset, nq=None):
        nq = nq or ('n' + q)
        self.rslist = getattr(self, 'rslist', []) + [q]
        self.gate(nq, list(set_) + [(q, '+')], nor=True, label=nq)
        self.gate(q, list(reset) + [(nq, '+')], nor=True, label=q)
        return q
    def delay(self, out, src, t):
        """out = src delayed by t redstone ticks (drum net with one tap)"""
        d = out + '_dl'
        self.drum(d)
        self.gate(d, [(src, '+')])
        self.gate(out, [(d, '+', t)])
        return out

    # ---------------- geometry ----------------
    @staticmethod
    def width(gd): return 8 if gd.nor else 7
    @staticmethod
    def out_u(gd): return gd.g + (7 if gd.nor else 6)
    def in_taps(self, gd):
        out = []
        if gd.kind == 'gate':
            for lit in gd.ins:
                out.append((lit[0], gd.g, lit[1], lit[2] if len(lit) > 2 else None))
        else:
            d, e = gd.ins[0], gd.en
            out.append((d[0], gd.g, d[1], d[2] if len(d) > 2 else None))
            out.append((e[0], gd.g + 1, e[1], e[2] if len(e) > 2 else None))
        return out

    # ---------------- placement ----------------
    def place(self):
        cur = self.u0 + 2
        last_drum = {}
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
                    lu, lt = self.out_u(net.producer), -self.DRUM_SLACK
                dt = t - lt
                if dt <= 0: raise ValueError(f'drum {n}: time {t} not after {lt} at {gd.label}')
                umin = lu + 1 + math.ceil(dt / 4)
                gd.g = max(gd.g, umin - off)
            for (n, off, t) in dts:
                last_drum[n] = (gd.g + off, t)
            cur = gd.g + self.width(gd) + 1 + self.gap
        self.u1 = cur + 2
        for gd in self.gads:
            for (n, u, pol, t) in self.in_taps(gd):
                net = self.net(n)
                net.taps.append((u, gd, pol))
                if t is not None:
                    if not net.drum: raise ValueError(f'time on non-drum net {n}')
                    net.times[u] = t
        for n, net in self.nets.items():
            if net.producer is None: raise ValueError(f'net {n} has no producer')
            if net.drum:
                pu = self.out_u(net.producer)
                for (u, g, p) in net.taps:
                    if u not in net.times: raise ValueError(f'drum {n} tapped without time')
                    if u < pu: raise ValueError(f'drum {n} tapped west of producer')

    def segments(self, net):
        if net.producer == 'IN':
            pu = net.src_u
            if net.src_dir > 0:
                return pu, ((pu, max(u for u, g, p in net.taps)) if net.taps else None), None
            return pu, None, ((min(u for u, g, p in net.taps), pu) if net.taps else None)
        pu = self.out_u(net.producer)
        east = [u for (u, g, p) in net.taps if u > pu]
        west = [u for (u, g, p) in net.taps if u < pu]
        if net.out_to is not None:
            (east if net.out_to > pu else west).append(net.out_to)
        e = (pu, max(east)) if east else None
        wsp = (min(west), pu) if west else None
        return pu, e, wsp

    # ---------------- rows ----------------
    def assign_rows(self, reserved=(), lo=None, hi=None, prefer=0):
        occ = defaultdict(list)
        def free(r, a, b):
            for (x, y) in occ[r]:
                if not (b + 1 < x or a - 1 > y): return False
            return True
        def take(r, a, b, who):
            if not free(r, a, b): raise ValueError(f'row clash at {r} for {who}')
            occ[r].append((a, b))
        for r, a, b in reserved: take(r, a, b, 'reserved')
        nets = list(self.nets.values())
        for net in nets:
            net._pu, net._e, net._w = self.segments(net)
        for net in nets:      # fixed rows first
            if net.fixed is not None:
                if net._e: take(net.fixed, *net._e, net.name); net.row = net.fixed
                elif net._w: take(net.fixed, *net._w, net.name); net.wrow = net.fixed
            for r in net.extra: take(r, net._pu, net.out_to, net.name + '+')
        def pick(a, b, near):
            r0 = near - near % 2
            for k in range(0, 4000):
                for r in ((r0 + 2 * k, r0 - 2 * k) if k else (r0,)):
                    if lo is not None and r < lo: continue
                    if hi is not None and r > hi: continue
                    if free(r, a, b): return r
            raise ValueError('no free row')
        # RS latch pairs first: keep the feedback loop rows together (short loop delay)
        done = set()
        for q in getattr(self, 'rslist', []):
            nq = 'n' + q
            segs = []
            for nm in (nq, q):
                net = self.nets[nm]
                if net._e and net.row is None: segs.append((net, 'e', net._e))
                if net._w and net.wrow is None: segs.append((net, 'w', net._w))
            base = prefer - prefer % 2
            for k in range(0, 4000):
                ok = None
                for r0 in ((base + 2 * k, base - 2 * k) if k else (base,)):
                    rows = [r0 + 2 * i for i in range(len(segs))]
                    if all(free(r, a, b) for r, (_, _, (a, b)) in zip(rows, segs)):
                        ok = rows; break
                if ok: break
            for r, (net, kd, (a, b)) in zip(ok, segs):
                take(r, a, b, net.name)
                if kd == 'e': net.row = r
                else: net.wrow = r
        # longest segments first for a tidier packing
        todo = []
        for net in nets:
            if net._e and net.row is None: todo.append((net._e[1] - net._e[0], net, 'e'))
            if net._w and net.wrow is None: todo.append((net._w[1] - net._w[0], net, 'w'))
        todo.sort(key=lambda x: -x[0])
        for _, net, k in todo:
            a, b = net._e if k == 'e' else net._w
            r = pick(a, b, prefer)
            take(r, a, b, net.name)
            if k == 'e': net.row = r
            else: net.wrow = r
        self.occ = occ

    def rows_of(self, n, u):
        net = self.nets[n]
        return net.row if u > net._pu else net.wrow

    # ---------------- build ----------------
    def build(self, w, fr):
        L = lambda u, v, y=1: fr.P(u, y, v)
        D = fr.D
        RT = (1, 0, 0)
        events = defaultdict(list)
        def tap(u, v, lab):
            events[v].append((u, 'tap'))
            w.torch(L(u, v, 0), 'tap:' + lab); w.solid(L(u, v), 'lime_concrete', lab)
        def inj_block(u, v, lab):
            events[v].append((u, 'inj'))
            w.dust(L(u, v, 0), 'inj:' + lab); w.solid(L(u, v), 'white_concrete', lab)
        def inj_torch(u, v, lab):
            events[v].append((u, 'inj'))
            w.dust(L(u, v, 0), 'inj:' + lab); w.wtorch(L(u, v), D(RT), lab)
        def collect(u, ins, rc, lab):
            """column A: inputs -> rc"""
            top, bot = min(ins + [rc]), max(ins + [rc])
            io = set(ins) | {rc}
            run = 0
            for v in range(top, rc):                  # above rc, flows +v
                if v not in io and run >= MAXRUN: w.rep(L(u, v), D((0, 0, 1)), 1, lab + '.aR'); run = 0
                else: w.dust(L(u, v), lab + '.A'); run += 1
            w.dust(L(u, rc), lab + '.A')
            run = 0
            for v in range(bot, rc, -1):              # below rc, flows -v
                if v not in io and run >= MAXRUN: w.rep(L(u, v), D((0, 0, -1)), 1, lab + '.aR'); run = 0
                else: w.dust(L(u, v), lab + '.A'); run += 1
        def distribute(u, rc, outs, lab):
            """column B: rc -> outputs (both directions)"""
            top, bot = min(outs + [rc]), max(outs + [rc])
            w.dust(L(u, rc), lab + '.B')
            io = set(outs)
            run = 0
            for v in range(rc - 1, top - 1, -1):
                nxt_io = (v - 1) in io
                if v not in io and run >= MAXRUN: w.rep(L(u, v), D((0, 0, -1)), 1, lab + '.bR'); run = 0
                else: w.dust(L(u, v), lab + '.B'); run += 1
            run = 0
            for v in range(rc + 1, bot + 1):
                if v not in io and run >= MAXRUN: w.rep(L(u, v), D((0, 0, 1)), 1, lab + '.bR'); run = 0
                else: w.dust(L(u, v), lab + '.B'); run += 1
        def outputs(g, gd, net, lab, base):
            outr = []
            for o in [gd.out] + getattr(gd, 'also', []):
                nn = self.nets[o]
                if nn._e: outr.append(nn.row)
                if nn._w: outr.append(nn.wrow)
                outr += nn.extra
            outr = sorted(set(outr))
            for r in outr:
                w.rep(L(base + 1, r), D(RT), 1, f'{lab}.o')
                if gd.nor:
                    w.solid(L(base + 2, r), 'white_concrete', f'{lab}.Q'); inj_torch(base + 3, r, f'{lab}.out')
                else:
                    inj_block(base + 2, r, f'{lab}.out')
            return outr
        for gd in self.gads:
            g = gd.g; lab = f'{self.label}.{gd.label}'
            net = self.nets[gd.out]
            outr = []
            for o in [gd.out] + getattr(gd, 'also', []):
                nn = self.nets[o]
                outr += [r for r in ([nn.row] if nn._e else []) + ([nn.wrow] if nn._w else []) + nn.extra]
            outr = sorted(set(outr))
            if not outr: raise ValueError(f'gadget {gd.label} output unused')
            if gd.kind == 'gate':
                inr = []
                for (n, u, pol, t) in self.in_taps(gd):
                    r = self.rows_of(n, u); inr.append(r)
                    tap(g, r, f'{lab}.K.{n}')
                    if pol == '+': w.wtorch(L(g + 1, r), D(RT), f'{lab}.T.{n}')
                    else: w.rep(L(g + 1, r), D(RT), 1, f'{lab}.R.{n}')
                mid = sorted(outr)[len(outr) // 2]
                rc = min(inr, key=lambda r: abs(r - mid))
                collect(g + 2, inr, rc, lab)
                w.rep(L(g + 3, rc), D(RT), 1, f'{lab}.c')
                distribute(g + 4, rc, outr, lab)
                outputs(g, gd, net, lab, g + 4)
            else:
                dn = gd.ins[0][0]; rd = self.rows_of(dn, g)
                en = gd.en[0]; re_ = self.rows_of(en, g + 1)
                assert gd.ins[0][1] == '+' and gd.en[1] == '+'
                tap(g, rd, f'{lab}.Kd')
                w.rep(L(g + 1, rd), D(RT), 1, f'{lab}.DR')
                w.solid(L(g + 2, rd), 'white_concrete', f'{lab}.X')
                tap(g + 1, re_, f'{lab}.Ke')
                s = 1 if rd > re_ else -1
                vs = list(range(re_ + s, rd, s))          # last one is adjacent to DR
                run = 0
                for i, v in enumerate(vs):
                    last = i == len(vs) - 1
                    if last or (run >= MAXRUN and i > 0):
                        w.rep(L(g + 1, v), D((0, 0, s)), 1, f'{lab}.LR'); run = 0
                    else:
                        w.dust(L(g + 1, v), f'{lab}.LK'); run += 1
                w.rep(L(g + 3, rd), D(RT), 1, f'{lab}.xo')
                distribute(g + 4, rd, outr, lab)
                outputs(g, gd, net, lab, g + 4)
        # external taps (e.g. display blocks fed by an output lane)
        for n, pts in getattr(self, '_ext', {}).items():
            for (x, z) in pts: events[z].append((x, 'tap'))
        # ---- lanes (drums last, compensated for their start-signal wire delay) ----
        self._placed = {}
        order = [n for n, net in self.nets.items() if not net.drum] + [n for n, net in self.nets.items() if net.drum]
        comp_done = False
        for n in order:
            net = self.nets[n]
            if net.drum and not comp_done:
                self._compensate(); comp_done = True
            spans = []
            if net._e: spans.append((net._e, net.row, +1))
            if net._w: spans.append((net._w, net.wrow, -1))
            for r in net.extra:
                if net.out_to > net._pu: spans.append(((net._pu, net.out_to), r, +1))
                else: spans.append(((net.out_to, net._pu), r, -1))
            done_p = set()
            for (a, b), row, dirn in spans:
                evs = [(u, k) for (u, k) in events[row] if a <= u <= b]
                skip = {net._pu} if (row, net._pu) in done_p else set()
                done_p.add((row, net._pu))
                if net.drum and dirn > 0:
                    self._build_drum(w, fr, net, row, a, b, evs)
                    continue
                if net.producer == 'IN':
                    # input lanes: source dust at the port, no injection event
                    pass
                placed = art.build_lane(w, fr, row, evs, dirn, a, b, segments=[(a, b)], label=f'{self.label}:{n}',
                                        skip=skip)
                self._placed[(n, dirn)] = (placed, a, b)
                end = b if dirn > 0 else a
                if net.producer == 'IN':
                    src = a if dirn > 0 else b
                    w.force(fr.P(src, -1, row), Block('rep', out=fr.D((dirn, 0, 0)), delay=1, label=f'{self.label}:{n}inR'))
                if net.out_to is not None and net.end_rep and end == net.out_to and placed.get(end) == 'D':
                    p = fr.P(end, -1, row)
                    w.force(p, Block('rep', out=fr.D((dirn, 0, 0)), delay=1, label=f'{self.label}:{n}endR'))
        # ---- floor ----
        holes = set()
        for v, evs in events.items():
            for (u, k) in evs:
                p = L(u, v, 0); holes.add((p[0], p[2]))
        rows = [r for net in self.nets.values() for r in [net.row, net.wrow] + net.extra if r is not None]
        self.vmin, self.vmax = min(rows) - 2, max(rows) + 2
        art.floor(w, fr, self.u0, self.u1, self.vmin, self.vmax, holes)

    def lane_delay(self, n, u):
        """redstone ticks from net n's injection to its tap at u (repeaters on the way,
        including the tap's feeding repeater)"""
        net = self.nets[n]
        dirn = +1 if u > net._pu else -1
        placed, a, b = self._placed[(n, dirn)]
        rng = range(net._pu + 1, u) if dirn > 0 else range(u + 1, net._pu)
        return sum(1 for x in rng if placed.get(x) == 'R')

    def _compensate(self):
        """per drum group: (1) equalise start offsets of copies fed by different wires,
        (2) shift the whole group later so every first tap is physically reachable
        (one repeater per <= MAXRUN+1 cells, >= 1 rt each)."""
        groups = {}
        for n, net in self.nets.items():
            if net.drum and getattr(net, 'group', None):
                gd = net.producer
                src = gd.ins[0][0]
                groups.setdefault(net.group, []).append((n, self.lane_delay(src, gd.g)))
        self.comp = {}
        for grp, lst in groups.items():
            C = max(o for _, o in lst)
            need = 0
            for n, o in lst:
                net = self.nets[n]
                if not net.times: continue
                u1, t1 = min(net.times.items())
                cells = abs(u1 - net._pu) - 1
                req = math.ceil((cells + 1) / (MAXRUN + 1)) + 1 + 1     # repeaters needed (+first)
                need = max(need, req - (t1 + C - o))
            shift_all = max(0, need)
            for n, o in lst:
                net = self.nets[n]
                shift = C - o + shift_all
                net.times = {u: t + shift for u, t in net.times.items()}
                self.comp[n] = (o, shift)
            self.group_shift = getattr(self, 'group_shift', {}); self.group_shift[grp] = shift_all + C

    def _build_drum(self, w, fr, net, row, a, b, evs):
        """repeaters only where delay is needed, dust elsewhere (runs <= MAXRUN)"""
        evu = {u for u, k in evs}
        d = fr.D((1, 0, 0))
        targets = sorted(net.times.items())
        kind = {}
        prev_u, prev_t = a, 0
        for (u, t) in targets:
            cells = [x for x in range(prev_u + 1, u) if x not in evu]
            dt = t - prev_t
            n = len(cells)
            first = prev_u == a           # after the producer injection: first cell must repeat
            if first: kgap = math.ceil((n - 1) / (MAXRUN + 1)) + 1 if n > 1 else 1
            else: kgap = math.ceil(n / (MAXRUN + 1))
            k = max(math.ceil(dt / 4), kgap, 2 if (first and n > 1) else 1)
            if k > n or k > dt: raise ValueError(f'drum {net.name}: dt={dt} cells={n} before u={u}')
            if k == 1: pos = [cells[-1]]
            elif first:
                pos = sorted(set(cells[round(i * (n - 1) / (k - 1))] for i in range(k)))
            else:
                pos = sorted(set(cells[n - 1 - int(j * n / k)] for j in range(k)))
            if not first and k > 1 and len(pos) == k and kgap < k:
                # not first: the first cell need not be a repeater; shift the set toward the tap
                pass
            k = len(pos)
            if k > dt: raise ValueError(f'drum {net.name}: dt={dt} too short for {k} repeaters')
            base, extra = divmod(dt, k)
            if base > 4 or (base == 4 and extra): raise ValueError(f'drum {net.name}: dt={dt} needs more cells')
            for i, x in enumerate(pos): kind[x] = base + (1 if i < extra else 0)
            prev_u, prev_t = u, t
        for x in range(a, b + 1):
            p = fr.P(x, -1, row)
            if x in evu: w.solid(p, 'lime_concrete', f'{self.label}:{net.name}P')
            elif x in kind: w.rep(p, d, kind[x], f'{self.label}:{net.name}R')
            else: w.dust(p, f'{self.label}:{net.name}')
            w.solid(fr.P(x, -2, row), 'stone')

    def init_points(self, w, fr):
        """positions next to each RS latch's Q-gate collector column; a redstone block there
        during settling forces Q=0 (used only to reach a defined, stable initial state)"""
        pts = []
        for q in getattr(self, 'rslist', []):
            gd = self.nets[q].producer
            col = [p for p, b in w.b.items() if b.label == f'{self.label}.{q}.A' and b.kind == 'dust']
            ok = None
            for p in col:
                cand = (p[0] - 1, p[1], p[2])          # local u = g+1 (identity frame)
                if cand not in w.b:
                    ok = cand; break
            if ok is None: raise ValueError(f'no init point for {q}')
            pts.append(ok)
        return pts

    def compile(self, w, fr, reserved=(), **kw):
        self.place(); self.assign_rows(reserved, **kw); self.build(w, fr)
        return self


class GateArray2D(GateArray):
    """2-D placement.  Every net gets one row of its own (lanes run both ways from the
    producer), so rows do not depend on placement; gadgets are rectangles (their u range x
    the span of their rows) packed greedily, sharing columns when their rows do not overlap."""

    def __init__(self, u0=0, label='ga', row0=0, rowdir=+1):
        super().__init__(u0, label)
        self.row0, self.rowdir = row0, rowdir

    def input(self, name, row, u=None, d=+1):
        super().input(name, row, u, d)
        if row is None: self.nets[name].fixed = None

    # ---- rows first ----
    def assign_rows_2d(self):
        idx = {gd: i for i, gd in enumerate(self.gads)}
        users = defaultdict(list)
        for gd in self.gads:
            for o in [gd.out] + getattr(gd, 'also', []): users[o].append(idx[gd])
            for (n, u, pol, t) in self.in_taps_static(gd): users[n].append(idx[gd])
        fixed = set()
        for net in self.nets.values():
            if net.fixed is not None: fixed.add(net.fixed)
            fixed |= set(net.extra)
        todo = [n for n, net in self.nets.items() if net.fixed is None]
        todo.sort(key=lambda n: sum(users[n]) / max(1, len(users[n])))
        # RS latch pairs: Q right after nQ (short feedback loop)
        rsq = set(getattr(self, 'rslist', []))
        todo = [n for n in todo if n not in rsq]
        out = []
        for n in todo:
            out.append(n)
            if n.startswith('n') and n[1:] in rsq and self.nets[n[1:]].fixed is None: out.append(n[1:])
        todo = out
        r = self.row0
        for n in todo:
            while r in fixed or (r + 1) in fixed or (r - 1) in fixed: r += 2 * self.rowdir
            self.nets[n].row = r; self.nets[n].wrow = r
            r += 2 * self.rowdir
        for net in self.nets.values():
            if net.fixed is not None:
                net.row = net.fixed; net.wrow = net.fixed

    def in_taps_static(self, gd):
        out = []
        if gd.kind == 'gate':
            for lit in gd.ins: out.append((lit[0], 0, lit[1], lit[2] if len(lit) > 2 else None))
        else:
            d, e = gd.ins[0], gd.en
            out.append((d[0], 0, d[1], d[2] if len(d) > 2 else None))
            out.append((e[0], 1, e[1], e[2] if len(e) > 2 else None))
        return out

    def vspan(self, gd):
        rows = []
        for (n, off, pol, t) in self.in_taps_static(gd): rows.append(self.nets[n].row)
        for o in [gd.out] + getattr(gd, 'also', []):
            rows.append(self.nets[o].row); rows += self.nets[o].extra
        return min(rows) - 1, max(rows) + 1

    # ---- 2-D placement ----
    def place(self):
        self.assign_rows_2d()
        rects = []            # (u0, u1, v0, v1)
        last_drum = {}
        def fits(ua, ub, va, vb):
            for (a, b, c, d) in rects:
                if ua <= b and ub >= a and va <= d and vb >= c: return False
            return True
        rsq = set(getattr(self, 'rslist', []))
        def umin_of(gd):
            umin = self.u0 + 2
            for (n, off, pol, t) in self.in_taps_static(gd):
                net = self.nets[n]
                if t is None: continue
                if n in last_drum: lu, lt = last_drum[n]
                else:
                    if not (isinstance(net.producer, Gadget) and net.producer.g is not None):
                        raise ValueError(f'drum {n} producer must be placed before its taps')
                    lu, lt = self.out_u(net.producer), -self.DRUM_SLACK
                umin = max(umin, lu + 1 + math.ceil((t - lt) / 4) - off)
            return umin
        def commit(gd, u):
            gd.g = u
            va, vb = self.vspan(gd)
            rects.append((u, u + self.width(gd), va, vb))
            for (n, off, pol, t) in self.in_taps_static(gd):
                if t is not None: last_drum[n] = (u + off, t)
        gads = self.gads
        i = 0
        while i < len(gads):
            gd = gads[i]
            pair = (gd.out.startswith('n') and gd.out[1:] in rsq and i + 1 < len(gads) and gads[i + 1].out == gd.out[1:])
            if pair:
                g2 = gads[i + 1]
                w1, w2 = self.width(gd), self.width(g2)
                va1, vb1 = self.vspan(gd); va2, vb2 = self.vspan(g2)
                u = max(umin_of(gd), umin_of(g2) - w1 - 2)
                while not (fits(u - 1, u + w1 + 1, va1, vb1) and fits(u + w1 + 1, u + w1 + w2 + 3, va2, vb2)): u += 1
                commit(gd, u); commit(g2, u + w1 + 2)
                i += 2; continue
            w = self.width(gd)
            va, vb = self.vspan(gd)
            u = umin_of(gd)
            while not fits(u - 1, u + w + 1, va, vb): u += 1
            commit(gd, u)
            i += 1
        self.u1 = max(b for (a, b, c, d) in rects) + 3
        for gd in self.gads:
            for (n, u, pol, t) in self.in_taps(gd):
                net = self.net(n)
                net.taps.append((u, gd, pol))
                if t is not None: net.times[u] = t
        for n, net in self.nets.items():
            if net.producer is None: raise ValueError(f'net {n} has no producer')
            net._pu, net._e, net._w = self.segments(net)
            if net.drum and net._w: raise ValueError(f'drum {n} tapped west of producer')

    def assign_rows(self, *a, **k):
        pass                    # rows were assigned before placement

    def drum_violations(self):
        """(group, time) of drum taps that cannot be realised after their predecessor"""
        bad = set()
        for n, net in self.nets.items():
            if not net.drum or not getattr(net, 'group', None): continue
            taps = sorted(net.times.items(), key=lambda x: x[1])
            prev_u = None
            for (u, t) in taps:
                if prev_u is not None:
                    cells = u - prev_u - 1
                    dt = t - prev_t
                    if u <= prev_u or math.ceil(cells / (MAXRUN + 1)) > dt or dt > 4 * max(cells, 1):
                        bad.add((net.group, t))
                prev_u, prev_t = u, t
        return bad


class UnderGA(GateArray2D):
    """2-D gate array built below the plant (lanes at y = OY-1 = -12).
    Output ports rise through a torch tower standing on a lane tap (torches at y=-11,-9,...):
      'lane'  : 6 torches, the top torch at (to_u,-1) drives the plant lane starting at to_u+1
      'trunk' : 4 torches, the top torch at (to_u,-5) drives the trunk top dust at (to_u+1,-5)
    Input ports come down a dust stair and land on a GA lane; a buffer gate next to the
    landing drives the internal net (its own row, both directions):
      'lane'  : the plant lane ends at src+1 (y=-1); repeater at (src,-1), 13 steps (one
                repeater on a flat), GA lane from src-15
      'trunk' : the trunk top dust at (src,-5); 7 steps west, GA lane from src-8
    Rows: barycentric ordering around the fixed port rows.  Placement: buffers east-first,
    timed gadgets, then the rest tallest-first."""
    OY = -11

    def __init__(self, u0=0, label='ga', row0=0, rowdir=+1):
        super().__init__(u0, label, row0, rowdir)
        self.towers = {}; self.stairs = {}; self.cont = {}; self.port_kind = {}

    def input(self, name, row, u=None, d=+1):
        assert d == -1, f'input {name} must flow west'
        raw = name + '_in'
        kind = self.port_kind.get(name, 'lane')
        self.stairs[raw] = (u, kind)
        super().input(raw, row, u - (15 if kind == 'lane' else 8), d)
        self.gate(name, [(raw, '+')], label=name + 'buf')

    def output(self, name, row=None, to_u=None, extra=(), end_rep=True):
        super().output(name, row, to_u, extra, end_rep=False)
        self.towers[name] = (to_u, self.port_kind.get(name, 'lane'))
    # ---------------- rows ----------------
    def assign_rows_2d(self, iters=30):
        import statistics
        gnets = []
        for gd in self.gads:
            ns = [gd.out] + list(getattr(gd, 'also', [])) + [n for (n, u, p, t) in self.in_taps_static(gd)]
            gnets.append(ns)
        fixed = {}
        for n, net in self.nets.items():
            if net.fixed is not None: fixed[n] = [net.fixed] + list(net.extra)
        blocked = set()
        for rs in fixed.values():
            for r in rs: blocked |= {r - 1, r, r + 1}
        rsq = set(getattr(self, 'rslist', []))
        free = [n for n in self.nets if n not in fixed]
        users = defaultdict(list)
        for i, ns in enumerate(gnets):
            for n in ns: users[n].append(i)
        lo = min(min(r) for r in fixed.values()); hi = max(max(r) for r in fixed.values())
        span = max(hi - lo, 2 * len(free) + 10)
        pos = {n: lo + span * statistics.mean(users[n]) / len(gnets) for n in free}
        npos = lambda n: statistics.mean(fixed[n]) if n in fixed else pos[n]
        for it in range(iters):
            gp = [statistics.mean(npos(n) for n in ns) for ns in gnets]
            for n in free: pos[n] = statistics.mean(gp[i] for i in users[n])
            order = sorted([n for n in free if n not in rsq], key=lambda n: pos[n])
            taken = set(blocked); newpos = {}
            def ok(r): return r not in taken and r - 1 not in taken and r + 1 not in taken
            for n in order:
                want = round(pos[n] / 2) * 2
                grp = [n] + ([n[1:]] if n.startswith('n') and n[1:] in rsq and n[1:] in pos else [])
                k = 0
                while True:
                    hit = None
                    for c in (want + k, want - k):
                        rows = [c + 2 * j for j in range(len(grp))]
                        if all(ok(r) for r in rows): hit = rows; break
                    if hit: break
                    k += 2
                for j, m in enumerate(grp): newpos[m] = hit[j]; taken.add(hit[j])
            for n in free:
                if n not in newpos:
                    c = round(pos[n] / 2) * 2; k = 0
                    while not ok(c + k): k += 2
                    newpos[n] = c + k; taken.add(c + k)
            pos = newpos
        for n in free: self.nets[n].row = pos[n]; self.nets[n].wrow = pos[n]
        for n, net in self.nets.items():
            if net.fixed is not None: net.row = net.fixed; net.wrow = net.fixed

    def reserved(self):
        out = []
        for n, (x, k) in self.towers.items():
            net = self.nets[n]
            for r in [net.fixed] + list(net.extra): out.append((x - 2, x + 2, r - 1, r + 1))
        for n, (x, k) in self.stairs.items():
            r = self.nets[n].fixed
            out.append((self.nets[n].src_u - 1, x + 1, r - 1, r + 1))
        return out

    # ---------------- placement ----------------
    def place(self):
        self.assign_rows_2d()
        rsq = set(getattr(self, 'rslist', []))
        units = []; i = 0; G = self.gads
        while i < len(G):
            if G[i].out.startswith('n') and G[i].out[1:] in rsq and i + 1 < len(G) and G[i + 1].out == G[i].out[1:]:
                units.append([G[i], G[i + 1]]); i += 2
            else:
                units.append([G[i]]); i += 1
        def timed(u):
            return any(t is not None for gd in u for (n, o, p, t) in self.in_taps_static(gd)) or \
                any(self.nets[o].drum for gd in u for o in [gd.out] + list(getattr(gd, 'also', [])))
        def h(u): return max(self.vspan(gd)[1] - self.vspan(gd)[0] for gd in u)
        def constrained(u):
            return any(n in self.stairs for gd in u for (n, o, p, t) in self.in_taps_static(gd))
        A = [u for u in units if timed(u)]
        B = sorted([u for u in units if not timed(u)], key=lambda u: (not constrained(u), -h(u)))
        # constrained timed units: move right after their dependencies
        for cu in [u for u in A if constrained(u)]:
            A.remove(cu)
            deps = 0
            for gd in cu:
                for (n, o, p, t) in self.in_taps_static(gd):
                    if t is None: continue
                    for k, u in enumerate(A):
                        for g2 in u:
                            outs = [g2.out] + list(getattr(g2, 'also', []))
                            if n in outs: deps = max(deps, k + 1)
                            for (n2, o2, p2, t2) in self.in_taps_static(g2):
                                if n2 == n and t2 is not None and t2 <= t: deps = max(deps, k + 1)
            A.insert(deps, cu)
        Bc = [u for u in B if constrained(u)]; Bf = [u for u in B if not constrained(u)]
        self.gads = [gd for u in Bc + A + Bf for gd in u]
        east_first = {id(gd) for u in Bc for gd in u if len(u) == 1}
        rects = list(self.reserved())
        last_drum = {}
        def fits(ua, ub, va, vb):
            for (a, b, c, d) in rects:
                if ua <= b and ub >= a and va <= d and vb >= c: return False
            return True
        def umin_of(gd):
            umin = self.u0 + 2
            for (n, off, pol, t) in self.in_taps_static(gd):
                net = self.nets[n]
                if t is None: continue
                if n in last_drum: lu, lt = last_drum[n]
                else:
                    if not (isinstance(net.producer, Gadget) and net.producer.g is not None):
                        raise ValueError(f'drum {n} producer must be placed before its taps')
                    lu, lt = self.out_u(net.producer), -self.DRUM_SLACK
                umin = max(umin, lu + 1 + math.ceil((t - lt) / 4) - off)
            return umin
        def umax_of(gd):
            lim = 10 ** 9
            for (n, off, pol, t) in self.in_taps_static(gd):
                if n in self.stairs: lim = min(lim, self.nets[n].src_u - 2 - off)
            return lim
        def commit(gd, u):
            gd.g = u
            va, vb = self.vspan(gd)
            rects.append((u, u + self.width(gd), va, vb))
            for (n, off, pol, t) in self.in_taps_static(gd):
                if t is not None: last_drum[n] = (u + off, t)
        gads = self.gads
        i = 0
        while i < len(gads):
            gd = gads[i]
            pair = (gd.out.startswith('n') and gd.out[1:] in rsq and i + 1 < len(gads) and gads[i + 1].out == gd.out[1:])
            if pair:
                g2 = gads[i + 1]
                w1, w2 = self.width(gd), self.width(g2)
                va1, vb1 = self.vspan(gd); va2, vb2 = self.vspan(g2)
                u = max(umin_of(gd), umin_of(g2) - w1 - 2)
                lim = min(umax_of(gd), umax_of(g2) - w1 - 2)
                while not (fits(u - 1, u + w1 + 1, va1, vb1) and fits(u + w1 + 1, u + w1 + w2 + 3, va2, vb2)): u += 1
                if u > lim: raise ValueError(f'{gd.label}: no room west of its input stair')
                commit(gd, u); commit(g2, u + w1 + 2)
                i += 2; continue
            w = self.width(gd)
            va, vb = self.vspan(gd)
            if id(gd) in east_first:
                u = umax_of(gd)
                while u >= umin_of(gd) and not fits(u - 1, u + w + 1, va, vb): u -= 1
                if u < umin_of(gd): raise ValueError(f'{gd.label}: no room west of its input stair (east-first)')
                commit(gd, u); i += 1; continue
            u = umin_of(gd)
            while not fits(u - 1, u + w + 1, va, vb): u += 1
            if u > umax_of(gd): raise ValueError(f'{gd.label}: no room west of its input stair (umin {umin_of(gd)} u {u} umax {umax_of(gd)} u0 {self.u0})')
            commit(gd, u)
            i += 1
        self.u1 = max(b for (a, b, c, d) in rects) + 3
        for gd in self.gads:
            for (n, u, pol, t) in self.in_taps(gd):
                net = self.net(n)
                net.taps.append((u, gd, pol))
                if t is not None: net.times[u] = t
        for n, net in self.nets.items():
            if net.producer is None: raise ValueError(f'net {n} has no producer')
            net._pu, net._e, net._w = self.segments(net)
            if net.drum and net._w: raise ValueError(f'drum {n} tapped west of producer')

    # ---------------- build ----------------
    def build(self, w, fr):
        assert fr.oy == self.OY
        A = lambda x, y, z: (x, y, z)          # absolute (identity frame in x/z)
        own = set(); cont = set()
        def put(p, fn, *a):
            fn(p, *a); own.add(p)
        # input stairs (before the GA floor is laid)
        lab = self.label
        for n, (src, kind) in self.stairs.items():
            r = self.nets[n].fixed
            if kind == 'lane':
                path = [('R', src, -1), ('D', src - 1, -1)]
                path += [('D', src - k, -k) for k in range(2, 8)]
                path += [('R', src - 8, -7), ('D', src - 9, -7)]
                path += [('D', src - 9 - k, -7 - k) for k in range(1, 6)]
            else:
                path = [('D', src - k, -5 - k) for k in range(1, 8)]
            for (kd, x, y) in path:
                if kd == 'R': put((x, y, r), w.rep, (-1, 0, 0), 1, f'{lab}:{n}stairR')
                else: put((x, y, r), w.dust, f'{lab}:{n}stair')
                put((x, y - 1, r), w.solid, 'stone' if y == self.OY - 1 else 'white_concrete')
            xl = path[-1][1]
            put((xl, self.OY, r), w.glass)
        # tower taps (the GA lays the lane events; the tower is placed afterwards)
        self._ext = {}
        for n, (x, kind) in self.towers.items():
            net = self.nets[n]
            self._ext[n] = [(x, r) for r in [net.fixed] + list(net.extra)]
        super().build(w, fr)
        for n, pts in self._ext.items():
            top = -1 if self.towers[n][1] == 'lane' else -5
            for (x, r) in pts:
                above = (x, top + 1, r)
                b = w.b.get(above)
                if b is not None and b.kind == 'solid' and b.label is None and (x, top + 2, r) not in w.b:
                    del w.b[above]           # plain floor block: keep the tower torch from powering it
                for y in range(self.OY, top + 1):
                    if (y - self.OY) % 2 == 0:
                        put((x, y, r), w.torch, f'{lab}:{n}tw' + ('T' if y == top else ''))
                    else:
                        put((x, y, r), w.solid, 'red_concrete', f'{lab}:{n}twB')
        # plant-level continuations (lanes with external taps, e.g. status panels)
        for n, (xs_by_row, x_end) in self.cont.items():
            x = self.towers[n][0]
            for r, xs in xs_by_row.items():
                placed = art.build_lane(w, art.Frame(), r, [(u, 'tap') for u in xs], +1, x + 1, x_end,
                                        segments=[(x + 1, x_end)], label=f'{self.label}:{n}cont')
                for u in placed:
                    own.add((u, -1, r)); own.add((u, -2, r))
                    cont.add((u, -1, r)); cont.add((u, -2, r))
        self._own = own; self._cont = cont

    def rs_loops(self):
        """estimated feedback-loop delay (rt) of every RS latch: lane repeaters both ways,
        column repeaters of both gadgets, ~4 rt per gate"""
        out = {}
        for q in getattr(self, 'rslist', []):
            gq = self.nets[q].producer; nq = [g for g in self.gads if g.out == 'n' + q or g.label == 'n' + q]
            if not nq: continue
            gn = nq[0]
            d = 8
            for (a, b) in ((q, gn), (gn.out, gq)):
                us = [u for (n, u, p, t) in self.in_taps(b) if n == a]
                d += max(self.lane_delay(a, u) for u in us)
            for g in (gq, gn):
                va, vb = self.vspan(g); d += (vb - va) // (MAXRUN + 1)
            out[q] = d
        return out

    def check_interface(self, w):
        """plant-level tower/stair cells: foreign components next to them (other than the
        intended plant contact) and solid blocks above tower torches"""
        bad = []
        ok = set()
        for n, (x, k) in self.towers.items():
            net = self.nets[n]; top = -1 if k == 'lane' else -5
            for r in [net.fixed] + list(net.extra): ok.add((x + 1, top, r))
        for n, (x, k) in self.stairs.items():
            r = self.nets[n].fixed
            ok.add((x + 1, -1, r) if k == 'lane' else (x, -5, r))
        for p in self._own:
            if p[1] < -7 or p in self._cont: continue
            b0 = w.b[p]
            for d in ALL6:
                q = add(p, d)
                if q in self._own or q not in w.b or q in ok: continue
                b = w.b[q]
                if b.kind in ('air', 'solid', 'glass') and not (b0.kind == 'torch' and d == U and b.kind == 'solid'):
                    continue
                bad.append((p, q, b.kind, b.label))
        return bad
