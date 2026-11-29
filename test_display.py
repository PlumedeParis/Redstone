"""Render the lamp layer of a 3x3 display board for a few cell states (sim + optional Paper)."""
import sys
from sim import *
import ram, machine
from fabric import Fab
from PIL import Image
GAME = 'game' in sys.argv
w = World(); f = Fab(w)
N = 3
for r in range(N):
    for c in range(N):
        ram.build_cell(w, f, 16 * c, 16 * r, tag=f'c{c}r{r}.')
        ram.build_display(w, 16 * c, 16 * r, tag=f'c{c}r{r}.')
for x in range(16 * N):
    for z in range(16 * N):
        if (x, z) not in f.floor_holes and (x, 0, z) not in w.b: w.solid((x, 0, z), 'smooth_stone')
for (x, z) in f.floor_holes: w.solid((x, -1, z), 'stone')
# force cell latch X blocks directly by replacing the data repeaters' state via a test: we set
# O / D0 with redstone blocks placed next to the X blocks (test only)
w.finalize(); w.settle_initial()
def setbit(c, r, zb, v):
    p = (16 * c + 7, 1, 16 * r + zb)       # east of X: empty position
    if v: w.b[p] = Block('rblock'); w._dirty.add(p); w.propagate()
    elif p in w.b: del w.b[p]; w._dirty.add(p); w.propagate()
# X is a solid block: an adjacent redstone block does not power it. Use the DR repeater instead:
def force(c, r, zb, v):
    p = (16 * c + 5, 1, 16 * r + zb)
    b = w.b[p]; b.powered = v; w._dirty.add(p); w.propagate()
states = {(0, 0): (1, 0), (1, 1): (0, 1), (2, 2): (1, 1), (2, 0): (1, 0)}
for c in range(N):
    for r in range(N):
        if (c, r) not in states: states[(c, r)] = (0, 0)
for (c, r), (o, d0) in states.items():
    force(c, r, 4, bool(o)); force(c, r, 8, bool(d0))
w.run(400)
img = Image.new('RGB', (16 * N, 16 * N), (30, 30, 30))
for x in range(16 * N):
    for z in range(16 * N):
        b = w.b.get((x, 8, z))
        if b and b.kind == 'lamp': img.putpixel((x, z), (255, 210, 90) if b.lit else (90, 60, 40))
img.resize((16 * N * 8, 16 * N * 8), Image.NEAREST).save('out_display_test.png')
print('burnouts', w.burnouts[:3])
lit = {(c, r): sum(1 for x in range(16 * c, 16 * c + 16) for z in range(16 * r, 16 * r + 16)
                   if w.b.get((x, 8, z)) and w.b[(x, 8, z)].kind == 'lamp' and w.b[(x, 8, z)].lit) for c in range(N) for r in range(N)}
print(lit)
