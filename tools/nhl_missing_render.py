"""List the rendering files a game session asked for that exist nowhere (no loose file, in no archive).

    python -I nhl_missing_render.py <install dir> [game_*.err.log]

A gear piece, helmet or uniform drawn solid bright blue is NHL 15's placeholder for a texture
that could not be found. The port logs every loose-file probe as
"[fs] open FAIL '/dev_hdd0/game/<title>/USRDIR/rendering/...'"; most of those then load from an
archive. This checks each requested name against every EB archive's index (hdd1 cache,
the disc's game\\PS3_GAME\\USRDIR incl. nocacherender.big, hdd0 USRDIR) and the composed loose
files, and prints what is left. Without a log it reads the newest <install>\\logs\\game_*.err.log.

Example (2026-12-05): Seattle / Vegas helmets blue on NHL 15 -> rendering/logo/texlib_30_1_5 and
texlib_31_1_4 missing (uniform sets 4/5, which only Legacy's archive has).
Some names are missing in stock games too (water bottle, referee whistle, a few jersey parts).
"""
import glob
import os
import re
import struct
import sys


def eb_names(path):
    """Lower-case entry names of an EB v3 archive (reads only the index)."""
    with open(path, 'rb') as f:
        h = f.read(0x30)
        if h[:2] != b'EB':
            return set()
        cnt, _align, tbl, _nms = struct.unpack('>IIII', h[4:20])
        nlen = h[20]
        f.seek(tbl)
        raw = f.read(cnt * nlen)
    return {raw[i * nlen + 1:(i + 1) * nlen].split(b'\0')[0].lstrip(bytes(range(32))).decode('latin1').lower()
            for i in range(cnt)}


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    root = sys.argv[1]
    if len(sys.argv) > 2:
        log = sys.argv[2]
    else:
        logs = sorted(glob.glob(os.path.join(root, 'logs', 'game_*.err.log')), key=os.path.getmtime)
        if not logs:
            sys.exit('no logs\\game_*.err.log in ' + root)
        log = logs[-1]
    req, title = set(), None
    pat = re.compile(r"open FAIL '/dev_hdd0/game/([A-Z0-9]+)/USRDIR/(rendering/[^']+)'")
    with open(log, encoding='latin1') as f:
        for line in f:
            m = pat.search(line)
            if m:
                title = m.group(1)
                req.add(m.group(2).lower())
    if not title:
        sys.exit('no rendering requests in ' + log)
    usr = os.path.join(root, 'data', 'hdd0', 'game', title, 'USRDIR')
    dirs = [os.path.join(root, 'data', 'hdd1', 'cache', title), os.path.join(root, 'game', 'PS3_GAME', 'USRDIR'), usr]
    have = set()
    for d in dirs:
        for big in glob.glob(os.path.join(d, '*.big')):
            have |= eb_names(big)
    loose = {os.path.relpath(os.path.join(r, n), usr).replace('\\', '/').lower()
             for r, _, fs in os.walk(os.path.join(usr, 'rendering')) for n in fs}
    miss = sorted(p for p in req if p.rsplit('/', 1)[-1] not in have and p not in loose)
    print(f'{os.path.basename(log)}: {len(req)} rendering files requested, {len(miss)} exist nowhere')
    for p in miss:
        print('  ', p)


if __name__ == '__main__':
    main()
