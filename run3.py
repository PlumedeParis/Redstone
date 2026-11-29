import sys, os, random
sys.argv = ['x', os.environ.get('N', '3')]
_src = open('/home/claude/snake/test_board2.py').read()
exec(_src.split("MD = {'N'")[0])
_pf = _src.split('def place_food')[1].split('\n\n')[0]
exec('def place_food' + _pf)
from model2 import Snake2
MD = {'N': 'MDN', 'S': 'MDS', 'E': 'MDE', 'W': 'MDW'}
rng = random.Random(int(os.environ.get('SEED', '1')))
M = int(os.environ.get('M', '8'))
m = Snake2(N, M, seed_cell=SEED)
def tick3(m, d, food):
    m.dirreg = d
    TH = (m.EL or m.GROW) and m.LS < m.m - 1
    if not TH:
        tdir = m.HD[m.LS - 1]
        setlane(MD[tdir], True); pulse('PTM'); pulse('PTS', 4); setlane(MD[tdir], False)
    if food is not None: place_food(*food)
    setlane(MD[d], True); pulse('PHM'); setlane(MD[d], False)
    w.run(2*24)
    eat = bus('EAT'); coll = bus('COLL')
    pulse('PHS', 4)
    anyh = any(v['H'] for v in cellstate().values())
    m.tick(food)
    return eat, coll, anyh
OPP = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}
cur = 'E'; mism = 0; games = 0
for step in range(int(os.environ.get('STEPS', '30'))):
    if m.gameover:
        print('game over tick', m.ticks, 'score', m.score)
        restart(); m.restart(); cur = 'E'; games += 1
    opts = [d for d in 'NSEW' if d != OPP[cur]]
    hx, hy = [c for c in m.cells() if m.H[c]][0]
    safe = [d for d in opts if 0 <= hx+DIRS[d][0] < N and 0 <= hy+DIRS[d][1] < N and not m.O[(hx+DIRS[d][0], hy+DIRS[d][1])]]
    d = rng.choice(safe) if (safe and rng.random() < 0.85) else rng.choice(opts)
    if m.GROW: d = 'E'
    cur = d
    food = None
    if not any(m.F.values()):
        TH = (m.EL or m.GROW) and m.LS < m.m - 1
        # emulate model: food placed after tail move into an empty cell
        Ot = dict(m.O)
        if not TH:
            for c in m.cells():
                if m.T[c]: Ot[c] = 0
        empty = [c for c in m.cells() if not Ot[c]]
        food = rng.choice(empty) if empty else None
    eat, coll, anyh = tick3(m, d, food)
    st = cellstate(); got = show(st); exp = m.show()
    simF = sorted(k for k, v in st.items() if v['F']); modF = sorted(c for c in m.cells() if m.F[c])
    ok = got.replace('*', '.') == exp.replace('*', '.') and simF == modF and ((coll or not anyh) == m.gameover)
    if not ok:
        mism += 1
        print(f'MISMATCH step {step} dir {d} eat={eat} coll={coll} anyh={anyh} over={m.gameover}')
        print(got); print('expected'); print(exp); print(simF, modF); break
print('games', games, 'ticks', step+1, 'mismatches', mism, 'burnouts', w.burnouts[:3], 'score', m.score)
