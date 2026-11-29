"""measure worst-case select->bus latency and other delays on an N board"""
import sys, time
import plant_driver as pd
N = int(sys.argv[1]) if len(sys.argv) > 1 else 12
t0 = time.time()
dr = pd.Driver(N); w = dr.w
print('blocks', len(w.b), 'build+settle', round(time.time()-t0,1))
dr.restart(200)
print('restart done', round(time.time()-t0,1))
def goto(cx, cy):
    # move H from (2,y0) to (cx,cy) without writes
    for _ in range(cx - 2): dr.shift('H', 'E')
    y0 = N // 2 - 1
    for _ in range(cy - y0): dr.shift('H', 'S')
    for _ in range(y0 - cy): dr.shift('H', 'N')
def measure(label):
    dr.select(''); dr.run(250)
    t = w.time; dr.select('H')
    seen = None
    for i in range(400):
        dr.run(1)
        if dr.bus('bO') and seen is None: seen = (w.time - t) // 2
    print(label, 'select->bO rt', seen)
    t = w.time; dr.select(''); off = None
    for i in range(400):
        dr.run(1)
        if not dr.bus('bO') and off is None: off = (w.time - t) // 2
    print(label, 'deselect->bO off rt', off)
measure('cell (2,y0)')
goto(N - 1, N - 1)
dr.select('H'); dr.run(250); dr.write(1, 0, 0, settle=80)
measure(f'cell ({N-1},{N-1})')
# ANY after shift
t = w.time; dr.lane(('HX','P'), True); dr.run(20); dr.pulse([('HX','phi1')]); dr.pulse([('HX','phi2')])
seen=None
for i in range(200):
    dr.run(1)
    if not dr.bus('ANYX') and seen is None: seen = (w.time - t)//2
print('shift out -> ANYX off rt', seen)
print('total sim', round(time.time()-t0,1))
