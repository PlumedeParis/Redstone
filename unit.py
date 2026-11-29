"""Coordinate units: one-hot shift registers H (head), T (tail), S (food scan) that
drive the board's select lines.

A *register row* is a row of N stages (pitch 16 along local u).  Stage k holds one
bit; the token moves +u (P) or -u (M) on a two-phase clock (phi1: master loads,
phi2: slave loads).  Local lane rows (y=-1, along u):
   -2 nRST   0 Elink(+u, segmented)   2 P   4 Wlink(-u, segmented)   6 M
    8 phi1  10 phi2   12 sel   14 ANY (head rows only, bus to controller)
Lane polarity: a tap gives NOT(lane) at y=1.

stage logic
   X1 = Ein AND P   : Z1 tap(Elink) <- rep <- K tap(P) ; wall torch on Z1
   X2 = Win AND M   : Z2 tap(Wlink) <- rep <- K tap(M) ; wall torch on Z2
   G  = X1 OR X2 (OR RST for the reset-constant stage)  : dust column u=6
   master DRm (lock = NOT phi1), slave DRs (lock = NOT phi2), output Sk
   Sk -> Elink inj (u=10) , Wlink inj (u=2), comparator(sel) -> stair -> column line
The column line is overhead dust at u=9, y=3, flowing +v (toward the board).
"""
from sim import *
import art

PITCH = 16
LINE_U = 9
ROWS = {'nRST': -2, 'Elink': 0, 'P': 2, 'Wlink': 4, 'M': 6, 'phi1': 8, 'phi2': 10, 'sel': 12, 'ANY': 14}


def stage(w, fr, lanes, k, tag, const=False, ein=True, win=True, eout=True, wout=True, anyout=False,
          out_row=None):
    """one stage at frame fr (local origin = stage origin)"""
    L = lambda u, v, y=1: fr.P(u, y, v)
    D = fr.D
    t = f'{tag}{k}.'
    def tap(u, v, lab):
        lanes.add(v, u, 'tap', t + lab)
        w.torch(L(u, v, 0), 'tap:' + t + lab)
        w.solid(L(u, v), 'lime_concrete', t + lab)
    def inj(u, v, lab):
        lanes.add(v, u, 'inj', t + lab)
        w.dust(L(u, v, 0), 'inj:' + t + lab)
        w.solid(L(u, v), 'white_concrete', t + lab)
    def rep(u, v, d, lab): w.rep(L(u, v), D(d), 1, t + lab)
    def blk(u, v, lab): w.solid(L(u, v), 'white_concrete', t + lab)
    def dust(u, v, lab, y=1): w.dust(L(u, v, y), t + lab)
    UP, DN, RT, LF = (0, 0, -1), (0, 0, 1), (1, 0, 0), (-1, 0, 0)
    # ---- reset constant ----
    if const:
        tap(6, -2, 'RST')
        rep(6, -1, DN, 'RSTr')
    # ---- X1 = Ein & P ----
    if ein:
        tap(4, 0, 'Z1')
        rep(4, 1, UP, 'nP')
        tap(4, 2, 'KP')
        w.wtorch(L(5, 0), D(RT), t + 'X1')
    # ---- X2 = Win & M ----
    if win:
        tap(4, 4, 'Z2')
        rep(4, 5, UP, 'nM')
        tap(4, 6, 'KM')
        w.wtorch(L(5, 4), D(RT), t + 'X2')
    # ---- G column ----
    for v in range(0, 8): dust(6, v, 'G')
    # ---- master / slave ----
    rep(6, 8, DN, 'DRm'); rep(7, 8, LF, 'LRm'); tap(8, 8, 'K1')
    blk(6, 9, 'M')
    rep(6, 10, DN, 'DRs'); rep(7, 10, LF, 'LRs'); tap(8, 10, 'K2')
    blk(6, 11, 'S')
    # ---- outputs to neighbours ----
    if eout or anyout:
        for u in (7, 8, 9): rep(u, 11, RT, 'Eo')
        blk(10, 11, 'Eoc')
    if eout:
        for v in range(10, 0, -1): rep(10, v, UP, 'Eo')
        inj(10, 0, 'JE')
    if anyout:
        rep(11, 11, RT, 'Ao'); rep(12, 11, RT, 'Ao'); blk(13, 11, 'Aoc')
        rep(13, 12, DN, 'Ao'); rep(13, 13, DN, 'Ao'); inj(13, 14, 'JA')
    if wout:
        for u in (5, 4, 3): rep(u, 11, LF, 'Wo')
        blk(2, 11, 'Woc')
        for v in range(10, 4, -1): rep(2, v, UP, 'Wo')
        inj(2, 4, 'JW')
    # ---- select gate -> column line ----
    tap(4, 12, 'Ksel')
    dust(5, 12, 'nsel')
    w.cmp(L(6, 12), D(DN), t + 'Cmux', 'subtract')
    blk(6, 13, 'O')
    if out_row is None:
        dust(7, 13, 'stair')
        blk(8, 13, 'stairB'); dust(8, 13, 'stair', y=2)
    else:
        # output on its own lane (row out_row) instead of the column line
        for v in range(14, out_row): rep(6, v, DN, 'Oo')
        inj(6, out_row, 'JO')


def all_stage(w, fr, lanes, k, tag):
    """ALL row stage: tap of nALL lane at row 0 -> stair into the column line"""
    L = lambda u, v, y=1: fr.P(u, y, v)
    t = f'{tag}{k}.'
    lanes.add(0, 6, 'tap', t + 'KALL')
    w.torch(L(6, 0, 0), 'tap:' + t + 'KALL')
    w.solid(L(6, 0), 'lime_concrete', t + 'KALL')
    w.dust(L(7, 0), t + 'stair')
    w.solid(L(8, 0), 'white_concrete', t + 'stairB'); w.dust(L(8, 0, 2), t + 'stair')


def register_row(w, fr, n, tag, const_k=None, kind='bidir', ctrl_dir=+1, u0=-4, u1=None,
                 anyout=False, out_lanes=False, out_dir=+1):
    """build n stages + their lanes.  kind: 'bidir' (H/T) or 'ring' (S).
    ctrl_dir: direction the control lanes flow (+1: from low u).  returns lanes dict"""
    lanes = art.Lanes()
    for k in range(n):
        sf = fr.sub(k * PITCH, 0)
        if kind == 'bidir':
            stage(w, sf, lanes, k, tag, const=(k == const_k), ein=(k > 0), win=(k < n - 1),
                  eout=(k < n - 1), wout=(k > 0), anyout=anyout)
        else:   # ring: shift +u, wrap n-1 -> 0 through the Wlink row
            stage(w, sf, lanes, k, tag, const=(k == const_k), ein=(k > 0), win=(k == 0),
                  eout=(k < n - 1), wout=(k == n - 1), anyout=anyout,
                  out_row=(16 + 2 * k) if out_lanes else None)
    # lanes: events were registered in stage-local u; convert to row-local u
    if u1 is None: u1 = n * PITCH + 3
    built = {}
    for name, v in ROWS.items():
        evs = []
        for (u, kd, lab) in lanes.ev.get(v, []):
            # lab is '{tag}{k}.x' ; recover k
            k = int(lab[len(tag):].split('.')[0])
            evs.append((k * PITCH + u, kd))
        if name == 'Elink':
            segs = []
            for k in range(n):
                src = k * PITCH + 10
                dst = (k + 1) * PITCH + 4
                if k < n - 1: segs.append((src, dst))
            if segs: built[name] = art.build_lane(w, fr, v, evs, +1, u0, u1, segments=segs, label=f'{tag}Elink')
        elif name == 'Wlink':
            segs = []
            if kind == 'bidir':
                for k in range(1, n):
                    segs.append(((k - 1) * PITCH + 4, k * PITCH + 2))
            else:
                segs.append((4, (n - 1) * PITCH + 2))
            if segs: built[name] = art.build_lane(w, fr, v, evs, -1, u0, u1, segments=segs, label=f'{tag}Wlink')
        elif name == 'ANY':
            if evs: built[name] = art.build_lane(w, fr, v, evs, -1, u0, u1, label=f'{tag}ANY')
        elif name == 'nRST':
            if evs: built[name] = art.build_lane(w, fr, v, evs, ctrl_dir, u0, u1, label=f'{tag}nRST')
        else:
            built[name] = art.build_lane(w, fr, v, evs, ctrl_dir, u0, u1, label=f'{tag}{name}')
    if out_lanes:
        for k in range(n):
            v = 16 + 2 * k
            if out_dir > 0:
                built[f'OUT{k}'] = art.build_lane(w, fr, v, [(k * PITCH + 6, 'inj')], +1, k * PITCH + 6, u1,
                                                  segments=[(k * PITCH + 6, u1)], label=f'{tag}OUT{k}')
            else:
                built[f'OUT{k}'] = art.build_lane(w, fr, v, [(k * PITCH + 6, 'inj')], -1, u0, k * PITCH + 6,
                                                  segments=[(u0, k * PITCH + 6)], label=f'{tag}OUT{k}')
    holes = set()
    for v, evs in lanes.ev.items():
        for (u, kd, lab) in evs:
            k = int(lab[len(tag):].split('.')[0])
            p = fr.P(k * PITCH + u, 0, v)
            holes.add((p[0], p[2]))
    return built, holes


def column_line(w, fr, u, v0, v1, joins=(), maxrun=12, label='col'):
    """overhead dust at local (u, 3, v) for v0..v1 flowing +v on glass supports.
    joins: v rows where stairs feed in (kept as dust; a repeater follows each join)."""
    joins = set(joins)
    d = fr.D((0, 0, 1))
    run = 0
    for v in range(v0, v1 + 1):
        w.glass(fr.P(u, 2, v))
        p3 = fr.P(u, 3, v)
        if v not in joins and (run >= maxrun or (v - 1) in joins):
            w.rep(p3, d, 1, label + 'R'); run = 0
        else:
            w.dust(p3, label); run += 1
