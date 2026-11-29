# Redstone Snake — handoff for Claude Code

## Goal (from the user)
Build a complete, working Snake game in pure vanilla redstone for Minecraft Java 1.21.11. Rules:
- No command blocks, commands, datapacks, mods or plugins.
- **Deliverable is now a Minecraft world save with the machine already built in it**, replacing the earlier `.schem`. A `.schem` export is optional.
- Required systems: game clock, direction buttons, snake position storage, movement, collision (walls and self), food generation, score counter, lamp display, restart button.
- Everything must be physically wired. Nothing fake or decorative.
- If the full machine is too much, reduce the resolution instead of faking anything.
- If it can't be tested in game, say so clearly.

Extra deliverables:
- README (how to play)
- top-down blueprint PNG
- bill of materials
- controls explanation
- known limitations

## Status
| Part | State |
|---|---|
| Block-level redstone simulator (`sim.py`) | done |
| Cell tile v2 (`tile2.py`) + board/lanes (`grid2.py`) | done, verified |
| Reference game models (`model.py`, `model2.py`) | done |
| Periphery (clock/sequencer, buttons, FIFO, food ring, buses, score, game over, restart) | **not started** (design below) |
| Full-machine simulation | not started |
| World-save export (or `.schem`) | not started |
| README / blueprint / BOM | not started |

### Verification so far
- **Simulator tests:** the harness drives the lanes with levers and compares against `model2.Snake2`.
  - 3×3 board: 20 ticks, 0 mismatches.
  - 4×4 board, seeds 11 and 12 (one with shuffled tie order): 60 ticks each, several games, 0 mismatches, 0 torch burnouts.
  - Command: `PW=22 GAP=12 N=4 STEPS=60 SEED=11 SHUF=1 python3 run3.py`
- **Model check:** `model2.py` is a tail-first model. It matched a plain deque-based Snake over 4000 random games.
- **Never tested in Minecraft.** The simulator follows MC semantics, but quasi-connectivity and update-order edge cases may differ.

## Simulator (`sim.py`): what it models
- **Power rules:**
  - Strong and weak power.
  - Dust gives direct power downward and into the sides it connects to.
  - Dust connections follow MC's shape rules: isolated dust is a cross.
  - Dust climbs onto glass but can't come back down from glass. A descent needs a solid support under the upper dust.
  - Dust ignores power from blocks that are only weakly powered by dust.
- **Components:**
  - Repeaters: delay, locking from the side (only by diodes). In `World.rep(p, out, delay)`, `out` is the **output** direction. In Minecraft block state, `facing` = the side the input comes from = `-out`.
  - Wall and standing torches: weak power to all neighbours except the attachment block, strong power to the block above. Burnout tracking is on.
  - Lamps, copper bulbs, comparators, buttons, levers.
- **Engine:** game-tick scheduled updates. `SHUF=1` randomizes tie order to catch race conditions.
- **`World.finalize()`:** checks supports, computes dust connections, builds nets.
- **`check.py`:** `hazards()` finds dust next to strongly powered blocks. `net_labels()` finds dust nets that accidentally merge differently-labelled wires.

## Fabric conventions (`fabric.py`), per vertical layer
| y | Contents |
|---|---|
| -5 | ring supports |
| -4 | food-scanner ring (runs along x under each tile row, z = row*TD + 40) |
| -2 | lane supports |
| -1 | global **lanes**: one dust line per signal, running along x through a whole row |
| 0 | floor (holes for taps and injections) |
| 1 | logic layer A |
| 2 | overhead supports (glass; solid only where an overhead line descends; never above torches) |
| 3 | overhead dust: links between neighbouring cells |
| 5 | lamps |

**Lane taps and injections:**
- **Tap:** a torch at y=0 under the gate block reads NOT(lane).
- **Injection (bus):** dust at y=0 under a torch or a strongly powered block puts a signal onto a bus lane.
- Control lanes flow **east** (driven from x = -2). Bus lanes flow **west**.

## Cell architecture (`tile2.py`, TW=32 by TD=44 blocks per cell)
No pointers are stored in cells.

**Tokens:**
- Head token: latches Hm (master) and Hs (slave). Tail token: Tm and Ts. All are fed from the incoming-link node XD.
- A = H ∧ PHM, B = T ∧ PTM, Tok = A ∨ B.
- Exit to neighbour d: X_d = Tok ∧ MD_d. MD_d is a global direction lane, time-multiplexed: head direction during the head phase, tail direction during the tail phase.

**Latches:**
- O (occupancy): set by H, reset by B' or restart.
- F (food): set by a stretched food-set pulse, reset by H' or restart.

**Buses:**
- EAT = Hm ∧ F, COLL = Hm ∧ O, ANYF = any food present.
- COLL must be sampled in a window after PHM and before PHS.

**Food:**
- A pulse travels along the y=-4 ring. Each tile has a pillar reading it.
- The PFP lane pulse sets F in the tile where the ring pulse currently is, if that tile is empty (the GFS gate).
- At most one hit is allowed. Ring pulse width + PFP width must be smaller than the *relative* per-tile delay between ring and PFP.
  - **TODO:** measure the PFP per-tile lane delay. Ring per-tile delay is 8 rt (RING_REPS). Probably raise it to about 12–16 rt so eastbound rows can't double-hit.

**Restart:**
- The NR lanes go off (R active) and all MD lanes are off. Then pulse PHM, PHS, PTM and PTS.
- The seed tile injects R into XD, so the head and tail land at the seed cell (0, 1). O and F are cleared by R.
- First tick is a forced grow, heading east.

**Lane z offsets within a row:**
```
8 MDE, 10 MDN, 14 PHS, 16 PHM, 18 PTM, 20 PTS, 22 MDW, 24 PTM, 26 PHS,
28 COLL(bus), 30 EAT(bus), 32 MDS, 34 NR, 36 NR, 38 PFP, 40 ring(y=-4), 42 ANYF(bus)
```

## Tick sequence (tail-first; this is what `model2.Snake2` and `run3.tick3` do)
1. Latch DirL from the direction register. Compute TH = (EL ∨ GROW) ∧ ¬FULL. TH means "hold the tail": the snake grows this tick.
2. If not TH: MD = tail direction (`HD[LS-1]`). Pulse PTM, then PTS. Then MD off.
3. If no food (¬ANYF): pulse PFP.
4. MD = DirL. Pulse PHM (about 22 rt). Then MD off.
5. Wait about 48 rt, then sample the EAT bus and the COLL bus. Wall: an OR of all edge-exit links.
6. Pulse PHS.
7. Push DirL into the HD FIFO. If TH, shift LS (one-hot length pointer). Then GROW = 0, EL = EAT, score += EAT. COLL or WALL → game over (clock stops).

**Timings that work in the simulator:** PW = 22 rt, GAP = 12–22 rt. A head move takes about 18 rt after the PHM edge.

## Periphery design (to build)
**Placement:** west of the board (x < -2). The control unit sits north-west (z < -10).

**Control trunks:**
- One trunk per signal: MDE, MDN, MDW, MDS, PHS, PHM, PTM, PTS, NR, PFP.
- Trunks run along z at y=-6, spaced about 5 apart in x.
- Branches: rise with a 3-step staircase to y=-3, run east above the other trunks, rise again to y=-1, and join the lane at x=-2.
- Add delay on each row's branch so every row gets each signal with the same total delay. Cross-row moves depend on rows being in sync.
- Bus lanes (COLL, EAT, ANYF) continue west at y=-1, past the trunks, then go down to bus trunks.

**Wall detection:**
- Edge exits: XO_N column 14 (north edge), XO_S column 12 (south), XO_E row 6 (east), XO_W row 20 (west), all at y=3.
- Each edge exit enters a perimeter collector through a repeater (a diode).
- The collector can set the game-over latch directly. An exit only lights when the head actually leaves the board.
- Never land an input on a collector repeater's side: that would lock it.

**Direction input:**
- 4 buttons → one-hot direction register (pressing one resets the others).
- At tick start the register is copied to DirL.
- Reversing direction is not blocked: it is a self-collision.

**HD FIFO:**
- M = 8 stages, 2 bits each, built from master-slave repeater-lock latches.
- LS is a one-hot pointer, P0…P(M-1). Its master inputs are ANDed with ¬R so restart clears it.
- Tail direction = OR over k of (P_k ∧ HD[k-1]), then decoded to the MD lanes.
- FULL = P(M-1), which caps the length at 8.

**Food ring:**
- Use a **free-running** torch-loop oscillator plus an edge detector. Self-starting, so no loading problem.
- Its output feeds an open-ended serpentine through all rows. Either reverse the pillars on odd rows, or use a y=-7 return line so all rows run east.
- Period ≥ the ring traversal time. Food position is pseudo-random because the tick length varies.

**Sequencer:**
- A repeater delay line triggered once per tick. Taps produce the phase pulses.
- Tail phases are gated by ¬TH. PFP is gated by ¬ANYF.
- The end of the line retriggers the start unless game over.
- The restart button runs its own sequence: R window + PHM, PHS, PTM, PTS pulses; reset DirReg to E, GROW = 1, EL = 0, score = 0; clear game over.

**Score:** a binary ripple counter (T flip-flops) on lamps, incremented by EAT.

**Display:** current lamps per cell are small. Enlarge them to a lamp panel per cell so the board is readable from a viewing platform. `play_view.png` shows the intended look.

## World-save export (new requirement)
- Write a Java 1.21.11 world: `level.dat` plus Anvil `region/r.x.z.mca` files.
- Use a superflat or void generator. Set spawn on a viewing/control platform south of the board.
- **Look up the exact DataVersion for 1.21.11. Don't guess.** The chunk format is 1.18+: `sections`, `block_states` palette + packed long array, and `Status = "minecraft:full"`.
- Repeaters, comparators and torches need correct block states:
  - repeater `facing` = input side
  - `delay`, `locked`, `powered` set to their settled values
  - dust `north`/`south`/`east`/`west` = side/up/none, plus `power`
  - lamps `lit`, torches `lit`
  - Write the simulator's **settled initial state** into the world so nothing has to update on load.
- Shift the machine's coordinates to sit above ground: the design uses y=-5…5.
- A Python library such as `amulet-core` or `mcworldlib` may help. Writing NBT and region files by hand is also feasible.
- **Validate:** re-read the world, compare every block against the simulator, and check that chunks load.
- If possible, test in a real 1.21.11 client or server: a Paper 1.21.11 server is available. That would be the first in-game test.

## Files
| File | Purpose |
|---|---|
| `sim.py` | simulator |
| `render.py` | ASCII layer renderer |
| `check.py` | wiring hazard checks |
| `fabric.py` | layer helpers |
| `tile2.py`, `grid2.py` | **current** cell and board |
| `tile.py`, `grid.py`, `test_board.py`, `test_random.py`, `run2.py`, `model.py` | old v1 / head-first versions, kept for reference |
| `test_board2.py` | lever-driven harness |
| `run3.py` | randomized test against `model2` |
| `model2.py` | tail-first reference model |
| `preview.py`, `arch.py`, `playview.py` | image generators |

## Known limitations (planned)
- About 6×6 board, max length 8.
- Slow: about 15–30 s per move.
- Large: about 250×300 blocks.
- Reversing into your neck kills you.
- Food placement is pseudo-random.
