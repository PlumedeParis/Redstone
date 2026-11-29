"""Board: NxN tiles + U-lanes + floor. Lanes for control signals flow east (+x) from a
driver at x = LANE_X0; bus lanes flow west and end at x = LANE_X0."""
from fabric import *
from tile import *

LANE_X0 = -2   # first lane element (driver side) in world x


def build_board(w, n, seed_cell=(0, 1), x0=0, z0=0):
    f = Fab(w)
    tiles = {}
    for r in range(n):
        for c in range(n):
            tiles[(c, r)] = build_tile(w, f, x0 + c*TW, z0 + r*TD, seed=((c, r) == seed_cell))
    # floor
    for x in range(x0, x0 + n*TW):
        for z in range(z0, z0 + n*TD):
            if (x, z) in f.floor_holes: continue
            p = (x, 0, z)
            if p not in w.b: w.solid(p, 'smooth_stone')
    # lanes
    lane_ends = {}
    xmax = x0 + n*TW - 1
    for r in range(n):
        for lz, name in LANES.items():
            z = z0 + r*TD + lz
            ev = sorted(x for (x, k) in f.lane_events.get(z, []))
            if name == 'RING':
                lane_ends[(r, name)] = build_ring_lane(w, z, x0, n, LANE_X0, xmax)
            else:
                lane_ends[(r, name)] = build_lane(w, z, ev, name in BUS, LANE_X0, xmax)
    return f, tiles, lane_ends


RING_REPS = {4: 2, 14: 2, 22: 4}     # local x -> delay ; tap P at local x=23 ; 8 rt per tile


def build_ring_lane(w, z, x0, n, xa, xb):
    for x in range(xa, xb + 1):
        lx = (x - x0) % TW if x >= x0 else None
        if lx == 23:
            w.solid((x, -1, z), 'lime_concrete', 'laneP')
        elif lx in RING_REPS:
            w.rep((x, -1, z), E, RING_REPS[lx], 'ringR')
        else:
            w.dust((x, -1, z), 'ring')
        w.solid((x, -2, z), 'stone')
    return (xa, -1, z)


def build_lane(w, z, events, bus, xa, xb):
    """xa..xb inclusive. control: signal enters at xa flowing east.
    bus: signal flows west, exits at xa."""
    kind = {}
    for x in events:
        kind[x] = 'P'
    step = -1 if bus else 1
    for x in events:
        rx = x - step          # repeater before P (upstream side)
        if rx in kind and kind[rx] == 'P':
            raise ValueError(f'lane z={z}: adjacent events at {x}')
        kind[rx] = 'R'
        if bus:                # injected P is only weakly powered: read it with a repeater
            dx = x + step
            if dx in kind and kind[dx] == 'P':
                raise ValueError(f'lane z={z}: adjacent events at {x}')
            kind[dx] = 'R'
    # fill with dust, insert repeaters so no dust run > 13
    xs = range(xa, xb + 1) if not bus else range(xb, xa - 1, -1)
    run = 0
    order = list(xs)
    for i, x in enumerate(order):
        if x in kind:
            run = 0 if kind[x] == 'R' else run
            if kind[x] == 'P': run = 0
            continue
        run += 1
        if run > 12:
            # place a repeater here if next isn't a P
            nxt = order[i+1] if i+1 < len(order) else None
            if nxt is None or kind.get(nxt) != 'P':
                kind[x] = 'R'; run = 0; continue
        kind[x] = 'D'
    d = W if bus else E
    for x, k in kind.items():
        if k == 'P': w.solid((x, -1, z), 'lime_concrete', 'laneP')
        elif k == 'R': w.rep((x, -1, z), d, 1, 'laneR')
        else: w.dust((x, -1, z), 'lane')
        w.solid((x, -2, z), 'stone')
    return (xa, -1, z)


if __name__ == '__main__':
    from render import render
    w = World()
    f, tiles, ends = build_board(w, 1, seed_cell=(0, 0))
    print(render(w, -1, -2, TW-1, 0, TD-1))
