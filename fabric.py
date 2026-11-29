"""Construction helpers for the 3-level fabric used by the Snake machine.
 y=-2 : lane supports        y=-1 : U lanes (global signals, run along +x)
 y= 0 : floor (holes for taps / bus injections)
 y= 1 : layer A (logic + repeater wiring)
 y= 2 : overhead supports (glass, solid only where an overhead line descends)
 y= 3 : overhead dust wiring
 y= 4/5 : display towers / lamps
"""
from sim import *

class Fab:
    def __init__(self, w):
        self.w = w
        self.lane_events = defaultdict(list)   # z -> [(x, kind)]  kind: 'tap'|'inj'
        self.floor_holes = set()

    # ---- layer A ----
    def blk(self, x, z, label=None, mat='white_concrete'):
        return self.w.solid((x, 1, z), mat, label)
    def rep(self, x, z, d, delay=1, label=None):
        return self.w.rep((x, 1, z), d, delay, label)
    def reps(self, x, z, d, n, delay=1, label=None):
        for i in range(n):
            self.w.rep((x + d[0]*i, 1, z + d[2]*i), d, delay, label)
        return (x + d[0]*n, z + d[2]*n)
    def wt(self, x, z, facing, label=None):
        return self.w.wtorch((x, 1, z), facing, label)

    # ---- lanes ----
    def tap(self, x, z, label=None, mat='lime_concrete'):
        """gate block at (x,1,z) driven from below by NOT(lane z)"""
        self.lane_events[z].append((x, 'tap'))
        self.floor_holes.add((x, z))
        self.w.torch((x, 0, z), label=f'tap:{label}')
        return self.w.solid((x, 1, z), mat, label)
    def inj_torch(self, x, z, facing, label=None):
        """wall torch at (x,1,z) whose signal is OR'ed into bus lane z"""
        self.lane_events[z].append((x, 'inj'))
        self.floor_holes.add((x, z))
        self.w.dust((x, 0, z), label=f'inj:{label}')
        return self.w.wtorch((x, 1, z), facing, label)
    def inj_block(self, x, z, label=None):
        """solid block at (x,1,z) (strongly powered by caller) OR'ed into bus lane z"""
        self.lane_events[z].append((x, 'inj'))
        self.floor_holes.add((x, z))
        self.w.dust((x, 0, z), label=f'inj:{label}')
        return self.w.solid((x, 1, z), 'white_concrete', label)

    # ---- overhead ----
    def ov(self, x, z, support='glass', label=None):
        if support == 'glass':
            self.w.glass((x, 2, z))
        else:
            self.w.solid((x, 2, z), 'gray_concrete')
        return self.w.dust((x, 3, z), label)
    def ovpath(self, pts, label=None, solid_at=()):
        for (x, z) in pts:
            self.ov(x, z, 'solid' if (x, z) in solid_at else 'glass', label)
    def topdust(self, x, z, label=None):
        """dust on top of the layer-A block at (x,1,z): riser source or tap target"""
        return self.w.dust((x, 2, z), label)
    def ovrep(self, x, z, d, label=None):
        self.w.glass((x, 2, z))
        return self.w.rep((x, 3, z), d, 1, label)

def line(a, b):
    """inclusive straight list of (x,z) from a to b"""
    (x0, z0), (x1, z1) = a, b
    pts = []
    if x0 == x1:
        s = 1 if z1 >= z0 else -1
        for z in range(z0, z1 + s, s): pts.append((x0, z))
    else:
        assert z0 == z1
        s = 1 if x1 >= x0 else -1
        for x in range(x0, x1 + s, s): pts.append((x, z0))
    return pts

def poly(*corners):
    pts = []
    for i in range(len(corners) - 1):
        seg = line(corners[i], corners[i+1])
        if pts: seg = seg[1:]
        pts += seg
    return pts
