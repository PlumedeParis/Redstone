"""ASCII-art layout compiler for redstone gadgets.

A gadget is drawn as one character grid per y-layer.  Local axes: u = column
(left->right), v = row (top->bottom).  A Frame maps local (u, y, v) to world
coordinates; frames can be translated and mirrored (swap u<->x / v<->z).

Characters
  ' ' '.'      empty
  '#'          solid block (white concrete)      'g'  glass
  '+'          redstone dust
  '>' '<' '^' 'v'   repeater pointing +u / -u / -v / +v   (delay 1)
  '}' '{' 'A' 'V'   comparator (subtract) pointing +u / -u / -v / +v
  ']' '[' 'M' 'W'   comparator (compare)  pointing +u / -u / -v / +v
  'e' 'w' 'n' 's'   wall torch pointing +u / -u / -v / +v (attached to the block behind it)
  'i'          standing torch
  'K'          lane tap  (solid at y=1 over a lane row; torch at y=0)   [layer 1 only]
  'J'          lane injection block (solid; dust at y=0)                [layer 1 only]
  'L'          redstone lamp
  'B'          stone button (attached as given by `attach` option)
Repeater delays / labels can be overridden per position with dicts.
"""
from sim import *

U_ = (1, 0, 0); V_ = (0, 0, 1)


class Frame:
    """local (u,y,v) -> world.  mirror=True swaps the horizontal axes (u->z, v->x)."""
    def __init__(self, ox=0, oz=0, mirror=False, flipu=False, flipv=False, oy=0):
        self.ox, self.oz, self.mirror, self.flipu, self.flipv = ox, oz, mirror, flipu, flipv
        self.oy = oy
    def P(self, u, y, v):
        if self.flipu: u = -u
        if self.flipv: v = -v
        y += self.oy
        if self.mirror: return (self.ox + v, y, self.oz + u)
        return (self.ox + u, y, self.oz + v)
    def D(self, d):
        """local direction (du,dy,dv) -> world direction"""
        du, dy, dv = d
        if self.flipu: du = -du
        if self.flipv: dv = -dv
        if self.mirror: return (dv, dy, du)
        return (du, dy, dv)
    def sub(self, du, dv):
        """child frame translated by local (du, dv)"""
        f = Frame(self.ox, self.oz, self.mirror, self.flipu, self.flipv, self.oy)
        x, _, z = self.P(du, 0, dv)
        f.ox, f.oz = x, z
        # translation already applied; reset flips relative to new origin
        return f


LU, LV = (1, 0, 0), (0, 0, 1)
DIRS = {'>': (1, 0, 0), '<': (-1, 0, 0), '^': (0, 0, -1), 'v': (0, 0, 1),
        '}': (1, 0, 0), '{': (-1, 0, 0), 'A': (0, 0, -1), 'V': (0, 0, 1),
        ']': (1, 0, 0), '[': (-1, 0, 0), 'M': (0, 0, -1), 'W': (0, 0, 1),
        'e': (1, 0, 0), 'w': (-1, 0, 0), 'n': (0, 0, -1), 's': (0, 0, 1)}


class Lanes:
    """lane registry (lanes live at y=-1, run along local u).  Events per lane row:
    ('tap'|'inj', u).  Built later by build()."""
    def __init__(self):
        self.ev = {}       # v -> list of (u, kind, label)
    def add(self, v, u, kind, label=None):
        self.ev.setdefault(v, []).append((u, kind, label))


def place(w, frame, layers, lanes=None, delays=None, labels=None, prefix='', mats=None, attach=None):
    """layers: {y: [row strings]}.  returns dict label->world pos"""
    delays = delays or {}; labels = labels or {}; mats = mats or {}; attach = attach or {}
    named = {}
    for y, rows in layers.items():
        for v, row in enumerate(rows):
            for u, ch in enumerate(row):
                if ch in ' .': continue
                lab = labels.get((u, v, y)) or labels.get((u, v))
                lab = (prefix + lab) if lab else None
                p = frame.P(u, y, v)
                if ch == '#':
                    w.solid(p, mats.get((u, v, y), 'white_concrete'), lab)
                elif ch == 'g':
                    w.glass(p, label=lab)
                elif ch == '+':
                    w.dust(p, lab)
                elif ch in '><^v':
                    w.rep(p, frame.D(DIRS[ch]), delays.get((u, v, y), delays.get((u, v), 1)), lab)
                elif ch in '}{AV':
                    w.cmp(p, frame.D(DIRS[ch]), lab, 'subtract')
                elif ch in '][MW':
                    w.cmp(p, frame.D(DIRS[ch]), lab, 'compare')
                elif ch in 'ewns':
                    w.wtorch(p, frame.D(DIRS[ch]), lab)
                elif ch == 'i':
                    w.torch(p, lab)
                elif ch == 'L':
                    w.lamp(p, lab)
                elif ch == 'B':
                    a = attach.get((u, v), (0, -1, 0))
                    w.button(p, frame.D(a), lab)
                elif ch == 'K':
                    assert y == 1 and lanes is not None, f'K at {(u,v,y)}'
                    lanes.add(v, u, 'tap', lab)
                    w.torch(frame.P(u, 0, v), 'tap:' + (lab or ''))
                    w.solid(p, mats.get((u, v, y), 'lime_concrete'), lab)
                elif ch == 'J':
                    assert y == 1 and lanes is not None, f'J at {(u,v,y)}'
                    lanes.add(v, u, 'inj', lab)
                    w.dust(frame.P(u, 0, v), 'inj:' + (lab or ''))
                    w.solid(p, mats.get((u, v, y), 'white_concrete'), lab)
                else:
                    raise ValueError(f'unknown char {ch!r} at {(u, v, y)}')
                if lab: named[lab] = p
    return named


def floor(w, frame, u0, u1, v0, v1, holes, y=0, mat='smooth_stone'):
    """solid floor at y=0 except at holes (set of world (x,z))"""
    for u in range(u0, u1 + 1):
        for v in range(v0, v1 + 1):
            p = frame.P(u, y, v)
            if (p[0], p[2]) in holes: continue
            if p not in w.b: w.solid(p, mat)


def build_lane(w, frame, v, events, direction, u0, u1, maxrun=14, segments=None, label='lane', skip=()):
    """lane at local row v (y=-1) from u0..u1.
    events: list of (u, kind) with kind 'tap' or 'inj'.
    direction: +1 (flows +u) or -1.
    segments: None = one continuous lane over u0..u1; otherwise list of (ua, ub) inclusive
      spans that are built (gaps are left empty: used for segmented neighbour links)."""
    kind = {}
    evu = sorted(set(u for u, k in events))
    evk = {u: k for u, k in events}
    for u in evu: kind[u] = 'P'
    step = direction
    for u in evu:
        k = evk[u]
        rx = u - step       # feeding repeater (upstream)
        if k == 'tap' or k == 'inj':
            if kind.get(rx) == 'P': raise ValueError(f'lane v={v}: adjacent events at {u}')
            if kind.get(rx) != 'P': kind[rx] = 'R'
        if k in ('inj', 'src'):
            dx = u + step   # reading repeater (downstream)
            if kind.get(dx) == 'P': raise ValueError(f'lane v={v}: adjacent events at {u}')
            kind[dx] = 'R'
    spans = segments or [(u0, u1)]
    placed = {}
    for (ua, ub) in spans:
        order = list(range(ua, ub + 1)) if step > 0 else list(range(ub, ua - 1, -1))
        run = 0
        for i, u in enumerate(order):
            if u in kind:
                placed[u] = kind[u]; run = 0; continue
            run += 1
            nxt = order[i+1] if i + 1 < len(order) else None
            if run > maxrun and (nxt is None or kind.get(nxt) != 'P'):
                placed[u] = 'R'; run = 0; continue
            placed[u] = 'D'
    d = frame.D((step, 0, 0))
    for u, k in placed.items():
        if u in skip: continue
        p = frame.P(u, -1, v)
        if k == 'P': w.solid(p, 'lime_concrete', label + 'P')
        elif k == 'R': w.rep(p, d, 1, label + 'R')
        else: w.dust(p, label)
        w.solid(frame.P(u, -2, v), 'stone')
    return placed
