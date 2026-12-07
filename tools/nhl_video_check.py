"""Did each launcher video setting actually act in a game session? (#VCHECK)

    python -I nhl_video_check.py <install dir> [game_*.err.log]

Reads [video] from <install>\\nhl_settings.ini and the session log (default: the newest
<install>\\logs\\game_*.err.log). The game prints a [VCHECK] line every 10 s (boot_main's [HZ]
monitor) with counters taken where each setting changes the frame -- surfaces created scaled,
shadow maps held larger and drawn into, MSAA resolves, presents with tearing, the vblank rate,
flips held by the frame gate -- plus [HZ] presents per second. Each setting gets
  PASS          the log shows it acting
  FAIL          set, but the log shows it did nothing (or off, but it acted)
  NOT SEEN      needs a part of the game the session did not reach (most need a match)
  UNSUPPORTED   the PC cannot do it (no tearing support, fewer MSAA samples)
Play ~1 minute of a match (and visit the menus) before quitting for every check to apply."""
import glob
import os
import re
import statistics
import sys


def read_ini(path):
    sec, out = '', {}
    for line in open(path, encoding='utf-8', errors='replace'):
        line = line.strip()
        if not line or line[0] in ';#':
            continue
        if line.startswith('['):
            sec = line.strip('[]').lower()
        elif '=' in line:
            k, v = line.split('=', 1)
            out[(sec, k.strip().lower())] = v.strip()
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    root = sys.argv[1]
    ini = read_ini(os.path.join(root, 'nhl_settings.ini'))
    if len(sys.argv) > 2:
        log = sys.argv[2]
    else:
        logs = sorted(glob.glob(os.path.join(root, 'logs', 'game_*.err.log')), key=os.path.getmtime)
        if not logs:
            sys.exit('no logs\\game_*.err.log in ' + root)
        log = logs[-1]
    out_log = log.replace('.err.log', '.out.log')
    text = open(log, encoding='latin1').read()
    text_out = open(out_log, encoding='latin1').read() if os.path.exists(out_log) else ''
    vc = [dict(re.findall(r'(\w+)=(\S+)', m)) for m in re.findall(r'^\[VCHECK\] (.*)$', text, re.M)]
    if not vc:
        sys.exit(f'{os.path.basename(log)}: no [VCHECK] lines -- a game build without them, or a session under 10 s')
    v = vc[-1]   # counters are totals since boot
    num = lambda k: float(v.get(k, 0))
    pres = [(float(t), int(p)) for t, p in re.findall(r'^\[HZ\] t=(\d+)s pres=(\d+)', text, re.M)]
    steady = [p for t, p in pres if t > 5]
    tearing_ok = 'tearing supported' in text_out or 'tearing supported' in text
    s = lambda k, d='': ini.get(('video', k), d)
    rows = []

    def row(name, setting, verdict, why):
        rows.append((name, setting, verdict, why))

    # display
    fs = s('fullscreen', '1') == '1'
    row('Fullscreen', 'on' if fs else 'off', 'PASS' if int(num('fullscreen')) == fs else 'FAIL',
        f"window is {'fullscreen' if num('fullscreen') else 'a window'} at the end (F11 switches it)")
    vrr = s('vrr', '1') == '1'
    tear = int(num('tearing_presents'))
    if vrr and not tearing_ok:
        row('Variable refresh rate', 'on', 'UNSUPPORTED', 'the GPU / driver reports no tearing support')
    elif vrr and not num('fullscreen'):
        row('Variable refresh rate', 'on', 'NOT SEEN', 'only acts in fullscreen; the session ended windowed')
    elif vrr:
        row('Variable refresh rate', 'on', 'PASS' if tear > 0 else 'FAIL', f'{tear} of {int(num("presents"))} presents went out with tearing (VRR)')
    else:
        row('Variable refresh rate', 'off', 'PASS' if tear == 0 else 'FAIL', f'{tear} presents with tearing')
    hz60 = s('hz60', '0') == '1'
    hz = num('vblank_hz')
    want = 119.88 if hz60 else 59.94
    top = max(steady) if steady else 0
    ok = abs(hz - want) < 3
    capped = s('frame_cap', '0') == '30'   # the 30 cap holds presents at 30 even with the 60 Hz clock
    row('60 fps menus and cutscenes', 'on' if hz60 else 'off',
        'PASS' if ok and (not hz60 or capped or top > 35) else ('NOT SEEN' if ok else 'FAIL'),
        f'vblank clock {hz:.1f} Hz (want {want}); most presents in a second {top}' +
        (' (capped at 30, so only the clock can show it)' if hz60 and capped else '') +
        (' -- visit the menus to see 60' if hz60 and ok and not capped and top <= 35 else ''))

    # performance
    cap = s('frame_cap', '0') == '30'
    every = int(num('flip_every'))
    want_every = (4 if hz60 else 2) if cap else 1
    over = [p for p in steady if p > 32]
    if cap:
        row('Cap the frame rate at 30', 'on', 'PASS' if every == want_every and not over else 'FAIL',
            f'one flip per {every} vblanks (want {want_every}); seconds over 32 presents: {len(over)} of {len(steady)}')
    else:
        row('Cap the frame rate at 30', 'off', 'PASS' if every == 1 else 'FAIL', f'one flip per {every} vblank(s)')
    skip = s('frame_skip', '0') == '1'
    gate, held = int(num('flip_gate')), int(num('flips_held'))
    if skip:
        row('Skip repeated frames', 'on', 'PASS' if gate and held else ('NOT SEEN' if gate else 'FAIL'),
            f'flip gate {"on" if gate else "OFF"}, {held} repeated frames held back, {int(num("flips_released"))} released' +
            (' -- play a match' if gate and not held else ''))
    else:
        row('Skip repeated frames', 'off', 'PASS' if not gate else 'FAIL', f'flip gate {"on" if gate else "off"}')

    # quality
    rs = s('render_scale', 'native')
    got = num('render_scale')
    scaled = int(num('rt_scaled'))
    if rs in ('1', '1.0'):
        row('Render resolution', rs, 'PASS' if got == 1 and scaled == 0 else 'FAIL', f'scale {got}, {scaled} surfaces scaled')
    else:
        good = got >= 1 if rs == 'native' else abs(got - float(rs)) < 0.01
        row('Render resolution', rs, 'PASS' if good and scaled else 'FAIL',
            f"scale {got:g} -> {v.get('display_res')} display surfaces; {scaled} of {int(num('rt'))} render targets created scaled")
    sh = int(s('shadow_scale', '1') or 1)
    big, drawn = int(num('shadow_maps_big')), int(num('shadow_draws_big'))
    if sh > 1:
        row('Shadow quality', f'{sh}x', 'PASS' if int(num('shadow_scale')) == sh and big and drawn else
            ('NOT SEEN' if int(num('shadow_scale')) == sh and not big else 'FAIL'),
            f"shadow maps at {int(num('shadow_scale'))}x: {big} created larger, {drawn} shadow draws into them" +
            (' -- play a match' if not big else ''))
    else:
        row('Shadow quality', '1x', 'PASS' if big == 0 else 'FAIL', f'{big} shadow maps larger than the game\'s')
    fx = int(s('fx_scale', '1') or 1)
    rfx = int(num('rt_fx'))
    if fx > 1:
        row('Lighting and effects', f'{fx}x', 'PASS' if int(num('fx_scale')) == fx and rfx else 'FAIL',
            f"effects factor {int(num('fx_scale'))}: {rfx} reduced-size surfaces rendered larger")
    else:
        row('Lighting and effects', '1x', 'PASS' if rfx == 0 else 'FAIL', f'{rfx} surfaces enlarged')
    ms = int(s('msaa', '4') or 0)
    got_ms, twins, res = int(num('msaa')), int(num('msaa_twins')), int(num('msaa_resolves'))
    if ms > 1:
        if got_ms < 0:
            row('Anti-aliasing (MSAA)', f'{ms}x', 'FAIL' if num('presents') > 600 else 'NOT SEEN',
                'the game never drew to a surface it marks antialiased, so MSAA was never used')
        elif 1 <= got_ms < ms:
            row('Anti-aliasing (MSAA)', f'{ms}x', 'UNSUPPORTED', f'the GPU takes {got_ms}x at most; {res} resolves')
        else:
            row('Anti-aliasing (MSAA)', f'{ms}x', 'PASS' if twins and res else 'FAIL',
                f'{got_ms}x: {twins} multisampled surfaces, {res} resolves')
    else:
        row('Anti-aliasing (MSAA)', 'off', 'PASS' if res == 0 else 'FAIL', f'{res} resolves')
    an = int(s('aniso', '16') or 1)
    row('Texture filtering', f'{an}x' if an > 1 else 'off', 'PASS' if int(num('aniso')) == max(an, 1) else 'FAIL',
        f"samplers carry {int(num('aniso'))}x anisotropy")

    print(f'{os.path.basename(log)}: {len(vc)} [VCHECK] lines, last at {v.get("t")}')
    w = max(len(r[0]) for r in rows)
    for name, setting, verdict, why in rows:
        print(f'  {verdict:11} {name:{w}}  {setting:7} {why}')
    bad = [r for r in rows if r[2] == 'FAIL']
    print(f'{len(rows) - len(bad)} of {len(rows)} not failed' + (f'; FAILED: {", ".join(r[0] for r in bad)}' if bad else ''))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
