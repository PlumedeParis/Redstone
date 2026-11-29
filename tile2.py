"""Snake board cell, version 2 (fast overhead-dust links). Local x 0..TW-1, z 0..TD-1."""
from fabric import *

TW, TD = 32, 44
LANES = {
    8: 'MDE', 10: 'MDN', 14: 'PHS', 16: 'PHM', 18: 'PTM', 20: 'PTS', 22: 'MDW',
    24: 'PTM', 26: 'PHS', 28: 'COLL', 30: 'EAT', 32: 'MDS', 34: 'NR', 36: 'NR',
    38: 'PFP', 42: 'ANYF',
}
# several signals have more than one lane row per tile (PTM, PHS, NR)
BUS = {'EAT', 'COLL', 'ANYF'}
RING_Z = 40          # ring runs at y=-4 under this row; pillar at local x=RING_X
RING_X = 24
DISPLAY_O = (20, 38)
DISPLAY_F = (25, 40)


class TB:
    def __init__(self, w, f, ox, oz):
        self.w, self.f, self.ox, self.oz = w, f, ox, oz
    def blk(self, x, z, lab=None, mat='white_concrete'): return self.f.blk(self.ox+x, self.oz+z, lab, mat)
    def rep(self, x, z, d, delay=1, lab=None): return self.f.rep(self.ox+x, self.oz+z, d, delay, lab)
    def reps(self, x, z, d, n, lab=None): return self.f.reps(self.ox+x, self.oz+z, d, n, 1, lab)
    def wt(self, x, z, fc, lab=None): return self.f.wt(self.ox+x, self.oz+z, fc, lab)
    def tap(self, x, z, lab=None): return self.f.tap(self.ox+x, self.oz+z, lab)
    def inj_torch(self, x, z, fc, lab=None): return self.f.inj_torch(self.ox+x, self.oz+z, fc, lab)
    def inj_block(self, x, z, lab=None): return self.f.inj_block(self.ox+x, self.oz+z, lab)
    def ov(self, x, z, sup='glass', lab=None): return self.f.ov(self.ox+x, self.oz+z, sup, lab)
    def top(self, x, z, lab=None): return self.f.topdust(self.ox+x, self.oz+z, lab)
    def ovrep(self, x, z, d, lab=None): return self.f.ovrep(self.ox+x, self.oz+z, d, lab)
    def dust(self, x, z, lab=None): return self.w.dust((self.ox+x, 1, self.oz+z), lab)
    def dline(self, pts, lab=None):
        for (x, z) in pts: self.dust(x, z, lab)
    def ovp(self, pts, lab=None, solid=(), reps=None):
        reps = reps or {}
        for (x, z) in pts:
            if (x, z) in reps: self.ovrep(x, z, reps[(x, z)], lab)
            else: self.ov(x, z, 'solid' if (x, z) in solid else 'glass', lab)
    def raw(self, x, y, z): return (self.ox+x, y, self.oz+z)
    def upriser(self, x, z, lab):
        """solid block above a torch at (x,1,z) with dust on it (overhead start)"""
        self.w.solid(self.raw(x, 2, z), 'gray_concrete', lab + 'up'); self.w.dust(self.raw(x, 3, z), lab)


def rs_latch(t, ox, oz, tag, b_tap=False, mirror=False):
    """RS NOR latch.  normal:  A=(ox+1,oz) set-gate, B=(ox+4,oz+2) reset-gate,
    nQ=(ox+4,oz) Q=(ox+1,oz+2).  mirror: x flipped (A=(ox+4,oz), B=(ox+1,oz+2),
    nQ=(ox+1,oz), Q=(ox+4,oz+2))."""
    if not mirror:
        xa, xt, xr, xb, dE = ox+1, ox+2, ox+3, ox+4, E
    else:
        xa, xt, xr, xb, dE = ox+4, ox+3, ox+2, ox+1, W
    dW = neg(dE)
    t.blk(xa, oz, f'{tag}.A')
    t.wt(xt, oz, dE, f'{tag}.tA')
    t.rep(xr, oz, dE, lab=f'{tag}.rA')
    t.blk(xb, oz, f'{tag}.nQ')
    t.rep(xb, oz+1, S, lab=f'{tag}.r41')
    if b_tap: t.tap(xb, oz+2, f'{tag}.B')
    else: t.blk(xb, oz+2, f'{tag}.B')
    t.wt(xr, oz+2, dW, f'{tag}.tB')
    t.rep(xt, oz+2, dW, lab=f'{tag}.rB')
    t.blk(xa, oz+2, f'{tag}.Q')
    t.rep(xa, oz+1, N, lab=f'{tag}.r11')
    return dict(A=(xa, oz), B=(xb, oz+2), nQ=(xb, oz), Q=(xa, oz+2))


def tower(t, x, z, tag):
    w = t.w
    w.torch(t.raw(x, 2, z), f'{tag}.t2')
    w.solid(t.raw(x, 3, z), 'black_concrete', f'{tag}.b3')
    w.torch(t.raw(x, 4, z), f'{tag}.t4')
    w.lamp(t.raw(x, 5, z), f'{tag}.L')
    for d in HOR:
        w.lamp(t.raw(x+d[0], 5, z+d[2]), f'{tag}.L')


def build_tile(w, f, ox, oz, seed=False):
    t = TB(w, f, ox, oz)
    # ======== CORE ========
    t.wt(13, 12, N, 'nH')
    t.blk(13, 13, 'HsO'); t.rep(13, 14, N, lab='Hs'); t.blk(13, 15, 'HmO'); t.rep(13, 16, N, lab='Hm')
    t.blk(13, 17, 'XD', 'red_concrete')
    t.rep(13, 18, S, lab='Tm'); t.blk(13, 19, 'TmO'); t.rep(13, 20, S, lab='Ts'); t.blk(13, 21, 'TsO')
    t.wt(13, 22, S, 'nT')
    for r in (14, 16, 18, 20):
        t.rep(12, r, E, lab=f'lock{r}')
        t.tap(11, r, f'Q{r}')
    t.top(13, 17, 'XI')
    # overhead link columns: 12 southbound, 14 northbound
    t.ovp(line((12, 0), (12, 17)), 'XI', solid={(12, 17)}, reps={(12, 5): S})
    t.ovp(line((14, 17), (14, 43)), 'XI', solid={(14, 17)}, reps={(14, 32): N, (14, 22): N})
    # eastbound link row 6 (west part incoming) merges into column 12
    t.ovp(line((0, 6), (10, 6)), 'XI'); t.ovrep(11, 6, E, 'XI')
    # westbound link row 20 (east part incoming) merges into column 14
    t.ovp(line((31, 20), (21, 20)), 'XI'); t.ovrep(20, 20, W, 'XI'); t.ovp(line((19, 20), (15, 20)), 'XI')
    if seed:
        t.tap(10, 36, 'Rseed'); t.top(10, 36, 'Rseed')
        t.ovp(line((10, 35), (10, 26)), 'Rseed'); t.ovrep(10, 25, N, 'Rseed')
        t.ovp(line((10, 24), (10, 15)), 'Rseed'); t.ov(11, 15, 'glass', 'Rseed')

    # ======== head/tail token gates (west) ========
    t.rep(12, 12, W, lab='nH'); t.rep(11, 12, W, lab='nH'); t.rep(10, 12, W, lab='nH'); t.blk(9, 12, 'nHc')
    t.reps(9, 13, S, 3, 'nH')
    t.rep(10, 16, W, lab='nPHM'); t.blk(9, 16, 'YA'); t.wt(8, 16, W, 'A')
    t.rep(7, 16, W, lab='A'); t.blk(6, 16, 'Ac'); t.rep(6, 17, S, lab='A')
    t.rep(12, 22, W, lab='nT'); t.rep(11, 22, W, lab='nT'); t.rep(10, 22, W, lab='nT'); t.blk(9, 22, 'nTc')
    t.reps(9, 21, N, 3, 'nT')
    t.rep(10, 18, W, lab='nPTM'); t.blk(9, 18, 'YB'); t.wt(8, 18, W, 'B')
    t.rep(7, 18, W, lab='B')
    t.blk(6, 18, 'K'); t.wt(5, 18, W, 'nTok'); t.upriser(5, 18, 'NTok')
    # NTok column 5
    t.ov(5, 8, 'solid', 'NTok'); t.ovp(line((5, 9), (5, 17)), 'NTok')
    t.ovp(line((5, 19), (5, 21)), 'NTok'); t.ov(5, 22, 'solid', 'NTok')
    t.ovp(line((5, 23), (5, 25)), 'NTok'); t.ovrep(5, 26, S, 'NTok')
    t.ovp(line((5, 27), (5, 33)), 'NTok'); t.ov(5, 34, 'solid', 'NTok')
    # -> X_N and X_E (layer A row 8)
    t.blk(6, 8, 'NTokN'); t.top(6, 8, 'NTok')
    t.rep(7, 8, E, lab='NTok'); t.dline(line((8, 8), (11, 8)), 'NTok'); t.rep(12, 8, E, lab='NTok')
    t.blk(13, 8, 'NTokc'); t.rep(13, 9, S, lab='NTok')
    t.tap(13, 10, 'XN'); t.wt(14, 10, E, 'XO_N'); t.upriser(14, 10, 'XO_N')
    t.ovp(line((14, 9), (14, 0)), 'XO_N', reps={(14, 3): N})
    t.rep(14, 8, E, lab='NTok'); t.dline(line((15, 8), (28, 8)), 'NTok'); t.rep(29, 8, E, lab='NTok')
    t.tap(30, 8, 'XE'); t.wt(30, 7, N, 'XO_E'); t.upriser(30, 7, 'XO_E')
    t.ov(30, 6, 'glass', 'XO_E'); t.ov(31, 6, 'glass', 'XO_E')
    # -> X_W
    t.blk(4, 22, 'NTokW'); t.top(4, 22, 'NTok'); t.rep(3, 22, W, lab='NTok')
    t.tap(2, 22, 'XW'); t.wt(2, 21, N, 'XO_W'); t.upriser(2, 21, 'XO_W')
    t.ovp(poly((2, 20), (0, 20)), 'XO_W')
    # -> X_S
    t.blk(6, 34, 'NTokS'); t.top(6, 34, 'NTok')
    t.rep(7, 34, E, lab='NTok'); t.dline(line((8, 34), (11, 34)), 'NTok'); t.rep(12, 34, E, lab='NTok')
    t.blk(13, 34, 'NTokSc'); t.rep(13, 33, N, lab='NTok')
    t.tap(13, 32, 'XS'); t.wt(12, 32, W, 'XO_S'); t.upriser(12, 32, 'XO_S')
    t.ovp(line((12, 33), (12, 43)), 'XO_S', reps={(12, 41): S})

    # ======== signals leaving the core to the east band ========
    t.rep(14, 15, E, lab='Hm'); t.dline(poly((15, 15), (18, 15), (18, 25)), 'Hm')
    t.rep(19, 25, E, lab='Hm'); t.blk(20, 25, 'HmB')
    t.rep(14, 22, E, lab='nT2'); t.dust(15, 22, 'nT2'); t.dust(16, 22, 'nT2'); t.rep(16, 23, S, lab='nT2')
    # local H' latch (copy of Hs): data Hm, lock from PHS lane row 26
    t.rep(20, 26, S, lab="Hs'"); t.rep(21, 26, W, lab="lockHs'"); t.tap(22, 26, "QPHS'")
    t.blk(20, 27, "H'B")
    # not-Hm and the EAT / COLL gates
    t.wt(21, 25, E, 'nHm'); t.rep(22, 25, E, lab='nHm'); t.blk(23, 25, 'BnHm')
    t.rep(23, 26, S, lab='nHm'); t.blk(23, 27, 'GCOLL'); t.inj_torch(23, 28, S, 'COLL')
    t.rep(24, 25, E, lab='nHm'); t.blk(25, 25, 'nHmc'); t.reps(25, 26, S, 3, 'nHm')
    t.blk(25, 29, 'GEAT'); t.inj_torch(25, 30, S, 'EAT')
    # ======== O latch ========
    rs_latch(t, 17, 32, 'O', b_tap=True)     # A(18,32) nQ(21,32) B(21,34) Q(18,34)
    t.rep(19, 27, W, lab="H'"); t.blk(18, 27, "H'c"); t.reps(18, 28, S, 4, "H'")
    t.reps(21, 31, N, 4, 'nO'); t.blk(21, 27, 'nOc'); t.rep(22, 27, E, lab='nO')
    # B' = AND(T, PTM): overhead hop to O.B
    t.tap(16, 24, 'Bp'); t.wt(16, 25, S, 'Bp'); t.upriser(16, 25, 'Bp')
    t.ovp(poly((16, 26), (16, 36), (19, 36)), 'Bp', reps={(16, 31): S})
    t.ovrep(20, 36, E, 'Bp'); t.ov(21, 36, 'glass', 'Bp'); t.ov(21, 35, 'solid', 'Bp'); t.top(21, 34, 'Bp')
    # ======== F latch ========
    rs_latch(t, 24, 34, 'F', b_tap=True)     # A(25,34) nQ(28,34) B(28,36) Q(25,36)
    t.reps(28, 33, N, 4, 'nF'); t.blk(28, 29, 'nFc'); t.reps(27, 29, W, 2, 'nF')
    # H' -> F.B (overhead from riser on H'B)
    t.top(20, 27, "H'ov")
    t.ovp(poly((20, 28), (29, 28), (29, 34)), "H'ov", reps={(25, 28): E})
    t.ovrep(29, 35, S, "H'ov"); t.ov(29, 36, 'solid', "H'ov"); t.top(28, 36, "H'ov")
    # ======== food placement: Fset = AND(scan, PFP, NOT O) ========
    t.reps(18, 35, S, 3, 'O'); t.blk(18, 38, 'Oc'); t.rep(19, 38, E, lab='O')
    t.blk(DISPLAY_O[0], DISPLAY_O[1], 'Odisp'); tower(t, *DISPLAY_O, 'Opix')
    t.reps(21, 38, E, 3, 'O')
    t.tap(24, 38, 'GFS')
    # ring pillar (scan) -> standing torch at (RING_X,1,RING_Z) gives NOT scan
    pz = RING_Z; px = RING_X
    w.solid(t.raw(px, -4, pz), 'lime_concrete', 'ringP'); w.torch(t.raw(px, -3, pz), 'pillar')
    w.solid(t.raw(px, -2, pz), 'lime_concrete', 'pillar'); w.torch(t.raw(px, -1, pz), 'pillar')
    w.torch(t.raw(px, 1, pz), 'nScan')
    t.rep(px, pz-1, N, lab='nScan')
    # Fset torch -> riser -> overhead -> S0 ; stretcher S0 -> F.A (two paths 3 rt apart)
    t.wt(24, 37, N, 'Fset'); t.upriser(24, 37, 'Fset')
    t.ovp(line((24, 36), (24, 33)), 'Fset'); t.ov(24, 32, 'solid', 'Fset')
    t.blk(23, 32, 'S0'); t.top(23, 32, 'Fset')
    t.rep(24, 32, E, 4, 'Fs1'); t.blk(25, 32, 'Z1'); t.rep(25, 33, S, lab='Fs1')
    t.rep(23, 33, S, 4, 'Fs2'); t.blk(23, 34, 'Z2'); t.rep(24, 34, E, 4, 'Fs2')
    # F outputs: display + ANYF
    t.reps(25, 37, S, 3, 'F'); t.blk(DISPLAY_F[0], DISPLAY_F[1], 'Fdisp'); tower(t, *DISPLAY_F, 'Fpix')
    t.rep(25, 41, S, lab='F'); t.inj_block(25, 42, 'ANYF')
    return t


if __name__ == '__main__':
    from render import render
    import check
    w = World(); f = Fab(w)
    build_tile(w, f, 0, 0)
    for y in (1, 2, 3):
        print('y', y); print(render(w, y, 0, TW-1, 0, TD-1))
    for h in check.hazards(w): print(h)
