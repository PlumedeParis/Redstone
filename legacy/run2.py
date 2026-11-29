import sys, os, random
sys.argv = ['x', os.environ.get('N', '3')]
exec(open('/home/claude/snake/test_board2.py').read())
rng = random.Random(int(os.environ.get('SEED', '1')))
m = Snake(N, 16, seed_cell=SEED)
OPP = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}
cur = 'E'; games = 0; mism = 0
for step in range(int(os.environ.get('STEPS', '30'))):
    if m.gameover:
        print('game over tick', m.ticks, 'score', m.score, 'len', len(m.snake_cells()))
        restart(); m.restart(); cur = 'E'; games += 1
    opts = [d for d in 'NSEW' if d != OPP[cur]]
    hx, hy = [c for c in m.cells() if m.H[c]][0]
    safe = [d for d in opts if 0 <= hx+DIRS[d][0] < N and 0 <= hy+DIRS[d][1] < N and not m.O[(hx+DIRS[d][0], hy+DIRS[d][1])]]
    d = rng.choice(safe) if (safe and rng.random() < 0.85) else rng.choice(opts)
    if m.force_grow: d = 'E'
    cur = d
    eat, anyh, coll = tick(m, d)
    if not any(m.F.values()) and not m.gameover:
        empty = [c for c in m.cells() if not m.O[c]]
        if empty:
            tgt = rng.choice(empty); place_food(*tgt); m.F[tgt] = 1
    st = cellstate(); got = show(st); exp = m.show()
    simF = sorted(k for k, v in st.items() if v['F']); modF = sorted(c for c in m.cells() if m.F[c])
    ok = got.replace('*', '.') == exp.replace('*', '.') and simF == modF and ((coll or not anyh) == m.gameover)
    if not ok:
        mism += 1
        print(f'MISMATCH step {step} dir {d} eat={eat} anyh={anyh} coll={coll} over={m.gameover}')
        print(got); print('expected'); print(exp); print(simF, modF); break
print('games', games, 'ticks', step+1, 'mismatches', mism, 'burnouts', w.burnouts[:3], 'score', m.score)
