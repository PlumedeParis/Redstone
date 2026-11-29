from sim import *
from render import render
w = World()
# floor y=0 for x 0..12, z 0..6
for x in range(0,13):
    for z in range(0,7):
        w.solid((x,0,z),'smooth_stone')
# lane at z=2 under floor: supports y=-2, dust y=-1, with lever source at x=0
for x in range(0,13): w.solid((x,-2,2),'stone')
w.solid((0,-1,1)); lev = w.lever((0,-1,2), attach=N)  # lever attached to block north
w.dust((1,-1,2)); w.dust((2,-1,2)); w.rep((3,-1,2),E); P=(4,-1,2); w.solid(P)
w.dust((5,-1,2)); w.dust((6,-1,2))
# tap: hole in floor at (4,0,2) torch on P, G at (4,1,2)
del w.b[(4,0,2)]; w.torch((4,0,2)); G=(4,1,2); w.solid(G)
# second input to G: a lever-driven repeater from north
w.solid((4,1,0)); lev2=w.lever((4,2,0), attach=D)
w.rep((4,1,1),S)
# NOR output: wall torch east of G, repeater east
w.wtorch((5,1,2),E); out=w.rep((6,1,2),E); w.solid((7,1,2))
# overhead dust from (7,1,2)'s top: riser
w.dust((7,2,2)); w.glass((8,2,2)); w.dust((8,3,2)); w.glass((9,2,2)); w.dust((9,3,2))
# tap down onto block (10,1,2)
w.solid((10,1,2)); w.dust((10,2,2))
w.rep((11,1,2),E); w.lamp((12,1,2))
w.finalize(); w.settle_initial()
def st(): return dict(lane=w.b[(5,-1,2)].power, torch0=w.b[(4,0,2)].lit, G=w.on(G), nor=w.b[(5,1,2)].lit, outrep=w.b[(6,1,2)].powered, ov=w.b[(9,3,2)].power, tapdust=w.b[(10,2,2)].power, lamp=w.b[(12,1,2)].lit)
print('init', st())
w.set_lever((0,-1,2),True); w.run(20); print('lane on', st())
w.set_lever((0,-1,2),False); w.run(20); print('lane off', st())
w.set_lever((4,2,0),True); w.run(20); print('side on', st())
print(w.b[(7,2,2)].conn, w.b[(10,2,2)].conn)
print(render(w,1,0,12,0,6,True))
