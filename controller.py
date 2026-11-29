"""Snake controller: netlist for the gate-array compiler.

Drums (timed delay lines, ~30 rt pulses).  A literal (drum, '+', t) taps drum `drum`
exactly t redstone ticks after it was started; the resolver below gives every gadget
its own copy of a drum lane where needed, so the timing is measured *at the gadget*.
  TK1  head phase:  load direction, write old head (O=1, D=dir), shift H, read new head,
       write the new head if it was empty, end of an eating move
  TK2  tail phase (only when not eating): read tail direction, clear tail, shift T,
       back to head; collision re-check when the new head was occupied
  SD   food search: select scan S, read, place food or step S and retry
  RD   restart: clear board, reset registers, write the 3-cell snake, start
Signals to the plant are lanes; data lanes carry inverted data.
All conditions that gate events are D-latched first (no glitches into RS latches).
"""
import gatearray

DRUMS = {'TK1': 'START', 'TK2': 'TK2go', 'SD': 'SRCH', 'RD': 'RSTGO'}


def times(Lr, G=50, U=160, Dl=110, Tr=110):
    """event times (rt after the drum starts).  U: margin between latching a condition and
    using it (the latch output has to travel to its users).  Dl: data/select lead before a
    write strobe, Tr: hold time after it (lane-length skews inside the controller)."""
    T = {}
    # ---- TK1 ----
    T['ld'] = 6; T['ld2a'] = 126; T['ld2'] = 166; T['w1s'] = 466; T['w1stb'] = T['w1s'] + Dl; T['w1r'] = T['w1stb'] + Tr   # DL settles before W1
    T['p1h'] = T['w1r']; T['p2h'] = T['p1h'] + 50
    T['s1'] = T['p2h'] + 30 + Lr
    T['w3as'] = T['s1'] + U; T['w3astb'] = T['w3as'] + Dl; T['w3ar'] = T['w3astb'] + Tr
    T['wall'] = T['s1'] + U + 2; T['incr'] = T['s1'] + U + 4
    T['ea'] = T['w3ar'] + 10 + G
    # ---- TK2 (starts at ea) ----
    T['selt'] = 6; T['s2'] = 40 + Lr; T['tstb'] = T['s2'] + 12
    T['p1t'] = T['s2'] + 120; T['p2t'] = T['p1t'] + 50; T['seltr'] = T['p1t'] + 2
    T['eb'] = T['seltr'] + Lr - 40
    T['s3'] = T['p2t'] + 30 + Lr
    T['coll'] = T['s3'] + U; T['w3cs'] = T['s3'] + U; T['w3cstb'] = T['w3cs'] + Dl
    T['w3cr'] = T['w3cstb'] + Tr; T['ec'] = T['w3cr'] + 10 + G
    # ---- SD ----
    T['sds'] = 6; T['sdq'] = 40 + Lr
    T['sdfs'] = T['sdq'] + U; T['sdf1'] = T['sdq'] + U + 2; T['sdfstb'] = T['sdfs'] + Dl
    T['sdf2'] = T['sdf1'] + 50
    T['sdfr'] = T['sdfstb'] + Tr; T['sdsr'] = T['sdfr'] + 10 + G; T['sdst'] = T['sdsr'] + Lr - 40
    T['sdrt'] = T['sdst'] + 20           # retry only after every tap of this search has passed
    # ---- RD ----
    T['ri'] = 6; T['rall'] = 10; T['rcstb'] = 40 + Lr; T['rallr'] = T['rcstb'] + Tr + G
    T['rrst'] = T['rallr'] + 4; T['rp1'] = T['rrst'] + 120; T['rp2'] = T['rp1'] + 70
    T['rrstr'] = T['rp2'] + 160; T['rr3'] = T['rrstr'] + 40; T['rr3stb'] = T['rr3'] + 80 + Lr
    T['rr3r'] = T['rr3stb'] + Tr + G; T['rfin'] = T['rr3r'] + 6; T['rld'] = T['rfin'] + 40
    T['rstart'] = max(T['rr3r'] + Lr - 40, T['rld'] + 120)
    return T


class Resolver:
    """collects the netlist, assigns drum taps to drum copies, then emits to the GA"""
    def __init__(self, ga, force_new=()):
        self.ga = ga; self.items = []; self.grp = 'misc'; self.force_new = set(force_new)
    def group(self, g): self.grp = g
    def gate(self, out, ins, nor=False): self.items.append(('g', out, ins, nor, self.grp))
    def dl(self, out, d, en): self.items.append(('d', out, d, en, self.grp))
    def rs(self, q, s, r):
        self.gate('n' + q, list(s) + [(q, '+')], nor=True); self.gate(q, list(r) + [('n' + q, '+')], nor=True)
        self.items.append(('rsmark', q, None, None, self.grp))
    ORDER = ('pre', 'DRUMS', 'seq', 'modes', 'levels', 'plant', 'samp')

    def emit(self):
        """physical order (west -> east): 'pre' gadgets, all drum-copy producers, 'fill'
        (untimed logic that gives the drums room), 'seq' (end-of-phase / start logic: kept
        close to the producers for a short tick loop), samplers, then the plant-facing
        cluster (mode latches + outputs, contiguous, next to the plant ports)."""
        ga = self.ga
        by = {g: [] for g in self.ORDER}
        for it in self.items: by[it[4] if it[4] in by else 'plant'].append(it)
        # group RS pairs (gate, gate, mark) into units; sort units by their latest drum time
        def units_of(lst):
            us = []; i = 0
            while i < len(lst):
                if lst[i][0] == 'g' and i + 2 < len(lst) and lst[i + 2][0] == 'rsmark':
                    us.append(lst[i:i + 3]); i += 3
                else:
                    us.append([lst[i]]); i += 1
            return us
        def tmax(u):
            ts = [l[2] for it in u if it[0] in ('g', 'd') for l in (it[2] if it[0] == 'g' else [it[2], it[3]])
                  if len(l) >= 3 and l[0] in DRUMS]
            return max(ts) if ts else 0
        order = []
        for g in self.ORDER:
            if g == 'DRUMS': continue
            us = units_of(by[g])
            if g in ('seq', 'modes', 'plant', 'samp'): us = sorted(us, key=tmax)
            for u in us: order += u
        pre_n = sum(1 for it in by['pre'] if it[0] != 'rsmark')
        copies = {d: [] for d in DRUMS}          # [last_time, last_gadget_index]
        def resolve(lit, used, gi):
            if len(lit) < 3 or lit[0] not in DRUMS: return lit
            d, pol, t = lit
            for k, c in enumerate(copies[d] if (d, t) not in self.force_new else []):
                cells = 10 * (gi - c[1]) + 4
                if c[0] < t and (d, k) not in used and cells <= 6 * (t - c[0]):
                    c[0] = t; c[1] = gi; used.add((d, k)); return (f'{d}c{k}', pol, t)
            copies[d].append([t, gi]); k = len(copies[d]) - 1; used.add((d, k))
            return (f'{d}c{k}', pol, t)
        out = []
        gi = 0
        shared = None
        for j, it in enumerate(order):
            # RS pair = (nQ gate, Q gate, rsmark): both gates share one 'used' set
            is_pair_first = (it[0] == 'g' and j + 2 < len(order) and order[j + 2][0] == 'rsmark'
                             and it[1] == 'n' + order[j + 2][1])
            if is_pair_first: shared = set()
            used = shared if shared is not None else set()
            if it[0] == 'g':
                out.append(('g', it[1], [resolve(l, used, gi) for l in it[2]], it[3], it[4])); gi += 1
            elif it[0] == 'd':
                out.append(('d', it[1], resolve(it[2], used, gi), resolve(it[3], used, gi), it[4])); gi += 1
            else:
                out.append(it); shared = None
        def emit_item(it):
            if it[0] == 'g': ga.gate(it[1], it[2], nor=it[3])
            elif it[0] == 'd': ga.dlatch(it[1], it[2], it[3])
            else: ga.rslist = getattr(ga, 'rslist', []) + [it[1]]
        k = 0
        for it in out:
            if it[4] != 'pre' and k == 0:
                for d, src in DRUMS.items():
                    names = [f'{d}c{c}' for c in range(len(copies[d]))]
                    for name in names: ga.drum(name)
                    ga.gate(names[0], [(src, '+')], also=names[1:], label=d)
                    for name in names: ga.nets[name].group = d
                k = 1
            emit_item(it)
        return {d: len(c) for d, c in copies.items()}


def build(ga, ports, Lr=260, base=40, force_new=()):
    T = {k: v + base for k, v in times(Lr).items()}
    ga.port_kind = dict(ports.get('kind', {}))
    for n, (row, u, d) in ports['in'].items(): ga.input(n, row, u, d)
    R = Resolver(ga, force_new); g = R.gate; rs = R.rs; dl = R.dl
    t = lambda drum, key, pol='+': (drum, pol, T[key])
    R.group('fill')
    # ---------------- buttons: stretch to ~30 rt ----------------
    # each press (10 rt) runs down its own drum; four taps 8 rt apart are OR'd, giving an
    # exactly timed ~34 rt pulse (much longer than any RS-latch loop it has to flip)
    for b in ('BN', 'BS', 'BE', 'BW', 'BR'):
        ga.drum(b + '_dl')
        ga.gate(b + '_dl', [(b, '+')], label=b + 'dl')
        for i, tt in enumerate((8, 16, 24, 32)):
            ga.gate(f'{b}{i + 1}', [(b + '_dl', '+', tt)])
        ga.gate(b + 's', [(f'{b}{i}', '+') for i in range(1, 5)])
    # ---------------- direction register (reverse presses rejected) ----------------
    g('aE', [('BEs', '-'), ('DLW', '+')], nor=True)
    g('aW', [('BWs', '-'), ('DLE', '+')], nor=True)
    g('aN', [('BNs', '-'), ('DLS', '+')], nor=True)
    g('aS', [('BSs', '-'), ('DLN', '+')], nor=True)
    acc = {'E': 'aE', 'W': 'aW', 'N': 'aN', 'S': 'aS'}
    # break-before-make: an accepted press clears the old direction at once but sets the
    # new one 24 rt later, so a sample taken mid-change reads "no direction" (never two)
    for d in 'ENSW':
        ga.delay(acc[d] + 'd', acc[d], 24)
    for d in 'ENSW':
        others = [(acc[o], '+') for o in 'ENSW' if o != d]
        st = [(acc[d] + 'd', '+')] + ([('RDIR', '+')] if d == 'E' else [])
        rr = others + ([('RDIR', '+')] if d != 'E' else [])
        rs('D' + d, st, rr)
    # ---------------- sequencing ----------------
    R.group('pre')
    g('START', [('START_t', '+'), ('START_s', '+'), ('RSTDONE', '+')])
    g('SRCH', [('SRCH_t', '+'), ('RETRY', '+')])
    g('RSTGO', [('rgo1', '+'), ('rgo2', '+')])
    g('rgo1', [('BRs', '-'), ('BUSY', '+')], nor=True)
    g('rgo2', [('IDLE', '-'), ('RP', '-')], nor=True)
    R.group('seq')
    g('RSTDONE', [t('RD', 'rstart')])
    g('TK2go', [t('TK1', 'ea', '-'), ('EATL', '+')], nor=True)
    rs('BUSY', [t('TK1', 'ld'), t('SD', 'sds'), t('RD', 'ri')], [('IDLE', '+')])
    rs('RP', [('BRs', '+')], [t('RD', 'ri')])
    g('RDIR', [t('RD', 'rfin')])
    R.group('modes')
    # ---------------- direction latch ----------------
    # sample the direction register; if the sample caught a press mid-change (no direction
    # set), sample again 160 rt later
    g('LD', [t('TK1', 'ld'), ('RLD', '+'), ('LD2', '+')])
    g('DLnone', [('DLE', '+'), ('DLN', '+'), ('DLS', '+'), ('DLW', '+')], nor=True)
    dl('NONEL', ('DLnone', '+'), t('TK1', 'ld2a'))
    g('LD2', [t('TK1', 'ld2', '-'), ('NONEL', '-')], nor=True)
    for d in 'ENSW':
        dl('DL' + d, ('D' + d, '+'), ('LD', '+'))
    R.group('levels')
    g('DLX', [('DLE', '+'), ('DLW', '+')])
    g('DL0', [('DLS', '+'), ('DLN', '+')])
    g('DL1', [('DLW', '+'), ('DLN', '+')])
    R.group('seq')
    # ---------------- status ----------------
    rs('RUN', [t('RD', 'rfin')], [('WALLev', '+'), ('COLLev', '+'), ('BRs', '+'), ('WINev', '+')])
    # status latches stay local (short feedback loop); separate gates drive the far panels
    rs('LOSEq', [('WALLev', '+'), ('COLLev', '+')], [t('RD', 'rfin')])
    rs('WINLq', [('WINev', '+')], [t('RD', 'rfin')])
    g('LOSE', [('LOSEq', '+')]); g('WINL', [('WINLq', '+')])
    rs('FN', [t('RD', 'rfin'), ('ENDA', '+')], [('SUCC', '+')])
    # ---------------- head phase ----------------
    R.group('samp')
    g('EATc', [('bD0', '-'), ('bO', '+')], nor=True)
    dl('EATL', ('EATc', '+'), t('TK1', 's1'))
    dl('O1L', ('bO', '+'), t('TK1', 's1'))
    g('WALLc', [('ANYX', '-'), ('ANYY', '-')])
    dl('WALLL', ('WALLc', '+'), t('TK1', 's1'))
    R.group('seq')
    g('WALLev', [t('TK1', 'wall', '-'), ('WALLL', '-')], nor=True)
    g('ENDA', [t('TK1', 'ea', '-'), ('EATL', '-')], nor=True)
    g('INC', [t('TK1', 'incr', '-'), ('EATL', '-')], nor=True) if False else None
    # ---------------- tail phase ----------------
    R.group('samp')
    dl('TD0L', ('bD0', '+'), t('TK2', 's2'))
    dl('TD1L', ('bD1', '+'), t('TK2', 's2'))
    dl('C3L', ('bO', '+'), t('TK2', 's3'))
    R.group('seq')
    g('COLLev', [t('TK2', 'coll', '-'), ('O1L', '-'), ('C3L', '-')], nor=True)
    g('ENDB', [t('TK2', 'eb', '-'), ('O1L', '+')], nor=True)
    g('ENDC', [t('TK2', 'ec', '-'), ('O1L', '-')], nor=True)
    g('ENDany', [('ENDA', '+'), ('ENDB', '+'), ('ENDC', '+')])
    g('needF', [('FN', '+'), ('EATL', '+')])
    g('START_t', [('ENDany', '-'), ('RUN', '-'), ('needF', '+'), ('WIN', '+')], nor=True)
    g('SRCH_t', [('ENDany', '-'), ('RUN', '-'), ('needF', '-'), ('WIN', '+')], nor=True)
    g('WINev', [('ENDany', '-'), ('WIN', '-')], nor=True)
    g('idle1', [('ENDany', '-'), ('RUN', '+')], nor=True)
    g('IDLE', [('idle1', '+'), ('WINev', '+'), ('IDLE_s', '+'), ('ABORT', '+')])
    # ---------------- search ----------------
    R.group('samp')
    dl('OCCL', ('bO', '+'), t('SD', 'sdq'))
    R.group('plant')
    g('FDMs', [t('SD', 'sdfs', '-'), ('OCCL', '+')], nor=True)
    g('FSTB', [t('SD', 'sdfstb', '-'), ('OCCL', '+')], nor=True)
    R.group('seq')
    g('SUCC', [t('SD', 'sdsr', '-'), ('OCCL', '+')], nor=True)
    g('START_s', [t('SD', 'sdst', '-'), ('OCCL', '+'), ('RUN', '-')], nor=True)
    g('IDLE_s', [t('SD', 'sdst', '-'), ('OCCL', '+'), ('RUN', '+')], nor=True)
    R.group('plant')
    g('sf1', [t('SD', 'sdf1', '-'), ('OCCL', '-')], nor=True)
    g('sf2', [t('SD', 'sdf2', '-'), ('OCCL', '-')], nor=True)
    R.group('seq')
    g('RETRY', [t('SD', 'sdrt', '-'), ('OCCL', '-'), ('RUN', '-')], nor=True)
    g('ABORT', [t('SD', 'sdrt', '-'), ('OCCL', '-'), ('RUN', '+')], nor=True)
    R.group('modes')
    # ---------------- mode latches ----------------
    rs('W1M', [t('TK1', 'w1s')], [t('TK1', 'w1r')])
    g('w3a', [t('TK1', 'w3as', '-'), ('O1L', '+')], nor=True)
    g('w3c', [t('TK2', 'w3cs', '-'), ('O1L', '-')], nor=True)
    rs('W3M', [('w3a', '+'), ('w3c', '+')], [t('TK1', 'w3ar'), t('TK2', 'w3cr')])
    rs('FDM', [('FDMs', '+')], [t('SD', 'sdfr')])
    rs('R3M', [t('RD', 'rr3')], [t('RD', 'rr3r')])
    rs('ALLM', [t('RD', 'rall')], [t('RD', 'rallr')])
    rs('RSTL', [t('RD', 'rrst')], [t('RD', 'rrstr')])
    rs('RSTM', [t('RD', 'ri')], [t('RD', 'rr3r')])
    rs('SELT', [t('TK2', 'selt')], [t('TK2', 'seltr')])
    rs('SELS', [t('SD', 'sds')], [('SUCC', '+'), ('ABORT', '+')])
    # ---------------- outputs ----------------
    R.group('plant')
    g('stbA', [t('TK1', 'w3astb', '-'), ('O1L', '+')], nor=True)
    g('stbC', [t('TK2', 'w3cstb', '-'), ('O1L', '-')], nor=True)
    g('STB', [t('TK1', 'w1stb'), ('stbA', '+'), t('TK2', 'tstb'), ('stbC', '+'), ('FSTB', '+'),
              ('RCSTB', '+'), ('RR3STB', '+')])
    g('ndO', [('W1M', '+'), ('W3M', '+'), ('R3M', '+')], nor=True)
    g('w1d0', [('W1M', '-'), ('DL0', '-')], nor=True)
    g('ndD0', [('w1d0', '+'), ('FDM', '+')], nor=True)
    g('ndD1', [('W1M', '-'), ('DL1', '-')])
    g('selHa', [('SELT', '+'), ('SELS', '+'), ('RSTM', '+')], nor=True)
    g('selH', [('selHa', '+'), ('R3M', '+')])
    g('selT', [('SELT', '+'), ('R3M', '+')])
    g('selS', [('SELS', '+'), ('R3M', '+')])
    g('nALL', [('ALLM', '+')], nor=True)
    g('nRST', [('RSTL', '+')], nor=True)
    R.group('levels')
    g('HXP', [('DLE', '-'), ('RSTM', '+')], nor=True)
    g('HXM', [('DLW', '-'), ('RSTM', '+')], nor=True)
    g('HYP', [('DLS', '-'), ('RSTM', '+')], nor=True)
    g('HYM', [('DLN', '-'), ('RSTM', '+')], nor=True)
    g('TXP', [('TD0L', '+'), ('TD1L', '+'), ('RSTM', '+')], nor=True)
    g('TXM', [('TD0L', '+'), ('TD1L', '-'), ('RSTM', '+')], nor=True)
    g('TYP', [('TD0L', '-'), ('TD1L', '+'), ('RSTM', '+')], nor=True)
    g('TYM', [('TD0L', '-'), ('TD1L', '-'), ('RSTM', '+')], nor=True)
    g('DLXr', [('DLX', '+'), ('RSTM', '+')])
    g('DLYr', [('DL0', '+'), ('RSTM', '+')])
    g('TXr', [('TD0L', '-'), ('RSTM', '+')])
    g('TYr', [('TD0L', '+'), ('RSTM', '+')])
    R.group('plant')
    g('P1H', [t('TK1', 'p1h'), ('RP1', '+')])
    g('P2H', [t('TK1', 'p2h'), ('RP2', '+')])
    g('P1T', [t('TK2', 'p1t'), ('RP1', '+')])
    g('P2T', [t('TK2', 'p2t'), ('RP2', '+')])
    # restart-only events as separate buffers (keeps early-tap gadgets close to the drums)
    for nm, key in (('RP1', 'rp1'), ('RP2', 'rp2'), ('RLD', 'rld'), ('RCSTB', 'rcstb'), ('RR3STB', 'rr3stb')):
        g(nm, [t('RD', key)])
    g('phi1HX', [('P1H', '-'), ('DLXr', '-')], nor=True)
    g('phi1HY', [('P1H', '-'), ('DLYr', '-')], nor=True)
    g('phi2HX', [('P2H', '-'), ('DLXr', '-')], nor=True)
    g('phi2HY', [('P2H', '-'), ('DLYr', '-')], nor=True)
    g('phi1TX', [('P1T', '-'), ('TXr', '-')], nor=True)
    g('phi1TY', [('P1T', '-'), ('TYr', '-')], nor=True)
    g('phi2TX', [('P2T', '-'), ('TXr', '-')], nor=True)
    g('phi2TY', [('P2T', '-'), ('TYr', '-')], nor=True)
    g('phi1S', [('P1H', '+'), ('sf1', '+')])
    g('phi2S', [('P2H', '+'), ('sf2', '+')])
    g('INC', [t('TK1', 'incr', '-'), ('EATL', '-')], nor=True)
    g('RSTP', [t('RD', 'rcstb')])
    ncopies = R.emit()
    for n, (row, to_u, extra) in ports['out'].items():
        ga.output(n, row, to_u, extra)
    return T, ncopies
