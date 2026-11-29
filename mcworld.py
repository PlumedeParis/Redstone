"""Export a simulator World to Minecraft Java 1.21.11 region files and read them back.

 * DataVersion 4671 (from the 1.21.11 server jar's version.json)
 * 1.18+ chunk format: sections / block_states palette + packed longs (no spanning)
 * block states are the simulator's settled values (powered/lit/locked/power)
 * pending scheduled ticks (e.g. a running clock) are written as block_ticks
"""
import os, struct, zlib, time, math
from collections import defaultdict
import nbt
from nbt import Byte, Int, Long, Compound, List, LongArray, IntArray
from sim import *

DATA_VERSION = 4671
MIN_SECTION, MAX_SECTION = -4, 19          # y -64 .. 319


def _dir(d): return DIRNAME[d]


def block_state(w, p, b):
    """(name, props dict) for simulator block b at p"""
    k = b.kind
    if k == 'solid':
        return 'minecraft:' + (b.mat or 'stone'), {}
    if k == 'rblock':
        return 'minecraft:redstone_block', {}
    if k == 'glass':
        return 'minecraft:' + (b.mat or 'glass'), {}
    if k == 'dust':
        props = {_dir(h): b.conn[h] for h in HOR}
        props['power'] = str(b.power)
        return 'minecraft:redstone_wire', props
    if k == 'rep':
        return 'minecraft:repeater', {
            'facing': _dir(neg(b.out)), 'delay': str(b.delay),
            'locked': 'true' if w.rep_locked(p, b) else 'false',
            'powered': 'true' if b.powered else 'false'}
    if k == 'cmp':
        return 'minecraft:comparator', {
            'facing': _dir(neg(b.out)), 'mode': b.mat or 'compare',
            'powered': 'true' if b.outsig > 0 else 'false'}
    if k == 'torch':
        return 'minecraft:redstone_torch', {'lit': 'true' if b.lit else 'false'}
    if k == 'wtorch':
        return 'minecraft:redstone_wall_torch', {'facing': _dir(b.out), 'lit': 'true' if b.lit else 'false'}
    if k == 'lamp':
        return 'minecraft:redstone_lamp', {'lit': 'true' if b.lit else 'false'}
    if k == 'bulb':
        return 'minecraft:' + (b.mat or 'waxed_copper_bulb'), {
            'lit': 'true' if b.lit else 'false', 'powered': 'true' if b.bpow else 'false'}
    if k in ('button', 'lever'):
        a = b.attach
        if a == D: face, facing = 'floor', 'north'
        elif a == U: face, facing = 'ceiling', 'north'
        else: face, facing = 'wall', _dir(neg(a))
        name = 'minecraft:' + (b.mat or ('stone_button' if k == 'button' else 'lever'))
        return name, {'face': face, 'facing': facing, 'powered': 'true' if b.powered else 'false'}
    raise ValueError(k)


def _pack(indices, bits):
    per = 64 // bits
    out = []
    for i in range(0, len(indices), per):
        v = 0
        for j, x in enumerate(indices[i:i+per]):
            v |= x << (bits * j)
        if v >= 1 << 63: v -= 1 << 64
        out.append(v)
    return out


def _unpack(longs, bits, n=4096):
    per = 64 // bits; mask = (1 << bits) - 1; out = []
    for v in longs:
        if v < 0: v += 1 << 64
        for j in range(per):
            out.append((v >> (bits * j)) & mask)
            if len(out) == n: return out
    return out


def _stateC(name, props):
    c = Compound(Name=name)
    if props: c['Properties'] = Compound(props)
    return c


def build_chunks(w, offset, extra=None, biome='minecraft:the_void'):
    """returns {(cx,cz): chunk Compound}.  offset added to sim coords.
    extra: optional {(x,y,z) world: (name, props)} non-redstone decoration."""
    ox, oy, oz = offset
    blocks = {}
    for p, b in w.b.items():
        if b.kind == 'air': continue
        blocks[(p[0]+ox, p[1]+oy, p[2]+oz)] = block_state(w, p, b)
    if extra:
        for q, st in extra.items():
            if q in blocks: raise ValueError(f'decoration overlaps machine at {q}')
            blocks[q] = st
    # pending ticks -> block_ticks
    ticks = defaultdict(list)
    for (t, prio, _k, p) in getattr(w, 'queue', []):
        q = (p[0]+ox, p[1]+oy, p[2]+oz)
        name = blocks[q][0]
        ticks[(q[0] >> 4, q[2] >> 4)].append(Compound(
            i=name, x=Int(q[0]), y=Int(q[1]), z=Int(q[2]), t=Int(t - w.time), p=Int(prio)))
    bents = defaultdict(list)
    for p, b in w.b.items():
        if b.kind == 'cmp':
            q = (p[0]+ox, p[1]+oy, p[2]+oz)
            bents[(q[0] >> 4, q[2] >> 4)].append(Compound(
                id='minecraft:comparator', x=Int(q[0]), y=Int(q[1]), z=Int(q[2]), keepPacked=Byte(0),
                OutputSignal=Int(b.outsig)))
    bychunk = defaultdict(dict)
    for q, st in blocks.items():
        if not (MIN_SECTION*16 <= q[1] < (MAX_SECTION+1)*16):
            raise ValueError(f'block outside world height {q}')
        bychunk[(q[0] >> 4, q[2] >> 4)][q] = st
    chunks = {}
    now = int(time.time())
    for (cx, cz), bl in bychunk.items():
        secs = List(10)
        bysec = defaultdict(dict)
        for q, st in bl.items(): bysec[q[1] >> 4][q] = st
        for sy in range(MIN_SECTION, MAX_SECTION + 1):
            sec = Compound(Y=Byte(sy))
            entries = bysec.get(sy)
            if not entries:
                sec['block_states'] = Compound(palette=List(10, [_stateC('minecraft:air', {})]))
            else:
                pal = [('minecraft:air', ())]; pidx = {pal[0]: 0}
                idx = [0] * 4096
                for (x, y, z), (name, props) in entries.items():
                    key = (name, tuple(sorted(props.items())))
                    if key not in pidx: pidx[key] = len(pal); pal.append(key)
                    idx[((y & 15) * 256) + ((z & 15) * 16) + (x & 15)] = pidx[key]
                bits = max(4, math.ceil(math.log2(len(pal))))
                sec['block_states'] = Compound(
                    palette=List(10, [_stateC(n, dict(pr)) for n, pr in pal]),
                    data=LongArray(_pack(idx, bits)))
            sec['biomes'] = Compound(palette=List(8, [biome]))
            secs.append(sec)
        ch = Compound(
            DataVersion=Int(DATA_VERSION), xPos=Int(cx), zPos=Int(cz), yPos=Int(MIN_SECTION),
            Status='minecraft:full', LastUpdate=Long(0), InhabitedTime=Long(0),
            isLightOn=Byte(0), sections=secs,
            block_entities=List(10, bents.get((cx, cz), [])),
            block_ticks=List(10, ticks.get((cx, cz), [])),
            fluid_ticks=List(10, []),
            PostProcessing=List(9, [List(2, []) for _ in range(MAX_SECTION - MIN_SECTION + 1)]),
            structures=Compound(References=Compound(), starts=Compound()),
        )
        chunks[(cx, cz)] = ch
    return chunks


def write_regions(chunks, region_dir):
    os.makedirs(region_dir, exist_ok=True)
    byreg = defaultdict(dict)
    for (cx, cz), ch in chunks.items():
        byreg[(cx >> 5, cz >> 5)][(cx, cz)] = ch
    for (rx, rz), chs in byreg.items():
        loc = bytearray(4096); ts = bytearray(4096); body = bytearray()
        sector = 2
        for (cx, cz), ch in sorted(chs.items()):
            data = zlib.compress(nbt.dumps(ch))
            payload = struct.pack('>IB', len(data) + 1, 2) + data
            nsec = (len(payload) + 4095) // 4096
            payload += b'\x00' * (nsec * 4096 - len(payload))
            i = 4 * ((cx & 31) + (cz & 31) * 32)
            loc[i:i+4] = struct.pack('>I', (sector << 8) | nsec)
            ts[i:i+4] = struct.pack('>I', int(time.time()))
            body += payload; sector += nsec
        with open(os.path.join(region_dir, f'r.{rx}.{rz}.mca'), 'wb') as f:
            f.write(loc); f.write(ts); f.write(body)


def read_regions(region_dir):
    """{(x,y,z): (name, props)} of all non-air blocks, plus {(x,y,z): [tick]}"""
    blocks = {}; ticks = {}
    for fn in os.listdir(region_dir):
        if not fn.endswith('.mca'): continue
        raw = open(os.path.join(region_dir, fn), 'rb').read()
        if len(raw) < 8192: continue
        for i in range(1024):
            off = struct.unpack_from('>I', raw, 4*i)[0]
            if off == 0: continue
            s = (off >> 8) * 4096
            ln, comp = struct.unpack_from('>IB', raw, s)
            d = raw[s+5:s+4+ln]
            d = zlib.decompress(d) if comp == 2 else d
            ch, _ = nbt.loads(d)
            cx, cz = ch['xPos'], ch['zPos']
            for sec in ch.get('sections', []):
                bs = sec.get('block_states')
                if not bs: continue
                pal = bs['palette']
                if len(pal) == 1 and pal[0]['Name'] == 'minecraft:air': continue
                if 'data' in bs:
                    bits = max(4, math.ceil(math.log2(len(pal))))
                    idx = _unpack(bs['data'], bits)
                else:
                    idx = [0] * 4096
                sy = sec['Y']
                for j, pi in enumerate(idx):
                    e = pal[pi]
                    if e['Name'] == 'minecraft:air': continue
                    x = cx*16 + (j & 15); z = cz*16 + ((j >> 4) & 15); y = sy*16 + (j >> 8)
                    blocks[(x, y, z)] = (e['Name'], dict(e.get('Properties', {})))
            for t in ch.get('block_ticks', []):
                ticks[(t['x'], t['y'], t['z'])] = dict(t)
    return blocks, ticks


def compare(w, offset, blocks, ignore=('power',)):
    """diff simulator world against read-back blocks; returns list of mismatches"""
    ox, oy, oz = offset
    exp = {}
    for p, b in w.b.items():
        exp[(p[0]+ox, p[1]+oy, p[2]+oz)] = block_state(w, p, b)
    bad = []
    for q, (n, pr) in exp.items():
        got = blocks.get(q)
        if got is None: bad.append((q, (n, pr), None)); continue
        gn, gp = got
        a = {k: v for k, v in pr.items() if k not in ignore}
        g = {k: v for k, v in gp.items() if k not in ignore}
        if gn != n or a != g: bad.append((q, (n, pr), got))
    return bad
