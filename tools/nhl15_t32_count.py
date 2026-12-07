"""Coverage check for the 32-team port: per original word the patch replaces, how many times it
occurs in each game's code and how many of those the patch (Legacy) / the mapping (NHL 15) hit.

    python -I tools/nhl15_t32_count.py <legacy eboot.elf> <nhl15 patch.json>
"""
import collections
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
from nhl15_t32_map import load_elf   # noqa: E402


def code_words(elf, end):
    d, segs = elf
    va, off, fs = segs[0]
    n = (min(end, va + fs) - va) // 4
    return struct.unpack('>%dI' % n, d[off: off + 4 * n]), va


def main():
    L = code_words(load_elf(sys.argv[1]), 0x1A62E4C)
    N = code_words(load_elf(os.path.join(WORK, 'bin', 'EBOOT_v101.elf')), 0x1AB62B4)
    lp = json.load(open(os.path.join(WORK, 'nhl', 't32', 't32_patch.json')))
    np_ = json.load(open(sys.argv[2]))

    def occ(img, w):
        ws, va = img
        return [va + 4 * i for i, x in enumerate(ws) if x == w]

    lw = collections.defaultdict(set)
    for a, g, _n in lp['writes']:
        if a < 0x1A62E4C:
            lw[g].add(a)
    nw = collections.defaultdict(set)
    for a, g, _n in np_['writes']:
        if a < 0x1AB62B4:
            nw[g].add(a)
    print('word      Legacy occ/patched   NHL15 occ/mapped')
    for g in sorted(lw, key=lambda g: -len(lw[g])):
        lo, no = occ(L, g), occ(N, g)
        flag = ''
        if len(lw[g]) == len(lo) and len(nw[g]) != len(no):
            flag = '  <-- Legacy patches every one; NHL 15 misses %s' % ' '.join('%08X' % x for x in sorted(set(no) - nw[g]))
        print('%08X  %4d / %-4d          %4d / %-4d%s' % (g, len(lo), len(lw[g]), len(no), len(nw[g]), flag))


if __name__ == '__main__':
    main()
