import sys, time
from sim import *
import machine, check
N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
t0 = time.time()
w = World(); P = machine.Plant(N).build(w)
w.finalize()
print('blocks', len(w.b), 'build', round(time.time()-t0,1))
nl = check.net_labels(w)
bad = [x for x in nl if not all(l.startswith(('c','col','Y','stair','desc','H','T','S','L','br','bb','bj','trunk','lane','inj','tap')) for l in x[0])]
print('mixed nets', len(nl))
for x in nl[:40]: print('  ', x)
import re
def ok(labs):
    s = set(re.sub(r'\d+','#',l) for l in labs)
    allowed = [{'bb-#.#','lane'},{'bb-#.#','bj-#.#','lane'},{'SY#.stair','Y#'},{'TY#.stair','Y#'},{'HY#.stair','Y#'},{'ALLY#.stair','Y#'},
               {'SX#.stair','colX#'},{'TX#.stair','colX#'},{'HX#.stair','colX#'},{'ALLX#.stair','colX#'},{'bj-#.#','L-#'},{'bb-#.#','bj-#.#'}]
    return any(s <= a for a in allowed)
print('UNEXPECTED', [x for x in nl if not ok(x[0])])
import check
hz = check.hazards(w)
print('hazards', len(hz))
