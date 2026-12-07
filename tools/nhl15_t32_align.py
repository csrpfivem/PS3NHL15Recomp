"""Align a Legacy function with its NHL 15 twin and print the aligned text around given Legacy addresses.

    python -I tools/nhl15_t32_align.py <legacy eboot.elf> <L start> <L end> <N start> <N end> <L addr> ... [-c ctx]
"""
import difflib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(WORK, 'ps3recomp', 'ps3recomp-master', 'tools'))
from ppu_disasm import disassemble_bytes   # noqa: E402
sys.path.insert(0, HERE)
from nhl15_t32_map import load_elf, norm   # noqa: E402


def ins(elf, s, e):
    d, segs = elf
    va, off, _ = segs[0]
    return disassemble_bytes(d[off + s - va: off + e - va], s, True)


def main():
    args = sys.argv[1:]
    ctx = 6
    if '-c' in args:
        k = args.index('-c'); ctx = int(args[k + 1]); del args[k:k + 2]
    leg = load_elf(args[0])
    n15 = load_elf(os.path.join(WORK, 'bin', 'EBOOT_v101.elf'))
    ls, le, ns, ne = (int(x, 16) for x in args[1:5])
    want = [int(x, 16) for x in args[5:]]
    A, B = ins(leg, ls, le), ins(n15, ns, ne)
    sm = difflib.SequenceMatcher(None, [norm(i.raw) for i in A], [norm(i.raw) for i in B], autojunk=False)
    rows = []   # (a index or None, b index or None)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal' or (tag == 'replace' and i2 - i1 == j2 - j1):
            rows += [(i1 + k, j1 + k) for k in range(i2 - i1)]
        else:
            rows += [(i, None) for i in range(i1, i2)] + [(None, j) for j in range(j1, j2)]
    print('ratio %.3f' % sm.ratio())
    fmt = lambda i: '%08X %08X %-7s %-22s' % (i.addr, i.raw, i.mnemonic, i.operands[:22])
    for w in want:
        k = next(n for n, r in enumerate(rows) if r[0] is not None and A[r[0]].addr == w)
        print('---- around L %08X' % w)
        for r in rows[max(0, k - ctx): k + ctx + 1]:
            a = fmt(A[r[0]]) if r[0] is not None else ''
            b = fmt(B[r[1]]) if r[1] is not None else ''
            print('%s%-50s | %s' % ('>' if r[0] is not None and A[r[0]].addr == w else ' ', a, b))


if __name__ == '__main__':
    main()
