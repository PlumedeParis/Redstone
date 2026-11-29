"""Board of v2 tiles + lanes (y=-1) + scanner ring lanes (y=-4)."""
from fabric import *
from tile2 import *

LANE_X0 = -2
RING_REPS = {4: 2, 14: 2, RING_X - 1: 4}    # 8 rt per tile


def build_lane(w, z, events, bus, xa, xb):
    kind = {}
    for x in events: kind[x] = 'P'
    step = -1 if bus else 1
    for x in events:
        rx = x - step
        if kind.get(rx) == 'P': raise ValueError(f'lane z={z}: adjacent events at {x}')
        kind[rx] = 'R'
        if bus:
            dx = x + step
            if kind.get(dx) == 'P': raise ValueError(f'lane z={z}: adjacent events at {x}')
            kind[dx] = 'R'
    order = list(range(xa, xb + 1)) if not bus else list(range(xb, xa - 1, -1))
    run = 0
    for i, x in enumerate(order):
        if x in kind:
            run = 0; continue
        run += 1
        nxt = order[i+1] if i+1 < len(order) else None
        if run > 12 and (nxt is None or kind.get(nxt) != 'P'):
            kind[x] = 'R'; run = 0; continue
        kind[x] = 'D'
    d = W if bus else E
    for x, k in kind.items():
        if k == 'P': w.solid((x, -1, z), 'lime_concrete', 'laneP')
        elif k == 'R': w.rep((x, -1, z), d, 1, 'laneR')
        else: w.dust((x, -1, z), 'lane')
        w.solid((x, -2, z), 'stone')


def build_ring_row(w, z, x0, n, xa, xb):
    """eastward ring lane at y=-4 under row z (pillar P4 blocks already placed by tiles)"""
    for x in range(xa, xb + 1):
        p = (x, -4, z)
        lx = (x - x0) % TW if x >= x0 else None
        if p in w.b:      # pillar block
            pass
        elif lx in RING_REPS:
            w.rep(p, E, RING_REPS[lx], 'ringR')
        else:
            w.dust(p, 'ring')
        w.solid((x, -5, z), 'stone')


def build_board(w, n, seed_cell=(0, 1), x0=0, z0=0):
    f = Fab(w)
    tiles = {}
    for r in range(n):
        for c in range(n):
            tiles[(c, r)] = build_tile(w, f, x0 + c*TW, z0 + r*TD, seed=((c, r) == seed_cell))
    for x in range(x0, x0 + n*TW):
        for z in range(z0, z0 + n*TD):
            if (x, z) in f.floor_holes: continue
            p = (x, 0, z)
            if p not in w.b: w.solid(p, 'smooth_stone')
    xmax = x0 + n*TW - 1
    for r in range(n):
        for lz, name in LANES.items():
            z = z0 + r*TD + lz
            ev = sorted(x for (x, k) in f.lane_events.get(z, []))
            build_lane(w, z, ev, name in BUS, LANE_X0, xmax)
    return f, tiles
