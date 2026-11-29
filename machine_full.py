"""Full machine = plant (board, units, wiring, trunks) + controller gate array."""
import sys, time
from sim import *
import art, machine, gatearray, controller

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

BUTTON_ROWS = {'BN': 4, 'BS': 6, 'BE': 8, 'BW': 10, 'BR': 12, 'WIN': 14}
STATUS = ('LOSE', 'WINL', 'RUN', 'INC')


def ports_for(plant, u0):
    outs = {}
    for key, (z, x) in plant.lanes.items():
        net = LANE_NET[key]
        to_u = x if key[0] == 'TRUNK' else x - 1
        if net in outs:
            outs[net][2].append(z)
        else:
            outs[net] = [z, to_u, []]
    for net in outs.values(): assert len(set([net[0]] + net[2])) == 1 + len(net[2])
    ins = {}
    for n, z in BUTTON_ROWS.items(): ins[n] = (None, u0, +1)
    for n in ('bO', 'bD0', 'bD1'):
        z, x = plant.outs[n]; ins[n] = (z, x, -1)
    for n in ('ANYX', 'ANYY'):
        z, x = plant.outs[n]; ins[n] = (z, x - 1, -1)
    return {'in': ins, 'out': {k: tuple(v) for k, v in outs.items()}}


def build(N, Lr=150, status_out=True):
    w = World()
    plant = machine.Plant(N)
    plant.build(World())            # geometry only (ports)
    # pass 1: measure controller width
    GA = gatearray.GateArray2D
    force = set()
    for it in range(20):
        ga = GA(u0=0, label='ctl', row0=4)
        controller.build(ga, ports_for(plant, 0), Lr, force_new=force)
        for n in STATUS: ga.output(n, None, 10**6)
        ga.place()
        bad = ga.drum_violations()
        if not bad: break
        force |= bad
    else:
        raise RuntimeError('drum copies did not converge')
    width = ga.u1 - ga.u0
    u0 = GA_EAST - width
    ga = GA(u0=u0, label='ctl', row0=4)
    T, ncop = controller.build(ga, ports_for(plant, u0), Lr, force_new=force)
    print("drum copies", ncop)
    if status_out:
        for n in STATUS: ga.output(n, None, GA_EAST + 1)
    ga.place()
    # status outputs: lanes ending at the east edge of the controller (lamps for now)
    ga.build(w, art.Frame())
    plant = machine.Plant(N)
    plant.build(w)
    for n in STATUS:
        z = ga.nets[n].row
        w.lamp((GA_EAST + 2, -1, z), 'status:' + n); w.solid((GA_EAST + 2, -2, z), 'stone')
    return w, plant, ga, T


def settle(w, ga, max_gt=20000):
    """finalize must have been called.  bring the machine to a defined stable state"""
    pts = ga.init_points(w, art.Frame())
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
