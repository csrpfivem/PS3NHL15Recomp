"""[NHL 15 #329] Map Puck Peak's 32-team patch (NHL Legacy 1.01 addresses) to NHL 15 1.01.

    python -I tools/nhl15_t32_map.py <legacy eboot.elf> <legacy ppu_recomp_table.cpp> [review.txt]

Reads nhl/t32/t32_patch.json (Legacy) and nhl/t32/puckpeak_101_patch.yml (for the comments),
NHL 15's bin/EBOOT_v101.elf and nhl/port/recompiled/ppu_recomp_table.cpp. Per patched address:
the Legacy function holding it, its NHL 15 twin (same instruction sequence with immediates and
branch targets masked; else the closest of similar size), the instruction aligned inside it,
and whether NHL 15 has the same original word there. Writes the review (every entry, status
first) for nhl15_t32_patch.py's hand table."""
import bisect
import collections
import difflib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.normpath(os.path.join(HERE, '..'))


def load_elf(p):
    d = open(p, 'rb').read()
    phoff, = struct.unpack('>Q', d[0x20:0x28])
    phnum, = struct.unpack('>H', d[0x38:0x3A])
    segs = []
    for k in range(phnum):
        t, _fl, off, va, _pa, fs, _ms, _al = struct.unpack('>IIQQQQQQ', d[phoff + k * 56: phoff + (k + 1) * 56])
        if t == 1:
            segs.append((va, off, fs))
    return d, segs


class Img:
    def __init__(self, elf, table):
        self.d, self.segs = load_elf(elf)
        t = open(table, encoding='utf-8', errors='replace').read()
        self.funcs = sorted(set(int(m, 16) for m in re.findall(r'\{ 0x([0-9A-F]+)ULL, func_', t)))

    def word(self, a):
        for va, off, fs in self.segs:
            if va <= a < va + fs:
                return struct.unpack('>I', self.d[off + a - va: off + a - va + 4])[0]
        return None

    def func_of(self, a):
        i = bisect.bisect_right(self.funcs, a) - 1
        s = self.funcs[i]
        e = self.funcs[i + 1] if i + 1 < len(self.funcs) else s + 4
        return s, e

    def words(self, s, e):
        return [self.word(x) for x in range(s, e, 4)]


IMM_OPS = (14, 15, 24, 25, 32, 34, 36, 38, 40, 44, 48, 50, 52, 54, 58, 62, 11, 10, 7, 8, 12, 13, 26, 27, 28, 29)


def norm(w):
    if w is None:
        return 0
    op = w >> 26
    if op in (16, 18):
        return (op << 26) | (w & 3)
    if op in IMM_OPS:
        return w & 0xFFFF0000
    return w


class Mapper:
    def __init__(self, leg, n15):
        self.L, self.N = leg, n15
        self.idx = collections.defaultdict(list)
        self.nsig = {}
        for i, s in enumerate(n15.funcs):
            e = n15.funcs[i + 1] if i + 1 < len(n15.funcs) else s + 4
            if e - s > 0x20000:
                continue
            sig = tuple(norm(w) for w in n15.words(s, e))
            self.nsig[s] = sig
            self.idx[sig].append(s)
        self.cache = {}

    def twin(self, ls, le):
        if ls in self.cache:
            return self.cache[ls]
        sig = tuple(norm(w) for w in self.L.words(ls, le))
        c = self.idx.get(sig, [])
        if len(c) == 1:
            r = (c[0], 1.0, sig, 1)
        else:
            best = (0, None)
            cands = c or [s for s, g in self.nsig.items() if abs(len(g) - len(sig)) <= max(3, len(sig) // 10)]
            for s in cands:
                m = difflib.SequenceMatcher(None, self.nsig[s], sig, autojunk=False)
                if m.real_quick_ratio() < best[0] or m.quick_ratio() < best[0]:
                    continue
                q = m.ratio()
                if q > best[0] or (q == best[0] and best[1] is not None and abs(s - ls) < abs(best[1] - ls)):
                    best = (q, s)
            r = (best[1], best[0], sig, len(c))
        self.cache[ls] = r
        return r

    def place(self, ls, a, ns, sig):
        k = (a - ls) // 4
        nsg = self.nsig[ns]
        if nsg == sig:
            return ns + 4 * k
        sm = difflib.SequenceMatcher(None, sig, nsg, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if i1 <= k < i2 and tag in ('equal', 'replace') and (i2 - i1) == (j2 - j1):
                return ns + 4 * (j1 + k - i1)
        return None

    def map(self, a, game):
        ls, le = self.L.func_of(a)
        ns, q, sig, ncand = self.twin(ls, le)
        if ns is None:
            return dict(ls=ls, ns=None, na=None, q=q, status='NO TWIN', ncand=ncand)
        na = self.place(ls, a, ns, sig)
        if na is None:
            return dict(ls=ls, ns=ns, na=None, q=q, status='NOT ALIGNED', ncand=ncand)
        w = self.N.word(na)
        st = 'OK' if w == game and q == 1.0 else ('OK-FUZZY' if w == game else 'WORD %08X' % (w or 0))
        return dict(ls=ls, ns=ns, na=na, q=q, status=st, ncand=ncand, nword=w)


def yml_comments(path):
    out = collections.defaultdict(list)
    for line in open(path, encoding='utf-8'):
        m = re.match(r'\s*- \[ (be32|calloc), (0x[0-9a-f]+), (0x[0-9a-f]+|\d+) \]\s*#?\s*(.*)', line)
        if m:
            out[int(m.group(2), 16)].append((m.group(1), int(m.group(3), 0), m.group(4).strip()))
        if 'Skip the intro' in line or 'NHL Legacy skip' in line:
            break
    return out


def main():
    leg = Img(sys.argv[1], sys.argv[2])
    n15 = Img(os.path.join(WORK, 'bin', 'EBOOT_v101.elf'), os.path.join(WORK, 'nhl', 'port', 'recompiled', 'ppu_recomp_table.cpp'))
    patch = json.load(open(os.path.join(WORK, 'nhl', 't32', 't32_patch.json')))
    com = yml_comments(os.path.join(WORK, 'nhl', 't32', 'puckpeak_101_patch.yml'))
    M = Mapper(leg, n15)
    lines, stats = [], collections.Counter()
    for kind, entries in (('write', patch['writes']), ('cave', patch['caves'])):
        for a, game, new in entries:
            r = M.map(a, game)
            stats[(kind, r['status'].split(' ')[0])] += 1
            c = next((x[2] for x in com.get(a, []) if x[0] == ('be32' if kind == 'write' else 'calloc')), '')
            if kind == 'cave':
                c += ' || ' + ' ; '.join(x[2] for x in com.get(a, [])[1:])
            lines.append('%-12s %-5s L %08X  N %s  fn L %08X N %s q=%.3f n=%d  game %08X new %s  # %s' % (
                r['status'], kind, a, '%08X' % r['na'] if r['na'] else '--------', r['ls'],
                '%08X' % r['ns'] if r['ns'] else '--------', r['q'], r['ncand'], game,
                ('%08X' % new) if kind == 'write' else '[%d words]' % len(new), c))
    print(dict(stats))
    if len(sys.argv) > 3:
        open(sys.argv[3], 'w', encoding='utf-8').write('\n'.join(sorted(lines, key=lambda s: (s.startswith('OK '), s))) + '\n')


if __name__ == '__main__':
    main()
