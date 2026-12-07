"""Helmet logo texlibs (rendering/logo/texlib_<art>_1_<set>) for a mod's jerseys
(rendering/jersey/texlib_1_<art>_<set>): lists the ones the target game's archives lack and
extracts them (raw RW4, ready to drop in <mod>/USRDIR/rendering/logo) from the source game.
A helmet whose logo texlib exists nowhere draws solid blue (NHL 15) or blank (Legacy).
EB name = u16 dir index + file name; dir table (24-byte entries) ends the names section.
usage: python -I nhl_helmet_logos.py <mod USRDIR\\rendering> <source game .big dirs, ;-sep>
           <target game .big dirs, ;-sep> [outdir] [--all]
--all: one helmet logo per mod jersey (source game's copy, else the target's), so the mod
       carries every helmet it needs and works on games whose archives lack them.
e.g. source = Legacy hdd1\\cache\\BLUS31540;hdd0 USRDIR, target = NHL 15 hdd1\\cache\\BLUS31436;
     game\\PS3_GAME\\USRDIR;hdd0 USRDIR. 2026-12-05: 26-27Extras needed 9 (11/22/24/30/31)."""
import struct, glob, os, re, sys, zlib

def eb_paths(p):
    out = {}
    with open(p, 'rb') as f:
        h = f.read(0x30)
        if h[:2] != b'EB': return out
        cnt, align, tbl, nms = struct.unpack('>IIII', h[4:20]); nlen = h[20]
        nd = struct.unpack('>H', h[0x16:0x18])[0]
        f.seek(0x30); ents = f.read(cnt * 16)
        f.seek(tbl); raw = f.read(nms)
    base = nms - nd * 24
    dirs = [raw[base + i * 24: base + (i + 1) * 24].split(b'\0')[0].decode('latin1') for i in range(nd)]
    for i in range(cnt):
        nm = raw[i * nlen:(i + 1) * nlen]
        di = struct.unpack('>H', nm[:2])[0]
        name = nm[2:].split(b'\0')[0].decode('latin1')
        d = dirs[di] if di < nd else '?'
        off16, _, size, _ = struct.unpack('>IIII', ents[i * 16:i * 16 + 16])
        out[(d + '/' + name).lower()] = (p, off16 * 16, size)
    return out

def all_paths(dirs):
    out = {}
    for d in dirs:
        for b in sorted(glob.glob(os.path.join(d, '*.big'))):
            for k, v in eb_paths(b).items(): out.setdefault(k, v)
    return out

def unchunk(d):
    if d[:8] != b'chunkzip': return d
    ver, usize, chunk, n, align = struct.unpack('>IIIII', d[8:28])
    pos = 0x28; out = b''
    for i in range(n):
        cs, typ = struct.unpack('>II', d[pos:pos + 8]); pos += 8
        blob = d[pos:pos + cs]; pos += cs
        pos = (pos + 8 + align - 1) // align * align - 8
        out += zlib.decompress(blob, -15) if typ == 1 else blob
    assert len(out) == usize
    return out

args = [a for a in sys.argv[1:] if a != '--all']
every = '--all' in sys.argv   # one helmet logo per mod jersey, also those the target game has
mod, legd, n15d = args[0], args[1].split(';'), args[2].split(';')
outdir = args[3] if len(args) > 3 else None
leg, n15 = all_paths(legd), all_paths(n15d)
pairs = sorted({tuple(map(int, m.groups())) for f in os.listdir(os.path.join(mod, 'jersey'))
                for m in [re.match(r'texlib_1_(\d+)_(\d+)\.rpsgl$', f, re.I)] if m})
have_mod = {f.lower() for f in os.listdir(os.path.join(mod, 'logo'))} if os.path.isdir(os.path.join(mod, 'logo')) else set()
need, nowhere = [], []   # need: (path, archive index to read it from)
for art, s in pairs:
    name = f'texlib_{art}_1_{s}.rpsgl'
    p = 'rendering/logo/' + name
    if p in n15 and not every: continue
    print(f'{p:40} target: {"yes" if p in n15 else "-"}  mod: {"yes" if name in have_mod else "-"}  source: {"yes" if p in leg else "-"}')
    if p in leg: need.append((p, leg))
    elif every and p in n15: need.append((p, n15))
    elif name not in have_mod: nowhere.append(p)
print(len(pairs), 'jerseys;', len(need), 'helmet logos to extract;', len(nowhere), 'missing everywhere')
if outdir:
    os.makedirs(outdir, exist_ok=True)
    for p, src in need:
        a, off, size = src[p]
        with open(a, 'rb') as f:
            f.seek(off); d = unchunk(f.read(size))
        assert d[:7] == b'\x89RW4ps3', p
        open(os.path.join(outdir, p.rsplit('/', 1)[1]), 'wb').write(d)
    print('wrote', len(need), 'to', outdir)
