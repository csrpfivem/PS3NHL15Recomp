"""[NHL 15 #329] Puck Peak's 32-team patch (NHL Legacy 1.01) rebuilt for NHL 15 1.01.

    python -I tools/nhl15_t32_patch.py <legacy eboot.elf> <legacy ppu_recomp_table.cpp>

Reads nhl/t32/t32_patch.json (Legacy) and writes nhl/t32/t32_patch_nhl15.json, the input of
tools/nhl_t32_lift.py. Every Legacy write / cave is placed in NHL 15 by nhl15_t32_map.py's twin
matching (same original word required) unless the tables below say otherwise. The tables are the
hand work, found with nhl15_t32_dis.py / nhl15_t32_align.py:

  HAND_WRITES   Legacy address -> NHL 15 writes (an empty list drops it)
  HAND_CAVES    Legacy hook -> NHL 15 (hook, game word, words) (None drops it)
  NEW_WRITES / NEW_CAVES   NHL 15 only
  PATCH_ALL     original words Legacy replaces at every use: NHL 15 gets every use too
  Cave words that load a guest code address (lis r12 / ori r12) get the NHL 15 twin's address.

What differs from Legacy, and why:
  - years: NHL 15's own season is 2014-15 (GetSeasonYear 2014 + months), Legacy's 2015-16, so
    the year shifts are one more (2026 = 2014 + 12) -- nhl_t32_extract.py rewrites them to
    nhl_t32_k + 1 for the season switch.
  - All-Stars: NHL 15 has no EASHL team slots; the All-Star teams go into the Top Prospects
    slots 209 / 210 (data words at 0x01AFDAD8 / 0x01AFDADC, Legacy's 0x01AB2428 / 0x01AB242C).
  - the farm league (func_002314DC, Legacy func_00230AF4): NHL 15 builds 2 conferences of 3
    divisions of 5 (the 2014-15 AHL); each conference takes its first 2 divisions instead,
    and the 4 divisions get Puck Peak's 2026 club lists (Central 7, Pacific 10, Atlantic 7,
    North 8) as in Legacy.
  - custom team slots are 216-245 (Legacy 222-251).
  - the Chicago Wolves' fixed farm key is already 52 in NHL 15.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
import nhl15_t32_map as M   # noqa: E402

L_CODE_END, N_CODE_END = 0x1A62E4C, 0x1AB62B4


def li(reg, v):           # addi reg, 0, v
    return 0x38000000 | reg << 21 | (v & 0xFFFF)


def stw(rs, d, ra):
    return 0x90000000 | rs << 21 | ra << 16 | (d & 0xFFFF)


def lwz(rt, d, ra):
    return 0x80000000 | rt << 21 | ra << 16 | (d & 0xFFFF)


def div_list(list_off, clubs, game):
    """A farm division's own list (pointer at list_off(r1)) set to clubs; then the game's word."""
    ws = [lwz(4, list_off, 1)]
    for k, c in enumerate(clubs):
        ws += [li(3, c), stw(3, 4 * k, 4)]
    return ws + [game]


# ---- writes -------------------------------------------------------------------------------
HAND_WRITES = {
    # years: one more than Legacy's (see above)
    0x0040E3CC: [(0x0040D2FC, 0x60660000, 0x38C3000C)],   # GetCurrentSeasonYearRangeForLeague: + 12
    0x002E3FF0: [(0x002E3F68, 0x306307DE, 0x306307EA)],   # GetSeasonYear: 2014 + months -> 2026 + months
    0x001632BC: [(0x001648BC, 0x60790000, 0x3B23000C)],   # age of a birth year: + 12
    0x00373614: [(0x003730CC, 0x78630020, 0x3863FFF4)],   # age as a fraction: - 12
    0x00404574: [(0x00403754, 0x60770000, 0x3AE3000C)],   # GetSalaryCapYearStrings: + 12
    0x004091A4: [(0x004080D4, 0x30630001, 0x3063000D)],   # GetTeamMatchIDByDate: league year + 13
    # register / call-offset differences
    0x001284F8: [(0x00129DB8, 0x2C1F000F, 0x4800000C)],   # team list: b +0xC (NHL 15 compares 15, Legacy 16)
    0x00ECBE08: [(0x00EF7218, 0x2C05003C, 0x2C050040)],   # league keys 0-63 (r5 in NHL 15)
    0x00ECC250: [(0x00EF7658, 0x2C05003C, 0x2C050040)],
    0x003C60C4: [(0x003C54DC, 0x4BEAEA99, 0x38600000)],   # draft: always the lottery (li r3,0 over the bl)
    0x00297BFC: [(0x002978F0, 0x4BF2DCD1, 0x41820048)],   # game day: beq over the unused lookup
    0x003DF154: [(0x003DE5B0, 0x3900001E, 0x39000020)],   # calendar loader: 32 NHL teams (r8 in NHL 15)
    0x000DF54C: [(0x000E10BC, 0x38A00078, 0x38A00080)],   # a day's run: clear its table of 32
    0x00488688: [(0x00487720, 0x2C1F001E, 0x2C1F0020)],   # roster plan: Seattle / Vegas
    0x00F41A54: [(0x00F6E0E8, 0x2C03003C, 0x2C030040)],   # league keys 0-63
    # list C: NHL 15 fills it in its own function (0x272994)
    0x0027D560: [(0x00272A10, 0x935D0304, 0x935D5804)],
    0x0027D568: [(0x00272A14, 0x2C19001E, 0x2C190020)],
    # next season's calendar: NHL 15's func_00284BA0 (frame 0x780, team map at 0xB0) grows by 0x80
    # like Legacy's func_002848F0 (frame 0x790, map at 0xC0); the map of 32 goes to the old frame top
    0x002848F0: [(0x00284BA0, 0xF821F881, 0xF821F801)],
    0x002848F8: [(0x00284BA8, 0xF8010790, 0xF8010810)],
    0x00284930: [(0x00284BE0, 0x812107F4, 0x81210874)],
    0x00284A8C: [(0x00284D14, 0x30A100B0, 0x30A10780)],
    0x0028524C: [(0x0028525C, 0x808400B0, 0x80840780)],
    0x00285250: [(0x00285258, 0x806300B0, 0x80630780)],
    0x002852F0: [(0x002852FC, 0xE8010790, 0xE8010810)],
    0x00285340: [(0x0028534C, 0x38210780, 0x38210800)],
    # Chicago Wolves: NHL 15's fixed farm key is already 52
    0x0027CA94: [],
    # farm divisions: Legacy's counts 8/7/8/7 -> 7/10/7/8; NHL 15's are below (NEW_WRITES)
    0x00230BF0: [], 0x00230C4C: [], 0x00230CC4: [], 0x00230D1C: [],
    # data: All-Stars in the Top Prospects slots, calendar room (written at boot, nhl_t32.cpp)
    0x01AB2428: [(0x01AFDAD8, 0x0000001E, 0x000000D1)],
    0x01AB242C: [(0x01AFDADC, 0x0000001F, 0x000000D2)],
    0x01ACE784: [(0x01B1841C, 0x0000050B, 0x00000541)],
    0x01ACE78C: [(0x01B18424, 0x0000050B, 0x00000541)],
}

NEW_WRITES = [
    # farm league: division sizes (li r4,5 in NHL 15) and 2 divisions per conference (li r4,3)
    (0x002315C0, 0x38800005, 0x38800007),   # 1st: Central 7
    (0x0023160C, 0x38800005, 0x3880000A),   # 2nd: Pacific 10
    (0x0023166C, 0x38800003, 0x38800002),   # conference 1: its first 2 divisions
    (0x002316B4, 0x38800005, 0x38800007),   # 4th: Atlantic 7
    (0x002316FC, 0x38800005, 0x38800008),   # 5th: North 8
    (0x00231760, 0x38800003, 0x38800002),   # conference 2: its first 2 divisions
]

# Words Legacy patches at every use (nhl15_t32_count.py): every NHL 15 use too.
PATCH_ALL = {0x886326E8, 0x886426E8, 0x98833DC9, 0x88633DC9, 0x38603E4C, 0x38605784}

# ---- caves --------------------------------------------------------------------------------
CENTRAL = [52, 38, 41, 44, 45, 50, 58]
PACIFIC = [60, 33, 56, 234, 37, 235, 46, 53, 54, 55]   # 234 / 235: the roster's CV / Henderson (nhl_t32_farm)
ATLANTIC = [36, 39, 40, 43, 48, 47, 61]
NORTH = [34, 42, 35, 51, 49, 57, 59, 32]
HAND_CAVES = {
    0x00230C00: None, 0x00230C5C: None, 0x00230CD4: None, 0x00230D2C: None,   # -> NEW_CAVES
    # year: years 2010 .. 2025 move 12 later (Legacy 11)
    0x00733704: ('auto', None, [0x3804F826, 0x28000010, 0x3BA4000C, 0x41800008, 0x609D0000]),
}
NEW_CAVES = [
    # after each set-division-teams call (func_00125DE4): the division's own list (pointer at div + 8)
    (0x002315D0, 0x38600020, div_list(0xBC + 8, CENTRAL, 0x38600020)),
    (0x0023161C, 0x38600024, div_list(0xD8 + 8, PACIFIC, 0x38600024)),
    (0x002316C8, 0x38800022, div_list(0xBC + 8, ATLANTIC, 0x38800022)),
    (0x00231710, 0x38800021, div_list(0xD8 + 8, NORTH, 0x38800021)),
]
# cave word edits by Legacy hook: {index: new word}
CAVE_WORDS = {
    0x0012848C: {0: 0x2C1400D8,    # cmpwi r20,216: a custom slot (Legacy 222)
                 3: 0x2C1400F6,    # cmpwi r20,246: past the last team (Legacy 252)
                 25: 0x3C6001AD,   # lis r3,0x1AD  } exhibitionteams' table id holder:
                 26: 0x30A3FD04},  # addic r5,r3,-0x2FC } NHL 15 0x01ACFD04 (Legacy 0x01A7C89C)
}
# caves whose absolute words are values, not addresses
NO_REMAP = {0x004A8C00}   # the salary cap table (replaced by nhl_t32_cap in nhl_t32_extract.py)


_BL = {}


def bl_target(img, a):
    w = img.word(a)
    if w >> 26 != 18 or (w & 3) != 1:
        return None
    li = w & 0x03FFFFFC
    return a + (li - 0x04000000 if li & 0x02000000 else li)


def call_vote(mp, a):
    """NHL 15's twin of the Legacy function a by its callers: every Legacy `bl a` mapped into NHL 15,
    the NHL 15 bl's target counted. Function twins of small getters are often false (the t32 crash of
    2026-12-06: 4 of the team-list cave's 12 calls went to other functions); the callers are not."""
    if not _BL:
        d, segs = M.load_elf(sys.argv[1])
        va, off, sz = segs[0]
        W = struct.unpack('>%dI' % (sz // 4), d[off: off + sz // 4 * 4])
        for i, w in enumerate(W):
            if w >> 26 == 18 and (w & 3) == 1:
                li = w & 0x03FFFFFC
                _BL.setdefault(va + 4 * i + (li - 0x04000000 if li & 0x02000000 else li), []).append(va + 4 * i)
    votes = {}
    for s in _BL.get(a, [])[:80]:
        try:
            r = mp.map(s, mp.L.word(s))
        except Exception:
            continue
        t = bl_target(mp.N, r['na']) if r.get('na') else None
        if t is not None:
            votes[t] = votes.get(t, 0) + 1
    if not votes:
        return None, 0, 0
    best = max(votes, key=votes.get)
    return best, votes[best], sum(votes.values())


def remap_cave(mp, hook, ws, leg_hook):
    out = list(ws)
    hi = None
    for k, w in enumerate(ws):
        op, rd, ra = w >> 26, (w >> 21) & 31, (w >> 16) & 31
        if op == 15 and rd == 12 and ra == 0:
            hi = k
        elif op == 24 and rd == 12 and ra == 12 and hi is not None:
            a = (ws[hi] & 0xFFFF) << 16 | (w & 0xFFFF)
            if a < L_CODE_END:
                fs, fe = mp.L.func_of(a)
                ns, q, _sig, _n = mp.twin(fs, fe)
                if ns is None or (q < 1.0 and a - fs):
                    sys.exit('cave %08X: no sure twin for %08X (q=%.3f)' % (leg_hook, a, q))
                if a == fs:
                    na = ns
                    cv, n, total = call_vote(mp, a)
                    if cv is not None and n >= 3 and n * 10 >= total * 8:
                        if cv != ns:
                            print('  cave %08X: %08X -> %08X by its callers (%d of %d), not the twin %08X'
                                  % (leg_hook, a, cv, n, total, ns))
                        na = cv
                    elif cv is not None and cv != ns:
                        sys.exit('cave %08X: %08X twin %08X, callers say %08X (%d of %d)' % (leg_hook, a, ns, cv, n, total))
                else:
                    na = mp.place(fs, a, ns, mp.twin(fs, fe)[2])
                    if na is None or mp.N.word(na) != mp.L.word(a):
                        sys.exit('cave %08X: %08X not placed in %08X' % (leg_hook, a, ns))
                if q < 1.0:
                    print('  cave %08X: %08X -> %08X (fuzzy twin %.3f, a function start)' % (leg_hook, a, na, q))
                out[hi] = (ws[hi] & 0xFFFF0000) | (na >> 16)
                out[k] = (w & 0xFFFF0000) | (na & 0xFFFF)
            hi = None
    return out


def main():
    leg = M.Img(sys.argv[1], sys.argv[2])
    n15 = M.Img(os.path.join(WORK, 'bin', 'EBOOT_v101.elf'), os.path.join(WORK, 'nhl', 'port', 'recompiled', 'ppu_recomp_table.cpp'))
    mp = M.Mapper(leg, n15)
    lp = json.load(open(os.path.join(WORK, 'nhl', 't32', 't32_patch.json')))
    writes, caves, bad = {}, {}, []

    def put(a, g, n, why):
        if a in writes and writes[a][1:] != (g, n):
            bad.append('%08X written twice (%s)' % (a, why))
        writes[a] = (a, g, n)

    for a, g, n in lp['writes']:
        if a in HAND_WRITES:
            for na, ng, nn in HAND_WRITES[a]:
                put(na, ng, nn, 'hand %08X' % a)
            continue
        if a >= L_CODE_END:
            bad.append('data %08X has no NHL 15 place' % a)
            continue
        r = mp.map(a, g)
        if r['status'] not in ('OK', 'OK-FUZZY'):
            bad.append('write %08X: %s' % (a, r['status']))
            continue
        put(r['na'], g, n, 'auto %08X' % a)
    for na, ng, nn in NEW_WRITES:
        put(na, ng, nn, 'new')
    # every use of a PATCH_ALL word
    news = {g: {n for _a, gg, n in lp['writes'] if gg == g} for g in PATCH_ALL}
    ws, va = struct.unpack('>%dI' % ((N_CODE_END - 0x10000) // 4), n15.d[n15.segs[0][1]: n15.segs[0][1] + N_CODE_END - 0x10000]), 0x10000
    for g in PATCH_ALL:
        assert len(news[g]) == 1, '%08X has more than one new word' % g
        n = news[g].pop()
        for i, w in enumerate(ws):
            if w == g:
                put(va + 4 * i, g, n, 'all %08X' % g)

    for h, g, words in lp['caves']:
        if h in HAND_CAVES:
            spec = HAND_CAVES[h]
            if spec is None:
                continue
            nh, ng, words = spec
            if nh == 'auto':
                r = mp.map(h, g)
                assert r['status'] in ('OK', 'OK-FUZZY'), 'cave %08X: %s' % (h, r['status'])
                nh, ng = r['na'], g
        else:
            r = mp.map(h, g)
            if r['status'] in ('OK', 'OK-FUZZY'):
                nh, ng = r['na'], g
            elif h == 0x0029FDD8:   # Top Prospects run: the hooked bl's offset differs, the cave replaces it
                nh, ng = r['na'], n15.word(r['na'])
            else:
                bad.append('cave %08X: %s' % (h, r['status']))
                continue
        words = list(words)
        for k, w in CAVE_WORDS.get(h, {}).items():
            words[k] = w
        if h not in NO_REMAP:
            words = remap_cave(mp, nh, words, h)
        caves[nh] = (nh, ng, words)
    for nh, ng, words in NEW_CAVES:
        caves[nh] = (nh, ng, words)

    # checks: the original word is NHL 15's; no write inside a cave hook
    for a, g, n in writes.values():
        w = n15.word(a)
        if w != g:
            bad.append('write %08X: NHL 15 has %08X, not %08X' % (a, w or 0, g))
        if a in caves:
            bad.append('write %08X is also a cave hook' % a)
    for nh, ng, _w in caves.values():
        if n15.word(nh) != ng:
            bad.append('cave %08X: NHL 15 has %08X, not %08X' % (nh, n15.word(nh), ng))
    if bad:
        print('\n'.join(bad))
        sys.exit('%d problem(s), nothing written' % len(bad))
    out = {'source': 'Puck Peak 32 teams 0.29 (NHL Legacy 1.01) rebuilt for NHL 15 1.01 by tools/nhl15_t32_patch.py',
           'writes': [list(v) for v in sorted(writes.values())],
           'caves': [list(v) for v in sorted(caves.values())]}
    path = os.path.join(WORK, 'nhl', 't32', 't32_patch_nhl15.json')
    json.dump(out, open(path, 'w'), indent=0)
    print('wrote %s: %d writes (%d data), %d caves' % (os.path.relpath(path, WORK), len(writes),
          sum(1 for a in writes if a >= N_CODE_END), len(caves)))


if __name__ == '__main__':
    main()
