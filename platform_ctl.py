"""Player platform with the five control buttons.

The platform floor is at y = P (the player stands at y = P+1, south of the score display,
looking north).  Each button sits on top of its block B0; the press is carried straight
down by a 2-wide wall-torch zigzag (one inversion per 2 blocks, 26 stages, so the bottom
dust is non-inverted) to a dust at (xb, -1, z): the end of a plant lane feeding the
controller's input stair at x = xb-1 (E is jogged two rows south first).

zigzag (column c0 = xb, c1 = xb+1), stage k = 1..26 at height h_k = P - 2(k-1):
   wall torch W_k at (c_k, h_k) attached to B_{k-1} at (c_{k-1}, h_k)
   dust D_k at (c_k, h_k - 1) on block B_k at (c_k, h_k - 2)
   c_k = c1 for odd k, c0 for even k;  B_0 = (c0, P) under the button.
"""
from sim import *

P = 50
STAGES = 26          # P = 2*STAGES - 2 puts D_26 at y = -1


class Platform:
    def __init__(self, x0=60, z0=262):
        self.x0, self.z0 = x0, z0
        x, z = x0, z0
        # button: (column x, column z, lane row)
        self.btn = {'BN': (x, z - 2, z - 2), 'BW': (x - 2, z, z), 'BS': (x, z + 2, z + 2),
                    'BE': (x + 2, z, z + 4), 'BR': (x + 6, z + 6, z + 6)}
        self.rows = {b: r for b, (_, _, r) in self.btn.items()}

    def ports(self):
        """button -> (row, src): the controller input stair starts at src (lane end src+1)"""
        out = {}
        for b, (xb, zb, r) in self.btn.items():
            out[b] = (r, (self.x0 + 1) if b == 'BE' else xb - 1)
        return out

    def button_pos(self, b):
        xb, zb, r = self.btn[b]
        return (xb, P + 1, zb)

    def build(self, w):
        own = set()
        for b, (xb, zb, r) in self.btn.items():
            c = (xb, xb + 1)
            w.solid((xb, P, zb), 'polished_andesite', f'pf:{b}.B0'); own.add((xb, P, zb))
            w.button((xb, P + 1, zb), D, f'btn:{b}')
            for k in range(1, STAGES + 1):
                h = P - 2 * (k - 1)
                ck = c[1] if k % 2 else c[0]
                cp = c[0] if k % 2 else c[1]
                face = (1, 0, 0) if k % 2 else (-1, 0, 0)
                assert (cp, h, zb) in own
                w.wtorch((ck, h, zb), face, f'pf:{b}.W{k}')
                w.dust((ck, h - 1, zb), f'pf:{b}.D{k}')
                w.solid((ck, h - 2, zb), 'stone' if k == STAGES else 'polished_andesite', f'pf:{b}.B{k}')
                own |= {(ck, h, zb), (ck, h - 1, zb), (ck, h - 2, zb)}
            assert (xb, -1, zb) in own
            if b == 'BE':
                for dz in range(1, 5):
                    w.dust((xb, -1, zb + dz), f'pf:{b}.jog'); w.solid((xb, -2, zb + dz), 'stone')
                    own |= {(xb, -1, zb + dz), (xb, -2, zb + dz)}
        # platform floor (glass, so the zigzags stay visible) and a low rim
        x0, z0 = self.x0, self.z0
        for x in range(x0 - 12, x0 + 13):
            for z in range(z0 - 8, z0 + 12):
                p = (x, P, z)
                if p in own or p in w.b: continue
                edge = x in (x0 - 12, x0 + 12) or z in (z0 - 8, z0 + 11)
                w.solid(p, 'smooth_stone' if edge else 'white_stained_glass') if edge else w.glass(p, 'white_stained_glass')
                if edge: w.glass((x, P + 1, z), 'glass')
        self.own = own
        return self
