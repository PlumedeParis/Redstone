"""
Block-level redstone simulator modelled on vanilla Java Edition rules (1.21).

Covers exactly the components used by the Snake machine:
  solid conductor blocks, glass (non-conductor support), redstone dust,
  repeaters (delay 1-4, side locking by diodes only), comparators (compare mode,
  rear input only), standing + wall redstone torches (incl. burnout tracking),
  redstone lamps, waxed copper bulbs, stone buttons, levers.

Signal model follows Level.getSignal / getDirectSignal semantics:
  * conductor block "emits" only the strong (direct) power it receives
  * dust gives direct power to the block below it and to blocks it points into
  * torches: weak to all neighbours except attachment, strong to block above
  * repeater/comparator: strong+weak to the block in front
Dust is evaluated instantly (fixed point per connected net). Everything else
uses scheduled ticks (2 game ticks per redstone tick).
"""
import heapq, random
from collections import defaultdict

U = (0, 1, 0); D = (0, -1, 0)
N = (0, 0, -1); S = (0, 0, 1); E = (1, 0, 0); W = (-1, 0, 0)
HOR = [N, S, E, W]
ALL6 = [U, D, N, S, E, W]
DIRNAME = {N: 'north', S: 'south', E: 'east', W: 'west', U: 'up', D: 'down'}
NAMEDIR = {v: k for k, v in DIRNAME.items()}

def add(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
def sub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def neg(a): return (-a[0], -a[1], -a[2])

CONDUCTOR = {'solid', 'lamp', 'bulb'}
STURDY_TOP = {'solid', 'glass', 'lamp', 'bulb', 'rblock'}
SIGNAL_SOURCES = {'torch', 'wtorch', 'lever', 'button', 'cmp', 'rep', 'rblock'}
STURDY_TOP_EXTRA = {'rblock'}


class Block:
    __slots__ = ('kind', 'mat', 'out', 'delay', 'powered', 'lit', 'power', 'attach',
                 'conn', 'outsig', 'bpow', 'label', 'pending')
    def __init__(self, kind, mat=None, out=None, delay=1, attach=None, label=None):
        self.kind = kind; self.mat = mat; self.out = out; self.delay = delay
        self.attach = attach        # position offset of attached block (wtorch/button/lever)
        self.powered = False; self.lit = False; self.power = 0
        self.conn = None; self.outsig = 0; self.bpow = False
        self.label = label; self.pending = False


class World:
    def __init__(self):
        self.b = {}

    # ---------------- placement helpers -----------------
    def put(self, p, blk):
        if p in self.b and self.b[p].kind != 'air':
            old = self.b[p]
            raise ValueError(f'overlap at {p}: {old.kind}/{old.label} vs {blk.kind}/{blk.label}')
        self.b[p] = blk
        return blk
    def force(self, p, blk):
        self.b[p] = blk; return blk
    def solid(self, p, mat='white_concrete', label=None):
        return self.put(p, Block('solid', mat, label=label))
    def glass(self, p, mat='glass', label=None):
        return self.put(p, Block('glass', mat, label=label))
    def dust(self, p, label=None):
        return self.put(p, Block('dust', label=label))
    def rep(self, p, out, delay=1, label=None):
        return self.put(p, Block('rep', out=out, delay=delay, label=label))
    def cmp(self, p, out, label=None, mode='compare'):
        """comparator; mode 'compare' or 'subtract' (side inputs = control signals)"""
        return self.put(p, Block('cmp', mat=mode, out=out, label=label))
    def torch(self, p, label=None):
        return self.put(p, Block('torch', attach=D, label=label))
    def wtorch(self, p, facing, label=None):
        # facing = direction the torch points away from its wall
        return self.put(p, Block('wtorch', out=facing, attach=neg(facing), label=label))
    def lamp(self, p, label=None):
        return self.put(p, Block('lamp', label=label))
    def bulb(self, p, label=None):
        return self.put(p, Block('bulb', mat='waxed_copper_bulb', label=label))
    def button(self, p, attach, label=None):
        return self.put(p, Block('button', attach=attach, label=label))
    def lever(self, p, attach, label=None):
        return self.put(p, Block('lever', attach=attach, label=label))

    def kind(self, p):
        b = self.b.get(p)
        return b.kind if b else 'air'
    def is_cond(self, p):
        return self.kind(p) in CONDUCTOR

    # ---------------- static analysis -----------------
    def finalize(self):
        """compute dust connections/nets, component lists, validate supports"""
        self.b = {p: b for p, b in self.b.items() if b.kind != 'air'}
        errs = []
        for p, b in self.b.items():
            k = b.kind
            if k in ('dust', 'rep', 'cmp', 'torch'):
                if self.kind(add(p, D)) not in STURDY_TOP:
                    errs.append(f'{k} at {p} ({b.label}) has no support below')
            if k in ('wtorch', 'button', 'lever'):
                a = add(p, b.attach)
                if self.kind(a) not in ('solid',) and not (k != 'wtorch' and self.kind(a) in STURDY_TOP):
                    errs.append(f'{k} at {p} ({b.label}) not attached to solid')
        if errs:
            raise ValueError('support errors:\n' + '\n'.join(errs[:30]))
        # dust connections
        self.dusts = [p for p, b in self.b.items() if b.kind == 'dust']
        for p in self.dusts:
            self.b[p].conn = self._dust_conn(p)
        # dust links: reads[p] = dust positions p takes power from (directional, per vanilla)
        self.reads = defaultdict(list)
        self.feeds = defaultdict(list)
        for p in self.dusts:
            above_c = self.is_cond(add(p, U))
            for h in HOR:
                n = add(p, h)
                srcs = []
                if self.kind(n) == 'dust': srcs.append(n)
                if self.is_cond(n):
                    if not above_c and self.kind(add(n, U)) == 'dust': srcs.append(add(n, U))
                else:
                    if self.kind(add(n, D)) == 'dust': srcs.append(add(n, D))
                for q in srcs:
                    self.reads[p].append(q); self.feeds[q].append(p)
        # nets (undirected closure for recompute grouping)
        self.net_of = {}
        self.nets = []
        for p in self.dusts:
            if p in self.net_of: continue
            idx = len(self.nets); stack = [p]; members = []
            self.net_of[p] = idx
            while stack:
                q = stack.pop(); members.append(q)
                for r in self.reads[q] + self.feeds[q]:
                    if r not in self.net_of:
                        self.net_of[r] = idx; stack.append(r)
            self.nets.append(members)
        self.comps = [p for p, b in self.b.items()
                      if b.kind in ('rep', 'cmp', 'torch', 'wtorch', 'lamp', 'bulb')]
        self.time = 0
        self.queue = []
        self.seq = 0
        self.toggles = defaultdict(list)
        self.burnouts = []
        self.should_signal = True
        self.rng = random.Random(1)
        self.shuffle = False

    def _dust_conn(self, p):
        nonnormal_above = not self.is_cond(add(p, U))
        conn = {}
        for h in HOR:
            conn[h] = self._conn_side(p, h, nonnormal_above)
        ns = conn[N] != 'none' or conn[S] != 'none'
        ew = conn[E] != 'none' or conn[W] != 'none'
        if not ns and not ew:
            for h in HOR: conn[h] = 'side'
        else:
            if conn[W] == 'none' and not ns: conn[W] = 'side'
            if conn[E] == 'none' and not ns: conn[E] = 'side'
            if conn[N] == 'none' and not ew: conn[N] = 'side'
            if conn[S] == 'none' and not ew: conn[S] = 'side'
        return conn

    def _conn_side(self, p, h, nonnormal_above):
        n = add(p, h)
        kn = self.kind(n)
        if nonnormal_above:
            if kn in STURDY_TOP and self.kind(add(n, U)) == 'dust':
                return 'up'
        if self._should_connect(n, h):
            return 'side'
        if kn in CONDUCTOR or self.kind(add(n, D)) != 'dust':
            return 'none'
        return 'side'

    def _should_connect(self, n, h):
        b = self.b.get(n)
        if not b: return False
        if b.kind == 'dust': return True
        if b.kind == 'rep':
            return b.out == h or b.out == neg(h)
        return b.kind in SIGNAL_SOURCES

    # ---------------- signal functions -----------------
    def weak_to(self, p, q):
        """signal component at p emits toward neighbour q (getSignal)"""
        b = self.b.get(p)
        if not b: return 0
        k = b.kind
        if k == 'rep':
            return 15 if (b.powered and add(p, b.out) == q) else 0
        if k == 'cmp':
            return b.outsig if add(p, b.out) == q else 0
        if k == 'torch' or k == 'wtorch':
            if not b.lit: return 0
            return 0 if q == add(p, b.attach) else 15
        if k == 'dust':
            if not self.should_signal or b.power == 0: return 0
            d = sub(q, p)
            if d == U: return 0
            if d == D: return b.power
            return b.power if b.conn[d] != 'none' else 0
        if k == 'button' or k == 'lever':
            return 15 if b.powered else 0
        if k == 'rblock':
            return 15
        return 0

    def strong_to(self, p, q):
        b = self.b.get(p)
        if not b: return 0
        k = b.kind
        if k in ('rep', 'cmp', 'dust'):
            return self.weak_to(p, q)
        if k == 'torch' or k == 'wtorch':
            return 15 if (b.lit and q == add(p, U)) else 0
        if k == 'button' or k == 'lever':
            return 15 if (b.powered and q == add(p, b.attach)) else 0
        return 0

    def strong_into(self, q):
        m = 0
        for d in ALL6:
            n = add(q, d)
            if n in self.b:
                v = self.strong_to(n, q)
                if v > m:
                    m = v
                    if m == 15: return 15
        return m

    def signal_into(self, q, frm):
        """level.getSignal(frm, dir) as seen by q"""
        if self.is_cond(frm):
            return self.strong_into(frm)
        return self.weak_to(frm, q)

    def has_neighbor_signal(self, q):
        for d in ALL6:
            n = add(q, d)
            if n in self.b and self.signal_into(q, n) > 0:
                return True
        return False

    # ---------------- component input evaluation -----------------
    def rep_input(self, p, b):
        back = sub(p, b.out)
        s = self.signal_into(p, back)
        if s < 15 and self.kind(back) == 'dust':
            s = max(s, self.b[back].power)
        return s

    def rep_locked(self, p, b):
        if b.kind != 'rep': return False
        o = b.out
        sides = [(o[2], 0, -o[0]), (-o[2], 0, o[0])]
        for s in sides:
            n = add(p, s)
            nb = self.b.get(n)
            if nb and nb.kind in ('rep', 'cmp') and add(n, nb.out) == p:
                if (nb.kind == 'rep' and nb.powered) or (nb.kind == 'cmp' and nb.outsig > 0):
                    return True
        return False

    def ctrl_signal(self, n, p):
        """Level.getControlInputSignal(n, dir, diodesOnly=False) as seen by comparator p"""
        nb = self.b.get(n)
        if not nb: return 0
        if nb.kind == 'rblock': return 15
        if nb.kind == 'dust': return nb.power
        if nb.kind in SIGNAL_SOURCES: return self.strong_to(n, p)
        return 0

    def cmp_value(self, p, b):
        back = sub(p, b.out)
        bb = self.b.get(back)
        if bb and bb.kind == 'bulb':
            i = 15 if bb.lit else 0
        else:
            i = self.signal_into(p, back)
            if i < 15 and self.kind(back) == 'dust':
                i = max(i, self.b[back].power)
        if i == 0: return 0
        o = b.out
        j = max(self.ctrl_signal(add(p, (o[2], 0, -o[0])), p),
                self.ctrl_signal(add(p, (-o[2], 0, o[0])), p))
        if j > i: return 0
        return i - j if b.mat == 'subtract' else i

    def torch_should_lit(self, p, b):
        a = add(p, b.attach)
        return self.signal_into(p, a) == 0

    # ---------------- dust -----------------
    def dust_source(self, p):
        self.should_signal = False
        m = 0
        for d in ALL6:
            n = add(p, d)
            if n in self.b:
                v = self.signal_into(p, n)
                if v > m: m = v
        self.should_signal = True
        return m

    def recompute_net(self, idx):
        members = self.nets[idx]
        best = {}
        heap = []
        for p in members:
            s = self.dust_source(p)
            best[p] = s
            if s > 0: heapq.heappush(heap, (-s, p))
        while heap:
            ns, p = heapq.heappop(heap)
            s = -ns
            if s < best[p]: continue
            for q in self.feeds[p]:
                if s - 1 > best[q]:
                    best[q] = s - 1
                    heapq.heappush(heap, (-(s-1), q))
        changed = []
        for p in members:
            if self.b[p].power != best[p]:
                self.b[p].power = best[p]
                changed.append(p)
        return changed

    # ---------------- scheduling -----------------
    def schedule(self, p, delay_gt, prio=0):
        b = self.b[p]
        if b.pending: return
        b.pending = True
        self.seq += 1
        key2 = self.rng.random() if self.shuffle else self.seq
        heapq.heappush(self.queue, (self.time + delay_gt, prio, key2, p))

    def neighbor_update(self, p):
        b = self.b.get(p)
        if not b: return
        k = b.kind
        if k == 'rep' or k == 'cmp':
            if k == 'rep':
                if self.rep_locked(p, b): return
                should = self.rep_input(p, b) > 0
                if should != b.powered:
                    nb = self.b.get(add(p, b.out))
                    prio = -1
                    if nb and nb.kind in ('rep', 'cmp') and not (add(add(p, b.out), nb.out) == p):
                        prio = -3
                    elif b.powered:
                        prio = -2
                    self.schedule(p, 2*b.delay, prio)
            else:
                if self.cmp_value(p, b) != b.outsig:
                    nb = self.b.get(add(p, b.out))
                    prio = -1 if (nb and nb.kind in ('rep', 'cmp') and add(add(p, b.out), nb.out) != p) else 0
                    self.schedule(p, 2, prio)
        elif k == 'torch' or k == 'wtorch':
            if b.lit != self.torch_should_lit(p, b):
                self.schedule(p, 2, 0)
        elif k == 'lamp':
            pw = self.has_neighbor_signal(p)
            if pw and not b.lit:
                b.lit = True; self.changed(p)
            elif not pw and b.lit:
                self.schedule(p, 4, 0)
        elif k == 'bulb':
            pw = self.has_neighbor_signal(p)
            if pw != b.bpow:
                if pw: b.lit = not b.lit
                b.bpow = pw
                self.changed(p)

    def changed(self, p):
        self._dirty.add(p)

    def propagate(self):
        # process dirty positions until stable
        guard = 0
        while self._dirty:
            guard += 1
            if guard > 100000: raise RuntimeError('propagation loop')
            dirty = self._dirty; self._dirty = set()
            area = set()
            for p in dirty:
                x, y, z = p
                for dx in range(-2, 3):
                    for dy in range(-2, 3):
                        r = 2 - abs(dx) - abs(dy)
                        if r < 0: continue
                        for dz in range(-r, r+1):
                            area.add((x+dx, y+dy, z+dz))
            nets = set()
            for q in area:
                if q in self.net_of: nets.add(self.net_of[q])
            for idx in nets:
                for c in self.recompute_net(idx):
                    self._dirty.add(c)
            for q in area:
                if q in self.b and self.b[q].kind != 'dust':
                    self.neighbor_update(q)

    def fire(self, p):
        b = self.b[p]
        b.pending = False
        k = b.kind
        if k == 'rep':
            if self.rep_locked(p, b): return
            should = self.rep_input(p, b) > 0
            if b.powered and not should:
                b.powered = False; self.changed(p)
            elif not b.powered:
                b.powered = True; self.changed(p)
                if not should:
                    self.schedule(p, 2*b.delay, -2)
        elif k == 'cmp':
            v = self.cmp_value(p, b)
            if v != b.outsig:
                b.outsig = v; self.changed(p)
        elif k in ('torch', 'wtorch'):
            want = self.torch_should_lit(p, b)
            if b.lit and not want:
                b.lit = False; self.changed(p)
                t = self.toggles[p]; t.append(self.time)
                while t and t[0] < self.time - 60: t.pop(0)
                if len(t) >= 8:
                    self.burnouts.append((self.time, p, b.label))
            elif (not b.lit) and want:
                b.lit = True; self.changed(p)
        elif k == 'lamp':
            if b.lit and not self.has_neighbor_signal(p):
                b.lit = False; self.changed(p)
        elif k == 'button':
            b.powered = False; self.changed(p)

    def settle_initial(self, max_gt=4000):
        """bring a freshly built world to a stable state (like after placement)"""
        self._dirty = set()
        for net in range(len(self.nets)):
            self.recompute_net(net)
        for p in self.comps:
            self.neighbor_update(p)
        self.propagate()
        self.run(max_gt, until_idle=True)

    def press(self, p):
        b = self.b[p]
        assert b.kind == 'button'
        if b.powered: return
        b.powered = True
        b.pending = False
        self._dirty.add(p)
        self.propagate()
        self.schedule(p, 20, 0)

    def swap(self, p, blk):
        """emulate /setblock: replace block at p (dust connectivity is unchanged by
        design: only use for solid<->redstone_block swaps)"""
        self.b[p] = blk
        for d in ALL6 + [add(h, U) for h in HOR] + [add(h, D) for h in HOR]:
            q = add(p, d)
            if self.kind(q) == 'dust': self.b[q].conn = self._dust_conn(q)
        self._dirty.add(p)
        self.propagate()

    def set_lever(self, p, on):
        b = self.b[p]; assert b.kind == 'lever'
        if b.powered == on: return
        b.powered = on
        self._dirty.add(p)
        self.propagate()

    def run(self, gt, until_idle=False, hook=None):
        end = self.time + gt
        while True:
            if not self.queue:
                if until_idle: return True
                self.time = end
                return False
            t = self.queue[0][0]
            if t > end:
                self.time = end
                return False
            self.time = t
            batch = []
            while self.queue and self.queue[0][0] == t:
                batch.append(heapq.heappop(self.queue))
            # process in priority order (vanilla) ; ties random if shuffle
            batch.sort(key=lambda e: (e[1], e[2]))
            for _, _, _, p in batch:
                self.fire(p)
                self.propagate()
            if hook: hook(self)

    # convenience
    def on(self, p):
        b = self.b[p]
        if b.kind in ('rep', 'button', 'lever'): return b.powered
        if b.kind in ('torch', 'wtorch', 'lamp', 'bulb'): return b.lit
        if b.kind == 'dust': return b.power > 0
        if b.kind == 'cmp': return b.outsig > 0
        if b.kind == 'solid': return self.strong_into(p) > 0 or any(
            self.kind(add(p, d)) == 'dust' and self.weak_to(add(p, d), p) > 0 for d in ALL6)
        raise ValueError(b.kind)
