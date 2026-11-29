import sys, random
sys.argv = ['x', sys.argv[1] if len(sys.argv) > 1 else '4', '']
exec(open('/home/claude/snake/test_board.py').read().split("moves = sys.argv[2]")[0])
seed = int(__import__('os').environ.get('SEED', '1'))
rng = random.Random(seed)
m = Snake(N, 16, seed_cell=SEED)
games = 0; mism = 0; ticks = 0
OPP = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}
cur = 'E'
for step in range(int(__import__('os').environ.get('STEPS', '40'))):
    if m.gameover:
        print('game over at tick', m.ticks, 'score', m.score, 'len', len(m.snake_cells()), 'coll', coll, 'anyh', anyh, '-> restart')
        setlane('NR', False); w.run(60)
        for p in ('PHM', 'PHS', 'PTM', 'PTS'): pulse(p)
        setlane('NR', True); w.run(60)
        m.restart(); cur = 'E'; games += 1
    # choose a direction: mostly safe, sometimes random
    opts = [d for d in 'NSEW' if d != OPP[cur]]
    hx, hy = [c for c in m.cells() if m.H[c]][0]
    safe = [d for d in opts if 0 <= hx+DIRS[d][0] < N and 0 <= hy+DIRS[d][1] < N
            and not m.O[(hx+DIRS[d][0], hy+DIRS[d][1])]]
    d = rng.choice(safe) if (safe and rng.random() < 0.85) else rng.choice(opts)
    if m.force_grow: d = 'E'
    cur = d
    eat, anyh, coll = tick(d)
    ticks += 1
    # food placement (model chooses a random empty cell when no food)
    if not any(m.F.values()) and not m.gameover:
        empty = [c for c in m.cells() if not m.O[c]]
        if empty:
            tgt = rng.choice(empty)
            place_food(*tgt); m.F[tgt] = 1
    st = cellstate()
    got = show(st); exp = m.show()
    simF = sorted(k for k, v in st.items() if v['F'])
    modF = sorted(c for c in m.cells() if m.F[c])
    ok = (got.replace('*', '.') == exp.replace('*', '.')) and simF == modF and (coll or not anyh) == m.gameover
    if not ok:
        mism += 1
        print(f'MISMATCH step {step} dir {d} eat={eat} anyh={anyh} coll={coll} over={m.gameover}')
        print(got); print('expected'); print(exp); print(simF, modF)
        break
print('games', games, 'ticks', ticks, 'mismatches', mism, 'burnouts', w.burnouts[:3], 'score', m.score)
