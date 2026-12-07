"""Side-by-side disassembly, Legacy vs NHL 15 (32-team port helper).

    python -I tools/nhl15_t32_dis.py <legacy eboot.elf> <L addr> <N addr> [before] [after]
    python -I tools/nhl15_t32_dis.py <legacy eboot.elf> <L addr> - [before] [after]   (Legacy only)
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(WORK, 'ps3recomp', 'ps3recomp-master', 'tools'))
from ppu_disasm import disassemble_bytes   # noqa: E402
sys.path.insert(0, HERE)
from nhl15_t32_map import load_elf   # noqa: E402


def words(elf, a, n):
    d, segs = elf
    for va, off, fs in segs:
        if va <= a < va + fs:
            return d[off + a - va: off + a - va + 4 * n]
    return b''


def dis(elf, a, before, after):
    s = a - 4 * before
    b = words(elf, s, before + after + 1)
    out = []
    for i in disassemble_bytes(b, s, True):
        out.append('%s%08X  %08X  %-8s %s' % ('>' if i.addr == a else ' ', i.addr, i.raw, i.mnemonic, i.operands))
    return out


def main():
    leg = load_elf(sys.argv[1])
    n15 = load_elf(os.path.join(WORK, 'bin', 'EBOOT_v101.elf'))
    la = int(sys.argv[2], 16)
    na = None if sys.argv[3] == '-' else int(sys.argv[3], 16)
    before = int(sys.argv[4]) if len(sys.argv) > 4 else 8
    after = int(sys.argv[5]) if len(sys.argv) > 5 else 8
    left = dis(leg, la, before, after)
    right = dis(n15, na, before, after) if na else []
    for k in range(max(len(left), len(right))):
        l = left[k] if k < len(left) else ''
        r = right[k] if k < len(right) else ''
        print('%-60s | %s' % (l, r))


if __name__ == '__main__':
    main()
