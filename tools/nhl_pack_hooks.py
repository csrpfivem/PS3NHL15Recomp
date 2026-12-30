"""[#375] Team packs: rink markings, ice ad spots and playoff series of a pack league, put into the recompiled
code of NHL 15 or NHL 14 (the same file in both trees; NHL Legacy has them in tools/nhl_hooks_data.py).

    python -I tools/nhl_pack_hooks.py [--check]

Four functions answered by nhl/port/nhl_pack_more.inc, and four fixed in place:
    lines   asks for ice_lines_<n>                          nhl_pack_ice_lines(n)
    season  a new Season's default settings, at its exit    nhl_pack_season_defaults(options, league)
    spots   the ad of each ice spot, after the game's own   nhl_pack_ice_spots(ice, league)
    bracket the first playoff round's teams                 nhl_pack_flat(league, type, list, out)
    seeds   the playoff reseeding tables, 126 team numbers -> 382 (pack teams are 252 and up)
    daily   the lineup check after a simulated day, 126 teams -> 512

Run it after nhl15_league_hooks.py / nhl14_league_hooks.py: `spots` wraps the function that script's
nhl_ice_ads_league line opens. A function already hooked is left alone; bytes kept (the files are not UTF-8)."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.normpath(os.path.join(HERE, '..', 'nhl', 'port', 'recompiled'))
GAMES = [
    ('[NHL15-375]', ('ppu_recomp_211.cpp', 'func_015D1998'), ('ppu_recomp_020.cpp', 'func_00232CB8', 'loc_00232FA4'),
     ('ppu_recomp_019.cpp', 'func_0021E084'), ('ppu_recomp_033.cpp', 'func_003D2668'),
     ('ppu_recomp_033.cpp', 'func_003D2830'), ('ppu_recomp_033.cpp', 'func_003D2C94'),
     ('ppu_recomp_031.cpp', 'func_003939D0'),
     ('ppu_recomp_022.cpp', 'func_0026F220', 'func_0022D0F4', 28, 0x8C, 30, 'func_001255E0', 'func_00125DE4')),
    ('[NHL14-375]', ('ppu_recomp_208.cpp', 'func_0159B72C'), ('ppu_recomp_014.cpp', 'func_0017A720', 'loc_0017AA0C'),
     ('ppu_recomp_013.cpp', 'func_00165AF0'), ('ppu_recomp_033.cpp', 'func_003E4378'),
     ('ppu_recomp_033.cpp', 'func_003E4540'), ('ppu_recomp_033.cpp', 'func_003E49A4'),
     ('ppu_recomp_009.cpp', 'func_000F8504'),
     ('ppu_recomp_021.cpp', 'func_00259824', 'func_00174BE8', 29, 0x88, 31, 'func_00300920', 'func_00301124')),
]


def body(text, func):
    i = text.find('void %s(ppu_context* ctx) {' % func)
    if i < 0:
        return None
    return i, text.index('\n}\n', i)


def one(text, a, b, what):
    if text.count(a) != 1:
        sys.exit('%s: %d places for %r' % (what, text.count(a), a.strip()[:80]))
    return text.replace(a, b)


def lines(b, func, tag):
    a = '        ctx->gpr[30] = vm_read16(ctx->gpr[3] + 0x9E);\n'
    b = one(b, a, a + "        ctx->gpr[30] = nhl_pack_ice_lines((uint32_t)ctx->gpr[30]);   /* %s ice_lines_<n>: a pack league's own */\n" % tag, func)
    return 'extern "C" uint32_t nhl_pack_ice_lines(uint32_t n);   /* %s nhl_pack_more.inc */\n' % tag + b


def season(b, func, tag, leave):
    a = '        uint64_t _cs_31 = ctx->gpr[31];\n'
    b = one(b, a, a + '        const uint32_t _season_lg = (uint32_t)ctx->gpr[4];   /* %s */\n' % tag, func)
    a = leave + ':\n'
    b = one(b, a, a + "        nhl_pack_season_defaults((uint32_t)ctx->gpr[31], _season_lg);   /* %s a pack league's playoff series length */\n" % tag, func)
    return 'extern "C" void nhl_pack_season_defaults(uint32_t opt, uint32_t league);   /* %s nhl_pack_more.inc */\n' % tag + b


def spots(b, func, tag):
    head = 'void %s(ppu_context* ctx) {\n' % func
    if not b.startswith(head + '        nhl_ice_ads_league(ctx);'):
        sys.exit('%s: no nhl_ice_ads_league line; run the league hooks first' % func)
    return ('extern "C" void nhl_pack_ice_spots(uint32_t ice, uint32_t league);   /* %s nhl_pack_more.inc */\n'
            'static void %s_game(ppu_context* ctx);\n'
            "void %s(ppu_context* ctx) {   /* %s the rink's ad spots: a pack league's own after the game's */\n"
            '        const uint32_t ice = (uint32_t)ctx->gpr[4], lg = (uint32_t)ctx->gpr[6];\n'
            '        %s_game(ctx); DRAIN_TRAMPOLINE(ctx);\n'
            '        nhl_pack_ice_spots(ice, lg);\n'
            '}\n'
            'static void %s_game(ppu_context* ctx) {\n' % (tag, func, func, tag, func, func)) + b[len(head):]


def seeds(b, func, tag):
    """A playoff reseeding function: its stack table (team number -> seed, 126 words) is too small for pack teams
    (252 and up), which overwrote the callers' stack. 0x610 more stack, room for 512 numbers (pack teams end at 510)."""
    m = re.search(r'gpr\[1\] \+= -0x([0-9A-F]+);', b)
    n, more, out = int(m.group(1), 16), 0x610, []
    for ln in b.split('\n'):
        x = ln.replace('gpr[1] + -0x%X,' % n, 'gpr[1] + -0x%X,' % (n + more)).replace('gpr[1] += -0x%X;' % n, 'gpr[1] += -0x%X;' % (n + more))
        x = x.replace('gpr[1] + (int64_t)(0x%X);' % n, 'gpr[1] + (int64_t)(0x%X);' % (n + more))
        x = x.replace('gpr[1] + 0x%X' % (n + 0x10), 'gpr[1] + 0x%X' % (n + 0x10 + more)).replace('(int64_t)(int32_t)(0x7E);', '(int64_t)(int32_t)(0x200);')
        out.append(ln if x == ln else x + '   /* %s stack table: 126 -> 512 team numbers */' % tag)
    if sum(a != c for a, c in zip(out, b.split('\n'))) != 5:
        sys.exit('%s: not the 5 lines expected' % func)
    return '\n'.join(out)


def daily(b, func, tag):
    """The lineup check after each simulated day: a count per team on the stack (at 0x6B8) and a list per team on the
    heap, 126 of each; a pack team's injured player was written through whatever lay behind them. Now 512."""
    n, more, out = int(re.search(r'gpr\[1\] \+= -0x([0-9A-F]+);', b).group(1), 16), 0x610, []
    up = lambda m: m.group(1) + '0x%X' % (int(m.group(2), 16) + (more if int(m.group(2), 16) >= 0x8B0 else 0))
    for ln in b.split('\n'):
        x = ln.replace('gpr[1] + -0x%X,' % n, 'gpr[1] + -0x%X,' % (n + more)).replace('gpr[1] += -0x%X;' % n, 'gpr[1] += -0x%X;' % (n + more))
        x = re.sub(r'(ctx->gpr\[1\] \+ )0x([0-9A-F]+)\b', lambda m: up(m), x)
        if '_a = ctx->gpr[1];' in x or 'gpr[1] = ctx->gpr[1] +' in x:
            x = re.sub(r'(\(int64_t\)\()0x([0-9A-F]+)\b', lambda m: up(m), x)
        x = x.replace('(int64_t)(int32_t)(0x1F8);', '(int64_t)(int32_t)(0x800);').replace('(int64_t)0x7E)', '(int64_t)0x200)')
        out.append(ln if x == ln else x + '   /* %s 126 -> 512 teams */' % tag)
    if '\n'.join(out).count('0x200)') != 3 or '\n'.join(out).count('(0x800);') != 2:
        sys.exit('%s: not the lines expected' % func)
    return '\n'.join(out)


def bracket(b, func, tag, call, obj, typ, lst, free, fill):
    """The first playoff round. With the "league" bracket the qualifiers came split by conference: the games were made
    from the whole list and the winners picked inside each half. A pack league's list is made flat here."""
    a = [l for l in b.split('\n') if call + '(ctx);' in l][0] + '\n'
    b = one(b, a, a + """        { const uint32_t _l = (uint32_t)ctx->gpr[%d], _s = (uint32_t)ctx->gpr[1], _g = vm_read32(_l);   /* TAG */
          if (const uint32_t _n = nhl_pack_flat(vm_read32(ctx->gpr[%d] + 0x14), vm_read32(_s + 0x%X), _l, _s - 0x180)) {   /* TAG */
            ctx->gpr[1] = _s - 0x200; ctx->gpr[3] = _l; %s(ctx); DRAIN_TRAMPOLINE(ctx);   /* TAG */
            ctx->gpr[3] = _l; ctx->gpr[4] = _n; ctx->gpr[5] = _s - 0x180; %s(ctx); DRAIN_TRAMPOLINE(ctx);   /* TAG */
            vm_write32(_l, _g); ctx->gpr[1] = _s; } }   /* TAG */
""".replace('TAG', tag) % (lst, obj, typ, free, fill), func)
    return 'extern "C" uint32_t nhl_pack_flat(uint32_t league, uint32_t type, uint32_t list, uint32_t out);   /* %s nhl_pack_more.inc */\n' % tag + b


def main():
    check = '--check' in sys.argv[1:]
    done = missing = 0
    for tag, *hooks in GAMES:
        todo = []
        for hook, (f, func, *rest) in zip((lines, season, spots, seeds, seeds, seeds, daily, bracket), hooks):
            p = os.path.join(REC, f)
            raw = open(p, encoding='latin-1', newline='').read() if os.path.isfile(p) else ''
            nl = '\r\n' if '\r\n' in raw else '\n'
            text = raw.replace('\r\n', '\n')
            at = body(text, func)
            if at is None:
                break   # the other game's tree
            todo.append((p, nl, func, hook, rest))
        if len(todo) != 8:
            continue
        for p, nl, func, hook, rest in todo:
            text = open(p, encoding='latin-1', newline='').read().replace('\r\n', '\n')
            i, k = body(text, func)
            if tag in text[i:k]:
                done += 1
                continue
            missing += 1
            new = hook(text[i:k], func, tag, *rest)
            if not check:
                open(p, 'w', encoding='latin-1', newline='').write((text[:i] + new + text[k:]).replace('\n', nl))
        print('%s: %d present, %d %s' % (tag, done, missing, 'missing' if check else 'added'))
        return 1 if check and missing else 0
    sys.exit('the functions of neither game were found in ' + REC)


if __name__ == '__main__':
    sys.exit(main())
