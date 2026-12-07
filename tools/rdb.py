"""rdb.py: read PS3RosterFile EA DB tables. import from scripts in this folder."""
import struct, zlib

def load(path):
    d = open(path, 'rb').read()
    assert d[:13] == b'PS3RosterFile', path
    clen = struct.unpack('<I', d[0x2C:0x30])[0]
    db = zlib.decompressobj().decompress(d[0x30:0x30 + clen])
    return d, db

class Table:
    pass

def parse(db):
    n = struct.unpack('>I', db[0x10:0x14])[0]
    out = {}
    for i in range(n):
        name = db[0x18 + 8 * i:0x1C + 8 * i].decode('latin1')
        off = struct.unpack('>I', db[0x1C + 8 * i:0x20 + 8 * i])[0]
        st = 0x18 + 8 * n + off
        h = db[st:st + 0x28]
        t = Table()
        t.name = name; t.start = st; t.hdr = h
        t.recb = struct.unpack('>I', h[8:12])[0]
        t.cap, t.cnt = struct.unpack('>HH', h[0x14:0x18])
        t.nf = h[0x1C]
        t.fields = []
        for k in range(t.nf):
            ty, bo, nm, bits = struct.unpack('>II4sI', db[st + 0x28 + 16 * k: st + 0x38 + 16 * k])
            t.fields.append((nm.decode('latin1'), ty, bo, bits))
        t.rows_at = st + 0x28 + 16 * t.nf
        t.index = i
        out[name] = t
    return n, out

def row(db, t, r):
    return db[t.rows_at + r * t.recb: t.rows_at + (r + 1) * t.recb]

def get(rowb, f):
    nm, ty, bo, bits = f
    if ty == 0:   # string
        s = rowb[bo // 8: bo // 8 + bits // 8]
        return s.split(b'\0')[0].decode('latin1')
    v = int.from_bytes(rowb, 'big')
    tot = len(rowb) * 8
    return (v >> (tot - bo - bits)) & ((1 << bits) - 1)

def rowdict(db, t, r):
    rb = row(db, t, r)
    return {f[0]: get(rb, f) for f in t.fields}
