"""Behavioural controller (Python) driving the redstone plant in the simulator.
Used to validate the plant and the tick protocol, and to measure latencies."""
import sys, random, time
from sim import *
import machine, ram

DIRS = {'E': (1, 0), 'S': (0, 1), 'W': (-1, 0), 'N': (0, -1)}
ENC = {'E': (0, 0), 'S': (1, 0), 'W': (0, 1), 'N': (1, 1)}      # (D0, D1)
DEC = {v: k for k, v in ENC.items()}
OPP = {'E': 'W', 'W': 'E', 'N': 'S', 'S': 'N'}


class Driver:
    def __init__(self, N, w=None, plant=None):
        self.N = N
        if w is None:
            w = World(); plant = machine.Plant(N).build(w)
            self.inp = {}
            for key, (z, x) in plant.lanes.items():
                if key[0] == 'TRUNK':
                    p = (x, -5, z - 1); w.solid((x, -6, z - 1), 'stone')
                else:
                    p = (x - 1, -1, z); w.solid((x - 1, -2, z), 'stone')
                w.solid(p, 'white_concrete', f'in:{key}'); self.inp[key] = p
            self.out = {}
            for name, (z, x) in plant.outs.items():
                if name.startswith('ANY'):
                    p = (x - 1, -1, z); w.solid((x - 1, -2, z), 'stone'); w.lamp(p, 'out:' + name)
                else:
                    p = (x, -5, z - 1); w.solid((x, -6, z - 1), 'stone'); w.lamp(p, 'out:' + name)
                self.out[name] = p
            w.finalize(); w.settle_initial()
        self.w, self.plant = w, plant
        self.state = {k: False for k in self.inp}
        self.t_rt = 0

    # ---- low level ----
    def lane(self, key, v):
        if self.state[key] == v: return
        self.state[key] = v
        self.w.swap(self.inp[key], Block('rblock') if v else Block('solid', 'white_concrete'))
    def run(self, rt): self.w.run(2 * rt); self.t_rt += rt
    def bus(self, name): return self.w.b[self.out[name]].lit

    # ---- signal groups ----
    def sig(self, name, v):
        P = self.lane
        if name == 'nRST':
            for r in ('SY', 'TY', 'HY', 'SX', 'TX', 'HX'): P((r, 'nRST'), v)
            for r in ('SX', 'SY'): P((r, 'P'), v); P((r, 'M'), v)
        elif name in ('selH', 'selT', 'selS'):
            for r in (name[3] + 'X', name[3] + 'Y'): P((r, 'sel'), v)
        elif name == 'nALL':
            P(('ALLX', 'nALL'), v); P(('ALLY', 'nALL'), v)
        elif name in ('STB', 'dO', 'dD0', 'dD1'):
            P(('TRUNK', name), v)
        else:
            P(name, v)

    def pulse(self, keys, width=10, after=6):
        for k in keys: self.lane(k, True)
        self.run(width)
        for k in keys: self.lane(k, False)
        self.run(after)

    def write(self, O, D0, D1, settle=40):
        """data lanes are inverted"""
        self.sig('dO', not O); self.sig('dD0', not D0); self.sig('dD1', not D1)
        self.run(8)
        self.sig('STB', True); self.run(10); self.sig('STB', False)
        self.run(settle)

    def shift(self, reg, d):
        """reg 'H' or 'T' or 'S'; d one of E S W N (ignored for S)"""
        if reg == 'S':
            keys1 = [('SX', 'phi1'), ('SY', 'phi1')]; keys2 = [('SX', 'phi2'), ('SY', 'phi2')]
            self.pulse(keys1); self.pulse(keys2); self.run(20); return
        row = reg + ('X' if d in 'EW' else 'Y')
        pm = 'P' if d in 'ES' else 'M'
        self.lane((row, pm), True); self.run(20)
        self.pulse([(row, 'phi1')]); self.pulse([(row, 'phi2')])
        self.lane((row, pm), False); self.run(20)

    def select(self, which):
        for s in ('selH', 'selT', 'selS'): self.sig(s, s[3] in which)

    def read(self, wait):
        self.run(wait)
        return self.bus('bO'), self.bus('bD0'), self.bus('bD1')

    # ---- game ops ----
    def restart(self, L):
        self.select('')
        self.sig('nALL', False); self.run(40)
        self.write(0, 0, 0)
        self.sig('nALL', True); self.run(20)
        self.sig('nRST', False); self.run(20)
        for row in ('HX', 'HY', 'TX', 'TY', 'SX', 'SY'):
            for l in ('P', 'M'):
                if row[0] != 'S': self.lane((row, l), False)
        ph1 = [(r, 'phi1') for r in ('HX', 'HY', 'TX', 'TY', 'SX', 'SY')]
        ph2 = [(r, 'phi2') for r in ('HX', 'HY', 'TX', 'TY', 'SX', 'SY')]
        self.pulse(ph1); self.pulse(ph2); self.run(10)
        self.sig('nRST', True); self.run(30)
        self.select('HTS'); self.run(L)
        self.write(1, 0, 0)
        self.select('H'); self.run(L)

    def tick(self, d, L, grow_hint=None):
        """one move; returns (eat, coll, wall)"""
        # W1: old head gets direction
        self.write(1, *ENC[d], settle=30)
        self.shift('H', d)
        o, d0, d1 = self.read(L)
        eat = d0 and not o
        if not eat:
            self.select('T')
            o2, t0, t1 = self.read(L)
            td = DEC[(t0, t1)]
            self.write(0, 0, 0)
            self.shift('T', td)
            self.select('H')
        o3, _, _ = self.read(L)
        anyx, anyy = self.bus('ANYX'), self.bus('ANYY')
        wall = not (anyx and anyy)
        coll = o3
        self.write(1, 0, 0)
        return eat, coll, wall

    def place_food(self, L, maxtries=400):
        self.select('S')
        for i in range(maxtries):
            o, _, _ = self.read(L)
            if not o:
                self.write(0, 1, 0)
                self.select('H'); self.run(L)
                return i
            self.shift('S', None)
        raise RuntimeError('no empty cell found')

    # ---- observe ----
    def board(self):
        """{(c,r): (O,D0,D1)} from latch X blocks"""
        out = {}
        for r in range(self.N):
            for c in range(self.N):
                vals = []
                for b, zb in ram.BITS.items():
                    vals.append(int(self.w.on((16 * c + 6, 1, 16 * r + zb))))
                out[(c, r)] = tuple(vals)
        return out
