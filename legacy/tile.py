"""One Snake board cell (tileable). Local coords x 0..TW-1 (east), z 0..TD-1 (south)."""
from fabric import *

TW, TD = 32, 34
# lane rows -> name
LANES = {
    0: 'EAT', 2: 'COLL', 4: 'ANYH', 10: 'MDN', 12: 'MDE', 14: 'PHS', 16: 'PHM',
    18: 'PTM', 20: 'PTS', 22: 'MDW', 24: 'NR', 26: 'MDS', 28: 'PFP', 30: 'RING', 32: 'ANYF',
}
BUS = {'EAT', 'COLL', 'ANYH', 'ANYF'}
LANE_Z = {v: k for k, v in LANES.items()}
DISPLAY_O = (16, 24)   # local x,z of snake pixel tower
DISPLAY_F = (25, 29)   # food pixel tower


class TB:
    """tile builder with local->world offset"""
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
    def ovp(self, pts, lab=None, solid=(), reps=None):
        reps = reps or {}
        for (x, z) in pts:
            if (x, z) in reps: self.ovrep(x, z, reps[(x, z)], lab)
            else: self.ov(x, z, 'solid' if (x, z) in solid else 'glass', lab)
    def raw(self, x, y, z): return (self.ox+x, y, self.oz+z)


def rs_latch(t, ox, oz, tag, b_tap=False):
    """RS NOR latch. A=(ox+1,oz) set-gate block, B=(ox+4,oz+2) reset-gate block,
    bA=(ox+4,oz) = NOT Q (strong), bB=(ox+1,oz+2) = Q (strong)"""
    t.blk(ox+1, oz, f'{tag}.A')
    t.wt(ox+2, oz, E, f'{tag}.tA')
    t.rep(ox+3, oz, E, lab=f'{tag}.rA')
    t.blk(ox+4, oz, f'{tag}.bA')
    t.rep(ox+4, oz+1, S, lab=f'{tag}.r41')
    if b_tap: t.tap(ox+4, oz+2, f'{tag}.B')
    else: t.blk(ox+4, oz+2, f'{tag}.B')
    t.wt(ox+3, oz+2, W, f'{tag}.tB')
    t.rep(ox+2, oz+2, W, lab=f'{tag}.rB')
    t.blk(ox+1, oz+2, f'{tag}.bB')
    t.rep(ox+1, oz+1, N, lab=f'{tag}.r11')


def tower(t, x, z, tag):
    """display: base block (x,1,z) must be strongly powered by caller.
    torch y2 -> block y3 -> torch y4 -> lamp y5 (strongly powered) + 4 neighbour lamps"""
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
    if seed:
        t.blk(0, 17, 'XIWseed')
        t.tap(1, 24, 'Rseed'); t.top(1, 24, 'Rseed')
        t.ovp(line((1, 23), (1, 19)), 'Rseed'); t.ovrep(1, 18, N, 'Rseed'); t.ov(1, 17, 'solid', 'Rseed')
        t.top(0, 17, 'Rseed')
        t.rep(1, 17, E, lab='XI_W')
    else:
        w.dust(t.raw(0, 1, 17), 'XI_W'); w.dust(t.raw(1, 1, 17), 'XI_W')
    w.dust(t.raw(2, 1, 17), 'XI_W')
    t.reps(3, 17, E, 10, 'XI_W')                        # (3..12,17)
    t.top(13, 17, 'XDtap')
    for x in range(27, 32): w.dust(t.raw(x, 1, 19), 'XI_E')
    t.reps(26, 19, W, 5, 'XI_E')                        # (26..22,19)
    for x in range(16, 22): w.dust(t.raw(x, 1, 19), 'XI_E')
    t.blk(15, 19, 'XIEc1'); t.rep(15, 18, N, lab='XI_E'); t.blk(15, 17, 'XIEc2'); t.rep(14, 17, W, lab='XI_E')
    t.ovp(line((12, 0), (12, 17)), 'XI_N', solid={(12, 17)}, reps={(12, 5): S})
    t.ovp(line((14, 17), (14, 33)), 'XI_S', solid={(14, 17)}, reps={(14, 26): N})

    # ======== head side ========
    t.wt(14, 15, E, 'nHm')
    t.rep(14, 13, E, lab='H')
    t.rep(12, 12, W, lab='nH'); t.rep(11, 12, W, lab='nH'); t.rep(10, 12, W, lab='nH'); t.blk(9, 12, 'nHc')
    t.reps(9, 13, S, 3, 'nH')                           # (9,13..15)
    t.rep(10, 16, W, lab='nPHM')
    t.blk(9, 16, 'YA'); t.wt(8, 16, W, 'A')
    t.rep(7, 16, W, lab='A'); t.blk(6, 16, 'Ab'); t.top(6, 16, 'A')
    t.ov(6, 17, 'solid', 'A')
    # ======== tail side ========
    t.rep(12, 22, W, lab='nT'); t.rep(11, 22, W, lab='nT'); t.rep(10, 22, W, lab='nT'); t.blk(9, 22, 'nTc')
    t.reps(9, 21, N, 3, 'nT')                           # (9,21..19)
    t.rep(10, 18, W, lab='nPTM')
    t.blk(9, 18, 'YB'); t.wt(8, 18, W, 'B')
    t.rep(7, 18, W, lab='B'); t.blk(6, 18, 'K'); t.top(6, 18, 'A')
    t.wt(5, 18, W, 'nTok')
    t.rep(4, 18, W, lab='nTok'); t.blk(3, 18, 'nTokb'); t.top(3, 18, 'NTok')
    # Tok -> south -> row 23 east -> SE resets
    t.rep(6, 19, S, lab='Tok'); t.reps(6, 20, S, 3, 'Tok'); t.blk(6, 23, 'Tokc')
    t.reps(7, 23, E, 8, 'Tok')                          # (7..14,23)
    t.blk(15, 23, 'Tokc2'); t.reps(15, 24, S, 2, 'Tok'); t.blk(15, 26, 'Tokc3')
    t.reps(16, 26, E, 5, 'Tok')                         # (16..20,26)
    t.blk(21, 26, 'TokO'); t.rep(21, 25, N, lab='Tok')
    t.top(21, 26, 'TokF')
    t.ovp(line((22, 26), (28, 26)), 'TokF', reps={(27, 26): E}); t.ov(28, 25, 'solid', 'TokF')
    t.top(28, 24, 'TokF')

    # ======== NTok network (overhead column 3) ========
    t.ovp(line((3, 17), (3, 9)), 'NTok'); t.ov(3, 8, 'solid', 'NTok')
    t.ovp(line((3, 19), (3, 27)), 'NTok'); t.ov(3, 28, 'solid', 'NTok')
    t.ovrep(4, 23, E, 'NTokW'); t.ov(5, 23, 'solid', 'NTokW')
    # north branch -> X_N
    t.blk(4, 8, 'NTokN'); t.top(4, 8, 'NTok')
    t.rep(5, 8, E, lab='NTok')
    for x in range(6, 12): w.dust(t.raw(x, 1, 8), 'NTok')
    t.rep(12, 8, E, lab='NTok')
    t.blk(13, 8, 'NTokc'); t.rep(13, 9, S, lab='NTok')
    t.tap(13, 10, 'XN'); t.wt(14, 10, E, 'XO_N')
    w.solid(t.raw(14, 2, 10), 'gray_concrete', 'XO_Nup'); w.dust(t.raw(14, 3, 10), 'XO_N')
    t.ovp(line((14, 9), (14, 0)), 'XO_N', reps={(14, 3): N})
    # west branch -> X_W
    t.tap(5, 22, 'XW'); t.top(5, 22, 'NTokW')
    t.wt(5, 21, N, 'XO_W'); t.rep(5, 20, N, lab='XO_W'); t.blk(5, 19, 'XOWc')
    t.reps(4, 19, W, 5, 'XO_W')                         # (4..0,19)
    # south branch -> X_S and on to X_E
    t.blk(4, 28, 'NTokS'); t.top(4, 28, 'NTok')
    t.rep(5, 28, E, lab='NTok')
    for x in range(6, 12): w.dust(t.raw(x, 1, 28), 'NTok')
    t.rep(12, 28, E, lab='NTok')
    t.blk(13, 28, 'NTokSc'); t.rep(13, 27, N, lab='NTok')
    t.tap(13, 26, 'XS'); t.wt(12, 26, W, 'XO_S')
    w.solid(t.raw(12, 2, 26), 'gray_concrete', 'XO_Sup'); w.dust(t.raw(12, 3, 26), 'XO_S')
    t.ovp(line((12, 27), (12, 33)), 'XO_S')
    t.rep(13, 29, S, lab='NTokE')
    for z in range(30, 34): w.dust(t.raw(13, 1, z), 'NTokE')
    for x in range(14, 29):
        if x in (17, 25): t.rep(x, 33, E, lab='NTokE')
        else: w.dust(t.raw(x, 1, 33), 'NTokE')
    t.rep(29, 33, E, lab='NTokE')
    t.blk(30, 33, 'NTokEr'); t.top(30, 33, 'NTokE')
    t.ovp(line((30, 32), (30, 13)), 'NTokE', reps={(30, 22): N})
    t.ov(30, 12, 'solid', 'NTokE')
    t.tap(29, 12, 'XE'); t.top(29, 12, 'NTokE')
    t.wt(29, 13, S, 'XO_E'); t.reps(29, 14, S, 3, 'XO_E'); t.blk(29, 17, 'XOEc')
    t.rep(30, 17, E, lab='XO_E'); t.rep(31, 17, E, lab='XO_E')

    # ======== NE: H, nHm, EAT / COLL / ANYH ========
    t.blk(15, 13, 'Hb'); t.top(15, 13, 'Hov')
    t.reps(15, 12, N, 8, 'H')                           # (15,12..5)
    t.inj_block(15, 4, 'ANYHinj')
    t.rep(15, 15, E, lab='nHm'); t.rep(16, 15, E, lab='nHm'); t.blk(17, 15, 'nHmc')
    t.reps(17, 14, N, 11, 'nHm')                        # (17,14..4)
    t.blk(17, 3, 'nHmb'); t.rep(17, 2, N, lab='nHm'); t.rep(18, 3, E, lab='nHm')
    t.blk(17, 1, 'GEAT'); t.inj_torch(17, 0, N, 'EAT'); t.top(17, 1, 'nF')
    t.blk(19, 3, 'GCOLL'); t.inj_torch(19, 2, N, 'COLL'); t.top(19, 3, 'nO')
    t.ovp(line((16, 13), (16, 22)), 'Hov', reps={(16, 21): S}); t.ov(17, 22, 'solid', 'Hov'); t.top(18, 22, 'Hov')

    # ======== SE: O and F latches ========
    rs_latch(t, 17, 22, 'O', b_tap=True)      # O.A(18,22) O.B(21,24) nO(21,22) O(18,24)
    rs_latch(t, 24, 22, 'F', b_tap=True)      # F.A(25,22) F.B(28,24) nF(28,22) F(25,24)
    t.top(21, 22, 'nO')
    t.ovp(line((21, 21), (21, 4)), 'nO', reps={(21, 12): N}); t.ov(21, 3, 'glass', 'nO'); t.ov(20, 3, 'solid', 'nO')
    t.top(28, 22, 'nF')
    t.ovp(poly((27, 22), (27, 1), (19, 1)), 'nF', reps={(27, 10): N, (24, 1): W}); t.ov(18, 1, 'solid', 'nF')
    t.rep(17, 24, W, lab='O'); t.blk(DISPLAY_O[0], DISPLAY_O[1], 'Odisp'); tower(t, *DISPLAY_O, 'Opix')
    t.top(18, 24, 'Oov')
    t.ovp(poly((18, 25), (18, 28), (21, 28)), 'Oov', reps={(21, 28): E}); t.ov(22, 28, 'solid', 'Oov')
    t.tap(23, 28, 'GFS'); t.top(23, 28, 'Oov')
    t.tap(23, 30, 'nScan'); t.rep(23, 29, N, lab='nScan')
    # Fset -> F.A via two paths (4 rt apart) so even a 1 rt overlap pulse becomes >= 8 rt
    t.wt(23, 27, N, 'Fset'); t.rep(23, 26, N, 4, 'Fset'); t.reps(23, 25, N, 3, 'Fset')   # (23,26..23)
    t.blk(23, 22, 'Fsplit'); t.rep(24, 22, E, lab='FsetA')
    t.rep(23, 21, N, lab='FsetB')
    t.blk(23, 20, 'Fsc'); t.rep(24, 20, E, 3, 'FsetB'); t.blk(25, 20, 'Fsc2'); t.rep(25, 21, S, lab='FsetB')
    t.reps(25, 25, S, 4, 'F')                           # (25,25..28)
    t.blk(DISPLAY_F[0], DISPLAY_F[1], 'Fdisp'); tower(t, *DISPLAY_F, 'Fpix')
    t.reps(25, 30, S, 2, 'F')                           # (25,30..31)
    t.inj_block(25, 32, 'ANYFinj')
    return t


if __name__ == '__main__':
    from render import render
    w = World(); f = Fab(w)
    build_tile(w, f, 0, 0)
    for y in (1, 2, 3):
        print('y', y); print(render(w, y, 0, TW-1, 0, TD-1))
