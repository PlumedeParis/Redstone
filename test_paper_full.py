"""Full machine in a real Paper 1.21.11 server (vanilla redstone) vs the simulator.

The settled machine is exported, then both sides run in lock-step (/tick step) with the
same button presses (game side: /setblock of the button with powered=true, released 20 gt
later exactly like a real stone button).  At checkpoints every block is compared.
usage: python3 test_paper_full.py N moves [seed]"""
import sys, random, time
from sim import *
import machine_full, mctest

N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
MOVES = int(sys.argv[2]) if len(sys.argv) > 2 else 4
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
rng = random.Random(SEED)
t0 = time.time()
w, plant, ga, T = machine_full.build(N, display=True)
w.finalize(); machine_full.settle(w, ga)
print('built + settled', len(w.b), 'blocks', round(time.time() - t0), 's', flush=True)
pos = {}
for p, b in w.b.items():
    if b.label and b.label.startswith('ctl.') and b.label.endswith('.out'): pos[b.label[4:-4]] = p
pf = w.platform
t = mctest.Diff(w, offset=(0, 64, 0))
print('server up', round(time.time() - t0), 's', flush=True)
print(t.cmd('tick rate 200'))
bad_total = 0
def check(label):
    global bad_total
    bad = t.diff(label=label)
    bad_total += len(bad)
    print(f'[{label}] mismatches: {len(bad)}', flush=True)
check('initial')

pending = []          # (gt, button pos, powered)
def press(b, now):
    """stimulus: the button's support block B0 becomes a redstone block for 20 gt (what a
    real stone button press does to B0; /setblock on the button itself would not update
    the torch attached to B0)"""
    bp = pf.button_pos(b); p = (bp[0], bp[1] - 1, bp[2])
    w.swap(p, Block('rblock'))
    x, y, z = t.wp(p)
    t.cmd(f'setblock {x} {y} {z} minecraft:redstone_block')
    pending.append((now + 20, p))
gt = 0
def advance(n):
    """step n game ticks, releasing the stimulus after 20 gt on both sides"""
    global gt
    while n > 0:
        nxt = min([g for g, p in pending] + [gt + n])
        d = nxt - gt
        if d > 0: t.step(d); gt += d; n -= d
        for (g, p) in [q for q in pending if q[0] == gt]:
            w.swap(p, Block('solid', 'polished_andesite'))
            x, y, z = t.wp(p)
            t.cmd(f'setblock {x} {y} {z} minecraft:polished_andesite')
            pending.remove((g, p))
start_seen = False
def run_to_start(maxgt):
    """advance in 20 gt chunks until the sim's START output rises"""
    global start_seen
    for i in range(0, maxgt, 20):
        advance(20)
        v = w.on(pos['START'])
        if v and not start_seen:
            start_seen = v; return True
        start_seen = v
    return False

press('BR', gt)
FINE = int(sys.argv[4]) if len(sys.argv) > 4 else 0
for i in range(FINE):
    advance(100); check(f'restart+{gt}')
    if bad_total: break
advance(40)
cur = 'E'
for m in range(MOVES):
    if not run_to_start(20000):
        print('no START (game over?)'); break
    advance(300)
    check(f'move {m} start+300')
    opts = [d for d in 'NSEW' if d != {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}[cur]]
    d = rng.choice(opts)
    if d != cur: press('B' + d, gt)
    cur = d
    print('move', m, 'dir', d, 'gt', gt, 'wall', round(time.time() - t0), flush=True)
advance(4000)
check('final')
t.close()
print('TOTAL mismatches', bad_total)
