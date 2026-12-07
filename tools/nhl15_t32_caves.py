"""Dump Puck Peak's 32-team caves (Legacy) with the absolute addresses they load (lis/ori,
lis/addi pairs), each address's Legacy function / data and its NHL 15 twin.

    python -I tools/nhl15_t32_caves.py <legacy eboot.elf> <legacy ppu_recomp_table.cpp>
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(WORK, 'ps3recomp', 'ps3recomp-master', 'tools'))
from ppu_disasm import disassemble_bytes   # noqa: E402
sys.path.insert(0, HERE)
import nhl15_t32_map as M   # noqa: E402


def main():
    leg = M.Img(sys.argv[1], sys.argv[2])
    n15 = M.Img(os.path.join(WORK, 'bin', 'EBOOT_v101.elf'), os.path.join(WORK, 'nhl', 'port', 'recompiled', 'ppu_recomp_table.cpp'))
    mp = M.Mapper(leg, n15)
    patch = json.load(open(os.path.join(WORK, 'nhl', 't32', 't32_patch.json')))
    only = set(int(x, 16) for x in sys.argv[3:])
    for h, game, ws in patch['caves']:
        if only and h not in only:
            continue
        r = mp.map(h, game)
        print('=== cave L %08X -> N %s (%s, q=%.3f) game %08X, %d words' % (
            h, '%08X' % r['na'] if r['na'] else '--------', r['status'], r['q'], game, len(ws)))
        hi = {}
        for i in disassemble_bytes(struct.pack('>%dI' % len(ws), *ws), 0, True):
            w = i.raw
            op, rd, ra, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
            note = ''
            if op == 15 and ra == 0:
                hi[rd] = imm << 16
            elif op in (24, 14, 12) and ra in hi:
                a = (hi[ra] | imm) if op == 24 else (hi[ra] + (imm - 0x10000 if imm & 0x8000 else imm)) & 0xFFFFFFFF
                if a < 0x1A62E4C:
                    fs, fe = leg.func_of(a)
                    tw = mp.twin(fs, fe)
                    note = '   ; L func %08X (+%X) -> N %s q=%.3f' % (fs, a - fs, '%08X' % tw[0] if tw[0] else '?', tw[1])
                else:
                    note = '   ; L data %08X' % a
            print('   %3d  %08X  %-8s %-28s%s' % (i.addr // 4, w, i.mnemonic, i.operands, note))


if __name__ == '__main__':
    main()
