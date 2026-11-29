"""In-game differential testing: run the same stimulus in the simulator and in a
real Paper 1.21.11 server (vanilla redstone implementation) and diff every block.

Inputs are applied as /setblock swaps between a solid block and a redstone block
(test stimulus only).  Time is advanced with /tick freeze + /tick step so both
sides see exactly the same number of game ticks."""
import os, shutil, time, re
import nbt, mcworld, mcserver
from sim import *

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'template', 'level.dat')


def make_level_dat(path, spawn=(0, 100, 0), name='Redstone Snake', for_delivery=False):
    d = nbt.read_gz(TEMPLATE)
    D = d['Data']
    D['LevelName'] = name
    D['spawn']['pos'] = nbt.IntArray(list(spawn))
    D['GameType'] = nbt.Int(1)
    gr = D['game_rules']
    gr['minecraft:advance_time'] = nbt.Byte(0)
    gr['minecraft:advance_weather'] = nbt.Byte(0)
    gr['minecraft:spawn_mobs'] = nbt.Byte(0)
    gr['minecraft:spawn_monsters'] = nbt.Byte(0)
    gr['minecraft:spawn_patrols'] = nbt.Byte(0)
    gr['minecraft:spawn_phantoms'] = nbt.Byte(0)
    gr['minecraft:spawn_wandering_traders'] = nbt.Byte(0)
    gr['minecraft:fall_damage'] = nbt.Byte(0)
    D['DayTime'] = nbt.Long(6000); D['Time'] = nbt.Long(6000)
    if for_delivery:
        for k in ('Bukkit.Version', 'paperSpawnDimension'): D.pop(k, None)
        D['ServerBrands'] = nbt.List(8, ['vanilla'])
        D['WasModded'] = nbt.Byte(0)
        D['DataPacks']['Enabled'] = nbt.List(8, ['vanilla'])
        D['allowCommands'] = nbt.Byte(0)
    nbt.write_gz(path, d)


def deploy(chunks, worlddir, spawn=(0, 100, 0), for_delivery=False, name='Redstone Snake'):
    if os.path.exists(worlddir): shutil.rmtree(worlddir)
    os.makedirs(worlddir)
    make_level_dat(os.path.join(worlddir, 'level.dat'), spawn, name, for_delivery)
    mcworld.write_regions(chunks, os.path.join(worlddir, 'region'))


class Diff:
    """paired sim/game test bench"""
    def __init__(self, w, offset=(0, 64, 0), world='snaketest'):
        self.w, self.off = w, offset
        self.worlddir = os.path.join(mcserver.PAPER, world)
        chunks = mcworld.build_chunks(w, offset)
        deploy(chunks, self.worlddir)
        for extra in ('world_nether', 'world_the_end', world + '_nether', world + '_the_end'):
            p = os.path.join(mcserver.PAPER, extra)
            if os.path.exists(p): shutil.rmtree(p)
        self.srv = mcserver.Server(world)
        self.cmd('tick freeze')
        xs = [p[0] for p in w.b]; zs = [p[2] for p in w.b]
        x0, x1 = min(xs) + offset[0], max(xs) + offset[0]
        z0, z1 = min(zs) + offset[2], max(zs) + offset[2]
        for cx in range(x0 >> 4, (x1 >> 4) + 1):
            for cz in range(z0 >> 4, (z1 >> 4) + 1):
                self.cmd(f'forceload add {cx*16} {cz*16}')
        time.sleep(2)
        self.chunkkeys = list(chunks.keys())

    def cmd(self, c): return self.srv.cmd(c)

    def wp(self, p): return (p[0]+self.off[0], p[1]+self.off[1], p[2]+self.off[2])

    def set_input(self, p, on, mat='white_concrete'):
        """swap block at sim pos p between a solid block and a redstone block"""
        blk = Block('rblock', 'redstone_block') if on else Block('solid', mat)
        self.w.swap(p, blk)
        x, y, z = self.wp(p)
        self.cmd(f'setblock {x} {y} {z} {"minecraft:redstone_block" if on else "minecraft:" + mat}')

    def gametime(self):
        return int(re.search(r'(-?\d+)', self.cmd('time query gametime')).group(1))

    def step(self, gt):
        self.w.run(gt)
        t_start = self.gametime()
        self.cmd(f'tick step {gt}')
        t0 = time.time()
        while self.gametime() < t_start + gt:
            if time.time() - t0 > gt / 20 + 60: raise RuntimeError('step timeout')
            time.sleep(0.05)

    def snapshot(self):
        self.cmd('save-all flush')
        time.sleep(0.5)
        blocks, ticks = mcworld.read_regions(os.path.join(self.worlddir, 'region'))
        return blocks

    def diff(self, ignore=('power',), label=''):
        blocks = self.snapshot()
        bad = mcworld.compare(self.w, self.off, blocks, ignore)
        if bad:
            print(f'[{label}] {len(bad)} mismatches')
            for q, e, g in bad[:15]:
                sp = (q[0]-self.off[0], q[1]-self.off[1], q[2]-self.off[2])
                lb = self.w.b[sp].label if sp in self.w.b else None
                print('   ', sp, lb, 'sim', e, 'game', g)
        return bad

    def close(self): self.srv.stop()
