"""Minimal NBT (Java edition, big-endian) reader/writer.

Python values map to tags via small wrapper classes so the exact tag type
is preserved on round trips:
  Byte, Short, Int, Long, Float, Double, String(str), List, Compound(dict),
  ByteArray, IntArray, LongArray
"""
import struct, gzip, zlib, io

class Byte(int): pass
class Short(int): pass
class Int(int): pass
class Long(int): pass
class Float(float): pass
class Double(float): pass
class ByteArray(list): pass
class IntArray(list): pass
class LongArray(list): pass
class List(list):
    def __init__(self, tagtype, items=()):
        super().__init__(items); self.tagtype = tagtype
class Compound(dict): pass

TAG = {Byte: 1, Short: 2, Int: 3, Long: 4, Float: 5, Double: 6, ByteArray: 7,
       str: 8, List: 9, Compound: 10, IntArray: 11, LongArray: 12}


def tagid(v):
    for cls in (Byte, Short, Int, Long, Float, Double, ByteArray, IntArray, LongArray, List, Compound):
        if type(v) is cls: return TAG[cls]
    if isinstance(v, str): return 8
    if isinstance(v, dict): return 10
    raise TypeError(f'cannot infer tag for {type(v)} {v!r}')


def _w(out, t, v):
    if t == 1: out.write(struct.pack('>b', v))
    elif t == 2: out.write(struct.pack('>h', v))
    elif t == 3: out.write(struct.pack('>i', v))
    elif t == 4: out.write(struct.pack('>q', v))
    elif t == 5: out.write(struct.pack('>f', v))
    elif t == 6: out.write(struct.pack('>d', v))
    elif t == 7:
        out.write(struct.pack('>i', len(v))); out.write(struct.pack(f'>{len(v)}b', *v))
    elif t == 8:
        b = v.encode('utf-8'); out.write(struct.pack('>H', len(b))); out.write(b)
    elif t == 9:
        et = v.tagtype if len(v) else (v.tagtype or 0)
        out.write(struct.pack('>bi', et, len(v)))
        for x in v: _w(out, et, x)
    elif t == 10:
        for k, x in v.items():
            xt = tagid(x)
            out.write(struct.pack('>b', xt)); _w(out, 8, k); _w(out, xt, x)
        out.write(b'\x00')
    elif t == 11:
        out.write(struct.pack('>i', len(v))); out.write(struct.pack(f'>{len(v)}i', *v))
    elif t == 12:
        out.write(struct.pack('>i', len(v))); out.write(struct.pack(f'>{len(v)}q', *v))


def dumps(root, name=''):
    out = io.BytesIO()
    out.write(b'\x0a'); _w(out, 8, name); _w(out, 10, root)
    return out.getvalue()


class _R:
    def __init__(self, b): self.b = b; self.i = 0
    def take(self, fmt):
        n = struct.calcsize(fmt); v = struct.unpack_from(fmt, self.b, self.i); self.i += n
        return v[0] if len(v) == 1 else v
    def read(self, t):
        if t == 1: return Byte(self.take('>b'))
        if t == 2: return Short(self.take('>h'))
        if t == 3: return Int(self.take('>i'))
        if t == 4: return Long(self.take('>q'))
        if t == 5: return Float(self.take('>f'))
        if t == 6: return Double(self.take('>d'))
        if t == 7:
            n = self.take('>i'); v = ByteArray(struct.unpack_from(f'>{n}b', self.b, self.i)); self.i += n; return v
        if t == 8:
            n = self.take('>H'); s = self.b[self.i:self.i+n].decode('utf-8'); self.i += n; return s
        if t == 9:
            et, n = self.take('>bi'); return List(et, [self.read(et) for _ in range(n)])
        if t == 10:
            c = Compound()
            while True:
                xt = self.take('>b')
                if xt == 0: return c
                k = self.read(8); c[k] = self.read(xt)
        if t == 11:
            n = self.take('>i'); v = IntArray(struct.unpack_from(f'>{n}i', self.b, self.i)); self.i += 4*n; return v
        if t == 12:
            n = self.take('>i'); v = LongArray(struct.unpack_from(f'>{n}q', self.b, self.i)); self.i += 8*n; return v
        raise ValueError(f'bad tag {t}')


def loads(b):
    r = _R(b)
    t = r.take('>b'); assert t == 10
    name = r.read(8)
    return r.read(10), name


def read_gz(path):
    return loads(gzip.open(path).read())[0]

def write_gz(path, root):
    with gzip.open(path, 'wb') as f: f.write(dumps(root))
