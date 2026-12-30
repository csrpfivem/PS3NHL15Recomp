"""[#376] Scorebug mods and the Two-Line Pass option, put into the recompiled code of NHL 15 or NHL 14 (the same
file in both trees; NHL Legacy has them in tools/nhl_hooks.py).

    python -I tools/nhl_376_hooks.py [--check]

    menu   the Rules lists' settings       nhl_two_line_menu(mode, category)   nhl_two_line.cpp
    text   the option's name / text        nhl_two_line_text(out, key, size)
    area   the scorebug's own hide area    nhl_scorebug_area(ctx)              nhl_scorebug.cpp
    text2  shots and scorers in its text   nhl_scorebug_text(text, side)

`text` goes into the wrapper nhl15_league_hooks.py / nhl14_league_hooks.py puts before the language lookup, so run
it after those. A function already hooked is left alone; bytes kept (the files are not UTF-8)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.normpath(os.path.join(HERE, '..', 'nhl', 'port', 'recompiled'))
#         tag             menu                               language wrapper                   area                               score text + the two return addresses
GAMES = [('[NHL15-376]', ('015', 'func_00198980'), ('008', 'func_000DB844'), ('024', 'func_002AF0C0'), ('014', 'func_00172D20', '0x001731C8', '0x001731E8')),
         ('[NHL14-376]', ('023', 'func_002A10FC'), ('015', 'func_001A1598'), ('026', 'func_002FB388'), ('014', 'func_00183AF8', '0x00183FA0', '0x00183FC0'))]


def entry(b, func, decl, line):
    head = 'void %s(ppu_context* ctx) {\n' % func
    assert b.startswith(head)
    return decl + '\n' + head + line + '\n' + b[len(head):]


def after(b, addr, line):
    a = 'ctx->lr = %s;' % addr
    if b.count(a) != 1:
        sys.exit('%d places for %s' % (b.count(a), a))
    e = b.index('\n', b.index(a)) + 1
    return b[:e] + line + '\n' + b[e:]


def hook(n, b, func, tag, rest):
    if n == 0:
        return entry(b, func, 'extern "C" void nhl_two_line_menu(uint32_t mode, uint32_t category);   /* %s */' % tag,
                     '        nhl_two_line_menu((uint32_t)ctx->gpr[4], (uint32_t)ctx->gpr[5]);   /* %s Two-Line Pass in the Rules lists */' % tag)
    if n == 1:
        return entry(b, func, 'extern "C" int nhl_two_line_text(uint32_t out, uint32_t key, uint32_t size);   /* %s */' % tag,
                     '        if (nhl_two_line_text((uint32_t)ctx->gpr[4], (uint32_t)ctx->gpr[5], (uint32_t)ctx->gpr[6])) { ctx->gpr[3] = 1; return; }   /* %s Two-Line Pass text */' % tag)
    if n == 2:
        return entry(b, func, 'extern "C" int nhl_scorebug_area(ppu_context* ctx);   /* %s */' % tag,
                     "        if (nhl_scorebug_area(ctx)) return;   /* %s a scorebug mod's own hide area */" % tag)
    b = after(b, rest[0], '        nhl_scorebug_text((uint32_t)ctx->gpr[27], 0);   /* %s shots and scorers after the home score */' % tag)
    b = after(b, rest[1], '        nhl_scorebug_text((uint32_t)ctx->gpr[26], 1);   /* %s ... the away score */' % tag)
    return 'extern "C" void nhl_scorebug_text(uint32_t, uint32_t);   /* %s */\n' % tag + b


def main():
    check = '--check' in sys.argv[1:]
    for tag, *hooks in GAMES:
        files = [os.path.join(REC, 'ppu_recomp_%s.cpp' % h[0]) for h in hooks]
        texts = [open(p, encoding='latin-1', newline='').read() if os.path.isfile(p) else '' for p in files]
        if not all('\nvoid %s(ppu_context* ctx) {' % h[1] in t for h, t in zip(hooks, texts)):
            continue   # the other game's tree
        done = missing = 0
        for n, ((_, func, *rest), p) in enumerate(zip(hooks, files)):
            raw = open(p, encoding='latin-1', newline='').read()
            nl = '\r\n' if '\r\n' in raw else '\n'
            t = raw.replace('\r\n', '\n')
            i = t.index('\nvoid %s(ppu_context* ctx) {' % func) + 1
            k = t.index('\n}\n', i)
            if tag in t[i:k]:
                done += 1
                continue
            missing += 1
            if not check:
                open(p, 'w', encoding='latin-1', newline='').write((t[:i] + hook(n, t[i:k], func, tag, rest) + t[k:]).replace('\n', nl))
        print('%s: %d present, %d %s' % (tag, done, missing, 'missing' if check else 'added'))
        return 1 if check and missing else 0
    sys.exit('the functions of neither game were found in ' + REC)


if __name__ == '__main__':
    sys.exit(main())
