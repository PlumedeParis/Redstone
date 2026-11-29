"""Score counter + 7-segment display + win detection.

Rings (one-hot, the same verified register-row design as the coordinate units):
  SU units (10), ST tens (10), SH hundreds (2).  Each stage drives its own output lane.
Score gate array (west of the rings):
  INC pulse -> drum SC: latch carries, step units, (tens if units wrapped), (hundreds ...)
  RSTP pulse -> drum RSd: hold nRST low and clock every ring (reset to 0)
  decodes the 7 segments of each digit, and WIN = (score == target).
Display (west of the gate array): digits 13 wide x 37 tall, lamps at y=3.  Every segment
has its own lane row (taps 'K'); vertical bars are tapped on the bar, horizontal bars
through a connector chain from a tap inside the digit's hole.
"""
from sim import *
import art, unit, gatearray

GLYPH = {0: 'abcdef', 1: 'bc', 2: 'abdeg', 3: 'abcdg', 4: 'bcfg', 5: 'acdfg', 6: 'acdefg',
         7: 'abc', 8: 'abcdefg', 9: 'abcdfg'}
DW, DH = 13, 37            # digit size
# (segment) -> K local position in the digit and kind
#   upper hole rows 2..16, middle 18, lower hole rows 20..34
UPPER = [2, 4, 6, 8, 10, 12, 14, 16]
LOWER = [20, 22, 24, 26, 28, 30, 32, 34]


def digit_taps(dig):
    """dig: 'H', 'T' or 'U' -> {seg: (x, z)} local K position.  rows unique over all digits."""
    if dig == 'T':
        return {'a': (4, UPPER[0]), 'f': (0, UPPER[1]), 'b': (12, UPPER[2]), 'g': (6, 18),
                'c': (12, LOWER[0]), 'e': (0, LOWER[1]), 'd': (6, LOWER[2])}
    if dig == 'U':
        return {'a': (4, UPPER[3]), 'f': (0, UPPER[4]), 'b': (12, UPPER[5]), 'g': (8, UPPER[6]),
                'c': (12, LOWER[3]), 'e': (0, LOWER[4]), 'd': (6, LOWER[5])}
    return {'b': (12, UPPER[7]), 'c': (12, LOWER[6])}


def build_digit(w, x0, z0, dig, segs=None):
    """bars + chains + lamps.  returns {seg: (world x, world z)} of the taps (K)"""
    taps = digit_taps(dig)
    if segs is None: segs = list(taps)
    P = lambda x, y, z: (x0 + x, y, z0 + z)
    out = {}
    def bar_cells(s):
        if s == 'a': return [(x, 0) for x in range(1, 12)]
        if s == 'g': return [(x, 18) for x in range(1, 12)]
        if s == 'd': return [(x, 36) for x in range(1, 12)]
        if s == 'f': return [(0, z) for z in range(1, 18)]
        if s == 'b': return [(12, z) for z in range(1, 18)]
        if s == 'e': return [(0, z) for z in range(19, 36)]
        if s == 'c': return [(12, z) for z in range(19, 36)]
    lab = f'{dig}'
    for s in segs:
        kx, kz = taps[s]
        cells = bar_cells(s)
        horiz = s in 'agd'
        # the point of the bar where the signal enters
        if horiz:
            bz = cells[0][1]
            entry = (kx, bz)
        else:
            entry = (kx, kz)
        # tap block (K): world lane row = z0 + kz
        w.solid(P(kx, 1, kz), 'lime_concrete', f'{lab}.{s}.K'); w.torch(P(kx, 0, kz), f'tap:{lab}.{s}')
        out[s] = (x0 + kx, z0 + kz)
        if horiz and (kx, kz) != entry:
            # connector from K to the bar (repeaters along z)
            dz = -1 if bz < kz else 1
            for z in range(kz + dz, bz, dz):
                w.solid(P(kx, 0, z), 'stone') if P(kx, 0, z) not in w.b else None
                w.rep(P(kx, 1, z), (0, 0, dz), 1, f'{lab}.{s}.conn')
            w.solid(P(kx, 1, bz), 'gray_concrete', f'{lab}.{s}.B')
            w.torch(P(kx, 2, bz), f'{lab}.{s}.t')
        else:
            w.torch(P(kx, 2, kz), f'{lab}.{s}.t')
        # chain along the bar from the entry: blocks every 2 (torch on top), repeaters between
        ex, ez = entry
        for direction in (-1, 1):
            line_ = [c for c in cells if (c[0] - ex if horiz else c[1] - ez) * direction > 0]
            line_.sort(key=lambda c: abs(c[0] - ex) + abs(c[1] - ez))
            for i, (cx, cz) in enumerate(line_):
                dist = i + 1
                if dist % 2 == 1:
                    if i + 1 < len(line_):        # repeater feeding the next block
                        d = (direction, 0, 0) if horiz else (0, 0, direction)
                        w.rep(P(cx, 1, cz), d, 1, f'{lab}.{s}.r')
                else:
                    w.solid(P(cx, 1, cz), 'gray_concrete', f'{lab}.{s}.B')
                    w.torch(P(cx, 2, cz), f'{lab}.{s}.t')
        for (cx, cz) in cells:
            w.lamp(P(cx, 3, cz), f'{lab}.{s}.L')
    return out


def build_panel(w, x0, z0, rows, width, label):
    """status panel: lamps over taps of the given lane rows (taps every 2 x)"""
    taps = []
    for r in rows:
        for x in range(1, width, 2):
            w.solid((x0 + x, 1, r), 'lime_concrete', f'{label}.K'); w.torch((x0 + x, 0, r), f'tap:{label}')
            w.torch((x0 + x, 2, r), f'{label}.t')
            taps.append((x0 + x, r))
    zs = range(min(rows) - 1, max(rows) + 2)
    for z in zs:
        for x in range(0, width + 1):
            w.lamp((x0 + x, 3, z), f'{label}.L')
    return taps


def target_score(N): return N * N - 3


def build_score_ga(ga, ports, N):
    """ports: in/out rows.  returns nothing"""
    g = ga.gate
    for n, (row, u, d) in ports['in'].items(): ga.input(n, row, u, d)
    # drums: copies from one producer each so taps stay in time order along every copy
    for nm in ('SC', 'SC2'): ga.drum(nm)
    g('SC', [('INC', '+')], label='SCd', also=['SC2'])
    for nm in ('RSa', 'RSb', 'RSc', 'RSe'): ga.drum(nm)
    g('RSa', [('RSTP', '+')], label='RSd', also=['RSb', 'RSc', 'RSe'])
    T = {'cap': 30, 'u1': 70, 'u2': 130, 't1': 190, 't2': 250, 'h1': 310, 'h2': 370}
    R = {'rs1': 30, 'rp1': 110, 'rp2': 180, 'rs2': 280}
    # carries
    ga.dlatch('CY1', ('U9', '+'), ('SC', '+', T['cap']))
    ga.dlatch('CY2', ('T9', '+'), ('SC2', '+', T['cap']))
    # reset window
    ga.gate('nRSL', [('RSa', '+', R['rs1']), ('RSL', '+')], nor=True)
    ga.gate('RSL', [('RSe', '+', R['rs2']), ('nRSL', '+')], nor=True)
    ga.rslist = getattr(ga, 'rslist', []) + ['RSL']
    g('nRSs', [('RSL', '+')], nor=True)
    # clocks
    g('p1U', [('SC', '+', T['u1']), ('RSa', '+', R['rp1'])])
    g('p2U', [('SC', '+', T['u2']), ('RSa', '+', R['rp2'])])
    g('t1g', [('SC', '-', T['t1']), ('CY1', '-')], nor=True)
    g('t2g', [('SC', '-', T['t2']), ('CY1', '-')], nor=True)
    g('p1T', [('t1g', '+'), ('RSb', '+', R['rp1'])])
    g('p2T', [('t2g', '+'), ('RSb', '+', R['rp2'])])
    g('h1g', [('SC', '-', T['h1']), ('CY1', '-'), ('CY2', '-')], nor=True)
    g('h2g', [('SC2', '-', T['h2']), ('CY1', '-'), ('CY2', '-')], nor=True)
    g('p1H', [('h1g', '+'), ('RSc', '+', R['rp1'])])
    g('p2H', [('h2g', '+'), ('RSc', '+', R['rp2'])])
    # segments
    for s in 'abcdefg':
        g('U_' + s, [(f'U{k}', '+') for k in range(10) if s in GLYPH[k]])
        lits = [(f'T{k}', '+') for k in range(1, 10) if s in GLYPH[k]]
        if s in GLYPH[0]: lits.append(('T0H', '+'))
        g('T_' + s, lits)
    g('T0H', [('T0', '-'), ('H1', '-')], nor=True)          # show a tens '0' only from 100 up
    g('H_bc', [('H1', '+')])
    t = target_score(N)
    g('WIN', [(f'U{t % 10}', '-'), (f'T{(t // 10) % 10}', '-'), (f'H{t // 100}', '-')], nor=True)
    for n, (row, to_u, extra) in ports['out'].items():
        ga.output(n, row, to_u, extra)


class Score:
    """layout (x increasing): panels | digits | score gate array | rings"""
    def __init__(self, N, x0=0, z0=200):
        self.N, self.x0, self.z0 = N, x0, z0
        self.zdig = z0 + 6                  # digit rows start here
        self.x_ga = x0 + 36 + 16 * 3 + 2    # score gate array west edge
        self.lose_rows = [self.zdig + 2, self.zdig + 6, self.zdig + 10]
        self.winl_rows = [self.zdig + 4, self.zdig + 8, self.zdig + 12]
        self.ring_z = {'SU': z0 + 70, 'ST': z0 + 110, 'SH': z0 + 150}

    def panel_tap_positions(self):
        return ({'LOSE': [(self.x0 + x, r) for r in self.lose_rows for x in range(1, 14, 2)],
                 'WINL': [(self.x0 + 16 + x, r) for r in self.winl_rows for x in range(1, 14, 2)]})

    def build(self, w, ext_rows):
        """ext_rows: {'INC': row, 'RSTP': row, 'WIN': row, 'LOSE': [rows], 'WINL': [rows]}
        external lanes come from / go to the west edge x = self.x0 - 1"""
        N = self.N
        x0, zd = self.x0, self.zdig
        # status panels
        self.panel_taps = {}
        self.panel_taps['LOSE'] = build_panel(w, x0, zd, self.lose_rows, 14, 'LOSE')
        self.panel_taps['WINL'] = build_panel(w, x0 + 16, zd, self.winl_rows, 14, 'WINL')
        # digits
        xd = x0 + 36
        taps = {}
        for i, dig in enumerate(('H', 'T', 'U')):
            for s, p in build_digit(w, xd + 16 * i, zd, dig).items(): taps[(dig, s)] = p
        self.digit_taps = taps
        x_ga = self.x_ga
        # ring geometry (rings east of the gate array; built after the GA width is known)
        ring_n = {'SU': 10, 'ST': 10, 'SH': 2}
        # first pass: gate array width
        def ports(xr):
            ins = {'INC': (ext_rows['INC'], x_ga, +1), 'RSTP': (ext_rows['RSTP'], x_ga, +1)}
            for name, pre in (('SU', 'U'), ('ST', 'T'), ('SH', 'H')):
                for k in range(ring_n[name]):
                    ins[f'{pre}{k}'] = (self.ring_z[name] + 16 + 2 * k, xr - 1, -1)
            outs = {}
            for name, pre in (('SU', 'U'), ('ST', 'T'), ('SH', 'H')):
                zr = self.ring_z[name]
                outs[f'p1{pre}'] = (zr + unit.ROWS['phi1'], xr - 1, [])
                outs[f'p2{pre}'] = (zr + unit.ROWS['phi2'], xr - 1, [])
            nrs = []
            for name in ('SU', 'ST', 'SH'):
                zr = self.ring_z[name]
                nrs += [zr + unit.ROWS[l] for l in ('nRST', 'P', 'M', 'sel')]
            outs['nRSs'] = (nrs[0], xr - 1, nrs[1:])
            for (dig, s), (x, z) in taps.items():
                key = f'{dig}_{s}' if dig != 'H' else 'H_bc'
                if key in outs: outs[key][2].append(z)
                else: outs[key] = (z, x, [])
            outs['WIN'] = (ext_rows['WIN'], ext_rows.get('WIN_TO', x0 - 1), [])
            return {'in': ins, 'out': outs}
        ga = gatearray.GateArray2D(u0=x_ga, label='scr', row0=self.z0 + 200)
        build_score_ga(ga, ports(10 ** 6), N); ga.place()
        xr = ga.u1 + 4
        ga = gatearray.GateArray2D(u0=x_ga, label='scr', row0=self.z0 + 200)
        build_score_ga(ga, ports(xr), N)
        # the display taps (and the H digit's two taps) are external tap events
        ga.place()
        ext = {}
        for (dig, s), (x, z) in taps.items():
            key = f'{dig}_{s}' if dig != 'H' else 'H_bc'
            ext.setdefault(key, []).append((x, z))
        ga._ext = ext
        ga.build(w, art.Frame())
        # floor under the display
        holes = {(x, z) for (x, z) in taps.values()}
        for (x, z) in self.panel_taps['LOSE'] + self.panel_taps['WINL']: holes.add((x, z))
        for x in range(x0, x_ga):
            for z in range(zd - 2, zd + DH + 2):
                if (x, z) not in holes and (x, 0, z) not in w.b: w.solid((x, 0, z), 'smooth_stone')
        self.ga = ga
        # rings
        for name in ('SU', 'ST', 'SH'):
            fr = art.Frame(xr + 4, self.ring_z[name])
            built, h = unit.register_row(w, fr, ring_n[name], name, const_k=0, kind='ring', u0=-4,
                                         u1=ring_n[name] * unit.PITCH + 3, out_lanes=True, out_dir=-1)
            art.floor(w, fr, -4, ring_n[name] * unit.PITCH + 3, -3, 16 + 2 * ring_n[name], h)
        return self

