# Redstone Snake (12×12), pure vanilla redstone

A complete, playable Snake game built only from vanilla redstone components for **Minecraft Java Edition 1.21.11**.
It uses no command blocks, commands, datapacks, mods or plugins. Every block is placed and physically wired:
- the clock
- the direction buttons
- the snake memory
- movement and growth
- wall and self collision
- food placement
- the score counter
- the lamp display
- the WIN and GAME OVER panels
- the restart button

* Board: **12 × 12 cells** (3× the 4×4 prototype).
* You **win when the snake fills all 144 cells** (score 141). The WIN panel lights up.
* The snake starts 3 cells long in the 6th row from the top (north), at the west edge, moving east.

## Files

| file | what |
|---|---|
| `deliverables/RedstoneSnake_12x12.zip` | the world save (unzip into `.minecraft/saves/`) |
| `deliverables/blueprint_overview.png` | top-down map of the whole machine, coloured by subsystem |
| `deliverables/blueprint_cell.png` | one board cell, layer by layer |
| `deliverables/bill_of_materials.md` | block counts, total and per subsystem |
| `deliverables/machine_info.json` | bounding box, spawn, button coordinates |
| `*.py` | the generator, simulator and test benches that produced and verified the world |

## Before you open the world: settings

The machine is about 890 × 800 blocks (most of it is the controller, buried under the board).
Redstone only runs in chunks within your **simulation distance**. The farthest wire is 29 chunks from the spawn platform, so set:

* **Options → Video Settings → Render Distance: 32**
* **Options → Video Settings → Simulation Distance: 32**

Then stay on the platform. If you walk away, part of the machine stops while the rest keeps going, and the game state can become inconsistent. If that happens, come back and press **Restart**.

Use a reasonably strong PC: about 1.1 million blocks are loaded. The world is a void superflat world, in creative mode, at noon, with mobs disabled.

## How to play

You spawn on a glass platform at **(60, 115, 268)**, looking north. In front of and below you are:

* the **score**: three 7-segment lamp digits (0–141) at x 36–84, z 206–243;
* two **status panels** left of the digits: **GAME OVER** (x 0–14) and **WIN** (x 16–30);
* further north, the **board**: a 192 × 192 lamp field at x 0–191, z 0–191, lamps at y 72. Each cell is 16 × 16 blocks:
  * **snake body**: a big lit square of 9 lamp diamonds;
  * **food**: only the centre diamond lit;
  * **empty**: dark.

### Controls

The five stone buttons are on the platform floor, laid out like arrow keys from where you stand:

```
            N (60,115,260)
 W (58,115,262)   E (62,115,262)
            S (60,115,264)
                         R (66,115,268)  = Restart
```

* **Restart (R)**: clears the board, resets the score and panels, writes a fresh 3-cell snake heading east, places the first food and starts the clock.
  * The world is saved idle, so **press Restart to start the first game**.
  * Pressing Restart during a game takes effect at the end of the current step.
* **N / S / E / W**: set the direction for the next step.
  * The snake moves one cell per step in the last accepted direction.
  * A press that would reverse the snake onto itself is ignored.
  * Several presses during one step: the last accepted one wins.
  * Holding a button doesn't matter; a press is a pulse.

### The rules the machine implements

* Each step the head moves one cell.
* Hitting a wall or your own body ends the game: the clock stops and **GAME OVER** lights.
* Moving into the cell the tail is just leaving is allowed, as in classic Snake.
* Eating food adds 1 to the score and grows the snake by one cell immediately. A new food is then placed on an empty cell.
* When the snake covers all 144 cells, **WIN** lights and the clock stops.

### Speed (read this)

The machine is built for reliability first, as agreed. One step takes about **3.6 minutes (≈2,160 redstone ticks)** at the normal 20 game ticks per second. The step after you eat takes longer, because the food scanner searches for an empty cell. Each search attempt takes about 30 s, and each occupied cell it lands on adds about 100 s more. Late in a game, when most cells are occupied, placing one food can take many minutes. Filling the whole board takes thousands of steps, so a full win in real time takes days.

If you want it faster in your own copy, you can raise the game tick rate. This does not change the machine:
1. Open the world to LAN with cheats on.
2. Run `/tick rate 100` (or higher, if your PC keeps up).

The redstone runs identically at any tick rate; it just gets there sooner. (The delivered world itself has cheats off and contains no commands.)

## How it works (short)

* **Board memory**: each cell stores 3 bits in repeater-lock latches:
  * *occupied*;
  * a 2-bit *direction to the next segment toward the head* (E/S/W/N);
  * food = (not occupied, direction bit 0 set).

  Cells are addressed by row select lanes (under the floor) AND column select wires (overhead). A strobe writes the selected cell; reads come back on three bus lanes.
* **Coordinate registers**: three pairs of one-hot shift registers (two-phase master/slave latches) north of the board hold:
  * **H** (head);
  * **T** (tail);
  * **S** (food scanner, a ring that steps diagonally every step).

  They drive the select lines.
* **Controller**: a gate array of about 160 gadgets:
  * OR/NOR gates, D latches, RS latches;
  * four timed "drums" (delay lines with taps at exact tick times) that sequence each step.

  It lies under the whole build, at world y 51–56. Its outputs rise to the board level through torch towers; inputs come down dust stairs.

  Each step, the controller:
  1. writes the old head's direction;
  2. moves H;
  3. reads the new head (food? occupied? wall?);
  4. writes the new head;
  5. unless it ate, reads the tail's direction, clears the tail and moves T;
  6. if the head entered a cell the tail just left, re-checks;
  7. if food is needed, scans S until an empty cell is found and writes the food there.
* **Score**: three ring counters (units, tens, hundreds) with carry latches, decoded to the 7-segment lamps. The score unit compares against 141 to raise **WIN**.
* **Buttons**: each button's press goes straight down through a 2-wide wall-torch column (26 inversions) into the controller.

## Verification

* **Simulator**: a block-level redstone simulator (`sim.py`, game-tick accurate: repeaters, locking, torches, dust shapes, comparators) runs the complete machine (`test_full.py`). It compares the board and score after every step with a reference Snake, and also runs:
  * a timing checker (data and select stable around every write strobe; register inputs stable around every clock; no overlapping clock phases);
  * a ringing detector.

  Results on the final design:
  * **12×12**: 60 steps with eats, a crash and a restart; 0 errors, 0 timing warnings. Earlier revisions ran 80 steps clean.
  * **4×4** (same design, smaller board), random play: 200 steps, 6 games, including **a natural win**; 0 errors.
  * **4×4** following a Hamiltonian cycle: **repeated complete wins** (board filled, score 13 = 4·4−3, WIN lit, GAME OVER dark), each followed by a working restart.
  * **4×4 press-timing stress test**: buttons pressed at random moments around the instant the direction is latched; 150 steps, 68 games, 0 errors.
* **Real Minecraft**: the exported world runs on a **Paper 1.21.11** server with the vanilla redstone implementation (`test_paper_full.py`). The server and the simulator run in lock-step with `/tick step`, with identical button presses, and every block of the machine is compared.
  * The 4×4 machine matched **block for block (0 mismatches)** through restart, moves, presses and a crash into the wall.
  * The 12×12 machine (the delivered design) matched block for block through restart and 5 moves with button presses.
  * Commands were used only by the test harness to step time and simulate button presses. The delivered world has none.
* **The delivered save was read back** and compared with the simulator: identical, with no pending scheduled ticks.

## Known limitations

* **Slow**: about 3.6 minutes per step at 20 TPS (see *Speed*). A complete win is theoretically reachable and verified on the 4×4 build, but takes days in real time on 12×12.
* **Needs render and simulation distance 32** and staying on the platform, because the machine is wider than a smaller simulation distance covers.
* **Food placement is deterministic**: a pseudo-random scanner, not true randomness. It walks the board diagonally one cell per step and takes the first empty cell. Food positions repeat for identical play.
* **Input timing**:
  * The direction is latched at the start of each step.
  * A press made in the first instant of a step may apply to the next step instead.
  * Presses are only checked against the snake's current direction, so pressing, e.g., N then S within one step while moving E makes the snake go S.
* **Not tested with a real player client**. The in-game tests used a dedicated Paper server with force-loaded chunks and simulated presses. A Paper server with vanilla redstone is not literally the singleplayer client.
* **Unloading chunks mid-step** (walking away, lowering the simulation distance) can corrupt the state. Press Restart to recover.
* No sound and no pause button.

## Rebuilding / testing

```
python3 export.py 12                    # build, settle, export world + blueprints + BOM (~2 min)
python3 test_full.py 12 60 5            # full 12x12 machine vs reference (simulator)
python3 test_full.py 4 400 1 ham        # 4x4, Hamiltonian play: repeatedly wins
python3 test_paper_full.py 4 10 3       # lock-step diff against a Paper 1.21.11 server (needs ./paper)
```
