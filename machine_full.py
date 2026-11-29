"""Full machine = plant (board, units, wiring, trunks) + controller gate array."""
import sys, time
from sim import *
import art, machine, gatearray, controller, score, platform_ctl

GA_EAST = -56           # controller must end west of the trunk stairs

LANE_NET = {
    ('HX', 'sel'): 'selH', ('HY', 'sel'): 'selH', ('TX', 'sel'): 'selT', ('TY', 'sel'): 'selT',
    ('SX', 'sel'): 'selS', ('SY', 'sel'): 'selS', ('ALLX', 'nALL'): 'nALL', ('ALLY', 'nALL'): 'nALL',
    ('HX', 'P'): 'HXP', ('HX', 'M'): 'HXM', ('HY', 'P'): 'HYP', ('HY', 'M'): 'HYM',
    ('TX', 'P'): 'TXP', ('TX', 'M'): 'TXM', ('TY', 'P'): 'TYP', ('TY', 'M'): 'TYM',
    ('HX', 'phi1'): 'phi1HX', ('HX', 'phi2'): 'phi2HX', ('HY', 'phi1'): 'phi1HY', ('HY', 'phi2'): 'phi2HY',
    ('TX', 'phi1'): 'phi1TX', ('TX', 'phi2'): 'phi2TX', ('TY', 'phi1'): 'phi1TY', ('TY', 'phi2'): 'phi2TY',
    ('SX', 'phi1'): 'phi1S', ('SY', 'phi1'): 'phi1S', ('SX', 'phi2'): 'phi2S', ('SY', 'phi2'): 'phi2S',
    ('TRUNK', 'STB'): 'STB', ('TRUNK', 'dO'): 'ndO', ('TRUNK', 'dD0'): 'ndD0', ('TRUNK', 'dD1'): 'ndD1',
}
for r in ('SY', 'TY', 'HY', 'SX', 'TX', 'HX'): LANE_NET[(r, 'nRST')] = 'nRST'
for r in ('SX', 'SY'):
    LANE_NET[(r, 'P')] = 'nRST'; LANE_NET[(r, 'M')] = 'nRST'

EXT_ROWS = {'INC': 250, 'RSTP': 252, 'WIN': 254, 'BN': 256, 'BS': 258, 'BE': 260, 'BW': 262, 'BR': 264}
BUTTONS = ('BN', 'BS', 'BE', 'BW', 'BR')
WIN_SRC = 80                # controller input stair for WIN (score lane ends at WIN_SRC+1)
STATUS = ()


def ports_for(plant, u0, sc=None):
    outs = {}
    for key, (z, x) in plant.lanes.items():
        net = LANE_NET[key]
        to_u = x if key[0] == 'TRUNK' else x - 1     # TRUNK: tower x (under the trunk top)
        if net in outs:
            outs[net][2].append(z)
        else:
            outs[net] = [z, to_u, []]
    for net in outs.values(): assert len(set([net[0]] + net[2])) == 1 + len(net[2])
    ins = {}
    for n, (row, src) in platform_ctl.Platform().ports().items(): ins[n] = (row, src, -1)
    ins['WIN'] = (EXT_ROWS['WIN'], WIN_SRC, -1)
    for n in ('bO', 'bD0', 'bD1'):
        z, x = plant.outs[n]; ins[n] = (z, x, -1)        # trunk top x
    for n in ('ANYX', 'ANYY'):
        z, x = plant.outs[n]; ins[n] = (z, x - 1, -1)
    if sc is not None:
        outs['INC'] = [EXT_ROWS['INC'], sc.x_ga - 1, []]
        outs['RSTP'] = [EXT_ROWS['RSTP'], sc.x_ga - 1, []]
        pt = sc.panel_tap_positions()
        for n, rows in (('LOSE', sc.lose_rows), ('WINL', sc.winl_rows)):
            outs[n] = [rows[0], min(x for x, z in pt[n]) - 2, rows[1:]]
    else:
        for n in ('INC', 'RSTP', 'LOSE', 'WINL'): outs[n] = [EXT_ROWS.get(n, 300 + len(outs)), GA_EAST + 1, []]
    outs = {k: tuple(v) for k, v in outs.items()}
    kind = {n: 'trunk' for n in ('STB', 'ndO', 'ndD0', 'ndD1', 'bO', 'bD0', 'bD1')}
    return {'in': ins, 'out': outs, 'kind': kind}


GA_CX = 70              # controller centre x (it lies under the plant)


def panel_cont(sc):
    pt = sc.panel_tap_positions(); cont = {}
    for n in ('LOSE', 'WINL'):
        rows = {}
        for (x, z) in pt[n]: rows.setdefault(z, []).append(x)
        cont[n] = (rows, max(x for x, z in pt[n]))
    return cont


def build(N, Lr=260, display=False, with_score=True):
    w = World()
    plant = machine.Plant(N, display=display)
    plant.build(World())            # geometry only (ports)
    sc = score.Score(N, x0=0, z0=200) if with_score else None
    GA = gatearray.UnderGA
    force = set()
    u0 = -300
    for rnd in range(2):
        for it in range(20):
            ga = GA(u0=u0, label='ctl', row0=4)
            controller.build(ga, ports_for(plant, u0, sc), Lr, force_new=force)
            ga.place()
            bad = ga.drum_violations()
            if not bad: break
            force |= bad
        else:
            raise RuntimeError('drum copies did not converge')
        if rnd == 0: u0 = min(u0, GA_CX - (ga.u1 - ga.u0) // 2)
    ga = GA(u0=u0, label='ctl', row0=4)
    T, ncop = controller.build(ga, ports_for(plant, u0, sc), Lr, force_new=force)
    print("drum copies", ncop)
    ga.place()
    bad = ga.drum_violations()
    if bad: raise RuntimeError(f'drum violations {bad}')
    plant = machine.Plant(N, display=display)
    plant.build(w)
    if sc is not None:
        sc.build(w, {'INC': EXT_ROWS['INC'], 'RSTP': EXT_ROWS['RSTP'], 'WIN': EXT_ROWS['WIN'],
                     'WIN_TO': WIN_SRC + 1})
        ga.cont = panel_cont(sc)
    pf = platform_ctl.Platform().build(w)
    w.platform = pf
    ga.build(w, art.Frame(oy=GA.OY))
    loops = ga.rs_loops()
    worst = max(loops.items(), key=lambda kv: kv[1])
    print('RS loop estimate: worst', worst)
    if worst[1] > 28: raise RuntimeError(f'RS latch loops too long: {sorted(loops.items(), key=lambda kv: -kv[1])[:5]}')
    bad = ga.check_interface(w)
    if bad:
        for b in bad[:20]: print('INTERFACE', b)
        raise RuntimeError(f'{len(bad)} interface conflicts')
    w.score = sc
    return w, plant, ga, T


def settle(w, ga, max_gt=20000):
    """finalize must have been called.  bring the machine to a defined stable state"""
    pts = ga.init_points(w, art.Frame(oy=ga.OY))
    sc = getattr(w, 'score', None)
    if sc is not None: pts = pts + sc.ga.init_points(w, art.Frame())
    w.settle_initial(max_gt=50)
    for p in pts: w.swap(p, Block('rblock'))
    w.run(max_gt, until_idle=True)
    for p in pts:
        w.swap(p, Block('air'))
    for p in pts: del w.b[p]
    w.run(max_gt, until_idle=True)
    if w.queue: raise RuntimeError(f'machine did not settle ({len(w.queue)} pending)')


if __name__ == '__main__':
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    t0 = time.time()
    w, plant, ga, T = build(N)
    print('controller u', ga.u0, ga.u1, 'rows', ga.vmin, ga.vmax, 'gadgets', len(ga.gads))
    w.finalize()
    print('blocks', len(w.b), round(time.time() - t0, 1), 's')
