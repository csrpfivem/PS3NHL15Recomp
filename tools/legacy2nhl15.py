"""legacy2nhl15.py <nhl15 template SYS-DATA> <legacy SYS-DATA> <out SYS-DATA> [--render <.big files / folders, ;-sep>] [--self]

The launcher does the same conversion (nhl\\launcher\\legacy_roster.cpp) when a mod's roster
is a Legacy one; this script is its reference. To compare: template = the layout filled with
nhlng.db (nhl15_roster_layout.py --template), --render "<disc USRDIR>;<hdd0 USRDIR>".

Converts an NHL Legacy roster save to NHL 15's roster layout (test tool).
- Layout (tables, capacities, fields, header words) from the NHL 15 template; rows from the
  Legacy roster, field by field by name.
- Team ids renumbered league block by league block (Legacy has 6 more team slots: Norway 2,
  EASHL 2, one league with 2 more and one with 1 more team than NHL 15); leagues renumbered
  (Legacy league 7 = Norway is new; 8..12 -> 7..11; 15 EASHL dropped).
- Teams with no NHL 15 slot are dropped (their players become free agents). NHL 15's Legends
  team (211) is kept from the template, without players.
- Arenas / team colours / the player list vuqu are fitted to NHL 15's capacity, dropping
  unreferenced rows first.
- Gear / head models only Legacy has (gloves, skates, sticks, helmets, goalie gear, scanned
  heads) -> the same-named NHL 15 player's, else NHL 15's most common (NHL 15 draws missing
  gear solid blue). --render: NHL 15's archives, to check heads against the models that
  exist (without it, against the template's).
Reads tables with rdb.py (same folder). Uses the template's save header, so put the output in
a save slot copied from the template's.
--self: template round trip only (checksum self-test)."""
import sys, struct, zlib, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rdb

_T = []
for i in range(256):
    v = i << 24
    for _ in range(8):
        v = ((v << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if v & 0x80000000 else (v << 1) & 0xFFFFFFFF
    _T.append(v)
def crc_msb(b, c=0xFFFFFFFF):
    T = _T
    for x in b:
        c = ((c << 8) & 0xFFFFFFFF) ^ T[((c >> 24) ^ x) & 0xFF]
    return c

# ---- team / league map (Legacy -> NHL 15), from the per-league id blocks of both games
BLOCKS = [  # (legacy first, legacy count, nhl15 first, nhl15 count)
    (0, 32, 0, 32), (32, 30, 32, 30), (62, 14, 62, 12), (76, 15, 74, 14), (91, 14, 88, 14),
    (105, 14, 102, 14), (119, 12, 116, 12), (131, 2, None, 0), (133, 21, 128, 21), (154, 20, 149, 20),
    (174, 18, 169, 18), (192, 22, 187, 22), (214, 2, 209, 2), (216, 4, 212, 4), (220, 2, None, 0),
    (222, 30, 216, 30)]
TEAM = {}
for lf, lc, nf, nc in BLOCKS:
    for k in range(lc):
        TEAM[lf + k] = nf + k if nf is not None and k < nc else None
LEAGUE = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: None, 8: 7, 9: 8, 10: 9, 11: 10, 12: 11, 13: 13, 14: 14, 15: None}
LEGENDS = 211

def team_raw(v):            # plain id
    return TEAM.get(v)
def team_p1(v):             # id + 1, 0 = none (255 = universal in equipment)
    if v == 0 or v == 255: return v
    t = TEAM.get(v - 1)
    return None if t is None else t + 1

# per table: team fields and their encoding; a row whose field maps to None is dropped,
# except where 'clear' says set it to 0 (none) instead
TEAMF = {
    'cPbu': [('BSXd', team_p1, 'clear'), ('yNbZ', team_p1, 'clear')],
    'ulGe': [('BSXd', team_raw, 'drop')],
    'vbHh': [('BSXd', team_p1, 'drop')],
    'nAUy': [('BSXd', team_p1, 'drop')],
    'wgjx': [('gXCm', team_raw, 'drop')],
    'cTuP': [('gXCm', team_raw, 'drop')],
    'LScw': [('BSXd', team_raw, 'drop')],
    'NDEo': [('BSXd', team_p1, 'drop')],
    'ttOk': [('qEfv', team_raw, 'drop'), ('LSre', team_p1, 'clear')],
    'oYeE': [('qEfv', team_raw, 'drop')],
}

def get_raw(rowb, f):
    if f[1] == 0:
        return bytes(rowb[f[2] // 8: f[2] // 8 + f[3] // 8])
    return rdb.get(rowb, f)

def decode(db, t, r):
    rb = rdb.row(db, t, r)
    return {f[0]: get_raw(rb, f) for f in t.fields}

def encode(t, vals, report, name):
    v = 0
    tot = t.recb * 8
    strs = []
    for f in t.fields:
        x = vals.get(f[0], 0 if f[1] != 0 else b'')
        if f[1] == 0:
            strs.append((f, x)); continue
        if x >> f[3]:
            report.append(f'{name}.{f[0]}: {x} does not fit {f[3]} bits, cut'); x &= (1 << f[3]) - 1
        v |= x << (tot - f[2] - f[3])
    out = bytearray(v.to_bytes(t.recb, 'big'))
    for f, s in strs:
        s = s[: f[3] // 8]
        out[f[2] // 8: f[2] // 8 + len(s)] = s
    return bytes(out)

def fit_keyed(rows, cap, keyfield, referenced, report, name):
    """rows indexed by key == row index; keep keys < cap, move referenced rows past cap into
    unreferenced slots. Returns (rows, remap old key -> new key)."""
    remap = {}
    if len(rows) <= cap: return rows, remap
    free = [k for k in range(cap) if k not in referenced]
    keep = rows[:cap]
    for k in range(cap, len(rows)):
        if k in referenced:
            if not free:
                report.append(f'{name}: no free slot for row {k}, dropped'); continue
            s = free.pop()   # highest unreferenced slot
            r = dict(rows[k]); r[keyfield] = s; keep[s] = r; remap[k] = s
            report.append(f'{name}: row {k} moved to unused slot {s}')
        else:
            report.append(f'{name}: unreferenced row {k} dropped')
    return keep, remap

GEAR = {   # table -> model fields (per-player tables are keyed by zIBw)
    'ajmx': ['RUmN', 'eOOA', 'xFXw', 'pZUY'],            # glove, skate, stick, helmet
    'lVMf': ['AUIm', 'RJTO', 'zxmK', 'xFXw', 'tlOJ'],    # goalie pad, trapper, blocker, stick, mask
    'nAUy': ['AUIm', 'RJTO', 'zxmK', 'xFXw', 'tlOJ'],
    'DlJk': ['AUIm', 'RJTO', 'zxmK', 'xFXw', 'tlOJ'],
    'yvSd': ['koEt'], 'yuHm': ['koEt'],
}

def render_player_ids(paths):
    """player_<id>.rpsgl head models NHL 15 has. paths: ';'-separated .big files or folders
    (a folder: its *.big + loose rendering/player/player_<id>.rpsgl). Same scan as the
    launcher's legacy_roster.cpp (disc USRDIR + composed hdd0 USRDIR)."""
    import re, glob
    pat = re.compile(rb'player_(\d+)\.rpsgl$')
    out = set()
    bigs = []
    for p in paths.split(';'):
        if os.path.isdir(p):
            bigs += sorted(glob.glob(os.path.join(p, '*.big')))
            pd = os.path.join(p, 'rendering', 'player')
            if os.path.isdir(pd):
                for n in os.listdir(pd):
                    m = pat.match(n.lower().encode())
                    if m: out.add(int(m.group(1)))
        else:
            bigs.append(p)
    for path in bigs:
        with open(path, 'rb') as f:
            h = f.read(0x30)
            if h[:2] != b'EB': continue
            cnt, align, tbl, nms = struct.unpack('>IIII', h[4:20]); nlen = h[20]
            f.seek(tbl); raw = f.read(cnt * nlen)
        for i in range(cnt):   # name = u16 folder index + file name
            m = pat.match(raw[i * nlen + 2:(i + 1) * nlen].split(b'\0')[0].lower())
            if m: out.add(int(m.group(1)))
    return out

def render_jersey_art(paths):
    """(style, art, variant) of every rendering/jersey/texlib_<style>_<art>_<variant>.rpsgl NHL 15 has.
    paths as render_player_ids (folder: its *.big + loose rendering/jersey). Same scan as the launcher's
    legacy_roster.cpp jersey_art."""
    import re, glob
    pat = re.compile(r'texlib_(\d+)_(\d+)_(\d+)\.rpsgl$')
    out = set()
    bigs = []
    for p in paths.split(';'):
        if os.path.isdir(p):
            bigs += sorted(glob.glob(os.path.join(p, '*.big')))
            jd = os.path.join(p, 'rendering', 'jersey')
            if os.path.isdir(jd):
                for n in os.listdir(jd):
                    m = pat.match(n.lower())
                    if m: out.add(tuple(int(x) for x in m.groups()))
        else:
            bigs.append(p)
    for path in bigs:
        with open(path, 'rb') as f:
            h = f.read(0x30)
            if h[:2] != b'EB': continue
            cnt, align, tbl, nms = struct.unpack('>IIII', h[4:20]); nlen, dnl = h[20], h[21]
            ndirs = struct.unpack('>H', h[22:24])[0]
            f.seek(tbl); raw = f.read(nms)
        d0 = (cnt * nlen + 15) // 16 * 16
        want = {i for i in range(ndirs) if raw[d0 + i * dnl:d0 + (i + 1) * dnl].split(b'\0')[0].lower() == b'rendering/jersey'}
        for i in range(cnt):   # name = u16 folder index + file name
            if struct.unpack('>H', raw[i * nlen:i * nlen + 2])[0] not in want: continue
            m = pat.match(raw[i * nlen + 2:(i + 1) * nlen].split(b'\0')[0].lower().decode('latin1'))
            if m: out.add(tuple(int(x) for x in m.groups()))
    return out

def fix_jerseys(R, TT, tdb, report, art):
    """Stock jerseys (wgjx) whose art NHL 15 lacks (Legacy numbers jersey variants / AHL art its own way):
    a team with none -> NHL 15's own rows for the slot; else each missing one takes the art of a working
    jersey of the team (same light / dark first). = legacy_roster.cpp."""
    if 'wgjx' not in R or 'wgjx' not in TT: return
    if not art:
        report.append('wgjx: no jersey art found in the install, jerseys not checked'); return
    J = R['wgjx']
    t = TT['wgjx']
    stock = {}
    for k in range(t.cnt):
        d = decode(tdb, t, k)
        stock.setdefault(d['gXCm'], []).append(d)
    ok = lambda r: (r['RLVc'], r['LQDG'], r['TccF']) in art
    by = {}
    for r in J: by.setdefault(r['gXCm'], []).append(r)
    replace, n_borrow, n_left = set(), 0, 0
    for team, rows in by.items():
        good = [r for r in rows if ok(r)]
        bad = [r for r in rows if not ok(r)]
        if not bad: continue
        if not good:
            if stock.get(team) and all(ok(s) for s in stock[team]): replace.add(team)
            else: n_left += len(bad)
            continue
        for r in bad:
            src = next((g for g in good if g['rhgU'] == r['rhgU']), good[0])
            for f in ('RLVc', 'LQDG', 'TccF', 'XOdd'): r[f] = src[f]
            n_borrow += 1
    if replace:
        out, done, n_old, n_new = [], set(), 0, 0
        for r in J:
            if r['gXCm'] not in replace: out.append(r); continue
            n_old += 1
            if r['gXCm'] in done: continue
            done.add(r['gXCm'])
            out += [dict(s) for s in stock[r['gXCm']]]; n_new += len(stock[r['gXCm']])
        R['wgjx'] = out
        report.append(f"wgjx: {len(replace)} team(s) with no jersey art NHL 15 has -> NHL 15's own jerseys ({n_old} rows -> {n_new})")
    if n_borrow: report.append(f'wgjx: {n_borrow} jersey(s) with no art NHL 15 has -> the art of another jersey of the team')
    if n_left: report.append(f'wgjx: {n_left} jersey(s) with no art and no NHL 15 jerseys for the team, left as they are')

def fix_models(R, TT, tdb, report, render_ids):
    import collections
    tpl = {}
    for name in list(GEAR) + ['cPbu']:
        if name in TT: tpl[name] = [decode(tdb, TT[name], k) for k in range(TT[name].cnt)]
    # Legacy player id -> NHL 15 player id of the same name
    tid = {}
    for d in tpl['cPbu']: tid.setdefault((d['PedH'], d['RMbQ']), d)
    same = {r['zIBw']: tid.get((r['PedH'], r['RMbQ'])) for r in R['cPbu']}
    # faces
    valid = render_ids or {d['DaPp'] for d in tpl['cPbu']}
    common = collections.Counter(d['DaPp'] for d in tpl['cPbu'] if d['DaPp'] in valid).most_common(1)[0][0]
    n_same = n_gen = 0
    for r in R['cPbu']:
        if r['DaPp'] in valid: continue
        m = same.get(r['zIBw'])
        if m and m['DaPp'] in valid: r['DaPp'] = m['DaPp']; n_same += 1
        else: r['DaPp'] = common; n_gen += 1
    report.append(f'cPbu.DaPp: {n_same + n_gen} head model(s) NHL 15 lacks -> same player\'s NHL 15 head {n_same}, generic {common} {n_gen}'
                  + ('' if render_ids else ' (checked against the template only; pass --render <cacherender.big>)'))
    # gear: the valid set per field = values NHL 15's own rows use (goalie tables pooled)
    pool = collections.defaultdict(collections.Counter)
    for name, fl in GEAR.items():
        key = 'goalie' if name in ('lVMf', 'nAUy', 'DlJk') else name
        for d in tpl.get(name, []):
            for f in fl: pool[(key, f)][d[f]] += 1
    for name, fl in GEAR.items():
        if name not in R or name not in tpl: continue
        key = 'goalie' if name in ('lVMf', 'nAUy', 'DlJk') else name
        by = {d['zIBw']: d for d in tpl[name]} if tpl[name] and 'zIBw' in tpl[name][0] else {}
        for f in fl:
            ok = pool[(key, f)]
            if not ok: continue
            common = ok.most_common(1)[0][0]
            n_same = n_gen = 0
            for r in R[name]:
                if r[f] in ok: continue
                m = same.get(r.get('zIBw')) if 'zIBw' in r else None
                mt = by.get(m['zIBw']) if m else None
                if mt and mt[f] in ok: r[f] = mt[f]; n_same += 1
                else: r[f] = common; n_gen += 1
            if n_same + n_gen:
                report.append(f'{name}.{f}: {n_same + n_gen} model id(s) NHL 15 lacks -> same player\'s {n_same}, most common ({common}) {n_gen}')

def main(tpl_path, leg_path, out_path, selftest=False, render=None):
    render_ids = render_player_ids(render) if render else None
    tfile, tdb = rdb.load(tpl_path)
    _, ldb = rdb.load(tpl_path if selftest else leg_path)
    dbsize = struct.unpack('>I', tdb[8:12])[0]
    db = bytearray(tdb)
    n, TT = rdb.parse(tdb)
    _, LT = rdb.parse(ldb)
    report = []
    R = {}   # table -> list of value dicts (NHL 15 field names), after transforms
    for name, t in TT.items():
        if name not in LT:
            report.append(f'{name}: not in the Legacy roster, NHL 15 rows kept'); continue
        l = LT[name]
        lf = {f[0] for f in l.fields}
        missing = [f[0] for f in t.fields if f[0] not in lf]
        dropped = [f for f in lf if f not in {g[0] for g in t.fields}]
        if missing: report.append(f'{name}: NHL 15 fields not in Legacy: {missing}')
        if dropped: report.append(f'{name}: Legacy fields dropped: {dropped}')
        R[name] = [decode(ldb, l, r) for r in range(l.cnt)]
    if not selftest:
        # team ids
        for name, specs in TEAMF.items():
            rows, out, gone = R[name], [], 0
            for r in rows:
                ok = True
                for fld, fn, mode in specs:
                    nv = fn(r[fld])
                    if nv is None:
                        if mode == 'clear': r[fld] = 0
                        else: ok = False
                    else: r[fld] = nv
                if ok: out.append(r)
                else: gone += 1
            if gone: report.append(f'{name}: {gone} row(s) of teams NHL 15 has no slot for, dropped')
            R[name] = out
        # leagues
        for r in R['ttOk']:
            r['jjMx'] = LEAGUE[r['jjMx']]
        # teams in id order, Legends from the template
        for name in ('ttOk', 'oYeE'):
            by = {r['qEfv']: r for r in R[name]}
            t = TT[name]
            tpl = {decode(tdb, t, k)['qEfv']: decode(tdb, t, k) for k in range(t.cnt)}
            by[LEGENDS] = tpl[LEGENDS]
            R[name] = [by[k] for k in range(t.cap)]
        report.append(f'ttOk: Legends ({LEGENDS}) taken from NHL 15 (no players)')
        # player flags NHL 15 has and Legacy lacks: from the same-named NHL 15 player, else usual
        t = TT['cPbu']
        known = {}
        for k in range(t.cnt):
            d = decode(tdb, t, k)
            known.setdefault((d['PedH'], d['RMbQ']), d)
        matched = 0
        for r in R['cPbu']:
            m = known.get((r['PedH'], r['RMbQ']))
            if m: matched += 1
            r['cciz'] = m['cciz'] if m else 0
            r['leKJ'] = m['leKJ'] if m else 1
        report.append(f'cPbu: {matched} of {len(R["cPbu"])} players matched an NHL 15 player by name (cciz/leKJ copied, else 0/1)')
        # gear / face models Legacy added (gloves 65+, skates 43+, sticks 86+, helmets 23-25,
        # goalie pads/blockers/trappers 80+, goalie sticks 39+, masks 268+, 46 scanned heads):
        # NHL 15 has no art for them and draws the piece solid blue (or no face). Values NHL 15
        # does not use -> the same-named NHL 15 player's value, else NHL 15's most common one.
        fix_models(R, TT, tdb, report, render_ids)
        fix_jerseys(R, TT, tdb, report, render_jersey_art(render) if render else set())
        # arenas: keep ids, move referenced ones past the capacity into unused slots
        # same arena under two ids (Legacy rows): All-Star teams -> Nashville's row (capacity
        # differs by 46), Calgary Hitmen -> Saddledome (NHL presentation), the outdoor pairs ->
        # one row each (their board / ice art ids differ)
        # found per roster: rows with the same arena name and city; as many merges as the
        # capacity needs, closest pairs (fewest differing fields) first
        arenas = R['OEtS']
        need = len(arenas) - TT['OEtS'].cap
        ARENA_MERGE = {}
        if need > 0:
            groups = {}
            for a in arenas: groups.setdefault((a['cFAb'], a['DQhb']), []).append(a)
            pairs = []
            for g in groups.values():
                for x in g[1:]:
                    diff = sum(1 for k in x if k != 'qEfv' and x[k] != g[0][k])
                    pairs.append((diff, x['qEfv'], g[0]['qEfv']))
            for diff, hi, lo in sorted(pairs)[:need]:
                ARENA_MERGE[hi] = lo
        for r in R['ttOk']:
            if r['aDub'] in ARENA_MERGE:
                report.append(f"ttOk {r['RPbr'].rstrip(bytes(1)).decode('latin1')}: arena {r['aDub']} -> {ARENA_MERGE[r['aDub']]} (same arena)")
                r['aDub'] = ARENA_MERGE[r['aDub']]
        used = {r['aDub'] for r in R['ttOk']}
        R['OEtS'], amap = fit_keyed(R['OEtS'], TT['OEtS'].cap, 'qEfv', used, report, 'OEtS')
        for r in R['ttOk']:
            if r['aDub'] in amap: r['aDub'] = amap[r['aDub']]
        # team colours: rows of dropped teams are gone already? (7-bit, AHL range) -> trim the end
        # player list vuqu (DaPp): rows for players not in the roster first
        pids = {r['DaPp'] for r in R['cPbu']}
        v = R['vuqu']
        if len(v) > TT['vuqu'].cap:
            extra = len(v) - TT['vuqu'].cap
            unused = [i for i, r in enumerate(v) if r['DaPp'] not in pids]
            drop = set(unused[-extra:]) if len(unused) >= extra else set(unused)
            R['vuqu'] = [r for i, r in enumerate(v) if i not in drop]
            report.append(f'vuqu: {len(drop)} row(s) for players not in the roster dropped ({len(unused)} such rows)')
    # write tables
    for name, t in TT.items():
        if name not in R: continue
        rows = R[name]
        if len(rows) > t.cap:
            report.append(f'{name}: {len(rows)} rows, NHL 15 holds {t.cap}: last {len(rows) - t.cap} dropped')
            rows = rows[:t.cap]
        blob = bytearray()
        for r in rows: blob += encode(t, r, report, name)
        blob += b'\xDB' * ((t.cap - len(rows)) * t.recb)
        db[t.rows_at:t.rows_at + len(blob)] = blob
        struct.pack_into('>H', db, t.start + 0x16, min(len(rows), t.cap) if name not in ('ttOk', 'oYeE') else t.cap)
    # checksums (= db_fix_crcs in nhl_roster.cpp)
    order = sorted(TT.values(), key=lambda t: t.start)
    for t in order:
        struct.pack_into('>I', db, t.start + 0x24, crc_msb(db[t.start + 4:t.start + 0x24]))
    struct.pack_into('>I', db, 0x14, crc_msb(db[0:0x14]))
    base = 0x18 + n * 8
    for k, t in enumerate(order):
        c = crc_msb(db[0x18:base]) if k == 0 else crc_msb(db[order[k - 1].start + 0x28:t.start])
        struct.pack_into('>I', db, t.start, c)
    last = order[-1].start + 0x28
    struct.pack_into('>I', db, dbsize - 4, crc_msb(db[last:dbsize - 4]))
    # pack (= roster_pack)
    comp = zlib.compress(bytes(db[:dbsize + 4]), 6)
    sec = dbsize + 4
    assert len(comp) + 4 <= sec
    o = bytearray(0x2C + sec)
    o[:0x2C] = tfile[:0x2C]
    struct.pack_into('>I', o, 0x24, sec)
    struct.pack_into('<I', o, 0x2C, len(comp))
    o[0x30:0x30 + len(comp)] = comp
    struct.pack_into('>I', o, 0x28, crc_msb(o[0x2C:]) ^ 0xFFFFFFFF)
    struct.pack_into('>I', o, 0x10, zlib.crc32(bytes(o[0x1C:])) & 0xFFFFFFFF)
    open(out_path, 'wb').write(o)
    seen = set()
    for line in report:
        if line in seen: continue
        seen.add(line); print(line)
    print(f'wrote {out_path}: {len(o)} bytes (template {len(tfile)})')

if __name__ == '__main__':
    rnd = sys.argv[sys.argv.index('--render') + 1] if '--render' in sys.argv else None
    main(sys.argv[1], sys.argv[2], sys.argv[3], '--self' in sys.argv, rnd)
